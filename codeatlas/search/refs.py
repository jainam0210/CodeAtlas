"""Symbol references shared by source browsing and search (no server imports here)."""

from __future__ import annotations

import sqlite3
from typing import Any

from codeatlas.server.models.common import SymbolRef

SYMBOL_COLS = "s.id, s.name, s.qualified_name, s.kind, f.path, s.start_line, s.end_line"


def ref(row: sqlite3.Row | tuple[Any, ...]) -> SymbolRef:
    return SymbolRef(
        id=row[0],
        name=row[1],
        qualified_name=row[2],
        kind=row[3],
        path=row[4],
        start_line=row[5],
        end_line=row[6],
    )


def symbol_ref(conn: sqlite3.Connection, symbol_id: int) -> SymbolRef | None:
    row = conn.execute(
        f"SELECT {SYMBOL_COLS} FROM symbols s JOIN files f ON f.id = s.file_id WHERE s.id = ?",  # noqa: S608
        (symbol_id,),
    ).fetchone()
    return ref(row) if row else None
