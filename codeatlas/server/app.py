"""FastAPI application factory (SPEC §5.4, §15)."""

from __future__ import annotations

import os
from collections.abc import Iterable
from typing import Any

from fastapi import FastAPI
from fastapi.routing import APIRoute

from codeatlas import __version__
from codeatlas.config import AppConfig
from codeatlas.server.problems import PROBLEM_MEDIA_TYPE, install_problem_handlers
from codeatlas.server.routers import ai, export, graph, learning, meta, overview, repos, search
from codeatlas.server.routers import source as source_router
from codeatlas.server.routers.params import SSE_OPENAPI
from codeatlas.server.security import LOOPBACK_HOSTS, HostValidationMiddleware

API_PREFIX = "/api"
SSE_MEDIA_TYPE = "text/event-stream"
_SSE_FLAG = next(iter(SSE_OPENAPI))

ROUTERS = (
    repos.router,
    repos.jobs_router,
    source_router.router,
    graph.router,
    search.router,
    ai.router,
    overview.router,
    overview.git_router,
    learning.router,
    export.router,
    meta.router,
)


def _operation_id(route: APIRoute) -> str:
    return route.name


def create_app(
    config: AppConfig | None = None,
    *,
    session_token: str,
    extra_allowed_hosts: Iterable[str] = (),
) -> FastAPI:
    """Build the app. ``session_token`` guards every ``/api`` route; ``extra_allowed_hosts``
    is only non-empty when the user explicitly opted into network exposure."""
    if not session_token:
        raise ValueError("session_token must be non-empty")
    cfg = config or AppConfig()
    app = FastAPI(
        title="CodeAtlas API",
        version=__version__,
        description="Local-first, read-only codebase understanding. All routes require the "
        "session cookie issued by `codeatlas serve`. Errors are RFC 7807 problem JSON.",
        generate_unique_id_function=_operation_id,
        docs_url=None,
        redoc_url=None,
        openapi_url=f"{API_PREFIX}/openapi.json",
    )
    app.state.config = cfg
    app.state.session_token = session_token
    install_problem_handlers(app)
    app.add_middleware(
        HostValidationMiddleware, allowed_hosts=[*LOOPBACK_HOSTS, *extra_allowed_hosts]
    )
    for router in ROUTERS:
        app.include_router(router, prefix=API_PREFIX)

    def openapi() -> dict[str, Any]:
        if app.openapi_schema is None:
            from fastapi.openapi.utils import get_openapi

            schema = get_openapi(
                title=app.title,
                version=app.version,
                description=app.description,
                routes=app.routes,
            )
            app.openapi_schema = postprocess_openapi(schema)
        return app.openapi_schema

    app.openapi = openapi  # type: ignore[method-assign]
    return app


def postprocess_openapi(schema: dict[str, Any]) -> dict[str, Any]:
    """Fix media types FastAPI cannot express directly.

    * Error responses are served as ``application/problem+json``.
    * SSE routes (flagged via ``openapi_extra``) document their event union under
      ``text/event-stream`` instead of ``application/json``.
    """
    for path_item in schema.get("paths", {}).values():
        for operation in path_item.values():
            if not isinstance(operation, dict) or "responses" not in operation:
                continue
            is_sse = bool(operation.pop(_SSE_FLAG, False))
            for code, response in operation["responses"].items():
                content = response.get("content")
                if not content or "application/json" not in content:
                    continue
                if code.isdigit() and int(code) >= 400:
                    content[PROBLEM_MEDIA_TYPE] = content.pop("application/json")
                elif is_sse and code == "200":
                    content[SSE_MEDIA_TYPE] = content.pop("application/json")
    return schema


def dev_app() -> FastAPI:
    """Factory for ``make dev`` (uvicorn --factory). Reads CODEATLAS_SESSION_TOKEN."""
    token = os.environ.get("CODEATLAS_SESSION_TOKEN", "")
    if not token:
        raise RuntimeError("CODEATLAS_SESSION_TOKEN must be set for the dev server")
    return create_app(session_token=token)
