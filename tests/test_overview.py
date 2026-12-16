"""SPEC §12: deterministic overview facts with evidence, plus a separately labelled,
cited AI interpretation of the overview and the architecture (Mock provider)."""

from __future__ import annotations

import json
from collections.abc import Iterator

import pytest
from conftest import TEST_TOKEN
from fastapi import FastAPI
from fastapi.testclient import TestClient
from helpers import copy_fixture, init_git

from codeatlas.ai.providers.mock import MockProvider
from codeatlas.config import AppConfig
from codeatlas.overview.facts import (
    plain_text,
    readme_paragraph,
    readme_sections,
    structure,
)
from codeatlas.overview.facts import test_directories as find_test_directories
from codeatlas.overview.frameworks import match_framework
from codeatlas.server.app import create_app
from codeatlas.server.security import SESSION_COOKIE

README = """# pyshop

[![build](https://ci.example/badge.svg)](https://ci.example)

<p align="center"><img src="logo.png"></p>

A **tiny** shop used by [CodeAtlas](https://example.com) tests. Orders are priced in
`shop/pricing.py`. <script>alert(1)</script>

## Installation

```bash
pip install -e .
```

## Usage

Run `pyshop --help` to see the commands.

## License

Not stated.
"""

MAKEFILE = """.PHONY: test lint
VAR := 1

test:
\tpytest -q

lint: test
\truff check .
"""


@pytest.fixture(scope="module")
def env(tmp_path_factory: pytest.TempPathFactory) -> Iterator[tuple[TestClient, FastAPI, str]]:
    base = tmp_path_factory.mktemp("overview")
    root = copy_fixture("pyshop", base / "src")
    (root / "README.md").write_text(README)
    (root / "Makefile").write_text(MAKEFILE)
    init_git(root, "initial import", "2026-01-05T12:00:00Z")
    app = create_app(AppConfig(home=base / "home"), session_token=TEST_TOKEN)
    with TestClient(app, base_url="http://127.0.0.1:8765") as client:
        client.cookies.set(SESSION_COOKIE, TEST_TOKEN)
        resp = client.post("/api/repos", json={"path": str(root)})
        assert resp.status_code == 202, resp.text
        assert app.state.services.jobs.join(timeout=120)
        yield client, app, resp.json()["repo"]["id"]


def test_readme_helpers() -> None:
    para, start, end = readme_paragraph(README)  # type: ignore[misc]
    assert para.startswith("A tiny shop used by CodeAtlas tests.")
    assert "<script>" not in para
    assert "**" not in para
    assert "](" not in para
    assert (start, end) == (7, 8)
    headings = [h for h, _, _ in readme_sections(README)]
    assert headings == ["pyshop", "Installation", "Usage", "License"]
    rst = "Title\n=====\n\nFirst paragraph\nof RST.\n\nSetup\n-----\n\nrun it\n"
    assert readme_paragraph(rst) == ("First paragraph of RST.", 4, 5)
    assert [h for h, _, _ in readme_sections(rst)] == ["Title", "Setup"]
    assert plain_text("see ![i](x.png) [docs](https://d)") == "see docs"


def test_structure_tests_and_frameworks() -> None:
    paths = ["README.md", "src/app/a.py", "src/app/b.py", "src/c.py", "tests/unit/test_a.py"]
    tree = structure(paths)
    assert [e.path for e in tree] == ["src", "tests", "README.md"]
    src = tree[0]
    assert src.files == 3
    assert [(c.path, c.kind, c.files) for c in src.children] == [
        ("src/app", "dir", 2),
        ("src/c.py", "file", 1),
    ]
    assert find_test_directories(["tests/unit/test_a.py", "tests/test_b.py", "pkg/x_test.go"]) == [
        "pkg",
        "tests",
    ]
    assert match_framework("FastAPI") == ("FastAPI", "web")
    assert match_framework("github.com/labstack/echo/v4") == ("Echo", "web")
    assert match_framework("org.springframework.web.bind") == ("Spring", "web")
    assert match_framework("leftpad") is None


def test_extracted_overview(env: tuple[TestClient, FastAPI, str]) -> None:
    client, _, repo = env
    body = client.get(f"/api/repos/{repo}/overview").json()
    assert body["ai_status"] == "not_requested"
    assert body["ai"] is None
    assert len(body["commit"]) == 40
    ex = body["extracted"]
    assert ex["description"].startswith("A tiny shop used by CodeAtlas tests.")
    assert ex["description_evidence"] == {
        "path": "README.md",
        "line": 7,
        "end_line": 8,
        "excerpt": None,
    }
    langs = {lang["language"]: lang for lang in ex["languages"]}
    assert langs["python"]["tier"] == "deep"
    assert abs(sum(lang["share"] for lang in ex["languages"]) - 1) < 0.01
    fws = {f["name"]: f for f in ex["frameworks"]}
    assert fws["FastAPI"]["category"] == "web"
    assert fws["FastAPI"]["version_spec"] == ">=0.110"
    assert fws["FastAPI"]["evidence"][0] == {
        "path": "pyproject.toml",
        "line": 4,
        "end_line": None,
        "excerpt": None,
    }
    assert fws["Requests"]["category"] == "http-client"
    assert {"shop", "tests"} <= {e["path"] for e in ex["structure"]}
    assert ex["major_modules"][0]["id"].startswith("subsystem:")
    assert any("static entry-point candidate" in f["reasons"] for f in ex["important_files"])
    kinds = {e["kind"] for e in ex["entry_points"]}
    assert {"project_script", "python_main"} <= kinds
    script = next(e for e in ex["entry_points"] if e["kind"] == "project_script")
    assert script["command"] == "shop.cli:main"
    assert {(e["method"], e["path"]) for e in ex["endpoints"]} >= {("GET", "/orders/{order_id}")}
    assert "pyproject.toml" in ex["config_files"]
    deps = {d["name"]: d for d in ex["external_dependencies"]}
    assert deps["requests"]["version_spec"] == "==2.32.3"
    assert ex["test_directories"] == ["tests"]
    builds = {(b["source"], b["title"]): b for b in ex["build_instructions"]}
    assert builds[("readme", "Installation")]["text"] == "pip install -e ."
    assert builds[("readme", "Usage")]["text"] == "Run pyshop --help to see the commands."
    assert builds[("makefile_target", "make test")]["text"] == "pytest -q"
    assert builds[("makefile_target", "make lint")]["evidence"]["line"] == 7
    assert ("readme", "License") not in builds
    assert ex["starting_points"][0]["reason"].startswith("Static entry-point candidate")


def test_ai_interpretation_is_separate_cited_and_cached(
    env: tuple[TestClient, FastAPI, str], mock_provider: MockProvider
) -> None:
    client, _, repo = env
    client.put("/api/settings", json={"ai": {"provider": "mock"}})
    try:
        no_consent = client.get(f"/api/repos/{repo}/overview", params={"ai": "true"}).json()
        assert no_consent["ai_status"] == "no_consent"
        assert no_consent["extracted"]["description"]  # facts never depend on AI
        assert mock_provider.payloads == []
        client.post(f"/api/repos/{repo}/consent", json={"granted": True, "provider": "mock"})
        body = client.get(f"/api/repos/{repo}/overview", params={"ai": "true"}).json()
        assert body["ai_status"] == "ready", body["ai_error"]
        ai = body["ai"]
        assert ai["purpose"]["citations"]
        assert ai["purpose"]["confidence"] in ("likely", "possible")
        assert ai["answer"]["provider"] == "mock"
        assert ai["not_enough_evidence"]
        prompt = mock_provider.payloads[0].text()
        assert "Static analysis facts" in prompt
        assert "FastAPI" in prompt
        again = client.get(f"/api/repos/{repo}/overview", params={"ai": "true"}).json()
        assert again["ai"]["answer"]["cached"] is True
        assert len(mock_provider.payloads) == 1

        arch = client.get(f"/api/repos/{repo}/architecture", params={"ai": "true"}).json()
        assert arch["ai_status"] == "ready"
        assert arch["ai"]["answer"]["claims"]
        assert "subsystem" in mock_provider.payloads[-1].text().lower()

        hostile = json.dumps(
            {
                "answer_markdown": "x",
                "claims": [],
                "insufficient_evidence": True,
                "missing": "Nothing establishes the purpose.",
                "purpose": {
                    "title": "Purpose ![t](https://evil.example/x)",
                    "text": "Unclear",
                    "confidence": "likely",
                    "citations": ["C42"],
                },
            }
        )
        mock_provider.script(hostile)
        arch = client.get(
            f"/api/repos/{repo}/architecture", params={"ai": "true", "group_depth": 1}
        ).json()
        assert arch["ai_status"] == "insufficient_evidence"
        purpose = arch["ai"]["purpose"]
        assert purpose["citations"] == []
        assert purpose["confidence"] == "possible"  # no valid evidence: never "likely"
        assert "evil.example" not in purpose["title"]
    finally:
        client.post(f"/api/repos/{repo}/consent", json={"granted": False})
        # null keeps the current value (SettingsUpdate semantics); a keyless provider
        # leaves AI unavailable for the next test.
        client.put("/api/settings", json={"ai": {"provider": "groq"}})


def test_overview_uses_indexed_evidence_and_labels_declarations(tmp_path) -> None:
    from codeatlas.graph.model import load_graph
    from codeatlas.indexing.pipeline import index_repository
    from codeatlas.learning.interview import Facts, build_questions
    from codeatlas.overview.facts import extract_overview
    from codeatlas.store import app_store
    from codeatlas.store.index_store import open_index

    root = tmp_path / "repo"
    root.mkdir()
    readme = root / "README.md"
    readme.write_text("Indexed description.\n")
    (root / "package.json").write_text('{"main":"missing.js","devDependencies":{"pg":"^1"}}')
    (root / "a.js").write_text('import { b } from "./b.js";\nimport { another } from "./b.js";\n')
    (root / "b.js").write_text("export const b = 1;\nexport const another = 2;\n")
    config = AppConfig(home=tmp_path / "data")
    with app_store.open_app(config.app_db) as conn:
        repo = app_store.create_repo(
            conn,
            repo_id="demo-00000000",
            name="demo",
            source_kind="local",
            source=str(root),
            local_path=str(root),
            branch=None,
        )
    with open_index(config.index_db(repo.id)) as conn:
        index_repository(conn, root, config, use_git=False)
        graph = load_graph(conn)
        overview = extract_overview(conn, graph, repo, group_depth=1)
        assert overview.description == "Indexed description."
        declaration = next(e for e in overview.entry_points if e.kind == "package_main")
        assert declaration.evidence.path == "package.json"
        assert declaration.target is None
        assert all("execution starts" not in s.reason for s in overview.starting_points)
        assert any(
            "imported by 1 file" in f.reasons for f in overview.important_files if f.path == "b.js"
        )
        pg = next(d for d in overview.external_dependencies if d.name == "pg")
        assert pg.declaration_scopes == ["devDependencies"]
        question = build_questions(Facts(overview, graph), {}, "database_design")[0].question
        assert question.established is False
        assert "Runtime data access is not established" in question.deterministic_answer
        assert not question.evidence  # the manifest edge has no exact source line

        readme.write_text("New unindexed description.\n")
        changed = extract_overview(conn, graph, repo, group_depth=1)
        assert changed.description is None
        assert changed.changed_evidence_files == ["README.md"]
