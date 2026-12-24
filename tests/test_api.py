"""Phase 1 API behaviour end to end: import a fixture through ``POST /api/repos``, let the
job run, then exercise every implemented route."""

from __future__ import annotations

import json
import os
import shlex
import signal
import socket
import sqlite3
import subprocess
import sys
import threading
from collections.abc import Iterator
from contextlib import ExitStack
from pathlib import Path
from typing import Any

import pytest
from conftest import TEST_TOKEN
from fastapi import FastAPI
from fastapi.testclient import TestClient
from helpers import HashEmbedder, commit_all, copy_fixture, init_git, read_until

from codeatlas.config import AppConfig
from codeatlas.indexing import jobs as jobs_mod
from codeatlas.server.app import create_app, dev_app
from codeatlas.server.security import ORIGIN_PROOF_HEADER, SESSION_COOKIE
from codeatlas.store import app_store


def wait(app: FastAPI) -> None:
    assert app.state.services.jobs.join(timeout=120), "indexing job did not finish"


def import_path(client: TestClient, app: FastAPI, root: Path) -> dict[str, Any]:
    resp = client.post("/api/repos", json={"path": str(root)})
    assert resp.status_code == 202, resp.text
    body = resp.json()
    assert body["job"]["status"] in ("queued", "running", "succeeded")
    wait(app)
    return body  # type: ignore[no-any-return]


@pytest.fixture(scope="module")
def env(
    tmp_path_factory: pytest.TempPathFactory,
) -> Iterator[tuple[TestClient, FastAPI, str, Path]]:
    base = tmp_path_factory.mktemp("api")
    root = copy_fixture("pyshop", base / "src")
    init_git(root, "initial import", "2026-01-05T12:00:00Z")
    app = create_app(AppConfig(home=base / "home"), session_token=TEST_TOKEN)
    with TestClient(app, base_url="http://127.0.0.1:8765") as client:
        client.cookies.set(SESSION_COOKIE, TEST_TOKEN)
        body = import_path(client, app, root)
        yield client, app, body["repo"]["id"], root


def sym_id(client: TestClient, repo: str, qn: str) -> int:
    page = client.get(f"/api/repos/{repo}/symbols", params={"q": qn}).json()
    return next(i["id"] for i in page["items"] if i["qualified_name"] == qn)


def test_repo_lifecycle(env: tuple[TestClient, FastAPI, str, Path]) -> None:
    client, _, repo, root = env
    listed = client.get("/api/repos").json()
    assert [r["id"] for r in listed] == [repo]
    detail = client.get(f"/api/repos/{repo}").json()
    assert detail["status"] == "ready"
    assert detail["source_kind"] == "local"
    assert detail["local_path"] == str(root.resolve())
    assert detail["stats"]["files"] > 10
    assert detail["stats"]["symbols"] > 10
    assert detail["capabilities"]["git"] is True
    assert detail["capabilities"]["git_last_commit"] == detail["head_commit"]
    assert detail["capabilities"]["semantic_search"] is True
    assert detail["capabilities"]["semantic_reason"] is None
    assert detail["default_branch"] == "main"  # local git repo: the checked-out branch
    assert detail["last_run"]["status"] == "succeeded"
    if Path("/proc/self/statm").exists():
        assert detail["last_run"]["peak_process_tree_rss_mb"] > 0
    assert detail["active_job_id"] is None
    langs = {s["language"] for s in detail["stats"]["languages"]}
    assert {"python", "markdown"} <= langs


def test_duplicate_and_rejected_imports(env: tuple[TestClient, FastAPI, str, Path]) -> None:
    client, _, repo, root = env
    dup = client.post("/api/repos", json={"path": str(root)})
    assert dup.status_code == 409
    assert dup.json()["repo_id"] == repo
    cs = client.post("/api/repos", json={"url": "https://my-space-x1.github.dev/"})
    assert cs.status_code == 422
    body = cs.json()
    assert body["type"].endswith("/codespace-url")
    assert len(body["routes"]) == 2
    bad = client.post("/api/repos", json={"url": "file:///etc"})
    assert bad.status_code == 422
    assert bad.json()["type"].endswith("/unsupported-scheme")
    missing = client.post("/api/repos", json={"path": "/definitely/not/here"})
    assert missing.status_code == 422
    assert missing.json()["type"].endswith("/path-not-found")


def test_job_and_events(env: tuple[TestClient, FastAPI, str, Path]) -> None:
    client, app, repo, _ = env
    job = client.post(f"/api/repos/{repo}/refresh").json()["job"]
    assert job["kind"] == "incremental"
    wait(app)
    done = client.get(f"/api/jobs/{job['id']}").json()
    assert done["status"] == "succeeded"
    assert done["files_modified"] == 0
    assert done["phases"] == ["discover", "parse", "git", "resolve", "analyze", "chunk", "embed"]
    with client.stream("GET", f"/api/jobs/{job['id']}/events") as resp:
        assert resp.headers["content-type"].startswith("text/event-stream")
        text = "".join(resp.iter_text())
    events = [line[len("event: ") :] for line in text.splitlines() if line.startswith("event: ")]
    assert events[-1] == "done"
    payload = json.loads(text.strip().splitlines()[-1][len("data: ") :])
    assert payload["job"]["status"] == "succeeded"
    assert client.get("/api/jobs/999999").status_code == 404


def test_source_routes(env: tuple[TestClient, FastAPI, str, Path]) -> None:
    client, _, repo, _ = env
    tree = client.get(f"/api/repos/{repo}/tree").json()
    names = [c["name"] for c in tree["children"]]
    assert names[:3] == [".github", "scripts", "shop"] or "shop" in names
    shop = next(c for c in tree["children"] if c["name"] == "shop")
    assert any(c["path"] == "shop/models.py" for c in shop["children"])
    shallow = client.get(f"/api/repos/{repo}/tree", params={"depth": 1}).json()
    assert next(c for c in shallow["children"] if c["name"] == "shop")["children"] is None
    sub = client.get(f"/api/repos/{repo}/tree", params={"path": "shop"}).json()
    assert sub["path"] == "shop"
    f = client.get(f"/api/repos/{repo}/file", params={"path": "shop/models.py"}).json()
    assert f["text"].startswith('"""Domain models."""')
    assert f["language"] == "python"
    assert f["commit"]
    assert [o["qualified_name"] for o in f["outline"]] == ["shop.models.Base", "shop.models.Order"]
    assert {c["name"] for c in f["outline"][1]["children"]} == {"__init__", "total", "save"}
    for bad in ("../etc/passwd", "/etc/passwd", "shop/../../x"):
        resp = client.get(f"/api/repos/{repo}/file", params={"path": bad})
        assert resp.status_code == 400, bad
    assert client.get(f"/api/repos/{repo}/file", params={"path": "nope.py"}).status_code == 404


def _tree_files(node: dict[str, Any]) -> list[dict[str, Any]]:
    if node["kind"] != "dir":
        return [node]
    return [f for child in node["children"] or [] for f in _tree_files(child)]


def test_tree_file_ids_are_impact_targets(env: tuple[TestClient, FastAPI, str, Path]) -> None:
    """API request 2026-12-14: file entries carry ``file_id``; ``file:<file_id>`` is the
    same node id the graph and impact endpoints use."""
    client, _, repo, _ = env
    tree = client.get(f"/api/repos/{repo}/tree").json()
    assert tree["file_id"] is None
    files = [f for f in _tree_files(tree) if f["kind"] == "file"]
    assert files
    assert all(isinstance(f["file_id"], int) for f in files)
    assert len({f["file_id"] for f in files}) == len(files)
    assert all(f["file_id"] is None for f in _tree_files(tree) if f["kind"] == "symlink")
    by_path = {f["path"]: f["file_id"] for f in files}
    graph = client.get(
        f"/api/repos/{repo}/graph", params={"view": "file", "max_nodes": 2000}
    ).json()
    graph_ids = {n["path"]: n["id"] for n in graph["nodes"] if n["kind"] == "file"}
    assert graph_ids
    for path, node_id in graph_ids.items():
        assert node_id == f"file:{by_path[path]}"
    target = f"file:{by_path['shop/pricing.py']}"
    impact = client.get(f"/api/repos/{repo}/impact", params={"target": target}).json()
    assert impact["target"]["path"] == "shop/pricing.py"
    assert impact["direct"]
    shallow = client.get(f"/api/repos/{repo}/tree", params={"path": "shop"}).json()
    sub_files = {f["path"]: f["file_id"] for f in _tree_files(shallow) if f["kind"] == "file"}
    assert sub_files.items() <= by_path.items()


def test_definition_and_references(env: tuple[TestClient, FastAPI, str, Path]) -> None:
    client, _, repo, _ = env
    # services.py line 14: `price = pricing.apply_discount(order.total())`
    d = client.get(
        f"/api/repos/{repo}/definition",
        params={"path": "shop/services.py", "line": 14, "col": 25},
    ).json()
    assert d["token"] == "apply_discount"
    assert [(c["symbol"]["qualified_name"], c["confidence"]) for c in d["candidates"]] == [
        ("shop.pricing.apply_discount", "confirmed")
    ]
    target = sym_id(client, repo, "shop.pricing.apply_discount")
    refs = client.get(f"/api/repos/{repo}/references", params={"symbol_id": target}).json()
    paths = {(r["path"], r["edge_type"]) for r in refs["items"]}
    assert ("shop/services.py", "calls") in paths
    assert ("tests/test_pricing.py", "calls") in paths
    assert all(r["excerpt"] for r in refs["items"])
    detail = client.get(f"/api/repos/{repo}/symbols/{target}").json()
    assert detail["docstring"] == "Apply the store-wide discount."
    assert {c["symbol"]["qualified_name"] for c in detail["callers"]} >= {
        "shop.services.OrderService.place"
    }
    assert detail["references_count"] == refs["total"]
    order = client.get(f"/api/repos/{repo}/symbols/{sym_id(client, repo, 'shop.models.Order')}")
    assert [b["name"] for b in order.json()["bases"]] == ["shop.models.Base"]
    assert client.get(f"/api/repos/{repo}/symbols/999999").status_code == 404


def test_graph_routes(env: tuple[TestClient, FastAPI, str, Path]) -> None:
    client, _, repo, _ = env
    g = client.get(f"/api/repos/{repo}/graph", params={"view": "file"}).json()
    assert g["view"] == "file"
    assert g["nodes"]
    assert g["edges"]
    arch = client.get(f"/api/repos/{repo}/graph", params={"view": "architecture"}).json()
    assert arch["view"] == "architecture"
    url = f"/api/repos/{repo}/graph"
    focused = client.get(
        url, params={"view": "architecture", "focus": "subsystem:shop", "group_depth": 1}
    ).json()
    assert focused["focus"] == "subsystem:shop"
    assert "subsystem:shop" in {n["id"] for n in focused["nodes"]}
    unknown = client.get(url, params={"view": "architecture", "focus": "subsystem:nope"})
    assert unknown.status_code == 404
    assert unknown.json()["type"].endswith("/node-not-found")
    wrong = client.get(url, params={"view": "architecture", "focus": "file:1"})
    assert wrong.status_code == 422
    assert client.get(url, params={"view": "architecture", "group_depth": 9}).status_code == 422
    handler = sym_id(client, repo, "shop.api.get_order")
    target = sym_id(client, repo, "shop.pricing.apply_discount")
    paths = client.get(
        f"/api/repos/{repo}/callpaths",
        params={"from": f"symbol:{handler}", "to": f"symbol:{target}"},
    ).json()
    assert len(paths["paths"]) == 1
    assert paths["paths"][0]["confidence"] == "inferred"
    cg = client.get(f"/api/repos/{repo}/callgraph", params={"entry": f"symbol:{handler}"}).json()
    assert any(n["label"] == "shop.services.OrderService.place" for n in cg["nodes"])
    impact = client.get(f"/api/repos/{repo}/impact", params={"target": f"symbol:{target}"}).json()
    assert {e["path"] for e in impact["affected_endpoints"]} == {"/orders/{order_id}", "/orders"}
    assert impact["related_tests"][0]["path"] == "tests/test_pricing.py"
    metrics = client.get(f"/api/repos/{repo}/metrics", params={"limit": 3}).json()
    assert len(metrics["file_pagerank"]) == 3
    missing = client.get(f"/api/repos/{repo}/impact", params={"target": "symbol:999999"})
    assert missing.status_code == 404
    assert missing.json()["type"].endswith("/node-not-found")


def test_search_routes(env: tuple[TestClient, FastAPI, str, Path]) -> None:
    client, _, repo, _ = env
    page = client.get(f"/api/repos/{repo}/search", params={"q": "apply_discount"}).json()
    assert page["mode"] == "semantic"  # the default, chosen on the SPEC §18.2 dev split
    assert page["total"] > 0
    assert page["semantic_available"] is True
    assert page["notice"] is None
    sym = client.get(
        f"/api/repos/{repo}/search", params={"q": "apply_discount", "mode": "symbol"}
    ).json()
    assert sym["items"][0]["symbol"]["qualified_name"] == "shop.pricing.apply_discount"
    assert sym["items"][0]["signals"]["symbol_rank"] == 1
    for mode in ("semantic", "hybrid", "hybrid_graph"):
        page = client.get(
            f"/api/repos/{repo}/search", params={"q": "apply discount", "mode": mode}
        ).json()
        assert page["mode"] == mode
        assert page["total"] > 0
        assert page["items"][0]["path"] == "shop/pricing.py"


def test_default_semantic_mode_is_used_when_embeddings_exist(
    env: tuple[TestClient, FastAPI, str, Path],
) -> None:
    client, _, repo, _ = env
    put = client.put("/api/settings", json={"search": {"default_mode": "hybrid"}})
    assert put.status_code == 200
    assert put.json()["search"]["default_mode"] == "hybrid"
    try:
        page = client.get(f"/api/repos/{repo}/search", params={"q": "order"}).json()
        assert page["mode"] == "hybrid"
        assert page["notice"] is None
    finally:
        client.put("/api/settings", json={"search": {"default_mode": "semantic"}})


def test_overview_and_git_routes(env: tuple[TestClient, FastAPI, str, Path]) -> None:
    client, _, repo, _ = env
    arch = client.get(f"/api/repos/{repo}/architecture").json()
    assert arch["ai_status"] == "not_requested"
    assert arch["subsystems"]
    with_ai = client.get(f"/api/repos/{repo}/architecture", params={"ai": "true"}).json()
    assert with_ai["ai_status"] == "no_provider"  # AI stays off until a provider is chosen
    assert with_ai["ai"] is None
    overview = client.get(f"/api/repos/{repo}/overview").json()
    assert overview["ai_status"] == "not_requested"
    assert overview["extracted"]["languages"][0]["language"] == "python"
    hot = client.get(f"/api/repos/{repo}/git/hotspots").json()
    assert hot["commits_analyzed"] == 1
    assert hot["items"]
    hist = client.get(f"/api/repos/{repo}/git/history", params={"path": "shop/models.py"}).json()
    assert hist["total"] == 1
    assert hist["items"][0]["subject"] == "initial import"
    assert hist["stats"]["commits"] == 1
    assert client.get(f"/api/repos/{repo}/git/history").json()["total"] == 1
    assert client.get(f"/api/repos/{repo}/git/cochange").json()["items"] == []
    activity = client.get(f"/api/repos/{repo}/git/activity").json()
    assert activity["total_commits"] == 1
    assert activity["weeks"][0]["commits"] == 1


def test_export_routes(env: tuple[TestClient, FastAPI, str, Path]) -> None:
    client, _, repo, _ = env
    for kind in ("architecture", "dependencies", "normalized"):
        resp = client.get(f"/api/repos/{repo}/export", params={"kind": kind, "format": "json"})
        assert resp.status_code == 200
        assert f'filename="{repo}-{kind}.json"' in resp.headers["content-disposition"]
        env_ = resp.json()
        assert env_["kind"] == kind
        assert env_["repo_id"] == repo
        assert env_["payload"]
    normalized = client.get(
        f"/api/repos/{repo}/export", params={"kind": "normalized", "format": "json"}
    ).json()["payload"]
    assert set(normalized) == {"symbols", "edges"}
    md = client.get(f"/api/repos/{repo}/export", params={"kind": "architecture"})
    assert md.status_code == 200
    assert md.headers["content-type"].startswith("text/markdown")
    assert f'filename="{repo}-architecture.md"' in md.headers["content-disposition"]
    bad = client.get(f"/api/repos/{repo}/export", params={"kind": "normalized", "format": "md"})
    assert bad.status_code == 422


def test_settings_and_languages(env: tuple[TestClient, FastAPI, str, Path]) -> None:
    client, _, _, _ = env
    settings = client.get("/api/settings").json()
    assert settings["ai"]["provider"] is None  # AI stays off until the user picks one
    assert settings["limits"]["max_files"] == 20_000
    updated = client.put("/api/settings", json={"architecture": {"group_depth": 3}}).json()
    assert updated["architecture"]["group_depth"] == 3
    assert client.get("/api/settings").json()["architecture"]["group_depth"] == 3
    assert client.get("/api/settings").json()["limits"] == settings["limits"]  # untouched
    bad = client.put("/api/settings", json={"architecture": {"group_depth": 99}})
    assert bad.status_code == 422
    client.put("/api/settings", json={"architecture": {"group_depth": 2}})
    langs = client.get("/api/languages").json()["languages"]
    assert {lang["language"] for lang in langs} >= {"python", "typescript", "rust", "cpp"}


def test_settings_can_disable_a_configured_provider(
    env: tuple[TestClient, FastAPI, str, Path],
) -> None:
    client, _, _, _ = env
    settings_url = "/api/settings"
    active = client.put(settings_url, json={"ai": {"provider": "gemini"}})
    assert active.status_code == 200
    previous = active.json()["ai"]

    for patch in ({}, {"provider": None}, {"disable_provider": False}):
        assert client.put(settings_url, json={"ai": patch}).json()["ai"] == previous

    # The switch takes precedence over a supplied provider and leaves other AI settings intact.
    cleared = client.put(
        settings_url, json={"ai": {"disable_provider": True, "provider": "groq", "timeout_s": 30}}
    )
    assert cleared.status_code == 200
    expected = {**previous, "provider": None, "timeout_s": 30}
    assert cleared.json()["ai"] == expected
    assert client.get(settings_url).json()["ai"] == expected
    assert client.get("/api/providers").json()["active_provider"] is None
    reenabled = client.put(settings_url, json={"ai": {"provider": "groq"}})
    assert reenabled.json()["ai"]["provider"] == "groq"
    client.put(settings_url, json={"ai": {"disable_provider": True}})


def test_non_git_repo_and_delete(tmp_path: Path) -> None:
    root = copy_fixture("goapi", tmp_path / "src")
    app = create_app(AppConfig(home=tmp_path / "home"), session_token=TEST_TOKEN)
    with TestClient(app, base_url="http://127.0.0.1:8765") as client:
        client.cookies.set(SESSION_COOKIE, TEST_TOKEN)
        repo = import_path(client, app, root)["repo"]["id"]
        detail = client.get(f"/api/repos/{repo}").json()
        assert detail["capabilities"]["git"] is False
        assert "not a Git repository" in detail["capabilities"]["git_reason"]
        for route in ("hotspots", "history", "cochange", "activity"):
            resp = client.get(f"/api/repos/{repo}/git/{route}")
            assert resp.status_code == 409
            assert resp.json()["type"].endswith("/not-a-git-repository")
        data_dir = tmp_path / "home" / "repos" / repo
        assert data_dir.exists()
        assert client.delete(f"/api/repos/{repo}").status_code == 204
        assert client.get(f"/api/repos/{repo}").status_code == 404
        assert not data_dir.exists()
        assert (root / "main.go").exists()  # a local source directory is never deleted


def test_interrupted_runs_fail_on_startup(tmp_path: Path) -> None:
    from codeatlas.store import app_store

    cfg = AppConfig(home=tmp_path / "home")
    conn = app_store.open_app(cfg.app_db)
    app_store.create_repo(
        conn, repo_id="x-00000000", name="x", source_kind="local", source="/x",
        local_path="/x", branch=None,
    )  # fmt: skip
    run = app_store.create_run(conn, "x-00000000", "full")
    conn.close()
    app = create_app(cfg, session_token=TEST_TOKEN)
    with TestClient(app, base_url="http://127.0.0.1:8765") as client:
        client.cookies.set(SESSION_COOKIE, TEST_TOKEN)
        job = client.get(f"/api/jobs/{run.id}").json()
        assert job["status"] == "failed"
        assert "interrupted" in job["error"].lower()


class BlockingEmbedder(HashEmbedder):
    """Holds the embed phase open until the test releases it."""

    def __init__(self, fail: bool = False) -> None:
        super().__init__("blocking")
        self.reached = threading.Event()
        self.release = threading.Event()
        self.fail = fail

    def embed_documents(self, texts: Any) -> Any:
        self.reached.set()
        assert self.release.wait(60)
        if self.fail:
            raise KeyboardInterrupt
        return super().embed_documents(texts)


def test_structure_is_usable_before_embedding_finishes(
    tmp_path: Path, monkeypatch: pytest.MonkeyPatch
) -> None:
    """Embedding a large repository takes many minutes; only semantic search may wait for it."""
    embedder = BlockingEmbedder()
    monkeypatch.setattr(jobs_mod, "embedder_factory", lambda *_: lambda: embedder)
    root = copy_fixture("pyshop", tmp_path / "src")
    init_git(root, "initial import", "2026-01-05T12:00:00Z")
    app = create_app(AppConfig(home=tmp_path / "home"), session_token=TEST_TOKEN)
    with TestClient(app, base_url="http://127.0.0.1:8765") as client:
        client.cookies.set(SESSION_COOKIE, TEST_TOKEN)
        created = client.post("/api/repos", json={"path": str(root)}).json()
        repo, job = created["repo"]["id"], created["job"]["id"]
        try:
            assert embedder.reached.wait(60)
            detail = client.get(f"/api/repos/{repo}").json()
            assert detail["status"] == "ready"
            assert detail["active_job_id"] == job
            assert detail["stats"]["symbols"] > 0
            assert detail["stats"]["commits"] == 1
            assert detail["capabilities"]["git"] is True
            assert detail["capabilities"]["semantic_search"] is False
            assert "still being computed" in detail["capabilities"]["semantic_reason"]
            running = client.get(f"/api/jobs/{job}").json()
            assert (running["status"], running["progress"]["phase"]) == ("running", "embed")
            symbol = sym_id(client, repo, "shop.pricing.apply_discount")
            base = f"/api/repos/{repo}"
            for path, params in (
                (f"{base}/overview", {}),
                (f"{base}/architecture", {}),
                (f"{base}/references", {"symbol_id": symbol}),
                (f"{base}/search", {"q": "apply_discount", "mode": "keyword"}),
                (f"{base}/git/hotspots", {}),
            ):
                assert client.get(path, params=params).status_code == 200, path
        finally:
            embedder.release.set()
        wait(app)
        detail = client.get(f"/api/repos/{repo}").json()
        assert detail["capabilities"]["semantic_search"] is True
        assert detail["stats"]["embedded_chunks"] > 0
        assert client.get(f"/api/jobs/{job}").json()["status"] == "succeeded"


def test_a_crash_while_embedding_keeps_the_repository_usable(
    tmp_path: Path, monkeypatch: pytest.MonkeyPatch
) -> None:
    embedder = BlockingEmbedder(fail=True)
    embedder.release.set()
    monkeypatch.setattr(jobs_mod, "embedder_factory", lambda *_: lambda: embedder)
    config = AppConfig(home=tmp_path / "home")
    conn = app_store.open_app(config.app_db)
    root = copy_fixture("pyshop", tmp_path / "src")
    repo = jobs_mod.register_repo(conn, config, path=str(root))
    run = jobs_mod.queue_run(conn, config, repo.id, "full")
    with pytest.raises(KeyboardInterrupt):
        jobs_mod.run_job(config, run.id)
    stored, failed = app_store.get_repo(conn, repo.id), app_store.get_run(conn, run.id)
    conn.close()
    assert stored is not None
    assert failed is not None
    assert (stored.status, stored.error) == ("ready", None)
    assert failed.status == "failed"


# -- signing in during development ------------------------------------------------------------
def test_401_names_both_ways_to_get_the_sign_in_url(
    anon_client: TestClient, client: TestClient
) -> None:
    for resp in (anon_client.get("/api/repos"), anon_client.get("/", params={"token": "old"})):
        assert resp.status_code == 401
        assert "`codeatlas serve`" in resp.text
        assert "`make dev`" in resp.text


def test_dev_app_repeats_the_sign_in_url_on_every_start(
    monkeypatch: pytest.MonkeyPatch, capsys: pytest.CaptureFixture[str]
) -> None:
    url = "http://127.0.0.1:5173/?token=dev-token"
    monkeypatch.setenv("CODEATLAS_SESSION_TOKEN", "dev-token")
    monkeypatch.setenv("CODEATLAS_DEV_URL", url)
    dev_app()
    dev_app()
    assert capsys.readouterr().err.count(url) == 2


def test_dev_script_prints_the_sign_in_url_after_both_servers(tmp_path: Path) -> None:
    """Runs the real script with stand-ins for uvicorn and Vite that print after a delay."""
    with ExitStack() as stack:
        sockets = [stack.enter_context(socket.socket()) for _ in range(2)]
        for sock in sockets:
            sock.bind(("127.0.0.1", 0))
        ports = [sock.getsockname()[1] for sock in sockets]
        fds = [sock.fileno() for sock in sockets]
        listen = (
            f"exec {shlex.quote(sys.executable)} -c 'import socket, sys, time; time.sleep(0.3); "
            "s = socket.socket(fileno=int(sys.argv[1])); s.listen(); "
            "print(sys.argv[2], flush=True); time.sleep(60)'"
        )
        for name, body in (
            (
                "uv",
                f'case "$*" in *secrets*) echo tok-123 ;; *) '
                f'echo "backend flags: $*"; {listen} {fds[0]} backend-up ;; esac',
            ),
            ("pnpm", f'echo "args: $*"; {listen} {fds[1]} vite-up'),
        ):
            (tmp_path / name).write_text(f"#!/usr/bin/env bash\n{body}\n")
            (tmp_path / name).chmod(0o755)
        source = (Path(__file__).parents[1] / "scripts" / "dev.sh").read_text()
        (tmp_path / "scripts").mkdir()
        script = tmp_path / "scripts" / "dev.sh"
        script.write_text(source.replace("8765", str(ports[0])).replace("5173", str(ports[1])))
        proc = subprocess.Popen(
            ["bash", str(script)],
            env={**os.environ, "PATH": f"{tmp_path}:{os.environ['PATH']}"},
            stdout=subprocess.PIPE,
            stderr=subprocess.STDOUT,
            bufsize=0,
            start_new_session=True,
            pass_fds=tuple(fds),
        )
        try:
            text = read_until(proc.stdout, "?token=")
        finally:
            os.killpg(proc.pid, signal.SIGKILL)
            proc.communicate(timeout=30)
    assert f"http://127.0.0.1:{ports[1]}/?token=tok-123" in text
    assert "--clearScreen false" in text
    assert "--no-access-log" in text
    assert max(text.index("backend-up"), text.index("vite-up")) < text.index("?token=")


# -- session token exchange and the SPA ------------------------------------------------------
def test_token_exchange_sets_cookie_and_redirects(tmp_path: Path) -> None:
    app = create_app(
        AppConfig(home=tmp_path), session_token=TEST_TOKEN, static_dir=tmp_path / "none"
    )
    with TestClient(app, base_url="http://127.0.0.1:8765", follow_redirects=False) as client:
        bad = client.get("/", params={"token": "wrong"})
        assert bad.status_code == 401
        assert SESSION_COOKIE not in bad.cookies
        ok = client.get("/", params={"token": TEST_TOKEN})
        assert ok.status_code == 303
        target, _, proof = ok.headers["location"].partition("#codeatlas-session=")
        assert target == "/"
        assert len(proof) == 64
        cookie = ok.headers["set-cookie"].lower()
        assert cookie.startswith(f"{SESSION_COOKIE}_")
        assert TEST_TOKEN not in cookie
        assert "httponly" in cookie
        assert "samesite=strict" in cookie
        assert client.get("/api/repos").status_code == 401
        assert client.get("/api/repos", headers={ORIGIN_PROOF_HEADER: proof}).status_code == 200
        client.cookies.clear()
        assert client.get("/api/repos", headers={ORIGIN_PROOF_HEADER: proof}).status_code == 401
        assert client.get("/").status_code == 503  # SPA not built: an explicit message


def test_spa_is_served_with_client_side_fallback(tmp_path: Path) -> None:
    static = tmp_path / "static"
    (static / "assets").mkdir(parents=True)
    (static / "index.html").write_text("<!doctype html><div id=root></div>")
    (static / "assets" / "app.js").write_text("console.log(1)")
    (tmp_path / "secret.txt").write_text("outside static")
    app = create_app(AppConfig(home=tmp_path / "home"), session_token=TEST_TOKEN, static_dir=static)
    with TestClient(app, base_url="http://127.0.0.1:8765") as client:
        assert "id=root" in client.get("/").text
        assert client.get("/assets/app.js").text == "console.log(1)"
        assert "id=root" in client.get("/repos/abc/graph").text  # client-side route
        assert "outside static" not in client.get("/../secret.txt").text
        assert "outside static" not in client.get("/%2e%2e/secret.txt").text
        api_miss = client.get("/api/does-not-exist")
        assert api_miss.status_code == 404
        assert api_miss.headers["content-type"].startswith("application/problem+json")
        assert "/" not in app.openapi()["paths"]


def test_file_route_bounds_and_symlinks(tmp_path: Path, monkeypatch: pytest.MonkeyPatch) -> None:
    from codeatlas.server import source_service

    root = copy_fixture("pyshop", tmp_path / "src")
    app = create_app(AppConfig(home=tmp_path / "home"), session_token=TEST_TOKEN)
    with TestClient(app, base_url="http://127.0.0.1:8765") as client:
        client.cookies.set(SESSION_COOKIE, TEST_TOKEN)
        repo = import_path(client, app, root)["repo"]["id"]
        # The file was replaced by a symlink after indexing: its content is never served.
        target = root / "shop" / "pricing.py"
        target.unlink()
        target.symlink_to("/etc/hostname")
        resp = client.get(f"/api/repos/{repo}/file", params={"path": "shop/pricing.py"})
        assert resp.status_code == 200
        assert resp.json()["text"] is None
        monkeypatch.setattr(source_service, "MAX_SOURCE_BYTES", 10)
        big = client.get(f"/api/repos/{repo}/file", params={"path": "shop/models.py"}).json()
        assert big["text"] is None


def test_delete_is_serialized_with_refresh(tmp_path: Path, monkeypatch: pytest.MonkeyPatch) -> None:
    """I07: a refresh admitted while the deletion checks for jobs must win or lose as a whole."""
    from codeatlas.store import app_store

    root = copy_fixture("goapi", tmp_path / "src")
    app = create_app(AppConfig(home=tmp_path / "home"), session_token=TEST_TOKEN)
    with TestClient(app, base_url="http://127.0.0.1:8765") as client:
        client.cookies.set(SESSION_COOKIE, TEST_TOKEN)
        repo = import_path(client, app, root)["repo"]["id"]
        config = app.state.services.config
        real = app_store.active_run
        outcome: list[str] = []

        def racing(conn: sqlite3.Connection, repo_id: str) -> Any:
            found = real(conn, repo_id)
            if found is None and not outcome:
                outcome.append("started")
                other = sqlite3.connect(config.app_db, timeout=0.2)
                try:
                    other.execute(
                        "INSERT INTO index_runs (repo_id, kind, started_at, status) "
                        "VALUES (?, 'incremental', '2026-01-01T00:00:00Z', 'queued')",
                        (repo_id,),
                    )
                    other.commit()
                    outcome.append("admitted")
                except sqlite3.OperationalError:
                    outcome.append("had to wait")
                finally:
                    other.close()
            return found

        monkeypatch.setattr(app_store, "active_run", racing)
        assert client.delete(f"/api/repos/{repo}").status_code == 204
        assert outcome == ["started", "had to wait"]
        assert not config.repo_dir(repo).exists()
        assert list((config.home / "trash").iterdir()) == []


def test_delete_reports_data_it_could_not_remove(
    tmp_path: Path, monkeypatch: pytest.MonkeyPatch
) -> None:
    from codeatlas.server.routers import repos

    root = copy_fixture("goapi", tmp_path / "src")
    app = create_app(AppConfig(home=tmp_path / "home"), session_token=TEST_TOKEN)
    with TestClient(app, base_url="http://127.0.0.1:8765") as client:
        client.cookies.set(SESSION_COOKIE, TEST_TOKEN)
        repo = import_path(client, app, root)["repo"]["id"]
        config = app.state.services.config

        def refuse(path: Any, *args: Any, **kwargs: Any) -> None:
            report = kwargs.get("onexc")
            if report is not None:
                report(None, str(path), PermissionError(13, "Permission denied"))

        with monkeypatch.context() as patch:
            patch.setattr(repos.shutil, "rmtree", refuse)
            resp = client.delete(f"/api/repos/{repo}")
        assert resp.status_code == 500
        assert resp.json()["type"].endswith("cleanup-failed")
        assert client.get(f"/api/repos/{repo}").status_code == 404
        # The directory is free for a new import, and the next deletion cleans up both.
        assert not config.repo_dir(repo).exists()
        again = import_path(client, app, root)["repo"]["id"]
        assert again == repo
        assert client.delete(f"/api/repos/{repo}").status_code == 204
        assert list((config.home / "trash").iterdir()) == []


def test_stale_git_history_has_a_reason(tmp_path: Path, monkeypatch: pytest.MonkeyPatch) -> None:
    """F11: the capability stays available but says that it is out of date."""
    from codeatlas.gitinfo import history
    from codeatlas.gitinfo.runner import GitTimeoutError

    root = copy_fixture("goapi", tmp_path / "src")
    init_git(root)
    app = create_app(AppConfig(home=tmp_path / "home"), session_token=TEST_TOKEN)
    with TestClient(app, base_url="http://127.0.0.1:8765") as client:
        client.cookies.set(SESSION_COOKIE, TEST_TOKEN)
        repo = import_path(client, app, root)["repo"]["id"]
        (root / "new.go").write_text("package main\n")
        commit_all(root, "later", "2026-02-05T12:00:00Z")

        def fail(*args: object, **kw: object) -> None:
            raise GitTimeoutError("git log timed out after 120 s")

        monkeypatch.setattr(history, "read_log", fail)
        client.post(f"/api/repos/{repo}/refresh")
        assert app.state.services.jobs.join(timeout=60)
        capabilities = client.get(f"/api/repos/{repo}").json()["capabilities"]
        assert capabilities["git"] is True
        assert "could not be updated" in capabilities["git_reason"]


@pytest.mark.parametrize(
    "body", [{"url": "https://github.com:abc/org/repo"}, {"path": "~no-such-account-here/repo"}]
)
def test_invalid_sources_are_422_problems(client: TestClient, body: dict[str, str]) -> None:
    """F14"""
    resp = client.post("/api/repos", json=body)
    assert resp.status_code == 422
    assert resp.json()["detail"]
