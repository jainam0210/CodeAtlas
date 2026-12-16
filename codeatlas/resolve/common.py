"""Helpers shared by the language resolvers: edge construction, confidence, MRO walks
and name-based inference (SPEC §6.4)."""

from __future__ import annotations

from collections.abc import Callable, Iterable
from dataclasses import dataclass, field, replace
from typing import Literal, cast

from codeatlas.parsing.facts import FileFacts
from codeatlas.resolve.context import EdgeOut, FileRow, Lookup, SymRow

type Conf = Literal["confirmed", "inferred", "unresolved"]
type ImportPath = frozenset[tuple[int, str]]
IMPORT_CYCLE = "import cycle"
RANK = {"confirmed": 2, "inferred": 1, "unresolved": 0}
CLASS_KINDS = frozenset({"class", "interface", "struct", "enum", "trait"})
CALLABLE_KINDS = frozenset({"function", "method", "class", "struct"})
MAX_CANDIDATES = 5
LOCAL = ("symbol", "file")
LOCAL_VALUE = "is a local variable or parameter; its value is unknown"


def weakest(*values: Conf) -> Conf:
    return min(values, key=lambda v: RANK[v])


def stronger(a: str, b: str) -> bool:
    return RANK[a] > RANK[b]


@dataclass(slots=True)
class Target:
    """What a name or expression resolved to."""

    kind: Literal["symbol", "file", "external", "none"]
    confidence: Conf = "unresolved"
    sym: SymRow | None = None
    file_id: int | None = None
    external: tuple[str, str] | None = None
    reason: str | None = None
    candidates: list[str] = field(default_factory=list)

    @staticmethod
    def none(reason: str, candidates: Iterable[str] = ()) -> Target:
        return Target(
            "none", "unresolved", reason=reason, candidates=sorted(candidates)[:MAX_CANDIDATES]
        )

    @staticmethod
    def of_sym(sym: SymRow, confidence: Conf, reason: str | None = None) -> Target:
        return Target("symbol", confidence, sym=sym, reason=reason)

    @staticmethod
    def of_file(file_id: int, confidence: Conf) -> Target:
        return Target("file", confidence, file_id=file_id)

    @staticmethod
    def of_external(name: str, ecosystem: str) -> Target:
        return Target("external", "confirmed", external=(name, ecosystem))

    def weaken(self, confidence: str) -> Target:
        if self.kind != "none" and stronger(self.confidence, confidence):
            return replace(self, confidence=cast(Conf, confidence))
        return self


def one_of(ctx: Lookup, targets: list[Target], what: str) -> Target:
    """The target of a name that several declarations bind: ambiguous if they lead to
    different places in the repository, otherwise the one place they can lead to."""
    if len(targets) == 1:
        return targets[0]
    local = {(t.kind, t.sym.id if t.sym else t.file_id): t for t in targets if t.kind in LOCAL}
    if len(local) > 1:
        names = (
            t.sym.qn if t.sym else ctx.index.files[t.file_id].path if t.file_id else ""
            for t in local.values()
        )
        return Target.none(f"{len(local)} {what}; ambiguous", names)
    if not local:
        return targets[-1]
    certain = all(t.kind in LOCAL for t in targets)
    best = max((t for t in targets if t.kind in LOCAL), key=lambda t: RANK[t.confidence])
    return best if certain else best.weaken("inferred")


class EdgeSink:
    """Collects the edges produced for one origin file."""

    def __init__(self, file: FileRow, syms: list[SymRow]):
        self.file = file
        self.syms = syms
        self.edges: list[EdgeOut] = []
        self._seen: set[tuple[object, ...]] = set()

    def _push(self, edge: EdgeOut) -> None:
        # One statement can produce the same edge twice (``use a::{B, C}`` imports file
        # ``a`` once per name); keep one per type, endpoints, name and line.
        key = (
            edge.type,
            edge.src_kind,
            edge.src_id,
            edge.dst_kind,
            edge.dst_id,
            edge.dst_name if edge.dst_kind is None else None,
            edge.external,
            edge.line,
        )
        if key not in self._seen:
            self._seen.add(key)
            self.edges.append(edge)

    def src(self, enclosing: int | None) -> tuple[str, int]:
        if enclosing is None or enclosing >= len(self.syms):
            return "file", self.file.id
        return "symbol", self.syms[enclosing].id

    def add(
        self,
        edge_type: str,
        src: tuple[str, int],
        target: Target,
        *,
        name: str | None,
        line: int | None,
        meta: dict[str, object] | None = None,
    ) -> None:
        meta = dict(meta or {})
        if target.kind == "symbol" and target.sym is not None:
            dst_kind, dst_id = "symbol", target.sym.id
        elif target.kind == "file" and target.file_id is not None:
            dst_kind, dst_id = "file", target.file_id
        elif target.kind == "external" and target.external is not None:
            self._push(
                EdgeOut(
                    edge_type,
                    src[0],
                    src[1],
                    "external",
                    None,
                    name or target.external[0],
                    target.confidence,
                    line,
                    meta,
                    external=target.external,
                )
            )
            return
        else:
            dst_kind, dst_id = None, None
            if target.reason:
                meta["reason"] = target.reason
            if target.candidates:
                meta["candidates"] = target.candidates
            self._push(
                EdgeOut(edge_type, src[0], src[1], None, None, name, "unresolved", line, meta)
            )
            return
        if target.reason:
            meta["via"] = target.reason
        self._push(
            EdgeOut(
                edge_type, src[0], src[1], dst_kind, dst_id, name, target.confidence, line, meta
            )
        )


def defines_edges(sink: EdgeSink) -> None:
    """``defines``: file -> top-level symbols, parent symbol -> child symbols."""
    for sym in sink.syms:
        src = ("file", sink.file.id) if sym.parent_id is None else ("symbol", sym.parent_id)
        sink.add(
            "defines", src, Target.of_sym(sym, "confirmed"), name=sym.qn, line=sym.fact.start_line
        )


def top_level(syms: list[SymRow], name: str, kinds: frozenset[str] | None = None) -> SymRow | None:
    """Last top-level definition of ``name`` (later definitions shadow earlier ones)."""
    found = None
    for s in syms:
        if s.parent_id is None and s.name == name and (kinds is None or s.kind in kinds):
            found = s
    return found


def unique_by_name(
    ctx: Lookup,
    name: str,
    accept: Callable[[SymRow], bool],
) -> Target:
    """SPEC §6.4 heuristic: a unique name match in the repository -> ``inferred``."""
    matches = [s for s in ctx.symbols_named(name) if accept(s)]
    if len(matches) == 1:
        return Target.of_sym(matches[0], "inferred", "unique name match in the repository")
    if not matches:
        return Target.none(f"no definition named {name!r} found")
    return Target.none(
        f"{len(matches)} definitions named {name!r}; ambiguous",
        (m.qn for m in matches),
    )


def same_language(ctx: Lookup, languages: frozenset[str]) -> Callable[[SymRow], bool]:
    def accept(s: SymRow) -> bool:
        return ctx.file_language(s.file_id) in languages

    return accept


def walk_mro(
    ctx: Lookup,
    cls: SymRow,
    bases_of: Callable[[SymRow], list[Target]],
    *,
    include_self: bool = True,
    limit: int = 50,
) -> tuple[list[tuple[SymRow, Conf]], bool]:
    """Linearize ``cls`` and its resolved bases depth-first, left to right.

    Returns ``([(class, confidence-of-the-chain)], incomplete)``; ``incomplete`` is True
    when some base could not be resolved to a repository class (external or unknown).
    """
    out: list[tuple[SymRow, Conf]] = []
    seen: set[int] = set()
    incomplete = False

    def visit(sym: SymRow, conf: Conf) -> None:
        nonlocal incomplete
        if sym.id in seen or len(out) >= limit:
            return
        seen.add(sym.id)
        out.append((sym, conf))
        for base in bases_of(sym):
            if base.kind == "symbol" and base.sym is not None and base.sym.kind in CLASS_KINDS:
                visit(base.sym, weakest(conf, base.confidence))
            else:
                incomplete = True

    visit(cls, "confirmed")
    if not include_self:
        out = out[1:]
    return out, incomplete


def member(
    ctx: Lookup, cls: SymRow, name: str, kinds: frozenset[str] | None = None
) -> SymRow | None:
    found = None
    for child in ctx.children(cls):
        if child.name == name and (kinds is None or child.kind in kinds):
            found = child
    return found


def enclosing_class(syms: list[SymRow], facts: FileFacts, index: int | None) -> SymRow | None:
    while index is not None and index < len(syms):
        sym = syms[index]
        if sym.kind in CLASS_KINDS:
            return sym
        index = facts.symbols[index].parent
    return None


def enclosing_chain(facts: FileFacts, index: int | None) -> list[int]:
    out: list[int] = []
    while index is not None:
        out.append(index)
        index = facts.symbols[index].parent
    return out


def method_by_name(
    ctx: Lookup, name: str, languages: frozenset[str], receiver: str
) -> Target | None:
    """A call on a receiver whose type is unknown (SPEC §6.4).

    One method with that name in the repository -> ``inferred``; several ->
    ``unresolved`` listing them; none -> ``None`` (no edge: the target is outside the
    repository, e.g. a builtin or library method).
    """
    cands = [
        s
        for s in ctx.symbols_named(name)
        if s.kind == "method" and ctx.file_language(s.file_id) in languages
    ]
    if not cands:
        return None
    if len(cands) == 1:
        return Target.of_sym(cands[0], "inferred", "unique method name in the repository")
    return Target.none(
        f"type of {receiver!r} is unknown; {len(cands)} methods named {name!r}",
        (c.qn for c in cands),
    )
