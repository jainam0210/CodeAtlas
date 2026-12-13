import sqlite3
from collections.abc import Iterator
from pathlib import Path

import pytest

from codeatlas.store.db import connect
from codeatlas.store.migrator import (
    MigrationError,
    apply_migrations,
    latest_version,
    load_migrations,
    migrate_app_db,
    migrate_index_db,
)

APP_TABLES = {"repos", "index_runs", "settings", "ai_usage"}
INDEX_TABLES = {
    "files",
    "file_facts",
    "symbols",
    "externals",
    "edges",
    "endpoints",
    "chunks",
    "embeddings",
    "chunks_fts",
    "symbols_fts",
    "git_commits",
    "git_file_changes",
    "cochange",
    "ai_cache",
    "saved_answers",
    "learning_progress",
    "meta",
}
# Indexes SPEC §4 names explicitly: (table, columns).
SPEC_INDEXES = {
    ("symbols", ("qualified_name",)),
    ("symbols", ("name",)),
    ("symbols", ("file_id",)),
    ("edges", ("src_kind", "src_id")),
    ("edges", ("dst_kind", "dst_id")),
    ("edges", ("origin_file_id",)),
    ("edges", ("dst_name",)),
}
NOW = "2026-12-13T00:00:00Z"


@pytest.fixture
def app_db(tmp_path: Path) -> Iterator[sqlite3.Connection]:
    path = tmp_path / "app.db"
    migrate_app_db(path)
    conn = connect(path)
    yield conn
    conn.close()


@pytest.fixture
def index_db(tmp_path: Path) -> Iterator[sqlite3.Connection]:
    path = tmp_path / "repos" / "r" / "index.db"
    migrate_index_db(path)
    conn = connect(path)
    yield conn
    conn.close()


def _tables(conn: sqlite3.Connection) -> set[str]:
    rows = conn.execute("SELECT name FROM sqlite_master WHERE type = 'table'").fetchall()
    return {r[0] for r in rows}


def _index_columns(conn: sqlite3.Connection) -> set[tuple[str, tuple[str, ...]]]:
    out: set[tuple[str, tuple[str, ...]]] = set()
    for (table,) in conn.execute("SELECT name FROM sqlite_master WHERE type = 'table'"):
        for idx in conn.execute(f"PRAGMA index_list('{table}')"):
            cols = tuple(r["name"] for r in conn.execute(f"PRAGMA index_info('{idx['name']}')"))
            out.add((table, cols))
    return out


def test_app_tables(app_db: sqlite3.Connection) -> None:
    assert _tables(app_db) >= APP_TABLES


def test_index_tables_and_spec_indexes(index_db: sqlite3.Connection) -> None:
    assert _tables(index_db) >= INDEX_TABLES
    assert _index_columns(index_db) >= SPEC_INDEXES
    unique_path = [
        i
        for i in index_db.execute("PRAGMA index_list('files')")
        if i["unique"] and i["origin"] == "u"
    ]
    assert unique_path, "files.path must be UNIQUE"


def test_pragmas(index_db: sqlite3.Connection) -> None:
    assert index_db.execute("PRAGMA journal_mode").fetchone()[0] == "wal"
    assert index_db.execute("PRAGMA foreign_keys").fetchone()[0] == 1


def test_versions_recorded(tmp_path: Path, index_db: sqlite3.Connection) -> None:
    version = latest_version("index")
    assert index_db.execute("PRAGMA user_version").fetchone()[0] == version
    row = index_db.execute("SELECT value FROM meta WHERE key = 'schema_version'").fetchone()
    assert row[0] == str(version)


def test_idempotent(tmp_path: Path) -> None:
    path = tmp_path / "app.db"
    assert migrate_app_db(path) == latest_version("app")
    assert migrate_app_db(path) == latest_version("app")


def test_newer_database_rejected(tmp_path: Path) -> None:
    path = tmp_path / "app.db"
    migrate_app_db(path)
    conn = connect(path)
    conn.execute("PRAGMA user_version = 999")
    with pytest.raises(MigrationError, match="newer"):
        apply_migrations(conn, "app")
    conn.close()


def test_migration_files_are_contiguous() -> None:
    for kind in ("app", "index"):
        versions = [m.version for m in load_migrations(kind)]
        assert versions == list(range(1, len(versions) + 1))


def _insert_file(conn: sqlite3.Connection, path: str = "pkg/a.py") -> int:
    cur = conn.execute(
        "INSERT INTO files (path, language, tier, size, sha256, parse_status) "
        "VALUES (?, 'python', 'deep', 10, 'h', 'ok')",
        (path,),
    )
    assert cur.lastrowid is not None
    return cur.lastrowid


def test_file_delete_cascades(index_db: sqlite3.Connection) -> None:
    fid = _insert_file(index_db)
    sid = index_db.execute(
        "INSERT INTO symbols (file_id, name, qualified_name, kind, start_line, end_line) "
        "VALUES (?, 'f', 'pkg.a.f', 'function', 1, 2)",
        (fid,),
    ).lastrowid
    index_db.execute("INSERT INTO file_facts VALUES (?, '{}')", (fid,))
    index_db.execute(
        "INSERT INTO chunks (file_id, symbol_id, start_line, end_line, content_hash, text) "
        "VALUES (?, ?, 1, 2, 'c', 'def f(): pass')",
        (fid, sid),
    )
    index_db.execute(
        "INSERT INTO edges (type, src_kind, src_id, dst_name, confidence, origin_file_id) "
        "VALUES ('calls', 'symbol', ?, 'g', 'unresolved', ?)",
        (sid, fid),
    )
    index_db.execute(
        "INSERT INTO endpoints (framework, method, path, handler_symbol_id, file_id, line) "
        "VALUES ('fastapi', 'GET', '/x', ?, ?, 1)",
        (sid, fid),
    )
    index_db.execute("DELETE FROM files WHERE id = ?", (fid,))
    for table in ("symbols", "file_facts", "chunks", "edges", "endpoints"):
        assert index_db.execute(f"SELECT count(*) FROM {table}").fetchone()[0] == 0, table


def test_check_constraints(index_db: sqlite3.Connection) -> None:
    fid = _insert_file(index_db)
    with pytest.raises(sqlite3.IntegrityError):
        index_db.execute(
            "INSERT INTO edges (type, src_kind, src_id, confidence, origin_file_id) "
            "VALUES ('calls', 'symbol', 1, 'probably', ?)",
            (fid,),
        )
    with pytest.raises(sqlite3.IntegrityError):
        _insert_file(index_db)  # duplicate path


def test_fts_tables(index_db: sqlite3.Connection) -> None:
    index_db.execute(
        "INSERT INTO symbols_fts (rowid, name, qualified_name, docstring) "
        "VALUES (7, 'parseConfigFile', 'app.config.parseConfigFile', 'Read the config.')"
    )
    rows = index_db.execute(
        "SELECT rowid FROM symbols_fts WHERE symbols_fts MATCH ?", ('"nfigfi"',)
    ).fetchall()
    assert [r[0] for r in rows] == [7]
    index_db.execute(
        "INSERT INTO chunks_fts (rowid, text, path, identifiers) "
        "VALUES (3, 'def load_user(): ...', 'app/users.py', 'load user')"
    )
    rows = index_db.execute(
        "SELECT rowid, bm25(chunks_fts) FROM chunks_fts WHERE chunks_fts MATCH 'user'"
    ).fetchall()
    assert [r[0] for r in rows] == [3]


def test_repo_delete_cascades_runs(app_db: sqlite3.Connection) -> None:
    app_db.execute(
        "INSERT INTO repos (id, name, source_kind, source, local_path, created_at, updated_at) "
        "VALUES ('r-1', 'r', 'local', '/x', '/x', ?, ?)",
        (NOW, NOW),
    )
    app_db.execute(
        "INSERT INTO index_runs (repo_id, kind, started_at) VALUES ('r-1', 'full', ?)", (NOW,)
    )
    app_db.execute(
        "INSERT INTO ai_usage (repo_id, provider, model, purpose, status, created_at) "
        "VALUES ('r-1', 'mock', 'm', 'ask', 'ok', ?)",
        (NOW,),
    )
    app_db.execute("DELETE FROM repos WHERE id = 'r-1'")
    assert app_db.execute("SELECT count(*) FROM index_runs").fetchone()[0] == 0
    assert app_db.execute("SELECT count(*) FROM ai_usage").fetchone()[0] == 0


def test_same_source_and_branch_unique(app_db: sqlite3.Connection) -> None:
    sql = (
        "INSERT INTO repos (id, name, source_kind, source, local_path, branch, created_at, "
        "updated_at) VALUES (?, 'r', 'url', 'https://github.com/a/b', '/d', ?, ?, ?)"
    )
    app_db.execute(sql, ("r-1", None, NOW, NOW))
    app_db.execute(sql, ("r-2", "dev", NOW, NOW))
    with pytest.raises(sqlite3.IntegrityError):
        app_db.execute(sql, ("r-3", None, NOW, NOW))


def test_failed_migration_rolls_back(tmp_path: Path, monkeypatch: pytest.MonkeyPatch) -> None:
    from codeatlas.store import migrator

    fake = [
        migrator.Migration(1, "0001_ok.sql", "CREATE TABLE ok (x);"),
        migrator.Migration(
            2, "0002_bad.sql", "CREATE TABLE half (x); INSERT INTO nope VALUES (1);"
        ),
    ]
    monkeypatch.setattr(migrator, "load_migrations", lambda kind: fake)
    conn = connect(tmp_path / "x.db")
    with pytest.raises(MigrationError, match="0002_bad"):
        apply_migrations(conn, "app")
    assert conn.execute("PRAGMA user_version").fetchone()[0] == 1
    assert "ok" in _tables(conn)
    assert "half" not in _tables(conn)
    conn.close()
