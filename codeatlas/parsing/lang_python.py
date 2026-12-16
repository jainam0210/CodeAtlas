"""tree-sitter adapter for Python, used only as the fallback when ``ast`` fails."""

from __future__ import annotations

from collections.abc import Callable

from tree_sitter import Node

from codeatlas.parsing.facts import (
    CallFact,
    FileFacts,
    ImportedName,
    ImportFact,
    ReceiverKind,
    SymbolFact,
)
from codeatlas.parsing.treesitter import (
    CLASS_KINDS,
    Adapter,
    Def,
    clean_comment,
    string_value,
    text_of,
)


def _dotted(node: Node | None) -> str | None:
    if node is None:
        return None
    if node.type in ("identifier", "dotted_name"):
        return text_of(node)
    if node.type == "attribute":
        obj = _dotted(node.child_by_field_name("object"))
        attr = text_of(node.child_by_field_name("attribute"))
        return f"{obj}.{attr}" if obj else None
    return None


#: Nodes with a scope of their own inside a function.
SCOPES = frozenset({"function_definition", "class_definition", "lambda"})
COMPREHENSIONS = frozenset(
    {"list_comprehension", "set_comprehension", "dictionary_comprehension", "generator_expression"}
)


CAPTURES = ("identifier", "dotted_name")


def _targets(node: Node | None) -> set[str]:
    """Names that a parameter list or an assignment target binds."""
    if node is None or node.type in ("attribute", "subscript", "type"):
        return set()
    if node.type == "identifier":
        return {text_of(node)}
    if node.type in ("default_parameter", "typed_default_parameter"):
        return _targets(node.child_by_field_name("name"))
    return {name for child in node.named_children for name in _targets(child)}


def _bound_names(function: Node) -> tuple[set[str], set[str]]:
    """The tree-sitter counterpart of ``python_ast._bound_names``: names bound by parameter
    or assignment, and names declared ``global``."""
    names = _targets(function.child_by_field_name("parameters"))
    declared: dict[str, set[str]] = {"global_statement": set(), "nonlocal_statement": set()}
    body = function.child_by_field_name("body")
    stack = [(body, False)] if body is not None else []
    while stack:
        node, comprehension = stack.pop()
        if node.type in SCOPES:
            continue
        if node.type in declared:
            declared[node.type] |= {text_of(c) for c in node.named_children}
        elif node.type == "named_expression":
            names |= _targets(node.child_by_field_name("name"))
        elif comprehension:
            pass  # its variables are its own, except for `:=`
        elif node.type in ("assignment", "augmented_assignment", "for_statement"):
            names |= _targets(node.child_by_field_name("left"))
        elif node.type in ("as_pattern_target", "delete_statement"):
            names |= _targets(node)
        elif node.type == "except_clause":
            names |= _targets(node.child_by_field_name("alias"))
        elif node.type in ("case_pattern", "splat_pattern", "keyword_pattern"):
            # `case name:` binds, `case a.b:` does not. In `Class(key=name)` the key is an
            # identifier and the bound name is not.
            kinds = ("dotted_name",) if node.type == "keyword_pattern" else CAPTURES
            for child in node.named_children:
                if child.type in kinds and "." not in text_of(child):
                    names.add(text_of(child))
        elif node.type == "as_pattern" and node.named_children[0].type == "case_pattern":
            names |= _targets(node.named_children[-1])
        inside = comprehension or node.type in COMPREHENSIONS
        stack.extend((child, inside) for child in node.named_children)
    global_names = declared["global_statement"]
    return names - global_names - declared["nonlocal_statement"], global_names


def _expression_names(node: Node) -> set[str]:
    """Variables of the lambdas and comprehensions around an expression."""
    names: set[str] = set()
    cur = node.parent
    while cur is not None and cur.type not in ("function_definition", "class_definition"):
        if cur.type == "lambda":
            names |= _targets(cur.child_by_field_name("parameters"))
        elif cur.type in COMPREHENSIONS:
            for child in cur.named_children:
                if child.type == "for_in_clause":
                    names |= _targets(child.child_by_field_name("left"))
        cur = cur.parent
    return names


class PythonAdapter(Adapter):
    language = "python"
    query_dir = "python"

    def refine_kind(self, kind: str, node: Node, name: str, parent: object) -> str | None:
        refined = super().refine_kind(kind, node, name, parent)  # type: ignore[arg-type]
        if refined == "variable" and name.isupper():
            return "constant"
        return refined

    def exported(self, node: Node, name: str, kind: str, parent: SymbolFact | None) -> bool:
        if name.startswith("_") and not (name.startswith("__") and name.endswith("__")):
            return False
        return parent is None or (parent.exported and parent.kind in CLASS_KINDS)

    def doc_anchor(self, node: Node) -> Node:
        return node.parent if node.parent and node.parent.type == "decorated_definition" else node

    def docstring(self, node: Node) -> str | None:
        body = node.child_by_field_name("body")
        if body is not None and body.named_children:
            first = body.named_children[0]
            if first.type == "expression_statement" and first.named_children:
                first = first.named_children[0]
            if first.type == "string":
                value = string_value(first)
                return clean_comment(value) if value else None
        return None

    def decorators(self, node: Node) -> list[str]:
        parent = node.parent
        if parent is None or parent.type != "decorated_definition":
            return []
        return [
            text_of(c).lstrip("@").strip() for c in parent.named_children if c.type == "decorator"
        ]

    def imports(self, node: Node) -> list[ImportFact]:
        line = node.start_point.row + 1
        if node.type == "import_statement":
            out = []
            for child in node.children_by_field_name("name"):
                if child.type == "aliased_import":
                    name = text_of(child.child_by_field_name("name"))
                    alias = text_of(child.child_by_field_name("alias")) or None
                    out.append(ImportFact(module=name, kind="import", line=line, alias=alias))
                else:
                    out.append(ImportFact(module=text_of(child), kind="import", line=line))
            return out
        module_node = node.child_by_field_name("module_name")
        level = 0
        module = ""
        if module_node is not None and module_node.type == "relative_import":
            for c in module_node.named_children:
                if c.type == "import_prefix":
                    level = text_of(c).count(".")
                elif c.type == "dotted_name":
                    module = text_of(c)
        else:
            module = text_of(module_node)
        names: list[ImportedName] = []
        for child in node.children_by_field_name("name"):
            if child.type == "aliased_import":
                names.append(
                    ImportedName(
                        text_of(child.child_by_field_name("name")),
                        text_of(child.child_by_field_name("alias")) or None,
                    )
                )
            else:
                names.append(ImportedName(text_of(child)))
        wildcard = any(c.type == "wildcard_import" for c in node.named_children)
        if wildcard:
            names = [ImportedName("*")]
        return [
            ImportFact(
                module=module, kind="from", line=line, names=names, level=level, wildcard=wildcard
            )
        ]

    def post(
        self,
        root: Node,
        source: bytes,
        facts: FileFacts,
        defs: list[Def],
        enclosing: Callable[[Node], int | None],
    ) -> None:
        # Only names that are looked up, as in `extract_python`.
        looked_up = {c.callee for c in facts.calls if c.receiver_kind != "self"}
        looked_up |= {b.name for s in facts.symbols for b in s.bases}
        heads = {text.split(".", 1)[0] for text in looked_up}
        for d in defs:
            if d.index is not None and d.node.type == "function_definition":
                names, global_names = _bound_names(d.node)
                facts.symbols[d.index].locals = sorted(names & heads)
                facts.symbols[d.index].globals = sorted(global_names)

    def call(self, call_node: Node, callee: Node) -> CallFact | None:
        fact = self._call(callee)
        fact.shadowed = fact.callee.split(".", 1)[0] in _expression_names(call_node)
        return fact

    def _call(self, callee: Node) -> CallFact:
        if callee.type == "identifier":
            name = text_of(callee)
            return CallFact(name, name, None, "bare", None, 0)
        if callee.type == "attribute":
            attr = text_of(callee.child_by_field_name("attribute"))
            obj = callee.child_by_field_name("object")
            if obj is not None and obj.type == "call":
                fn = obj.child_by_field_name("function")
                if fn is not None and text_of(fn) == "super":
                    return CallFact(f"super().{attr}", attr, "super()", "super", None, 0)
            receiver = _dotted(obj)
            if receiver is not None:
                root = receiver.split(".", 1)[0]
                kind: ReceiverKind = "self" if root in ("self", "cls") else "object"
                return CallFact(f"{receiver}.{attr}", attr, receiver, kind, None, 0)
            text = " ".join(text_of(obj).split())[:80]
            return CallFact(f"{text}.{attr}", attr, text, "object", None, 0)
        text = " ".join(text_of(callee).split())[:80]
        return CallFact(
            text, text, None, "dynamic", None, 0, reason="callee is a computed expression"
        )


PYTHON_ADAPTER = PythonAdapter()
