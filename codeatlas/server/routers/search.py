"""Keyword, symbol, semantic and hybrid search (SPEC §10)."""

from __future__ import annotations

from typing import Annotated

from fastapi import Query, Request

from codeatlas.search.semantic import semantic_status
from codeatlas.search.service import SearchEnv, SearchRequest, run_search
from codeatlas.server.models.common import SearchMode
from codeatlas.server.models.search import SearchPage
from codeatlas.server.routers.params import (
    REPO_PROBLEMS,
    PageQuery,
    PageSizeQuery,
    RepoIdPath,
    api_router,
)
from codeatlas.server.services import app_db, index_db, services
from codeatlas.store import app_store

SEMANTIC_MODES = frozenset({"semantic", "hybrid", "hybrid_graph"})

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
    *,
    request: Request,
) -> SearchPage:
    svc = services(request)
    with app_db(request) as conn:
        settings = app_store.get_settings(conn, svc.config)
    chosen: SearchMode = mode or settings["search"]["default_mode"]
    with index_db(request, repo_id) as (repo, conn, db_path):
        env = SearchEnv(conn, db_path, repo, svc.config, settings)
        notice = None
        if mode is None and chosen in SEMANTIC_MODES and not semantic_status(conn).available:
            # A stored default that needs embeddings falls back rather than failing.
            notice = (
                f"The default mode '{chosen}' needs embeddings, which this repository does not "
                f"have ({semantic_status(conn).reason}); showing keyword results."
            )
            chosen = "keyword"
        return run_search(
            env,
            SearchRequest(
                q=q,
                mode=chosen,
                langs=lang,
                path_glob=path,
                exclude_secrets=settings["search"]["exclude_secrets_from_search"],
                page=page,
                page_size=page_size,
            ),
            notice=notice,
        )
