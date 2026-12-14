"""tree-sitter adapters for TypeScript (incl. TSX) and JavaScript (incl. JSX)."""

from __future__ import annotations

import functools
import re
from collections.abc import Callable

import tree_sitter_language_pack as tslp
from tree_sitter import Node, Query, QueryCursor

from codeatlas.parsing.facts import (
    AssignFact,
    CallFact,
    EndpointFact,
    ExportFact,
    FileFacts,
    ImportedName,
    ImportFact,
    SymbolFact,
)
from codeatlas.parsing.modules import ts_module
from codeatlas.parsing.treesitter import (
    CLASS_KINDS,
    Adapter,
    Def,
    collapse,
    string_value,
    text_of,
)

HTTP_METHODS = frozenset({"get", "post", "put", "delete", "patch", "head", "options", "all"})
NEXT_METHODS = frozenset({"GET", "POST", "PUT", "DELETE", "PATCH", "HEAD", "OPTIONS"})
JS_WEB_FRAMEWORKS = ("express", "fastify", "koa", "@koa/router", "koa-router", "hono", "restify")
_NEXT_APP_ROUTE = re.compile(r"(?:^|/)app/(.*?)/?route\.[cm]?[jt]sx?$")
_NEXT_PAGES_API = re.compile(r"(?:^|/)pages/(api/.*?)(?:/index)?\.[cm]?[jt]sx?$")
_SIMPLE = frozenset({"identifier", "this", "super", "property_identifier", "member_expression"})

_ROUTE_QUERY = """
(call_expression
  function: (member_expression object: (_) @obj property: (property_identifier) @method)
  arguments: (arguments . [(string) (template_string)] @path)) @call
"""


@functools.cache
def _route_query(grammar: str) -> Query:
    return Query(tslp.get_language(grammar), _ROUTE_QUERY)  # type: ignore[arg-type]


def member_text(node: Node | None) -> str | None:
    """``a.b.c`` for identifier/this/member chains (optional chaining normalized)."""
    if node is None:
        return None
    if node.type in ("identifier", "this", "super", "property_identifier", "type_identifier"):
        return text_of(node)
    if node.type == "member_expression":
        obj = member_text(node.child_by_field_name("object"))
        prop = text_of(node.child_by_field_name("property"))
        return f"{obj}.{prop}" if obj and prop else None
    if node.type == "nested_identifier":
        return text_of(node).replace(" ", "")
    if node.type == "non_null_expression" and node.named_children:
        return member_text(node.named_children[0])
    return None


def _exported_ancestor(node: Node) -> bool:
    cur: Node | None = node.parent
    for _ in range(3):
        if cur is None:
            return False
        if cur.type == "export_statement":
            return True
        if cur.type not in ("lexical_declaration", "variable_declaration", "variable_declarator"):
            return False
        cur = cur.parent
    return False


class TypeScriptAdapter(Adapter):
    language = "typescript"
    query_dir = "typescript"
    grammar_for_routes = "typescript"

    def module_name(self, path: str, context: dict[str, str]) -> str:
        return ts_module(path)

    def name_text(self, name_node: Node) -> str:
        value = string_value(name_node) if name_node.type == "string" else None
        return value if value is not None else text_of(name_node)

    def refine_kind(self, kind: str, node: Node, name: str, parent: Def | None) -> str | None:
        if kind == "variable":
            decl = node.parent
            is_const = decl is not None and text_of(decl).startswith("const")
            return "constant" if is_const and name.isupper() else "variable"
        if kind == "function" and parent is not None and parent.kind in CLASS_KINDS:
            return "method"
        return kind

    def exported(self, node: Node, name: str, kind: str, parent: SymbolFact | None) -> bool:
        if parent is not None:
            if not parent.exported or name.startswith("#"):
                return False
            return not any(
                c.type == "accessibility_modifier" and text_of(c) in ("private", "protected")
                for c in node.children
            )
        return _exported_ancestor(node)

    def doc_anchor(self, node: Node) -> Node:
        cur = node
        while cur.parent is not None and cur.parent.type in (
            "export_statement",
            "lexical_declaration",
            "variable_declaration",
        ):
            cur = cur.parent
        if node.type == "variable_declarator" and cur is node and node.parent is not None:
            cur = node.parent
        return cur

    def decorators(self, node: Node) -> list[str]:
        out = [text_of(c).lstrip("@") for c in node.children if c.type == "decorator"]
        prev = node.prev_named_sibling
        while prev is not None and prev.type == "decorator":
            out.insert(0, text_of(prev).lstrip("@"))
            prev = prev.prev_named_sibling
        return [collapse(d, 200) for d in out]

    def signature(self, node: Node) -> str | None:
        if node.type == "variable_declarator":
            value = node.child_by_field_name("value")
            name = text_of(node.child_by_field_name("name"))
            if value is not None and value.type in ("arrow_function", "function_expression"):
                params = text_of(value.child_by_field_name("parameters"))
                ret = text_of(value.child_by_field_name("return_type"))
                return collapse(f"{name}{params}{ret}")
            return collapse(text_of(node).split("\n", 1)[0])
        return super().signature(node)

    def arity(self, node: Node) -> int | None:
        if node.type in ("variable_declarator", "public_field_definition", "field_definition"):
            value = node.child_by_field_name("value")
            if value is not None:
                params = value.child_by_field_name("parameters")
                if params is not None:
                    return len(params.named_children)
            return None
        return super().arity(node)

    # -- imports -----------------------------------------------------------------------
    def imports(self, node: Node) -> list[ImportFact]:
        line = node.start_point.row + 1
        if node.type == "call_expression":
            return self._require(node, line)
        source = string_value(node.child_by_field_name("source"))
        if node.type == "import_statement":
            require = next(
                (c for c in node.named_children if c.type == "import_require_clause"), None
            )
            if require is not None:
                alias = next(
                    (text_of(c) for c in require.named_children if c.type == "identifier"), None
                )
                spec = string_value(require.child_by_field_name("source")) or ""
                return [ImportFact(module=spec, kind="require", line=line, alias=alias)]
            if source is None:
                return []
            type_only = any(not c.is_named and c.type == "type" for c in node.children)
            fact = ImportFact(module=source, kind="import", line=line, type_only=type_only)
            clause = next((c for c in node.named_children if c.type == "import_clause"), None)
            if clause is not None:
                for c in clause.named_children:
                    if c.type == "identifier":
                        fact.names.append(ImportedName("default", text_of(c)))
                    elif c.type == "namespace_import":
                        ident = next((x for x in c.named_children if x.type == "identifier"), None)
                        fact.alias = text_of(ident) or None
                    elif c.type == "named_imports":
                        for spec_node in c.named_children:
                            if spec_node.type != "import_specifier":
                                continue
                            name = text_of(spec_node.child_by_field_name("name"))
                            alias = text_of(spec_node.child_by_field_name("alias")) or None
                            fact.names.append(ImportedName(name, alias))
            return [fact]
        if node.type == "export_statement" and source is not None:
            fact = ImportFact(module=source, kind="reexport", line=line)
            clause = next((c for c in node.named_children if c.type == "export_clause"), None)
            ns = next((c for c in node.named_children if c.type == "namespace_export"), None)
            if clause is not None:
                for spec_node in clause.named_children:
                    if spec_node.type != "export_specifier":
                        continue
                    name = text_of(spec_node.child_by_field_name("name"))
                    alias = text_of(spec_node.child_by_field_name("alias")) or None
                    fact.names.append(ImportedName(name, alias))
            elif ns is not None:
                ident = next((x for x in ns.named_children), None)
                fact.names.append(ImportedName("*", text_of(ident) or None))
            else:
                fact.wildcard = True
                fact.names.append(ImportedName("*"))
            return [fact]
        return []

    def _require(self, node: Node, line: int) -> list[ImportFact]:
        args = node.child_by_field_name("arguments")
        first = args.named_children[0] if args is not None and args.named_children else None
        spec = string_value(first) if first is not None else None
        if spec is None:
            return []
        fn = node.child_by_field_name("function")
        if fn is not None and fn.type == "import":
            return [ImportFact(module=spec, kind="dynamic", line=line)]
        fact = ImportFact(module=spec, kind="require", line=line)
        parent = node.parent
        if parent is not None and parent.type == "variable_declarator":
            target = parent.child_by_field_name("name")
            if target is not None and target.type == "identifier":
                fact.alias = text_of(target)
            elif target is not None and target.type == "object_pattern":
                for c in target.named_children:
                    if c.type == "shorthand_property_identifier_pattern":
                        fact.names.append(ImportedName(text_of(c)))
                    elif c.type == "pair_pattern":
                        key = text_of(c.child_by_field_name("key"))
                        value = text_of(c.child_by_field_name("value"))
                        fact.names.append(ImportedName(key, value if value != key else None))
        return [fact]

    # -- calls -----------------------------------------------------------------------
    def call(self, call_node: Node, callee: Node) -> CallFact | None:
        if call_node.type == "new_expression":
            text = member_text(callee)
            if text is None:
                return None
            name = text.rsplit(".", 1)[-1]
            receiver = text.rsplit(".", 1)[0] if "." in text else None
            return CallFact(text, name, receiver, "new", None, 0)
        if callee.type == "import" or (
            callee.type == "identifier" and text_of(callee) == "require"
        ):
            return None
        if callee.type == "identifier":
            name = text_of(callee)
            return CallFact(name, name, None, "bare", None, 0)
        if callee.type == "member_expression":
            prop = text_of(callee.child_by_field_name("property"))
            obj = callee.child_by_field_name("object")
            receiver = member_text(obj)
            if receiver is not None:
                root = receiver.split(".", 1)[0]
                kind = {"this": "self", "super": "super"}.get(root, "object")
                return CallFact(f"{receiver}.{prop}", prop, receiver, kind, None, 0)  # type: ignore[arg-type]
            text = collapse(text_of(obj), 80)
            return CallFact(f"{text}.{prop}", prop, text, "object", None, 0)
        text = collapse(text_of(callee), 80)
        return CallFact(
            text, text, None, "dynamic", None, 0, reason="callee is a computed expression"
        )

    # -- exports, assignments, endpoints ---------------------------------------------------
    def post(
        self,
        root: Node,
        source: bytes,
        facts: FileFacts,
        defs: list[Def],
        enclosing: Callable[[Node], int | None],
    ) -> None:
        for child in root.named_children:
            if child.type == "export_statement":
                self._export_statement(child, facts)
            elif child.type == "expression_statement" and child.named_children:
                self._commonjs_export(child.named_children[0], facts)
        exported_locals = {e.local for e in facts.exports if e.local}
        for sym in facts.symbols:
            if sym.parent is None and sym.name in exported_locals:
                sym.exported = True
        self._assigns(root, facts, enclosing)
        self._endpoints(root, facts, enclosing)

    def _export_statement(self, node: Node, facts: FileFacts) -> None:
        line = node.start_point.row + 1
        if node.child_by_field_name("source") is not None:
            return  # re-exports are ImportFacts
        is_default = any(not c.is_named and c.type == "default" for c in node.children)
        decl = node.child_by_field_name("declaration")
        value = node.child_by_field_name("value")
        if is_default:
            local: str | None = None
            target = decl or value
            if target is not None:
                name_node = target.child_by_field_name("name")
                if name_node is not None:
                    local = text_of(name_node)
                elif target.type == "identifier":
                    local = text_of(target)
            facts.exports.append(ExportFact("default", local, None, line))
            return
        clause = next((c for c in node.named_children if c.type == "export_clause"), None)
        if clause is not None:
            for spec in clause.named_children:
                if spec.type == "export_specifier":
                    name = text_of(spec.child_by_field_name("name"))
                    alias = text_of(spec.child_by_field_name("alias")) or name
                    facts.exports.append(ExportFact(alias, name, None, line))

    def _commonjs_export(self, expr: Node, facts: FileFacts) -> None:
        if expr.type != "assignment_expression":
            return
        left = member_text(expr.child_by_field_name("left"))
        right = expr.child_by_field_name("right")
        if left is None or right is None:
            return
        line = expr.start_point.row + 1
        if left == "module.exports":
            if right.type == "object":
                for prop in right.named_children:
                    if prop.type == "shorthand_property_identifier":
                        facts.exports.append(ExportFact(text_of(prop), text_of(prop), None, line))
                    elif prop.type == "pair":
                        key = text_of(prop.child_by_field_name("key"))
                        val = prop.child_by_field_name("value")
                        local = (
                            text_of(val) if val is not None and val.type == "identifier" else None
                        )
                        facts.exports.append(ExportFact(key, local, None, line))
            else:
                local = text_of(right) if right.type == "identifier" else None
                if local is None:
                    name_node = right.child_by_field_name("name")
                    local = text_of(name_node) if name_node is not None else None
                facts.exports.append(ExportFact("default", local, None, line))
        elif left.startswith(("exports.", "module.exports.")):
            name = left.rsplit(".", 1)[-1]
            local = text_of(right) if right.type == "identifier" else None
            if local is None:
                name_node = right.child_by_field_name("name")
                local = text_of(name_node) if name_node is not None else None
            facts.exports.append(ExportFact(name, local, None, line))

    def _assigns(
        self, root: Node, facts: FileFacts, enclosing: Callable[[Node], int | None]
    ) -> None:
        stack = [root]
        while stack:
            node = stack.pop()
            if node.type == "variable_declarator":
                value = node.child_by_field_name("value")
                target = node.child_by_field_name("name")
                if (
                    value is not None
                    and value.type == "new_expression"
                    and target is not None
                    and target.type == "identifier"
                ):
                    ctor = member_text(value.child_by_field_name("constructor"))
                    if ctor:
                        facts.assigns.append(
                            AssignFact(
                                text_of(target), ctor, enclosing(node), node.start_point.row + 1
                            )
                        )
            stack.extend(reversed(node.named_children))
        facts.assigns.sort(key=lambda a: (a.line, a.var))

    def _framework(self, facts: FileFacts) -> str:
        modules = {imp.module for imp in facts.imports}
        for name in JS_WEB_FRAMEWORKS:
            if name in modules:
                return name.split("/")[-1]
        return "express"

    def _endpoints(
        self, root: Node, facts: FileFacts, enclosing: Callable[[Node], int | None]
    ) -> None:
        framework: str | None = None
        for _, caps in QueryCursor(_route_query(self.grammar_for_routes)).matches(root):
            method = text_of(caps["method"][0])
            if method not in HTTP_METHODS:
                continue
            path_node = caps["path"][0]
            route = (
                string_value(path_node)
                if path_node.type == "string"
                else text_of(path_node).strip("`")
            )
            if not route or not route.startswith("/"):
                continue
            call = caps["call"][0]
            args = call.child_by_field_name("arguments")
            handler_name: str | None = None
            if args is not None and len(args.named_children) > 1:
                last = args.named_children[-1]
                handler_name = member_text(last)
            framework = framework or self._framework(facts)
            facts.endpoints.append(
                EndpointFact(
                    framework,
                    "ANY" if method == "all" else method.upper(),
                    route,
                    call.start_point.row + 1,
                    enclosing(call) if handler_name is None else None,
                    handler_name,
                )
            )
        self._next_routes(facts)

    def _next_routes(self, facts: FileFacts) -> None:
        app = _NEXT_APP_ROUTE.search(facts.path)
        pages = _NEXT_PAGES_API.search(facts.path)
        if app is not None:
            route = "/" + "/".join(
                seg for seg in app.group(1).split("/") if seg and not seg.startswith("(")
            )
            for i, sym in enumerate(facts.symbols):
                if sym.parent is None and sym.exported and sym.name in NEXT_METHODS:
                    facts.endpoints.append(
                        EndpointFact("nextjs", sym.name, route, sym.start_line, i)
                    )
        elif pages is not None:
            route = "/" + pages.group(1)
            default = next((e for e in facts.exports if e.name == "default"), None)
            handler = next(
                (i for i, s in enumerate(facts.symbols) if default and s.name == default.local),
                None,
            )
            line = default.line if default else 1
            facts.endpoints.append(EndpointFact("nextjs", "ANY", route, line, handler))


class JavaScriptAdapter(TypeScriptAdapter):
    language = "javascript"
    query_dir = "javascript"
    grammar_for_routes = "javascript"


class TsxAdapter(TypeScriptAdapter):
    grammar_for_routes = "tsx"


TYPESCRIPT_ADAPTER = TypeScriptAdapter()
TSX_ADAPTER = TsxAdapter()
JAVASCRIPT_ADAPTER = JavaScriptAdapter()
