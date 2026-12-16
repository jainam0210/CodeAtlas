"""TypeScript / JavaScript resolution (SPEC §6.4, Deep tier)."""

from __future__ import annotations

import posixpath
import re
from dataclasses import dataclass, field
from typing import Any

from codeatlas.parsing.facts import FileFacts, ImportFact
from codeatlas.resolve.common import (
    CLASS_KINDS,
    IMPORT_CYCLE,
    LOCAL_VALUE,
    EdgeSink,
    ImportPath,
    Target,
    defines_edges,
    enclosing_chain,
    enclosing_class,
    member,
    method_by_name,
    one_of,
    top_level,
    unique_by_name,
    walk_mro,
)
from codeatlas.resolve.context import EdgeOut, FileRow, Lookup, SymRow, dirname

TSJS = frozenset({"typescript", "javascript"})
EXTENSIONS = (".ts", ".tsx", ".d.ts", ".js", ".jsx", ".mjs", ".cjs", ".mts", ".cts")
JS_TO_TS = {".js": (".ts", ".tsx"), ".jsx": (".tsx",), ".mjs": (".mts",), ".cjs": (".cts",)}
NODE_BUILTINS = frozenset(
    [
        "assert",
        "async_hooks",
        "buffer",
        "child_process",
        "cluster",
        "console",
        "constants",
        "crypto",
        "dgram",
        "dns",
        "domain",
        "events",
        "fs",
        "http",
        "http2",
        "https",
        "inspector",
        "module",
        "net",
        "os",
        "path",
        "perf_hooks",
        "process",
        "punycode",
        "querystring",
        "readline",
        "repl",
        "stream",
        "string_decoder",
        "sys",
        "timers",
        "tls",
        "trace_events",
        "tty",
        "url",
        "util",
        "v8",
        "vm",
        "wasi",
        "worker_threads",
        "zlib",
        "test",
    ]
)
JS_GLOBALS = frozenset(
    [
        "console",
        "Math",
        "JSON",
        "Object",
        "Array",
        "Promise",
        "Number",
        "String",
        "Boolean",
        "Date",
        "Symbol",
        "Reflect",
        "Proxy",
        "Error",
        "TypeError",
        "RangeError",
        "SyntaxError",
        "ReferenceError",
        "parseInt",
        "parseFloat",
        "isNaN",
        "isFinite",
        "setTimeout",
        "setInterval",
        "clearTimeout",
        "clearInterval",
        "setImmediate",
        "fetch",
        "encodeURIComponent",
        "decodeURIComponent",
        "encodeURI",
        "decodeURI",
        "structuredClone",
        "queueMicrotask",
        "Buffer",
        "process",
        "window",
        "document",
        "globalThis",
        "navigator",
        "location",
        "history",
        "localStorage",
        "sessionStorage",
        "URL",
        "URLSearchParams",
        "Map",
        "Set",
        "WeakMap",
        "WeakSet",
        "RegExp",
        "BigInt",
        "Intl",
        "atob",
        "btoa",
        "alert",
        "confirm",
        "requestAnimationFrame",
        "cancelAnimationFrame",
        "describe",
        "it",
        "test",
        "expect",
        "beforeEach",
        "afterEach",
        "beforeAll",
        "afterAll",
        "jest",
        "vi",
        "suite",
        "AbortController",
        "Headers",
        "Request",
        "Response",
        "FormData",
        "Blob",
        "File",
        "FileReader",
        "TextEncoder",
        "TextDecoder",
        "Event",
        "CustomEvent",
        "EventTarget",
        "performance",
        "crypto",
        "Uint8Array",
        "Int32Array",
        "Float32Array",
        "Float64Array",
        "ArrayBuffer",
        "DataView",
        "WebSocket",
        "Worker",
        "module",
        "exports",
        "require",
        "__dirname",
        "__filename",
        "String",
    ]
)
MAX_DEPTH = 8
#: The value ``require`` returns when it is not the ``exports`` object itself.
COMMONJS_VALUE = "module.exports"
UNNAMED = "as a value without a name"
_REQUIRE_CALL = re.compile(r"""require\(\s*(["'])([^"']+)\1\s*\)(?:\.|$)""")


def external_for(spec: str) -> Target:
    if spec.startswith("node:"):
        return Target.of_external(spec[5:].split("/", 1)[0], "node")
    parts = spec.split("/")
    name = "/".join(parts[:2]) if spec.startswith("@") and len(parts) > 1 else parts[0]
    if name in NODE_BUILTINS:
        return Target.of_external(name, "node")
    return Target.of_external(name, "npm")


def _probes(base: str) -> list[str]:
    base = posixpath.normpath(base) if base else ""
    if base in (".", ""):
        return [f"index{e}" for e in EXTENSIONS]
    out: list[str] = []
    stem, ext = posixpath.splitext(base)
    if ext in EXTENSIONS or base.endswith(".d.ts"):
        out.append(base)
    if ext in JS_TO_TS:
        out += [stem + alt for alt in JS_TO_TS[ext]]
    out += [base + e for e in EXTENSIONS]
    out += [f"{base}/index{e}" for e in EXTENSIONS]
    return out


@dataclass(slots=True)
class TsConfig:
    directory: str
    base_url: str | None
    paths: dict[str, list[str]] = field(default_factory=dict)


class TsResolver:
    def __init__(self, ctx: Lookup):
        self.ctx = ctx

    # -- module specifiers ------------------------------------------------------------------
    def _tsconfig(self, file_path: str) -> TsConfig | None:
        directory = dirname(file_path)
        return self.ctx.memo(("tsconfig", directory), lambda: self._find_tsconfig(directory))

    def _find_tsconfig(self, directory: str) -> TsConfig | None:
        cur = directory
        while True:
            for name in ("tsconfig.json", "jsconfig.json"):
                path = f"{cur}/{name}" if cur else name
                fid = self.ctx.path_exists(path)
                if fid is not None:
                    return self._load_tsconfig(fid, path, frozenset())
            if not cur:
                return None
            cur = dirname(cur)

    def _load_tsconfig(self, fid: int, path: str, seen: frozenset[int]) -> TsConfig:
        seen = seen | {fid}
        facts = self.ctx.facts(fid)
        cfg: dict[str, Any] = (facts.config or {}) if facts else {}
        directory = dirname(path)
        base: TsConfig | None = None
        extends = cfg.get("extends")
        if isinstance(extends, str) and extends.startswith(".") and len(seen) < 4:
            target = posixpath.normpath(posixpath.join(directory, extends))
            candidates = (
                [target]
                if target.endswith(".json")
                else [target + ".json", f"{target}/tsconfig.json"]
            )
            parent_id = self.ctx.first_existing(candidates)
            if parent_id is not None and parent_id not in seen:
                base = self._load_tsconfig(parent_id, self.ctx.index.files[parent_id].path, seen)
        base_url = cfg.get("baseUrl")
        paths = cfg.get("paths") or {}
        resolved_base = (
            posixpath.normpath(posixpath.join(directory, base_url))
            if isinstance(base_url, str)
            else None
        )
        if resolved_base == ".":
            resolved_base = ""
        if base is not None:
            return TsConfig(
                directory,
                resolved_base if resolved_base is not None else base.base_url,
                paths or base.paths,
            )
        return TsConfig(directory, resolved_base, dict(paths))

    def _workspaces(self) -> dict[str, str]:
        return self.ctx.memo(("ts-workspaces",), self._find_workspaces)

    def _find_workspaces(self) -> dict[str, str]:
        out: dict[str, str] = {}
        for fid in self.ctx.files_named("package.json"):
            facts = self.ctx.facts(fid)
            name = (facts.config or {}).get("name") if facts else None
            if isinstance(name, str) and name not in out:
                out[name] = dirname(self.ctx.index.files[fid].path)
        return out

    def _package_entry(self, directory: str) -> int | None:
        pkg = self.ctx.path_exists(f"{directory}/package.json" if directory else "package.json")
        candidates: list[str] = []
        if pkg is not None:
            facts = self.ctx.facts(pkg)
            cfg = (facts.config or {}) if facts else {}
            for key in ("types", "exports", "module", "main"):
                value = cfg.get(key)
                if isinstance(value, str):
                    candidates += _probes(posixpath.join(directory, value))
        candidates += _probes(posixpath.join(directory, "src/index")) + _probes(
            posixpath.join(directory, "index")
        )
        return self.ctx.first_existing(candidates)

    def resolve_spec(self, spec: str, importer: str) -> Target:
        return self.ctx.memo(
            ("ts-spec", spec, dirname(importer)), lambda: self._resolve_spec(spec, importer)
        )

    def _resolve_spec(self, spec: str, importer: str) -> Target:
        if not spec:
            return Target.none("empty module specifier")
        if spec.startswith((".", "/")):
            base = (
                posixpath.normpath(posixpath.join(dirname(importer), spec))
                if spec.startswith(".")
                else spec.lstrip("/")
            )
            if base.startswith(".."):
                return Target.none(f"{spec!r} points outside the repository")
            fid = self.ctx.first_existing(_probes(base))
            if fid is not None:
                return Target.of_file(fid, "confirmed")
            return Target.none(f"no file found for {spec!r}")
        if spec.startswith("node:"):
            return external_for(spec)
        cfg = self._tsconfig(importer)
        if cfg is not None:
            for pattern, targets in sorted(cfg.paths.items(), key=lambda kv: -len(kv[0])):
                star = pattern.find("*")
                if star >= 0:
                    head, tail = pattern[:star], pattern[star + 1 :]
                    if not (
                        spec.startswith(head)
                        and spec.endswith(tail)
                        and len(spec) >= len(head) + len(tail)
                    ):
                        continue
                    matched = spec[len(head) : len(spec) - len(tail)] if tail else spec[len(head) :]
                elif pattern != spec:
                    continue
                else:
                    matched = ""
                root = cfg.base_url if cfg.base_url is not None else cfg.directory
                for t in targets:
                    candidate = posixpath.normpath(posixpath.join(root, t.replace("*", matched)))
                    fid = self.ctx.first_existing(_probes(candidate))
                    if fid is not None:
                        return Target.of_file(fid, "confirmed")
            if cfg.base_url is not None:
                fid = self.ctx.first_existing(_probes(posixpath.join(cfg.base_url, spec)))
                if fid is not None:
                    return Target.of_file(fid, "confirmed")
        workspaces = self._workspaces()
        for name in sorted(workspaces, key=len, reverse=True):
            if spec == name or spec.startswith(name + "/"):
                directory = workspaces[name]
                sub = spec[len(name) :].lstrip("/")
                if sub:
                    fid = self.ctx.first_existing(
                        _probes(posixpath.join(directory, sub))
                        + _probes(posixpath.join(directory, "src", sub))
                    )
                else:
                    fid = self._package_entry(directory)
                if fid is not None:
                    return Target.of_file(fid, "confirmed")
        return external_for(spec)

    # -- exports -------------------------------------------------------------------------
    def module_export(self, file_id: int, name: str) -> Target:
        return self.ctx.memo(
            ("ts-export", file_id, name),
            lambda: self._module_export(file_id, name, 0, frozenset()),
            on_cycle=lambda: Target.none(IMPORT_CYCLE),
        )

    def _module_export(self, file_id: int, name: str, depth: int, seen: ImportPath) -> Target:
        key = (file_id, name)
        if key in seen:
            return Target.none(IMPORT_CYCLE)
        if depth > MAX_DEPTH:
            return Target.none("re-export chain too deep")
        seen = seen | {key}
        facts = self.ctx.facts(file_id)
        if facts is None:
            return Target.none("module has no facts")
        syms = self.ctx.symbols_of(file_id)
        path = self.ctx.index.files[file_id].path
        unnamed = False
        for exp in facts.exports:
            if exp.name != name:
                continue
            if exp.module:  # exports.run = require("./run")
                return self._required(exp.module, path, depth + 1, seen)
            local = self._module_name(file_id, exp.local, depth, seen) if exp.local else None
            if local is not None:
                return local
            unnamed = True
        if name != "default":
            sym = top_level(syms, name)
            if sym is not None and sym.fact.exported:
                return Target.of_sym(sym, "confirmed")
        for imp in facts.imports:
            if imp.kind != "reexport":
                continue
            for n in imp.names:
                exported_as = n.alias or n.name
                if n.name == "*" and n.alias is None:
                    continue
                if exported_as == name:
                    target = self.resolve_spec(imp.module, path)
                    if target.kind != "file" or target.file_id is None or n.name == "*":
                        return target
                    return self._module_export(target.file_id, n.name, depth + 1, seen)
        cycle = None
        stars: list[Target] = []
        for imp in facts.imports:
            if imp.kind == "reexport" and imp.wildcard and name not in ("default", COMMONJS_VALUE):
                target = self.resolve_spec(imp.module, path)
                if target.kind == "file" and target.file_id is not None:
                    found = self._module_export(target.file_id, name, depth + 1, seen)
                    if found.kind != "none":
                        stars.append(found)
                    elif found.candidates:
                        return found  # ambiguous there, so ambiguous here
                    elif found.reason == IMPORT_CYCLE:
                        cycle = found
        if stars:
            # A name that two `export *` provide is excluded unless both mean the same thing.
            return one_of(self.ctx, stars, f"`export *` sources of {path} provide {name!r}")
        if cycle is not None:
            return cycle
        if unnamed:
            return Target.none(f"{path} exports {name!r} {UNNAMED}")
        if name not in ("default", COMMONJS_VALUE):
            # module.exports = require("./lib") passes on everything that ./lib exports.
            value = self._module_export(file_id, COMMONJS_VALUE, depth, seen)
            if value.kind == "file" and value.file_id is not None:
                return self._module_export(value.file_id, name, depth + 1, seen)
        return Target.none(f"{name!r} is not exported by {path}")

    def _required(self, spec: str, importer: str, depth: int, seen: ImportPath) -> Target:
        """What ``require(spec)`` returns: the value of ``module.exports`` if the module
        assigns one, otherwise the module."""
        target = self.resolve_spec(spec, importer)
        if target.kind != "file" or target.file_id is None:
            return target
        found = self.ctx.index.files[target.file_id].path
        if found.endswith(".d.ts"):  # types of a JavaScript file, which is what runs
            stem = found.removesuffix(".d.ts")
            code = self.ctx.first_existing(stem + ext for ext in (".js", ".cjs", ".jsx"))
            if code is not None:
                target = Target.of_file(code, target.confidence)
        assert target.file_id is not None
        value = self._export(target.file_id, COMMONJS_VALUE, depth, seen)
        return value if value.kind != "none" or value.reason == IMPORT_CYCLE else target

    def _export(self, file_id: int, name: str, depth: int, seen: ImportPath) -> Target:
        # A fresh path can reuse the full lookup; recursive queries keep their own path.
        if not seen:
            return self.module_export(file_id, name)
        return self._module_export(file_id, name, depth + 1, seen)

    def _import_sources(
        self, file_id: int
    ) -> dict[tuple[int | None, str], list[tuple[ImportFact, str | None]]]:
        """(scope, local name) -> the imports that bind it; the scope is a symbol index or
        None for the module."""
        facts = self.ctx.facts(file_id)
        sources: dict[tuple[int | None, str], list[tuple[ImportFact, str | None]]] = {}
        for imp in facts.imports if facts is not None else ():
            if imp.kind not in ("import", "require"):
                continue
            if imp.alias:
                sources.setdefault((imp.enclosing, imp.alias), []).append((imp, None))
            for n in imp.names:
                sources.setdefault((imp.enclosing, n.alias or n.name), []).append((imp, n.name))
        return sources

    def _binding(
        self, file_id: int, name: str, depth: int, seen: ImportPath, scope: int | None = None
    ) -> Target | None:
        """What the imports of one scope bind ``name`` to."""
        imports = self.ctx.memo(
            ("ts-import-sources", file_id), lambda: self._import_sources(file_id)
        )
        sources = imports.get((scope, name))
        if sources is None:
            return None
        path = self.ctx.index.files[file_id].path
        targets: list[Target] = []
        for imp, imported in sources:
            if imported is None and imp.kind == "require":
                targets.append(self._required(imp.module, path, depth, seen))
                continue
            target = self.resolve_spec(imp.module, path)
            if imported is not None and target.kind == "file" and target.file_id is not None:
                target = self._export(target.file_id, imported, depth, seen)
            targets.append(target)
        return one_of(self.ctx, targets, f"imports bind {name!r}")

    def _module_name(self, file_id: int, name: str, depth: int, seen: ImportPath) -> Target | None:
        """A name at module level. ``const lib = require("./lib")`` declares a variable, but
        what the name means is the import."""
        sym = top_level(self.ctx.symbols_of(file_id), name)
        if sym is None or sym.kind in ("variable", "constant"):
            binding = self._binding(file_id, name, depth, seen)
            if binding is not None:
                return binding
        return Target.of_sym(sym, "confirmed") if sym is not None else None

    # -- classes ---------------------------------------------------------------------------
    def bases_of(self, cls: SymRow) -> list[Target]:
        return self.ctx.memo(("ts-bases", cls.id), lambda: self._bases(cls))

    def _bases(self, cls: SymRow) -> list[Target]:
        return [self.resolve_name(cls.file_id, b.name, None) for b in cls.fact.bases]

    def find_member(self, cls: SymRow, name: str, include_self: bool = True) -> Target:
        chain, incomplete = walk_mro(self.ctx, cls, self.bases_of, include_self=include_self)
        for owner, conf in chain:
            found = member(self.ctx, owner, name)
            if found is not None:
                via = None if owner.id == cls.id else f"inherited from {owner.qn}"
                return Target.of_sym(found, conf, via)
        if incomplete:
            return Target.none(f"{name!r} may be inherited from an unresolved or external base")
        return Target.none(f"{name!r} is not defined on {cls.qn} or its bases")

    def constructor(self, cls: SymRow, confidence: str) -> Target:
        ctor = self.find_member(cls, "constructor")
        if ctor.kind == "symbol":
            return ctor.weaken(confidence)
        return Target.of_sym(cls, confidence)  # type: ignore[arg-type]

    # -- names -------------------------------------------------------------------------------
    def resolve_name(self, file_id: int, text: str, enclosing: int | None) -> Target:
        facts = self.ctx.facts(file_id)
        if facts is None:
            return Target.none("file has no facts")
        required = _REQUIRE_CALL.match(text)
        if required is not None:  # require("./lib").run()
            path = self.ctx.index.files[file_id].path
            head = self._required(required[2], path, 0, frozenset())
            rest = [p for p in text[required.end() :].split(".") if p]
        else:
            first, *rest = text.split(".")
            head = self._name(file_id, facts, self.ctx.symbols_of(file_id), first, enclosing)
        for part in rest:
            if head.kind == "file" and head.file_id is not None:
                head = self.module_export(head.file_id, part).weaken(head.confidence)
            elif (
                head.kind == "symbol"
                and head.sym is not None
                and head.sym.kind in CLASS_KINDS | {"module"}
            ):
                found = member(self.ctx, head.sym, part)
                head = (
                    Target.of_sym(found, head.confidence)
                    if found
                    else Target.none(f"{part!r} not found on {head.sym.qn}")
                )
            else:
                return (
                    head
                    if head.kind in ("external", "none")
                    else Target.none(f"cannot resolve {part!r} in {text!r}")
                )
        return head

    def _name(
        self, file_id: int, facts: FileFacts, syms: list[SymRow], name: str, enclosing: int | None
    ) -> Target:
        for idx in enclosing_chain(facts, enclosing):
            scope = syms[idx]
            if scope.kind in CLASS_KINDS:
                continue
            local = member(self.ctx, scope, name)
            if local is not None:
                return Target.of_sym(local, "confirmed")
            binding = self._binding(file_id, name, 0, frozenset(), idx)
            if binding is not None:
                return binding
        found = self._module_name(file_id, name, 0, frozenset())
        return found or Target.none(f"name {name!r} is not defined or imported")

    def _is_imported(self, file_id: int, name: str) -> bool:
        imports = self.ctx.memo(
            ("ts-import-sources", file_id), lambda: self._import_sources(file_id)
        )
        return any(bound == name for _, bound in imports)

    # -- per file ------------------------------------------------------------------------------
    def resolve_file(self, row: FileRow) -> list[EdgeOut]:
        facts = row.facts
        assert facts is not None
        syms = self.ctx.symbols_of(row.id)
        sink = EdgeSink(row, syms)
        defines_edges(sink)
        for imp in facts.imports:
            self._import_edges(row, imp, sink)
        for sym in syms:
            if sym.kind in CLASS_KINDS:
                for base, base_t in zip(sym.fact.bases, self.bases_of(sym), strict=True):
                    edge = "implements" if base.relation == "implements" else "inherits"
                    if base_t.kind == "file":
                        base_t = Target.none(f"{base.name!r} is a module, not a class")
                    sink.add(edge, ("symbol", sym.id), base_t, name=base.name, line=base.line)
        for call in facts.calls:
            target = self._call(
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
            if target is not None:
                sink.add(
                    "calls", sink.src(call.enclosing), target, name=call.callee, line=call.line
                )
        return sink.edges

    def _import_edges(self, row: FileRow, imp: ImportFact, sink: EdgeSink) -> None:
        src = sink.src(imp.enclosing)
        target = self.resolve_spec(imp.module, row.path)
        meta: dict[str, object] = {"type_only": True} if imp.type_only else {}
        if imp.kind == "dynamic":
            meta["dynamic"] = True
        sink.add("imports", src, target, name=imp.module, line=imp.line, meta=meta)
        if target.kind != "file" or target.file_id is None:
            return
        for n in imp.names:
            if n.name == "*":
                continue
            found = self.module_export(target.file_id, n.name)
            if found.kind == "symbol" or found.reason == IMPORT_CYCLE:
                sink.add("references", src, found, name=f"{imp.module}#{n.name}", line=imp.line)

    def _call(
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
        if shadowed and (receiver is None or kind == "new"):
            return Target.none(f"{callee.split('.', 1)[0]!r} {LOCAL_VALUE}")
        if kind == "new":
            target = self.resolve_name(row.id, callee, enclosing)
            if target.reason == IMPORT_CYCLE:
                return target
            if target.kind == "external" or (
                target.kind == "none" and callee.split(".", 1)[0] in JS_GLOBALS
            ):
                return None
            if (
                target.kind == "symbol"
                and target.sym is not None
                and target.sym.kind in CLASS_KINDS
            ):
                return self.constructor(target.sym, target.confidence)
            if target.kind == "none":
                return self._guess(row, target, name, {"class"})
            if target.kind == "file":
                return Target.none(f"{callee!r} is a module")
            return target
        if kind == "bare":
            target = self.resolve_name(row.id, name, enclosing)
            if target.kind == "external":
                return None
            if target.kind == "none" and target.reason != IMPORT_CYCLE:
                if name in JS_GLOBALS:
                    return None
                return self._guess(row, target, name, {"function"})
            if target.kind == "file":
                return Target.none(f"{name!r} is a module")
            if target.sym is not None and target.sym.kind in CLASS_KINDS:
                return self.constructor(target.sym, target.confidence)
            return target
        cls = enclosing_class(syms, facts, enclosing)
        if kind in ("self", "super") and receiver in ("this", "super"):
            if cls is None:
                return Target.none(f"{receiver} outside a class")
            return self.find_member(cls, name, include_self=kind == "self")
        assert receiver is not None
        head = receiver.split(".", 1)[0]
        if head in ("this", "super"):
            return method_by_name(self.ctx, name, TSJS, receiver)
        typed = self._typed(row, facts, receiver, enclosing)
        if typed is not None:
            if typed.reason == IMPORT_CYCLE:
                return typed
            if typed.kind == "external":
                return None
            if typed.sym is not None:
                return self.find_member(typed.sym, name).weaken("inferred")
        if shadowed:
            return method_by_name(self.ctx, name, TSJS, receiver)
        base = self.resolve_name(row.id, receiver, enclosing)
        if base.kind == "external":
            return None
        if base.kind == "file" and base.file_id is not None:
            return self.module_export(base.file_id, name).weaken(base.confidence)
        if (
            base.kind == "symbol"
            and base.sym is not None
            and base.sym.kind in CLASS_KINDS | {"module"}
        ):
            return self.find_member(base.sym, name).weaken(base.confidence)
        if base.reason == IMPORT_CYCLE:
            return base
        guess = method_by_name(self.ctx, name, TSJS, receiver)
        if guess is None and base.kind == "none":
            # A call into a module that was not found, not into a library.
            if _REQUIRE_CALL.fullmatch(receiver):
                return base
            if self._is_imported(row.id, head):
                imported = self.resolve_name(row.id, head, enclosing)
                known = imported.kind != "none" or (imported.reason or "").endswith(UNNAMED)
                return None if known else imported
        return guess

    def _typed(
        self, row: FileRow, facts: FileFacts, receiver: str, enclosing: int | None
    ) -> Target | None:
        value = None
        for a in facts.assigns:
            if a.var == receiver and a.enclosing == enclosing:
                value = a.value
        if value is None:
            return None
        target = self.resolve_name(row.id, value, enclosing)
        if target.kind == "external" or target.reason == IMPORT_CYCLE:
            return target
        if target.kind == "symbol" and target.sym is not None and target.sym.kind in CLASS_KINDS:
            return target
        return None

    def _guess(self, row: FileRow, failed: Target, name: str, kinds: set[str]) -> Target:
        """A unique definition of that name in the repository, unless the name is known to
        have several meanings. What went wrong with an import says more than "not found"."""
        if failed.candidates:
            return failed
        guess = unique_by_name(
            self.ctx,
            name,
            lambda s: (
                s.parent_id is None
                and s.kind in kinds
                and s.fact.exported
                and self.ctx.file_language(s.file_id) in TSJS
            ),
        )
        return failed if guess.kind == "none" and self._is_imported(row.id, name) else guess


def ts_resolver(ctx: Lookup) -> TsResolver:
    return ctx.memo(("ts-resolver",), lambda: TsResolver(ctx))


def resolve_ts(ctx: Lookup, row: FileRow) -> list[EdgeOut]:
    return ts_resolver(ctx).resolve_file(row)
