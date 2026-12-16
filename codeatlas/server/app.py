"""FastAPI application factory (SPEC §5.4, §15)."""

from __future__ import annotations

import hmac
import os
import sys
from collections.abc import AsyncIterator, Iterable
from contextlib import asynccontextmanager
from pathlib import Path
from typing import Any

from fastapi import Depends, FastAPI, Request
from fastapi.responses import (
    FileResponse,
    JSONResponse,
    PlainTextResponse,
    RedirectResponse,
    Response,
)
from fastapi.routing import APIRoute

from codeatlas import __version__
from codeatlas.config import AppConfig
from codeatlas.indexing.jobs import JobManager, fail_interrupted_runs
from codeatlas.server.problems import PROBLEM_MEDIA_TYPE, ProblemError, install_problem_handlers
from codeatlas.server.routers import ai, export, graph, learning, meta, overview, repos, search
from codeatlas.server.routers import source as source_router
from codeatlas.server.routers.params import SSE_OPENAPI
from codeatlas.server.security import (
    LOOPBACK_HOSTS,
    HostValidationMiddleware,
    browser_session,
    require_session,
)
from codeatlas.server.services import Services
from codeatlas.store import app_store

API_PREFIX = "/api"
STATIC_DIR = Path(__file__).resolve().parent / "static"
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
    static_dir: Path = STATIC_DIR,
) -> FastAPI:
    """Build the app. ``session_token`` guards every ``/api`` route; ``extra_allowed_hosts``
    is only non-empty when the user explicitly opted into network exposure."""
    if not session_token:
        raise ValueError("session_token must be non-empty")
    cfg = config or AppConfig()
    jobs = JobManager(cfg)

    @asynccontextmanager
    async def lifespan(_: FastAPI) -> AsyncIterator[None]:
        # Runs left queued/running by a process that is gone can never finish: mark them failed.
        conn = app_store.open_app(cfg.app_db)
        try:
            fail_interrupted_runs(conn, cfg)
        finally:
            conn.close()
        yield
        jobs.stop()

    app = FastAPI(
        lifespan=lifespan,
        title="CodeAtlas API",
        version=__version__,
        description="Local-first, read-only codebase understanding. All routes require the "
        "session cookie issued by `codeatlas serve`. Errors are RFC 7807 problem JSON.",
        generate_unique_id_function=_operation_id,
        docs_url=None,
        redoc_url=None,
        openapi_url=None,
    )
    app.state.config = cfg
    app.state.session_token = session_token
    app.state.browser_session = browser_session(session_token)
    app.state.services = Services(cfg, jobs)
    install_problem_handlers(app)
    app.add_middleware(
        HostValidationMiddleware, allowed_hosts=[*LOOPBACK_HOSTS, *extra_allowed_hosts]
    )
    for router in ROUTERS:
        app.include_router(router, prefix=API_PREFIX)

    @app.get(
        f"{API_PREFIX}/openapi.json",
        include_in_schema=False,
        dependencies=[Depends(require_session)],
    )
    def schema_document() -> JSONResponse:
        return JSONResponse(app.openapi())

    _install_spa(app, static_dir)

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


def _install_spa(app: FastAPI, static_dir: Path) -> None:
    """``/?token=`` exchange plus the built SPA (SPEC §5.4, D1); none of it is in the schema.

    Opening the printed ``/?token=...`` URL sets the HttpOnly SameSite=Strict session cookie
    and redirects to ``/`` so the token leaves the address bar and history.
    """
    root = static_dir.resolve()

    def index() -> Response:
        page = root / "index.html"
        if page.is_file():
            return FileResponse(page, headers={"Cache-Control": "no-cache"})
        return PlainTextResponse(
            "The CodeAtlas API is running, but the web app is not built. Run `make build`.",
            status_code=503,
        )

    @app.get("/", include_in_schema=False)
    def home(request: Request, token: str | None = None) -> Response:
        if token is None:
            return index()
        expected: str = request.app.state.session_token
        if not hmac.compare_digest(token.encode(), expected.encode()):
            return PlainTextResponse(
                "Invalid or expired session link. Use the newest sign-in URL printed by "
                "`codeatlas serve`, or by `make dev` when developing.",
                status_code=401,
            )
        name, cookie, proof = request.app.state.browser_session
        response = RedirectResponse(
            f"/#codeatlas-session={proof}",
            status_code=303,
            headers={"Cache-Control": "no-store", "Referrer-Policy": "no-referrer"},
        )
        response.set_cookie(name, cookie, httponly=True, samesite="strict", path="/")
        return response

    @app.get("/{path:path}", include_in_schema=False)
    def spa(path: str) -> Response:
        if path == "api" or path.startswith("api/"):
            raise ProblemError(404, "No such API route.", slug="not-found")
        candidate = (root / path).resolve()
        if candidate.is_relative_to(root) and candidate.is_file():
            return FileResponse(candidate)
        # Client-side routes (and unknown paths) get the app shell.
        return index()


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
    """Factory for ``make dev`` (uvicorn --factory). Reads CODEATLAS_SESSION_TOKEN.

    ``CODEATLAS_DEV_URL`` (set by ``scripts/dev.sh``) is the sign-in URL. It is printed on
    every start, so each reload repeats it below whatever was logged before.
    """
    token = os.environ.get("CODEATLAS_SESSION_TOKEN", "")
    if not token:
        raise RuntimeError("CODEATLAS_SESSION_TOKEN must be set for the dev server")
    url = os.environ.get("CODEATLAS_DEV_URL")
    if url:
        print(f"\n  Sign in to CodeAtlas: {url}\n", file=sys.stderr, flush=True)
    return create_app(session_token=token)
