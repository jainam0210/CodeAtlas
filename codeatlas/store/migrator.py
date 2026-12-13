"""Numbered SQL migrations applied at startup (SPEC §4).

Migrations live in ``codeatlas/store/migrations/<db>/NNNN_<name>.sql``. The applied
version is tracked with ``PRAGMA user_version``; each file runs in its own transaction.
For ``index.db`` the version is mirrored into ``meta('schema_version')``.
"""

from __future__ import annotations

import re
import sqlite3
from dataclasses import dataclass
from importlib import resources
from pathlib import Path
from typing import Literal

from codeatlas.store.db import connect

DbKind = Literal["app", "index"]

_NAME_RE = re.compile(r"^(\d{4})_[a-z0-9_]+\.sql$")


@dataclass(frozen=True, slots=True)
class Migration:
    version: int
    name: str
    sql: str


class MigrationError(RuntimeError):
    """Raised when migration files are malformed or the database is newer than the code."""


def load_migrations(kind: DbKind) -> list[Migration]:
    """Return the migrations for ``kind`` sorted by version, validating numbering."""
    folder = resources.files("codeatlas.store").joinpath("migrations", kind)
    found: list[Migration] = []
    for entry in folder.iterdir():
        if not entry.name.endswith(".sql"):
            continue
        match = _NAME_RE.match(entry.name)
        if match is None:
            raise MigrationError(f"bad migration file name: {kind}/{entry.name}")
        found.append(Migration(int(match.group(1)), entry.name, entry.read_text("utf-8")))
    found.sort(key=lambda m: m.version)
    expected = list(range(1, len(found) + 1))
    if [m.version for m in found] != expected:
        raise MigrationError(f"{kind} migrations must be numbered 0001..N without gaps")
    return found


def latest_version(kind: DbKind) -> int:
    return len(load_migrations(kind))


def apply_migrations(conn: sqlite3.Connection, kind: DbKind) -> int:
    """Apply pending migrations to an open connection; return the resulting version."""
    migrations = load_migrations(kind)
    current = int(conn.execute("PRAGMA user_version").fetchone()[0])
    if current > len(migrations):
        raise MigrationError(
            f"{kind} database is at schema version {current}, newer than this CodeAtlas "
            f"({len(migrations)}); upgrade CodeAtlas or delete the database"
        )
    for migration in migrations[current:]:
        # executescript() commits any open transaction first, so BEGIN/COMMIT live in the
        # script itself to make each migration atomic.
        # The version is an int parsed from the file name, never external input.
        meta_sql = (
            "INSERT INTO meta (key, value) VALUES ('schema_version', "  # noqa: S608
            f"'{migration.version}') ON CONFLICT (key) DO UPDATE SET value = excluded.value;"
        )
        script = "\n".join(
            [
                "BEGIN;",
                migration.sql,
                f"PRAGMA user_version = {migration.version};",
                meta_sql if kind == "index" else "",
                "COMMIT;",
            ]
        )
        try:
            conn.executescript(script)
        except sqlite3.Error as exc:
            if conn.in_transaction:
                conn.rollback()
            raise MigrationError(f"{kind}/{migration.name} failed: {exc}") from exc
    return len(migrations)


def migrate(path: Path, kind: DbKind) -> int:
    conn = connect(path)
    try:
        return apply_migrations(conn, kind)
    finally:
        conn.close()


def migrate_app_db(path: Path) -> int:
    return migrate(path, "app")


def migrate_index_db(path: Path) -> int:
    return migrate(path, "index")
