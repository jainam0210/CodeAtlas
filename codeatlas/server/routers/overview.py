"""Repository overview, architecture and git insights (SPEC §7.4, §8, §12)."""

from __future__ import annotations

from typing import Annotated

from fastapi import Query, Request

from codeatlas.ai.grounded import not_requested
from codeatlas.graph.architecture import architecture
from codeatlas.overview.facts import extract_overview
from codeatlas.overview.interpret import interpret
from codeatlas.server.git_service import (
    activity_response,
    cochange_list,
    history_page,
    hotspot_list,
)
from codeatlas.server.models.git import ActivityResponse, CochangeList, CommitPage, HotspotList
from codeatlas.server.models.overview import ArchitectureResponse, OverviewResponse
from codeatlas.server.problems import problem_responses
from codeatlas.server.routers.params import (
    REPO_PROBLEMS,
    AiQuery,
    PageQuery,
    PageSizeQuery,
    RepoIdPath,
    api_router,
)
from codeatlas.server.services import app_db, graph_for, index_db, search_env, services
from codeatlas.store import app_store

router = api_router("overview")


@router.get(
    "/repos/{repo_id}/overview",
    responses=REPO_PROBLEMS,
    summary="Deterministic overview plus optional, labelled AI interpretation",
    description="AI failures (no consent, no provider, quota) are reported in ai_status.",
)
def get_overview(repo_id: RepoIdPath, request: Request, ai: AiQuery = False) -> OverviewResponse:
    with search_env(request, repo_id) as env:
        graph = graph_for(env.db_path)
        depth = int(env.settings["architecture"]["group_depth"])
        extracted = extract_overview(env.conn, graph, env.repo, group_depth=depth)
        section = interpret(env, "overview", extracted) if ai else not_requested()
        return OverviewResponse(
            repo_id=env.repo.id,
            commit=graph.commit,
            extracted=extracted,
            ai_status=section.status,
            ai_error=section.error,
            ai=section.value,
        )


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
    with search_env(request, repo_id) as env:
        graph = graph_for(env.db_path)
        depth = group_depth or int(env.settings["architecture"]["group_depth"])
        result = architecture(graph, repo_id=env.repo.id, group_depth=depth)
        if ai:
            section = interpret(env, "architecture", result)
            result.ai_status = section.status
            result.ai_error = section.error
            result.ai = section.value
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
