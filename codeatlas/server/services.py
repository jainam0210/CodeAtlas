"""Per-app services shared by the routers: configuration, job manager, DB access."""

from __future__ import annotations

import sqlite3
from collections.abc import Iterator
from contextlib import contextmanager
from dataclasses import dataclass
from datetime import datetime
from pathlib import Path

from fastapi import Request

from codeatlas.config import AppConfig
from codeatlas.graph.model import GRAPHS, RepoGraph
from codeatlas.indexing.jobs import JobManager, job_phases
from codeatlas.ingest.safety import UnsafePathError, validate_relpath
from codeatlas.search.service import SearchEnv
from codeatlas.server.models.repos import FileError, Job, JobProgress, RepoSummary
from codeatlas.server.problems import ProblemError
from codeatlas.store import app_store
from codeatlas.store.index_store import get_meta, open_index


@dataclass
class Services:
    config: AppConfig
    jobs: JobManager


def services(request: Request) -> Services:
    svc: Services = request.app.state.services
    return svc


@contextmanager
def app_db(request: Request) -> Iterator[sqlite3.Connection]:
    conn = app_store.open_app(services(request).config.app_db)
    try:
        yield conn
    finally:
        conn.close()


def require_repo(conn: sqlite3.Connection, repo_id: str) -> app_store.RepoRow:
    repo = app_store.get_repo(conn, repo_id)
    if repo is None:
        raise ProblemError(404, f"Repository {repo_id!r} was not found.", slug="repo-not-found")
    return repo


@contextmanager
def index_db(
    request: Request, repo_id: str
) -> Iterator[tuple[app_store.RepoRow, sqlite3.Connection, Path]]:
    """The repository row plus a connection to its index (created empty if missing)."""
    with app_db(request) as app:
        repo = require_repo(app, repo_id)
    path = services(request).config.index_db(repo.id)
    conn = open_index(path)
    try:
        yield repo, conn, path
    finally:
        conn.close()


@contextmanager
def search_env(request: Request, repo_id: str) -> Iterator[SearchEnv]:
    """Repository, index connection and current settings: what search and AI calls need."""
    svc = services(request)
    with app_db(request) as app:
        repo = require_repo(app, repo_id)
        settings = app_store.get_settings(app, svc.config)
    path = svc.config.index_db(repo.id)
    conn = open_index(path)
    try:
        yield SearchEnv(conn, path, repo, svc.config, settings)
    finally:
        conn.close()


def open_search_env(request: Request, repo_id: str) -> SearchEnv:
    """Like :func:`search_env` for streaming responses; the caller closes ``env.conn``."""
    svc = services(request)
    with app_db(request) as app:
        repo = require_repo(app, repo_id)
        settings = app_store.get_settings(app, svc.config)
    path = svc.config.index_db(repo.id)
    return SearchEnv(open_index(path), path, repo, svc.config, settings)


def graph_for(path: Path) -> RepoGraph:
    return GRAPHS.get(path)


def check_relpath(path: str) -> str:
    try:
        return validate_relpath(path)
    except UnsafePathError as exc:
        raise ProblemError(
            400, "The path is not a valid repository-relative path.", slug="invalid-path"
        ) from exc


def require_node(graph: RepoGraph, node_id: str, kinds: tuple[str, ...]) -> str:
    node = graph.nodes.get(node_id)
    if node is None or node.kind not in kinds:
        raise ProblemError(
            404, f"Node {node_id!r} was not found in the index.", slug="node-not-found"
        )
    return node_id


def commit_of(conn: sqlite3.Connection) -> str | None:
    return get_meta(conn, "indexed_commit") or None


def _dt(value: str | None) -> datetime | None:
    return datetime.fromisoformat(value.replace("Z", "+00:00")) if value else None


def repo_summary(repo: app_store.RepoRow) -> RepoSummary:
    return RepoSummary(
        id=repo.id,
        name=repo.name,
        source_kind=repo.source_kind,  # type: ignore[arg-type]
        source=repo.source,
        branch=repo.branch,
        default_branch=repo.default_branch,
        head_commit=repo.head_commit,
        status=repo.status,  # type: ignore[arg-type]
        error=repo.error,
        created_at=_dt(repo.created_at),  # type: ignore[arg-type]
        updated_at=_dt(repo.updated_at),  # type: ignore[arg-type]
    )


def job_model(run: app_store.RunRow, repo: app_store.RepoRow | None) -> Job:
    progress = run.progress or {}
    return Job(
        id=run.id,
        repo_id=run.repo_id,
        kind=run.kind,  # type: ignore[arg-type]
        status=run.status,  # type: ignore[arg-type]
        phase=run.phase,  # type: ignore[arg-type]
        phases=job_phases(repo.source_kind if repo else "local"),  # type: ignore[arg-type]
        progress=JobProgress(
            phase=progress.get("phase"),
            done=int(progress.get("done") or 0),
            total=progress.get("total"),
        ),
        errors=[
            FileError(path=e.get("path", ""), phase=e["phase"], message=e.get("message", ""))
            for e in run.errors
        ],
        started_at=_dt(run.started_at),  # type: ignore[arg-type]
        finished_at=_dt(run.finished_at),
        commit=run.commit,
        files_added=run.files_added,
        files_modified=run.files_modified,
        files_deleted=run.files_deleted,
        files_renamed=run.files_renamed,
        duration_ms=run.duration_ms,
        peak_rss_mb=run.peak_rss_mb,
        peak_process_tree_rss_mb=run.peak_process_tree_rss_mb,
        error=run.error,
    )
