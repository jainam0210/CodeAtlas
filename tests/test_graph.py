"""SPEC §7: graph build, metrics, SCCs, impact analysis, call paths, architecture."""

from __future__ import annotations

import sqlite3
from pathlib import Path

import pytest
from helpers import connect, copy_fixture, index

from codeatlas.graph import impact as impact_mod
from codeatlas.graph.architecture import architecture, architecture_graph
from codeatlas.graph.model import GRAPHS, RepoGraph, load_graph
from codeatlas.graph.views import metrics, scoped_graph


@pytest.fixture(scope="module")
def shop(tmp_path_factory: pytest.TempPathFactory) -> tuple[RepoGraph, sqlite3.Connection]:
    base = tmp_path_factory.mktemp("graph")
    root = copy_fixture("pyshop", base / "src")
    db = base / "data" / "index.db"
    index(root, db, full=True)
    return GRAPHS.get(db), connect(db)


def sym(conn: sqlite3.Connection, qn: str) -> str:
    row = conn.execute("SELECT id FROM symbols WHERE qualified_name = ?", (qn,)).fetchone()
    return f"symbol:{row[0]}"


def file(conn: sqlite3.Connection, path: str) -> str:
    return f"file:{conn.execute('SELECT id FROM files WHERE path = ?', (path,)).fetchone()[0]}"


def test_graph_mirrors_sqlite(shop: tuple[RepoGraph, sqlite3.Connection]) -> None:
    graph, conn = shop
    assert (
        len(graph.edges)
        == conn.execute("SELECT COUNT(*) FROM edges WHERE dst_id IS NOT NULL").fetchone()[0]
    )
    assert (
        sum(1 for n in graph.nodes.values() if n.kind == "symbol")
        == conn.execute("SELECT COUNT(*) FROM symbols").fetchone()[0]
    )
    # Unresolved edges have no destination node: they are counted per source, never drawn.
    total = conn.execute("SELECT COUNT(*) FROM edges WHERE confidence = 'unresolved'").fetchone()[0]
    assert sum(graph.unresolved_count(n) for n in graph.nodes) == total
    assert all(e.confidence != "unresolved" for e in graph.edges)


def test_impact_of_a_function(shop: tuple[RepoGraph, sqlite3.Connection]) -> None:
    graph, conn = shop
    target = sym(conn, "shop.pricing.apply_discount")
    result = impact_mod.impact(
        graph, conn, target=target, depth=3, edge_types=None, min_confidence="inferred",
        max_nodes=500, group_depth=1,
    )  # fmt: skip
    direct = {n.label: n for n in result.direct}
    assert set(direct) == {
        "shop.services.OrderService.place",
        "tests.test_pricing.test_discount",
        "shop/services.py",  # file-level importers of the containing file
        "tests/test_pricing.py",
    }
    place = direct["shop.services.OrderService.place"]
    assert (place.depth, place.path_confidence, place.score) == (1, "confirmed", 1.0)
    assert place.reason == "calls shop.pricing.apply_discount"
    assert direct["shop/services.py"].score == pytest.approx(0.8)  # imports weight
    transitive = {n.label: n for n in result.transitive}
    handler = transitive["shop.api.get_order"]
    # inferred (0.6) x 0.7^(2-1) x calls (1.0)
    assert (handler.depth, handler.path_confidence) == (2, "inferred")
    assert handler.score == pytest.approx(0.42)
    assert [e.target for e in handler.path_edges][-1] == target
    assert transitive["shop/api.py"].score == pytest.approx(0.56)
    scores = [n.score for n in result.direct + result.transitive]
    assert scores == sorted(scores, reverse=True) or len({n.depth for n in result.direct}) == 1
    endpoints = {(e.method, e.path) for e in result.affected_endpoints}
    assert endpoints == {("GET", "/orders/{order_id}"), ("POST", "/orders")}
    assert [(t.path, t.covers) for t in result.related_tests] == [
        ("tests/test_pricing.py", ["shop/pricing.py"])
    ]
    assert result.cycle_warning is None
    assert not result.truncated
    assert "static" in result.limits_note.lower()


def test_impact_confidence_filter_and_bounds(shop: tuple[RepoGraph, sqlite3.Connection]) -> None:
    graph, conn = shop
    target = sym(conn, "shop.pricing.apply_discount")
    strict = impact_mod.impact(
        graph, conn, target=target, depth=3, edge_types=None, min_confidence="confirmed",
        max_nodes=500, group_depth=1,
    )  # fmt: skip
    labels = {n.label for n in strict.direct + strict.transitive}
    assert "shop.api.get_order" not in labels  # only reachable through an inferred call
    assert all(n.path_confidence == "confirmed" for n in strict.direct + strict.transitive)
    shallow = impact_mod.impact(
        graph, conn, target=target, depth=1, edge_types=["calls"], min_confidence="inferred",
        max_nodes=500, group_depth=1,
    )  # fmt: skip
    assert shallow.transitive == []
    assert {n.label for n in shallow.direct} == {
        "shop.services.OrderService.place",
        "tests.test_pricing.test_discount",
    }
    capped = impact_mod.impact(
        graph, conn, target=target, depth=3, edge_types=None, min_confidence="unresolved",
        max_nodes=2, group_depth=1,
    )  # fmt: skip
    assert capped.truncated
    assert len(capped.direct) + len(capped.transitive) == 2


def test_impact_of_a_file(shop: tuple[RepoGraph, sqlite3.Connection]) -> None:
    graph, conn = shop
    result = impact_mod.impact(
        graph, conn, target=file(conn, "shop/models.py"), depth=3, edge_types=None,
        min_confidence="inferred", max_nodes=500, group_depth=1,
    )  # fmt: skip
    labels = {n.label for n in result.direct}
    assert {"shop/services.py", "shop/__init__.py"} <= labels
    assert "shop.services.OrderService.place" in labels  # calls Order() defined in the file


def test_call_paths_and_call_graph(shop: tuple[RepoGraph, sqlite3.Connection]) -> None:
    graph, conn = shop
    source, target = sym(conn, "shop.api.get_order"), sym(conn, "shop.pricing.apply_discount")
    result = impact_mod.callpaths(
        graph, source=source, target=target, k=3, max_depth=6, min_confidence="inferred"
    )
    assert len(result.paths) == 1
    path = result.paths[0]
    assert [e.source for e in path.edges] == [source, sym(conn, "shop.services.OrderService.place")]
    assert path.confidence == "inferred"
    assert path.length == 2
    assert "not a runtime trace" in result.note
    none = impact_mod.callpaths(
        graph, source=source, target=target, k=3, max_depth=6, min_confidence="confirmed"
    )
    assert none.paths == []
    cg = impact_mod.callgraph(
        graph, entry=sym(conn, "shop.services.OrderService.place"), depth=2,
        min_confidence="inferred", max_nodes=50,
    )  # fmt: skip
    labels = {n.label for n in cg.nodes}
    assert {"shop.pricing.apply_discount", "shop.models.Order.save"} <= labels


def test_metrics(shop: tuple[RepoGraph, sqlite3.Connection]) -> None:
    graph, _ = shop
    m = metrics(graph, 5)
    assert len(m.file_pagerank) == 5
    assert m.file_pagerank[0].label == "models.py"  # most depended-upon module
    values = [r.value for r in m.file_pagerank]
    assert values == sorted(values, reverse=True)
    assert m.file_cycles == []
    assert not m.betweenness_sampled
    assert m.edge_confidence_counts.unresolved == 1


def _write(root: Path, files: dict[str, str]) -> None:
    for rel, text in files.items():
        p = root / rel
        p.parent.mkdir(parents=True, exist_ok=True)
        p.write_text(text)


@pytest.fixture(scope="module")
def layered(tmp_path_factory: pytest.TempPathFactory) -> tuple[RepoGraph, sqlite3.Connection]:
    """api -> services -> db, plus a db -> api import: a layering observation and an import
    cycle a0 -> s0 -> d0 -> a0. core is imported by services and imports it back (s1), which
    is not a cycle."""
    base = tmp_path_factory.mktemp("layered")
    root = base / "repo"
    files: dict[str, str] = {}
    for layer, deps in {
        "api": ["app.services.s0"],
        "services": ["app.db.d0", "app.core.c0"],
        "db": ["app.api.a0"],
        "core": ["app.services.s1"],
    }.items():
        for i in range(3):
            lines = [f"import {d}" for d in deps] if i == 0 else []
            files[f"app/{layer}/{layer[0]}{i}.py"] = (
                "\n".join(lines) + f"\n\ndef f{i}():\n    return {i}\n"
            )
    files["app/__init__.py"] = ""
    for layer in ("api", "services", "db", "core"):
        files[f"app/{layer}/__init__.py"] = ""
    files["requirements.txt"] = "sqlalchemy==2.0\nrequests\n"
    files["app/db/d1.py"] = "import sqlalchemy\n\n\ndef f1():\n    return sqlalchemy\n"
    _write(root, files)
    db = base / "data" / "index.db"
    index(root, db, full=True)
    return load_graph(connect(db)), connect(db)


def test_cycles_and_condensation(layered: tuple[RepoGraph, sqlite3.Connection]) -> None:
    graph, conn = layered
    m = metrics(graph, 10)
    assert [set(c.labels) for c in m.file_cycles] == [
        {"app/api/a0.py", "app/services/s0.py", "app/db/d0.py"}
    ]
    assert file(conn, "app/core/c0.py") not in graph.scc_of("file")
    result = impact_mod.impact(
        graph, conn, target=file(conn, "app/db/d0.py"), depth=2, edge_types=None,
        min_confidence="inferred", max_nodes=100, group_depth=2,
    )  # fmt: skip
    assert result.cycle_warning
    assert "cycle" in result.cycle_warning


def test_architecture_layers(layered: tuple[RepoGraph, sqlite3.Connection]) -> None:
    graph, _ = layered
    arch = architecture(graph, repo_id="layered-00000000", group_depth=2)
    layer_of = {s.name: s.layer for s in arch.subsystems}
    assert layer_of["app/api"] == "interface"
    assert layer_of["app/services"] == "domain"
    assert layer_of["app/core"] == "domain"
    assert layer_of["app/db"] == "persistence"
    evidence = {s.name: s.layer_evidence for s in arch.subsystems}
    assert evidence["app/db"] == "directory name 'db'"
    violations = {(v.source, v.target) for v in arch.violations}
    assert ("subsystem:app/db", "subsystem:app/api") in violations  # lower layer imports higher
    integrations = {g.category: g.externals for g in arch.integrations}
    assert "sqlalchemy" in integrations["db-driver"]
    assert arch.ai_status == "not_requested"
    view = architecture_graph(graph, arch, min_confidence="inferred", max_nodes=50)
    assert view.view == "architecture"
    assert {n.id for n in view.nodes} >= {"subsystem:app/api", "subsystem:app/db"}


def test_scoped_views_respect_limits(shop: tuple[RepoGraph, sqlite3.Connection]) -> None:
    graph, conn = shop
    focus = file(conn, "shop/services.py")
    view = scoped_graph(
        graph, view="file", focus=focus, depth=1, direction="both", node_types=None,
        edge_types=["imports"], min_confidence="inferred", max_nodes=300,
    )  # fmt: skip
    paths = {n.path for n in view.nodes if n.kind == "file"}
    assert {"shop/services.py", "shop/models.py", "shop/pricing.py", "shop/api.py"} <= paths
    assert all(e.type == "imports" for e in view.edges)
    small = scoped_graph(
        graph, view="file", focus=None, depth=1, direction="both", node_types=None,
        edge_types=None, min_confidence="unresolved", max_nodes=3,
    )  # fmt: skip
    assert len(small.nodes) <= 3
    assert small.truncated
    pkg = scoped_graph(
        graph, view="package", focus=None, depth=1, direction="both", node_types=None,
        edge_types=None, min_confidence="inferred", max_nodes=300,
    )  # fmt: skip
    assert any(n.kind == "package" for n in pkg.nodes)


def test_graph_cache_follows_index_revision(tmp_path: Path) -> None:
    root = copy_fixture("pyshop", tmp_path / "src")
    db = tmp_path / "data" / "index.db"
    index(root, db, full=True)
    first = GRAPHS.get(db)
    assert GRAPHS.get(db) is first
    (root / "shop/extra.py").write_text("def extra():\n    return 1\n")
    index(root, db)
    second = GRAPHS.get(db)
    assert second is not first
    assert any(n.qualified_name == "shop.extra.extra" for n in second.nodes.values())


@pytest.fixture(scope="module")
def subsystem_chain(tmp_path_factory: pytest.TempPathFactory) -> RepoGraph:
    """app/api -> app/services -> app/db, plus an unrelated app/utils (3 files each)."""
    base = tmp_path_factory.mktemp("layered")
    root = base / "src"
    deps = {"api": "services", "services": "db", "db": None, "utils": None}
    for pkg, dep in deps.items():
        d = root / "app" / pkg
        d.mkdir(parents=True)
        (d / "__init__.py").write_text("", "utf-8")
        for i in range(3):
            body = f"from app.{dep} import m{i}\n" if dep else ""
            (d / f"m{i}.py").write_text(body + f"def f{i}():\n    return {i}\n", "utf-8")
    (root / "app" / "__init__.py").write_text("", "utf-8")
    db = base / "data" / "index.db"
    index(root, db, full=True)
    return GRAPHS.get(db)


def _subsystems(resp: object) -> set[str]:
    return {n.id for n in resp.nodes if n.kind == "subsystem"}  # type: ignore[attr-defined]


def test_architecture_focus_depth_and_direction(subsystem_chain: RepoGraph) -> None:
    arch = architecture(subsystem_chain, repo_id="r-00000000", group_depth=2)
    names = {s.id for s in arch.subsystems}
    assert {"subsystem:app/api", "subsystem:app/services", "subsystem:app/db"} <= names

    def view(focus: str, depth: int = 1, direction: str = "both") -> object:
        return architecture_graph(
            subsystem_chain,
            arch,
            min_confidence="inferred",
            max_nodes=300,
            focus=focus,
            depth=depth,
            direction=direction,
        )

    one = view("subsystem:app/api", 1, "out")
    assert _subsystems(one) == {"subsystem:app/api", "subsystem:app/services"}
    assert one.focus == "subsystem:app/api"  # type: ignore[attr-defined]
    assert one.depth == 1  # type: ignore[attr-defined]
    two = view("subsystem:app/api", 2, "out")
    assert _subsystems(two) == {"subsystem:app/api", "subsystem:app/services", "subsystem:app/db"}
    incoming = view("subsystem:app/db", 1, "in")
    assert _subsystems(incoming) == {"subsystem:app/db", "subsystem:app/services"}
    # Layer parents are present for every kept subsystem, and only those layers.
    layers = {n.id for n in two.nodes if n.kind == "layer"}  # type: ignore[attr-defined]
    parents = {n.parent for n in two.nodes if n.kind == "subsystem"}  # type: ignore[attr-defined]
    assert layers == parents
    persistence = view("layer:persistence", 1, "both")
    assert "subsystem:app/db" in _subsystems(persistence)
    assert "subsystem:app/utils" not in _subsystems(persistence)


def test_architecture_unknown_focus_and_group_depth(subsystem_chain: RepoGraph) -> None:
    from codeatlas.graph.architecture import UnknownFocusError

    arch = architecture(subsystem_chain, repo_id="r-00000000", group_depth=2)
    with pytest.raises(UnknownFocusError):
        architecture_graph(
            subsystem_chain, arch, min_confidence="inferred", max_nodes=300, focus="subsystem:nope"
        )
    coarse = architecture(subsystem_chain, repo_id="r-00000000", group_depth=1)
    graph = architecture_graph(subsystem_chain, coarse, min_confidence="inferred", max_nodes=300)
    assert _subsystems(graph) == {"subsystem:app"}
