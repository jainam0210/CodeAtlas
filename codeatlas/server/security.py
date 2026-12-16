"""Request security (SPEC §5.4): Host-header validation and the session token.

* Every request's ``Host`` must name an allowed host (loopback by default) on any port;
  this blocks DNS-rebinding attacks. There is deliberately no CORS middleware.
* Every ``/api`` call must carry the per-process session token in the HttpOnly
  ``codeatlas_session`` cookie. (Issuing the cookie from ``/?token=...`` belongs to the
  ``serve`` command and the SPA mount.)
"""

from __future__ import annotations

import hmac
from collections.abc import Iterable

from fastapi import Depends, Request
from fastapi.security import APIKeyCookie
from starlette.datastructures import MutableHeaders
from starlette.types import ASGIApp, Message, Receive, Scope, Send

from codeatlas.server.models.common import Problem
from codeatlas.server.problems import ProblemError, problem_response

SESSION_COOKIE = "codeatlas_session"
SIGN_IN_HINT = (
    "Missing or invalid session. Open the sign-in URL (with ?token=) printed by "
    "`codeatlas serve`, or by `make dev` when developing. Each start prints a new one."
)
LOOPBACK_HOSTS = frozenset({"127.0.0.1", "localhost", "::1"})

session_cookie = APIKeyCookie(
    name=SESSION_COOKIE,
    scheme_name="SessionCookie",
    auto_error=False,
    description="Per-process session token, issued by `codeatlas serve`.",
)


def _host_without_port(host_header: str) -> str:
    host = host_header.strip().lower()
    if host.startswith("["):  # [::1]:8000
        end = host.find("]")
        return host[1:end] if end != -1 else host
    return host.rsplit(":", 1)[0] if host.count(":") == 1 else host


class HostValidationMiddleware:
    """Reject requests whose Host header is not in ``allowed_hosts`` (port ignored), and mark
    every response ``nosniff``."""

    def __init__(self, app: ASGIApp, allowed_hosts: Iterable[str]) -> None:
        self.app = app
        self.allowed = frozenset(h.lower() for h in allowed_hosts)

    async def __call__(self, scope: Scope, receive: Receive, send: Send) -> None:
        if scope["type"] in ("http", "websocket"):
            host_header = ""
            for key, value in scope.get("headers", []):
                if key == b"host":
                    host_header = value.decode("latin-1")
                    break
            if _host_without_port(host_header) not in self.allowed:
                if scope["type"] == "websocket":
                    await send({"type": "websocket.close", "code": 1008})
                    return
                response = problem_response(
                    Problem(
                        type="https://codeatlas.local/problems/invalid-host",
                        title="Bad request",
                        status=400,
                        detail="Invalid Host header. CodeAtlas only answers on its own address.",
                    )
                )
                await response(scope, receive, send)
                return
        await self.app(scope, receive, _with_nosniff(send))


def _with_nosniff(send: Send) -> Send:
    """Repository text is served as JSON or an attachment; browsers must not guess HTML."""

    async def wrapped(message: Message) -> None:
        if message["type"] == "http.response.start":
            MutableHeaders(scope=message)["X-Content-Type-Options"] = "nosniff"
        await send(message)

    return wrapped


async def require_session(request: Request, token: str | None = Depends(session_cookie)) -> None:
    expected: str = request.app.state.session_token
    if token is None or not hmac.compare_digest(token.encode(), expected.encode()):
        raise ProblemError(
            401,
            SIGN_IN_HINT,
            slug="unauthorized",
        )
