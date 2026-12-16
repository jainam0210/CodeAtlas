"""Saved AI answers (index.db ``saved_answers``)."""

from __future__ import annotations

import hmac
import json
import sqlite3
from datetime import datetime

from codeatlas.ai.citations import NOT_ESTABLISHED
from codeatlas.server.models.ai import SavedAnswer
from codeatlas.server.models.common import GroundedAnswer, ValidationStats
from codeatlas.store.app_store import RepoRow


def parse_stamp(stamp: str) -> datetime:
    return datetime.fromisoformat(stamp.replace("Z", "+00:00"))


def save_proof(token: str, repo: RepoRow, question: str, answer: GroundedAnswer) -> str:
    material = json.dumps(
        ["save-answer", repo.id, repo.created_at, question, answer.model_dump(mode="json")],
        sort_keys=True,
        separators=(",", ":"),
    )
    return hmac.digest(token.encode(), material.encode(), "sha256").hex()


def unverified_answer(answer: GroundedAnswer) -> GroundedAnswer:
    note = "The server could not verify the provenance of this submitted answer."
    claims = [
        claim.model_copy(
            update={
                "citations": [],
                "validation": "unverified",
                "validation_notes": [note],
            }
        )
        for claim in answer.claims
    ]
    return answer.model_copy(
        update={
            "claims": claims,
            "citations": [],
            "searched": [],
            "cached": False,
            "insufficient_evidence": True,
            "missing": f"{NOT_ESTABLISHED} {note}",
            "validation": ValidationStats(
                claims=len(claims),
                supported=0,
                weakly_supported=0,
                unsupported=0,
                unverified=len(claims),
                general=0,
                removed_citation_ids=[],
            ),
        }
    )


def saved_answers(conn: sqlite3.Connection) -> list[SavedAnswer]:
    rows = conn.execute(
        "SELECT id, question, answer_json, created_at, server_verified "
        "FROM saved_answers ORDER BY id"
    ).fetchall()
    return [
        SavedAnswer(
            id=r[0],
            question=r[1],
            answer=answer if r[4] else unverified_answer(answer),
            created_at=parse_stamp(r[3]),
        )
        for r in rows
        for answer in (GroundedAnswer.model_validate_json(r[2]),)
    ]
