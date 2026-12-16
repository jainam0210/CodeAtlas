"""Source browser and symbol index (SPEC §5.3 path safety, §6, §10.1)."""

from __future__ import annotations

from typing import Annotated

from fastapi import Path, Query, Request

from codeatlas.server.models.common import SymbolKind
from codeatlas.server.models.source import (
    DefinitionResponse,
    FileContent,
    ReferencePage,
    TreeNode,
)
from codeatlas.server.models.symbols import SymbolDetail, SymbolPage
from codeatlas.server.routers.params import (
    REPO_PROBLEMS,
    PageQuery,
    PageSizeQuery,
    RepoIdPath,
    RepoPathQuery,
    api_router,
)
from codeatlas.server.services import index_db
from codeatlas.server.source_service import (
    definition,
    file_content,
    references,
    symbol_detail,
    symbol_page,
    tree,
)

router = api_router("source")


@router.get("/repos/{repo_id}/tree", responses=REPO_PROBLEMS, summary="Repository file tree")
def get_tree(
    repo_id: RepoIdPath,
    path: Annotated[
        str | None, Query(max_length=4096, description="Subtree root; omitted = repo root")
    ] = None,
    depth: Annotated[
        int | None, Query(ge=1, le=64, description="Levels to include; omitted = all")
    ] = None,
    *,
    request: Request,
) -> TreeNode:
    with index_db(request, repo_id) as (_, conn, _):
        return tree(conn, path, depth)


@router.get(
    "/repos/{repo_id}/file",
    responses=REPO_PROBLEMS,
    summary="File text, language, line count and symbol outline",
)
def get_file(repo_id: RepoIdPath, path: RepoPathQuery, request: Request) -> FileContent:
    with index_db(request, repo_id) as (repo, conn, _):
        return file_content(conn, repo, path)


@router.get(
    "/repos/{repo_id}/definition",
    responses=REPO_PROBLEMS,
    summary="Go to definition for the identifier at a position",
)
def get_definition(
    repo_id: RepoIdPath,
    path: RepoPathQuery,
    line: Annotated[int, Query(ge=1, description="1-based line")],
    col: Annotated[int, Query(ge=0, description="0-based Unicode code-point column")],
    request: Request,
) -> DefinitionResponse:
    with index_db(request, repo_id) as (repo, conn, _):
        return definition(conn, repo, path, line, col)


@router.get(
    "/repos/{repo_id}/references",
    responses=REPO_PROBLEMS,
    summary="Incoming references (calls, imports, inherits, ...) to a symbol",
)
def get_references(
    repo_id: RepoIdPath,
    symbol_id: Annotated[int, Query(ge=1)],
    page: PageQuery = 1,
    page_size: PageSizeQuery = 50,
    *,
    request: Request,
) -> ReferencePage:
    with index_db(request, repo_id) as (repo, conn, _):
        return references(conn, repo, symbol_id, page, page_size)


@router.get(
    "/repos/{repo_id}/symbols",
    responses=REPO_PROBLEMS,
    summary="Search symbols: exact > prefix > substring > fuzzy",
)
def list_symbols(
    repo_id: RepoIdPath,
    q: Annotated[str | None, Query(max_length=500, description="Name query")] = None,
    kind: Annotated[list[SymbolKind] | None, Query(description="Repeatable kind filter")] = None,
    path: Annotated[str | None, Query(max_length=4096, description="Path glob filter")] = None,
    exported: Annotated[bool | None, Query(description="Only (non-)exported symbols")] = None,
    page: PageQuery = 1,
    page_size: PageSizeQuery = 50,
    *,
    request: Request,
) -> SymbolPage:
    with index_db(request, repo_id) as (_, conn, db_path):
        return symbol_page(conn, db_path, q, kind, path, exported, page, page_size)


@router.get(
    "/repos/{repo_id}/symbols/{symbol_id}",
    responses=REPO_PROBLEMS,
    summary="Symbol details with callers, callees and hierarchy",
)
def get_symbol(
    repo_id: RepoIdPath, symbol_id: Annotated[int, Path(ge=1)], request: Request
) -> SymbolDetail:
    with index_db(request, repo_id) as (_, conn, db_path):
        return symbol_detail(conn, db_path, symbol_id)
