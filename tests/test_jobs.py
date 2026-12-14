"""Terminal job state is committed atomically with the repository state, so a job event
stream that sees ``done``/``failed`` never precedes the repository update (frontend
API_REQUESTS.md, "Mock-to-backend integration")."""

from __future__ import annotations

import sqlite3
from pathlib import Path

import pytest
from helpers import git, init_git

from codeatlas.config import AppConfig
from codeatlas.indexing import jobs
from codeatlas.store import app_store


def _repo_and_run(conn: sqlite3.Connection, root: Path) -> int:
    app_store.create_repo(
        conn,
        repo_id="demo-00000000",
        name="demo",
        source_kind="local",
        source=str(root),
        local_path=str(root),
        branch=None,
    )
    run = app_store.create_run(conn, "demo-00000000", "full")
    app_store.update_run(conn, run.id, status="running")
    app_store.update_repo(conn, "demo-00000000", status="indexing")
    return run.id


def _traced(conn: sqlite3.Connection) -> list[str]:
    statements: list[str] = []
    conn.set_trace_callback(lambda sql: statements.append(sql.split()[0].upper()))
    return statements


def _single_transaction(statements: list[str]) -> bool:
    """Both UPDATEs run before one COMMIT, with no COMMIT between them."""
    updates = [i for i, s in enumerate(statements) if s == "UPDATE"]
    commits = [i for i, s in enumerate(statements) if s == "COMMIT"]
    return len(updates) == 2 and len(commits) == 1 and updates[0] < updates[1] < commits[0]


def test_finish_run_commits_run_and_repo_together(tmp_path: Path) -> None:
    conn = app_store.open_app(tmp_path / "app.db")
    run_id = _repo_and_run(conn, tmp_path)
    statements = _traced(conn)
    app_store.finish_run(
        conn,
        run_id,
        "demo-00000000",
        run={"status": "succeeded", "finished_at": app_store.now_iso()},
        repo={"status": "ready", "error": None},
        stats={"files": 1},
    )
    conn.set_trace_callback(None)
    assert _single_transaction(statements), statements
    run = app_store.get_run(conn, run_id)
    repo = app_store.get_repo(conn, "demo-00000000")
    assert run is not None
    assert run.status == "succeeded"
    assert repo is not None
    assert repo.status == "ready"
    assert app_store.active_run(conn, "demo-00000000") is None


def test_finish_run_rolls_back_both_on_error(tmp_path: Path) -> None:
    conn = app_store.open_app(tmp_path / "app.db")
    run_id = _repo_and_run(conn, tmp_path)
    with pytest.raises(sqlite3.IntegrityError):
        app_store.finish_run(
            conn,
            run_id,
            "demo-00000000",
            run={"status": "not-a-status"},  # violates the CHECK constraint
            repo={"status": "ready"},
        )
    run = app_store.get_run(conn, run_id)
    repo = app_store.get_repo(conn, "demo-00000000")
    assert run is not None
    assert run.status == "running"
    assert repo is not None
    assert repo.status == "indexing"


def test_failed_job_records_terminal_state_atomically(
    tmp_path: Path, monkeypatch: pytest.MonkeyPatch
) -> None:
    config = AppConfig(home=tmp_path / "home")
    conn = app_store.open_app(config.app_db)
    run_id = _repo_and_run(conn, tmp_path / "missing-source")
    conn.close()
    calls: list[tuple[dict[str, object], dict[str, object]]] = []
    real = app_store.finish_run

    def spy(*args: object, **kwargs: object) -> None:
        calls.append((kwargs["run"], kwargs["repo"]))  # type: ignore[arg-type]
        real(*args, **kwargs)  # type: ignore[arg-type]

    monkeypatch.setattr(app_store, "finish_run", spy)
    assert jobs.run_job(config, run_id) is None
    assert len(calls) == 1
    run_fields, repo_fields = calls[0]
    assert run_fields["status"] == "failed"
    assert repo_fields["status"] == "error"
    conn = app_store.open_app(config.app_db)
    repo = app_store.get_repo(conn, "demo-00000000")
    assert repo is not None
    assert repo.status == "error"
    assert repo.error


def test_local_git_repo_reports_checked_out_branch(tmp_path: Path) -> None:
    """Integration round 1: a local git repository shows its real current branch."""
    root = tmp_path / "src"
    root.mkdir()
    (root / "app.py").write_text("def main():\n    return 1\n", "utf-8")
    init_git(root)
    git(root, "checkout", "-q", "-b", "feature/ledger")
    config = AppConfig(home=tmp_path / "home")
    conn = app_store.open_app(config.app_db)
    run_id = _repo_and_run(conn, root)
    conn.close()
    assert jobs.run_job(config, run_id) is not None
    conn = app_store.open_app(config.app_db)
    repo = app_store.get_repo(conn, "demo-00000000")
    assert repo is not None
    assert repo.status == "ready"
    assert repo.default_branch == "feature/ledger"


def test_local_plain_directory_has_no_branch(tmp_path: Path) -> None:
    root = tmp_path / "src"
    root.mkdir()
    (root / "app.py").write_text("x = 1\n", "utf-8")
    config = AppConfig(home=tmp_path / "home")
    conn = app_store.open_app(config.app_db)
    run_id = _repo_and_run(conn, root)
    conn.close()
    assert jobs.run_job(config, run_id) is not None
    conn = app_store.open_app(config.app_db)
    repo = app_store.get_repo(conn, "demo-00000000")
    assert repo is not None
    assert repo.default_branch is None
