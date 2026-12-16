"""Recorded learning progress (SPEC §13.1, ``learning_progress`` table) and server-side
checking of quiz and exercise answers."""

from __future__ import annotations

import json
import sqlite3
from datetime import datetime

from codeatlas.learning.exercises import MAX_EXERCISE_ANSWERS, check_exercise
from codeatlas.learning.quiz import build_quiz
from codeatlas.search.service import SearchEnv
from codeatlas.server.models.common import ProgressKind, ProgressStatus
from codeatlas.server.models.learning import ItemProgress, ProgressRequest, ProgressResponse
from codeatlas.store.app_store import now_iso

STAGE_STATUSES: frozenset[ProgressStatus] = frozenset({"not_started", "in_progress", "completed"})


class ProgressError(ValueError):
    """Invalid progress submission (maps to 422)."""


class UnknownItemError(LookupError):
    """The item does not exist in this repository's learning path (maps to 404)."""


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


def save(
    conn: sqlite3.Connection,
    item_id: str,
    kind: ProgressKind,
    status: ProgressStatus,
    score: float | None,
    data: dict[str, object],
) -> str:
    stamp = now_iso()
    with conn:
        conn.execute(
            "INSERT INTO learning_progress (item_id, kind, status, score, updated_at, data_json) "
            "VALUES (?, ?, ?, ?, ?, ?) ON CONFLICT (item_id) DO UPDATE SET kind = excluded.kind, "
            "status = excluded.status, score = excluded.score, updated_at = excluded.updated_at, "
            "data_json = excluded.data_json",
            (item_id, kind, status, score, stamp, json.dumps(data)),
        )
    return stamp


def _dt(stamp: str) -> datetime:
    return datetime.fromisoformat(stamp.replace("Z", "+00:00"))


def record_progress(env: SearchEnv, body: ProgressRequest, *, group_depth: int) -> ProgressResponse:
    from codeatlas.graph.model import GRAPHS
    from codeatlas.learning.path import cached_ai_quiz, skeleton

    conn = env.conn
    if body.kind == "interview":
        raise ProgressError("Interview ratings are recorded through /interview/rating.")
    if body.kind == "stage":
        stages = {s.id for s in skeleton(env, group_depth)}
        if body.item_id not in stages:
            raise UnknownItemError(f"Learning stage {body.item_id!r} does not exist.")
        if body.status not in STAGE_STATUSES or body.answer is not None:
            raise ProgressError(
                "A stage takes a 'status' of not_started, in_progress or completed, and no answer."
            )
        stamp = save(conn, body.item_id, "stage", body.status, None, {})
        return ProgressResponse(
            item_id=body.item_id,
            kind="stage",
            status=body.status,
            score=None,
            correct=None,
            expected=None,
            explanation=None,
            evidence=[],
            updated_at=_dt(stamp),
        )
    if not body.answer:
        raise ProgressError("Submit an 'answer' for a quiz or an exercise; it is checked here.")
    if body.status is not None:
        raise ProgressError("The status of a quiz or exercise comes from checking the answer.")
    graph = GRAPHS.get(env.db_path)
    if len(body.answer) > MAX_EXERCISE_ANSWERS or any(len(a) > 4096 for a in body.answer):
        raise ProgressError(
            f"Submit up to {MAX_EXERCISE_ANSWERS} answers of at most 4,096 characters."
        )
    answer = body.answer
    if body.kind == "quiz":
        if body.item_id.startswith("quiz:ai:"):
            ai = cached_ai_quiz(env, skeleton(env, group_depth), body.item_id)
            if ai is None:
                raise UnknownItemError(
                    "This AI question is no longer available (the index or provider changed)."
                )
            expected, explanation, evidence = ai.correct, ai.explanation, ai.question.evidence
        else:
            built = build_quiz(graph, body.item_id)
            if built is None:
                raise UnknownItemError(f"Quiz {body.item_id!r} does not exist.")
            expected, explanation, evidence = (
                built.correct,
                built.explanation,
                built.question.evidence,
            )
        correct = sorted(set(answer)) == expected
        score = 1.0 if correct else 0.0
    else:
        result = check_exercise(graph, body.item_id, answer)
        if result is None:
            raise UnknownItemError(f"Exercise {body.item_id!r} does not exist.")
        correct, score = result.correct, result.score
        expected, explanation, evidence = result.expected, result.explanation, result.evidence
    status: ProgressStatus = "correct" if correct else "incorrect"
    stamp = save(conn, body.item_id, body.kind, status, score, {"answer": answer})
    return ProgressResponse(
        item_id=body.item_id,
        kind=body.kind,
        status=status,
        score=score,
        correct=correct,
        expected=expected,
        explanation=explanation,
        evidence=evidence,
        updated_at=_dt(stamp),
    )
