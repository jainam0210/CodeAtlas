"""tree-sitter adapter for Python, used only as the fallback when ``ast`` fails."""

from __future__ import annotations

from tree_sitter import Node

from codeatlas.parsing.facts import CallFact, ImportedName, ImportFact, ReceiverKind, SymbolFact
from codeatlas.parsing.treesitter import CLASS_KINDS, Adapter, clean_comment, string_value, text_of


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

    def call(self, call_node: Node, callee: Node) -> CallFact | None:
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
