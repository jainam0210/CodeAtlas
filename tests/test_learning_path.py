"""SPEC §13: the ten-stage learning path, graph quizzes and exercises checked server-side,
AI quiz questions and walkthroughs (Mock provider), interview bank, ratings, weak areas
and AI grading."""

from __future__ import annotations

from collections.abc import Iterator
from typing import Any

import pytest
from conftest import TEST_TOKEN
from fastapi import FastAPI
from fastapi.testclient import TestClient
from helpers import copy_fixture, init_git

from codeatlas.ai.providers.mock import MockProvider
from codeatlas.config import AppConfig
from codeatlas.server.app import create_app
from codeatlas.server.security import SESSION_COOKIE

STAGE_KEYS = [
    "purpose",
    "stack",
    "entry_points",
    "major_components",
    "core_domain",
    "execution_paths",
    "persistence_integrations",
    "testing_errors",
    "algorithms",
    "tradeoffs",
]


@pytest.fixture(scope="module")
def env(tmp_path_factory: pytest.TempPathFactory) -> Iterator[tuple[TestClient, FastAPI, str]]:
    base = tmp_path_factory.mktemp("learn")
    root = copy_fixture("pyshop", base / "src")
    (root / "shop" / "errors.py").write_text(
        '"""Errors."""\n\n\nclass PricingError(Exception):\n    """Bad price."""\n'
    )
    init_git(root, "initial import", "2026-01-05T12:00:00Z")
    app = create_app(AppConfig(home=base / "home"), session_token=TEST_TOKEN)
    with TestClient(app, base_url="http://127.0.0.1:8765") as client:
        client.cookies.set(SESSION_COOKIE, TEST_TOKEN)
        resp = client.post("/api/repos", json={"path": str(root)})
        assert resp.status_code == 202, resp.text
        assert app.state.services.jobs.join(timeout=120)
        yield client, app, resp.json()["repo"]["id"]


def learning(client: TestClient, repo: str, **params: Any) -> dict[str, Any]:
    resp = client.get(f"/api/repos/{repo}/learning", params=params)
    assert resp.status_code == 200, resp.text
    return resp.json()  # type: ignore[no-any-return]


def progress(client: TestClient, repo: str, **body: Any) -> Any:
    return client.post(f"/api/repos/{repo}/learning/progress", json=body)


def stage(body: dict[str, Any], key: str) -> dict[str, Any]:
    return next(s for s in body["stages"] if s["key"] == key)


def test_ten_stage_skeleton(env: tuple[TestClient, FastAPI, str]) -> None:
    client, _, repo = env
    body = learning(client, repo)
    assert [s["key"] for s in body["stages"]] == STAGE_KEYS
    assert [s["order"] for s in body["stages"]] == list(range(1, 11))
    assert body["ai_status"] == "not_requested"
    assert body["level"] == "beginner"
    assert len(body["commit"]) == 40
    for s in body["stages"]:
        assert s["id"] == f"stage:{s['key']}"
        assert s["objectives"]
        assert s["status"] == "not_started"
        assert s["walkthrough_cached"] == {"beginner": False, "technical": False}
    purpose = stage(body, "purpose")
    assert purpose["reading_order"][0]["path"] == "README.md"
    entry = stage(body, "entry_points")
    entry_paths = [r["path"] for r in entry["reading_order"]]
    assert {"shop/api.py", "shop/cli.py"} <= set(entry_paths)
    assert {k["qualified_name"] for k in entry["key_symbols"]} >= {"shop.api.get_order"}
    stack = stage(body, "stack")
    assert "pyproject.toml" in [r["path"] for r in stack["reading_order"]]
    concepts = {c["name"]: c for c in stack["prerequisites"]}
    assert concepts["HTTP request handling"]["general_knowledge"] is True
    assert "fastapi" in concepts["Dependency injection"]["triggered_by"]
    paths = stage(body, "execution_paths")["call_paths"]
    assert paths
    assert paths[0]["edges"][0]["type"] == "calls"
    errors = stage(body, "testing_errors")
    assert "shop.errors.PricingError" in {k["qualified_name"] for k in errors["key_symbols"]}
    ids = [q["id"] for s in body["stages"] for q in s["quizzes"]]
    ids += [e["id"] for s in body["stages"] for e in s["exercises"]]
    assert len(ids) == len(set(ids))
    assert body["total_items"] == 10 + len(ids)
    assert learning(client, repo) == body  # deterministic


def test_reading_order_never_lists_secret_or_config_files_as_code(
    env: tuple[TestClient, FastAPI, str],
) -> None:
    client, _, repo = env
    body = learning(client, repo)
    every = [r["path"] for s in body["stages"] for r in s["reading_order"]]
    assert ".env" not in every
    core = [r["path"] for r in stage(body, "core_domain")["reading_order"]]
    assert core
    assert all(p.endswith(".py") for p in core)
    # Entry points come first in the global order; inside one subsystem files follow
    # PageRank, so the widely imported models module precedes the services using it.
    assert core.index("shop/models.py") < core.index("shop/services.py")


def test_graph_quiz_checked_server_side(env: tuple[TestClient, FastAPI, str]) -> None:
    client, _, repo = env
    body = learning(client, repo)
    quizzes = [q for s in body["stages"] for q in s["quizzes"]]
    assert quizzes
    assert {q["origin"] for q in quizzes} == {"graph"}
    calls = next(q for q in quizzes if q["id"].startswith("quiz:calls:"))
    assert all("correct" not in o for o in calls["options"])  # no answer key sent
    assert calls["evidence"][0]["path"].endswith(".py")
    wrong = progress(client, repo, item_id=calls["id"], kind="quiz", answer=["file:999999"])
    assert wrong.status_code == 200
    result = wrong.json()
    assert result["correct"] is False
    assert result["status"] == "incorrect"
    assert result["score"] == 0.0
    right = progress(client, repo, item_id=calls["id"], kind="quiz", answer=result["expected"])
    assert right.json()["correct"] is True
    assert right.json()["evidence"]
    after = learning(client, repo)
    assert after["item_progress"][calls["id"]]["status"] == "correct"
    assert after["completed_items"] == 1
    endpoint_q = next((q for q in quizzes if q["id"].startswith("quiz:endpoint:")), None)
    assert endpoint_q is not None
    assert any(o["text"].startswith(("GET ", "POST ")) for o in endpoint_q["options"])


def test_exercises_checked_against_the_graph(env: tuple[TestClient, FastAPI, str]) -> None:
    client, _, repo = env
    body = learning(client, repo)
    exercises = {e["kind"]: e for s in body["stages"] for e in s["exercises"]}
    assert {"trace", "locate", "predict_impact"} <= set(exercises)
    trace = exercises["trace"]
    bad = progress(client, repo, item_id=trace["id"], kind="exercise", answer=["nonsense"]).json()
    assert bad["correct"] is False
    good = progress(client, repo, item_id=trace["id"], kind="exercise", answer=bad["expected"])
    assert good.json()["correct"] is True
    # Qualified names are accepted as well as node ids.
    impact = exercises["predict_impact"]
    first = progress(client, repo, item_id=impact["id"], kind="exercise", answer=["x"]).json()
    expected = first["expected"]
    assert first["score"] == 0.0
    partial = progress(
        client,
        repo,
        item_id=impact["id"],
        kind="exercise",
        answer=[*expected[:1], "pyproject.toml"],
    ).json()
    assert partial["correct"] is False
    assert partial["score"] == round(1 / (len(expected) + 1), 4)
    full = progress(client, repo, item_id=impact["id"], kind="exercise", answer=expected).json()
    assert (full["correct"], full["score"]) == (True, 1.0)
    invented = progress(
        client, repo, item_id=impact["id"], kind="exercise", answer=[*expected, "invented.py"]
    ).json()
    assert invented["correct"] is False
    assert invented["score"] == round(len(expected) / (len(expected) + 1), 4)
    locate = exercises["locate"]
    loc = progress(client, repo, item_id=locate["id"], kind="exercise", answer=["?"]).json()
    ok = progress(client, repo, item_id=locate["id"], kind="exercise", answer=loc["expected"])
    assert ok.json()["correct"] is True


def test_progress_validation(env: tuple[TestClient, FastAPI, str]) -> None:
    client, _, repo = env
    resp = progress(client, repo, item_id="stage:purpose", kind="stage", status="completed")
    assert resp.status_code == 200
    assert resp.json()["status"] == "completed"
    assert stage(learning(client, repo), "purpose")["status"] == "completed"
    assert (
        progress(client, repo, item_id="stage:nope", kind="stage", status="completed").status_code
        == 404
    )
    assert (
        progress(client, repo, item_id="stage:purpose", kind="stage", status="correct").status_code
        == 422
    )
    assert progress(client, repo, item_id="quiz:calls:1", kind="quiz").status_code == 422
    assert (
        progress(client, repo, item_id="quiz:bogus:1", kind="quiz", answer=["a"]).status_code == 404
    )
    assert progress(
        client, repo, item_id="ex:trace:1:2", kind="exercise", answer=["a"]
    ).status_code in (200, 404)
    assert (
        progress(client, repo, item_id="iv:testing", kind="interview", answer=["a"]).status_code
        == 422
    )


def test_ai_quiz_and_walkthrough(
    env: tuple[TestClient, FastAPI, str], mock_provider: MockProvider
) -> None:
    client, _, repo = env
    client.put("/api/settings", json={"ai": {"provider": "groq"}})  # no key in tests
    no_ai = learning(client, repo, ai="true")
    assert no_ai["ai_status"] == "no_provider"
    client.put("/api/settings", json={"ai": {"provider": "mock"}})
    client.post(f"/api/repos/{repo}/consent", json={"granted": True, "provider": "mock"})
    try:
        body = learning(client, repo, ai="true", level="technical")
        assert body["ai_status"] == "ready", body["ai_error"]
        ai_qs = [q for s in body["stages"] for q in s["quizzes"] if q["origin"] == "ai"]
        assert ai_qs
        assert ai_qs[0]["evidence"]
        q = ai_qs[0]
        wrong = progress(client, repo, item_id=q["id"], kind="quiz", answer=["o2"]).json()
        assert wrong["correct"] is False
        assert wrong["expected"] == ["o0"]
        assert (
            progress(
                client, repo, item_id="quiz:ai:technical:9", kind="quiz", answer=["o0"]
            ).status_code
            == 404
        )

        client.put(
            "/api/settings",
            json={"ai": {"models": {"mock": {"answer": "new-model", "fast": "mock-fast"}}}},
        )
        new = learning(client, repo, ai="true", level="technical")
        replacement = next(
            quiz for stage in new["stages"] for quiz in stage["quizzes"] if quiz["origin"] == "ai"
        )
        assert replacement["id"] != q["id"]
        assert replacement["id"] not in new["item_progress"]
        assert (
            progress(client, repo, item_id=q["id"], kind="quiz", answer=["o0"]).status_code == 404
        )
        client.put(
            "/api/settings",
            json={"ai": {"models": {"mock": {"answer": "mock-answer", "fast": "mock-fast"}}}},
        )

        walk = client.post(
            f"/api/repos/{repo}/explain",
            json={"stage_id": "stage:core_domain", "level": "beginner"},
        ).json()
        assert walk["ai_status"] == "ready"
        assert walk["target"] == "Core domain logic"
        assert "Reading order" in mock_provider.payloads[-1].text()
        cached = stage(learning(client, repo), "core_domain")["walkthrough_cached"]
        assert cached == {"beginner": True, "technical": False}
        assert (
            client.post(f"/api/repos/{repo}/explain", json={"stage_id": "stage:x"}).status_code
            == 404
        )
    finally:
        client.post(f"/api/repos/{repo}/consent", json={"granted": False})
        client.put("/api/settings", json={"ai": {"provider": "groq"}})  # keyless: AI unavailable


def test_interview_bank_ratings_and_weak_areas(env: tuple[TestClient, FastAPI, str]) -> None:
    client, _, repo = env
    body = client.get(f"/api/repos/{repo}/interview").json()
    qs = {q["category"]: q for q in body["questions"]}
    assert len(qs) == 16
    assert body["ai_status"] == "not_requested"
    api = qs["api_design"]
    assert api["established"] is True
    assert "GET /orders/{order_id}" in api["deterministic_answer"]
    assert api["evidence"][0]["path"] == "shop/api.py"
    assert api["related_stage"] == "execution_paths"
    assert api["followups"]
    tech = qs["technology_choices"]
    assert "FastAPI" in tech["deterministic_answer"]
    conc = qs["concurrency"]
    assert conc["established"] is False
    assert conc["deterministic_answer"].startswith("Not established by the code")
    assert conc["evidence"] == []
    assert qs["error_handling"]["established"] is True
    only = client.get(f"/api/repos/{repo}/interview", params={"category": "testing"}).json()
    assert [q["category"] for q in only["questions"]] == ["testing"]

    for qid, rating in (("iv:api_design", 2), ("iv:testing", 5), ("iv:architecture", 3)):
        resp = client.post(
            f"/api/repos/{repo}/interview/rating", json={"question_id": qid, "rating": rating}
        )
        assert resp.status_code == 200
        assert resp.json()["rating"] == rating
    assert (
        client.post(
            f"/api/repos/{repo}/interview/rating", json={"question_id": "iv:x", "rating": 2}
        ).status_code
        == 404
    )
    assert (
        client.post(
            f"/api/repos/{repo}/interview/rating", json={"question_id": "iv:testing", "rating": 9}
        ).status_code
        == 422
    )
    body = client.get(f"/api/repos/{repo}/interview").json()
    weak = body["weak_areas"]
    assert [w["category"] for w in weak] == ["api_design", "architecture"]
    assert weak[0]["average_rating"] == 2.0
    assert weak[0]["related_stages"] == ["execution_paths"]
    assert "shop/api.py" in weak[0]["related_files"]
    rated = {q["id"]: q["last_rating"] for q in body["questions"]}
    assert rated["iv:testing"] == 5
    filtered = client.get(f"/api/repos/{repo}/interview", params={"category": "testing"}).json()
    assert [w["category"] for w in filtered["weak_areas"]] == ["api_design", "architecture"]


def test_interview_ai_answers_and_grading(
    env: tuple[TestClient, FastAPI, str], mock_provider: MockProvider
) -> None:
    client, _, repo = env
    grade = {"question_id": "iv:api_design", "answer_text": "It has two order endpoints."}
    client.put("/api/settings", json={"ai": {"provider": "groq"}})  # no key in tests
    assert client.post(f"/api/repos/{repo}/interview/grade", json=grade).status_code == 503
    client.put("/api/settings", json={"ai": {"provider": "mock"}})
    try:
        resp = client.post(f"/api/repos/{repo}/interview/grade", json=grade)
        assert resp.status_code == 403
        client.post(f"/api/repos/{repo}/consent", json={"granted": True, "provider": "mock"})
        body = client.get(f"/api/repos/{repo}/interview", params={"ai": "true"}).json()
        assert body["ai_status"] == "ready", body["ai_error"]
        answered = {q["id"]: q["answer"] for q in body["questions"]}
        assert answered["iv:api_design"]["provider"] == "mock"
        assert answered["iv:concurrency"] is None  # not established: not sent to the AI
        assert "iv:concurrency" not in mock_provider.payloads[-1].text()
        graded = client.post(f"/api/repos/{repo}/interview/grade", json=grade).json()
        assert graded["ai_status"] == "ready"
        assert graded["score"] == 3
        assert graded["rubric"][0]["citations"]
        assert graded["feedback"]["claims"]
        assert "<candidate_answer>" in mock_provider.payloads[-1].text()
        missing = client.post(
            f"/api/repos/{repo}/interview/grade", json={**grade, "question_id": "iv:nope"}
        )
        assert missing.status_code == 404
    finally:
        client.post(f"/api/repos/{repo}/consent", json={"granted": False})
        client.put("/api/settings", json={"ai": {"provider": "groq"}})  # keyless: AI unavailable
