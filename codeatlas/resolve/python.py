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
from collections import Counter, deque
from dataclasses import dataclass, field

from codeatlas.parsing.facts import FileFacts, ImportFact
from codeatlas.resolve.common import (
    CLASS_KINDS,
    IMPORT_CYCLE,
    LOCAL_VALUE,
    Conf,
    EdgeSink,
    ImportPath,
    Target,
    defines_edges,
    enclosing_chain,
    enclosing_class,
    member,
    method_by_name,
    one_of,
    stronger,
    top_level,
    unique_by_name,
    weakest,
)
from codeatlas.resolve.context import EdgeOut, FileRow, Lookup, SymRow, dirname

BUILTINS = frozenset(dir(builtins))
DYNAMIC_EVAL = frozenset({"eval", "exec", "compile", "__import__"})
STDLIB = frozenset(sys.stdlib_module_names)
PY = frozenset({"python"})
MAX_DEPTH = 8
MAX_MRO = 200  # classes considered for one method resolution order
MAX_BASE_DEPTH = 50
NOT_CLASSES = ("object", "Generic", "Protocol")  # bases that define no methods of interest


def _is_ancestor(prefix: str, directory: str) -> bool:
    return prefix == "" or directory == prefix or directory.startswith(prefix + "/")


def external_for(module: str) -> Target:
    top = module.split(".", 1)[0]
    return Target.of_external(top, "stdlib" if top in STDLIB else "pypi")


def certainty(row: FileRow) -> Conf:
    """The best confidence for what a name in this file means. With a syntax error the
    scopes are a guess: the parameters of a broken ``def`` line, for one, are missing."""
    partial = row.facts is not None and row.facts.parse_status == "partial"
    return "inferred" if partial else "confirmed"


@dataclass(slots=True)
class Binding:
    """What a name is bound to."""

    target: Target
    module: str | None = None  # dotted module name for module bindings
    #: The name has a value here that cannot be determined, so a definition of the same name
    #: elsewhere in the repository is not a candidate.
    opaque: bool = False


@dataclass(slots=True)
class ScopeImports:
    """The import statements that bind names in one scope."""

    named: dict[str, list[tuple[ImportFact, str]]] = field(default_factory=dict)
    stars: list[ImportFact] = field(default_factory=list)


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


@dataclass(slots=True)
class MroEntry:
    """A class in a method resolution order; ``sym`` is None for one outside the
    repository, which is identified by its package and name."""

    key: int | tuple[str, str]
    sym: SymRow | None
    confidence: Conf  # of the inheritance edges that lead to it


def merge_c3(orders: list[list[MroEntry]]) -> tuple[list[MroEntry], bool]:
    """The C3 merge. When no consistent order exists, the first remaining class is taken
    and the second value is False."""
    best: dict[int | tuple[str, str], MroEntry] = {}
    for entry in (e for order in orders for e in order):
        known = best.get(entry.key)
        if known is None or stronger(entry.confidence, known.confidence):
            best[entry.key] = entry
    queues = [deque(e.key for e in order) for order in orders if order]
    later = Counter(key for queue in queues for key in list(queue)[1:])
    out: list[MroEntry] = []
    consistent = True
    while queues:
        key = next((q[0] for q in queues if not later[q[0]]), None)
        if key is None:
            consistent = False
            key = queues[0][0]
        out.append(best[key])
        for queue in queues:
            if queue[0] == key:
                queue.popleft()
                if queue:
                    later[queue[0]] -= 1
            elif not consistent and key in queue:
                queue.remove(key)
                later[key] -= 1
        queues = [q for q in queues if q]
    return out, consistent


class PythonResolver:
    def __init__(self, ctx: Lookup):
        self.ctx = ctx
        self.modules = PythonModules(ctx)

    def _import_sources(self, file_id: int) -> dict[int | None, ScopeImports]:
        """The imports of each scope (symbol index, None for the module), without following
        any. ``global`` names belong to the module."""
        scopes: dict[int | None, ScopeImports] = {}
        facts = self.ctx.facts(file_id)

        def bind(imp: ImportFact, name: str, original: str) -> None:
            scope = imp.enclosing
            if facts is not None and scope is not None and name in facts.symbols[scope].globals:
                scope = None
            named = scopes.setdefault(scope, ScopeImports()).named
            named.setdefault(name, []).append((imp, original))

        for imp in facts.imports if facts is not None else ():
            if imp.kind == "import":
                name = imp.alias or imp.module.split(".", 1)[0]
                bind(imp, name, name)
            elif imp.kind == "from":
                for n in imp.names:
                    if n.name == "*":
                        scopes.setdefault(imp.enclosing, ScopeImports()).stars.append(imp)
                    else:
                        bind(imp, n.alias or n.name, n.name)
        return scopes

    def _scopes(self, file_id: int) -> dict[int | None, ScopeImports]:
        return self.ctx.memo(("py-import-sources", file_id), lambda: self._import_sources(file_id))

    def _defined(
        self, sym: SymRow, depth: int, seen: ImportPath, *, in_order: bool = False
    ) -> Binding:
        """What a name means that the module defines as ``sym`` and may also import. The
        later statement counts. Where the order is not certain, nothing is ``confirmed``.

        ``in_order``: the name is used by code that runs while the module is loaded, perhaps
        before the last statement that binds it."""
        own = Binding(Target.of_sym(sym, "confirmed"))
        imports = self._scopes(sym.file_id).get(None)
        if imports is None:
            return own
        named = [imp for imp, _ in imports.named.get(sym.name, ())]
        rivals = named or imports.stars
        # An import in a function (`global`) runs at an unknown time.
        later = [i for i in rivals if i.enclosing is not None or i.line > sym.fact.start_line]
        # A definition that is not in the first column is conditional (`try`, `if`).
        if not later and sym.fact.start_col == 0 and not in_order:
            return own
        binding = self._binding(sym.file_id, sym.name, depth, seen)
        if binding is None:
            # `from x import *` after the definition, where x is not in the repository.
            importer = self.ctx.index.files[sym.file_id].path
            unknown = any(self.modules.resolve(i, importer).kind != "file" for i in later)
            return Binding(own.target.weaken("inferred")) if unknown else own
        target = binding.target
        # The import leads back here, perhaps through the modules that this lookup came from.
        if target.reason == IMPORT_CYCLE or (target.sym is not None and target.sym.id == sym.id):
            return own
        if later and target.kind in ("symbol", "file"):
            return Binding(target.weaken("inferred"), binding.module)
        return Binding(own.target.weaken("inferred"))

    def _binding(
        self,
        file_id: int,
        name: str,
        depth: int,
        seen: ImportPath,
        scope: int | None = None,
    ) -> Binding | None:
        """What the imports of one scope bind ``name`` to."""
        imports = self._scopes(file_id).get(scope)
        if imports is None:
            return None
        importer = self.ctx.index.files[file_id].path
        sources = imports.named.get(name)
        if sources is not None:
            bindings = [
                self._imported(imp, original, importer, depth, seen) for imp, original in sources
            ]
            target = one_of(self.ctx, [b.target for b in bindings], f"imports bind {name!r}")
            same = [b for b in bindings if b.target.file_id == target.file_id]
            conflict = target.kind == "none" and any(b.target.kind != "none" for b in bindings)
            return Binding(target, same[-1].module if same else None, conflict)

        cycle = None
        for imp in imports.stars:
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

    def _imported(
        self, imp: ImportFact, original: str, importer: str, depth: int, seen: ImportPath
    ) -> Binding:
        """What one import statement binds for the name ``original``."""
        if imp.kind != "import":
            mod = self.modules.resolve(imp, importer)
            return self._from_name(imp, original, mod, importer, depth, seen)
        if imp.alias:
            return Binding(self.modules.resolve(imp, importer), imp.module)
        head = ImportFact(original, "import", imp.line)
        return Binding(self.modules.resolve(head, importer), original)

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
            return self._defined(sym, depth, seen | {key}).target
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
        return [
            self.resolve_dotted(cls.file_id, base.name, cls.fact.parent)
            for base in cls.fact.bases
            if base.name not in NOT_CLASSES
        ]

    def mro(self, cls: SymRow) -> tuple[list[tuple[SymRow, Conf]], bool]:
        """Python's method resolution order (C3) over the bases in the repository, and
        whether some base is not in it.

        A base that is external or unresolved keeps its place in the order: it may define
        any method, so the classes after it are ``inferred``. So is everything when the
        bases have no consistent order (Python raises TypeError for such a class)."""
        return self.ctx.memo(("py-mro", cls.id), lambda: self._mro(cls))

    def _mro(self, cls: SymRow) -> tuple[list[tuple[SymRow, Conf]], bool]:
        done: dict[int, list[MroEntry]] = {}
        consistent = True

        def linearize(sym: SymRow, path: frozenset[int]) -> list[MroEntry]:
            nonlocal consistent
            if sym.id in done:
                return done[sym.id]
            path = path | {sym.id}
            orders: list[list[MroEntry]] = []
            direct: list[MroEntry] = []
            names = [b.name for b in sym.fact.bases if b.name not in NOT_CLASSES]
            for name, base in zip(names, self.bases_of(sym), strict=True):
                known = base.sym if base.kind == "symbol" else None
                if known is None or known.kind not in CLASS_KINDS or len(done) > MAX_MRO:
                    package = base.external[0] if base.external else ""
                    order = [MroEntry((package, name.rsplit(".", 1)[-1]), None, "confirmed")]
                elif known.id in path or len(path) > MAX_BASE_DEPTH:
                    consistent = False
                    continue
                else:
                    order = [
                        MroEntry(e.key, e.sym, weakest(e.confidence, base.confidence))
                        for e in linearize(known, path)
                    ]
                orders.append(order)
                direct.append(order[0])
            merged, ok = merge_c3([*orders, direct])
            consistent = consistent and ok
            done[sym.id] = [MroEntry(sym.id, sym, "confirmed"), *merged]
            return done[sym.id]

        order = linearize(cls, frozenset())
        out: list[tuple[SymRow, Conf]] = []
        certain: Conf = "confirmed"
        for entry in order:
            if entry.sym is None:
                certain = weakest(certain, "inferred")
                continue
            certain = weakest(certain, entry.confidence)
            own = entry.sym.id == cls.id
            out.append((entry.sym, certain if consistent or own else weakest(certain, "inferred")))
        return out, any(e.sym is None for e in order)

    def find_method(self, cls: SymRow, name: str, include_self: bool = True) -> Target:
        chain, incomplete = self.mro(cls)
        for owner, conf in chain if include_self else chain[1:]:
            found = member(self.ctx, owner, name)
            if found is not None:
                via = None if owner.id == cls.id else f"inherited from {owner.qn}"
                return Target.of_sym(found, conf, via)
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
        binding = self._scoped(file_id, parts[0], enclosing)
        if binding.module is not None and len(parts) > 1:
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
        return binding.target, parts[1:], binding.module

    def _scoped(self, file_id: int, name: str, enclosing: int | None) -> Binding:
        """Resolve a name as Python does: in the innermost scope that binds it, by a
        definition, an import, a parameter or an assignment."""
        row = self.ctx.file(file_id)
        if row is None or row.facts is None:
            return Binding(Target.none("file has no facts"))
        syms = self.ctx.symbols_of(file_id)
        facts = row.facts
        chain = enclosing_chain(facts, enclosing)
        for idx in chain:
            scope = syms[idx]
            if scope.kind in CLASS_KINDS and idx != enclosing:
                continue  # class bodies are not enclosing scopes for nested functions
            if name in scope.fact.globals:
                break
            local = member(self.ctx, scope, name)
            binding = self._binding(file_id, name, 0, frozenset(), idx)
            assigned = name in scope.fact.locals
            if local is not None:
                certain = not assigned and binding is None
                return Binding(Target.of_sym(local, "confirmed" if certain else "inferred"))
            if binding is not None:
                # `from a import f` and `f = None` in one function: either may be called.
                return (
                    Binding(binding.target.weaken("inferred"), binding.module)
                    if assigned
                    else binding
                )
            if assigned:
                return Binding(Target.none(f"{name!r} {LOCAL_VALUE}"), opaque=True)
        sym = top_level(syms, name)
        if sym is not None and sym.kind not in ("variable", "constant"):
            in_order = all(syms[i].kind in CLASS_KINDS for i in chain)
            return self._defined(sym, 0, frozenset(), in_order=in_order)
        binding = self._binding(file_id, name, 0, frozenset())
        if sym is not None and (binding is None or binding.target.kind == "none"):
            return Binding(Target.of_sym(sym, "confirmed"))
        return binding or Binding(Target.none(f"name {name!r} is not defined or imported"))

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
            bases = [b for b in sym.fact.bases if b.name not in NOT_CLASSES]
            for base, target in zip(bases, self.bases_of(sym), strict=True):
                target = target.weaken(certainty(row))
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
                call.shadowed,
            )
            if target is None:
                continue  # builtin or external call: no edge (SPEC §6.4)
            target = target.weaken(certainty(row))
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
        shadowed: bool,
    ) -> Target | None:
        if kind == "dynamic":
            return Target.none(reason or "dynamic call")
        if shadowed:
            if receiver is not None:
                return method_by_name(self.ctx, name, PY, receiver)
            return Target.none(f"{name!r} {LOCAL_VALUE}")
        if kind == "bare":
            if name in DYNAMIC_EVAL:
                return Target.none("dynamic evaluation (eval/exec)")
            bound = self._scoped(row.id, name, enclosing)
            target = bound.target
            if target.kind == "none" and target.reason != IMPORT_CYCLE and not bound.opaque:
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
