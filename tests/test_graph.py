"""SPEC §7: graph build, metrics, SCCs, impact analysis, call paths, architecture."""

from __future__ import annotations

import signal
import sqlite3
import time
from collections.abc import Iterator
from concurrent.futures import ThreadPoolExecutor
from contextlib import contextmanager
from pathlib import Path

import pytest
from helpers import connect, copy_fixture, index

from codeatlas.graph import impact as impact_mod
from codeatlas.graph import model, views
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


# -- Step 8: termination, the call tree and the cache -----------------------------------------
def _graph(tmp_path: Path, files: dict[str, str]) -> tuple[RepoGraph, sqlite3.Connection]:
    _write(tmp_path / "src", files)
    db = tmp_path / "data" / "index.db"
    index(tmp_path / "src", db, full=True)
    return load_graph(connect(db)), connect(db)


@contextmanager
def _time_limit(seconds: float) -> Iterator[None]:
    """Fail instead of looping (and allocating) for ever."""

    def expired(*_: object) -> None:
        raise AssertionError(f"still running after {seconds} s")

    previous = signal.signal(signal.SIGALRM, expired)
    signal.setitimer(signal.ITIMER_REAL, seconds)
    try:
        yield
    finally:
        signal.setitimer(signal.ITIMER_REAL, 0)
        signal.signal(signal.SIGALRM, previous)


@pytest.mark.parametrize("depth", [2, 5])
def test_symbol_impact_ends_on_an_import_cycle(tmp_path: Path, depth: int) -> None:
    """G01: a.foo -> b.py imports a.py -> a.py imports b.py -> ... never ended."""
    graph, conn = _graph(
        tmp_path,
        {
            "a.py": "import b\n\n\ndef foo():\n    return 1\n",
            "b.py": "import a\n",
            "c.py": "import b\n",
        },
    )
    target = sym(conn, "a.foo")
    with _time_limit(1):
        result = impact_mod.impact(
            graph, conn, target=target, depth=depth, edge_types=None,
            min_confidence="inferred", max_nodes=100, group_depth=1,
        )  # fmt: skip
    found = {n.label: n for n in result.direct + result.transitive}
    assert {k: n.depth for k, n in found.items()} == {"b.py": 1, "c.py": 2}
    assert found["c.py"].reason == "imports b.py which imports a.py"
    assert all(len(n.path_edges) == n.depth for n in found.values())


def test_symbol_impact_keeps_real_dependencies_of_its_own_file(tmp_path: Path) -> None:
    """The containing file is left out of cycles only: module-level code that calls the
    symbol, directly or through another module, is still impacted."""
    graph, conn = _graph(
        tmp_path,
        {
            "a.py": "import b\n\n\ndef foo():\n    return 1\n\n\nb.bar()\n",
            "b.py": "import a\n\n\ndef bar():\n    return a.foo()\n",
        },
    )
    with _time_limit(1):
        result = impact_mod.impact(
            graph, conn, target=sym(conn, "a.foo"), depth=4, edge_types=None,
            min_confidence="inferred", max_nodes=100, group_depth=1,
        )  # fmt: skip
    found = {n.label: n for n in result.direct + result.transitive}
    assert {k: n.depth for k, n in found.items()} == {"b.bar": 1, "b.py": 1, "a.py": 2}
    assert found["a.py"].reason == "calls b.bar which calls a.foo"


def test_call_graph_is_a_tree_of_the_requested_depth(tmp_path: Path) -> None:
    """G02: at depth 1, calls made by B must not show up; B was never expanded."""
    graph, conn = _graph(
        tmp_path,
        {"m.py": "def a():\n    b()\n    c()\n\n\ndef b():\n    c()\n    a()\n\n\n"
                 "def c():\n    d()\n\n\ndef d():\n    return 1\n"},
    )  # fmt: skip
    names = {sym(conn, f"m.{n}"): n for n in "abcd"}

    def calls(depth: int) -> set[str]:
        cg = impact_mod.callgraph(
            graph, entry=sym(conn, "m.a"), depth=depth, min_confidence="inferred", max_nodes=50
        )
        assert len(cg.edges) == len(cg.nodes) - 1
        assert all(e.confidence_counts.confirmed == e.count == 1 for e in cg.edges)
        return {f"{names[e.source]}{names[e.target]}" for e in cg.edges}

    assert calls(1) == {"ab", "ac"}
    assert calls(2) == {"ab", "ac", "cd"}


def test_focused_graph_builds_its_node_set_once(
    tmp_path: Path, monkeypatch: pytest.MonkeyPatch
) -> None:
    """G03: totals cost one pass over the edges, not one set per edge."""
    files = {f"m{i}.py": "import hub\n" for i in range(40)} | {"hub.py": "X = 1\n"}
    graph, conn = _graph(tmp_path, files)
    built = 0

    class CountingSet(set[str]):
        def __init__(self, *args: object) -> None:
            nonlocal built
            built += 1
            super().__init__(*args)  # type: ignore[arg-type]

    monkeypatch.setattr(views, "set", CountingSet, raising=False)
    view = scoped_graph(
        graph, view="file", focus=file(conn, "hub.py"), depth=1, direction="both",
        node_types=None, edge_types=["imports"], min_confidence="inferred", max_nodes=2,
    )  # fmt: skip
    assert (view.total_nodes, view.total_edges, len(view.nodes)) == (41, 40, 2)
    assert built < 41 + 15  # one per visited node, plus a constant; none per edge


def test_graph_cache_loads_once_and_stays_within_its_budget(
    tmp_path: Path, monkeypatch: pytest.MonkeyPatch
) -> None:
    dbs = []
    for name in ("one", "two", "three"):
        _write(tmp_path / name, {"m.py": "def f():\n    return 1\n"})
        dbs.append(tmp_path / f"{name}.db")
        index(tmp_path / name, dbs[-1], full=True)
    loads: list[int] = []
    real = model.load_graph

    def slow_load(conn: sqlite3.Connection) -> RepoGraph:
        loads.append(1)
        time.sleep(0.1)
        return real(conn)

    monkeypatch.setattr(model, "load_graph", slow_load)
    cache = model.GraphCache()
    with ThreadPoolExecutor(8) as pool:
        graphs = list(pool.map(cache.get, [dbs[0]] * 8))
    assert len(loads) == 1
    assert all(g is graphs[0] for g in graphs)
    # Room for two graphs: the least recently used one goes.
    monkeypatch.setattr(model, "GRAPH_CACHE_BYTES", 2 * graphs[0].estimated_bytes())
    two = cache.get(dbs[1])
    assert cache.get(dbs[0]) is graphs[0]
    cache.get(dbs[2])
    assert cache.get(dbs[0]) is graphs[0]
    assert cache.get(dbs[1]) is not two


def test_derived_views_are_built_once(shop: tuple[RepoGraph, sqlite3.Connection]) -> None:
    graph, _ = shop
    built: list[int] = []

    def build() -> int:
        built.append(1)
        time.sleep(0.05)
        return len(graph.pagerank("file"))  # builders may use other derived values

    with ThreadPoolExecutor(8) as pool:
        values = set(pool.map(lambda _: graph.memo("test:once", build), range(8)))
    assert len(values) == len(built) == 1
