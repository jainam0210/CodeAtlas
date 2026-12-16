"""Java and Kotlin resolution (SPEC §6.4, Standard tier).

Types resolve through the file's own declarations, single-type imports, the same package,
and wildcard imports, in that order (``confirmed`` when exactly one class matches).
Method calls on objects are ``inferred`` by method name on imported and same-package
classes; ``this``/bare calls search the enclosing class and its resolved bases.
"""

from __future__ import annotations

from codeatlas.resolve.common import (
    CLASS_KINDS,
    Conf,
    EdgeSink,
    Target,
    defines_edges,
    enclosing_class,
    walk_mro,
)
from codeatlas.resolve.context import EdgeOut, FileRow, Lookup, SymRow

JDK_PREFIXES = ("java.", "javax.", "jdk.", "sun.", "kotlin.", "kotlinx.", "android.", "androidx.")
IMPLICIT = frozenset(
    [
        "String",
        "Object",
        "Integer",
        "Long",
        "Double",
        "Float",
        "Boolean",
        "Character",
        "Byte",
        "Short",
        "Math",
        "System",
        "Thread",
        "Exception",
        "RuntimeException",
        "IllegalArgumentException",
        "IllegalStateException",
        "Override",
        "StringBuilder",
        "Iterable",
        "Comparable",
        "Runnable",
        "Number",
        "Void",
        "Enum",
        "Record",
        "Any",
        "Unit",
        "Int",
        "List",
        "Map",
        "Set",
        "Array",
        "MutableList",
        "MutableMap",
        "MutableSet",
        "Pair",
        "Triple",
        "println",
        "print",
        "listOf",
        "mapOf",
        "setOf",
        "mutableListOf",
        "mutableMapOf",
        "mutableSetOf",
        "arrayOf",
        "require",
        "check",
        "error",
        "lazy",
        "run",
        "let",
        "also",
        "apply",
        "with",
        "repeat",
        "TODO",
    ]
)


def _ecosystem(name: str) -> str:
    return "stdlib" if name.startswith(JDK_PREFIXES) else "maven"


NO_OVERLOAD = "no overload fits: "


def _accepts(method: SymRow, argc: int | None) -> bool:
    """Whether a call with ``argc`` arguments can mean this method."""
    params = method.fact.params
    if params is None or argc is None:
        return True
    required = sum(1 for p in params if not p.endswith(("...", "=")))
    return required <= argc and (argc <= len(params) or any("..." in p for p in params))


def _best(methods: list[SymRow], argc: int | None) -> list[SymRow]:
    """The applicable methods. One that takes exactly these arguments is preferred to
    varargs and default values, as both compilers do."""
    fitting = [m for m in methods if _accepts(m, argc)]
    exact = [
        m
        for m in fitting
        if m.fact.params is not None
        and len(m.fact.params) == argc
        and not any("..." in p for p in m.fact.params)
    ]
    return exact or fitting


def _head(method: SymRow) -> list[str]:
    """Modifiers and return type."""
    return (method.fact.signature or "").split("(", 1)[0].split()


def _hidden(method: SymRow, inherited: list[SymRow]) -> list[SymRow]:
    """The inherited methods that ``method`` overrides: those with the same parameter types.
    If types differ in name only (``T`` and ``User``), an explicit override decides."""
    params = method.fact.params
    same_count = [m for m in inherited if len(m.fact.params or ()) == len(params or ())]
    same_types = [m for m in same_count if m.fact.params == params]
    if same_types or not ("override" in _head(method) or "Override" in method.fact.decorators):
        return same_types
    return same_count


class JvmResolver:
    def __init__(self, ctx: Lookup, language: str):
        self.ctx = ctx
        self.language = language

    def _classes_named(self, file_ids: list[int], name: str) -> list[SymRow]:
        out: list[SymRow] = []
        for fid in file_ids:
            out.extend(
                s for s in self.ctx.symbols_of(fid) if s.name == name and s.kind in CLASS_KINDS
            )
        return out

    def _qn_class(self, qn: str) -> list[SymRow]:
        return [s for s in self.ctx.symbols_qn(qn) if s.kind in CLASS_KINDS]

    def resolve_type(self, row: FileRow, name: str) -> Target:
        return self.ctx.memo(("jvm-type", row.id, name), lambda: self._resolve_type(row, name))

    def _resolve_type(self, row: FileRow, name: str) -> Target:
        facts = row.facts
        assert facts is not None
        if "." in name:
            found = self._qn_class(name)
            if len(found) == 1:
                return Target.of_sym(found[0], "confirmed")
            head, rest = name.split(".", 1)
            outer = self.resolve_type(row, head)
            if outer.kind == "symbol" and outer.sym is not None:
                inner = [
                    c
                    for c in self.ctx.children(outer.sym)
                    if c.name == rest.split(".")[-1] and c.kind in CLASS_KINDS
                ]
                if len(inner) == 1:
                    return Target.of_sym(inner[0], outer.confidence)
            if name.startswith(JDK_PREFIXES):
                return Target.of_external(name, "stdlib")
            return Target.none(f"type {name!r} not found")
        own = [s for s in self.ctx.symbols_of(row.id) if s.name == name and s.kind in CLASS_KINDS]
        if own:
            return Target.of_sym(own[-1], "confirmed")
        for imp in facts.imports:
            if imp.wildcard or imp.names:
                continue
            local = imp.alias or imp.module.rsplit(".", 1)[-1]
            if local == name:
                found = self._qn_class(imp.module)
                if len(found) == 1:
                    return Target.of_sym(found[0], "confirmed")
                if not found:
                    return Target.of_external(imp.module, _ecosystem(imp.module))
                return Target.none(
                    f"{len(found)} classes named {imp.module}", (f.qn for f in found)
                )
        if facts.package is not None:
            same = [
                s
                for s in self._classes_named(
                    self.ctx.package_files(self.language, facts.package), name
                )
                if s.parent_id is None
            ]
            if len(same) == 1:
                return Target.of_sym(same[0], "confirmed")
            if len(same) > 1:
                return Target.none(
                    f"{len(same)} classes named {name!r} in the package", (s.qn for s in same)
                )
        wild: list[SymRow] = []
        for imp in facts.imports:
            if imp.wildcard:
                wild.extend(
                    s
                    for s in self._classes_named(
                        self.ctx.package_files(self.language, imp.module), name
                    )
                    if s.parent_id is None
                )
        if len(wild) == 1:
            return Target.of_sym(wild[0], "confirmed")
        if len(wild) > 1:
            return Target.none(
                f"{len(wild)} classes named {name!r} via wildcard imports", (s.qn for s in wild)
            )
        if name in IMPLICIT:
            return Target.of_external(name, "stdlib")
        return Target.none(f"type {name!r} not found")

    def bases_of(self, cls: SymRow) -> list[Target]:
        row = self.ctx.file(cls.file_id)
        if row is None:
            return []
        return [self.resolve_type(row, b.name) for b in cls.fact.bases]

    def _pick(self, cands: list[SymRow], argc: int | None, confidence: str, what: str) -> Target:
        if not cands:
            return Target.none(f"no definition of {what} found")
        best = _best(cands, argc)
        if len(best) == 1:
            return Target.of_sym(best[0], confidence)  # type: ignore[arg-type]
        if not best:
            return Target.none(f"{NO_OVERLOAD}{what} with {argc} arguments", (c.qn for c in cands))
        return Target.none(f"{len(best)} candidates for {what}; ambiguous", (c.qn for c in best))

    def find_method(
        self, cls: SymRow, name: str, argc: int | None, include_self: bool = True
    ) -> Target:
        """Overloads are collected over the whole hierarchy, because a call can mean an
        inherited one although the class itself has a method of that name."""
        chain, incomplete = walk_mro(self.ctx, cls, self.bases_of, include_self=include_self)
        methods: list[SymRow] = []
        confidence: dict[int, Conf] = {}
        for owner, conf in chain:
            own = [
                c
                for c in self.ctx.children(owner)
                if c.name == name
                and c.kind in ("method", "function")
                and (owner.id == cls.id or "private" not in _head(c))
            ]
            hidden = {h.id for m in methods for h in _hidden(m, own)}
            methods += [m for m in own if m.id not in hidden]
            confidence.update((m.id, conf) for m in own)
        if methods:
            found = self._pick(methods, argc, "confirmed", f"{cls.qn}.{name}")
            return found.weaken(confidence[found.sym.id]) if found.sym is not None else found
        if incomplete:
            return Target.none(f"{name!r} may be inherited from an unresolved or external base")
        return Target.none(f"{name!r} is not defined on {cls.qn} or its bases")

    def constructor(self, cls: SymRow, argc: int | None, confidence: str) -> Target:
        ctors = [c for c in self.ctx.children(cls) if c.name == cls.name and c.kind == "method"]
        if _best(ctors, argc):
            return self._pick(ctors, argc, confidence, f"{cls.qn} constructor")
        # No constructor is written, or not this one (a record's canonical constructor).
        return Target.of_sym(cls, confidence)  # type: ignore[arg-type]

    def _visible_classes(self, row: FileRow) -> list[SymRow]:
        facts = row.facts
        assert facts is not None
        out = [s for s in self.ctx.symbols_of(row.id) if s.kind in CLASS_KINDS]
        if facts.package is not None:
            for fid in self.ctx.package_files(self.language, facts.package):
                out.extend(s for s in self.ctx.symbols_of(fid) if s.kind in CLASS_KINDS)
        for imp in facts.imports:
            if imp.wildcard:
                for fid in self.ctx.package_files(self.language, imp.module):
                    out.extend(s for s in self.ctx.symbols_of(fid) if s.kind in CLASS_KINDS)
            elif not imp.names:
                out.extend(self._qn_class(imp.module))
        unique: dict[int, SymRow] = {s.id: s for s in out}
        return sorted(unique.values(), key=lambda s: s.qn)

    def resolve_file(self, row: FileRow) -> list[EdgeOut]:
        facts = row.facts
        assert facts is not None
        syms = self.ctx.symbols_of(row.id)
        sink = EdgeSink(row, syms)
        defines_edges(sink)
        static_names: dict[str, list[SymRow]] = {}
        for imp in facts.imports:
            src = sink.src(imp.enclosing)
            if imp.wildcard:
                files = self.ctx.package_files(self.language, imp.module)
                if files:
                    for fid in sorted(files, key=lambda f: self.ctx.index.files[f].path):
                        sink.add(
                            "imports",
                            src,
                            Target.of_file(fid, "confirmed"),
                            name=imp.module,
                            line=imp.line,
                        )
                else:
                    sink.add(
                        "imports",
                        src,
                        Target.of_external(imp.module, _ecosystem(imp.module)),
                        name=imp.module,
                        line=imp.line,
                    )
                continue
            owner = self._qn_class(imp.module)
            if len(owner) == 1:
                cls = owner[0]
                sink.add(
                    "imports",
                    src,
                    Target.of_file(cls.file_id, "confirmed"),
                    name=imp.module,
                    line=imp.line,
                )
                for n in imp.names:  # static imports
                    members = [c for c in self.ctx.children(cls) if c.name == n.name]
                    member_t = (
                        Target.of_sym(members[-1], "confirmed")
                        if members
                        else Target.none(f"{n.name!r} not found on {cls.qn}")
                    )
                    static_names[n.alias or n.name] = members
                    sink.add(
                        "references", src, member_t, name=f"{imp.module}.{n.name}", line=imp.line
                    )
                if not imp.names:
                    sink.add(
                        "references",
                        src,
                        Target.of_sym(cls, "confirmed"),
                        name=imp.module,
                        line=imp.line,
                    )
            elif not owner:
                # Kotlin can import top-level functions: package + name.
                pkg, _, leaf = imp.module.rpartition(".")
                tops = (
                    [
                        s
                        for fid in self.ctx.package_files(self.language, pkg)
                        for s in self.ctx.symbols_of(fid)
                        if s.name == leaf and s.parent_id is None
                    ]
                    if pkg
                    else []
                )
                if tops:
                    sink.add(
                        "imports",
                        src,
                        Target.of_file(tops[0].file_id, "confirmed"),
                        name=imp.module,
                        line=imp.line,
                    )
                    static_names[imp.alias or leaf] = tops
                else:
                    sink.add(
                        "imports",
                        src,
                        Target.of_external(imp.module, _ecosystem(imp.module)),
                        name=imp.module,
                        line=imp.line,
                    )
            else:
                sink.add(
                    "imports",
                    src,
                    Target.none("ambiguous import", (o.qn for o in owner)),
                    name=imp.module,
                    line=imp.line,
                )
        for sym in syms:
            if sym.kind in CLASS_KINDS:
                for base, base_t in zip(sym.fact.bases, self.bases_of(sym), strict=True):
                    edge = "implements" if base.relation == "implements" else "inherits"
                    sink.add(edge, ("symbol", sym.id), base_t, name=base.name, line=base.line)
        visible: list[SymRow] | None = None
        for call in facts.calls:
            src = sink.src(call.enclosing)
            call_cls = enclosing_class(syms, facts, call.enclosing)
            target: Target | None
            if call.receiver_kind == "new":
                t = self.resolve_type(row, call.name)
                target = (
                    None
                    if t.kind == "external"
                    else (
                        self.constructor(t.sym, call.argc, t.confidence)
                        if t.kind == "symbol" and t.sym
                        else t
                    )
                )
            elif call.receiver is None:
                target = self._bare(row, call_cls, call.name, call.argc, static_names)
            elif call.receiver_kind in ("self", "super"):
                target = (
                    self.find_method(
                        call_cls, call.name, call.argc, include_self=call.receiver_kind == "self"
                    )
                    if call_cls
                    else Target.none("outside a class")
                )
            else:
                target = self._on_object(
                    row, facts, call.receiver, call.name, call.argc, call.enclosing
                )
                if target is not None and target.kind == "none" and target.reason == "infer":
                    if visible is None:
                        visible = self._visible_classes(row)
                    cands = [
                        c
                        for v in visible
                        for c in self.ctx.children(v)
                        if c.name == call.name
                        and c.kind in ("method", "function")
                        and _accepts(c, call.argc)
                    ]
                    target = self._pick(cands, call.argc, "inferred", f"method {call.name!r}")
                    if target.kind == "symbol":
                        target.reason = "method name match on imported/same-package classes"
                    elif not cands:
                        # No visible class declares it: an external receiver
                        # (``System.out.println``); there is no in-repo edge to record.
                        target = None
            if target is not None:
                sink.add("calls", src, target, name=call.callee, line=call.line)
        return sink.edges

    def _bare(
        self,
        row: FileRow,
        cls: SymRow | None,
        name: str,
        argc: int | None,
        static: dict[str, list[SymRow]],
    ) -> Target | None:
        unfit: Target | None = None
        if cls is not None:
            found = self.find_method(cls, name, argc)
            if found.kind == "symbol":
                return found
            if found.candidates:
                if not (found.reason or "").startswith(NO_OVERLOAD):
                    return found  # ambiguous: a function outside the class is not meant
                unfit = found
        if name in static:
            return self._pick(static[name], argc, "confirmed", name)
        tops = [
            s
            for s in self.ctx.symbols_of(row.id)
            if s.name == name and s.parent_id is None and s.kind == "function"
        ]
        if tops:
            return self._pick(tops, argc, "confirmed", name)
        if name[:1].isupper():  # Kotlin constructor call `Foo()`
            t = self.resolve_type(row, name)
            if t.kind == "external":
                return None
            if t.kind == "symbol" and t.sym is not None:
                return self.constructor(t.sym, argc, t.confidence)
        facts = row.facts
        if facts is not None and facts.package is not None:
            pkg_funcs = [
                s
                for fid in self.ctx.package_files(self.language, facts.package)
                for s in self.ctx.symbols_of(fid)
                if s.name == name and s.parent_id is None and s.kind == "function"
            ]
            if pkg_funcs:
                return self._pick(pkg_funcs, argc, "confirmed", name)
        if unfit is not None:
            return unfit
        if name in IMPLICIT:
            return None
        if cls is None and not self.ctx.symbols_named(name):
            # A top-level call of a name nothing in the repository defines: a library or
            # DSL function (Gradle's ``plugins { }``), not a repository edge.
            return None
        return Target.none(f"{name!r} is not defined in the enclosing class or imported")

    def _on_object(
        self,
        row: FileRow,
        facts: object,
        receiver: str,
        name: str,
        argc: int | None,
        enclosing: int | None,
    ) -> Target | None:
        assert row.facts is not None
        value = None
        for a in row.facts.assigns:
            if a.var == receiver and a.enclosing == enclosing:
                value = a.value
        if value is not None:
            t = self.resolve_type(row, value)
            if t.kind == "external":
                return None
            if t.kind == "symbol" and t.sym is not None:
                return self.find_method(t.sym, name, argc).weaken("inferred")
        if receiver[:1].isupper() and receiver.replace(".", "").isidentifier():
            t = self.resolve_type(row, receiver)
            if t.kind == "external":
                return None
            if t.kind == "symbol" and t.sym is not None:
                return self.find_method(t.sym, name, argc).weaken(t.confidence)
        return Target.none("infer")


def resolve_jvm(ctx: Lookup, row: FileRow) -> list[EdgeOut]:
    lang = row.language or "java"
    resolver: JvmResolver = ctx.memo(("jvm-resolver", lang), lambda: JvmResolver(ctx, lang))
    return resolver.resolve_file(row)
