"""C and C++ resolution (SPEC §6.4, Standard tier).

``#include "x.h"`` is probed relative to the including file, then ``include/``, ``src/``
and the repository root (``confirmed`` when found). ``<x.h>`` is a system include
(external ``system``), also when the repository has a file of that name: which one the
compiler takes depends on its search path. Without a build system model, calls can only be
``inferred``: by name among the file itself, the files it includes, and the sources next to
those headers (``a.h`` -> ``a.c``/``a.cpp``), then by a unique name in the repository that
the file can refer to: in a header it includes, or not ``static`` in a source file.
"""

from __future__ import annotations

import posixpath

from codeatlas.resolve.common import CLASS_KINDS, EdgeSink, Target, defines_edges, enclosing_class
from codeatlas.resolve.context import EdgeOut, FileRow, Lookup, SymRow, dirname

CFAM = frozenset({"c", "cpp"})
SOURCE_EXTS = (".c", ".cc", ".cpp", ".cxx", ".c++", ".m", ".mm")
HEADER_EXTS = (".h", ".hh", ".hpp", ".hxx", ".h++", ".inl", ".ipp", ".tcc")
FUNC_KINDS = frozenset({"function", "method"})
MAX_INCLUDED = 2000


class CResolver:
    def __init__(self, ctx: Lookup):
        self.ctx = ctx

    def resolve_include(self, row: FileRow, spec: str) -> int | None:
        here = dirname(row.path)
        roots = [here, "include", "src", ""]
        # Also walk up from the file: projects often include relative to a parent dir.
        cur = here
        while cur:
            cur = dirname(cur)
            roots.append(cur)
            roots.append(f"{cur}/include" if cur else "include")
        seen: set[str] = set()
        candidates: list[str] = []
        for root in roots:
            p = posixpath.normpath(posixpath.join(root, spec)) if root else posixpath.normpath(spec)
            if p.startswith("..") or p in seen:
                continue
            seen.add(p)
            candidates.append(p)
        return self.ctx.first_existing(candidates)

    def neighbourhood(self, row: FileRow) -> list[int]:
        """The file, its resolved includes and the sources beside those headers."""
        return self.ctx.memo(("c-hood", row.id), lambda: self._neighbourhood(row))

    def _neighbourhood(self, row: FileRow) -> list[int]:
        facts = row.facts
        assert facts is not None
        out = [row.id]
        for imp in facts.imports:
            if imp.kind != "include" or imp.system:
                continue
            fid = self.resolve_include(row, imp.module)
            if fid is None:
                continue
            out.append(fid)
            stem = posixpath.splitext(self.ctx.index.files[fid].path)[0]
            sibling = self.ctx.first_existing(stem + e for e in SOURCE_EXTS)
            if sibling is not None:
                out.append(sibling)
        # A source file's own header pairs with it too.
        stem = posixpath.splitext(row.path)[0]
        header = self.ctx.first_existing(stem + e for e in (".h", ".hpp", ".hh", ".hxx"))
        if header is not None:
            out.append(header)
        return sorted(set(out), key=lambda f: self.ctx.index.files[f].path)

    def included(self, row: FileRow) -> frozenset[int]:
        """Every repository file that ``#include "..."`` brings in, also indirectly."""
        return self.ctx.memo(("c-included", row.id), lambda: self._included(row))

    def _included(self, row: FileRow) -> frozenset[int]:
        seen = {row.id}
        pending = [row]
        while pending and len(seen) < MAX_INCLUDED:
            cur = pending.pop()
            for imp in cur.facts.imports if cur.facts is not None else ():
                fid = self.resolve_include(cur, imp.module) if not imp.system else None
                if fid is not None and fid not in seen:
                    seen.add(fid)
                    included = self.ctx.file(fid)
                    if included is not None:
                        pending.append(included)
        return frozenset(seen)

    def _visible(self, row: FileRow, sym: SymRow) -> bool:
        """Whether a definition found by name alone can be what ``row`` refers to."""
        if sym.file_id == row.id:
            return True
        if self.ctx.index.files[sym.file_id].path.endswith(HEADER_EXTS):
            return sym.file_id in self.included(row)
        return sym.fact.exported  # a source file: linked, unless static

    def _defs(self, file_ids: list[int], name: str, kinds: frozenset[str]) -> list[SymRow]:
        return [
            s
            for fid in file_ids
            for s in self.ctx.symbols_of(fid)
            if s.name == name and s.kind in kinds
        ]

    def _pick(self, cands: list[SymRow], argc: int | None) -> list[SymRow]:
        if argc is not None and len(cands) > 1:
            same = [c for c in cands if c.fact.arity == argc]
            if same:
                return same
        return cands

    def resolve_file(self, row: FileRow) -> list[EdgeOut]:
        facts = row.facts
        assert facts is not None
        syms = self.ctx.symbols_of(row.id)
        sink = EdgeSink(row, syms)
        defines_edges(sink)
        has_system = False
        for imp in facts.imports:
            src = sink.src(imp.enclosing)
            target: Target | None
            if imp.system:
                has_system = True
                target = Target.of_external(imp.module, "system")
            else:
                fid = self.resolve_include(row, imp.module)
                target = (
                    Target.of_file(fid, "confirmed")
                    if fid is not None
                    else Target.none(f"include {imp.module!r} not found in the repository")
                )
            sink.add("imports", src, target, name=imp.module, line=imp.line)
        hood = self.neighbourhood(row)
        for sym in syms:
            for base in sym.fact.bases:
                t = self._type(hood, base.name, row.id)
                sink.add("inherits", ("symbol", sym.id), t, name=base.name, line=base.line)
        for call in facts.calls:
            src = sink.src(call.enclosing)
            target = self._call(
                row,
                syms,
                facts,
                hood,
                call.name,
                call.receiver,
                call.receiver_kind,
                call.enclosing,
                call.argc,
                has_system,
                call.reason,
            )
            if target is not None:
                sink.add("calls", src, target, name=call.callee, line=call.line)
        return sink.edges

    def _type(self, hood: list[int], name: str, own: int | None = None) -> Target:
        tail = name.rsplit("::", 1)[-1]
        if own is not None:
            same_file = self._defs([own], tail, CLASS_KINDS)
            if len(same_file) == 1:
                return Target.of_sym(same_file[0], "confirmed")
        local = self._defs(hood, tail, CLASS_KINDS)
        if len(local) == 1:
            return Target.of_sym(local[0], "inferred")
        repo = [
            s
            for s in self.ctx.symbols_named(tail)
            if s.kind in CLASS_KINDS and self.ctx.file_language(s.file_id) in CFAM
        ]
        if len(repo) == 1:
            return Target.of_sym(repo[0], "inferred", "unique name match in the repository")
        if not repo:
            return (
                Target.of_external(name.split("::", 1)[0], "system")
                if "::" in name
                else Target.none(f"type {name!r} not found")
            )
        return Target.none(f"{len(repo)} types named {tail!r}; ambiguous", (r.qn for r in repo))

    def _call(
        self,
        row: FileRow,
        syms: list[SymRow],
        facts: object,
        hood: list[int],
        name: str,
        receiver: str | None,
        kind: str,
        enclosing: int | None,
        argc: int | None,
        has_system: bool,
        reason: str | None,
    ) -> Target | None:
        if kind == "dynamic":
            return Target.none(reason or "call through a function pointer")
        if kind == "self" and row.facts is not None:
            cls = enclosing_class(syms, row.facts, enclosing)
            if (
                cls is None
                and enclosing is not None
                and enclosing < len(syms)
                and syms[enclosing].fact.receiver
            ):
                found = self._defs(hood, syms[enclosing].fact.receiver or "", CLASS_KINDS)
                cls = found[0] if len(found) == 1 else None
            if cls is not None:
                methods = self._pick(
                    [
                        c
                        for c in self.ctx.symbols_named(name)
                        if c.parent_id == cls.id and c.kind in FUNC_KINDS
                    ],
                    argc,
                )
                if len(methods) == 1:
                    return Target.of_sym(methods[0], "confirmed")
        if kind == "new":
            t = self._type(hood, name)
            if t.sym is not None and not self._visible(row, t.sym):
                t = Target.none(f"type {name!r} is not declared in an included file")
            return None if t.kind == "external" or (t.kind == "none" and has_system) else t
        if kind == "scoped" and receiver is not None:
            if receiver.split("::", 1)[0] == "std":
                return None
            owner_t = self._type(hood, receiver)
            if owner_t.sym is not None and self._visible(row, owner_t.sym):
                owner_id = owner_t.sym.id
                methods = self._pick(
                    [c for c in self.ctx.symbols_named(name) if c.parent_id == owner_id], argc
                )
                if len(methods) == 1:
                    return Target.of_sym(methods[0], "inferred")
        kinds = FUNC_KINDS if kind != "bare" else frozenset({"function"})
        own = self._pick(self._defs([row.id], name, kinds), argc)
        if kind == "bare" and len(own) == 1:
            return Target.of_sym(own[0], "confirmed")
        near = self._pick(self._defs(hood, name, kinds), argc)
        if len(near) == 1:
            return Target.of_sym(near[0], "inferred", "defined in an included file")
        repo = self._pick(
            [
                s
                for s in self.ctx.symbols_named(name)
                if s.kind in kinds
                and self.ctx.file_language(s.file_id) in CFAM
                and self._visible(row, s)
            ],
            argc,
        )
        if len(repo) == 1:
            return Target.of_sym(repo[0], "inferred", "unique name match in the repository")
        if not repo:
            if has_system or kind != "bare":
                return None  # most likely a library call
            return Target.none(f"no definition named {name!r} found")
        return Target.none(
            f"{len(repo)} definitions named {name!r}; ambiguous", (r.qn for r in repo)
        )


def resolve_c(ctx: Lookup, row: FileRow) -> list[EdgeOut]:
    resolver: CResolver = ctx.memo(("c-resolver",), lambda: CResolver(ctx))
    return resolver.resolve_file(row)
