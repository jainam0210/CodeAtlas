"""Rust resolution (SPEC §6.4, Standard tier).

Module paths are ``<crate>::a::b`` (computed at parse time from Cargo.toml). ``mod x;``
and ``use crate::…``/``self::``/``super::`` paths resolve to files and symbols in the
crate and are ``confirmed``; other crates are external (``std``/``core``/``alloc`` as
stdlib). Calls are never more than ``inferred``: macros, traits and features are not
modelled. Method calls on values are ``inferred`` by a unique method name.

A package can have several crates: ``src/lib.rs``, ``src/main.rs``, ``src/bin/*.rs``,
tests, examples. ``src/lib.rs`` and ``src/main.rs`` have the same module path, so a path
that ends in the crate root is looked up in the root file(s) of the importing file.
"""

from __future__ import annotations

from codeatlas.resolve.common import CLASS_KINDS, EdgeSink, Target, defines_edges, unique_by_name
from codeatlas.resolve.context import EdgeOut, FileRow, Lookup, SymRow

STD_CRATES = frozenset({"std", "core", "alloc", "proc_macro", "test"})
RUST_PRELUDE = frozenset(
    [
        "Some",
        "None",
        "Ok",
        "Err",
        "Box",
        "Vec",
        "String",
        "Option",
        "Result",
        "drop",
        "panic",
        "println",
        "print",
        "eprintln",
        "format",
        "vec",
        "assert",
        "assert_eq",
        "assert_ne",
        "write",
        "writeln",
        "Default",
        "Clone",
        "From",
        "Into",
    ]
)


class RustResolver:
    def __init__(self, ctx: Lookup):
        self.ctx = ctx

    def _absolute(self, row: FileRow, path: str) -> list[str] | None:
        """Path segments relative to the crate root, or None for another crate."""
        facts = row.facts
        assert facts is not None
        here = facts.module.split("::")
        crate = here[0]
        parts = [p for p in path.split("::") if p]
        if not parts:
            return None
        if parts[0] == "crate":
            if self._is_target(row):  # src/bin/tool.rs is the root of its own crate
                return [*here, *parts[1:]]
            return [crate, *parts[1:]]
        if parts[0] in ("self", "super"):
            base = list(here)
            while parts and parts[0] in ("self", "super"):
                if parts.pop(0) == "super" and len(base) > 1:
                    base.pop()
            return base + parts
        if parts[0] == crate:
            return parts
        # A bare path names a child module of the current module (2018 edition) or a crate.
        if self.ctx.rust_module("::".join([*here, parts[0]])):
            return [*here, *parts]
        return None

    def _source_dir(self, row: FileRow) -> str | None:
        """The directory of the package's modules, from the parse context."""
        context = row.facts.context_key if row.facts is not None else ""
        return context.split("@", 1)[1] if "@" in context else None

    def _package_dir(self, row: FileRow) -> str | None:
        """The directory of Cargo.toml: files in and outside ``src`` share it."""
        source = self._source_dir(row)
        if source is None or source.rsplit("/", 1)[-1] != "src":
            return source
        return source.rpartition("/")[0]

    def _is_target(self, row: FileRow) -> bool:
        """Binaries, tests, examples and benchmarks other than ``src/main.rs``: each is a
        crate that Cargo builds from one root file."""
        source = self._source_dir(row)
        if source is None:
            return False
        rel = row.path[len(source) :].lstrip("/").split("/")
        in_src = source.rsplit("/", 1)[-1] == "src"
        if rel[0] not in (("bin",) if in_src else ("tests", "examples", "benches")):
            return rel == ["build.rs"] and not in_src
        return len(rel) == 2 or (len(rel) == 3 and rel[2] == "main.rs")

    def _roots(self, row: FileRow) -> list[int]:
        """The root files (``lib.rs``, ``main.rs``) of the crates that contain a file: the
        ones that declare its top module, or all of them if none visibly does."""
        return self.ctx.memo(("rs-roots", row.id), lambda: self._find_roots(row))

    def _find_roots(self, row: FileRow) -> list[int]:
        assert row.facts is not None
        crate, *modules = row.facts.module.split("::")
        roots = self._same_package(row, self.ctx.rust_module(crate))
        if row.id in roots:
            return [row.id]
        declaring = [
            fid
            for fid in roots
            if (facts := self.ctx.facts(fid)) is not None
            and any(i.kind == "mod" and i.module == modules[0] for i in facts.imports)
        ]
        return declaring or roots

    def _same_package(self, row: FileRow, files: list[int]) -> list[int]:
        """Packages in one repository can have the same name; prefer the file's own."""
        if len(files) < 2:
            return files
        package = self._package_dir(row)
        own = [
            f
            for f in files
            if (other := self.ctx.file(f)) is not None and self._package_dir(other) == package
        ]
        return own or files

    def module_files(self, row: FileRow, module: str, *, library: bool = False) -> list[int]:
        """The files that can be ``module`` as seen from ``row``; more than one is
        ambiguous. ``library``: the path names the crate, as only its users do."""
        files = self._same_package(row, self.ctx.rust_module(module))
        if len(files) > 1 and "::" not in module:
            lib = [f for f in files if self.ctx.index.files[f].path.endswith("lib.rs")]
            roots = lib if library and lib else self._roots(row)
            files = [f for f in files if f in roots] or files
        return sorted(files, key=lambda f: self.ctx.index.files[f].path)

    def _ambiguous(self, files: list[int], what: str) -> Target:
        paths = [self.ctx.index.files[f].path for f in files]
        return Target.none(f"{what} can be {len(files)} files; ambiguous", paths)

    def resolve_path(self, row: FileRow, path: str) -> Target:
        """A module, or an item inside a module, named by a Rust path."""
        parts = self._absolute(row, path)
        if parts is None:
            head = path.split("::", 1)[0]
            return Target.of_external(head, "stdlib" if head in STD_CRATES else "cargo")
        library = path.split("::", 1)[0] == parts[0]
        for k in range(len(parts), 0, -1):
            module = "::".join(parts[:k])
            files = self.module_files(row, module, library=library)
            if not files:
                continue
            rest = parts[k:]
            if not rest:
                if len(files) > 1:
                    return self._ambiguous(files, f"module {module}")
                return Target.of_file(files[0], "confirmed")
            qn = "::".join([module, *rest])
            syms = [s for s in self.ctx.symbols_qn(qn) if s.file_id in files]
            if syms:
                items = [s for s in syms if s.kind in CLASS_KINDS | {"function"}] or syms
                if len(items) == 1:
                    return Target.of_sym(items[0], "confirmed")
                paths = (f"{s.qn} ({self.ctx.index.files[s.file_id].path})" for s in items)
                ambiguous = Target.none(f"{len(items)} definitions of {qn}; ambiguous", paths)
                if len({s.file_id for s in items}) == 1:  # `#[cfg]` variants in one file
                    ambiguous.file_id = items[0].file_id
                return ambiguous
            return Target.none(f"{'::'.join(rest)!r} not found in module {module}")
        return Target.none(f"module path {path!r} not found in the crate")

    def bindings(self, row: FileRow) -> dict[str, Target]:
        return self.ctx.memo(("rs-bindings", row.id), lambda: self._bindings(row))

    def _bindings(self, row: FileRow) -> dict[str, Target]:
        facts = row.facts
        assert facts is not None
        out: dict[str, Target] = {}
        for imp in facts.imports:
            if imp.kind == "use" and not imp.wildcard:
                if imp.names:
                    for n in imp.names:
                        out[n.alias or n.name] = self.resolve_path(row, f"{imp.module}::{n.name}")
                else:
                    out[imp.alias or imp.module.rsplit("::", 1)[-1]] = self.resolve_path(
                        row, imp.module
                    )
            elif imp.kind == "extern_crate":
                out[imp.alias or imp.module] = Target.of_external(imp.module, "cargo")
        return out

    def _type(self, row: FileRow, name: str) -> Target:
        name = name.split("<", 1)[0]
        if "::" in name:
            head, _, rest = name.partition("::")
            bound = self.bindings(row).get(head)
            if bound is not None and bound.kind == "file" and bound.file_id is not None:
                facts = self.ctx.facts(bound.file_id)
                if facts is not None:
                    found = [
                        s
                        for s in self.ctx.symbols_qn(f"{facts.module}::{rest}")
                        if s.file_id == bound.file_id
                    ]
                    if found:
                        return Target.of_sym(found[0], bound.confidence)
                    return Target.none(f"{rest!r} not found in {facts.module}")
            if bound is not None and bound.kind == "external":
                return bound
            return self.resolve_path(row, name)
        own = [
            s
            for s in self.ctx.symbols_of(row.id)
            if s.name == name and s.kind in CLASS_KINDS and s.parent_id is None
        ]
        if own:
            return Target.of_sym(own[-1], "confirmed")
        bound = self.bindings(row).get(name)
        if bound is not None:
            return bound
        if name in RUST_PRELUDE or name == "Self":
            return Target.of_external("std", "stdlib")
        return Target.none(f"type {name!r} not found")

    def _methods_of(self, type_sym: SymRow, name: str) -> list[SymRow]:
        return [
            s
            for s in self.ctx.symbols_named(name)
            if s.kind == "method"
            and self.ctx.file_language(s.file_id) == "rust"
            and (s.parent_id == type_sym.id or s.qn == f"{type_sym.qn}::{name}")
        ]

    def resolve_file(self, row: FileRow) -> list[EdgeOut]:
        facts = row.facts
        assert facts is not None
        syms = self.ctx.symbols_of(row.id)
        sink = EdgeSink(row, syms)
        defines_edges(sink)
        for imp in facts.imports:
            src = sink.src(imp.enclosing)
            if imp.kind == "mod":
                files = self.module_files(row, f"{facts.module}::{imp.module}")
                if files:
                    sink.add(
                        "imports",
                        src,
                        Target.of_file(files[0], "confirmed")
                        if len(files) == 1
                        else self._ambiguous(files, f"module {imp.module}"),
                        name=imp.module,
                        line=imp.line,
                    )
                elif not any(s.name == imp.module and s.kind == "module" for s in syms):
                    sink.add(
                        "imports",
                        src,
                        Target.none(f"module file for {imp.module!r} not found"),
                        name=imp.module,
                        line=imp.line,
                    )
                continue
            if imp.kind == "extern_crate":
                sink.add(
                    "imports",
                    src,
                    Target.of_external(
                        imp.module, "stdlib" if imp.module in STD_CRATES else "cargo"
                    ),
                    name=imp.module,
                    line=imp.line,
                )
                continue
            module_target = self.resolve_path(row, imp.module)
            if module_target.kind == "symbol" and module_target.sym is not None:
                module_target = Target.of_file(module_target.sym.file_id, module_target.confidence)
            elif module_target.kind == "none" and module_target.file_id is not None:
                module_target = Target.of_file(module_target.file_id, "confirmed")
            sink.add("imports", src, module_target, name=imp.module, line=imp.line)
            for n in imp.names:
                if n.name == "*":
                    continue
                t = self.resolve_path(row, f"{imp.module}::{n.name}")
                if t.kind == "symbol" or (t.kind == "none" and t.candidates):
                    sink.add("references", src, t, name=f"{imp.module}::{n.name}", line=imp.line)
        for impl in facts.impls:
            type_t = self._type(row, impl.target)
            trait_t = self._type(row, impl.base.name)
            if type_t.kind == "symbol" and type_t.sym is not None:
                sink.add(
                    "implements",
                    ("symbol", type_t.sym.id),
                    trait_t,
                    name=impl.base.name,
                    line=impl.base.line,
                )
        for sym in syms:
            for base in sym.fact.bases:  # trait supertraits
                sink.add(
                    "inherits",
                    ("symbol", sym.id),
                    self._type(row, base.name),
                    name=base.name,
                    line=base.line,
                )
        bindings = self.bindings(row)
        for call in facts.calls:
            src = sink.src(call.enclosing)
            target: Target | None
            if call.receiver_kind == "dynamic":
                target = Target.none(call.reason or "dynamic call")
            elif call.receiver_kind == "bare":
                own = [
                    s
                    for s in syms
                    if s.name == call.name and s.kind == "function" and s.parent_id is None
                ]
                if own:
                    target = Target.of_sym(own[-1], "confirmed")
                elif call.name in bindings:
                    b = bindings[call.name]
                    target = None if b.kind == "external" else b
                elif call.name in RUST_PRELUDE:
                    target = None
                else:
                    target = unique_by_name(
                        self.ctx,
                        call.name,
                        lambda s: (
                            s.kind == "function" and self.ctx.file_language(s.file_id) == "rust"
                        ),
                    )
            elif call.receiver_kind == "scoped":
                assert call.receiver is not None
                scoped_t = (
                    self._type(row, call.receiver)
                    if call.receiver[:1].isupper() or call.receiver in bindings
                    else self.resolve_path(row, call.receiver)
                )
                if scoped_t.kind == "none" and scoped_t.candidates:
                    # The crate root is ambiguous, but the item may exist in one of them.
                    item = self.resolve_path(row, f"{call.receiver}::{call.name}")
                    target = item if item.kind == "symbol" else scoped_t
                elif scoped_t.kind == "external":
                    target = None
                elif (
                    scoped_t.kind == "symbol"
                    and scoped_t.sym is not None
                    and scoped_t.sym.kind in CLASS_KINDS
                ):
                    methods = self._methods_of(scoped_t.sym, call.name)
                    target = (
                        Target.of_sym(methods[0], scoped_t.confidence)
                        if len(methods) == 1
                        else Target.none(
                            f"{call.name!r} not found on {scoped_t.sym.qn}"
                            if not methods
                            else "ambiguous",
                            (m.qn for m in methods),
                        )
                    )
                elif scoped_t.kind == "file" and scoped_t.file_id is not None:
                    found = [
                        s
                        for s in self.ctx.symbols_of(scoped_t.file_id)
                        if s.name == call.name and s.parent_id is None
                    ]
                    target = (
                        Target.of_sym(found[-1], scoped_t.confidence)
                        if found
                        else Target.none(f"{call.name!r} not found in module")
                    )
                else:
                    target = scoped_t
            else:
                if call.receiver == "self":
                    owner = self._self_type(syms, facts, call.enclosing)
                    if owner is not None:
                        methods = self._methods_of(owner, call.name)
                        if len(methods) == 1:
                            sink.add(
                                "calls",
                                src,
                                Target.of_sym(methods[0], "inferred"),
                                name=call.callee,
                                line=call.line,
                            )
                            continue
                cands = [
                    s
                    for s in self.ctx.symbols_named(call.name)
                    if s.kind == "method" and self.ctx.file_language(s.file_id) == "rust"
                ]
                if len(cands) == 1:
                    target = Target.of_sym(
                        cands[0], "inferred", "unique method name in the repository"
                    )
                elif not cands:
                    target = None  # method of a std/external type
                else:
                    target = Target.none(
                        f"{len(cands)} methods named {call.name!r}; ambiguous",
                        (c.qn for c in cands),
                    )
            if target is not None:
                sink.add("calls", src, target.weaken("inferred"), name=call.callee, line=call.line)
        return sink.edges

    def _self_type(self, syms: list[SymRow], facts: object, enclosing: int | None) -> SymRow | None:
        if enclosing is None or enclosing >= len(syms):
            return None
        sym = syms[enclosing]
        if sym.parent_id is not None:
            parent = self.ctx.symbol(sym.parent_id)
            if parent is not None and parent.kind in CLASS_KINDS:
                return parent
        receiver = sym.fact.receiver
        if receiver:
            own = [s for s in syms if s.name == receiver and s.kind in CLASS_KINDS]
            if own:
                return own[0]
        return None


def resolve_rust(ctx: Lookup, row: FileRow) -> list[EdgeOut]:
    resolver: RustResolver = ctx.memo(("rs-resolver",), lambda: RustResolver(ctx))
    return resolver.resolve_file(row)
