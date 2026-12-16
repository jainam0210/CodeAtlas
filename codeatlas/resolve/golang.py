"""Go resolution (SPEC §6.4, Standard tier).

A file's package import path is its ``go.mod`` module path plus its directory (computed at
parse time). ``pkg.Func()`` through a known import alias is ``confirmed`` when exactly one
definition exists; method calls on values are ``inferred`` by method name within the
package and its imported repository packages.
"""

from __future__ import annotations

import re

from codeatlas.resolve.common import CLASS_KINDS, EdgeSink, Target, defines_edges
from codeatlas.resolve.context import EdgeOut, FileRow, Lookup, SymRow

GO_BUILTINS = frozenset(
    [
        "append",
        "cap",
        "clear",
        "close",
        "complex",
        "copy",
        "delete",
        "imag",
        "len",
        "make",
        "max",
        "min",
        "new",
        "panic",
        "print",
        "println",
        "real",
        "recover",
    ]
)
GO_TYPES = frozenset(
    [
        "bool",
        "byte",
        "complex64",
        "complex128",
        "error",
        "float32",
        "float64",
        "int",
        "int8",
        "int16",
        "int32",
        "int64",
        "rune",
        "string",
        "uint",
        "uint8",
        "uint16",
        "uint32",
        "uint64",
        "uintptr",
        "any",
    ]
)


_MAJOR_VERSION = re.compile(r"v[0-9]+")


def _assumed_name(import_path: str) -> str:
    """The package name of an import whose source is not in the repository: by convention
    the last path element, without a major version (``client/v3``, ``yaml.v3``)."""
    head, _, last = import_path.rpartition("/")
    if head and _MAJOR_VERSION.fullmatch(last):
        last = head.rsplit("/", 1)[-1]
    stem, dot, version = last.rpartition(".")
    return stem if dot and _MAJOR_VERSION.fullmatch(version) else last


def _ecosystem(path: str) -> str:
    return "stdlib" if "." not in path.split("/", 1)[0] else "go"


class GoResolver:
    def __init__(self, ctx: Lookup):
        self.ctx = ctx

    def package_symbols(self, import_path: str) -> list[SymRow]:
        out: list[SymRow] = []
        for fid in self.ctx.go_package(import_path):
            row = self.ctx.index.files[fid]
            if row.path.endswith("_test.go"):
                continue
            out.extend(self.ctx.symbols_of(fid))
        return out

    def imports(self, row: FileRow) -> dict[str, tuple[str, bool]]:
        """local name -> (import path, is repository package)."""
        return self.ctx.memo(("go-imports", row.id), lambda: self._imports(row))

    def _imports(self, row: FileRow) -> dict[str, tuple[str, bool]]:
        facts = row.facts
        assert facts is not None
        out: dict[str, tuple[str, bool]] = {}
        for imp in facts.imports:
            if imp.alias in ("_", "."):
                continue
            local = bool(self.ctx.go_package(imp.module))
            names = [imp.alias] if imp.alias else self._declared_names(imp.module)
            for name in names or [_assumed_name(imp.module)]:
                out[name] = (imp.module, local)
        return out

    def _declared_names(self, import_path: str) -> list[str]:
        """The ``package`` clause of a repository package, which need not match its path.
        Programs kept beside a library (``//go:build ignore``) do not name the package."""
        names = {
            facts.package
            for fid in self.ctx.go_package(import_path)
            if not self.ctx.index.files[fid].path.endswith("_test.go")
            and (facts := self.ctx.facts(fid)) is not None
            and facts.package
        }
        return sorted(names - {"main"} or names)

    def _unique(self, candidates: list[SymRow], confidence: str, what: str) -> Target:
        if len(candidates) == 1:
            return Target.of_sym(candidates[0], confidence)  # type: ignore[arg-type]
        if not candidates:
            return Target.none(f"no definition of {what} found")
        return Target.none(
            f"{len(candidates)} definitions of {what}; ambiguous", (c.qn for c in candidates)
        )

    def resolve_type(self, row: FileRow, name: str) -> Target:
        facts = row.facts
        assert facts is not None
        if "." in name:
            alias, tname = name.split(".", 1)
            pkg = self.imports(row).get(alias)
            if pkg is None:
                return Target.none(f"unknown package alias {alias!r}")
            if not pkg[1]:
                return Target.of_external(pkg[0], _ecosystem(pkg[0]))
            cands = [
                s
                for s in self.package_symbols(pkg[0])
                if s.name == tname and s.kind in CLASS_KINDS | {"type"}
            ]
            return self._unique(cands, "confirmed", name)
        if name in GO_TYPES:
            return Target.none("builtin type")
        cands = [
            s
            for s in self.package_symbols(facts.module)
            if s.name == name and s.kind in CLASS_KINDS | {"type"} and s.parent_id is None
        ]
        return self._unique(cands, "confirmed", name)

    def resolve_file(self, row: FileRow) -> list[EdgeOut]:
        facts = row.facts
        assert facts is not None
        syms = self.ctx.symbols_of(row.id)
        sink = EdgeSink(row, syms)
        defines_edges(sink)
        aliases = self.imports(row)
        for imp in facts.imports:
            files = [
                f
                for f in self.ctx.go_package(imp.module)
                if not self.ctx.index.files[f].path.endswith("_test.go")
            ]
            src = sink.src(imp.enclosing)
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
        for sym in syms:
            for base in sym.fact.bases:
                target = self.resolve_type(row, base.name.lstrip("*"))
                if target.kind == "none" and target.reason == "builtin type":
                    continue
                sink.add("inherits", ("symbol", sym.id), target, name=base.name, line=base.line)
        own = facts.module
        imported_pkgs = sorted({p for p, local in aliases.values() if local})
        for call in facts.calls:
            src = sink.src(call.enclosing)
            if call.receiver_kind == "dynamic":
                sink.add(
                    "calls",
                    src,
                    Target.none(call.reason or "dynamic call"),
                    name=call.callee,
                    line=call.line,
                )
                continue
            if call.receiver is None:
                if call.name in GO_BUILTINS or call.name in GO_TYPES:
                    continue
                cands = [
                    s
                    for s in self.package_symbols(own)
                    if s.name == call.name
                    and s.parent_id is None
                    and s.kind in ("function", "struct", "type", "interface")
                ]
                sink.add(
                    "calls",
                    src,
                    self._unique(cands, "confirmed", call.name),
                    name=call.callee,
                    line=call.line,
                )
                continue
            pkg = aliases.get(call.receiver)
            if pkg is not None:
                if not pkg[1]:
                    continue  # call into an external package
                cands = [
                    s
                    for s in self.package_symbols(pkg[0])
                    if s.name == call.name
                    and s.parent_id is None
                    and s.kind in ("function", "struct", "type", "interface")
                ]
                sink.add(
                    "calls",
                    src,
                    self._unique(cands, "confirmed", call.callee),
                    name=call.callee,
                    line=call.line,
                )
                continue
            cands = [
                s
                for p in [own, *imported_pkgs]
                for s in self.package_symbols(p)
                if s.name == call.name and s.kind == "method"
            ]
            target = self._unique(cands, "inferred", f"method {call.name!r}")
            if target.kind == "symbol":
                target.reason = "method name match in the package and its imports"
            elif not cands:
                # No method of that name in the repository: the receiver is an external
                # type (``t.Fatal`` on *testing.T), so there is no in-repo edge to record.
                continue
            sink.add("calls", src, target, name=call.callee, line=call.line)
        return sink.edges


def resolve_go(ctx: Lookup, row: FileRow) -> list[EdgeOut]:
    resolver: GoResolver = ctx.memo(("go-resolver",), lambda: GoResolver(ctx))
    return resolver.resolve_file(row)
