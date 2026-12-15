"""Repository-wide resolution state with dependency tracking (SPEC §6.4, §9.2).

Resolvers never read global state directly. Every lookup goes through :class:`Lookup`,
which records a *dependency key* for it in the current :class:`Tracker`:

=================  =====================================================================
key                recorded by
=================  =====================================================================
``file:<id>``      reading another file's facts or symbols
``path:<p>``       probing whether a path exists (module resolution, includes)
``dir:<d>``        listing the files of a directory (Go packages)
``base:<name>``    listing files with a base name (package.json, tsconfig.json)
``name:<n>``       symbols with a simple name (name-based inference)
``qn:<qn>``        symbols with a qualified name (Java/Kotlin imports)
``pymod:<k>``      Python modules whose dotted path ends with ``k``
``pkg:<l>:<p>``    Java/Kotlin files declaring package ``p``
``gopkg:<p>``      Go files whose package import path is ``p``
``rsmod:<p>``      the Rust file implementing module path ``p``
=================  =====================================================================

:func:`file_keys` returns the keys a file *provides*. When a file is added, modified,
renamed or deleted, the keys it provided before and after are matched against every
other file's recorded keys; those files are re-resolved. Because the two sides are
defined here together, an incremental refresh re-resolves every file whose result could
differ from a full index.
"""

from __future__ import annotations

import hashlib
from collections import defaultdict
from collections.abc import Callable, Iterable, Iterator
from contextlib import contextmanager
from dataclasses import dataclass, field
from typing import Any, TypeVar

from codeatlas.parsing.facts import FileFacts, SymbolFact
from codeatlas.parsing.modules import python_module_parts

T = TypeVar("T")


def key_hash(key: str) -> int:
    return int.from_bytes(hashlib.blake2b(key.encode(), digest_size=8).digest(), "big", signed=True)


def dirname(path: str) -> str:
    return path.rsplit("/", 1)[0] if "/" in path else ""


def basename(path: str) -> str:
    return path.rsplit("/", 1)[-1]


def python_suffix_keys(path: str) -> list[str]:
    """Every dotted suffix of a Python file's path: ``a/b/c.py`` -> c, b.c, a.b.c."""
    parts = python_module_parts(path)
    return [".".join(parts[i:]) for i in range(len(parts))]


@dataclass(slots=True)
class FileRow:
    id: int
    path: str
    language: str | None
    tier: str
    is_test: bool
    facts: FileFacts | None


@dataclass(slots=True)
class SymRow:
    id: int
    file_id: int
    ordinal: int
    fact: SymbolFact
    parent_id: int | None = None

    @property
    def name(self) -> str:
        return self.fact.name

    @property
    def qn(self) -> str:
        return self.fact.qualified_name

    @property
    def kind(self) -> str:
        return self.fact.kind


@dataclass(slots=True)
class EdgeOut:
    type: str
    src_kind: str
    src_id: int
    dst_kind: str | None
    dst_id: int | None
    dst_name: str | None
    confidence: str
    line: int | None
    meta: dict[str, Any] = field(default_factory=dict)
    #: (name, ecosystem) when the destination is an external package.
    external: tuple[str, str] | None = None


def file_keys(row_id: int, path: str, facts: FileFacts | None) -> set[str]:
    """Dependency keys a file provides (see module docstring)."""
    keys = {f"file:{row_id}", f"path:{path}", f"dir:{dirname(path)}", f"base:{basename(path)}"}
    if facts is None:
        return keys
    if facts.language == "python":
        keys.update(f"pymod:{k}" for k in python_suffix_keys(path))
    if facts.language in ("java", "kotlin") and facts.package is not None:
        keys.add(f"pkg:{facts.language}:{facts.package}")
    if facts.language == "go":
        keys.add(f"gopkg:{facts.module}")
    if facts.language == "rust":
        keys.add(f"rsmod:{facts.module}")
    for sym in facts.symbols:
        keys.add(f"name:{sym.name}")
        keys.add(f"qn:{sym.qualified_name}")
    return keys


class Tracker:
    def __init__(self) -> None:
        self.keys: set[str] = set()

    def add(self, key: str) -> None:
        self.keys.add(key)


class GlobalIndex:
    """All files, facts and symbols of a repository, indexed for lookups."""

    def __init__(self, files: Iterable[FileRow], symbols: Iterable[SymRow]):
        self.files: dict[int, FileRow] = {f.id: f for f in files}
        self.by_path: dict[str, int] = {f.path: f.id for f in self.files.values()}
        self.syms_by_file: dict[int, list[SymRow]] = defaultdict(list)
        self.sym_by_id: dict[int, SymRow] = {}
        self.by_name: dict[str, list[SymRow]] = defaultdict(list)
        self.by_qn: dict[str, list[SymRow]] = defaultdict(list)
        for s in symbols:
            self.syms_by_file[s.file_id].append(s)
            self.sym_by_id[s.id] = s
            self.by_name[s.name].append(s)
            self.by_qn[s.qn].append(s)
        for rows in self.syms_by_file.values():
            rows.sort(key=lambda r: r.ordinal)
        self.by_dir: dict[str, list[int]] = defaultdict(list)
        self.by_base: dict[str, list[int]] = defaultdict(list)
        self.pymod: dict[str, list[int]] = defaultdict(list)
        self.pkg: dict[str, list[int]] = defaultdict(list)
        self.gopkg: dict[str, list[int]] = defaultdict(list)
        self.rsmod: dict[str, list[int]] = defaultdict(list)
        for f in sorted(self.files.values(), key=lambda r: r.path):
            self.by_dir[dirname(f.path)].append(f.id)
            self.by_base[basename(f.path)].append(f.id)
            facts = f.facts
            if facts is None:
                continue
            if facts.language == "python":
                for k in python_suffix_keys(f.path):
                    self.pymod[k].append(f.id)
            elif facts.language in ("java", "kotlin") and facts.package is not None:
                self.pkg[f"{facts.language}:{facts.package}"].append(f.id)
            elif facts.language == "go":
                self.gopkg[facts.module].append(f.id)
            elif facts.language == "rust":
                self.rsmod[facts.module].append(f.id)


class Lookup:
    """Tracked access to a :class:`GlobalIndex` for one resolution pass."""

    def __init__(self, index: GlobalIndex):
        self.index = index
        self.tracker = Tracker()
        self._memo: dict[Any, tuple[Any, frozenset[str]]] = {}
        self._pending: dict[Any, Tracker] = {}

    # -- tracking ------------------------------------------------------------------------
    @contextmanager
    def tracking(self) -> Iterator[Tracker]:
        """Record keys into a fresh tracker for the duration of the block."""
        previous = self.tracker
        self.tracker = Tracker()
        try:
            yield self.tracker
        finally:
            self.tracker = previous

    def memo(
        self, key: Any, compute: Callable[[], T], *, on_cycle: Callable[[], T] | None = None
    ) -> T:
        """Cache ``compute()`` across files. The keys it recorded are replayed into the
        current tracker on every hit, so cached work still counts as a dependency."""
        hit = self._memo.get(key)
        if hit is not None:
            self.tracker.keys.update(hit[1])
            return hit[0]  # type: ignore[no-any-return]
        pending = self._pending.get(key)
        if pending is not None:
            if on_cycle is None:
                raise RuntimeError("cyclic resolver memo lookup without a fallback")
            self.tracker.keys.update(pending.keys)
            return on_cycle()
        outer = self.tracker
        with self.tracking() as inner:
            self._pending[key] = inner
            try:
                value = compute()
            finally:
                del self._pending[key]
                outer.keys.update(inner.keys)
        self._memo[key] = (value, frozenset(inner.keys))
        return value

    def note(self, key: str) -> None:
        self.tracker.add(key)

    # -- files ---------------------------------------------------------------------------
    def file(self, file_id: int) -> FileRow | None:
        self.tracker.add(f"file:{file_id}")
        return self.index.files.get(file_id)

    def facts(self, file_id: int) -> FileFacts | None:
        row = self.file(file_id)
        return row.facts if row is not None else None

    def path_exists(self, path: str) -> int | None:
        self.tracker.add(f"path:{path}")
        return self.index.by_path.get(path)

    def first_existing(self, paths: Iterable[str]) -> int | None:
        for p in paths:
            fid = self.path_exists(p)
            if fid is not None:
                return fid
        return None

    def files_in_dir(self, directory: str) -> list[int]:
        self.tracker.add(f"dir:{directory}")
        return list(self.index.by_dir.get(directory, ()))

    def files_named(self, name: str) -> list[int]:
        self.tracker.add(f"base:{name}")
        return list(self.index.by_base.get(name, ()))

    # -- symbols -------------------------------------------------------------------------
    def symbols_of(self, file_id: int) -> list[SymRow]:
        self.tracker.add(f"file:{file_id}")
        return self.index.syms_by_file.get(file_id, [])

    def symbol(self, sym_id: int) -> SymRow | None:
        row = self.index.sym_by_id.get(sym_id)
        if row is not None:
            self.tracker.add(f"file:{row.file_id}")
        return row

    def children(self, sym: SymRow) -> list[SymRow]:
        return [s for s in self.symbols_of(sym.file_id) if s.parent_id == sym.id]

    def symbols_named(self, name: str) -> list[SymRow]:
        self.tracker.add(f"name:{name}")
        return list(self.index.by_name.get(name, ()))

    def symbols_qn(self, qn: str) -> list[SymRow]:
        self.tracker.add(f"qn:{qn}")
        return list(self.index.by_qn.get(qn, ()))

    # -- language module maps ------------------------------------------------------------
    def python_modules(self, key: str) -> list[int]:
        self.tracker.add(f"pymod:{key}")
        return list(self.index.pymod.get(key, ()))

    def package_files(self, language: str, package: str) -> list[int]:
        self.tracker.add(f"pkg:{language}:{package}")
        return list(self.index.pkg.get(f"{language}:{package}", ()))

    def go_package(self, import_path: str) -> list[int]:
        self.tracker.add(f"gopkg:{import_path}")
        return list(self.index.gopkg.get(import_path, ()))

    def rust_module(self, module_path: str) -> list[int]:
        self.tracker.add(f"rsmod:{module_path}")
        return list(self.index.rsmod.get(module_path, ()))

    def file_language(self, file_id: int) -> str | None:
        row = self.index.files.get(file_id)
        return row.language if row is not None else None
