"""Repositories and indexing jobs (SPEC §5.1, §9.3)."""

from __future__ import annotations

import asyncio
import json
import os
import shutil
import uuid
from collections.abc import AsyncIterator
from pathlib import Path as FilePath
from typing import Annotated, Any

from fastapi import Path, Request, Response, status
from fastapi.responses import StreamingResponse

from codeatlas.ai.consent import consent_granted, consent_status
from codeatlas.graph.model import GRAPHS
from codeatlas.indexing.jobs import fail_interrupted_runs, queue_run, register_repo
from codeatlas.ingest.sources import Route, SourceRejectedError
from codeatlas.search.semantic import SemanticStatus, semantic_status
from codeatlas.search.vectors import VECTORS
from codeatlas.server.models.common import Problem
from codeatlas.server.models.events import JobEvent
from codeatlas.server.models.repos import (
    CodespaceRoute,
    CreateRepoRequest,
    CreateRepoResponse,
    ImportProblem,
    IndexRunSummary,
    Job,
    RefreshResponse,
    RepoCapabilities,
    RepoDetail,
    RepoStats,
    RepoSummary,
)
from codeatlas.server.problems import ProblemError, problem_responses
from codeatlas.server.routers.params import REPO_PROBLEMS, SSE_OPENAPI, RepoIdPath, api_router
from codeatlas.server.services import (
    app_db,
    job_model,
    repo_summary,
    require_repo,
    services,
)
from codeatlas.store import app_store
from codeatlas.store.index_store import get_meta, open_index

SSE_POLL_S = 0.25

router = api_router("repos")


@router.post(
    "/repos",
    status_code=status.HTTP_202_ACCEPTED,
    responses={
        409: {"model": ImportProblem, "description": "Already imported; carries repo_id"},
        422: {"model": ImportProblem, "description": "Invalid or rejected source"},
    },
    summary="Import a repository from an https URL or a local path and start a full index",
    description=(
        "422 problems for Codespace URLs carry a `routes` member listing the supported "
        "alternatives (SPEC D6). 409 problems carry the existing `repo_id`."
    ),
)
def create_repo(body: CreateRepoRequest, request: Request) -> CreateRepoResponse:
    svc = services(request)
    with app_db(request) as conn:
        try:
            repo = register_repo(conn, svc.config, url=body.url, path=body.path, branch=body.branch)
        except SourceRejectedError as exc:
            raise _import_problem(422, exc.detail, exc.slug, routes=exc.routes) from exc
        except app_store.DuplicateRepoError as exc:
            raise _import_problem(
                409, "This repository is already imported.", "duplicate-repo", repo_id=exc.repo_id
            ) from exc
        run = queue_run(conn, svc.config, repo.id, "full")
    svc.jobs.submit(run.id)
    return CreateRepoResponse(repo=repo_summary(repo), job=job_model(run, repo))


def _import_problem(
    status_code: int,
    detail: str,
    slug: str,
    *,
    routes: list[Route] | None = None,
    repo_id: str | None = None,
) -> ProblemError:
    extensions: dict[str, Any] = {}
    if routes:
        extensions["routes"] = [
            CodespaceRoute(title=r.title, description=r.description, example=r.example).model_dump()
            for r in routes
        ]
    if repo_id is not None:
        extensions["repo_id"] = repo_id
    return ProblemError(status_code, detail, slug=slug, **extensions)


@router.get("/repos", summary="List imported repositories")
def list_repos(request: Request) -> list[RepoSummary]:
    with app_db(request) as conn:
        return [repo_summary(r) for r in app_store.list_repos(conn)]


@router.get("/repos/{repo_id}", responses=REPO_PROBLEMS, summary="Repository details and stats")
def get_repo(repo_id: RepoIdPath, request: Request) -> RepoDetail:
    with app_db(request) as conn:
        repo = require_repo(conn, repo_id)
        last = app_store.last_run(conn, repo.id)
        active = app_store.active_run(conn, repo.id)
        settings = app_store.get_settings(conn, services(request).config)
    stats = repo.stats or {}
    has_stats = "files" in stats
    semantic, git_last_commit = _index_capabilities(request, repo)
    git_ok = bool(stats.get("git"))
    summary = repo_summary(repo)
    return RepoDetail(
        **summary.model_dump(),
        local_path=repo.local_path,
        ai_consent=consent_granted(repo, settings),
        ai_consent_status=consent_status(repo, settings),
        stats=RepoStats.model_validate(
            {k: v for k, v in stats.items() if k in RepoStats.model_fields}
        )
        if has_stats
        else None,
        capabilities=RepoCapabilities(
            git=git_ok,
            # With git available: why the stored history is out of date.
            git_reason=stats.get("git_reason")
            or (None if git_ok else "The repository has not been indexed yet."),
            git_last_commit=git_last_commit if git_ok else None,
            semantic_search=semantic.available,
            semantic_reason=semantic.reason,
        ),
        last_run=None if last is None else _run_summary(last),
        active_job_id=active.id if active else None,
    )


def _index_capabilities(
    request: Request, repo: app_store.RepoRow
) -> tuple[SemanticStatus, str | None]:
    db = services(request).config.index_db(repo.id)
    if not db.exists():
        return SemanticStatus(False, None, "The repository has not been indexed yet."), None
    conn = open_index(db, read_only=True)
    try:
        return semantic_status(conn), get_meta(conn, "git_last_commit") or None
    finally:
        conn.close()


def _run_summary(run: app_store.RunRow) -> IndexRunSummary:
    job = job_model(run, None)
    return IndexRunSummary(
        id=job.id,
        kind=job.kind,
        status=job.status,
        started_at=job.started_at,
        finished_at=job.finished_at,
        commit=job.commit,
        files_added=job.files_added,
        files_modified=job.files_modified,
        files_deleted=job.files_deleted,
        files_renamed=job.files_renamed,
        duration_ms=job.duration_ms,
        peak_rss_mb=job.peak_rss_mb,
        peak_process_tree_rss_mb=job.peak_process_tree_rss_mb,
        error=job.error,
    )


@router.delete(
    "/repos/{repo_id}",
    status_code=status.HTTP_204_NO_CONTENT,
    responses={**REPO_PROBLEMS, **problem_responses(409)},
    summary="Delete CodeAtlas data for a repository (never a local source directory)",
)
def delete_repo(repo_id: RepoIdPath, request: Request) -> Response:
    svc = services(request)
    with app_db(request) as conn:
        repo = require_repo(conn, repo_id)
        fail_interrupted_runs(conn, svc.config)
        # Only CodeAtlas's own directory (index + clone) is removed; a local source directory
        # lives elsewhere and is never touched.
        data_dir = svc.config.repo_dir(repo.id)
        trash = svc.config.home / "trash"
        retired = trash / f"{repo.id}-{uuid.uuid4().hex}"

        def retire() -> None:
            if data_dir.exists():
                trash.mkdir(exist_ok=True)
                data_dir.rename(retired)

        try:
            app_store.delete_repo(conn, repo.id, retire=retire)
        except app_store.JobActiveError as exc:
            raise ProblemError(
                409, "An indexing job is running for this repository.", slug="job-active"
            ) from exc
        except OSError as exc:
            raise ProblemError(
                500,
                f"The repository was not deleted: its data could not be moved ({exc.strerror}).",
                slug="delete-failed",
            ) from exc
        except BaseException:
            if retired.exists():  # moved, but the deletion was not committed
                retired.rename(data_dir)
            raise
    GRAPHS.invalidate(svc.config.index_db(repo.id))
    VECTORS.invalidate(svc.config.index_db(repo.id))
    _empty_trash(trash)
    return Response(status_code=status.HTTP_204_NO_CONTENT)


def _empty_trash(trash: FilePath) -> None:
    """Delete the data of removed repositories, also what an earlier attempt left behind."""
    if not trash.exists():
        return
    failed: list[str] = []

    def note(_function: object, path: str, _exc: BaseException) -> None:
        failed.append(path)

    for entry in trash.iterdir():
        shutil.rmtree(entry, onexc=note)
    remaining = [p for p in failed if os.path.lexists(p)]  # another request may have been faster
    if remaining:
        raise ProblemError(
            500,
            "The repository was removed from CodeAtlas, but some of its data could not be "
            f"deleted from {trash}. Deleting another repository tries again.",
            slug="cleanup-failed",
        )


@router.post(
    "/repos/{repo_id}/refresh",
    status_code=status.HTTP_202_ACCEPTED,
    responses={**REPO_PROBLEMS, **problem_responses(409)},
    summary="Start an incremental re-index (fetch + fast-forward first for URL imports)",
)
def refresh_repo(repo_id: RepoIdPath, request: Request) -> RefreshResponse:
    svc = services(request)
    with app_db(request) as conn:
        repo = require_repo(conn, repo_id)
        try:
            run = queue_run(conn, svc.config, repo.id, "incremental")
        except app_store.JobActiveError as exc:
            raise ProblemError(
                409, "An indexing job is already queued or running.", slug="job-active"
            ) from exc
    svc.jobs.submit(run.id)
    return RefreshResponse(job=job_model(run, repo))


JobIdPath = Annotated[int, Path(ge=1, description="Job id (index run id)")]

jobs_router = api_router("jobs")


@jobs_router.get("/jobs/{job_id}", responses=REPO_PROBLEMS, summary="Job status")
def get_job(job_id: JobIdPath, request: Request) -> Job:
    with app_db(request) as conn:
        run = app_store.get_run(conn, job_id)
        if run is None:
            raise ProblemError(404, f"Job {job_id} was not found.", slug="job-not-found")
        return job_model(run, app_store.get_repo(conn, run.repo_id))


@jobs_router.get(
    "/jobs/{job_id}/events",
    response_model=None,
    responses={
        200: {"model": JobEvent, "description": "text/event-stream of JobEvent"},
        **REPO_PROBLEMS,
    },
    openapi_extra=SSE_OPENAPI,
    summary="Job progress as server-sent events",
)
def job_events(job_id: JobIdPath, request: Request) -> StreamingResponse:
    with app_db(request) as conn:
        if app_store.get_run(conn, job_id) is None:
            raise ProblemError(404, f"Job {job_id} was not found.", slug="job-not-found")
    return StreamingResponse(
        _job_stream(request, job_id),
        media_type="text/event-stream",
        headers={"Cache-Control": "no-cache", "X-Accel-Buffering": "no"},
    )


def _sse(event: str, payload: dict[str, object]) -> str:
    return f"event: {event}\ndata: {json.dumps(payload, separators=(',', ':'))}\n\n"


async def _job_stream(request: Request, job_id: int) -> AsyncIterator[str]:
    """Poll the run row and translate changes into JobEvents (SPEC §9.3)."""
    last_phase: str | None = None
    last_progress: tuple[object, ...] | None = None
    errors_sent = 0
    while True:
        with app_db(request) as conn:
            run = app_store.get_run(conn, job_id)
            repo = app_store.get_repo(conn, run.repo_id) if run else None
        if run is None:
            return
        job = job_model(run, repo)
        if job.phase is not None and job.phase != last_phase:
            last_phase = job.phase
            yield _sse(
                "phase",
                {
                    "type": "phase",
                    "job_id": job_id,
                    "phase": job.phase,
                    "progress": job.progress.model_dump(mode="json"),
                },
            )
        key = (job.progress.phase, job.progress.done, job.progress.total)
        if key != last_progress:
            last_progress = key
            yield _sse(
                "progress",
                {
                    "type": "progress",
                    "job_id": job_id,
                    "progress": job.progress.model_dump(mode="json"),
                    "current_path": None,
                },
            )
        for err in job.errors[errors_sent:]:
            yield _sse(
                "file_error",
                {"type": "file_error", "job_id": job_id, "error": err.model_dump(mode="json")},
            )
        errors_sent = len(job.errors)
        if job.status == "succeeded":
            yield _sse("done", {"type": "done", "job": job.model_dump(mode="json")})
            return
        if job.status in ("failed", "cancelled"):
            problem = Problem(
                title="Indexing failed", status=500, detail=job.error or "The indexing job failed."
            )
            yield _sse(
                "failed",
                {
                    "type": "failed",
                    "job": job.model_dump(mode="json"),
                    "problem": problem.model_dump(mode="json", exclude_none=True),
                },
            )
            return
        if await request.is_disconnected():
            return
        await asyncio.sleep(SSE_POLL_S)
