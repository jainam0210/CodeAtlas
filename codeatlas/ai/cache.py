"""AI response cache in the repository's ``index.db`` (SPEC §11.1).

Key = SHA-256 of (provider, model, prompt template version, question or artefact id, the
ordered content hashes of the context chunks). The cached value is the model's parsed
output; citations are re-validated against the same context on every hit.
"""

from __future__ import annotations

import hashlib
import json
import sqlite3
from collections.abc import Sequence
from datetime import UTC, datetime
from typing import Any


def cache_key(
    provider: str, model: str, template_version: str, question: str, chunk_hashes: Sequence[str]
) -> str:
    material = json.dumps(
        [provider, model, template_version, question, list(chunk_hashes)], separators=(",", ":")
    )
    return hashlib.sha256(material.encode()).hexdigest()


def get(conn: sqlite3.Connection, key: str) -> dict[str, Any] | None:
    row = conn.execute("SELECT response_json FROM ai_cache WHERE key = ?", (key,)).fetchone()
    if row is None:
        return None
    try:
        value = json.loads(row[0])
    except (ValueError, RecursionError):
        value = None
    if not isinstance(value, dict):
        evict(conn, key)
        return None
    return value


def evict(conn: sqlite3.Connection, key: str) -> None:
    with conn:
        conn.execute("DELETE FROM ai_cache WHERE key = ?", (key,))


def entry(output: dict[str, Any], excerpts: int | None) -> dict[str, Any]:
    """The cached value. ``excerpts`` = how many leading context excerpts the model saw."""
    return {"output": output} if excerpts is None else {"output": output, "excerpts": excerpts}


def excerpt_count(hit: dict[str, Any]) -> int | None:
    value = hit.get("excerpts")
    return value if isinstance(value, int) else None


def has(conn: sqlite3.Connection, key: str) -> bool:
    return conn.execute("SELECT 1 FROM ai_cache WHERE key = ?", (key,)).fetchone() is not None


def put(conn: sqlite3.Connection, key: str, value: dict[str, Any]) -> None:
    stamp = datetime.now(UTC).strftime("%Y-%m-%dT%H:%M:%S.%fZ")
    with conn:
        conn.execute(
            "INSERT OR REPLACE INTO ai_cache (key, response_json, created_at) VALUES (?, ?, ?)",
            (key, json.dumps(value, separators=(",", ":")), stamp),
        )
