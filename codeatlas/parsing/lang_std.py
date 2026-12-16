"""tree-sitter adapters for the Standard tier (SPEC D2): Go, Java, Kotlin, Rust, C, C++."""

from __future__ import annotations

import re
from collections.abc import Callable

from tree_sitter import Node

from codeatlas.parsing.facts import (
    AssignFact,
    CallFact,
    EndpointFact,
    EntryFact,
    FileFacts,
    ImportedName,
    ImportFact,
    SymbolFact,
)
from codeatlas.parsing.modules import c_module, go_package_path, rust_module
from codeatlas.parsing.treesitter import (
    CLASS_KINDS,
    Adapter,
    Def,
    clean_comment,
    collapse,
    string_value,
    text_of,
)

_GENERICS = re.compile(r"<[^<>]*>")


def strip_generics(text: str) -> str:
    prev = None
    while prev != text:
        prev, text = text, _GENERICS.sub("", text)
    return text.strip()


def simple_type(text: str) -> str:
    """A parameter type without generics and package, to compare declarations."""
    return "".join(strip_generics(text).split()).rsplit(".", 1)[-1]


def _argc(node: Node | None) -> int | None:
    if node is None:
        return None
    return sum(1 for c in node.named_children if "comment" not in c.type)


def _walk(root: Node, types: frozenset[str]) -> list[Node]:
    out: list[Node] = []
    stack = [root]
    while stack:
        node = stack.pop()
        if node.type in types:
            out.append(node)
        stack.extend(reversed(node.named_children))
    return out


# ---------------------------------------------------------------------------------------
# Go
# ---------------------------------------------------------------------------------------
GO_ROUTE_METHODS = frozenset(
    {
        "HandleFunc",
        "Handle",
        "GET",
        "POST",
        "PUT",
        "DELETE",
        "PATCH",
        "HEAD",
        "OPTIONS",
        "Any",
        "Get",
        "Post",
        "Put",
        "Delete",
        "Patch",
        "Head",
        "Options",
        "Group",
    }
)
GO_FRAMEWORKS = (
    ("github.com/gin-gonic/gin", "gin"),
    ("github.com/labstack/echo", "echo"),
    ("github.com/go-chi/chi", "chi"),
    ("github.com/gorilla/mux", "gorilla"),
    ("github.com/gofiber/fiber", "fiber"),
    ("net/http", "net/http"),
)


class GoAdapter(Adapter):
    language = "go"
    query_dir = "go"

    def module_name(self, path: str, context: dict[str, str]) -> str:
        return go_package_path(path, context)

    def refine_kind(self, kind: str, node: Node, name: str, parent: Def | None) -> str | None:
        if node.type == "method_elem":
            return "method"
        return kind

    def receiver(self, node: Node, name_node: Node) -> tuple[str, str] | None:
        if node.type != "method_declaration":
            return None
        recv = node.child_by_field_name("receiver")
        if recv is None:
            return None
        for param in recv.named_children:
            typ = param.child_by_field_name("type")
            if typ is not None:
                name = strip_generics(text_of(typ).lstrip("*").strip())
                return name.split("[", 1)[0], text_of(name_node)
        return None

    def exported(self, node: Node, name: str, kind: str, parent: SymbolFact | None) -> bool:
        return bool(name) and name[0].isupper()

    def doc_anchor(self, node: Node) -> Node:
        parent = node.parent
        if parent is not None and parent.type in (
            "type_declaration",
            "const_declaration",
            "var_declaration",
        ):
            return parent
        return node

    def imports(self, node: Node) -> list[ImportFact]:
        path = string_value(node.child_by_field_name("path"))
        if not path:
            return []
        alias_node = node.child_by_field_name("name")
        alias = text_of(alias_node) if alias_node is not None else None
        return [ImportFact(module=path, kind="import", line=node.start_point.row + 1, alias=alias)]

    def call(self, call_node: Node, callee: Node) -> CallFact | None:
        if callee.type == "identifier":
            name = text_of(callee)
            return CallFact(name, name, None, "bare", None, 0)
        if callee.type == "selector_expression":
            field = text_of(callee.child_by_field_name("field"))
            operand = callee.child_by_field_name("operand")
            receiver = collapse(text_of(operand), 80)
            return CallFact(f"{receiver}.{field}", field, receiver, "object", None, 0)
        if callee.type in ("generic_type", "type_identifier", "parenthesized_expression"):
            return None
        text = collapse(text_of(callee), 80)
        return CallFact(
            text, text, None, "dynamic", None, 0, reason="callee is a computed expression"
        )

    def post(
        self,
        root: Node,
        source: bytes,
        facts: FileFacts,
        defs: list[Def],
        enclosing: Callable[[Node], int | None],
    ) -> None:
        pkg = next((c for c in root.named_children if c.type == "package_clause"), None)
        if pkg is not None and pkg.named_children:
            facts.package = text_of(pkg.named_children[0])
        if facts.package == "main":
            for sym in facts.symbols:
                if sym.kind == "function" and sym.name == "main" and sym.parent is None:
                    facts.entry_points.append(
                        EntryFact("go_main", f"{facts.module} (func main)", sym.start_line)
                    )
        imports = {i.module for i in facts.imports}
        framework = next(
            (name for mod, name in GO_FRAMEWORKS if any(i.startswith(mod) for i in imports)), "go"
        )
        for call in _walk(root, frozenset({"call_expression"})):
            fn = call.child_by_field_name("function")
            if fn is None or fn.type != "selector_expression":
                continue
            method = text_of(fn.child_by_field_name("field"))
            if method not in GO_ROUTE_METHODS or method == "Group":
                continue
            args = call.child_by_field_name("arguments")
            if args is None or not args.named_children:
                continue
            route = string_value(args.named_children[0])
            if not route or not route.startswith("/"):
                continue
            if len(args.named_children) < 2:
                continue  # a request of an HTTP client, not a registration
            handler = text_of(args.named_children[-1])
            verb = "ANY" if method in ("HandleFunc", "Handle", "Any") else method.upper()
            facts.endpoints.append(
                EndpointFact(framework, verb, route, call.start_point.row + 1, None, handler)
            )


# ---------------------------------------------------------------------------------------
# Java
# ---------------------------------------------------------------------------------------
_SPRING = re.compile(r"^(Get|Post|Put|Delete|Patch|Request)Mapping(?:\((.*)\))?$", re.S)
_SPRING_PATH = re.compile(r'(?:(?:value|path)\s*=\s*)?\{?\s*"([^"]*)"')
_SPRING_METHOD = re.compile(r"RequestMethod\.([A-Z]+)")


def _spring(annotation: str) -> tuple[str, str] | None:
    m = _SPRING.match(annotation.strip())
    if not m:
        return None
    args = m.group(2) or ""
    path_m = _SPRING_PATH.search(args)
    path = path_m.group(1) if path_m else ""
    if m.group(1) == "Request":
        meth = _SPRING_METHOD.search(args)
        return (meth.group(1) if meth else "ANY"), path
    return m.group(1).upper(), path


def _join_route(prefix: str, path: str) -> str:
    joined = "/".join(p.strip("/") for p in (prefix, path) if p.strip("/"))
    return "/" + joined


class JavaAdapter(Adapter):
    language = "java"
    query_dir = "java"
    overloads = True

    def module_from_tree(self, root: Node, module: str) -> str:
        pkg = next((c for c in root.named_children if c.type == "package_declaration"), None)
        if pkg is not None:
            ident = next(
                (c for c in pkg.named_children if c.type in ("scoped_identifier", "identifier")),
                None,
            )
            if ident is not None:
                return text_of(ident)
        return ""

    def _modifiers(self, node: Node) -> Node | None:
        return next((c for c in node.children if c.type == "modifiers"), None)

    def exported(self, node: Node, name: str, kind: str, parent: SymbolFact | None) -> bool:
        mods = self._modifiers(node)
        text = text_of(mods)
        if parent is not None and parent.kind == "interface":
            return "private" not in text
        return "public" in text.split() or "public" in text

    def decorators(self, node: Node) -> list[str]:
        mods = self._modifiers(node)
        if mods is None:
            return []
        return [
            collapse(text_of(c).lstrip("@"), 200)
            for c in mods.named_children
            if c.type in ("marker_annotation", "annotation")
        ]

    def signature(self, node: Node) -> str | None:
        sig = super().signature(node)
        if sig is None:
            return None
        mods = self._modifiers(node)
        annotations = [
            text_of(c) for c in (mods.named_children if mods else []) if "annotation" in c.type
        ]
        for ann in annotations:
            sig = sig.replace(collapse(ann), "").strip()
        return sig or None

    def imports(self, node: Node) -> list[ImportFact]:
        line = node.start_point.row + 1
        ident = next(
            (c for c in node.named_children if c.type in ("scoped_identifier", "identifier")), None
        )
        if ident is None:
            return []
        full = text_of(ident)
        is_static = any(not c.is_named and c.type == "static" for c in node.children)
        if any(c.type == "asterisk" for c in node.named_children):
            return [
                ImportFact(
                    module=full, kind="import", line=line, wildcard=True, names=[ImportedName("*")]
                )
            ]
        if is_static and "." in full:
            owner, member = full.rsplit(".", 1)
            return [
                ImportFact(module=owner, kind="import", line=line, names=[ImportedName(member)])
            ]
        return [ImportFact(module=full, kind="import", line=line)]

    def call(self, call_node: Node, callee: Node) -> CallFact | None:
        argc = _argc(call_node.child_by_field_name("arguments"))
        if call_node.type == "object_creation_expression":
            name = strip_generics(text_of(callee)).rsplit(".", 1)[-1]
            return CallFact(f"new {name}", name, None, "new", None, 0, argc=argc)
        name = text_of(callee)
        obj = call_node.child_by_field_name("object")
        if obj is None:
            return CallFact(name, name, None, "bare", None, 0, argc=argc)
        receiver = collapse(text_of(obj), 80)
        kind = {"this": "self", "super": "super"}.get(receiver, "object")
        return CallFact(f"{receiver}.{name}", name, receiver, kind, None, 0, argc=argc)  # type: ignore[arg-type]

    def params(self, node: Node) -> list[str] | None:
        params = node.child_by_field_name("parameters")
        if params is None:
            return None
        out: list[str] = []
        for p in params.named_children:
            if p.type == "formal_parameter":
                out.append(simple_type(text_of(p.child_by_field_name("type"))))
            elif p.type == "spread_parameter":
                typ = next(
                    (c for c in p.named_children if c.type not in ("modifiers", "comment")), None
                )
                out.append(simple_type(text_of(typ)) + "...")
        return out

    def base_name(self, node: Node) -> str | None:
        return strip_generics(text_of(node)) or None

    def post(
        self,
        root: Node,
        source: bytes,
        facts: FileFacts,
        defs: list[Def],
        enclosing: Callable[[Node], int | None],
    ) -> None:
        facts.package = facts.module or None
        for sym in facts.symbols:
            if (
                sym.kind == "method"
                and sym.name == "main"
                and sym.signature
                and "static" in sym.signature
                and "void" in sym.signature
            ):
                owner = facts.symbols[sym.parent].qualified_name if sym.parent is not None else ""
                facts.entry_points.append(EntryFact("jvm_main", f"{owner}.main", sym.start_line))
        self._spring_endpoints(facts)
        for decl in _walk(root, frozenset({"local_variable_declaration"})):
            typ = decl.child_by_field_name("type")
            if typ is None:
                continue
            type_name = strip_generics(text_of(typ))
            for declarator in decl.children_by_field_name("declarator"):
                var = text_of(declarator.child_by_field_name("name"))
                if var and type_name and type_name != "var":
                    facts.assigns.append(
                        AssignFact(var, type_name, enclosing(decl), decl.start_point.row + 1)
                    )

    def _spring_endpoints(self, facts: FileFacts) -> None:
        for i, sym in enumerate(facts.symbols):
            if sym.kind != "method":
                continue
            prefix = ""
            if sym.parent is not None:
                for ann in facts.symbols[sym.parent].decorators:
                    found = _spring(ann)
                    if found:
                        prefix = found[1]
            for ann in sym.decorators:
                found = _spring(ann)
                if found:
                    method, path = found
                    facts.endpoints.append(
                        EndpointFact("spring", method, _join_route(prefix, path), sym.start_line, i)
                    )


# ---------------------------------------------------------------------------------------
# Kotlin
# ---------------------------------------------------------------------------------------
class KotlinAdapter(JavaAdapter):
    language = "kotlin"
    query_dir = "kotlin"

    def module_from_tree(self, root: Node, module: str) -> str:
        pkg = next((c for c in root.named_children if c.type == "package_header"), None)
        if pkg is not None:
            ident = next((c for c in pkg.named_children if c.type == "identifier"), None)
            if ident is not None:
                return text_of(ident).replace(" ", "")
        return ""

    def refine_kind(self, kind: str, node: Node, name: str, parent: Def | None) -> str | None:
        if node.type == "class_declaration":
            if any(not c.is_named and c.type == "interface" for c in node.children):
                return "interface"
            if any(c.type == "enum_class_body" for c in node.named_children):
                return "enum"
            return "class"
        if kind == "function" and parent is not None and parent.kind in CLASS_KINDS:
            return "method"
        return kind

    def exported(self, node: Node, name: str, kind: str, parent: SymbolFact | None) -> bool:
        words = text_of(self._modifiers(node)).split()
        if "private" in words or "internal" in words:
            return False
        return parent is None or parent.exported

    def decorators(self, node: Node) -> list[str]:
        mods = self._modifiers(node)
        if mods is None:
            return []
        return [
            collapse(text_of(c).lstrip("@"), 200)
            for c in mods.named_children
            if c.type == "annotation"
        ]

    def signature(self, node: Node) -> str | None:
        body = next(
            (
                c
                for c in node.named_children
                if c.type in ("function_body", "class_body", "enum_class_body")
            ),
            None,
        )
        text = text_of(node)
        if body is not None and node.text is not None:
            text = node.text[: body.start_byte - node.start_byte].decode("utf-8", "replace")
        mods = self._modifiers(node)
        for c in mods.named_children if mods else []:
            if c.type == "annotation":
                text = text.replace(text_of(c), "")
        return collapse(text) or None

    def arity(self, node: Node) -> int | None:
        params = next(
            (c for c in node.named_children if c.type == "function_value_parameters"), None
        )
        return sum(1 for c in params.named_children if c.type == "parameter") if params else None

    def params(self, node: Node) -> list[str] | None:
        params = next(
            (c for c in node.named_children if c.type == "function_value_parameters"), None
        )
        if params is None:
            return None
        out: list[str] = []
        vararg = False
        for c in params.children:
            if c.type == "parameter_modifiers":
                vararg = "vararg" in text_of(c).split()
            elif c.type == "parameter":
                typ = c.named_children[-1] if len(c.named_children) > 1 else None
                out.append(simple_type(text_of(typ)) + ("..." if vararg else ""))
                vararg = False
            elif c.type == "=" and out:
                out[-1] += "="  # the default value follows the parameter
        return out

    def imports(self, node: Node) -> list[ImportFact]:
        line = node.start_point.row + 1
        ident = next((c for c in node.named_children if c.type == "identifier"), None)
        if ident is None:
            return []
        full = text_of(ident).replace(" ", "")
        if any(c.type == "wildcard_import" for c in node.named_children):
            return [
                ImportFact(
                    module=full, kind="import", line=line, wildcard=True, names=[ImportedName("*")]
                )
            ]
        alias_node = next((c for c in node.named_children if c.type == "import_alias"), None)
        alias = None
        if alias_node is not None and alias_node.named_children:
            alias = text_of(alias_node.named_children[-1])
        return [ImportFact(module=full, kind="import", line=line, alias=alias)]

    def call(self, call_node: Node, callee: Node) -> CallFact | None:
        suffix_node = next((c for c in call_node.named_children if c.type == "call_suffix"), None)
        args = (
            next((c for c in suffix_node.named_children if c.type == "value_arguments"), None)
            if suffix_node is not None
            else None
        )
        argc = _argc(args)
        if suffix_node is not None and any(
            c.type == "annotated_lambda" for c in suffix_node.named_children
        ):
            argc = (argc or 0) + 1  # a trailing lambda is the last argument
        if callee.type == "simple_identifier":
            name = text_of(callee)
            return CallFact(name, name, None, "bare", None, 0, argc=argc)
        if callee.type == "navigation_expression":
            suffix = next(
                (c for c in reversed(callee.named_children) if c.type == "navigation_suffix"), None
            )
            if suffix is None:
                return None
            name = text_of(suffix).lstrip("?.").lstrip(".").strip()
            receiver_node = callee.named_children[0]
            receiver = collapse(text_of(receiver_node), 80)
            kind = {"this": "self", "super": "super"}.get(receiver, "object")
            return CallFact(f"{receiver}.{name}", name, receiver, kind, None, 0, argc=argc)  # type: ignore[arg-type]
        return None

    def base_name(self, node: Node) -> str | None:
        user_type = next(iter(_walk(node, frozenset({"user_type"}))), None)
        return strip_generics(text_of(user_type)) if user_type is not None else None

    def base_relation(self, node: Node, relation: str) -> str:
        has_call = any(c.type == "constructor_invocation" for c in node.named_children)
        return "inherits" if has_call else "implements"

    def post(
        self,
        root: Node,
        source: bytes,
        facts: FileFacts,
        defs: list[Def],
        enclosing: Callable[[Node], int | None],
    ) -> None:
        facts.package = facts.module or None
        for sym in facts.symbols:
            if sym.kind == "function" and sym.name == "main" and sym.parent is None:
                facts.entry_points.append(
                    EntryFact("jvm_main", f"{facts.module or facts.path}.main", sym.start_line)
                )
        self._spring_endpoints(facts)


# ---------------------------------------------------------------------------------------
# Rust
# ---------------------------------------------------------------------------------------
class RustAdapter(Adapter):
    language = "rust"
    query_dir = "rust"
    sep = "::"

    def module_name(self, path: str, context: dict[str, str]) -> str:
        return rust_module(path, context)

    def exported(self, node: Node, name: str, kind: str, parent: SymbolFact | None) -> bool:
        if parent is not None and parent.kind == "trait":
            return parent.exported
        return any(c.type == "visibility_modifier" for c in node.children)

    def _prev_skipping_attributes(self, node: Node) -> Node | None:
        prev = node.prev_named_sibling
        while prev is not None and prev.type == "attribute_item":
            prev = prev.prev_named_sibling
        return prev

    def docstring(self, node: Node) -> str | None:
        lines: list[str] = []
        prev = self._prev_skipping_attributes(node)
        while prev is not None and prev.type in ("line_comment", "block_comment"):
            text = text_of(prev)
            if not text.startswith(("///", "/**")):
                break
            lines.insert(0, clean_comment(text))
            prev = prev.prev_named_sibling
        return "\n".join(lines).strip() or None

    def decorators(self, node: Node) -> list[str]:
        out: list[str] = []
        prev = node.prev_named_sibling
        while prev is not None and prev.type in ("attribute_item", "line_comment", "block_comment"):
            if prev.type == "attribute_item":
                out.insert(0, collapse(text_of(prev), 200))
            prev = prev.prev_named_sibling
        return out

    def base_name(self, node: Node) -> str | None:
        return strip_generics(text_of(node)) or None

    def imports(self, node: Node) -> list[ImportFact]:
        line = node.start_point.row + 1
        if node.type == "mod_item":
            name = text_of(node.child_by_field_name("name"))
            return [ImportFact(module=name, kind="mod", line=line)] if name else []
        if node.type == "extern_crate_declaration":
            name = text_of(node.child_by_field_name("name"))
            alias = node.child_by_field_name("alias")
            return [
                ImportFact(
                    module=name,
                    kind="extern_crate",
                    line=line,
                    alias=text_of(alias) if alias is not None else None,
                )
            ]
        arg = node.child_by_field_name("argument")
        out: list[ImportFact] = []
        if arg is not None:
            self._use_tree(arg, "", line, out)
        return out

    def _use_tree(self, node: Node, prefix: str, line: int, out: list[ImportFact]) -> None:
        def join(a: str, b: str) -> str:
            return f"{a}::{b}" if a and b else a or b

        t = node.type
        if t in ("identifier", "scoped_identifier", "crate", "self", "super", "metavariable"):
            full = join(prefix, text_of(node))
            if "::" in full:
                module, leaf = full.rsplit("::", 1)
                out.append(
                    ImportFact(module=module, kind="use", line=line, names=[ImportedName(leaf)])
                )
            else:
                out.append(ImportFact(module=full, kind="use", line=line))
        elif t == "use_as_clause":
            path = join(prefix, text_of(node.child_by_field_name("path")))
            alias = text_of(node.child_by_field_name("alias")) or None
            if "::" in path:
                module, leaf = path.rsplit("::", 1)
                out.append(
                    ImportFact(
                        module=module, kind="use", line=line, names=[ImportedName(leaf, alias)]
                    )
                )
            else:
                out.append(ImportFact(module=path, kind="use", line=line, alias=alias))
        elif t == "use_wildcard":
            inner = node.named_children[0] if node.named_children else None
            path = join(prefix, text_of(inner)) if inner is not None else prefix
            out.append(
                ImportFact(
                    module=path, kind="use", line=line, wildcard=True, names=[ImportedName("*")]
                )
            )
        elif t == "scoped_use_list":
            path_node = node.child_by_field_name("path")
            path = join(prefix, text_of(path_node)) if path_node is not None else prefix
            lst = node.child_by_field_name("list")
            if lst is not None:
                self._use_tree(lst, path, line, out)
        elif t == "use_list":
            for child in node.named_children:
                if child.type == "self":
                    out.append(ImportFact(module=prefix, kind="use", line=line))
                else:
                    self._use_tree(child, prefix, line, out)

    def call(self, call_node: Node, callee: Node) -> CallFact | None:
        if callee.type == "generic_function":
            inner = callee.child_by_field_name("function")
            if inner is None:
                return None
            callee = inner
        if callee.type == "identifier":
            name = text_of(callee)
            return CallFact(name, name, None, "bare", None, 0)
        if callee.type == "scoped_identifier":
            name = text_of(callee.child_by_field_name("name"))
            path = callee.child_by_field_name("path")
            receiver = strip_generics(text_of(path)) if path is not None else ""
            return CallFact(f"{receiver}::{name}", name, receiver or None, "scoped", None, 0)
        if callee.type == "field_expression":
            field = text_of(callee.child_by_field_name("field"))
            value = callee.child_by_field_name("value")
            receiver = collapse(text_of(value), 80)
            kind = "self" if receiver == "self" else "object"
            return CallFact(f"{receiver}.{field}", field, receiver, kind, None, 0)  # type: ignore[arg-type]
        text = collapse(text_of(callee), 80)
        return CallFact(
            text, text, None, "dynamic", None, 0, reason="callee is a computed expression"
        )

    def post(
        self,
        root: Node,
        source: bytes,
        facts: FileFacts,
        defs: list[Def],
        enclosing: Callable[[Node], int | None],
    ) -> None:
        self._macro_calls(root, facts, enclosing)
        if facts.path.endswith("src/main.rs") or facts.path == "main.rs":
            for sym in facts.symbols:
                if sym.kind == "function" and sym.name == "main" and sym.parent is None:
                    facts.entry_points.append(
                        EntryFact("rust_main", f"{facts.module} (fn main)", sym.start_line)
                    )

    def _macro_calls(
        self, root: Node, facts: FileFacts, enclosing: Callable[[Node], int | None]
    ) -> None:
        """Calls written inside macro arguments (``println!("{}", cfg.name())``).

        tree-sitter keeps macro arguments as flat token trees, so the call query never sees
        them. Recognise ``a.b(``, ``self.b(``, ``A::b(`` and ``b(`` token sequences; a
        nested macro (``b!(``) is not a call but its own arguments are scanned too.
        """
        found: list[CallFact] = []
        stack = [root]
        while stack:
            node = stack.pop()
            if node.type == "token_tree":
                found.extend(self._token_tree_calls(node, enclosing))
            stack.extend(reversed(node.children))
        if found:
            facts.calls.extend(found)
            facts.calls.sort(key=lambda c: (c.line, c.col, c.callee))

    def _token_tree_calls(
        self, tree: Node, enclosing: Callable[[Node], int | None]
    ) -> list[CallFact]:
        out: list[CallFact] = []
        kids = tree.children
        for i, child in enumerate(kids):
            if child.type != "token_tree" or not text_of(child).startswith("(") or i == 0:
                continue
            name_node = kids[i - 1]
            if name_node.type != "identifier":
                continue
            name = text_of(name_node)
            before = kids[i - 2] if i >= 2 else None
            owner = kids[i - 3] if i >= 3 else None
            fact: CallFact
            if before is not None and before.type == "." and owner is not None:
                if owner.type not in ("identifier", "self"):
                    continue
                receiver = text_of(owner)
                kind = "self" if receiver == "self" else "object"
                fact = CallFact(f"{receiver}.{name}", name, receiver, kind, None, 0)  # type: ignore[arg-type]
                start = owner
            elif before is not None and before.type == "::" and owner is not None:
                if owner.type not in ("identifier", "self", "super", "crate"):
                    continue
                receiver = text_of(owner)
                fact = CallFact(f"{receiver}::{name}", name, receiver, "scoped", None, 0)
                start = owner
            elif before is not None and before.type in (".", "::", "!"):
                continue
            else:
                fact = CallFact(name, name, None, "bare", None, 0)
                start = name_node
            fact.enclosing = enclosing(tree)
            fact.line = start.start_point.row + 1
            fact.col = start.start_point.column
            out.append(fact)
        return out


# ---------------------------------------------------------------------------------------
# C and C++
# ---------------------------------------------------------------------------------------
class CAdapter(Adapter):
    language = "c"
    query_dir = "c"
    sep = "::"

    def module_name(self, path: str, context: dict[str, str]) -> str:
        return c_module(path)

    def exported(self, node: Node, name: str, kind: str, parent: SymbolFact | None) -> bool:
        storage = [text_of(c) for c in node.children if c.type == "storage_class_specifier"]
        return "static" not in storage

    def imports(self, node: Node) -> list[ImportFact]:
        path = node.child_by_field_name("path")
        if path is None:
            return []
        line = node.start_point.row + 1
        if path.type == "system_lib_string":
            return [ImportFact(module=text_of(path)[1:-1], kind="include", line=line, system=True)]
        value = string_value(path)
        return [ImportFact(module=value, kind="include", line=line)] if value else []

    def call(self, call_node: Node, callee: Node) -> CallFact | None:
        if callee.type == "identifier":
            name = text_of(callee)
            return CallFact(name, name, None, "bare", None, 0)
        if callee.type == "field_expression":
            field = text_of(callee.child_by_field_name("field"))
            arg = callee.child_by_field_name("argument")
            receiver = collapse(text_of(arg), 80)
            kind = "self" if receiver == "this" else "object"
            return CallFact(f"{receiver}.{field}", field, receiver, kind, None, 0)  # type: ignore[arg-type]
        if callee.type == "parenthesized_expression":
            return None
        text = collapse(text_of(callee), 80)
        return CallFact(
            text,
            text,
            None,
            "dynamic",
            None,
            0,
            reason="call through a function pointer or expression",
        )

    def refine_kind(self, kind: str, node: Node, name: str, parent: Def | None) -> str | None:
        if kind == "type" and node.type == "type_definition":
            inner = node.child_by_field_name("type")
            if inner is not None and inner.type in (
                "struct_specifier",
                "union_specifier",
                "enum_specifier",
            ):
                inner_name = inner.child_by_field_name("name")
                if (
                    inner_name is not None
                    and text_of(inner_name) == name
                    and inner.child_by_field_name("body")
                ):
                    return None  # `typedef struct S {...} S;` is already the struct symbol
        return super().refine_kind(kind, node, name, parent)


class CppAdapter(CAdapter):
    language = "cpp"
    query_dir = "cpp"
    overloads = True

    def name_text(self, name_node: Node) -> str:
        if name_node.type == "qualified_identifier":
            name = name_node.child_by_field_name("name")
            while name is not None and name.type == "qualified_identifier":
                name = name.child_by_field_name("name")
            return text_of(name)
        return text_of(name_node)

    def receiver(self, node: Node, name_node: Node) -> tuple[str, str] | None:
        if name_node.type != "qualified_identifier":
            return None
        full = text_of(name_node)
        scope, _, name = full.rpartition("::")
        return (strip_generics(scope), name) if scope else None

    def receiver_is_method(self, receiver_type: str, facts: FileFacts) -> bool:
        tail = receiver_type.rsplit("::", 1)[-1]
        if any(s.name == tail and s.kind == "module" for s in facts.symbols):
            return False
        return tail[:1].isupper() or any(
            s.name == tail and s.kind in CLASS_KINDS for s in facts.symbols
        )

    def base_name(self, node: Node) -> str | None:
        return strip_generics(text_of(node)) or None

    def call(self, call_node: Node, callee: Node) -> CallFact | None:
        fact = self._cpp_call(call_node, callee)
        if fact is not None:
            fact.argc = _argc(call_node.child_by_field_name("arguments"))
        return fact

    def _cpp_call(self, call_node: Node, callee: Node) -> CallFact | None:
        if call_node.type == "new_expression":
            name = strip_generics(text_of(callee)).rsplit("::", 1)[-1]
            return CallFact(f"new {name}", name, None, "new", None, 0)
        if callee.type == "qualified_identifier":
            full = strip_generics(text_of(callee))
            scope, _, name = full.rpartition("::")
            return CallFact(full, name, scope or None, "scoped", None, 0)
        if callee.type == "template_function":
            inner = callee.child_by_field_name("name")
            if inner is not None:
                name = text_of(inner)
                return CallFact(name, name, None, "bare", None, 0)
        return super().call(call_node, callee)


GO_ADAPTER = GoAdapter()
JAVA_ADAPTER = JavaAdapter()
KOTLIN_ADAPTER = KotlinAdapter()
RUST_ADAPTER = RustAdapter()
C_ADAPTER = CAdapter()
CPP_ADAPTER = CppAdapter()
