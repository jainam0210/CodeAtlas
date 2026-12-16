"""SPEC §14: Markdown and JSON exports for every kind. Citations are `path:lines@commit`,
untrusted text is inert, Mermaid diagram for dependencies, AI content only from the cache
(exports never call a provider)."""

from __future__ import annotations

import json
from collections.abc import Iterator
from typing import Any

import pytest
from conftest import TEST_TOKEN
from fastapi import FastAPI
from fastapi.testclient import TestClient
from helpers import copy_fixture, init_git
from pydantic import TypeAdapter

from codeatlas.ai.providers.mock import MockProvider
from codeatlas.config import AppConfig
from codeatlas.export.markdown import cite, code, esc
from codeatlas.server.app import create_app
from codeatlas.server.models.common import Citation, Evidence
from codeatlas.server.models.export import ExportEnvelope
from codeatlas.server.security import SESSION_COOKIE

KINDS = ["overview", "architecture", "dependencies", "learning", "interview", "saved_answers"]
HOSTILE_README = (
    "# shop\n\nA shop. <img src=x onerror=alert(1)> ![t](https://evil.example/p.png) "
    "[click](javascript:alert(1)) | table break\n"
)


@pytest.fixture(scope="module")
def env(tmp_path_factory: pytest.TempPathFactory) -> Iterator[tuple[TestClient, FastAPI, str]]:
    base = tmp_path_factory.mktemp("export")
    root = copy_fixture("pyshop", base / "src")
    (root / "README.md").write_text(HOSTILE_README)
    init_git(root, "initial import", "2026-01-05T12:00:00Z")
    app = create_app(AppConfig(home=base / "home"), session_token=TEST_TOKEN)
    with TestClient(app, base_url="http://127.0.0.1:8765") as client:
        client.cookies.set(SESSION_COOKIE, TEST_TOKEN)
        resp = client.post("/api/repos", json={"path": str(root)})
        assert resp.status_code == 202, resp.text
        assert app.state.services.jobs.join(timeout=120)
        yield client, app, resp.json()["repo"]["id"]


def export(client: TestClient, repo: str, kind: str, fmt: str) -> Any:
    resp = client.get(f"/api/repos/{repo}/export", params={"kind": kind, "format": fmt})
    assert resp.status_code == 200, resp.text
    assert f'filename="{repo}-{kind}.{fmt}"' in resp.headers["content-disposition"]
    return resp


def test_helpers_make_text_inert() -> None:
    assert esc("<b>x</b> [a](http://e) ![i](u) `c` | d") == (
        "&lt;b&gt;x&lt;/b&gt; \\[a\\](http://e) \\!\\[i\\](u) \\`c\\` \\| d"
    )
    assert code("a`b|c") == "`a'b\\|c`"
    c = Citation(id="C1", path="a.py", start_line=3, end_line=5, symbol=None, commit="abc")
    assert cite(c) == "`a.py:3-5@abc`"
    assert cite(Evidence(path="b.py", line=7), "def") == "`b.py:7@def`"
    assert cite(Evidence(path="c.toml")) == "`c.toml`"


@pytest.mark.parametrize("kind", KINDS)
def test_every_kind_exports_json_and_markdown(
    env: tuple[TestClient, FastAPI, str], kind: str
) -> None:
    client, _, repo = env
    body = export(client, repo, kind, "json").json()
    TypeAdapter(ExportEnvelope).validate_python(body)  # matches the published schema
    assert body["kind"] == kind
    assert len(body["commit"]) == 40
    md = export(client, repo, kind, "md")
    assert md.headers["content-type"].startswith("text/markdown")
    text = md.text
    assert text.startswith("# ")
    assert "<img" not in text
    assert "](javascript" not in text
    assert "](https://evil" not in text


def test_overview_markdown_content(env: tuple[TestClient, FastAPI, str]) -> None:
    client, _, repo = env
    text = export(client, repo, "overview", "md").text
    commit = export(client, repo, "overview", "json").json()["commit"]
    assert "## Extracted from the repository" in text
    assert "## AI interpretation (inferred, not extracted)" in text
    assert "not generated yet" in text
    assert "<img" not in text  # README HTML is dropped from the extracted description
    assert "](javascript" not in text
    assert "](https://evil" not in text
    assert f"`pyproject.toml:4@{commit}`" in text  # framework evidence citation
    assert "FastAPI (web" in text


def test_dependencies_markdown_has_mermaid(env: tuple[TestClient, FastAPI, str]) -> None:
    client, _, repo = env
    text = export(client, repo, "dependencies", "md").text
    block = text.split("```mermaid\n", 1)[1].split("```", 1)[0]
    assert block.startswith("graph LR")
    assert '["shop/services.py"]' in block
    assert "-->" in block or "-.->" in block
    nodes = [line for line in block.splitlines() if line.strip().startswith("n") and "[" in line]
    assert 0 < len(nodes) <= 30


def test_normalized_is_json_only(env: tuple[TestClient, FastAPI, str]) -> None:
    client, _, repo = env
    resp = client.get(f"/api/repos/{repo}/export", params={"kind": "normalized", "format": "md"})
    assert resp.status_code == 422
    assert "JSON only" in resp.json()["detail"]


def test_ai_content_only_from_cache(
    env: tuple[TestClient, FastAPI, str], mock_provider: MockProvider
) -> None:
    client, _, repo = env
    client.put("/api/settings", json={"ai": {"provider": "mock"}})
    client.post(f"/api/repos/{repo}/consent", json={"granted": True, "provider": "mock"})
    try:
        before = export(client, repo, "overview", "json").json()
        assert before["payload"]["ai_status"] == "not_requested"
        assert mock_provider.payloads == []  # export never calls the provider
        client.get(f"/api/repos/{repo}/overview", params={"ai": "true"})
        client.post(f"/api/repos/{repo}/explain", json={"stage_id": "stage:purpose"})
        client.get(f"/api/repos/{repo}/interview", params={"ai": "true"})
        calls = len(mock_provider.payloads)
        after = export(client, repo, "overview", "json").json()["payload"]
        assert after["ai_status"] == "ready"
        assert after["ai"]["answer"]["cached"] is True
        overview_md = export(client, repo, "overview", "md").text
        assert "not generated yet" not in overview_md
        assert "AI answer from mock / mock-answer" in overview_md
        learning_md = export(client, repo, "learning", "md").text
        assert "### AI walkthrough (inferred, cached)" in learning_md
        interview = export(client, repo, "interview", "json").json()["payload"]
        assert interview["ai_status"] == "ready"
        assert any(q["answer"] for q in interview["questions"])
        assert "### Suggested answer (AI, cached)" in export(client, repo, "interview", "md").text
        assert len(mock_provider.payloads) == calls  # still no provider calls

        ask = client.post(f"/api/repos/{repo}/ask", json={"question": "How are orders priced?"})
        final = json.loads(ask.text.strip().split("\n\n")[-1].split("data: ", 1)[1])
        client.post(
            f"/api/repos/{repo}/saved-answers",
            json={
                "question": "How are orders priced?",
                "answer": final["answer"],
                "save_proof": final["save_proof"],
            },
        )
        saved = export(client, repo, "saved_answers", "md").text
        assert "## How are orders priced?" in saved
        assert f"@{after['commit']}`" in saved  # claims keep path:lines@commit citations
    finally:
        client.post(f"/api/repos/{repo}/consent", json={"granted": False})
        client.put("/api/settings", json={"ai": {"provider": "groq"}})


def test_markdown_export_keeps_inline_values_and_multiline_blocks_inert() -> None:
    from markdown_it import MarkdownIt

    from codeatlas.export.markdown import fenced_text

    value = "line one\n\n![example](https://example.invalid/picture.png) | edge\n~~~\nlast"
    table = f"| Value |\n| --- |\n| {code(value)} |\n"
    rendered = (
        MarkdownIt("commonmark")
        .enable("table")
        .render(table + "\n" + "\n".join(fenced_text(value)))
    )
    assert "<img" not in rendered
    assert "<td><code>" in rendered
    assert '<pre><code class="language-text">' in rendered
    assert "last" in rendered


def test_insufficient_interpretation_status_and_learning_evidence_match_api(
    env: tuple[TestClient, FastAPI, str],
    mock_provider: MockProvider,
) -> None:
    client, _, repo = env
    client.put(
        "/api/settings",
        json={
            "ai": {
                "provider": "mock",
                "models": {"mock": {"answer": "mock-insufficient-export", "fast": "mock-fast"}},
            }
        },
    )
    client.post(f"/api/repos/{repo}/consent", json={"granted": True, "provider": "mock"})
    try:
        mock_provider.script(
            json.dumps(
                {
                    "answer_markdown": "The available source is limited.",
                    "insufficient_evidence": True,
                    "patterns": [
                        {
                            "title": "Unknown pattern",
                            "text": "Possible",
                            "confidence": "possible",
                            "citations": ["C999"],
                        }
                    ],
                }
            )
        )
        api = client.get(f"/api/repos/{repo}/overview", params={"ai": "true"}).json()
        payload = export(client, repo, "overview", "json").json()["payload"]
        assert api["ai_status"] == payload["ai_status"] == "insufficient_evidence"
        assert api["ai"]["patterns"] == payload["ai"]["patterns"]
        assert payload["ai"]["patterns"][0]["supported"] is False
        assert "Unknown pattern** (unsupported)" in export(client, repo, "overview", "md").text
        learn_api = client.get(f"/api/repos/{repo}/learning").json()
        learn_md = export(client, repo, "learning", "md").text
        evidence = next(
            q["evidence"][0] for s in learn_api["stages"] for q in s["quizzes"] if q["evidence"]
        )
        assert cite(Citation.model_validate(evidence)) in learn_md
    finally:
        client.post(f"/api/repos/{repo}/consent", json={"granted": False})
        client.put(
            "/api/settings",
            json={
                "ai": {
                    "provider": "groq",
                    "models": {"mock": {"answer": "mock-answer", "fast": "mock-fast"}},
                }
            },
        )
