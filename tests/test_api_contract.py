"""Contract tests: every route exists, is protected, validates input and returns problems.

Requests are built from the OpenAPI document itself, so a newly added route is covered
automatically. Routes owned by a later phase answer 501 (``PHASE2_STUBS``); implemented
routes are checked here for their not-found problem and covered by behaviour tests elsewhere.
"""

from __future__ import annotations

from pathlib import Path
from typing import Any

import pytest
from fastapi import FastAPI
from fastapi.testclient import TestClient
from pydantic import TypeAdapter

from codeatlas.config import AppConfig
from codeatlas.server.app import create_app
from codeatlas.server.models.ai import AskRequest, ConsentRequest, ExplainRequest, SaveAnswerRequest
from codeatlas.server.models.learning import GradeRequest, ProgressRequest, RatingRequest
from codeatlas.server.models.repos import CreateRepoRequest
from codeatlas.server.models.settings import SettingsUpdate

SAMPLE_ANSWER: dict[str, Any] = {
    "answer_markdown": "The `create_app` factory in `app/main.py` builds the API [C1].",
    "claims": [
        {
            "text": "`create_app` builds the FastAPI application.",
            "kind": "repository",
            "citations": [
                {
                    "id": "C1",
                    "path": "app/main.py",
                    "start_line": 10,
                    "end_line": 24,
                    "symbol": "app.main.create_app",
                    "commit": "4f2c1d9",
                }
            ],
            "validation": "supported",
            "validation_notes": [],
        }
    ],
    "insufficient_evidence": False,
    "missing": None,
    "followups": ["Which routers does it mount?"],
    "searched": ["hybrid_graph: how is the app created"],
    "citations": [
        {
            "id": "C1",
            "path": "app/main.py",
            "start_line": 10,
            "end_line": 24,
            "symbol": "app.main.create_app",
            "commit": "4f2c1d9",
        }
    ],
    "provider": "mock",
    "model": "mock-1",
    "cached": False,
    "validation": {
        "claims": 1,
        "supported": 1,
        "weakly_supported": 0,
        "unsupported": 0,
        "unverified": 0,
        "general": 0,
        "removed_citation_ids": [],
    },
}

#: (request model, example body) per operation that takes a body.
BODIES: dict[str, tuple[type[Any], dict[str, Any]]] = {
    "create_repo": (CreateRepoRequest, {"url": "https://github.com/pallets/flask"}),
    "ask": (AskRequest, {"question": "How is the app created?"}),
    "set_consent": (ConsentRequest, {"granted": True, "provider": "gemini"}),
    "explain": (ExplainRequest, {"symbol_id": 1, "level": "beginner"}),
    "create_saved_answer": (SaveAnswerRequest, {"question": "Q?", "answer": SAMPLE_ANSWER}),
    "post_learning_progress": (ProgressRequest, {"item_id": "quiz:1", "kind": "quiz"}),
    "post_interview_rating": (RatingRequest, {"question_id": "architecture:1", "rating": 4}),
    "post_interview_grade": (GradeRequest, {"question_id": "q1", "answer_text": "It uses..."}),
    "put_settings": (SettingsUpdate, {"search": {"default_mode": "hybrid"}}),
}

#: Operations that still answer 501 "not implemented yet (Phase 2)".
PHASE2_STUBS = frozenset(
    {
        "ask",
        "set_consent",
        "explain",
        "create_saved_answer",
        "list_saved_answers",
        "delete_saved_answer",
        "get_overview",
        "get_learning",
        "post_learning_progress",
        "get_interview",
        "post_interview_rating",
        "post_interview_grade",
        "get_providers",
        "get_usage",
    }
)
#: Implemented operations that answer 200 without any repository.
GLOBAL_OK = frozenset({"list_repos", "get_settings", "put_settings", "get_languages"})

_app = create_app(session_token="schema-only")
SCHEMA: dict[str, Any] = _app.openapi()
OPERATIONS = [
    (method.upper(), path, op)
    for path, item in SCHEMA["paths"].items()
    for method, op in item.items()
    if method in {"get", "post", "put", "delete", "patch"}
]
OP_IDS = [op["operationId"] for _, _, op in OPERATIONS]


def _example(schema: dict[str, Any], name: str) -> Any:
    if "anyOf" in schema:
        schema = next(s for s in schema["anyOf"] if s.get("type") != "null")
    if "enum" in schema:
        return schema["enum"][0]
    if "$ref" in schema:
        ref = SCHEMA["components"]["schemas"][schema["$ref"].rsplit("/", 1)[-1]]
        return ref["enum"][0]
    kind = schema.get("type")
    if kind == "integer":
        return max(1, schema.get("minimum", 1))
    if kind == "boolean":
        return False
    if kind == "array":
        return [_example(schema["items"], name)]
    pattern = schema.get("pattern", "")
    if pattern.startswith("^(file|symbol"):
        return "symbol:1"
    if name == "repo_id":
        return "taskboard-1a2b3c4d"
    if name == "path":
        return "app/main.py"
    return "example"


def _build_request(path: str, op: dict[str, Any]) -> tuple[str, dict[str, Any]]:
    params: dict[str, Any] = {}
    for p in op.get("parameters", []):
        value = _example(p["schema"], p["name"])
        if p["in"] == "path":
            path = path.replace("{" + p["name"] + "}", str(value))
        elif p["in"] == "query" and p.get("required"):
            params[p["name"]] = value
    return path, params


def _call(client: TestClient, method: str, path: str, op: dict[str, Any]) -> Any:
    url, params = _build_request(path, op)
    kwargs: dict[str, Any] = {"params": params}
    if op["operationId"] in BODIES:
        kwargs["json"] = BODIES[op["operationId"]][1]
    return client.request(method, url, **kwargs)


def test_every_spec_endpoint_is_present() -> None:
    expected = {
        ("POST", "/api/repos"),
        ("GET", "/api/repos"),
        ("GET", "/api/repos/{repo_id}"),
        ("DELETE", "/api/repos/{repo_id}"),
        ("POST", "/api/repos/{repo_id}/refresh"),
        ("GET", "/api/jobs/{job_id}"),
        ("GET", "/api/jobs/{job_id}/events"),
        ("GET", "/api/repos/{repo_id}/tree"),
        ("GET", "/api/repos/{repo_id}/file"),
        ("GET", "/api/repos/{repo_id}/definition"),
        ("GET", "/api/repos/{repo_id}/references"),
        ("GET", "/api/repos/{repo_id}/symbols"),
        ("GET", "/api/repos/{repo_id}/symbols/{symbol_id}"),
        ("GET", "/api/repos/{repo_id}/graph"),
        ("GET", "/api/repos/{repo_id}/callpaths"),
        ("GET", "/api/repos/{repo_id}/callgraph"),
        ("GET", "/api/repos/{repo_id}/metrics"),
        ("GET", "/api/repos/{repo_id}/impact"),
        ("GET", "/api/repos/{repo_id}/search"),
        ("POST", "/api/repos/{repo_id}/ask"),
        ("POST", "/api/repos/{repo_id}/consent"),
        ("POST", "/api/repos/{repo_id}/explain"),
        ("POST", "/api/repos/{repo_id}/saved-answers"),
        ("GET", "/api/repos/{repo_id}/saved-answers"),
        ("DELETE", "/api/repos/{repo_id}/saved-answers/{answer_id}"),
        ("GET", "/api/repos/{repo_id}/overview"),
        ("GET", "/api/repos/{repo_id}/architecture"),
        ("GET", "/api/repos/{repo_id}/git/hotspots"),
        ("GET", "/api/repos/{repo_id}/git/history"),
        ("GET", "/api/repos/{repo_id}/git/cochange"),
        ("GET", "/api/repos/{repo_id}/git/activity"),
        ("GET", "/api/repos/{repo_id}/learning"),
        ("POST", "/api/repos/{repo_id}/learning/progress"),
        ("GET", "/api/repos/{repo_id}/interview"),
        ("POST", "/api/repos/{repo_id}/interview/rating"),
        ("POST", "/api/repos/{repo_id}/interview/grade"),
        ("GET", "/api/repos/{repo_id}/export"),
        ("GET", "/api/settings"),
        ("PUT", "/api/settings"),
        ("GET", "/api/providers"),
        ("GET", "/api/languages"),
        ("GET", "/api/usage"),
    }
    assert {(m, p) for m, p, _ in OPERATIONS} == expected


def test_operation_ids_unique() -> None:
    assert len(OP_IDS) == len(set(OP_IDS))


def test_every_body_operation_has_an_example() -> None:
    with_body = {op["operationId"] for _, _, op in OPERATIONS if "requestBody" in op}
    assert with_body == set(BODIES)


@pytest.mark.parametrize("op_id", sorted(BODIES))
def test_body_examples_validate(op_id: str) -> None:
    model, body = BODIES[op_id]
    TypeAdapter(model).validate_python(body)


STUB_OPS = [o for o in OPERATIONS if o[2]["operationId"] in PHASE2_STUBS]
# create_repo is excluded: its example body is a URL and would start a clone; the repo
# tests import local fixture directories instead.
IMPLEMENTED_OPS = [
    o
    for o in OPERATIONS
    if o[2]["operationId"] not in PHASE2_STUBS and o[2]["operationId"] != "create_repo"
]


def test_stub_list_is_current() -> None:
    assert set(OP_IDS) >= PHASE2_STUBS


def test_frontend_phase2_mock_list_matches_stubs() -> None:
    """The frontend marks which MSW handlers stand in for 501 endpoints; keep it in step."""
    import json

    listed = Path(__file__).resolve().parent.parent / "frontend/src/mocks/phase2-operations.json"
    assert set(json.loads(listed.read_text("utf-8"))["operations"]) == PHASE2_STUBS


@pytest.mark.parametrize(
    ("method", "path", "op"), STUB_OPS, ids=[o[2]["operationId"] for o in STUB_OPS]
)
def test_stub_returns_501_problem(
    client: TestClient, method: str, path: str, op: dict[str, Any]
) -> None:
    resp = _call(client, method, path, op)
    assert resp.status_code == 501, resp.text
    assert resp.headers["content-type"].startswith("application/problem+json")
    body = resp.json()
    assert body["status"] == 501
    assert body["type"].endswith("/not-implemented")
    assert body["operation"] == op["operationId"]
    assert body["phase"] == "Phase 2"
    assert "not implemented yet" in body["detail"]


@pytest.mark.parametrize(
    ("method", "path", "op"), IMPLEMENTED_OPS, ids=[o[2]["operationId"] for o in IMPLEMENTED_OPS]
)
def test_implemented_route_answers_without_data(
    client: TestClient, method: str, path: str, op: dict[str, Any]
) -> None:
    resp = _call(client, method, path, op)
    if op["operationId"] in GLOBAL_OK:
        assert resp.status_code == 200, resp.text
        return
    assert resp.status_code == 404, resp.text
    assert resp.headers["content-type"].startswith("application/problem+json")
    slug = "job-not-found" if "/jobs/" in path else "repo-not-found"
    assert resp.json()["type"].endswith(f"/{slug}")


@pytest.mark.parametrize(("method", "path", "op"), OPERATIONS, ids=OP_IDS)
def test_session_required(
    anon_client: TestClient, method: str, path: str, op: dict[str, Any]
) -> None:
    resp = _call(anon_client, method, path, op)
    assert resp.status_code == 401
    assert resp.headers["content-type"].startswith("application/problem+json")


def test_wrong_session_token_rejected(anon_client: TestClient) -> None:
    anon_client.cookies.set("codeatlas_session", "wrong")
    assert anon_client.get("/api/repos").status_code == 401


@pytest.mark.parametrize("host", ["evil.example", "127.0.0.1.evil.example", "", "10.0.0.5"])
def test_foreign_host_rejected(client: TestClient, host: str) -> None:
    resp = client.get("/api/repos", headers={"host": host})
    assert resp.status_code == 400
    assert resp.json()["type"].endswith("/invalid-host")


@pytest.mark.parametrize("host", ["127.0.0.1", "localhost:5173", "[::1]:8765"])
def test_loopback_hosts_accepted(client: TestClient, host: str) -> None:
    assert client.get("/api/repos", headers={"host": host}).status_code == 200


def test_extra_host_only_when_configured(tmp_path: Path) -> None:
    app = create_app(
        AppConfig(home=tmp_path), session_token="t", extra_allowed_hosts=["codeatlas.lan"]
    )
    with TestClient(app, base_url="http://codeatlas.lan") as c:
        c.cookies.set("codeatlas_session", "t")
        assert c.get("/api/repos").status_code == 200


def test_no_cors_headers(client: TestClient) -> None:
    resp = client.options(
        "/api/repos",
        headers={"origin": "http://evil.example", "access-control-request-method": "GET"},
    )
    assert "access-control-allow-origin" not in resp.headers


def test_validation_error_is_problem_without_input_echo(client: TestClient) -> None:
    resp = client.post("/api/repos", json={"url": "https://x.test/a", "path": "/secret/dir"})
    assert resp.status_code == 422
    body = resp.json()
    assert body["type"].endswith("/validation")
    assert "exactly one" in body["detail"]
    assert "/secret/dir" not in resp.text


@pytest.mark.parametrize("bad", ["UPPER", "-x", "a" * 81])
def test_bad_repo_id_rejected(client: TestClient, bad: str) -> None:
    resp = client.get(f"/api/repos/{bad}")
    assert resp.status_code == 422


def test_graph_bounds_enforced(client: TestClient) -> None:
    base = "/api/repos/taskboard-1a2b3c4d/graph"
    assert client.get(base, params={"depth": 5}).status_code == 422
    assert client.get(base, params={"max_nodes": 2001}).status_code == 422
    assert client.get(base, params={"focus": "nonsense"}).status_code == 422


def test_unknown_route_is_problem(client: TestClient) -> None:
    resp = client.get("/api/nope")
    assert resp.status_code == 404
    assert resp.headers["content-type"].startswith("application/problem+json")


def test_openapi_error_media_types() -> None:
    for _, _, op in OPERATIONS:
        for code, response in op["responses"].items():
            content = response.get("content", {})
            if int(code) >= 400:
                assert set(content) == {"application/problem+json"}, (op["operationId"], code)
            assert "HTTPValidationError" not in str(content)


def test_openapi_sse_media_types() -> None:
    for op_id in ("job_events", "ask"):
        op = next(o for _, _, o in OPERATIONS if o["operationId"] == op_id)
        assert set(op["responses"]["200"]["content"]) == {"text/event-stream"}
        assert "x-codeatlas-sse" not in op


def test_no_input_output_schema_split() -> None:
    names = SCHEMA["components"]["schemas"]
    assert not [n for n in names if n.endswith(("-Input", "-Output"))]


def test_session_scheme_declared(app: FastAPI) -> None:
    schemes = app.openapi()["components"]["securitySchemes"]
    assert schemes["SessionCookie"] == {
        "type": "apiKey",
        "in": "cookie",
        "name": "codeatlas_session",
        "description": "Per-process session token, issued by `codeatlas serve`.",
    }


def test_create_app_requires_token() -> None:
    with pytest.raises(ValueError, match="session_token"):
        create_app(session_token="")


def test_app_fixture_isolated(app: FastAPI) -> None:
    assert app.state.session_token == "test-session-token"


def test_committed_openapi_is_current() -> None:
    """frontend/src/api/openapi.json must match the app; run `make api` after API changes."""
    import json

    committed = Path(__file__).resolve().parent.parent / "frontend" / "src" / "api" / "openapi.json"
    assert json.loads(committed.read_text("utf-8")) == SCHEMA, "run `make api` and commit"
