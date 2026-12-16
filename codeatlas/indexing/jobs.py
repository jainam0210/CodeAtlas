"""Indexing jobs (SPEC §9.3): one ``index_runs`` row per job.

Jobs run on a single background worker thread (one at a time, in submission order), and a
lock shared by every process using the same home (``indexing/locks.py``) extends that to
CLI runs, so two jobs never write the same index or double memory use. Progress, phase
and per-file errors are written to the run row; the SSE endpoint polls that row. The CLI
runs the same :func:`run_job` in the foreground.
"""

from __future__ import annotations

import logging
import os
import queue
import resource
import sqlite3
import sys
import threading
import time
from collections.abc import Callable
from contextlib import suppress
from pathlib import Path
from typing import Any, Self

from codeatlas.config import AppConfig
from codeatlas.gitinfo import repo as gitrepo
from codeatlas.gitinfo.runner import GitError
from codeatlas.graph.model import GRAPHS
from codeatlas.indexing import locks
from codeatlas.indexing.pipeline import PHASES, IndexReport, index_repository
from codeatlas.ingest.safety import RootChangedError, RootReader
from codeatlas.ingest.sources import (
    make_repo_id,
    parse_url,
    redact_credentials,
    resolve_local_path,
    validate_branch,
)
from codeatlas.search.semantic import embedder_factory
from codeatlas.store import app_store
from codeatlas.store.app_store import RunRow
from codeatlas.store.index_store import open_index

log = logging.getLogger(__name__)
PROGRESS_INTERVAL_S = 0.25
RSS_INTERVAL_S = 0.2

type ProgressHook = Callable[[str, int, int], None]


def job_phases(source_kind: str) -> list[str]:
    """URL repositories start with ``clone`` (clone, or fetch + fast-forward on refresh)."""
    return ["clone", *PHASES] if source_kind == "url" else list(PHASES)


def _tree_rss() -> tuple[int, int]:
    """Resident bytes of this process, and with everything it started. Linux only
    (``OSError`` elsewhere)."""

    def resident(pid: str) -> int:
        pages = Path(f"/proc/{pid}/statm").read_text().split()[1]
        return int(pages) * os.sysconf("SC_PAGE_SIZE")

    def children(pid: str) -> list[str]:
        return [
            child
            for task in Path(f"/proc/{pid}/task").iterdir()
            for child in (task / "children").read_text().split()
        ]

    main = total = resident("self")
    waiting = children("self")
    while waiting:
        pid = waiting.pop()
        with suppress(OSError, IndexError):  # it ended meanwhile
            total += resident(pid)
            waiting += children(pid)
    return main, total


class RssSampler:
    """Peak resident memory during one job, sampled every :data:`RSS_INTERVAL_S`.

    ``main_mb`` is this process alone, including whatever else it does meanwhile (in the
    server: the graphs and vectors it has cached). ``total_mb`` adds the parse workers and git
    processes. The kernel's own peak (``ru_maxrss``) covers the life of the process, so a
    small job would inherit the peak of a large one before it; it is only used where
    ``/proc`` does not exist (macOS), without the helper processes.
    """

    def __init__(self) -> None:
        self.main_mb = 0.0
        self.total_mb = 0.0
        self.has_tree_sample = False
        self._stop = threading.Event()
        self._thread = threading.Thread(target=self._run, name="codeatlas-rss", daemon=True)

    def _sample(self) -> None:
        try:
            main, total = _tree_rss()
        except OSError:
            unit = 1 if sys.platform == "darwin" else 1024
            main = resource.getrusage(resource.RUSAGE_SELF).ru_maxrss * unit
            total = 0
        else:
            self.has_tree_sample = True
        self.main_mb = max(self.main_mb, round(main / 2**20, 1))
        self.total_mb = max(self.total_mb, round(total / 2**20, 1))

    def _run(self) -> None:
        while not self._stop.wait(RSS_INTERVAL_S):
            self._sample()

    def __enter__(self) -> Self:
        self._sample()
        self._thread.start()
        return self

    def __exit__(self, *_: object) -> None:
        self._stop.set()
        self._thread.join()

    def peak(self) -> float:
        self._sample()
        return self.main_mb

    @property
    def tree_peak(self) -> float | None:
        return self.total_mb if self.has_tree_sample else None


def repo_stats(conn: sqlite3.Connection) -> dict[str, Any]:
    def one(sql: str) -> int:
        return int(conn.execute(sql).fetchone()[0] or 0)

    languages = [
        {"language": r[0], "tier": r[1], "files": r[2], "loc": r[3] or 0, "bytes": r[4] or 0}
        for r in conn.execute(
            "SELECT language, tier, COUNT(*), SUM(loc), SUM(size) FROM files "
            "WHERE language IS NOT NULL AND parse_status != 'skipped' "
            "GROUP BY language, tier ORDER BY SUM(loc) DESC, language"
        )
    ]
    return {
        "files": one("SELECT COUNT(*) FROM files WHERE parse_status != 'skipped'"),
        "files_skipped": one("SELECT COUNT(*) FROM files WHERE parse_status = 'skipped'"),
        "loc": one("SELECT SUM(loc) FROM files WHERE parse_status != 'skipped'"),
        "bytes": one("SELECT SUM(size) FROM files WHERE parse_status != 'skipped'"),
        "symbols": one("SELECT COUNT(*) FROM symbols"),
        "edges": one("SELECT COUNT(*) FROM edges"),
        "edges_unresolved": one("SELECT COUNT(*) FROM edges WHERE confidence = 'unresolved'"),
        "endpoints": one("SELECT COUNT(*) FROM endpoints"),
        "chunks": one("SELECT COUNT(*) FROM chunks"),
        # Only vectors of the model that searches use count.
        "embedded_chunks": one(
            "SELECT COUNT(*) FROM chunks c WHERE EXISTS "
            "(SELECT 1 FROM embeddings e WHERE e.content_hash = c.content_hash AND e.model = "
            "(SELECT value FROM meta WHERE key = 'embedding_model'))"
        ),
        "commits": one("SELECT COUNT(*) FROM git_commits"),
        "languages": languages,
    }


def register_repo(
    conn: sqlite3.Connection,
    config: AppConfig,
    *,
    url: str | None = None,
    path: str | None = None,
    branch: str | None = None,
) -> app_store.RepoRow:
    """Validate a source (SPEC §5.1) and create its repo row.

    Raises :class:`~codeatlas.ingest.sources.SourceRejectedError` for an invalid or
    unsupported source and :class:`~codeatlas.store.app_store.DuplicateRepoError` when the
    same source (and branch) is already imported. Nothing is cloned or read here.
    """
    if (url is None) == (path is None):
        raise ValueError("exactly one of url or path is required")
    if url is not None:
        allowlist = app_store.get_settings(conn, config)["imports"]["host_allowlist"]
        src = parse_url(url, allowlist)
        chosen = validate_branch(branch) if branch else src.branch
        repo_id = make_repo_id(src.name, src.url, chosen)
        return app_store.create_repo(
            conn,
            repo_id=repo_id,
            name=src.name,
            source_kind="url",
            source=src.url,
            local_path=str(config.src_dir(repo_id)),
            branch=chosen,
        )
    assert path is not None  # noqa: S101 - checked above
    real = resolve_local_path(path)
    name = real.name or "repo"
    return app_store.create_repo(
        conn,
        repo_id=make_repo_id(name, str(real), None),
        name=name,
        source_kind="local",
        source=str(real),
        local_path=str(real),
        branch=None,
    )


def queue_run(conn: sqlite3.Connection, config: AppConfig, repo_id: str, kind: str) -> RunRow:
    """Create a run owned by this process, which must then pass it to :func:`run_job`.

    Raises :class:`~codeatlas.store.app_store.JobActiveError` if one is already active.
    """
    fail_interrupted_runs(conn, config)
    claimed: list[int] = []

    def claim(run_id: int) -> None:
        locks.claim_run(config.home, run_id)
        claimed.append(run_id)

    try:
        return app_store.create_run(conn, repo_id, kind, claim=claim)
    except BaseException:
        for run_id in claimed:
            locks.release_run(config.home, run_id)
        raise


def fail_interrupted_runs(conn: sqlite3.Connection, config: AppConfig) -> int:
    """Fail runs left behind by processes that no longer exist."""
    return app_store.fail_interrupted_runs(
        conn, lambda run_id: locks.run_is_claimed(config.home, run_id)
    )


def run_job(
    config: AppConfig,
    run_id: int,
    *,
    echo: ProgressHook | None = None,
    on_wait: Callable[[], None] | None = None,
) -> IndexReport | None:
    """Execute one queued run to completion. Failures are recorded, not raised, also those
    that happen before or after the indexing itself (a locked database, for example).

    Waits (the run stays ``queued``) while another process runs a job for the same home;
    ``on_wait`` is called once when that happens.
    """
    try:
        with locks.index_slot(config.home, on_wait):
            return _run_job(config, run_id, echo=echo)
    except Exception as exc:
        log.exception("index run %s could not be run", run_id)
        _record_failure(config, run_id, exc)
        return None
    finally:
        locks.release_run(config.home, run_id)


def _record_failure(config: AppConfig, run_id: int, exc: Exception) -> None:
    """Best effort. If the database still cannot be written, the run is failed as interrupted
    by the next job or start: its claim is released in any case."""
    try:
        app = app_store.open_app(config.app_db)
        try:
            run = app_store.get_run(app, run_id)
            if run is not None and run.status in ("queued", "running"):
                message = f"The job could not be run ({type(exc).__name__})."
                _fail(app, run_id, run.repo_id, message, None, usable=False, peak_mb=None)
        finally:
            app.close()
    except Exception as again:
        log.warning("could not record the failure of run %s: %s", run_id, type(again).__name__)


def _approved_root(repo: app_store.RepoRow) -> Path:
    """The directory to index. A local path was resolved when it was imported, so a symlink
    in it now means that it leads somewhere else: reading that would extend the import, and
    the consent given for it, to a directory nobody approved."""
    root = Path(repo.local_path)
    if repo.source_kind == "url":
        return root.resolve()  # CodeAtlas's own clone, wherever its home directory is
    try:
        with RootReader(root):
            return root
    except RootChangedError:
        raise
    except OSError as exc:
        raise FileNotFoundError("The local directory no longer exists or is not readable.") from exc


def _run_job(
    config: AppConfig, run_id: int, *, echo: ProgressHook | None = None
) -> IndexReport | None:
    with RssSampler() as memory:
        report = _run_sampled(config, run_id, memory, echo=echo)
    log.info(
        "index run %s: peak memory %.0f MB, with helper processes %.0f MB",
        run_id, memory.main_mb, memory.total_mb,
    )  # fmt: skip
    return report


def _run_sampled(
    config: AppConfig, run_id: int, memory: RssSampler, *, echo: ProgressHook | None
) -> IndexReport | None:
    app = app_store.open_app(config.app_db)
    try:
        run = app_store.get_run(app, run_id)
        if run is None:
            return None
        repo = app_store.get_repo(app, run.repo_id)
        if repo is None:
            app_store.update_run(
                app,
                run_id,
                status="failed",
                finished_at=app_store.now_iso(),
                error="Repository was deleted.",
            )
            return None
        started = time.perf_counter()
        app_store.update_run(app, run_id, status="running")
        app_store.update_repo(app, repo.id, status="indexing", error=None)
        settings = app_store.get_settings(app, config)
        limits = settings["limits"]
        cfg = config.model_copy(
            update={
                "max_file_size_bytes": limits["max_file_size_bytes"],
                "max_files": limits["max_files"],
                "max_total_text_bytes": limits["max_total_text_bytes"],
                "clone_max_pack_bytes": limits["clone_max_pack_bytes"],
                "git_max_commits": settings["git"]["max_commits"],
            }
        )
        last_write = 0.0
        usable = False  # the structural index of this run is committed and published

        def progress(phase: str, done: int, total: int) -> None:
            nonlocal last_write
            now = time.monotonic()
            if echo is not None:
                echo(phase, done, total)
            if now - last_write < PROGRESS_INTERVAL_S and done not in (0, total):
                return
            last_write = now
            app_store.update_run(
                app,
                run_id,
                phase=phase,
                progress={"phase": phase, "done": done, "total": total if total else None},
            )

        try:
            root = _approved_root(repo)
            if repo.source_kind == "url":
                progress("clone", 0, 1)
                if not (root / ".git").exists():
                    gitrepo.clone(
                        repo.source,
                        root,
                        branch=repo.branch,
                        timeout=cfg.clone_timeout_s,
                        max_pack_bytes=cfg.clone_max_pack_bytes,
                    )
                    app_store.update_repo(app, repo.id, default_branch=gitrepo.default_branch(root))
                elif run.kind == "incremental":
                    gitrepo.fetch_and_fast_forward(
                        root,
                        branch=repo.branch,
                        timeout=cfg.clone_timeout_s,
                        max_pack_bytes=cfg.clone_max_pack_bytes,
                    )
                progress("clone", 1, 1)
            db = config.index_db(repo.id)
            conn = open_index(db)

            def stats_for(report: IndexReport) -> dict[str, Any]:
                stats = repo_stats(conn)
                stats["git"] = report.git_available
                stats["git_reason"] = report.git_reason
                return stats

            def ready_fields(report: IndexReport) -> dict[str, Any]:
                return {
                    "status": "ready",
                    "error": None,
                    "head_commit": report.commit,
                    # A local directory is read in place: report the branch that is checked
                    # out there. URL imports keep the remote default recorded at clone time.
                    **({"default_branch": report.branch} if repo.source_kind == "local" else {}),
                }

            def publish_structure(report: IndexReport) -> None:
                """Open the repository for use while its embeddings are still computed."""
                nonlocal usable
                usable = True
                GRAPHS.invalidate(db)
                app_store.update_repo(app, repo.id, stats=stats_for(report), **ready_fields(report))

            try:
                report = index_repository(
                    conn,
                    root,
                    cfg,
                    full=run.kind == "full",
                    progress=progress,
                    run_id=run_id,
                    embedder=embedder_factory(config, settings, repo),
                    on_structure_ready=publish_structure,
                )
                stats = stats_for(report)
            finally:
                conn.close()
            GRAPHS.invalidate(db)
            app_store.finish_run(
                app,
                run_id,
                repo.id,
                run={
                    "status": "succeeded",
                    "finished_at": app_store.now_iso(),
                    "commit": report.commit,
                    "files_added": report.added,
                    "files_modified": report.modified,
                    "files_deleted": report.deleted,
                    "files_renamed": report.renamed,
                    "duration_ms": int((time.perf_counter() - started) * 1000),
                    "peak_rss_mb": memory.peak(),
                    "peak_process_tree_rss_mb": memory.tree_peak,
                },
                repo=ready_fields(report),
                errors=[e for e in report.errors if e.get("phase")][:1000],
                progress={"phase": "embed", "done": 1, "total": 1},
                stats=stats,
            )
            return report
        except (GitError, OSError, sqlite3.DatabaseError, ValueError) as exc:
            message = redact_credentials(str(exc)) or type(exc).__name__
            log.warning("index run %s failed: %s", run_id, message)
            _fail(
                app,
                run_id,
                repo.id,
                message,
                started,
                usable=usable,
                peak_mb=memory.peak(),
                tree_peak_mb=memory.tree_peak,
            )
        except Exception as exc:
            log.exception("index run %s crashed", run_id)
            message = f"Unexpected error: {type(exc).__name__}"
            _fail(
                app,
                run_id,
                repo.id,
                message,
                started,
                usable=usable,
                peak_mb=memory.peak(),
                tree_peak_mb=memory.tree_peak,
            )
        except BaseException:  # Ctrl+C in the CLI: record it, then stop
            message = "Interrupted before the job finished."
            _fail(
                app,
                run_id,
                repo.id,
                message,
                started,
                usable=usable,
                peak_mb=memory.peak(),
                tree_peak_mb=memory.tree_peak,
            )
            raise
        return None
    finally:
        app.close()


def _fail(
    app: sqlite3.Connection,
    run_id: int,
    repo_id: str,
    message: str,
    started: float | None,
    *,
    usable: bool,
    peak_mb: float | None,
    tree_peak_mb: float | None = None,
) -> None:
    """Record a failed run. A repository whose structure was already published stays
    ``ready``: only its embeddings are incomplete."""
    app_store.finish_run(
        app,
        run_id,
        repo_id,
        run={
            "status": "failed",
            "finished_at": app_store.now_iso(),
            "error": message,
            "duration_ms": None if started is None else int((time.perf_counter() - started) * 1000),
            "peak_rss_mb": peak_mb,
            "peak_process_tree_rss_mb": tree_peak_mb,
        },
        repo={} if usable else {"status": "error", "error": message},
    )


class JobManager:
    """A FIFO of run ids executed on one daemon thread."""

    def __init__(self, config: AppConfig) -> None:
        self.config = config
        self._queue: queue.Queue[int | None] = queue.Queue()
        self._thread: threading.Thread | None = None
        self._lock = threading.Lock()

    def submit(self, run_id: int) -> None:
        with self._lock:
            if self._thread is None or not self._thread.is_alive():
                self._thread = threading.Thread(
                    target=self._loop, name="codeatlas-jobs", daemon=True
                )
                self._thread.start()
        self._queue.put(run_id)

    def _loop(self) -> None:
        while True:
            run_id = self._queue.get()
            if run_id is None:
                return
            try:
                run_job(self.config, run_id)
            except Exception:  # one job must never take the queue down with it
                log.exception("index run %s crashed outside its handler", run_id)
            finally:
                self._queue.task_done()

    def join(self, timeout: float | None = None) -> bool:
        """Wait until queued jobs finish (tests). Returns False on timeout."""
        deadline = None if timeout is None else time.monotonic() + timeout
        while self._queue.unfinished_tasks:
            if deadline is not None and time.monotonic() > deadline:
                return False
            time.sleep(0.02)
        return True

    def stop(self) -> None:
        with self._lock:
            if self._thread is not None and self._thread.is_alive():
                self._queue.put(None)
