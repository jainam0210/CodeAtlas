"""Reusable path/query parameter declarations shared by the routers."""

from __future__ import annotations

from typing import Annotated, Any

from fastapi import APIRouter, Depends, Path, Query

from codeatlas.config import REPO_ID_PATTERN
from codeatlas.server.problems import problem_responses
from codeatlas.server.security import require_session

NODE_ID_PATTERN = r"^(file|symbol|external|package|subsystem|layer):.+$"
RepoIdPath = Annotated[str, Path(pattern=REPO_ID_PATTERN, description="Repository id")]
PageQuery = Annotated[int, Query(ge=1, le=100_000, description="1-based page number")]
PageSizeQuery = Annotated[int, Query(ge=1, le=200, description="Items per page")]
RepoPathQuery = Annotated[
    str,
    Query(
        min_length=1,
        max_length=4096,
        description="Repo-relative POSIX path. Absolute paths, '..' and NUL are rejected.",
    ),
]
AiQuery = Annotated[
    bool,
    Query(
        description=(
            "Also produce AI content (cached per index revision). Requires a configured "
            "provider and repository consent; see ai_status in the response."
        )
    ),
]

#: Problem responses every API route can produce.
COMMON_PROBLEMS = problem_responses(400, 401, 422, 501)
#: Additional problems for routes addressed to one repository.
REPO_PROBLEMS = problem_responses(404)

SSE_OPENAPI: dict[str, Any] = {"x-codeatlas-sse": True}


def api_router(tag: str) -> APIRouter:
    """An ``/api`` router that requires the session cookie on every route."""
    return APIRouter(
        tags=[tag],
        dependencies=[Depends(require_session)],
        responses=COMMON_PROBLEMS,
    )
