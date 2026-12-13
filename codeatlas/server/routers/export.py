"""Markdown/JSON export (SPEC §14)."""

from __future__ import annotations

from codeatlas.server.models.export import ExportEnvelope, ExportFormat, ExportKind
from codeatlas.server.problems import not_implemented
from codeatlas.server.routers.params import REPO_PROBLEMS, RepoIdPath, api_router

router = api_router("export")


@router.get(
    "/repos/{repo_id}/export",
    response_model=None,
    responses={
        200: {
            "model": ExportEnvelope,
            "description": "JSON envelope (format=json) or Markdown document (format=md)",
            "content": {"text/markdown": {"schema": {"type": "string"}}},
        },
        **REPO_PROBLEMS,
    },
    summary="Export overview, architecture, dependencies, learning, interview or answers",
    description="Responses carry Content-Disposition: attachment with a suggested file name.",
)
def export(repo_id: RepoIdPath, kind: ExportKind, format: ExportFormat = "md") -> None:
    raise not_implemented("export", "Phase 2")
