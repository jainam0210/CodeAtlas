"""Python resolution (SPEC §6.4, Deep tier).

Module map: every Python file is addressable by each dotted suffix of its path, so
``import pkg.a`` finds ``…/pkg/a.py`` wherever the import root is. A candidate whose
remaining prefix directory is an ancestor of the importing file (the usual ``sys.path``
roots: the repository root, a project directory, a ``src/`` layout) is preferred; one such
candidate is ``confirmed``. Otherwise a unique candidate is ``inferred``.

An import root is never itself a package: inside ``flask/``, ``import typing`` cannot mean
``flask/typing.py`` (that is ``from . import typing`` or ``flask.typing``). A top-level
standard-library name resolves to the standard library unless the repository has a package
of that name at an import root.
"""

from __future__ import annotations

import builtins
import sys
from dataclasses import dataclass

from codeatlas.parsing.facts import FileFacts, ImportFact
from codeatlas.resolve.common import (
    CLASS_KINDS,
    IMPORT_CYCLE,
    EdgeSink,
    ImportPath,
    Target,
    defines_edges,
    enclosing_chain,
    enclosing_class,
    member,
    method_by_name,
    top_level,
    unique_by_name,
    walk_mro,
)
from codeatlas.resolve.context import EdgeOut, FileRow, Lookup, SymRow, dirname

BUILTINS = frozenset(dir(builtins))
DYNAMIC_EVAL = frozenset({"eval", "exec", "compile", "__import__"})
STDLIB = frozenset(sys.stdlib_module_names)
PY = frozenset({"python"})
MAX_DEPTH = 8


def _is_ancestor(prefix: str, directory: str) -> bool:
    return prefix == "" or directory == prefix or directory.startswith(prefix + "/")


def external_for(module: str) -> Target:
    top = module.split(".", 1)[0]
    return Target.of_external(top, "stdlib" if top in STDLIB else "pypi")


@dataclass(slots=True)
class Binding:
    """A local name bound by an import."""

    target: Target
    module: str | None = None  # dotted module name for module bindings


class PythonModules:
    """Module resolution shared by every Python file in one resolution pass."""

    def __init__(self, ctx: Lookup):
        self.ctx = ctx

    def importable(self, name: str) -> list[tuple[int, str]]:
        """``(file id, import root)`` of every repository module an absolute import of
        ``name`` could mean. The repository root always counts as a root; any other
        directory only when it is not a package."""
        out: list[tuple[int, str]] = []
        depth = name.count(".") + 1
        for fid in self.ctx.python_modules(name):
            parts = self.ctx.index.files[fid].path.split("/")
            is_pkg = parts[-1].startswith("__init__.")
            if depth == 1 and not is_pkg and name in STDLIB:
                continue
            root = "/".join(parts[: len(parts) - depth - (1 if is_pkg else 0)])
            if root and self.ctx.first_existing([f"{root}/__init__.py", f"{root}/__init__.pyi"]):
                continue
            out.append((fid, root))
        return out

    def absolute(self, name: str, importer: str) -> Target:
        if not name:
            return Target.none("empty module name")
        candidates = self.importable(name)
        if not candidates:
            return Target.none(f"module {name!r} not found in the repository")
        importer_dir = dirname(importer)
        rooted: list[tuple[int, int]] = []
        for fid, prefix in candidates:
            parent = dirname(prefix) if prefix.rsplit("/", 1)[-1] == "src" else None
            if _is_ancestor(prefix, importer_dir) or (
                parent is not None and _is_ancestor(parent, importer_dir)
            ):
                rooted.append((len(prefix), fid))
        if len(rooted) == 1:
            return Target.of_file(rooted[0][1], "confirmed")
        if len(rooted) > 1:
            rooted.sort(key=lambda t: (-t[0], self.ctx.index.files[t[1]].path))
            if rooted[0][0] != rooted[1][0]:
                return Target.of_file(rooted[0][1], "inferred")
        if len(candidates) == 1:
            return Target.of_file(candidates[0][0], "inferred")
        paths = [self.ctx.index.files[f].path for f, _ in candidates]
        return Target.none(f"{len(candidates)} modules match {name!r}; ambiguous", paths)

    def relative(self, module: str, level: int, importer: str) -> Target:
        base = dirname(importer)
        for _ in range(level - 1):
            if not base:
                return Target.none("relative import goes above the repository root")
            base = dirname(base)
        rel = module.replace(".", "/")
        stem = f"{base}/{rel}" if base and rel else base or rel
        candidates = (
            [f"{stem}/__init__.py", f"{stem}/__init__.pyi"]
            if not rel
            else [f"{stem}.py", f"{stem}.pyi", f"{stem}/__init__.py", f"{stem}/__init__.pyi"]
        )
        fid = self.ctx.first_existing(candidates)
        if fid is not None:
            return Target.of_file(fid, "confirmed")
        return Target.none(f"relative module {'.' * level}{module} not found")

    def resolve(self, imp: ImportFact, importer: str, name: str | None = None) -> Target:
        module = imp.module if name is None else f"{imp.module}.{name}" if imp.module else name
        if imp.level:
            return self.relative(module, imp.level, importer)
        target = self.absolute(module, importer)
        if target.kind == "none" and not self.importable(module.split(".", 1)[0]):
            return external_for(module)
        return target


class PythonResolver:
    def __init__(self, ctx: Lookup):
        self.ctx = ctx
        self.modules = PythonModules(ctx)

    def _import_sources(
        self, file_id: int
    ) -> tuple[dict[str, tuple[ImportFact, str]], list[ImportFact]]:
        """Collect the declarations without following any imports."""
        named: dict[str, tuple[ImportFact, str]] = {}
        stars: list[ImportFact] = []
        facts = self.ctx.facts(file_id)
        for imp in facts.imports if facts is not None else ():
            if imp.kind == "import":
                name = imp.alias or imp.module.split(".", 1)[0]
                named[name] = (imp, name)
            elif imp.kind == "from":
                for n in imp.names:
                    if n.name == "*":
                        stars.append(imp)
                    else:
                        named[n.alias or n.name] = (imp, n.name)
        return named, stars

    def _binding(self, file_id: int, name: str, depth: int, seen: ImportPath) -> Binding | None:
        named, stars = self.ctx.memo(
            ("py-import-sources", file_id), lambda: self._import_sources(file_id)
        )
        importer = self.ctx.index.files[file_id].path
        source = named.get(name)
        if source is not None:
            imp, original = source
            if imp.kind == "import":
                if imp.alias:
                    return Binding(self.modules.resolve(imp, importer), imp.module)
                return Binding(
                    self.modules.resolve(ImportFact(original, "import", imp.line), importer),
                    original,
                )
            mod = self.modules.resolve(imp, importer)
            return self._from_name(imp, original, mod, importer, depth, seen)

        cycle = None
        for imp in stars:
            mod = self.modules.resolve(imp, importer)
            if mod.kind != "file" or mod.file_id is None:
                continue
            facts = self.ctx.facts(mod.file_id)
            if facts is None:
                continue
            implicit = facts.all_names is None
            if implicit and name.startswith("_"):
                continue
            if facts.all_names is not None and name not in facts.all_names:
                continue
            found = self._module_member(mod.file_id, name, depth + 1, seen, submodules=not implicit)
            if found.kind != "none":
                confidence = "inferred" if implicit else mod.confidence
                return Binding(found.weaken(confidence))
            if found.reason == IMPORT_CYCLE:
                cycle = Binding(found)
        return cycle

    def _from_name(
        self, imp: ImportFact, name: str, mod: Target, importer: str, depth: int, seen: ImportPath
    ) -> Binding:
        dotted = f"{imp.module}.{name}" if imp.module else name
        found = None
        if mod.kind == "file" and mod.file_id is not None:
            # A fresh path can reuse the full lookup; recursive queries keep their own path.
            found = (
                self._module_member(mod.file_id, name, depth + 1, seen)
                if seen
                else self.module_member(mod.file_id, name)
            )
            if found.kind == "file":
                return Binding(found.weaken(mod.confidence), dotted)
            if found.kind != "none":
                return Binding(found.weaken(mod.confidence))
        sub = self.modules.resolve(imp, importer, name)
        if sub.kind == "file":
            return Binding(sub, dotted)  # a submodule (also covers namespace packages)
        if found is not None and found.reason == IMPORT_CYCLE:
            return Binding(found)
        if mod.kind == "external":
            assert mod.external is not None
            return Binding(Target.of_external(mod.external[0], mod.external[1]))
        if mod.kind == "none":
            return Binding(mod)
        return Binding(Target.none(f"{name!r} is not defined in {imp.module or '.'}"))

    def module_member(self, file_id: int, name: str) -> Target:
        """Resolve a definition or re-export from a fresh lookup path."""
        return self.ctx.memo(
            ("py-member", file_id, name),
            lambda: self._module_member(file_id, name, 0, frozenset()),
            on_cycle=lambda: Target.none(IMPORT_CYCLE),
        )

    def _module_member(
        self, file_id: int, name: str, depth: int, seen: ImportPath, *, submodules: bool = True
    ) -> Target:
        key = (file_id, name)
        if key in seen:
            return Target.none(IMPORT_CYCLE)
        if depth > MAX_DEPTH:
            return Target.none("re-export chain too deep")
        sym = top_level(self.ctx.symbols_of(file_id), name)
        if sym is not None and sym.kind not in ("variable", "constant"):
            return Target.of_sym(sym, "confirmed")
        binding = self._binding(file_id, name, depth, seen | {key})
        if sym is not None and (binding is None or binding.target.kind == "none"):
            return Target.of_sym(sym, "confirmed")
        if binding is not None and binding.target.kind != "none":
            target = binding.target
            if target.kind == "symbol" and target.sym is not None:
                return Target.of_sym(target.sym, target.confidence, "re-exported")
            return target
        row = self.ctx.file(file_id)
        if submodules and row is not None and row.path.rsplit("/", 1)[-1].startswith("__init__."):
            directory = dirname(row.path)
            prefix = f"{directory}/{name}" if directory else name
            fid = self.ctx.first_existing(
                [f"{prefix}.py", f"{prefix}.pyi", f"{prefix}/__init__.py", f"{prefix}/__init__.pyi"]
            )
            if fid is not None:
                return Target.of_file(fid, "confirmed")
        if binding is not None:
            return binding.target
        return Target.none(f"{name!r} not found in module")

    def bases_of(self, cls: SymRow) -> list[Target]:
        return self.ctx.memo(("py-bases", cls.id), lambda: self._bases(cls))

    def _bases(self, cls: SymRow) -> list[Target]:
        out: list[Target] = []
        for base in cls.fact.bases:
            if base.name in ("object", "Generic", "Protocol"):
                continue
            out.append(self.resolve_dotted(cls.file_id, base.name, None))
        return out

    def mro(self, cls: SymRow, include_self: bool = True) -> tuple[list[tuple[SymRow, str]], bool]:
        return walk_mro(self.ctx, cls, self.bases_of, include_self=include_self)  # type: ignore[return-value]

    def find_method(self, cls: SymRow, name: str, include_self: bool = True) -> Target:
        chain, incomplete = self.mro(cls, include_self)
        for owner, conf in chain:
            found = member(self.ctx, owner, name)
            if found is not None:
                via = None if owner.id == cls.id else f"inherited from {owner.qn}"
                return Target.of_sym(found, conf, via)  # type: ignore[arg-type]
        if incomplete:
            return Target.none(f"{name!r} may be inherited from an unresolved or external base")
        return Target.none(f"{name!r} is not defined on {cls.qn} or its bases")

    def constructor(self, cls: SymRow, confidence: str) -> Target:
        init = self.find_method(cls, "__init__")
        if init.kind == "symbol":
            return init.weaken(confidence)
        return Target.of_sym(cls, confidence)  # type: ignore[arg-type]

    def resolve_dotted(self, file_id: int, text: str, enclosing: int | None) -> Target:
        """Resolve ``a.b.c`` in the scope of ``file_id`` (and the enclosing symbol)."""
        parts = text.split(".")
        head, rest, module_name = self._dotted_head(file_id, parts, enclosing)
        importer = self.ctx.index.files[file_id].path
        for part in rest:
            if head.kind in ("external", "none"):
                return head
            if head.kind == "file" and head.file_id is not None:
                found = self.module_member(head.file_id, part)
                if (
                    found.kind == "none"
                    and found.reason != IMPORT_CYCLE
                    and module_name is not None
                ):
                    found = self.modules.absolute(f"{module_name}.{part}", importer)
                module_name = f"{module_name}.{part}" if module_name else None
                head = found.weaken(head.confidence)
            elif head.kind == "symbol" and head.sym is not None and head.sym.kind in CLASS_KINDS:
                head = self.find_method(head.sym, part).weaken(head.confidence)
                module_name = None
            else:
                return Target.none(f"cannot resolve attribute {part!r} of {text!r}")
        return head

    def _dotted_head(
        self, file_id: int, parts: list[str], enclosing: int | None
    ) -> tuple[Target, list[str], str | None]:
        """Resolve the leading part of a dotted name. ``import a.b`` makes ``a.b`` usable
        even when ``a`` itself is a namespace package, so the longest imported module
        prefix is tried first."""
        binding = self._binding(file_id, parts[0], 0, frozenset())
        if binding is not None and binding.module is not None and len(parts) > 1:
            facts = self.ctx.facts(file_id)
            imported = {
                i.module
                for i in (facts.imports if facts else [])
                if i.kind == "import" and not i.alias
            }
            for k in range(len(parts) - 1, 1, -1):
                candidate = ".".join(parts[:k])
                if candidate in imported:
                    importer = self.ctx.index.files[file_id].path
                    target = self.modules.resolve(ImportFact(candidate, "import", 0), importer)
                    return target, parts[k:], candidate
        head = self.resolve_name(file_id, parts[0], enclosing)
        return head, parts[1:], binding.module if binding is not None else None

    def resolve_name(self, file_id: int, name: str, enclosing: int | None) -> Target:
        row = self.ctx.file(file_id)
        if row is None or row.facts is None:
            return Target.none("file has no facts")
        syms = self.ctx.symbols_of(file_id)
        facts = row.facts
        for idx in enclosing_chain(facts, enclosing):
            scope = syms[idx]
            if scope.kind in CLASS_KINDS and idx != enclosing:
                continue  # class bodies are not enclosing scopes for nested functions
            local = member(self.ctx, scope, name)
            if local is not None:
                return Target.of_sym(local, "confirmed")
        sym = top_level(syms, name)
        if sym is not None and sym.kind not in ("variable", "constant"):
            return Target.of_sym(sym, "confirmed")
        binding = self._binding(file_id, name, 0, frozenset())
        if sym is not None and (binding is None or binding.target.kind == "none"):
            return Target.of_sym(sym, "confirmed")
        if binding is not None:
            return binding.target
        return Target.none(f"name {name!r} is not defined or imported")

    # -- per-file resolution ---------------------------------------------------------------------
    def resolve_file(self, row: FileRow) -> list[EdgeOut]:
        facts = row.facts
        assert facts is not None
        syms = self.ctx.symbols_of(row.id)
        sink = EdgeSink(row, syms)
        defines_edges(sink)
        self._imports(row, facts, sink)
        self._inheritance(row, syms, sink)
        self._calls(row, facts, syms, sink)
        return sink.edges

    def _imports(self, row: FileRow, facts: FileFacts, sink: EdgeSink) -> None:
        for imp in facts.imports:
            src = sink.src(imp.enclosing)
            if imp.kind == "dynamic":
                meta: dict[str, object] = {}
                if imp.module != "<dynamic>":
                    t = self.modules.resolve(ImportFact(imp.module, "import", imp.line), row.path)
                    if t.kind == "file" and t.file_id is not None:
                        meta["candidate"] = self.ctx.index.files[t.file_id].path
                sink.add(
                    "imports",
                    src,
                    Target.none("dynamic import (importlib/__import__)"),
                    name=imp.module,
                    line=imp.line,
                    meta=meta,
                )
                continue
            label = "." * imp.level + imp.module
            target = self.modules.resolve(imp, row.path)
            if imp.kind == "import":
                sink.add("imports", src, target, name=label, line=imp.line)
                continue
            bindings = (
                []
                if imp.wildcard
                else [
                    (n, self._from_name(imp, n.name, target, row.path, 0, frozenset()))
                    for n in imp.names
                ]
            )
            submodules = [(n, b) for n, b in bindings if b.module is not None]
            if target.kind == "file" or not submodules:
                sink.add("imports", src, target, name=label, line=imp.line)
            for n, binding in bindings:
                t = binding.target
                full = f"{label}{n.name}" if label.endswith(".") else f"{label}.{n.name}"
                if binding.module is not None:
                    sink.add("imports", src, t, name=full, line=imp.line)
                elif target.kind == "file" and (t.kind == "symbol" or t.reason == IMPORT_CYCLE):
                    sink.add("references", src, t, name=full, line=imp.line)
            if imp.wildcard and target.file_id is not None:
                imported = self.ctx.facts(target.file_id)
                for name in imported.all_names or () if imported else ():
                    found = self.module_member(target.file_id, name)
                    if found.reason == IMPORT_CYCLE:
                        full = f"{label}{name}" if label.endswith(".") else f"{label}.{name}"
                        sink.add("references", src, found, name=full, line=imp.line)

    def _inheritance(self, row: FileRow, syms: list[SymRow], sink: EdgeSink) -> None:
        for sym in syms:
            if sym.kind not in CLASS_KINDS:
                continue
            bases = [b for b in sym.fact.bases if b.name not in ("object", "Generic", "Protocol")]
            for base, target in zip(bases, self.bases_of(sym), strict=True):
                sink.add("inherits", ("symbol", sym.id), target, name=base.name, line=base.line)

    def _calls(self, row: FileRow, facts: FileFacts, syms: list[SymRow], sink: EdgeSink) -> None:
        for call in facts.calls:
            target = self._call_target(
                row,
                facts,
                syms,
                call.callee,
                call.name,
                call.receiver,
                call.receiver_kind,
                call.enclosing,
                call.reason,
            )
            if target is None:
                continue  # builtin or external call: no edge (SPEC §6.4)
            sink.add("calls", sink.src(call.enclosing), target, name=call.callee, line=call.line)

    def _call_target(
        self,
        row: FileRow,
        facts: FileFacts,
        syms: list[SymRow],
        callee: str,
        name: str,
        receiver: str | None,
        kind: str,
        enclosing: int | None,
        reason: str | None,
    ) -> Target | None:
        if kind == "dynamic":
            return Target.none(reason or "dynamic call")
        if kind == "bare":
            if name in DYNAMIC_EVAL:
                return Target.none("dynamic evaluation (eval/exec)")
            target = self.resolve_name(row.id, name, enclosing)
            if target.kind == "none" and target.reason != IMPORT_CYCLE:
                if name in BUILTINS:
                    return None
                return unique_by_name(
                    self.ctx,
                    name,
                    lambda s: (
                        s.parent_id is None
                        and s.kind in ("function", "class")
                        and self.ctx.file_language(s.file_id) == "python"
                    ),
                )
            return self._callable(target)
        if kind == "super":
            cls = enclosing_class(syms, facts, enclosing)
            if cls is None:
                return Target.none("super() outside a class")
            return self.find_method(cls, name, include_self=False)
        if kind == "self" and receiver in ("self", "cls"):
            cls = enclosing_class(syms, facts, enclosing)
            if cls is None:
                return Target.none("self outside a class")
            return self.find_method(cls, name)
        assert receiver is not None
        head = receiver.split(".", 1)[0]
        typed = self._typed_receiver(row, facts, syms, receiver, enclosing)
        if typed is not None:
            if typed.reason == IMPORT_CYCLE:
                return typed
            if typed.kind == "external":
                return None  # instance of an external class
            assert typed.sym is not None
            return self.find_method(typed.sym, name).weaken("inferred")
        if head in ("self", "cls"):
            return method_by_name(self.ctx, name, PY, receiver)
        base = self.resolve_dotted(row.id, receiver, enclosing)
        if base.kind == "external":
            return None
        if base.kind == "file" and base.file_id is not None:
            return self._callable(self.module_member(base.file_id, name).weaken(base.confidence))
        if base.kind == "symbol" and base.sym is not None and base.sym.kind in CLASS_KINDS:
            return self.find_method(base.sym, name).weaken(base.confidence)
        if base.reason == IMPORT_CYCLE:
            return base
        return method_by_name(self.ctx, name, PY, receiver)

    def _callable(self, target: Target) -> Target | None:
        if target.kind == "external":
            return None
        if target.kind == "symbol" and target.sym is not None and target.sym.kind in CLASS_KINDS:
            return self.constructor(target.sym, target.confidence)
        if target.kind == "file":
            return Target.none("a module is not callable")
        return target

    def _typed_receiver(
        self,
        row: FileRow,
        facts: FileFacts,
        syms: list[SymRow],
        receiver: str,
        enclosing: int | None,
    ) -> Target | None:
        """``obj = ClassName(...)`` in the same scope -> the class (SPEC §6.4: inferred).
        ``self.x = ClassName(...)`` in any method of the enclosing class also counts."""
        scope_ok = {enclosing}
        cls = enclosing_class(syms, facts, enclosing) if receiver.startswith("self.") else None
        if cls is not None:
            scope_ok |= {i for i, s in enumerate(facts.symbols) if s.parent == cls.ordinal}
        value = None
        for a in facts.assigns:
            if a.var == receiver and a.enclosing in scope_ok:
                value = a.value
        if value is None:
            return None
        target = self.resolve_dotted(row.id, value, enclosing)
        if target.kind == "external" or target.reason == IMPORT_CYCLE:
            return target
        if target.kind == "symbol" and target.sym is not None and target.sym.kind in CLASS_KINDS:
            return target
        return None


def resolve_python(ctx: Lookup, row: FileRow) -> list[EdgeOut]:
    resolver: PythonResolver = ctx.memo(("py-resolver",), lambda: PythonResolver(ctx))
    return resolver.resolve_file(row)


def python_name_resolver(ctx: Lookup) -> PythonResolver:
    return ctx.memo(("py-resolver",), lambda: PythonResolver(ctx))
