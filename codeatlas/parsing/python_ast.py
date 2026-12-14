"""Python deep pass with the standard ``ast`` module (SPEC §6.1, §6.2, §7.5).

``ast`` gives precise scopes, decorators and signatures. When it cannot parse a file
(syntax error), :func:`extract_python` falls back to tree-sitter and marks the file
``partial``.
"""

from __future__ import annotations

import ast
import hashlib
import sys
import warnings

from codeatlas.parsing.facts import (
    AssignFact,
    BaseRef,
    CallFact,
    EndpointFact,
    EntryFact,
    FileFacts,
    ImportedName,
    ImportFact,
    ReceiverKind,
    SymbolFact,
)
from codeatlas.parsing.modules import python_module

MAX_DOC = 4000
MAX_SIG = 300
HTTP_METHODS = frozenset({"get", "post", "put", "delete", "patch", "head", "options", "trace"})
ROUTE_ATTRS = HTTP_METHODS | {"route", "api_route", "websocket"}
WEB_FRAMEWORKS = (
    "fastapi",
    "flask",
    "starlette",
    "quart",
    "sanic",
    "ninja",
    "litestar",
    "aiohttp",
    "bottle",
    "falcon",
)
_ENUM_BASES = ("Enum", "IntEnum", "StrEnum", "Flag", "IntFlag")
_INTERFACE_BASES = ("Protocol", "ABC")


def _unparse(node: ast.AST, limit: int = 200) -> str:
    try:
        text = ast.unparse(node)
    except Exception:  # pragma: no cover - unparse handles every parsed node
        return "<expr>"
    text = " ".join(text.split())
    return text if len(text) <= limit else text[: limit - 1] + "…"


def dotted(node: ast.AST) -> str | None:
    """``a.b.c`` for a Name/Attribute chain, else None."""
    parts: list[str] = []
    cur = node
    while isinstance(cur, ast.Attribute):
        parts.append(cur.attr)
        cur = cur.value
    if isinstance(cur, ast.Name):
        parts.append(cur.id)
        return ".".join(reversed(parts))
    return None


def _str_const(node: ast.AST | None) -> str | None:
    if isinstance(node, ast.Constant) and isinstance(node.value, str):
        return node.value
    return None


def _literal_names(node: ast.AST) -> list[str] | None:
    if isinstance(node, (ast.List, ast.Tuple)):
        out: list[str] = []
        for elt in node.elts:
            value = _str_const(elt)
            if value is None:
                return None
            out.append(value)
        return out
    return None


class _Visitor(ast.NodeVisitor):
    def __init__(self, facts: FileFacts, source_lines: list[str]):
        self.facts = facts
        self.lines = source_lines
        self.scope: list[int] = []  # symbol indexes
        self.func_depth = 0
        self.class_stack: list[int] = []

    # -- helpers ---------------------------------------------------------------------
    def _current(self) -> int | None:
        return self.scope[-1] if self.scope else None

    def _qn(self, name: str) -> str:
        parts = [self.facts.module]
        parts += [self.facts.symbols[i].name for i in self.scope]
        parts.append(name)
        return ".".join(p for p in parts if p)

    def _hash(self, node: ast.AST) -> str:
        start = getattr(node, "lineno", 1) - 1
        end = getattr(node, "end_lineno", start + 1) or start + 1
        text = "\n".join(self.lines[start:end])
        return hashlib.sha256(text.encode("utf-8", "replace")).hexdigest()[:16]

    def _add(self, node: ast.AST, name: str, kind: str, **kw: object) -> int:
        start_line = getattr(node, "lineno", 1)
        decorators = getattr(node, "decorator_list", [])
        if decorators:
            start_line = min(start_line, *(d.lineno for d in decorators))
        sym = SymbolFact(
            name=name,
            qualified_name=self._qn(name),
            kind=kind,
            parent=self._current(),
            start_line=start_line,
            start_col=getattr(node, "col_offset", 0),
            end_line=getattr(node, "end_lineno", None) or start_line,
            end_col=getattr(node, "end_col_offset", None) or 0,
            content_hash=self._hash(node),
            **kw,  # type: ignore[arg-type]
        )
        self.facts.symbols.append(sym)
        return len(self.facts.symbols) - 1

    def _doc(self, node: ast.AST) -> str | None:
        if not isinstance(node, (ast.FunctionDef, ast.AsyncFunctionDef, ast.ClassDef)):
            return None
        doc = ast.get_docstring(node, clean=True)
        return doc[:MAX_DOC] if doc else None

    # -- definitions -----------------------------------------------------------------
    def _function(self, node: ast.FunctionDef | ast.AsyncFunctionDef) -> None:
        parent = self._current()
        in_class = parent is not None and self.facts.symbols[parent].kind in (
            "class",
            "enum",
            "interface",
        )
        prefix = "async def" if isinstance(node, ast.AsyncFunctionDef) else "def"
        sig = f"{prefix} {node.name}({_unparse(node.args, MAX_SIG)})"
        if node.returns is not None:
            sig += f" -> {_unparse(node.returns, 100)}"
        args = node.args
        arity = len(args.posonlyargs) + len(args.args) + len(args.kwonlyargs)
        idx = self._add(
            node,
            node.name,
            "method" if in_class else "function",
            signature=sig[:MAX_SIG],
            docstring=self._doc(node),
            decorators=[_unparse(d) for d in node.decorator_list],
            arity=arity,
        )
        for deco in node.decorator_list:
            self._maybe_endpoint(deco, idx)
            self.visit(deco)
        for default in [*args.defaults, *[d for d in args.kw_defaults if d is not None]]:
            self.visit(default)
        self.scope.append(idx)
        self.func_depth += 1
        for stmt in node.body:
            self.visit(stmt)
        self.func_depth -= 1
        self.scope.pop()

    def visit_FunctionDef(self, node: ast.FunctionDef) -> None:
        self._function(node)

    def visit_AsyncFunctionDef(self, node: ast.AsyncFunctionDef) -> None:
        self._function(node)

    def visit_ClassDef(self, node: ast.ClassDef) -> None:
        bases: list[BaseRef] = []
        kind = "class"
        for base in node.bases:
            target = base.value if isinstance(base, ast.Subscript) else base
            name = dotted(target)
            if name is None:
                continue
            bases.append(BaseRef(name, "inherits", base.lineno))
            tail = name.rsplit(".", 1)[-1]
            if tail in _ENUM_BASES:
                kind = "enum"
            elif tail in _INTERFACE_BASES and kind == "class":
                kind = "interface"
        sig = f"class {node.name}"
        if node.bases or node.keywords:
            sig += f"({', '.join(_unparse(b) for b in [*node.bases, *node.keywords])})"
        idx = self._add(
            node,
            node.name,
            kind,
            signature=sig[:MAX_SIG],
            docstring=self._doc(node),
            decorators=[_unparse(d) for d in node.decorator_list],
            bases=bases,
        )
        for expr in [*node.decorator_list, *node.bases, *node.keywords]:
            self.visit(expr)
        self.scope.append(idx)
        self.class_stack.append(idx)
        for stmt in node.body:
            self.visit(stmt)
        self.class_stack.pop()
        self.scope.pop()

    def _variable(self, node: ast.AST, target: ast.AST, value: ast.AST | None) -> None:
        if self.func_depth or not isinstance(target, ast.Name):
            return
        name = target.id
        if name == "__all__" and not self.scope and value is not None:
            self.facts.all_names = _literal_names(value)
        is_alias = isinstance(node, ast.AnnAssign) and _unparse(node.annotation).endswith(
            "TypeAlias"
        )
        kind = "type" if is_alias else ("constant" if name.isupper() else "variable")
        self._add(node, name, kind, signature=_unparse(node, MAX_SIG).split("\n", 1)[0])

    def visit_Assign(self, node: ast.Assign) -> None:
        for target in node.targets:
            self._variable(node, target, node.value)
            self._assign_fact(target, node.value, node.lineno)
        self.visit(node.value)

    def visit_AnnAssign(self, node: ast.AnnAssign) -> None:
        self._variable(node, node.target, node.value)
        if node.value is not None:
            self._assign_fact(node.target, node.value, node.lineno)
            self.visit(node.value)

    def visit_TypeAlias(self, node: ast.TypeAlias) -> None:
        if not self.func_depth and isinstance(node.name, ast.Name):
            self._add(node, node.name.id, "type", signature=_unparse(node, MAX_SIG))

    def _assign_fact(self, target: ast.AST, value: ast.AST, line: int) -> None:
        if not isinstance(value, ast.Call):
            return
        callee = dotted(value.func)
        var = dotted(target)
        if callee and var:
            self.facts.assigns.append(AssignFact(var, callee, self._current(), line))

    # -- imports -----------------------------------------------------------------------
    def visit_Import(self, node: ast.Import) -> None:
        for alias in node.names:
            self.facts.imports.append(
                ImportFact(
                    module=alias.name,
                    kind="import",
                    line=node.lineno,
                    alias=alias.asname,
                    enclosing=self._current(),
                )
            )

    def visit_ImportFrom(self, node: ast.ImportFrom) -> None:
        wildcard = any(a.name == "*" for a in node.names)
        self.facts.imports.append(
            ImportFact(
                module=node.module or "",
                kind="from",
                line=node.lineno,
                names=[ImportedName(a.name, a.asname) for a in node.names],
                level=node.level,
                wildcard=wildcard,
                enclosing=self._current(),
            )
        )

    # -- calls ---------------------------------------------------------------------------
    def visit_Call(self, node: ast.Call) -> None:
        self.facts.calls.append(self._call_fact(node))
        self._dynamic_import(node)
        self._django_route(node)
        self.generic_visit(node)

    def _call_fact(self, node: ast.Call) -> CallFact:
        func = node.func
        enclosing = self._current()
        line, col = node.lineno, node.col_offset
        if isinstance(func, ast.Name):
            return CallFact(func.id, func.id, None, "bare", enclosing, line, col)
        if isinstance(func, ast.Attribute):
            name = func.attr
            value = func.value
            if (
                isinstance(value, ast.Call)
                and isinstance(value.func, ast.Name)
                and value.func.id == "super"
            ):
                return CallFact(f"super().{name}", name, "super()", "super", enclosing, line, col)
            receiver = dotted(value)
            if receiver is not None:
                root = receiver.split(".", 1)[0]
                kind: ReceiverKind = (
                    "self" if root in ("self", "cls") and self.class_stack else "object"
                )
                return CallFact(f"{receiver}.{name}", name, receiver, kind, enclosing, line, col)
            receiver = _unparse(value, 80)
            return CallFact(f"{receiver}.{name}", name, receiver, "object", enclosing, line, col)
        text = _unparse(func, 80)
        reason = "callee is a computed expression"
        if isinstance(func, ast.Call) and dotted(func.func) == "getattr":
            reason = "dynamic attribute access (getattr)"
        return CallFact(text, text, None, "dynamic", enclosing, line, col, reason)

    def _dynamic_import(self, node: ast.Call) -> None:
        name = dotted(node.func)
        if name not in ("importlib.import_module", "import_module", "__import__"):
            return
        target = _str_const(node.args[0]) if node.args else None
        self.facts.imports.append(
            ImportFact(
                module=target or "<dynamic>",
                kind="dynamic",
                line=node.lineno,
                enclosing=self._current(),
            )
        )

    def _django_route(self, node: ast.Call) -> None:
        if not self.facts.path.endswith("urls.py") or dotted(node.func) not in (
            "path",
            "re_path",
            "url",
        ):
            return
        if len(node.args) < 2:
            return
        route = _str_const(node.args[0])
        handler = node.args[1]
        if route is None or (isinstance(handler, ast.Call) and dotted(handler.func) == "include"):
            return
        handler_text = dotted(handler)
        if handler_text is None and isinstance(handler, ast.Call):
            # SomeView.as_view()
            inner = dotted(handler.func)
            if inner and inner.endswith(".as_view"):
                handler_text = inner[: -len(".as_view")]
        self.facts.endpoints.append(
            EndpointFact("django", "ANY", "/" + route.lstrip("^/"), node.lineno, None, handler_text)
        )

    # -- endpoints and entry points ---------------------------------------------------------
    def _maybe_endpoint(self, deco: ast.expr, handler: int) -> None:
        if not isinstance(deco, ast.Call) or not isinstance(deco.func, ast.Attribute):
            return
        attr = deco.func.attr
        if attr not in ROUTE_ATTRS:
            return
        route = _str_const(deco.args[0]) if deco.args else None
        if route is None:
            for kw in deco.keywords:
                if kw.arg in ("path", "rule"):
                    route = _str_const(kw.value)
        if route is None:
            return
        methods: list[str] = []
        for kw in deco.keywords:
            if kw.arg == "methods" and isinstance(kw.value, (ast.List, ast.Tuple, ast.Set)):
                methods = [m.upper() for m in (_str_const(e) for e in kw.value.elts) if m]
        if attr in HTTP_METHODS:
            methods = [attr.upper()]
        elif attr == "websocket":
            methods = ["WS"]
        elif not methods:
            methods = ["GET"] if attr == "route" else ["ANY"]
        framework = self._framework()
        for method in methods:
            self.facts.endpoints.append(
                EndpointFact(framework, method, route, deco.lineno, handler, None)
            )

    def _framework(self) -> str:
        roots = {imp.module.split(".", 1)[0] for imp in self.facts.imports if imp.module}
        for name in WEB_FRAMEWORKS:
            if name in roots:
                return name
        return "python"

    def visit_If(self, node: ast.If) -> None:
        test = node.test
        if (
            not self.scope
            and isinstance(test, ast.Compare)
            and isinstance(test.left, ast.Name)
            and test.left.id == "__name__"
            and len(test.comparators) == 1
            and _str_const(test.comparators[0]) == "__main__"
        ):
            self.facts.entry_points.append(
                EntryFact(
                    "python_main", f"{self.facts.module or self.facts.path} (__main__)", node.lineno
                )
            )
        self.generic_visit(node)


def extract_python(path: str, source: bytes) -> FileFacts:
    module = python_module(path)
    text = source.decode("utf-8", "replace")
    try:
        with warnings.catch_warnings():
            warnings.simplefilter("ignore")
            tree = ast.parse(text, filename=path, type_comments=False)
    except (SyntaxError, ValueError, RecursionError, MemoryError) as exc:
        return _fallback(path, source, module, exc)
    facts = FileFacts(path=path, language="python", module=module)
    visitor = _Visitor(facts, text.splitlines())
    try:
        visitor.visit(tree)
    except RecursionError as exc:
        return _fallback(path, source, module, exc)
    if facts.all_names is not None:
        allowed = set(facts.all_names)
        for sym in facts.symbols:
            if sym.parent is None:
                sym.exported = sym.name in allowed
    for sym in facts.symbols:
        if sym.parent is None and facts.all_names is None:
            sym.exported = not sym.name.startswith("_")
        elif sym.parent is not None:
            parent = facts.symbols[sym.parent]
            public = not sym.name.startswith("_") or (
                sym.name.startswith("__") and sym.name.endswith("__")
            )
            sym.exported = (
                parent.exported and parent.kind in ("class", "enum", "interface") and public
            )
    facts.calls.sort(key=lambda c: (c.line, c.col, c.callee))
    return facts


def _fallback(path: str, source: bytes, module: str, exc: BaseException) -> FileFacts:
    from codeatlas.parsing.lang_python import PYTHON_ADAPTER
    from codeatlas.parsing.treesitter import extract

    facts = extract(PYTHON_ADAPTER, "python", path, source, module)
    facts.parse_status = "partial"
    if isinstance(exc, SyntaxError):
        facts.parse_error = f"ast: {exc.msg} at line {exc.lineno}; tree-sitter fallback used"
    else:
        facts.parse_error = f"ast: {type(exc).__name__}; tree-sitter fallback used"
    return facts


STDLIB_MODULES = frozenset(sys.stdlib_module_names)
