"""Repositories and indexing jobs (SPEC §5.1, §9.3)."""

from __future__ import annotations

from typing import Annotated

from fastapi import Path, status

from codeatlas.server.models.events import JobEvent
from codeatlas.server.models.repos import (
    CreateRepoRequest,
    CreateRepoResponse,
    ImportProblem,
    Job,
    RefreshResponse,
    RepoDetail,
    RepoSummary,
)
from codeatlas.server.problems import not_implemented, problem_responses
from codeatlas.server.routers.params import REPO_PROBLEMS, SSE_OPENAPI, RepoIdPath, api_router

PHASE = "Phase 1"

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
def create_repo(body: CreateRepoRequest) -> CreateRepoResponse:
    raise not_implemented("create_repo", PHASE)


@router.get("/repos", summary="List imported repositories")
def list_repos() -> list[RepoSummary]:
    raise not_implemented("list_repos", PHASE)


@router.get("/repos/{repo_id}", responses=REPO_PROBLEMS, summary="Repository details and stats")
def get_repo(repo_id: RepoIdPath) -> RepoDetail:
    raise not_implemented("get_repo", PHASE)


@router.delete(
    "/repos/{repo_id}",
    status_code=status.HTTP_204_NO_CONTENT,
    responses={**REPO_PROBLEMS, **problem_responses(409)},
    summary="Delete CodeAtlas data for a repository (never a local source directory)",
)
def delete_repo(repo_id: RepoIdPath) -> None:
    raise not_implemented("delete_repo", PHASE)


@router.post(
    "/repos/{repo_id}/refresh",
    status_code=status.HTTP_202_ACCEPTED,
    responses={**REPO_PROBLEMS, **problem_responses(409)},
    summary="Start an incremental re-index (fetch + fast-forward first for URL imports)",
)
def refresh_repo(repo_id: RepoIdPath) -> RefreshResponse:
    raise not_implemented("refresh_repo", PHASE)


JobIdPath = Annotated[int, Path(ge=1, description="Job id (index run id)")]

jobs_router = api_router("jobs")


@jobs_router.get("/jobs/{job_id}", responses=REPO_PROBLEMS, summary="Job status")
def get_job(job_id: JobIdPath) -> Job:
    raise not_implemented("get_job", PHASE)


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
def job_events(job_id: JobIdPath) -> None:
    raise not_implemented("job_events", PHASE)
