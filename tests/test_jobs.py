"""Terminal job state is committed atomically with the repository state, so a job event
stream that sees ``done``/``failed`` never precedes the repository update (frontend
API_REQUESTS.md, "Mock-to-backend integration")."""

from __future__ import annotations

import os
import queue
import sqlite3
import subprocess
import sys
import threading
from collections.abc import Iterator
from contextlib import ExitStack, contextmanager
from pathlib import Path
from typing import Any

import pytest
from helpers import git, init_git, read_until

from codeatlas.config import AppConfig
from codeatlas.indexing import jobs, locks, pipeline
from codeatlas.indexing.chunking import Chunk
from codeatlas.parsing import worker
from codeatlas.parsing.facts import FileFacts
from codeatlas.resolve.context import EdgeOut, FileRow, Lookup
from codeatlas.store import app_store, index_store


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


@pytest.mark.parametrize("phase", ["resolve", "parse", "chunk"])
def test_file_exception_leaves_rest_indexed(
    tmp_path: Path, monkeypatch: pytest.MonkeyPatch, phase: str
) -> None:
    root = tmp_path / "src"
    root.mkdir()
    (root / "a_broken.py").write_text("def broken():\n    return 1\n", "utf-8")
    (root / "z_good.py").write_text("def good():\n    return 2\n\ngood()\n", "utf-8")
    config = AppConfig(home=tmp_path / "home")
    conn = app_store.open_app(config.app_db)
    run_id = _repo_and_run(conn, root)
    repo_id = "demo-00000000"
    real_resolve, real_parse, real_chunk = (
        pipeline.resolve_file,
        worker.parse_source,
        pipeline.chunk_file,
    )

    def resolve(ctx: Lookup, row: FileRow) -> list[EdgeOut]:
        if row.path == "a_broken.py":
            raise RuntimeError("fixture failure")
        return real_resolve(ctx, row)

    def parse(job: worker.ParseJob, source: bytes) -> FileFacts:
        if job.path == "a_broken.py":
            raise RuntimeError("fixture failure")
        return real_parse(job, source)

    def chunk(path: str, text: str, facts: FileFacts | None) -> list[Chunk]:
        if path == "a_broken.py":
            raise RuntimeError("fixture failure")
        return real_chunk(path, text, facts)

    with monkeypatch.context() as patch:
        module, name, fake = {
            "resolve": (pipeline, "resolve_file", resolve),
            "parse": (worker, "parse_source", parse),
            "chunk": (pipeline, "chunk_file", chunk),
        }[phase]
        patch.setattr(module, name, fake)
        assert jobs.run_job(config, run_id) is not None
    run = app_store.get_run(conn, run_id)
    assert run is not None
    assert run.status == "succeeded"
    assert len(run.errors) == 1
    assert run.errors[0]["path"] == "a_broken.py"
    assert run.errors[0]["phase"] == phase
    assert "RuntimeError: fixture failure" in run.errors[0]["message"]
    db = index_store.open_index(config.index_db(repo_id), read_only=True)
    files = index_store.stored_files(db)
    broken, good = files["a_broken.py"], files["z_good.py"]
    assert broken.parse_status == "partial"
    assert broken.parse_error == f"{phase}: RuntimeError: fixture failure"
    assert good.parse_status == "ok"
    assert (
        db.execute("SELECT name FROM symbols WHERE file_id = ?", (good.id,)).fetchone()[0] == "good"
    )
    assert db.execute(
        "SELECT 1 FROM edges WHERE origin_file_id = ? AND type = 'calls'", (good.id,)
    ).fetchone()
    assert db.execute("SELECT 1 FROM chunks WHERE file_id = ?", (good.id,)).fetchone()
    assert bool(db.execute("SELECT 1 FROM chunks WHERE file_id = ?", (broken.id,)).fetchone()) == (
        phase != "chunk"
    )

    retry = app_store.create_run(conn, repo_id, "incremental")
    assert jobs.run_job(config, retry.id) is not None
    assert index_store.stored_files(db)["a_broken.py"].parse_status == "ok"
    assert (
        db.execute("SELECT name FROM symbols WHERE file_id = ?", (broken.id,)).fetchone()[0]
        == "broken"
    )
    assert db.execute("SELECT 1 FROM edges WHERE origin_file_id = ?", (broken.id,)).fetchone()
    assert db.execute("SELECT 1 FROM chunks WHERE file_id = ?", (broken.id,)).fetchone()
    db.close()
    conn.close()


def test_job_manager_runs_one_job_at_a_time(
    tmp_path: Path, monkeypatch: pytest.MonkeyPatch
) -> None:
    """A second import waits as ``queued`` until the first finishes (bounded memory)."""
    config = AppConfig(home=tmp_path / "home")
    conn = app_store.open_app(config.app_db)
    run_ids: list[int] = []
    for name in ("one", "two", "three"):
        root = tmp_path / name
        root.mkdir()
        (root / "m.py").write_text("def f():\n    return 1\n", "utf-8")
        repo = jobs.register_repo(conn, config, path=str(root))
        run_ids.append(app_store.create_run(conn, repo.id, "full").id)
    conn.close()
    real_run_job = jobs.run_job
    lock = threading.Lock()
    active = peak = 0
    others: dict[int, list[str]] = {}

    def tracked(cfg: AppConfig, run_id: int, **kwargs: Any) -> pipeline.IndexReport | None:
        nonlocal active, peak
        with lock:
            active += 1
            peak = max(peak, active)
        try:
            db = app_store.open_app(cfg.app_db)
            statuses = [app_store.get_run(db, r) for r in run_ids if r != run_id]
            others[run_id] = [r.status for r in statuses if r is not None]
            db.close()
            return real_run_job(cfg, run_id, **kwargs)
        finally:
            with lock:
                active -= 1

    monkeypatch.setattr(jobs, "run_job", tracked)
    manager = jobs.JobManager(config)
    for run_id in run_ids:
        manager.submit(run_id)
    assert manager.join(timeout=60)
    manager.stop()
    assert peak == 1
    assert others == {
        run_ids[0]: ["queued", "queued"],
        run_ids[1]: ["succeeded", "queued"],
        run_ids[2]: ["succeeded", "succeeded"],
    }


def test_two_workers_of_one_home_never_index_at_the_same_time(
    tmp_path: Path, monkeypatch: pytest.MonkeyPatch
) -> None:
    """Two independent job managers (as in two processes) share a home. The indexing work
    signals when it starts and ends only when told to, so without the shared lock both would
    be inside it at once."""
    config = AppConfig(home=tmp_path / "home")
    conn = app_store.open_app(config.app_db)
    run_ids: list[int] = []
    for name in ("one", "two"):
        root = tmp_path / name
        root.mkdir()
        (root / "m.py").write_text("def f():\n    return 1\n", "utf-8")
        repo = jobs.register_repo(conn, config, path=str(root))
        run_ids.append(jobs.queue_run(conn, config, repo.id, "full").id)

    def statuses() -> list[str]:
        runs = [app_store.get_run(conn, r) for r in run_ids]
        return [r.status for r in runs if r is not None]

    entered: queue.Queue[str] = queue.Queue()
    release = {"one": threading.Event(), "two": threading.Event()}
    waiting = threading.Event()
    real_index, real_run_job = jobs.index_repository, jobs.run_job

    def index(conn: Any, root: Path, *args: Any, **kwargs: Any) -> pipeline.IndexReport:
        entered.put(root.name)
        assert release[root.name].wait(timeout=30)
        return real_index(conn, root, *args, **kwargs)

    def run_job(cfg: AppConfig, run_id: int) -> pipeline.IndexReport | None:
        return real_run_job(cfg, run_id, on_wait=waiting.set)

    monkeypatch.setattr(jobs, "index_repository", index)
    monkeypatch.setattr(jobs, "run_job", run_job)
    managers = [jobs.JobManager(config), jobs.JobManager(config)]
    try:
        managers[0].submit(run_ids[0])
        assert entered.get(timeout=30) == "one"
        managers[1].submit(run_ids[1])
        with pytest.raises(queue.Empty):
            entered.get(timeout=5 * locks.POLL_S)
        assert waiting.is_set()  # the second worker did try
        assert statuses() == ["running", "queued"]
        release["one"].set()
        assert entered.get(timeout=30) == "two"
        assert statuses() == ["succeeded", "running"]
        release["two"].set()
        assert all(m.join(timeout=30) for m in managers)
        assert statuses() == ["succeeded", "succeeded"]
    finally:
        for event in release.values():
            event.set()
        for manager in managers:
            manager.stop()
        conn.close()


@contextmanager
def _cli_import(home: Path, source: Path) -> Iterator[subprocess.Popen[bytes]]:
    """``codeatlas import`` in its own process, which is gone when the block ends."""
    env = os.environ | {"CODEATLAS_HOME": str(home), "CODEATLAS_EMBEDDINGS": "off"}
    proc = subprocess.Popen(
        [sys.executable, "-m", "codeatlas", "import", str(source)],
        env=env,
        stdout=subprocess.DEVNULL,
        stderr=subprocess.PIPE,
        bufsize=0,
    )
    try:
        yield proc
    finally:
        if proc.poll() is None:
            proc.kill()
        proc.communicate(timeout=30)


WAITING = "waiting for another CodeAtlas indexing job"


@pytest.fixture
def small_repo(tmp_path: Path) -> Path:
    root = tmp_path / "small"
    root.mkdir()
    (root / "m.py").write_text("def f():\n    return 1\n", "utf-8")
    return root


def test_cli_import_waits_for_the_server_job(tmp_path: Path, small_repo: Path) -> None:
    """B3: a CLI import in another process queues behind a running job, and a server that
    starts meanwhile does not mistake it for an interrupted one."""
    config = AppConfig(home=tmp_path / "home")
    conn = app_store.open_app(config.app_db)
    with ExitStack() as job:
        job.enter_context(locks.index_slot(config.home))  # a job of this process is running
        with _cli_import(config.home, small_repo) as proc:
            read_until(proc.stderr, WAITING)
            (repo,) = app_store.list_repos(conn)
            run = app_store.active_run(conn, repo.id)
            assert run is not None
            assert run.status == "queued"
            assert jobs.fail_interrupted_runs(conn, config) == 0
            with pytest.raises(app_store.JobActiveError):
                jobs.queue_run(conn, config, repo.id, "full")
            job.close()  # it ends, and the import goes on by itself
            _, err = proc.communicate(timeout=60)
            assert proc.returncode == 0, err
    finished = app_store.get_run(conn, run.id)
    assert finished is not None
    assert finished.status == "succeeded"
    assert not locks.run_is_claimed(config.home, run.id)


def test_killed_cli_import_is_recovered_without_a_restart(tmp_path: Path, small_repo: Path) -> None:
    config = AppConfig(home=tmp_path / "home")
    conn = app_store.open_app(config.app_db)
    with locks.index_slot(config.home), _cli_import(config.home, small_repo) as proc:
        read_until(proc.stderr, WAITING)
        proc.kill()
    (repo,) = app_store.list_repos(conn)
    stale = app_store.active_run(conn, repo.id)
    assert stale is not None
    run = jobs.queue_run(conn, config, repo.id, "full")  # not "already queued or running"
    assert jobs.run_job(config, run.id) is not None
    failed = app_store.get_run(conn, stale.id)
    assert failed is not None
    assert failed.status == "failed"
    assert "Interrupted" in (failed.error or "")


def test_ctrl_c_records_the_run_as_failed(
    tmp_path: Path, small_repo: Path, monkeypatch: pytest.MonkeyPatch
) -> None:
    config = AppConfig(home=tmp_path / "home")
    conn = app_store.open_app(config.app_db)
    repo = jobs.register_repo(conn, config, path=str(small_repo))
    run = jobs.queue_run(conn, config, repo.id, "full")

    def interrupt(*args: object, **kwargs: object) -> None:
        raise KeyboardInterrupt

    monkeypatch.setattr(jobs, "index_repository", interrupt)
    with pytest.raises(KeyboardInterrupt):
        jobs.run_job(config, run.id)
    row = app_store.get_run(conn, run.id)
    assert row is not None
    assert row.status == "failed"


def test_default_parse_workers_are_capped(monkeypatch: pytest.MonkeyPatch) -> None:
    monkeypatch.setattr(worker.os, "cpu_count", lambda: 22)
    assert worker.default_workers(0) == worker.MAX_DEFAULT_WORKERS == 6
    assert worker.default_workers(10) == 10  # an explicit setting wins
    monkeypatch.setattr(worker.os, "cpu_count", lambda: 4)
    assert worker.default_workers(0) == 3
    monkeypatch.setattr(worker.os, "cpu_count", lambda: None)
    assert worker.default_workers(0) == 1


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
