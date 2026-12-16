"""Data access for a repository's ``index.db`` (SPEC §4).

Writes happen only from the indexing pipeline (one writer per repository); API reads use
their own connections. FTS rows have no foreign keys, so every delete of chunks or
symbols removes the matching FTS rows first.
"""

from __future__ import annotations

import json
import sqlite3
import uuid
from collections.abc import Iterable, Iterator, Sequence
from contextlib import contextmanager
from dataclasses import dataclass
from pathlib import Path
from typing import Any

from codeatlas.ingest.discovery import DiscoveredFile
from codeatlas.parsing.facts import FileFacts
from codeatlas.resolve.context import EdgeOut, FileRow, GlobalIndex, SymRow, key_hash
from codeatlas.store.db import connect
from codeatlas.store.migrator import apply_migrations

CHUNK = 500  # max SQL variables per IN (...) batch
#: An index run publishes its changes in one write transaction (SPEC §9.2), which can take
#: a while on a large repository. Other writers (learning progress, saved answers, the AI
#: cache) wait for it instead of failing; readers never wait.
BUSY_TIMEOUT_MS = 60_000


def open_index(path: Path, *, read_only: bool = False) -> sqlite3.Connection:
    conn = connect(path, read_only=read_only)
    conn.execute(f"PRAGMA busy_timeout = {BUSY_TIMEOUT_MS}")
    if not read_only:
        apply_migrations(conn, "index")
    return conn


@contextmanager
def snapshot(conn: sqlite3.Connection) -> Iterator[None]:
    """Let every read inside see the same published index, also if a refresh ends meanwhile.
    For reads only."""
    if conn.in_transaction:
        yield
        return
    conn.execute("BEGIN")
    try:
        yield
    finally:
        conn.rollback()


def _batches(items: Sequence[Any], size: int = CHUNK) -> Iterator[Sequence[Any]]:
    for i in range(0, len(items), size):
        yield items[i : i + size]


def _rowid(cur: sqlite3.Cursor) -> int:
    if cur.lastrowid is None:
        raise sqlite3.DatabaseError("INSERT did not return a row id")
    return cur.lastrowid


def _placeholders(n: int) -> str:
    return ",".join("?" * n)


@dataclass(slots=True)
class StoredFile:
    id: int
    path: str
    sha256: str
    language: str | None
    tier: str
    parse_status: str
    parse_error: str | None
    size: int


# -- meta --------------------------------------------------------------------------------
def get_meta(conn: sqlite3.Connection, key: str) -> str | None:
    row = conn.execute("SELECT value FROM meta WHERE key = ?", (key,)).fetchone()
    return str(row[0]) if row is not None else None


def set_meta(conn: sqlite3.Connection, key: str, value: str) -> None:
    conn.execute(
        "INSERT INTO meta (key, value) VALUES (?, ?) "
        "ON CONFLICT (key) DO UPDATE SET value = excluded.value",
        (key, value),
    )


def get_meta_json(conn: sqlite3.Connection, key: str, default: Any) -> Any:
    raw = get_meta(conn, key)
    return json.loads(raw) if raw is not None else default


def set_meta_json(conn: sqlite3.Connection, key: str, value: Any) -> None:
    set_meta(conn, key, json.dumps(value, separators=(",", ":"), sort_keys=True))


def ensure_generation(conn: sqlite3.Connection) -> None:
    """Give a new index database an identity that no other one ever has.

    Importing a deleted repository again reuses its path, and revisions and row ids start
    over, so without this a cache could take the new index for the old one."""
    if get_meta(conn, "index_generation") is None:
        set_meta(conn, "index_generation", uuid.uuid4().hex)


def index_version(conn: sqlite3.Connection) -> str:
    """Identifies the published structure (files, symbols, edges, chunks): the key for
    anything cached from it, in memory or on disk."""
    generation = get_meta(conn, "index_generation") or "0"
    return f"{generation}.{get_meta(conn, 'index_revision') or '0'}"


# -- files -------------------------------------------------------------------------------
def stored_files(conn: sqlite3.Connection) -> dict[str, StoredFile]:
    rows = conn.execute(
        "SELECT id, path, sha256, language, tier, parse_status, parse_error, size FROM files"
    )
    return {r["path"]: StoredFile(*r) for r in rows}


def _file_values(f: DiscoveredFile, run_id: int | None) -> tuple[Any, ...]:
    status = "skipped" if f.skip_reason else "ok"
    return (
        f.language,
        f.tier,
        f.size,
        f.sha256,
        f.loc,
        int(f.is_test),
        int(f.is_config),
        int(f.is_generated),
        int(f.is_secret_like),
        status,
        f.skip_reason,
        run_id,
    )


def insert_file(conn: sqlite3.Connection, f: DiscoveredFile, run_id: int | None) -> int:
    cur = conn.execute(
        "INSERT INTO files (path, language, tier, size, sha256, loc, is_test, is_config, "
        "is_generated, is_secret_like, parse_status, parse_error, index_run_id) "
        "VALUES (?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?)",
        (f.path, *_file_values(f, run_id)),
    )
    return _rowid(cur)


def update_file(
    conn: sqlite3.Connection, file_id: int, f: DiscoveredFile, run_id: int | None
) -> None:
    conn.execute(
        "UPDATE files SET path = ?, language = ?, tier = ?, size = ?, sha256 = ?, loc = ?, "
        "is_test = ?, is_config = ?, is_generated = ?, is_secret_like = ?, parse_status = ?, "
        "parse_error = ?, index_run_id = ? WHERE id = ?",
        (f.path, *_file_values(f, run_id), file_id),
    )


def set_parse_status(
    conn: sqlite3.Connection, file_id: int, status: str, error: str | None
) -> None:
    conn.execute(
        "UPDATE files SET parse_status = ?, parse_error = ? WHERE id = ?", (status, error, file_id)
    )


def clear_file_content(conn: sqlite3.Connection, file_ids: Sequence[int]) -> None:
    """Remove everything derived from these files' content (SPEC §9.2): symbols, facts,
    chunks, FTS rows, endpoints, resolution deps and edges they originated."""
    for batch in _batches(list(file_ids)):
        ph = _placeholders(len(batch))
        for fts, table in (("chunks_fts", "chunks"), ("symbols_fts", "symbols")):
            conn.execute(
                f"DELETE FROM {fts} WHERE rowid IN "  # noqa: S608
                f"(SELECT id FROM {table} WHERE file_id IN ({ph}))",
                batch,
            )
        for table, col in (
            ("edges", "origin_file_id"),
            ("endpoints", "file_id"),
            ("chunks", "file_id"),
            ("file_facts", "file_id"),
            ("resolve_deps", "file_id"),
        ):
            conn.execute(f"DELETE FROM {table} WHERE {col} IN ({ph})", batch)  # noqa: S608
        # Children first is not required (parent_id cascades), but delete by file in one go.
        conn.execute(f"DELETE FROM symbols WHERE file_id IN ({ph})", batch)  # noqa: S608


def delete_files(conn: sqlite3.Connection, file_ids: Sequence[int]) -> None:
    clear_file_content(conn, file_ids)
    for batch in _batches(list(file_ids)):
        conn.execute(f"DELETE FROM files WHERE id IN ({_placeholders(len(batch))})", batch)  # noqa: S608


def wipe_index(conn: sqlite3.Connection) -> None:
    """Drop all derived index content for a full re-index. Embeddings, the AI cache, saved
    answers and learning progress are kept (they are keyed by content or belong to the
    user)."""
    for table in (
        "chunks_fts",
        "symbols_fts",
        "edges",
        "endpoints",
        "chunks",
        "file_facts",
        "resolve_deps",
        "symbols",
        "files",
        "externals",
    ):
        conn.execute(f"DELETE FROM {table}")  # noqa: S608


# -- facts and symbols ---------------------------------------------------------------------
def write_facts(conn: sqlite3.Connection, file_id: int, facts: FileFacts) -> list[int]:
    """Store facts and their symbols (+ FTS rows). Returns symbol ids in facts order."""
    conn.execute(
        "INSERT INTO file_facts (file_id, facts_json) VALUES (?, ?) "
        "ON CONFLICT (file_id) DO UPDATE SET facts_json = excluded.facts_json",
        (file_id, facts.to_json()),
    )
    ids: list[int] = []
    for sym in facts.symbols:
        cur = conn.execute(
            "INSERT INTO symbols (file_id, name, qualified_name, kind, parent_id, start_line, "
            "start_col, end_line, end_col, signature, docstring, decorators_json, exported, "
            "content_hash) VALUES (?, ?, ?, ?, NULL, ?, ?, ?, ?, ?, ?, ?, ?, ?)",
            (
                file_id,
                sym.name,
                sym.qualified_name,
                sym.kind,
                sym.start_line,
                sym.start_col,
                sym.end_line,
                sym.end_col,
                sym.signature,
                sym.docstring,
                json.dumps(sym.decorators),
                int(sym.exported),
                sym.content_hash,
            ),
        )
        ids.append(_rowid(cur))
    updates = [
        (ids[sym.parent], ids[i])
        for i, sym in enumerate(facts.symbols)
        if sym.parent is not None and 0 <= sym.parent < len(ids)
    ]
    if updates:
        conn.executemany("UPDATE symbols SET parent_id = ? WHERE id = ?", updates)
    conn.executemany(
        "INSERT INTO symbols_fts (rowid, name, qualified_name, docstring) VALUES (?, ?, ?, ?)",
        [
            (ids[i], s.name, s.qualified_name, s.docstring or "")
            for i, s in enumerate(facts.symbols)
        ],
    )
    return ids


def load_global_index(conn: sqlite3.Connection) -> GlobalIndex:
    facts: dict[int, FileFacts] = {}
    for row in conn.execute("SELECT file_id, facts_json FROM file_facts"):
        facts[row[0]] = FileFacts.from_json(row[1])
    files = [
        FileRow(
            r["id"], r["path"], r["language"], r["tier"], bool(r["is_test"]), facts.get(r["id"])
        )
        for r in conn.execute("SELECT id, path, language, tier, is_test FROM files")
    ]
    symbols: list[SymRow] = []
    by_file: dict[int, list[tuple[int, int | None]]] = {}
    for r in conn.execute("SELECT id, file_id, parent_id FROM symbols ORDER BY file_id, id"):
        by_file.setdefault(r[1], []).append((r[0], r[2]))
    for file_id, rows in by_file.items():
        f = facts.get(file_id)
        if f is None:
            continue
        for ordinal, (sym_id, parent_id) in enumerate(rows):
            if ordinal < len(f.symbols):
                symbols.append(SymRow(sym_id, file_id, ordinal, f.symbols[ordinal], parent_id))
    return GlobalIndex(files, symbols)


# -- edges and dependencies ----------------------------------------------------------------
def external_id(
    conn: sqlite3.Connection, cache: dict[tuple[str, str], int], ext: tuple[str, str]
) -> int:
    found = cache.get(ext)
    if found is not None:
        return found
    conn.execute("INSERT OR IGNORE INTO externals (name, ecosystem) VALUES (?, ?)", ext)
    row = conn.execute("SELECT id FROM externals WHERE name = ? AND ecosystem = ?", ext).fetchone()
    cache[ext] = int(row[0])
    return cache[ext]


def replace_edges(
    conn: sqlite3.Connection,
    origin_file_id: int,
    edges: Iterable[EdgeOut],
    ext_cache: dict[tuple[str, str], int],
    *,
    types: Sequence[str] | None = None,
) -> int:
    if types is None:
        conn.execute("DELETE FROM edges WHERE origin_file_id = ?", (origin_file_id,))
    else:
        conn.execute(
            "DELETE FROM edges WHERE origin_file_id = ? "  # noqa: S608
            f"AND type IN ({_placeholders(len(types))})",
            (origin_file_id, *types),
        )
    rows = []
    for e in edges:
        dst_id = e.dst_id
        if e.external is not None:
            dst_id = external_id(conn, ext_cache, e.external)
        rows.append(
            (
                e.type,
                e.src_kind,
                e.src_id,
                e.dst_kind,
                dst_id,
                e.dst_name,
                e.confidence,
                origin_file_id,
                e.line,
                json.dumps(e.meta, separators=(",", ":"), sort_keys=True) if e.meta else "{}",
            )
        )
    conn.executemany(
        "INSERT INTO edges (type, src_kind, src_id, dst_kind, dst_id, dst_name, confidence, "
        "origin_file_id, line, meta_json) VALUES (?, ?, ?, ?, ?, ?, ?, ?, ?, ?)",
        rows,
    )
    return len(rows)


def replace_deps(conn: sqlite3.Connection, file_id: int, keys: Iterable[str]) -> None:
    conn.execute("DELETE FROM resolve_deps WHERE file_id = ?", (file_id,))
    conn.executemany(
        "INSERT OR IGNORE INTO resolve_deps (file_id, key_hash) VALUES (?, ?)",
        [(file_id, key_hash(k)) for k in keys],
    )


def dependents(conn: sqlite3.Connection, keys: Iterable[str]) -> set[int]:
    hashes = sorted({key_hash(k) for k in keys})
    out: set[int] = set()
    for batch in _batches(hashes):
        out.update(
            r[0]
            for r in conn.execute(
                "SELECT DISTINCT file_id FROM resolve_deps "  # noqa: S608
                f"WHERE key_hash IN ({_placeholders(len(batch))})",
                batch,
            )
        )
    return out


def files_with_edges_into(conn: sqlite3.Connection, file_ids: Sequence[int]) -> set[int]:
    """Origin files of edges whose destination is in (a symbol of) these files."""
    out: set[int] = set()
    for batch in _batches(list(file_ids)):
        ph = _placeholders(len(batch))
        out.update(
            r[0]
            for r in conn.execute(
                "SELECT DISTINCT origin_file_id FROM edges "  # noqa: S608
                f"WHERE (dst_kind = 'file' AND dst_id IN ({ph})) OR (dst_kind = 'symbol' AND "
                f"dst_id IN (SELECT id FROM symbols WHERE file_id IN ({ph})))",
                [*batch, *batch],
            )
        )
    return out


def files_with_unresolved_names(conn: sqlite3.Connection, names: Iterable[str]) -> set[int]:
    """Origin files of unresolved edges whose ``dst_name`` (or its last segment) is one of
    ``names`` (SPEC §9.2)."""
    wanted = set(names)
    out: set[int] = set()
    for origin, dst_name in conn.execute(
        "SELECT origin_file_id, dst_name FROM edges "
        "WHERE confidence = 'unresolved' AND dst_name IS NOT NULL"
    ):
        tail = dst_name.replace("::", ".").replace("/", ".").rsplit(".", 1)[-1]
        if dst_name in wanted or tail in wanted:
            out.add(origin)
    return out


def gc_externals(conn: sqlite3.Connection) -> None:
    conn.execute(
        "DELETE FROM externals WHERE id NOT IN "
        "(SELECT dst_id FROM edges WHERE dst_kind = 'external' AND dst_id IS NOT NULL)"
    )


def gc_embeddings(conn: sqlite3.Connection) -> int:
    """Embeddings are keyed by content hash; drop those no chunk references (SPEC §9.2)."""
    cur = conn.execute(
        "DELETE FROM embeddings WHERE content_hash NOT IN (SELECT content_hash FROM chunks)"
    )
    return cur.rowcount


# -- normalized dump (SPEC §9.4, export kind=normalized) -----------------------------------
def normalized_dump(conn: sqlite3.Connection) -> dict[str, list[dict[str, Any]]]:
    symbols = [
        {
            "path": r["path"],
            "qualified_name": r["qualified_name"],
            "kind": r["kind"],
            "start_line": r["start_line"],
            "start_col": r["start_col"],
            "end_line": r["end_line"],
            "end_col": r["end_col"],
        }
        for r in conn.execute(
            "SELECT f.path, s.qualified_name, s.kind, s.start_line, s.start_col, s.end_line, "
            "s.end_col FROM symbols s JOIN files f ON f.id = s.file_id"
        )
    ]
    symbols.sort(
        key=lambda s: (
            s["path"],
            s["qualified_name"],
            s["kind"],
            s["start_line"],
            s["start_col"],
            s["end_line"],
            s["end_col"],
        )
    )
    paths = {r[0]: r[1] for r in conn.execute("SELECT id, path FROM files")}
    qns = {r[0]: r[1] for r in conn.execute("SELECT id, qualified_name FROM symbols")}
    exts = {r[0]: r[1] for r in conn.execute("SELECT id, name FROM externals")}

    tables: dict[str | None, dict[int, str]] = {"file": paths, "symbol": qns, "external": exts}

    def name(kind: str | None, ident: int | None, fallback: str | None) -> str:
        table = tables.get(kind)
        if table is not None and ident is not None and ident in table:
            return str(table[ident])
        return fallback or ""

    edges = [
        {
            "type": r["type"],
            "src": name(r["src_kind"], r["src_id"], None),
            "dst": name(r["dst_kind"], r["dst_id"], r["dst_name"]),
            "confidence": r["confidence"],
        }
        for r in conn.execute(
            "SELECT type, src_kind, src_id, dst_kind, dst_id, dst_name, confidence FROM edges"
        )
    ]
    edges.sort(key=lambda e: (e["type"], e["src"], e["dst"], e["confidence"]))
    return {"symbols": symbols, "edges": edges}
