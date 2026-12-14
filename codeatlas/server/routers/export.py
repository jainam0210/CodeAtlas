"""Markdown/JSON export (SPEC §14)."""

from __future__ import annotations

from fastapi import Request, Response

from codeatlas.export.builders import ExportFormatError, build_export, suggested_filename
from codeatlas.server.models.export import ExportEnvelope, ExportFormat, ExportKind
from codeatlas.server.problems import ProblemError, problem_responses
from codeatlas.server.routers.params import REPO_PROBLEMS, RepoIdPath, api_router
from codeatlas.server.services import graph_for, search_env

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
        **problem_responses(422),
    },
    summary="Export overview, architecture, dependencies, learning, interview or answers",
    description="Responses carry Content-Disposition: attachment with a suggested file name.",
)
def export(
    repo_id: RepoIdPath, kind: ExportKind, request: Request, format: ExportFormat = "md"
) -> Response:
    with search_env(request, repo_id) as env:
        try:
            doc = build_export(
                kind,
                format,
                env=env,
                graph=graph_for(env.db_path),
                group_depth=int(env.settings["architecture"]["group_depth"]),
            )
        except ExportFormatError as exc:
            raise ProblemError(422, str(exc), slug="validation") from exc
    filename = suggested_filename(env.repo.id, kind, format)
    return Response(
        doc.text(),
        media_type=doc.media_type,
        headers={"Content-Disposition": f'attachment; filename="{filename}"'},
    )
