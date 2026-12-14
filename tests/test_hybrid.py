"""SPEC §10.3-§10.4: semantic search, RRF hybrid ranking, the graph-assisted variant, signal
transparency, filters, pagination and fallbacks."""

from __future__ import annotations

from collections.abc import Iterator
from pathlib import Path

import pytest
from helpers import HashEmbedder, copy_fixture

from codeatlas.config import AppConfig
from codeatlas.indexing.pipeline import index_repository
from codeatlas.search.service import (
    GRAPH_DECAY,
    RRF_K,
    SearchEnv,
    SearchRequest,
    rrf,
    run_search,
)
from codeatlas.store import app_store
from codeatlas.store.index_store import open_index


def test_rrf_matches_the_formula() -> None:
    scores = rrf([["a", "b", "c"], ["b", "a"], ["c"]])
    assert scores["a"] == pytest.approx(1 / (RRF_K + 1) + 1 / (RRF_K + 2))
    assert scores["b"] == pytest.approx(1 / (RRF_K + 2) + 1 / (RRF_K + 1))
    assert scores["c"] == pytest.approx(1 / (RRF_K + 3) + 1 / (RRF_K + 1))
    assert rrf([]) == {}


@pytest.fixture(scope="module")
def env(tmp_path_factory: pytest.TempPathFactory) -> Iterator[SearchEnv]:
    base = tmp_path_factory.mktemp("hybrid")
    root = copy_fixture("pyshop", base / "src")
    (root / ".env.local").write_text('DISCOUNT_TOKEN = "discount-secret-value"\n', "utf-8")
    config = AppConfig(home=base / "home")
    db = base / "index.db"
    conn = open_index(db)
    embedder = HashEmbedder()
    index_repository(conn, root, config, use_git=False, embedder=lambda: embedder)
    app = app_store.open_app(config.app_db)
    repo = app_store.create_repo(
        app,
        repo_id="pyshop-00000000",
        name="pyshop",
        source_kind="local",
        source=str(root),
        local_path=str(root),
        branch=None,
    )
    settings = app_store.get_settings(app, config)
    app.close()
    yield SearchEnv(conn, db, repo, config, settings)
    conn.close()


def search(env: SearchEnv, q: str, mode: str, **kw: object) -> object:
    return run_search(env, SearchRequest(q=q, mode=mode, **kw))  # type: ignore[arg-type]


def test_semantic_ranks_by_cosine(env: SearchEnv) -> None:
    page = search(env, "apply discount amount", "semantic")
    items = page.items  # type: ignore[attr-defined]
    assert page.semantic_available  # type: ignore[attr-defined]
    assert items[0].path == "shop/pricing.py"
    sims = [i.signals.semantic for i in items]
    assert sims == sorted(sims, reverse=True)
    assert [i.signals.semantic_rank for i in items[:3]] == [1, 2, 3]
    assert all(i.signals.keyword is None for i in items)


def test_hybrid_fuses_three_signals(env: SearchEnv) -> None:
    page = search(env, "apply_discount", "hybrid", page_size=50)
    items = page.items  # type: ignore[attr-defined]
    top = items[0]
    assert top.path == "shop/pricing.py"
    assert top.signals.keyword_rank is not None
    assert top.signals.semantic_rank is not None
    assert top.signals.symbol_rank is not None
    expected = sum(
        1 / (RRF_K + r)
        for r in (top.signals.keyword_rank, top.signals.semantic_rank, top.signals.symbol_rank)
    )
    assert top.signals.rrf == pytest.approx(expected, abs=1e-6)
    assert top.score == pytest.approx(expected, abs=1e-6)
    scores = [i.score for i in items]
    assert scores == sorted(scores, reverse=True)
    assert all(i.signals.graph is None for i in items)


def test_hybrid_graph_adds_decayed_neighbours(env: SearchEnv) -> None:
    plain = search(env, "apply_discount", "hybrid", page_size=200)
    graph = search(env, "apply_discount", "hybrid_graph", page_size=200)
    by_key = {(i.path, i.start_line): i for i in plain.items}  # type: ignore[attr-defined]
    boosted = [i for i in graph.items if i.signals.graph is not None]  # type: ignore[attr-defined]
    assert boosted, "neighbours of the top results receive a graph signal"
    parents = {
        f"{i.path}:{i.start_line}": i
        for i in graph.items  # type: ignore[attr-defined]
    }
    assert parents
    for item in boosted:
        assert item.signals.graph_parent is not None
        assert item.signals.graph_parent.startswith(("chunk:", "file:", "symbol:"))
        assert item.signals.pagerank is not None
        # A neighbour's score is at least 0.5x its parent's fused score.
        assert item.score >= item.signals.graph - 1e-9
    # The caller of apply_discount (OrderService.place) is pulled in through `calls`.
    assert any(
        i.symbol and i.symbol.qualified_name == "shop.services.OrderService.place" for i in boosted
    )
    new = [i for i in boosted if (i.path, i.start_line) not in by_key]
    for item in new:
        assert item.signals.rrf is None
    assert GRAPH_DECAY == 0.5


def test_filters_pagination_and_secrets(env: SearchEnv) -> None:
    first = search(env, "order", "hybrid", page=1, page_size=3)
    second = search(env, "order", "hybrid", page=2, page_size=3)
    assert first.total == second.total  # type: ignore[attr-defined]
    assert first.total > 3  # type: ignore[attr-defined]
    keys = {(i.path, i.start_line) for i in first.items}  # type: ignore[attr-defined]
    assert not keys & {(i.path, i.start_line) for i in second.items}  # type: ignore[attr-defined]
    only_tests = search(env, "discount", "hybrid_graph", path_glob="tests/*", page_size=50)
    assert only_tests.items  # type: ignore[attr-defined]
    assert {i.path for i in only_tests.items} == {"tests/test_pricing.py"}  # type: ignore[attr-defined]
    md = search(env, "discount", "semantic", langs=["markdown"], page_size=50)
    assert {i.language for i in md.items} <= {"markdown"}  # type: ignore[attr-defined]
    # Secret-like files are never embedded, and are excluded on request elsewhere.
    sem = search(env, "DISCOUNT_TOKEN secret value", "semantic", page_size=200)
    assert ".env.local" not in {i.path for i in sem.items}  # type: ignore[attr-defined]
    hidden = search(env, "DISCOUNT_TOKEN", "hybrid", exclude_secrets=True, page_size=200)
    assert ".env.local" not in {i.path for i in hidden.items}  # type: ignore[attr-defined]
    ai = search(env, "DISCOUNT_TOKEN", "hybrid_graph", for_ai=True, page_size=200)
    assert ".env.local" not in {i.path for i in ai.items}  # type: ignore[attr-defined]


def test_semantic_unavailable_is_explained(env: SearchEnv, tmp_path: Path) -> None:
    root = copy_fixture("pyshop", tmp_path / "src")
    db = tmp_path / "index.db"
    conn = open_index(db)
    index_repository(conn, root, env.config, use_git=False)  # no embedder
    bare = SearchEnv(conn, db, env.repo, env.config, env.settings)
    page = search(bare, "discount", "semantic")
    assert page.items == []  # type: ignore[attr-defined]
    assert not page.semantic_available  # type: ignore[attr-defined]
    assert "Semantic search is unavailable" in page.notice  # type: ignore[attr-defined]
    hybrid = search(bare, "discount", "hybrid")
    assert hybrid.items  # type: ignore[attr-defined]
    assert "keyword and symbol only" in hybrid.notice  # type: ignore[attr-defined]
    assert all(i.signals.semantic is None for i in hybrid.items)  # type: ignore[attr-defined]
    conn.close()


def test_default_semantic_mode_falls_back_without_embeddings(tmp_path: Path) -> None:
    """A stored default that needs embeddings falls back to keyword with a notice."""
    from conftest import TEST_TOKEN
    from fastapi.testclient import TestClient
    from helpers import init_git

    from codeatlas.server.app import create_app
    from codeatlas.server.security import SESSION_COOKIE

    root = copy_fixture("pyshop", tmp_path / "src")
    init_git(root)
    app = create_app(AppConfig(home=tmp_path / "home"), session_token=TEST_TOKEN)
    with (
        pytest.MonkeyPatch.context() as mp,
        TestClient(app, base_url="http://127.0.0.1:8765") as client,
    ):
        mp.setenv("CODEATLAS_EMBEDDINGS", "off")
        client.cookies.set(SESSION_COOKIE, TEST_TOKEN)
        repo = client.post("/api/repos", json={"path": str(root)}).json()["repo"]["id"]
        assert app.state.services.jobs.join(timeout=120)
        client.put("/api/settings", json={"search": {"default_mode": "hybrid_graph"}})
        page = client.get(f"/api/repos/{repo}/search", params={"q": "order"}).json()
        assert page["mode"] == "keyword"
        assert "turned off" in page["notice"]
        detail = client.get(f"/api/repos/{repo}").json()
        assert detail["capabilities"]["semantic_search"] is False
        assert "turned off" in detail["capabilities"]["semantic_reason"]
        job = client.get(f"/api/jobs/{detail['last_run']['id']}").json()
        assert any(e["phase"] == "embed" for e in job["errors"])
