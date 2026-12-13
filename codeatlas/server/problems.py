"""RFC 7807 problem responses (SPEC §15: errors are problem JSON with a readable detail)."""

from __future__ import annotations

from typing import Any

from fastapi import FastAPI, Request
from fastapi.exceptions import RequestValidationError
from fastapi.responses import JSONResponse
from starlette.exceptions import HTTPException as StarletteHTTPException

from codeatlas.server.models.common import Problem

PROBLEM_MEDIA_TYPE = "application/problem+json"
PROBLEM_BASE = "https://codeatlas.local/problems/"

_TITLES = {
    400: "Bad request",
    401: "Unauthorized",
    403: "Forbidden",
    404: "Not found",
    405: "Method not allowed",
    409: "Conflict",
    413: "Payload too large",
    422: "Unprocessable request",
    429: "Too many requests",
    500: "Internal server error",
    501: "Not implemented",
    502: "Upstream provider error",
    503: "Service unavailable",
    504: "Upstream timeout",
}


class ProblemError(Exception):
    """Raise from any handler to return a problem response.

    ``slug`` becomes the problem ``type`` URI; ``extensions`` are extra members
    (RFC 7807 §3.2), e.g. ``routes`` for Codespace guidance or ``repo_id`` on conflicts.
    """

    def __init__(
        self,
        status: int,
        detail: str,
        *,
        slug: str | None = None,
        title: str | None = None,
        headers: dict[str, str] | None = None,
        **extensions: Any,
    ) -> None:
        super().__init__(detail)
        self.status = status
        self.detail = detail
        self.slug = slug
        self.title = title or _TITLES.get(status, "Error")
        self.headers = headers
        self.extensions = extensions

    def to_problem(self, instance: str | None = None) -> Problem:
        return Problem.model_validate(
            {
                "type": f"{PROBLEM_BASE}{self.slug}" if self.slug else "about:blank",
                "title": self.title,
                "status": self.status,
                "detail": self.detail,
                "instance": instance,
                **self.extensions,
            }
        )


def not_implemented(operation: str, phase: str) -> ProblemError:
    """The response of every endpoint that a later SPEC §21 phase implements."""
    return ProblemError(
        501,
        f"{operation} is not implemented yet (planned for {phase}).",
        slug="not-implemented",
        operation=operation,
        phase=phase,
    )


def problem_response(problem: Problem, headers: dict[str, str] | None = None) -> JSONResponse:
    return JSONResponse(
        problem.model_dump(mode="json", exclude_none=True),
        status_code=problem.status,
        media_type=PROBLEM_MEDIA_TYPE,
        headers=headers,
    )


async def _problem_error_handler(request: Request, exc: Exception) -> JSONResponse:
    if not isinstance(exc, ProblemError):  # pragma: no cover - registered for this type
        raise exc
    return problem_response(exc.to_problem(request.url.path), exc.headers)


async def _http_exception_handler(request: Request, exc: Exception) -> JSONResponse:
    if not isinstance(exc, StarletteHTTPException):  # pragma: no cover
        raise exc
    detail = exc.detail if isinstance(exc.detail, str) else _TITLES.get(exc.status_code, "Error")
    problem = Problem(
        title=_TITLES.get(exc.status_code, "Error"),
        status=exc.status_code,
        detail=detail,
        instance=request.url.path,
    )
    return problem_response(problem, getattr(exc, "headers", None))


async def _validation_handler(request: Request, exc: Exception) -> JSONResponse:
    if not isinstance(exc, RequestValidationError):  # pragma: no cover
        raise exc
    # Echo locations and messages only, never the submitted input values.
    errors = [
        {
            "loc": [str(p) for p in err.get("loc", ())],
            "msg": err.get("msg"),
            "type": err.get("type"),
        }
        for err in exc.errors()
    ]
    summary = "; ".join(f"{'.'.join(e['loc'])}: {e['msg']}" for e in errors[:5])
    problem = Problem.model_validate(
        {
            "type": f"{PROBLEM_BASE}validation",
            "title": _TITLES[422],
            "status": 422,
            "detail": f"The request is invalid: {summary}"
            if summary
            else "The request is invalid.",
            "instance": request.url.path,
            "errors": errors,
        }
    )
    return problem_response(problem)


async def _unhandled_handler(request: Request, exc: Exception) -> JSONResponse:
    problem = Problem(
        title=_TITLES[500],
        status=500,
        detail="An unexpected error occurred. Check the server log for details.",
        instance=request.url.path,
    )
    return problem_response(problem)


def install_problem_handlers(app: FastAPI) -> None:
    app.add_exception_handler(ProblemError, _problem_error_handler)
    app.add_exception_handler(StarletteHTTPException, _http_exception_handler)
    app.add_exception_handler(RequestValidationError, _validation_handler)
    app.add_exception_handler(Exception, _unhandled_handler)


def problem_responses(*statuses: int) -> dict[int | str, dict[str, Any]]:
    """OpenAPI ``responses`` entries for the given error statuses (rewritten to
    ``application/problem+json`` by the app's OpenAPI post-processing)."""
    return {s: {"model": Problem, "description": _TITLES.get(s, "Error")} for s in statuses}
