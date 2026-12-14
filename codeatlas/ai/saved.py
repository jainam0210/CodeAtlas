"""Saved AI answers (index.db ``saved_answers``)."""

from __future__ import annotations

import sqlite3
from datetime import datetime

from codeatlas.server.models.ai import SavedAnswer
from codeatlas.server.models.common import GroundedAnswer


def parse_stamp(stamp: str) -> datetime:
    return datetime.fromisoformat(stamp.replace("Z", "+00:00"))


def saved_answers(conn: sqlite3.Connection) -> list[SavedAnswer]:
    rows = conn.execute(
        "SELECT id, question, answer_json, created_at FROM saved_answers ORDER BY id"
    ).fetchall()
    return [
        SavedAnswer(
            id=r[0],
            question=r[1],
            answer=GroundedAnswer.model_validate_json(r[2]),
            created_at=parse_stamp(r[3]),
        )
        for r in rows
    ]
