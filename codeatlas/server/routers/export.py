"""Markdown/JSON export (SPEC §14)."""

from __future__ import annotations

import json

from fastapi import Request, Response

from codeatlas.export.builders import ExportNotImplementedError, build_export, suggested_filename
from codeatlas.server.models.export import ExportEnvelope, ExportFormat, ExportKind
from codeatlas.server.problems import not_implemented
from codeatlas.server.routers.params import REPO_PROBLEMS, RepoIdPath, api_router
from codeatlas.server.services import app_db, graph_for, index_db, services
from codeatlas.store import app_store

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
def export(
    repo_id: RepoIdPath, kind: ExportKind, request: Request, format: ExportFormat = "md"
) -> Response:
    with app_db(request) as conn:
        group_depth = app_store.get_settings(conn, services(request).config)["architecture"][
            "group_depth"
        ]
    with index_db(request, repo_id) as (repo, conn, db_path):
        try:
            envelope = build_export(
                kind,
                format,
                repo_id=repo.id,
                repo_name=repo.name,
                conn=conn,
                graph=graph_for(db_path),
                group_depth=group_depth,
            )
        except ExportNotImplementedError as exc:
            raise not_implemented(f"export of {kind} as {format}", "Phase 2") from exc
    filename = suggested_filename(repo.id, kind, format)
    return Response(
        json.dumps(envelope, ensure_ascii=False),
        media_type="application/json",
        headers={"Content-Disposition": f'attachment; filename="{filename}"'},
    )
