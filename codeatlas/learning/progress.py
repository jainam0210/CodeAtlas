"""Recorded learning progress (SPEC §13.1, ``learning_progress`` table)."""

from __future__ import annotations

import sqlite3
from datetime import datetime

from codeatlas.server.models.learning import ItemProgress


def item_progress(conn: sqlite3.Connection) -> dict[str, ItemProgress]:
    """Last recorded status and score of every quiz and exercise, keyed by item id.

    Feeds ``LearningResponse.item_progress``. Items that were never answered are absent.
    """
    rows = conn.execute(
        "SELECT item_id, kind, status, score, updated_at FROM learning_progress "
        "WHERE kind IN ('quiz', 'exercise') ORDER BY item_id"
    )
    return {
        row[0]: ItemProgress(
            kind=row[1],
            status=row[2],
            score=row[3],
            updated_at=datetime.fromisoformat(row[4]),
        )
        for row in rows
    }
