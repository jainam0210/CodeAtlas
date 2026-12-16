"""Facts extracted from one file (SPEC §6.2).

Parse workers return these plain dataclasses (never database handles). They are stored
as JSON in ``file_facts`` so resolution can re-run without re-parsing (SPEC §9.2).
Symbol references inside facts are indexes into ``FileFacts.symbols``.
"""

from __future__ import annotations

import json
from dataclasses import asdict, dataclass, field
from typing import Any, Literal

FACTS_VERSION = 1

type ImportKind = Literal[
    "import",  # python `import a.b`, go/java/kotlin import, TS `import x from`
    "from",  # python `from x import y`
    "require",  # CommonJS require()
    "dynamic",  # importlib / __import__ / import()
    "reexport",  # TS/JS `export ... from`
    "include",  # C/C++ #include
    "use",  # Rust use
    "mod",  # Rust `mod x;`
    "extern_crate",
]
type ReceiverKind = Literal["bare", "self", "super", "object", "scoped", "new", "dynamic"]
type BaseRelation = Literal["inherits", "implements"]
type ParseStatusName = Literal["ok", "partial", "error", "skipped"]


@dataclass(slots=True)
class BaseRef:
    """A base class / implemented interface as written in source."""

    name: str
    relation: BaseRelation = "inherits"
    line: int = 0


@dataclass(slots=True)
class ImplFact:
    """A type implements a trait/interface outside the type's own declaration
    (Rust ``impl Trait for Type``). ``target`` is the type name as written."""

    target: str
    base: BaseRef


@dataclass(slots=True)
class SymbolFact:
    name: str
    qualified_name: str
    kind: str
    parent: int | None
    start_line: int
    start_col: int
    end_line: int
    end_col: int
    signature: str | None = None
    docstring: str | None = None
    decorators: list[str] = field(default_factory=list)
    exported: bool = False
    bases: list[BaseRef] = field(default_factory=list)
    content_hash: str = ""
    #: Type a method is attached to when it is declared outside the type's body
    #: (Go receivers, Rust ``impl`` blocks, C++ ``A::m`` definitions).
    receiver: str | None = None
    arity: int | None = None
    #: Python functions: names the body binds by parameter or assignment (only those the
    #: file also calls or inherits from), and names it declares ``global``.
    locals: list[str] = field(default_factory=list)
    globals: list[str] = field(default_factory=list)
    #: Java/Kotlin parameter types. A ``...`` suffix marks varargs, ``=`` a default value.
    params: list[str] | None = None


@dataclass(slots=True)
class ImportedName:
    name: str  # name in the source module ('*' for wildcard)
    alias: str | None = None  # local binding when renamed


@dataclass(slots=True)
class ImportFact:
    module: str  # specifier as written: 'os.path', './x', 'fmt', 'com.a.B', 'crate::a'
    kind: ImportKind
    line: int
    names: list[ImportedName] = field(default_factory=list)
    alias: str | None = None  # module-level binding: `import a.b as c`, `* as ns`
    level: int = 0  # python relative import level
    wildcard: bool = False
    system: bool = False  # C/C++ <...> include
    type_only: bool = False
    #: Index of the enclosing symbol when the import is not at module level.
    enclosing: int | None = None


@dataclass(slots=True)
class CallFact:
    callee: str  # normalized callee expression text, e.g. 'self.repo.get'
    name: str  # final identifier
    receiver: str | None  # text before the final member access, if any
    receiver_kind: ReceiverKind
    enclosing: int | None  # symbol index; None = module level
    line: int
    col: int = 0
    reason: str | None = None  # set for dynamic calls
    argc: int | None = None  # argument count, where overloads make it useful
    #: The first name of the callee is bound to a value between the call and ``enclosing``
    #: (lambda or comprehension variables; in TS/JS any local variable or parameter).
    shadowed: bool = False


@dataclass(slots=True)
class AssignFact:
    """``var = Callee(...)`` inside a scope: lets ``var.m()`` be inferred (SPEC §6.4)."""

    var: str
    value: str  # callee text of the constructor-like call
    enclosing: int | None
    line: int


@dataclass(slots=True)
class ExportFact:
    """TS/JS export bindings that are not plain ``export`` declarations."""

    #: Exported name: 'default' for a default export, '*' for export *, and
    #: 'module.exports' for the value that CommonJS ``require`` returns.
    name: str
    local: str | None  # local name it refers to (None for re-exports of a module)
    module: str | None = None  # re-export source specifier
    line: int = 0


@dataclass(slots=True)
class EndpointFact:
    framework: str
    method: str
    path: str
    line: int
    handler: int | None = None  # symbol index in this file
    handler_name: str | None = None  # textual handler when not a local symbol


@dataclass(slots=True)
class EntryFact:
    kind: str  # EntryPointKind values
    label: str
    line: int
    command: str | None = None


@dataclass(slots=True)
class FileFacts:
    path: str
    language: str
    module: str  # language-appropriate module name (SPEC §6.3)
    parse_status: ParseStatusName = "ok"
    parse_error: str | None = None
    symbols: list[SymbolFact] = field(default_factory=list)
    imports: list[ImportFact] = field(default_factory=list)
    calls: list[CallFact] = field(default_factory=list)
    assigns: list[AssignFact] = field(default_factory=list)
    exports: list[ExportFact] = field(default_factory=list)
    endpoints: list[EndpointFact] = field(default_factory=list)
    entry_points: list[EntryFact] = field(default_factory=list)
    impls: list[ImplFact] = field(default_factory=list)
    #: Python literal ``__all__`` (None when absent or not a literal).
    all_names: list[str] | None = None
    #: Go package name / Java & Kotlin package.
    package: str | None = None
    #: Structured data from manifests (package.json, tsconfig, go.mod, Cargo.toml, ...).
    config: dict[str, Any] | None = None
    #: Global inputs that influenced this parse (e.g. the Go module path). A change
    #: forces a re-parse even when the file's own bytes did not change.
    context_key: str = ""
    version: int = FACTS_VERSION

    def to_json(self) -> str:
        raw = asdict(self)
        # Most symbols and calls leave these fields empty; omitting them keeps facts small.
        for sym in raw["symbols"]:
            for key in ("locals", "globals", "params"):
                if sym[key] is None or (key != "params" and not sym[key]):
                    del sym[key]
        for call in raw["calls"]:
            if not call["shadowed"]:
                del call["shadowed"]
        return json.dumps(raw, separators=(",", ":"), ensure_ascii=False)

    @classmethod
    def from_json(cls, text: str) -> FileFacts:
        raw: dict[str, Any] = json.loads(text)
        return cls(
            path=raw["path"],
            language=raw["language"],
            module=raw["module"],
            parse_status=raw.get("parse_status", "ok"),
            parse_error=raw.get("parse_error"),
            symbols=[
                SymbolFact(**{**s, "bases": [BaseRef(**b) for b in s.get("bases", [])]})
                for s in raw.get("symbols", [])
            ],
            imports=[
                ImportFact(**{**i, "names": [ImportedName(**n) for n in i.get("names", [])]})
                for i in raw.get("imports", [])
            ],
            calls=[CallFact(**c) for c in raw.get("calls", [])],
            assigns=[AssignFact(**a) for a in raw.get("assigns", [])],
            exports=[ExportFact(**e) for e in raw.get("exports", [])],
            endpoints=[EndpointFact(**e) for e in raw.get("endpoints", [])],
            entry_points=[EntryFact(**e) for e in raw.get("entry_points", [])],
            impls=[ImplFact(i["target"], BaseRef(**i["base"])) for i in raw.get("impls", [])],
            all_names=raw.get("all_names"),
            package=raw.get("package"),
            config=raw.get("config"),
            context_key=raw.get("context_key", ""),
            version=raw.get("version", FACTS_VERSION),
        )
