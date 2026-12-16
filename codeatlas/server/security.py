"""Request security (SPEC §5.4): Host-header validation and the session token.

* Every request's ``Host`` must name an allowed host (loopback by default) on any port;
  this blocks DNS-rebinding attacks. There is deliberately no CORS middleware.
* Every ``/api`` call must carry the per-process session token in the HttpOnly
  ``codeatlas_session`` cookie. (Issuing the cookie from ``/?token=...`` belongs to the
  ``serve`` command and the SPA mount.)
"""

from __future__ import annotations

import hmac
import re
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


_AUTHORITY = re.compile(r"(?:\[([0-9a-f:.]+)\]|([a-z0-9.-]+))(?::([0-9]{1,5}))?", re.I)
ORIGIN_PROOF_HEADER = "X-CodeAtlas-Origin-Proof"


def _host_without_port(host_header: str) -> str | None:
    match = _AUTHORITY.fullmatch(host_header)
    if match is None or (match[3] and not 1 <= int(match[3]) <= 65535):
        return None
    return (match[1] or match[2]).lower()


def browser_session(token: str) -> tuple[str, str, str]:
    def derive(purpose: str) -> str:
        return hmac.digest(token.encode(), purpose.encode(), "sha256").hex()

    return (
        f"{SESSION_COOKIE}_{derive('cookie-name')[:16]}",
        derive("browser-cookie"),
        derive("origin-proof"),
    )


class HostValidationMiddleware:
    """Reject requests whose Host header is not in ``allowed_hosts`` (port ignored), and mark
    every response ``nosniff``."""

    def __init__(self, app: ASGIApp, allowed_hosts: Iterable[str]) -> None:
        self.app = app
        self.allowed = frozenset(h.lower() for h in allowed_hosts)

    async def __call__(self, scope: Scope, receive: Receive, send: Send) -> None:
        if scope["type"] in ("http", "websocket"):
            hosts = [
                value.decode("latin-1")
                for key, value in scope.get("headers", [])
                if key.lower() == b"host"
            ]
            if len(hosts) != 1 or _host_without_port(hosts[0]) not in self.allowed:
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
    if token is not None and hmac.compare_digest(token.encode(), expected.encode()):
        return  # Programmatic sessions can supply the printed token directly.
    name, cookie, proof = request.app.state.browser_session
    if hmac.compare_digest(request.cookies.get(name, "").encode(), cookie.encode()) and (
        hmac.compare_digest(request.headers.get(ORIGIN_PROOF_HEADER, "").encode(), proof.encode())
    ):
        return
    raise ProblemError(401, SIGN_IN_HINT, slug="unauthorized")
