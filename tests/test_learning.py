"""Recorded learning progress feeding ``LearningResponse.item_progress`` (API request
2026-12-14: per-item quiz and exercise progress)."""

from __future__ import annotations

from datetime import UTC, datetime
from pathlib import Path

from codeatlas.learning.progress import item_progress
from codeatlas.server.models.learning import ItemProgress, LearningResponse
from codeatlas.store.index_store import open_index


def test_item_progress_reads_quiz_and_exercise_rows(tmp_path: Path) -> None:
    conn = open_index(tmp_path / "index.db")
    conn.executemany(
        "INSERT INTO learning_progress (item_id, kind, status, score, updated_at, data_json) "
        "VALUES (?, ?, ?, ?, ?, ?)",
        [
            ("quiz:entry:1", "quiz", "correct", 1.0, "2026-12-14T10:00:00.000000Z", "{}"),
            ("exercise:trace:2", "exercise", "incorrect", 0.0, "2026-12-14T11:30:00Z", "{}"),
            ("exercise:locate:3", "exercise", "completed", None, "2026-12-14T12:00:00Z", "{}"),
            ("stage:purpose", "stage", "completed", None, "2026-12-14T09:00:00Z", "{}"),
            ("interview:q1", "interview", "rated", 4.0, "2026-12-14T09:00:00Z", "{}"),
        ],
    )
    conn.commit()
    progress = item_progress(conn)
    conn.close()
    assert set(progress) == {"quiz:entry:1", "exercise:trace:2", "exercise:locate:3"}
    assert progress["quiz:entry:1"] == ItemProgress(
        kind="quiz",
        status="correct",
        score=1.0,
        updated_at=datetime(2026, 12, 14, 10, 0, tzinfo=UTC),
    )
    assert progress["exercise:trace:2"].status == "incorrect"
    assert progress["exercise:locate:3"].score is None


def test_item_progress_empty_without_rows(tmp_path: Path) -> None:
    conn = open_index(tmp_path / "index.db")
    assert item_progress(conn) == {}
    conn.close()


def test_learning_response_item_progress_is_additive() -> None:
    """Responses built without the field still validate and serialize an empty map."""
    response = LearningResponse(
        repo_id="r-00000000",
        commit=None,
        level="beginner",
        stages=[],
        completed_items=0,
        total_items=0,
        ai_status="not_requested",
    )
    assert response.model_dump()["item_progress"] == {}
