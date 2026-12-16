"""tree-sitter adapters for TypeScript (incl. TSX) and JavaScript (incl. JSX)."""

from __future__ import annotations

import re
from collections.abc import Callable
from dataclasses import dataclass, field

from tree_sitter import Node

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
#: Names by which routers are usually passed to the module that registers the routes.
ROUTER_NAMES = frozenset({"app", "router", "server", "fastify"})
ROUTER_TYPES = frozenset(
    {"Express", "Application", "Router", "IRouter", "FastifyInstance", "Koa", "Hono"}
)
_FUNCTION_VALUES = frozenset({"arrow_function", "function_expression", "generator_function"})
_FUNCTIONS = _FUNCTION_VALUES | {
    "function_declaration",
    "generator_function_declaration",
    "method_definition",
}
_BLOCKS = frozenset(
    {"statement_block", "for_statement", "for_in_statement", "switch_body", "catch_clause"}
)
_CLASSES = frozenset({"class_declaration", "abstract_class_declaration"})
_LITERALS = frozenset(
    {"object", "array", "string", "template_string", "number", "true", "false", "null"}
)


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


def required_module(node: Node | None) -> str | None:
    """The specifier of a ``require("...")`` call."""
    if node is None or node.type != "call_expression":
        return None
    if text_of(node.child_by_field_name("function")) != "require":
        return None
    args = node.child_by_field_name("arguments")
    first = args.named_children[0] if args is not None and args.named_children else None
    return string_value(first) if first is not None and first.type == "string" else None


@dataclass(slots=True)
class Declaration:
    #: "definition" (a function or class: a symbol), "import" (``require``) or "value".
    kind: str
    node: Node | None = None  # the initial value, or the type of a parameter


@dataclass(slots=True)
class Scope:
    """A function or block and the names it declares; the program has no parent."""

    parent: Scope | None
    is_function: bool
    names: dict[str, Declaration] = field(default_factory=dict)

    def find(self, name: str) -> tuple[Scope, Declaration] | None:
        scope: Scope | None = self
        while scope is not None:
            if name in scope.names:
                return scope, scope.names[name]
            scope = scope.parent
        return None

    def shadows(self, name: str) -> bool:
        """Whether ``name`` is a local value here: no symbol, import or module variable."""
        found = self.find(name)
        return found is not None and found[0].parent is not None and found[1].kind == "value"


def _pattern_names(node: Node | None) -> list[str]:
    """Names bound by a parameter or destructuring pattern (default values excluded)."""
    if node is None:
        return []
    if node.type in ("identifier", "shorthand_property_identifier_pattern"):
        return [text_of(node)]
    only = {
        "required_parameter": "pattern",
        "optional_parameter": "pattern",
        "assignment_pattern": "left",
        "object_assignment_pattern": "left",
        "pair_pattern": "value",
    }.get(node.type)
    if only is not None:
        return _pattern_names(node.child_by_field_name(only))
    if node.type in ("object_pattern", "array_pattern", "rest_pattern", "formal_parameters"):
        return [name for child in node.named_children for name in _pattern_names(child)]
    return []


def _declarator(node: Node) -> Declaration:
    value = node.child_by_field_name("value")
    if value is not None and value.type in _FUNCTION_VALUES:
        return Declaration("definition", value)
    source = value
    if value is not None and value.type == "member_expression":
        name = node.child_by_field_name("name")
        if name is not None and name.type == "identifier":
            source = value.child_by_field_name("object")
    return Declaration("import" if required_module(source) is not None else "value", value)


def lexical_scopes(root: Node) -> tuple[list[tuple[Node, Scope]], list[tuple[Node, Scope]]]:
    """Every call and every variable declarator of a file with the scope it is in."""
    calls: list[tuple[Node, Scope]] = []
    declarators: list[tuple[Node, Scope]] = []
    stack = [(root, Scope(None, True))]
    while stack:
        node, scope = stack.pop()
        kind = node.type
        if kind in ("call_expression", "new_expression"):
            calls.append((node, scope))
        elif kind in _CLASSES:
            scope.names[text_of(node.child_by_field_name("name"))] = Declaration("definition")
        elif kind == "variable_declarator":
            declarators.append((node, scope))
            owner = scope
            if node.parent is not None and node.parent.type == "variable_declaration":  # var
                while not owner.is_function and owner.parent is not None:
                    owner = owner.parent
            declared = _declarator(node)
            for name in _pattern_names(node.child_by_field_name("name")):
                owner.names[name] = declared
        elif kind in _FUNCTIONS:
            own_name = node.child_by_field_name("name")
            inner = Scope(scope, True)
            if own_name is not None and kind != "method_definition":
                owner = inner if kind in _FUNCTION_VALUES else scope
                owner.names[text_of(own_name)] = Declaration("definition")
            params = node.child_by_field_name("parameters")
            for param in params.named_children if params is not None else ():
                typ = param.child_by_field_name("type")
                for name in _pattern_names(param):
                    inner.names[name] = Declaration("value", typ)
            for name in _pattern_names(node.child_by_field_name("parameter")):
                inner.names[name] = Declaration("value")
            scope = inner
        elif kind in _BLOCKS:
            scope = Scope(scope, False)
            bound = None
            if kind == "catch_clause":
                bound = node.child_by_field_name("parameter")
            elif kind == "for_in_statement" and node.child_by_field_name("kind") is not None:
                bound = node.child_by_field_name("left")
            for name in _pattern_names(bound):
                scope.names[name] = Declaration("value")
        stack.extend((child, scope) for child in reversed(node.named_children))
    return calls, declarators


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
        member = None  # const run = require("./lib").run
        if parent is not None and parent.type == "member_expression":
            member = text_of(parent.child_by_field_name("property"))
            parent = parent.parent
        if parent is not None and parent.type == "variable_declarator":
            target = parent.child_by_field_name("name")
            if target is not None and target.type == "identifier":
                if member:
                    fact.names.append(ImportedName(member, text_of(target)))
                else:
                    fact.alias = text_of(target)
            elif member:
                pass  # destructured from a member: not a binding we can name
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
        calls, declarators = lexical_scopes(root)
        scope_at = {(n.start_point.row + 1, n.start_point.column): s for n, s in calls}
        for fact in facts.calls:
            scope = scope_at.get((fact.line, fact.col))
            fact.shadowed = scope is not None and scope.shadows(fact.callee.split(".", 1)[0])
        self._assigns(declarators, facts, enclosing)
        self._endpoints(calls, facts)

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
        lefts: list[str] = []
        value: Node | None = expr
        while value is not None and value.type == "assignment_expression":
            lefts.append(member_text(value.child_by_field_name("left")) or "")
            value = value.child_by_field_name("right")  # exports = module.exports = value
        if value is None:
            return
        line = expr.start_point.row + 1

        def export(name: str, exported: Node | None) -> None:
            local: str | None = None
            if exported is not None and exported.type == "identifier":
                local = text_of(exported)
            elif exported is not None:
                local = text_of(exported.child_by_field_name("name")) or None
            facts.exports.append(ExportFact(name, local, required_module(exported), line))

        for left in lefts:
            if left == "module.exports" and value.type == "object":
                for prop in value.named_children:
                    if prop.type == "shorthand_property_identifier":
                        facts.exports.append(ExportFact(text_of(prop), text_of(prop), None, line))
                    elif prop.type == "pair":
                        key = prop.child_by_field_name("key")
                        export(
                            string_value(key) or text_of(key) if key is not None else "",
                            prop.child_by_field_name("value"),
                        )
                    elif prop.type == "method_definition":
                        export(text_of(prop.child_by_field_name("name")), prop)
            elif left == "module.exports":
                export("default", value)
                export("module.exports", value)
            elif left.startswith(("exports.", "module.exports.")):
                export(left.rsplit(".", 1)[-1], value)

    def _assigns(
        self,
        declarators: list[tuple[Node, Scope]],
        facts: FileFacts,
        enclosing: Callable[[Node], int | None],
    ) -> None:
        for node, _ in declarators:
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
                        AssignFact(text_of(target), ctor, enclosing(node), node.start_point.row + 1)
                    )
        facts.assigns.sort(key=lambda a: (a.line, a.var))

    def _framework(self, facts: FileFacts) -> str:
        modules = {imp.module for imp in facts.imports}
        for name in JS_WEB_FRAMEWORKS:
            if name in modules:
                return name.split("/")[-1]
        return "express"

    def _is_router(self, node: Node | None, scope: Scope, facts: FileFacts) -> bool | None:
        """Whether a receiver is a web framework's app or router: True if it was created by
        or typed as one, None if only its name says so, False otherwise."""
        if node is None:
            return False
        if node.type == "call_expression":  # express().get(...), app.get(...).get(...)
            created = self._created_by(node, scope, facts)
            if created is not None:
                return created in JS_WEB_FRAMEWORKS
            function = node.child_by_field_name("function")
            if function is None or function.type != "member_expression":
                return False
            return self._is_router(function.child_by_field_name("object"), scope, facts)
        name = member_text(node)
        if name is None:
            return False
        leaf = name.rsplit(".", 1)[-1]
        by_name = None if leaf in ROUTER_NAMES or leaf.endswith(("App", "Router")) else False
        found = scope.find(name)
        if found is None or found[1].kind == "import":
            module = self._imported_from(name, facts)
            package = module is not None and not module.startswith((".", "/", "@/", "~"))
            return False if package else by_name
        declared = found[1].node
        if declared is None:
            return by_name
        if declared.type == "type_annotation":
            type_name = text_of(declared).lstrip(": ").split("<", 1)[0]
            return type_name.rsplit(".", 1)[-1] in ROUTER_TYPES
        module = self._created_by(declared, scope, facts)
        if module is None or module.startswith("."):
            return by_name
        return module in JS_WEB_FRAMEWORKS

    def _created_by(self, value: Node, scope: Scope, facts: FileFacts) -> str | None:
        """The module whose export ``value`` calls or constructs, e.g. ``express()``."""
        while value.type in ("await_expression", "as_expression", "satisfies_expression"):
            if not value.named_children:
                return None
            value = value.named_children[0]
        callee = value.child_by_field_name("function") or value.child_by_field_name("constructor")
        if callee is None:
            return None
        root: Node | None = callee
        while root is not None and root.type == "member_expression":
            root = root.child_by_field_name("object")
        direct = required_module(root)
        if direct is not None:
            return direct
        head = text_of(root)
        return None if scope.shadows(head) else self._imported_from(head, facts)

    def _imported_from(self, name: str, facts: FileFacts) -> str | None:
        for imp in facts.imports:
            if imp.alias == name or any((n.alias or n.name) == name for n in imp.names):
                return imp.module
        return None

    def _endpoints(self, calls: list[tuple[Node, Scope]], facts: FileFacts) -> None:
        framework = self._framework(facts)
        for call, scope in calls:
            callee = call.child_by_field_name("function")
            arguments = call.child_by_field_name("arguments")
            if callee is None or callee.type != "member_expression" or arguments is None:
                continue
            method = text_of(callee.child_by_field_name("property"))
            args = [a for a in arguments.named_children if a.type != "comment"]
            # With one argument it is a request or, in Express, the value of a setting.
            if method not in HTTP_METHODS or len(args) < 2:
                continue
            if args[0].type == "string":
                route = string_value(args[0])
            elif args[0].type == "template_string":
                route = text_of(args[0]).strip("`")
            else:
                continue
            if not route or not route.startswith("/"):
                continue
            handler = args[-1]
            router = self._is_router(callee.child_by_field_name("object"), scope, facts)
            if router is False or (router is None and handler.type in _LITERALS):
                continue
            # An inline function, a wrapped handler or a local value has no symbol. The
            # function that contains the registration is not the handler.
            name = member_text(handler)
            if name is not None and "." not in name and scope.shadows(name):
                name = None
            facts.endpoints.append(
                EndpointFact(
                    framework,
                    "ANY" if method == "all" else method.upper(),
                    route,
                    call.start_point.row + 1,
                    None,
                    name,
                )
            )
        facts.endpoints.sort(key=lambda e: e.line)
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


TYPESCRIPT_ADAPTER = TypeScriptAdapter()
TSX_ADAPTER = TYPESCRIPT_ADAPTER  # the same queries on the TSX grammar
JAVASCRIPT_ADAPTER = JavaScriptAdapter()
