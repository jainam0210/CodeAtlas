"""Repository overview, architecture and git insights (SPEC §7.4, §8, §12)."""

from __future__ import annotations

from typing import Annotated

from fastapi import Query, Request

from codeatlas.graph.architecture import architecture
from codeatlas.server.git_service import (
    activity_response,
    cochange_list,
    history_page,
    hotspot_list,
)
from codeatlas.server.models.git import ActivityResponse, CochangeList, CommitPage, HotspotList
from codeatlas.server.models.overview import ArchitectureResponse, OverviewResponse
from codeatlas.server.problems import not_implemented, problem_responses
from codeatlas.server.routers.params import (
    REPO_PROBLEMS,
    AiQuery,
    PageQuery,
    PageSizeQuery,
    RepoIdPath,
    api_router,
)
from codeatlas.server.services import app_db, graph_for, index_db, services
from codeatlas.store import app_store

router = api_router("overview")


@router.get(
    "/repos/{repo_id}/overview",
    responses=REPO_PROBLEMS,
    summary="Deterministic overview plus optional, labelled AI interpretation",
)
def get_overview(repo_id: RepoIdPath, ai: AiQuery = False) -> OverviewResponse:
    raise not_implemented("get_overview", "Phase 2")


@router.get(
    "/repos/{repo_id}/architecture",
    responses=REPO_PROBLEMS,
    summary="Subsystems, layers, violations and integrations",
)
def get_architecture(
    repo_id: RepoIdPath,
    ai: AiQuery = False,
    group_depth: Annotated[
        int | None, Query(ge=1, le=5, description="Omitted = settings.architecture.group_depth")
    ] = None,
    *,
    request: Request,
) -> ArchitectureResponse:
    with app_db(request) as conn:
        settings = app_store.get_settings(conn, services(request).config)
    with index_db(request, repo_id) as (repo, _, db_path):
        graph = graph_for(db_path)
    depth = group_depth or settings["architecture"]["group_depth"]
    result = architecture(graph, repo_id=repo.id, group_depth=depth)
    if ai:
        result.ai_status = "error"
        result.ai_error = "AI interpretation is not implemented yet (planned for Phase 2)."
    return result


# 409 = not a git repository (git features are hidden with an explanation).
GIT_PROBLEMS = REPO_PROBLEMS | problem_responses(409)
git_router = api_router("git")


@git_router.get(
    "/repos/{repo_id}/git/hotspots",
    responses=GIT_PROBLEMS,
    summary="Files with high recent change frequency times size",
)
def get_git_hotspots(
    repo_id: RepoIdPath, request: Request, limit: Annotated[int, Query(ge=1, le=200)] = 30
) -> HotspotList:
    svc = services(request)
    with app_db(request) as conn:
        max_commits = app_store.get_settings(conn, svc.config)["git"]["max_commits"]
    with index_db(request, repo_id) as (_, conn, _):
        return hotspot_list(conn, svc.config, max_commits, limit)


@git_router.get(
    "/repos/{repo_id}/git/history",
    responses=GIT_PROBLEMS,
    summary="Commit history for a file, or the repository when path is omitted",
)
def get_git_history(
    repo_id: RepoIdPath,
    path: Annotated[str | None, Query(max_length=4096)] = None,
    page: PageQuery = 1,
    page_size: PageSizeQuery = 50,
    *,
    request: Request,
) -> CommitPage:
    with index_db(request, repo_id) as (_, conn, _):
        return history_page(conn, path, page, page_size)


@git_router.get(
    "/repos/{repo_id}/git/cochange",
    responses=GIT_PROBLEMS,
    summary="Files that change together (support ≥ 3, commits touching ≤ 30 files)",
)
def get_git_cochange(
    repo_id: RepoIdPath,
    path: Annotated[str | None, Query(max_length=4096, description="Omitted = top pairs")] = None,
    limit: Annotated[int, Query(ge=1, le=200)] = 20,
    *,
    request: Request,
) -> CochangeList:
    with index_db(request, repo_id) as (_, conn, _):
        return cochange_list(conn, services(request).config, path, limit)


@git_router.get(
    "/repos/{repo_id}/git/activity",
    responses=GIT_PROBLEMS,
    summary="Commits per week",
)
def get_git_activity(
    repo_id: RepoIdPath,
    weeks: Annotated[int | None, Query(ge=1, le=1040, description="Omitted = all")] = None,
    *,
    request: Request,
) -> ActivityResponse:
    with index_db(request, repo_id) as (_, conn, _):
        return activity_response(conn, weeks)
