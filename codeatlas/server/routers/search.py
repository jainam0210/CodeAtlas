"""Keyword, symbol, semantic and hybrid search (SPEC §10)."""

from __future__ import annotations

from typing import Annotated

from fastapi import Query

from codeatlas.server.models.common import SearchMode
from codeatlas.server.models.search import SearchPage
from codeatlas.server.problems import not_implemented
from codeatlas.server.routers.params import (
    REPO_PROBLEMS,
    PageQuery,
    PageSizeQuery,
    RepoIdPath,
    api_router,
)

router = api_router("search")


@router.get(
    "/repos/{repo_id}/search",
    responses=REPO_PROBLEMS,
    summary="Search code; every result carries its per-signal scores",
)
def search(
    repo_id: RepoIdPath,
    q: Annotated[str, Query(min_length=1, max_length=500)],
    mode: Annotated[
        SearchMode | None, Query(description="Omitted = settings.search.default_mode")
    ] = None,
    lang: Annotated[list[str] | None, Query(description="Repeatable language filter")] = None,
    path: Annotated[str | None, Query(max_length=4096, description="Path glob filter")] = None,
    page: PageQuery = 1,
    page_size: PageSizeQuery = 20,
) -> SearchPage:
    raise not_implemented("search", "Phase 1 (keyword, symbol) and Phase 2 (semantic, hybrid)")
