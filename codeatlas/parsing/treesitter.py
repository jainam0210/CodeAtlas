"""Generic tree-sitter extraction driven by per-language query files (SPEC §6.1).

Each language directory under ``queries/`` holds ``symbols.scm``, ``imports.scm``,
``calls.scm`` and ``inheritance.scm``. Capture conventions:

* ``symbols.scm``: ``@definition.<kind>`` on the definition node and ``@name`` on its
  name; ``@scope`` + ``@scope.name`` for blocks that qualify names without being symbols
  (Rust ``impl``). When two patterns capture the same node, the earlier pattern wins.
* ``imports.scm``: ``@import`` on each import-like node (the adapter interprets it).
* ``calls.scm``: ``@call`` on the call node and ``@callee`` on the callee expression.
* ``inheritance.scm``: ``@class`` on the type definition and ``@base.inherits`` /
  ``@base.implements`` on each base; or ``@impl`` + ``@impl.type`` for detached
  implementations (Rust ``impl Trait for Type``).

An :class:`Adapter` subclass supplies the language-specific interpretation.
"""

from __future__ import annotations

import functools
import hashlib
import re
from collections.abc import Callable
from dataclasses import dataclass
from pathlib import Path

import tree_sitter_language_pack as tslp
from tree_sitter import Node, Parser, Query, QueryCursor

from codeatlas.parsing.facts import (
    BaseRef,
    CallFact,
    FileFacts,
    ImplFact,
    ImportFact,
    SymbolFact,
)

QUERY_DIR = Path(__file__).resolve().parent / "queries"
QUERY_KINDS = ("symbols", "imports", "calls", "inheritance")
CLASS_KINDS = frozenset({"class", "interface", "struct", "enum", "trait"})
MAX_SIGNATURE = 300
MAX_DOCSTRING = 4000
_WS = re.compile(r"\s+")


@functools.cache
def get_parser(grammar: str) -> Parser:
    return tslp.get_parser(grammar)  # type: ignore[arg-type]


@functools.cache
def load_query(query_dir: str, grammar: str, kind: str) -> Query | None:
    path = QUERY_DIR / query_dir / f"{kind}.scm"
    text = path.read_text("utf-8")
    if not text.strip() or all(
        line.strip().startswith(";") or not line.strip() for line in text.splitlines()
    ):
        return None
    return Query(tslp.get_language(grammar), text)  # type: ignore[arg-type]


def text_of(node: Node | None) -> str:
    if node is None or node.text is None:
        return ""
    return node.text.decode("utf-8", "replace")


def collapse(text: str, limit: int = MAX_SIGNATURE) -> str:
    out = _WS.sub(" ", text).strip()
    return out if len(out) <= limit else out[: limit - 1] + "…"


def node_key(node: Node) -> tuple[int, int, str]:
    return (node.start_byte, node.end_byte, node.type)


def span_hash(source: bytes, node: Node) -> str:
    return hashlib.sha256(source[node.start_byte : node.end_byte]).hexdigest()[:16]


def string_value(node: Node | None) -> str | None:
    """Literal value of a string node (quotes and escapes not interpreted)."""
    if node is None:
        return None
    if node.type in ("string_fragment", "string_content", "interpreted_string_literal_content"):
        return text_of(node)
    frags = [
        c
        for c in node.named_children
        if c.type
        in (
            "string_fragment",
            "string_content",
            "interpreted_string_literal_content",
            "escape_sequence",
        )
    ]
    if frags:
        return "".join(text_of(c) for c in frags)
    raw = text_of(node)
    if len(raw) >= 2 and raw[0] in "\"'`" and raw[-1] == raw[0]:
        return raw[1:-1]
    return None


@dataclass(slots=True)
class Def:
    node: Node
    name: str
    kind: str  # symbol kind, or "scope"
    scope_name: str | None = None
    name_node: Node | None = None
    index: int | None = None  # index into FileFacts.symbols (None for scopes)
    parent_def: Def | None = None


def clean_comment(text: str) -> str:
    lines = []
    for raw in text.splitlines():
        line = raw.strip()
        for prefix in ("/**", "/*!", "/*", "///", "//!", "//", "#"):
            if line.startswith(prefix):
                line = line[len(prefix) :]
                break
        if line.endswith("*/"):
            line = line[:-2]
        line = line.strip()
        if line.startswith("*"):
            line = line[1:].strip()
        lines.append(line)
    out = "\n".join(lines).strip()
    return out[:MAX_DOCSTRING]


class Adapter:
    """Language hooks for :func:`extract`. Subclasses override what differs."""

    language = ""
    query_dir = ""
    sep = "."
    #: Append ``#<arity>`` to overloaded names (SPEC §6.3: Java, Kotlin, C++).
    overloads = False
    comment_types: frozenset[str] = frozenset({"comment", "line_comment", "block_comment"})

    # -- naming --------------------------------------------------------------------
    def module_name(self, path: str, context: dict[str, str]) -> str:
        return path.rsplit(".", 1)[0] if "." in path.rsplit("/", 1)[-1] else path

    def module_from_tree(self, root: Node, module: str) -> str:
        """Languages whose module name is declared in the file (Java/Kotlin packages)."""
        return module

    def name_text(self, name_node: Node) -> str:
        return text_of(name_node)

    def refine_kind(self, kind: str, node: Node, name: str, parent: Def | None) -> str | None:
        """Final symbol kind, or None to drop the definition."""
        if kind == "function" and parent is not None and parent.kind in CLASS_KINDS:
            return "method"
        return kind

    def receiver(self, node: Node, name_node: Node) -> tuple[str, str] | None:
        """For methods declared outside their type: (type name, method name)."""
        return None

    def receiver_is_method(self, receiver_type: str, facts: FileFacts) -> bool:
        """Whether a definition attached to ``receiver_type`` is a method."""
        return True

    def exported(self, node: Node, name: str, kind: str, parent: SymbolFact | None) -> bool:
        return True

    def decorators(self, node: Node) -> list[str]:
        return []

    # -- details ---------------------------------------------------------------------
    def doc_anchor(self, node: Node) -> Node:
        """The node whose preceding comments document ``node`` (e.g. an export wrapper)."""
        return node

    def docstring(self, node: Node) -> str | None:
        anchor = self.doc_anchor(node)
        comments: list[Node] = []
        prev = anchor.prev_named_sibling
        expected_row = anchor.start_point.row
        while prev is not None and prev.type in self.comment_types:
            if prev.end_point.row < expected_row - 1:
                break
            comments.append(prev)
            expected_row = prev.start_point.row
            prev = prev.prev_named_sibling
        if not comments:
            return None
        text = "\n".join(clean_comment(text_of(c)) for c in reversed(comments)).strip()
        return text or None

    def signature(self, node: Node) -> str | None:
        body = node.child_by_field_name("body")
        if body is not None:
            head = node.text[: body.start_byte - node.start_byte] if node.text else b""
            return collapse(head.decode("utf-8", "replace")) or None
        first = text_of(node).split("\n", 1)[0]
        return collapse(first) or None

    def arity(self, node: Node) -> int | None:
        params = node.child_by_field_name("parameters")
        if params is None:
            decl = node.child_by_field_name("declarator")
            while decl is not None and params is None:
                params = decl.child_by_field_name("parameters")
                decl = decl.child_by_field_name("declarator")
        if params is None:
            return None
        return sum(1 for c in params.named_children if c.type not in self.comment_types)

    def params(self, node: Node) -> list[str] | None:
        """Parameter types as :attr:`SymbolFact.params`, where calls are matched by them."""
        return None

    # -- relationships -----------------------------------------------------------------
    def imports(self, node: Node) -> list[ImportFact]:
        return []

    def call(self, call_node: Node, callee: Node) -> CallFact | None:
        return None

    def base_name(self, node: Node) -> str | None:
        return collapse(text_of(node), 200) or None

    def base_relation(self, node: Node, relation: str) -> str:
        return relation

    def post(
        self,
        root: Node,
        source: bytes,
        facts: FileFacts,
        defs: list[Def],
        enclosing: Callable[[Node], int | None],
    ) -> None:
        """Package, exports, assignments, endpoints, entry points. ``enclosing`` maps a
        node to the index of the innermost symbol containing it."""


class _Extraction:
    def __init__(self, adapter: Adapter, grammar: str, source: bytes, facts: FileFacts):
        self.a = adapter
        self.grammar = grammar
        self.source = source
        self.facts = facts
        self.by_key: dict[tuple[int, int, str], Def] = {}

    def query(self, kind: str) -> Query | None:
        return load_query(self.a.query_dir, self.grammar, kind)

    def enclosing(self, node: Node) -> int | None:
        cur = node.parent
        while cur is not None:
            d = self.by_key.get(node_key(cur))
            if (
                d is not None
                and d.index is not None
                and self.facts.symbols[d.index].kind not in ("variable", "constant")
            ):
                return d.index
            cur = cur.parent
        return None

    def run(self, root: Node) -> list[Def]:
        defs = self._collect_defs(root)
        self._build_symbols(defs)
        self._calls(root)
        self._imports(root)
        self._inheritance(root)
        return defs

    def _collect_defs(self, root: Node) -> list[Def]:
        q = self.query("symbols")
        if q is None:
            return []
        found: dict[tuple[int, int, str], tuple[int, Def]] = {}
        for pattern, caps in QueryCursor(q).matches(root):
            def_node: Node | None = None
            kind = ""
            name_node: Node | None = None
            for cap, nodes in caps.items():
                if cap.startswith("definition."):
                    def_node, kind = nodes[0], cap.split(".", 1)[1]
                elif cap == "scope":
                    def_node, kind = nodes[0], "scope"
                elif cap in ("name", "scope.name"):
                    name_node = nodes[0]
            if def_node is None or name_node is None:
                continue
            key = node_key(def_node)
            if key in found and found[key][0] <= pattern:
                continue
            if kind == "scope":
                d = Def(def_node, "", "scope", scope_name=self.a.base_name(name_node))
            else:
                d = Def(def_node, self.a.name_text(name_node), kind, name_node=name_node)
            found[key] = (pattern, d)
        ordered = sorted(
            (d for _, d in found.values()), key=lambda d: (d.node.start_byte, -d.node.end_byte)
        )
        stack: list[Def] = []
        for d in ordered:
            while stack and not (
                stack[-1].node.start_byte <= d.node.start_byte
                and d.node.end_byte <= stack[-1].node.end_byte
            ):
                stack.pop()
            d.parent_def = stack[-1] if stack else None
            stack.append(d)
        self.by_key = {node_key(d.node): d for d in ordered}
        return ordered

    def _build_symbols(self, defs: list[Def]) -> None:
        facts = self.facts
        a = self.a
        for d in defs:
            if d.kind == "scope":
                continue
            parent = d.parent_def
            while parent is not None and parent.kind != "scope" and parent.index is None:
                parent = parent.parent_def
            sym_parent = parent if parent is not None and parent.index is not None else None
            kind = a.refine_kind(d.kind, d.node, d.name, sym_parent)
            if kind is None:
                continue
            receiver = a.receiver(d.node, d.name_node) if d.name_node is not None else None
            name = d.name
            prefix_parts: list[str] = []
            cur = d.parent_def
            while cur is not None:
                if cur.kind == "scope":
                    if cur.scope_name:
                        prefix_parts.append(cur.scope_name)
                elif cur.index is not None:
                    prefix_parts.append(facts.symbols[cur.index].name)
                cur = cur.parent_def
            prefix_parts.reverse()
            recv_type: str | None = None
            if receiver is not None:
                recv_type, name = receiver
                prefix_parts.append(recv_type)
                if kind == "function" and a.receiver_is_method(recv_type, facts):
                    kind = "method"
            elif d.parent_def is not None and d.parent_def.kind == "scope":
                recv_type = d.parent_def.scope_name
                if kind == "function":
                    kind = "method"
            qn = a.sep.join([p for p in [facts.module, *prefix_parts, name] if p])
            parent_index = sym_parent.index if sym_parent is not None else None
            if recv_type is not None:
                owner = next(
                    (
                        i
                        for i, s in enumerate(facts.symbols)
                        if s.name == recv_type.rsplit(a.sep, 1)[-1] and s.kind in CLASS_KINDS
                    ),
                    None,
                )
                if owner is not None:
                    parent_index = owner
            parent_fact = facts.symbols[parent_index] if parent_index is not None else None
            node = d.node
            sym = SymbolFact(
                name=name,
                qualified_name=qn,
                kind=kind,
                parent=parent_index,
                start_line=node.start_point.row + 1,
                start_col=node.start_point.column,
                end_line=node.end_point.row + 1,
                end_col=node.end_point.column,
                signature=a.signature(node),
                docstring=a.docstring(node),
                decorators=a.decorators(node),
                exported=a.exported(node, name, kind, parent_fact),
                content_hash=span_hash(self.source, node),
                receiver=recv_type,
                arity=a.arity(node) if kind in ("function", "method") else None,
                params=a.params(node) if kind in ("function", "method") else None,
            )
            d.index = len(facts.symbols)
            facts.symbols.append(sym)
        if a.overloads:
            groups: dict[tuple[int | None, str, str | None], list[SymbolFact]] = {}
            for s in facts.symbols:
                if s.kind in ("function", "method"):
                    groups.setdefault((s.parent, s.name, s.receiver), []).append(s)
            for members in groups.values():
                if len(members) > 1:
                    for s in members:
                        s.qualified_name = f"{s.qualified_name}#{s.arity or 0}"

    def _calls(self, root: Node) -> None:
        q = self.query("calls")
        if q is None:
            return
        seen: set[tuple[int, int, str]] = set()
        for _, caps in QueryCursor(q).matches(root):
            call = caps.get("call", [None])[0]
            callee = caps.get("callee", [None])[0]
            if call is None or callee is None or node_key(call) in seen:
                continue
            seen.add(node_key(call))
            fact = self.a.call(call, callee)
            if fact is None:
                continue
            fact.enclosing = self.enclosing(call)
            fact.line = call.start_point.row + 1
            fact.col = call.start_point.column
            self.facts.calls.append(fact)
        self.facts.calls.sort(key=lambda c: (c.line, c.col, c.callee))

    def _imports(self, root: Node) -> None:
        q = self.query("imports")
        if q is None:
            return
        seen: set[tuple[int, int, str]] = set()
        for _, caps in QueryCursor(q).matches(root):
            for node in caps.get("import", []):
                if node_key(node) in seen:
                    continue
                seen.add(node_key(node))
                for imp in self.a.imports(node):
                    imp.enclosing = self.enclosing(node)
                    self.facts.imports.append(imp)
        self.facts.imports.sort(key=lambda i: (i.line, i.module))

    def _inheritance(self, root: Node) -> None:
        q = self.query("inheritance")
        if q is None:
            return
        for _, caps in QueryCursor(q).matches(root):
            impl = caps.get("impl", [None])[0]
            if impl is not None:
                target = self.a.base_name(caps["impl.type"][0])
                trait = self.a.base_name(caps["impl.trait"][0])
                if target and trait:
                    line = impl.start_point.row + 1
                    self.facts.impls.append(ImplFact(target, BaseRef(trait, "implements", line)))
                continue
            cls = caps.get("class", [None])[0]
            if cls is None:
                continue
            d = self.by_key.get(node_key(cls))
            if d is None or d.index is None:
                continue
            sym = self.facts.symbols[d.index]
            for cap, nodes in caps.items():
                if not cap.startswith("base."):
                    continue
                default = "implements" if cap == "base.implements" else "inherits"
                for node in nodes:
                    name = self.a.base_name(node)
                    relation = self.a.base_relation(node, default)
                    if name and not any(b.name == name for b in sym.bases):
                        sym.bases.append(
                            BaseRef(name, relation, node.start_point.row + 1)  # type: ignore[arg-type]
                        )


def extract(adapter: Adapter, grammar: str, path: str, source: bytes, module: str) -> FileFacts:
    """Parse ``source`` with ``grammar`` and extract facts with ``adapter``."""
    tree = get_parser(grammar).parse(source)
    root = tree.root_node
    facts = FileFacts(path=path, language=adapter.language, module=module)
    facts.module = adapter.module_from_tree(root, module)
    ex = _Extraction(adapter, grammar, source, facts)
    defs = ex.run(root)
    adapter.post(root, source, facts, defs, ex.enclosing)
    if root.has_error:
        facts.parse_status = "partial"
        facts.parse_error = _first_error(root)
    return facts


def _first_error(root: Node) -> str:
    stack = [root]
    while stack:
        node = stack.pop()
        if node.is_error or node.is_missing:
            kind = "missing" if node.is_missing else "unexpected"
            return f"syntax error ({kind} {node.type!r}) at line {node.start_point.row + 1}"
        if node.has_error:
            stack.extend(reversed(node.children))
    return "syntax error"
