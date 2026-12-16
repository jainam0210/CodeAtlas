"""SPEC §6.4: import and call resolution with honest confidence, for every language."""

from __future__ import annotations

import json
import sqlite3
from pathlib import Path

import pytest
from helpers import FIXTURES, connect, copy_fixture, edge_set, edges, index

from codeatlas.resolve.common import Target
from codeatlas.resolve.context import GlobalIndex, Lookup
from codeatlas.resolve.registry import RESOLVERS, language_matrix
from codeatlas.server.models.settings import LanguagesResponse
from codeatlas.store.index_store import get_meta_json


@pytest.fixture(scope="module")
def indexed(tmp_path_factory: pytest.TempPathFactory) -> dict[str, sqlite3.Connection]:
    base = tmp_path_factory.mktemp("resolve")
    out = {}
    for repo in sorted(p.name for p in FIXTURES.iterdir()):
        root = copy_fixture(repo, base / "src")
        db = base / "data" / repo / "index.db"
        report = index(root, db, full=True)
        assert report.errors == [], report.errors
        out[repo] = connect(db)
    return out


def has(conn: sqlite3.Connection, *expected: tuple[str, str, str, str]) -> None:
    present = edge_set(conn)
    missing = [e for e in expected if e not in present]
    assert not missing, missing


def unresolved(conn: sqlite3.Connection, name: str) -> dict[str, object]:
    found = [e for e in edges(conn) if e["confidence"] == "unresolved" and e["name"] == name]
    assert len(found) == 1, found
    return json.loads(str(found[0]["meta"]))  # type: ignore[no-any-return]


def test_python(indexed: dict[str, sqlite3.Connection]) -> None:
    c = indexed["pyshop"]
    has(
        c,
        ("imports", "shop/services.py", "shop/models.py", "confirmed"),
        # `from . import pricing` runs the package and imports its submodule.
        ("imports", "shop/services.py", "shop/__init__.py", "confirmed"),
        ("imports", "shop/services.py", "shop/pricing.py", "confirmed"),
        ("imports", "shop/__init__.py", "shop/models.py", "confirmed"),  # relative
        ("imports", "shop/services.py", "json", "confirmed"),  # stdlib external
        ("imports", "shop/api.py", "fastapi", "confirmed"),  # third-party external
        ("references", "shop/__init__.py", "shop.models.Order", "confirmed"),
        ("inherits", "shop.models.Order", "shop.models.Base", "confirmed"),
        ("calls", "shop.services.OrderService.place", "shop.pricing.apply_discount", "confirmed"),
        ("calls", "shop.services.OrderService.place", "shop.models.Order.__init__", "confirmed"),
        ("calls", "shop.models.Order.save", "shop.models.Base.save", "confirmed"),  # super()
        ("calls", "shop.models.Base.save", "shop.models.Base.validate", "confirmed"),  # self
        ("calls", "tests.test_pricing.test_discount", "shop.pricing.apply_discount", "confirmed"),
        # A local variable's type is inferred from its constructor: never "confirmed".
        ("calls", "shop.services.OrderService.place", "shop.models.Order.total", "inferred"),
        ("calls", "shop.api.create_order", "shop.services.OrderService.place", "inferred"),
        ("routes_to", "shop/api.py", "shop.api.get_order", "confirmed"),
        ("tests", "tests/test_pricing.py", "shop/pricing.py", "confirmed"),
        ("depends_on", "pyproject.toml", "fastapi", "confirmed"),
    )
    meta = unresolved(c, "getattr(self, name)")
    assert "getattr" in str(meta["reason"])
    # json.dumps is a call into the standard library: no in-repo edge is invented for it.
    assert not [e for e in edges(c, ["calls"]) if str(e["name"]).startswith("json.")]
    externals = dict(c.execute("SELECT name, ecosystem FROM externals").fetchall())
    assert externals["json"] == "stdlib"
    assert externals["fastapi"] == "pypi"


def test_typescript_and_javascript(indexed: dict[str, sqlite3.Connection]) -> None:
    c = indexed["tsweb"]
    has(
        c,
        ("imports", "src/index.ts", "src/lib/format.ts", "confirmed"),  # tsconfig paths
        ("imports", "src/cart.ts", "src/lib/index.ts", "confirmed"),  # directory index
        ("imports", "web/legacy.js", "src/lib/format.ts", "confirmed"),  # require()
        ("imports", "src/index.ts", "express", "confirmed"),
        ("references", "src/cart.ts", "src/lib/format.formatPrice", "confirmed"),  # export *
        ("calls", "src/cart.Cart.describe", "src/lib/format.formatPrice", "confirmed"),
        ("calls", "src/cart.Cart.describe", "src/cart.Cart.total", "confirmed"),  # this.
        ("calls", "src/index.ts", "src/cart.Cart", "confirmed"),  # new
        ("calls", "src/index.ts", "src/cart.Cart.add", "inferred"),
        ("calls", "web/legacy.show", "src/lib/format.formatPrice", "confirmed"),
        ("tests", "src/cart.test.ts", "src/cart.ts", "confirmed"),
        ("depends_on", "package.json", "express", "confirmed"),
    )
    endpoints = c.execute("SELECT method, path, framework FROM endpoints").fetchall()
    assert [tuple(r) for r in endpoints] == [("GET", "/cart", "express")]


def test_go(indexed: dict[str, sqlite3.Connection]) -> None:
    c = indexed["goapi"]
    has(
        c,
        ("imports", "main.go", "store/store.go", "confirmed"),  # via go.mod module path
        ("imports", "main.go", "net/http", "confirmed"),
        ("calls", "example.com/goapi.main", "example.com/goapi/store.New", "confirmed"),
        ("calls", "example.com/goapi.main", "example.com/goapi/store.Store.Count", "inferred"),
        ("tests", "store/store_test.go", "store/store.go", "inferred"),
        ("depends_on", "go.mod", "github.com/go-chi/chi/v5", "confirmed"),
    )
    # t.Fatal is a method of an external type: no edge, and no false "unresolved" noise.
    assert not [e for e in edges(c) if e["name"] == "t.Fatal"]


def test_java_and_kotlin(indexed: dict[str, sqlite3.Connection]) -> None:
    j = indexed["javalib"]
    java = "src/main/java/com/acme"
    has(
        j,
        ("imports", f"{java}/App.java", f"{java}/util/Greeter.java", "confirmed"),
        ("inherits", "com.acme.util.Greeter", "com.acme.util.BaseGreeter", "confirmed"),
        ("implements", "com.acme.util.Greeter", "com.acme.util.Named", "confirmed"),
        ("calls", "com.acme.util.Greeter.greet", "com.acme.util.BaseGreeter.prefix", "confirmed"),
        ("calls", "com.acme.App.main", "com.acme.util.Greeter.Greeter", "confirmed"),
        ("calls", "com.acme.App.main", "com.acme.util.Greeter.greet", "inferred"),
        ("routes_to", f"{java}/web/HelloController.java", "com.acme.web.HelloController.hello",
         "confirmed"),
    )  # fmt: skip
    k = indexed["ktapp"]
    has(
        k,
        ("inherits", "com.acme.CachedRepo", "com.acme.Repo", "confirmed"),
        ("calls", "com.acme.CachedRepo.find", "com.acme.Repo.find", "confirmed"),  # super
        ("calls", "com.acme.main", "com.acme.makeRepo", "confirmed"),  # same package
    )
    meta = unresolved(k, "repo.find")
    assert meta["candidates"] == ["com.acme.CachedRepo.find", "com.acme.Repo.find"]
    # Gradle DSL calls in build.gradle.kts are not repository edges.
    assert not [e for e in edges(k) if e["name"] in ("plugins", "kotlin")]


def test_rust(indexed: dict[str, sqlite3.Connection]) -> None:
    c = indexed["rscli"]
    has(
        c,
        ("imports", "src/main.rs", "src/config.rs", "confirmed"),
        ("references", "src/main.rs", "rscli::config::Config", "confirmed"),
        ("implements", "rscli::config::Config", "rscli::config::Describe", "confirmed"),
        # SPEC §6.4: Rust calls are never more than inferred.
        ("calls", "rscli::main", "rscli::config::Config::load", "inferred"),
        ("calls", "rscli::config::Config::describe", "rscli::config::Config::name", "inferred"),
        ("depends_on", "Cargo.toml", "serde", "confirmed"),
    )
    meta = unresolved(c, "cfg.describe")
    assert "ambiguous" in str(meta["reason"])
    imports = [e for e in edges(c, ["imports"]) if e["src"] == "src/main.rs"]
    assert len(imports) == 2  # `mod config;` and one `use` statement, not one per name


def test_c_and_cpp(indexed: dict[str, sqlite3.Connection]) -> None:
    has(
        indexed["cutil"],
        ("imports", "src/main.c", "include/mathx.h", "confirmed"),
        ("imports", "src/main.c", "stdio.h", "confirmed"),
        ("calls", "src/mathx.c::cube", "src/mathx.c::square", "confirmed"),
        ("calls", "src/main.c::main", "src/mathx.c::cube", "inferred"),  # declared in a header
    )
    has(
        indexed["cppgeo"],
        ("imports", "main.cpp", "shape.hpp", "confirmed"),
        ("inherits", "shape.hpp::Circle", "shape.hpp::Shape", "confirmed"),
        ("calls", "main.cpp::main", "shape.cpp::Circle::area", "inferred"),
    )


def test_every_unresolved_edge_explains_itself(indexed: dict[str, sqlite3.Connection]) -> None:
    for conn in indexed.values():
        for e in edges(conn):
            assert e["confidence"] in ("confirmed", "inferred", "unresolved")
            if e["confidence"] == "unresolved":
                assert e["dst"] is None or e["dst_kind"] is None
                assert json.loads(str(e["meta"])).get("reason"), e


def _write(root: Path, files: dict[str, str]) -> None:
    for rel, text in files.items():
        p = root / rel
        p.parent.mkdir(parents=True, exist_ok=True)
        p.write_text(text)


def test_python_edge_cases(tmp_path: Path) -> None:
    root = tmp_path / "repo"
    _write(
        root,
        {
            "app/__init__.py": "from .core.engine import Engine as Engine\n",
            "app/core/__init__.py": "",
            "app/core/engine.py": "class Engine:\n    def run(self):\n        return helper()\n\n"
            "def helper():\n    return 1\n",
            "app/main.py": "import app.core.engine as eng\nfrom app import Engine\n"
            "from app.core import *\nimport requests\nimport missing_local_mod\n\n"
            "def go():\n    eng.helper()\n    Engine().run()\n    eval('x')\n"
            "    requests.get('u')\n",
            "nspkg/sub/mod.py": "def f():\n    return 2\n",  # namespace package (no __init__)
            "use_ns.py": "from nspkg.sub.mod import f\n\nf()\n",
        },
    )
    db = tmp_path / "data" / "index.db"
    index(root, db, full=True)
    c = connect(db)
    has(
        c,
        ("imports", "app/main.py", "app/core/engine.py", "confirmed"),
        ("references", "app/main.py", "app.core.engine.Engine", "confirmed"),  # via re-export
        ("calls", "app.main.go", "app.core.engine.helper", "confirmed"),  # module alias
        ("calls", "app.main.go", "app.core.engine.Engine", "confirmed"),
        ("calls", "app.core.engine.Engine.run", "app.core.engine.helper", "confirmed"),
        ("calls", "use_ns.py", "nspkg.sub.mod.f", "confirmed"),
        ("imports", "app/main.py", "requests", "confirmed"),
    )
    assert "eval" in str(unresolved(c, "eval")["reason"])
    externals = dict(c.execute("SELECT name, ecosystem FROM externals").fetchall())
    assert externals["requests"] == "pypi"
    # An import that matches nothing in the repo is recorded as a third-party package, not
    # silently dropped; there is no repo file to point at.
    assert "missing_local_mod" in externals


def test_typescript_edge_cases(tmp_path: Path) -> None:
    root = tmp_path / "repo"
    _write(
        root,
        {
            "package.json": '{"name": "root", "workspaces": ["packages/*"]}',
            "packages/util/package.json": '{"name": "@acme/util", "main": "src/index.ts"}',
            "packages/util/src/index.ts": "export function slug(s: string) { return s; }\n"
            "export default class Store { get() { return 1; } }\n",
            "app/main.ts": "import * as util from '@acme/util';\nimport Store from '@acme/util';\n"
            "import type { Thing } from './types';\nimport fs from 'node:fs';\n"
            "import { nope } from './missing';\n"
            "export async function run() {\n  util.slug('a');\n  new Store().get();\n"
            "  const m = await import('./lazy');\n  fs.readFileSync('x');\n}\n",
            "app/types.ts": "export interface Thing { id: string }\n",
            "app/lazy.ts": "export const x = 1;\n",
        },
    )
    db = tmp_path / "data" / "index.db"
    index(root, db, full=True)
    c = connect(db)
    has(
        c,
        ("imports", "app/main.ts", "packages/util/src/index.ts", "confirmed"),  # workspace
        ("calls", "app/main.run", "packages/util/src/index.slug", "confirmed"),  # namespace
        ("calls", "app/main.run", "packages/util/src/index.Store", "confirmed"),  # default
        ("imports", "app/main.ts", "app/types.ts", "confirmed"),
        # A dynamic import() belongs to the function that runs it.
        ("imports", "app/main.run", "app/lazy.ts", "confirmed"),
        ("imports", "app/main.ts", "fs", "confirmed"),  # node: prefix normalized
    )
    metas = {str(e["dst"]): json.loads(str(e["meta"])) for e in edges(c, ["imports"]) if e["dst"]}
    assert metas["app/types.ts"].get("type_only") is True
    assert metas["app/lazy.ts"].get("dynamic") is True
    assert "no file found" in str(unresolved(c, "./missing")["reason"])
    externals = dict(c.execute("SELECT name, ecosystem FROM externals").fetchall())
    assert externals["fs"] == "node"


def test_python_absolute_imports_skip_sibling_submodules(tmp_path: Path) -> None:
    """B2: flask has its own ``typing.py``; ``import typing`` there is the standard library."""
    root = tmp_path / "repo"
    _write(
        root,
        {
            "src/pkg/__init__.py": "from .app import App\n",
            "src/pkg/typing.py": "TypeVar = object\n\ndef cast(): ...\n",
            "src/pkg/click.py": "def echo(): ...\n",
            "src/pkg/json/__init__.py": "def dumps(): ...\n",
            "src/pkg/app.py": (
                "import json\n"
                "import typing as t\n"
                "from typing import cast\n"
                "import click\n"
                "from . import typing as own\n"
                "from .json import dumps\n"
                "from pkg.typing import cast as own_cast\n\n"
                "class App:\n"
                "    def run(self):\n"
                "        t.cast()\n"
                "        own.cast()\n"
                "        click.echo()\n"
            ),
            "tests/test_app.py": "import typing\nimport pkg.typing\n",
            # A repository package may share a name with a standard library package.
            "test/__init__.py": "",
            "test/helpers.py": "def setup(): ...\n",
            "main.py": "import test.helpers\nimport queue\nimport util\n",
            "queue.py": "",
            "util.py": "",
        },
    )
    db = tmp_path / "data" / "index.db"
    index(root, db, full=True)
    conn = connect(db)
    imports = {
        (str(e["src"]), str(e["name"]), str(e["dst"]), str(e["confidence"]))
        for e in edges(conn, ["imports"])
    }
    app = "src/pkg/app.py"
    assert (app, "typing", "typing", "confirmed") in imports
    assert (app, "json", "json", "confirmed") in imports
    assert (app, "click", "click", "confirmed") in imports  # third-party, not pkg/click.py
    assert (app, "pkg.typing", "src/pkg/typing.py", "confirmed") in imports
    assert ("tests/test_app.py", "typing", "typing", "confirmed") in imports
    assert ("tests/test_app.py", "pkg.typing", "src/pkg/typing.py", "confirmed") in imports
    assert ("main.py", "test.helpers", "test/helpers.py", "confirmed") in imports
    assert ("main.py", "queue", "queue", "confirmed") in imports
    assert ("main.py", "util", "util.py", "confirmed") in imports
    calls = {(str(e["name"]), str(e["dst"])) for e in edges(conn, ["calls"])}
    assert ("own.cast", "pkg.typing.cast") in calls  # the relative import still resolves
    assert not any(name in ("t.cast", "click.echo") for name, _ in calls)


def test_python_package_import_cycles(tmp_path: Path) -> None:
    root = FIXTURES.parent / "import_cycles" / "python"
    db = tmp_path / "index.db"
    report = index(root, db, full=True)
    assert report.files_total == report.resolved == 5
    assert report.errors == []
    with connect(db) as conn:
        has(
            conn,
            ("imports", "flasklike/views.py", "flasklike/helpers.py", "confirmed"),
            ("imports", "flasklike/helpers.py", "flasklike/__init__.py", "confirmed"),
            ("calls", "client.py", "flasklike.views.render", "confirmed"),
            ("calls", "flasklike.helpers.dispatch", "flasklike.views.render", "confirmed"),
            ("calls", "flasklike.views.render", "flasklike.helpers.decorate", "confirmed"),
            ("calls", "flasklike.views.render", "flasklike.helpers.label", "confirmed"),
        )
        assert unresolved(conn, "flasklike.missing")["reason"] == "import cycle"
        assert unresolved(conn, "missing")["reason"] == "import cycle"
        assert unresolved(conn, "star_loop")["reason"] == "import cycle"
        star_references = [e for e in edges(conn, ["references"]) if e["name"] == ".star_loop"]
        assert len(star_references) == 1
        assert star_references[0]["confidence"] == "unresolved"
        assert json.loads(str(star_references[0]["meta"]))["reason"] == "import cycle"


def test_typescript_and_javascript_export_cycles(tmp_path: Path) -> None:
    root = FIXTURES.parent / "import_cycles" / "typescript"
    db = tmp_path / "index.db"
    report = index(root, db, full=True)
    assert report.files_total == report.resolved == 5
    assert report.errors == []
    with connect(db) as conn:
        has(
            conn,
            ("imports", "barrel.ts", "second.ts", "confirmed"),
            ("imports", "second.ts", "barrel.ts", "confirmed"),
            ("references", "client.js", "leaf.anchored", "confirmed"),
            ("calls", "client.js", "leaf.anchored", "confirmed"),
        )
        for name in ("namedLoop", "localLoop", "starLoop", "barrel.starLoop", "./barrel#starLoop"):
            assert unresolved(conn, name)["reason"] == "import cycle"


def test_memo_recursion_and_exception_cleanup() -> None:
    ctx = Lookup(GlobalIndex([], []))

    def cycle() -> Target:
        ctx.note("file:1")
        return ctx.memo("member", cycle, on_cycle=lambda: Target.none("import cycle"))

    with ctx.tracking() as first:
        assert ctx.memo("member", cycle).reason == "import cycle"
    with ctx.tracking() as cached:
        assert ctx.memo("member", cycle).reason == "import cycle"
    assert first.keys == cached.keys == {"file:1"}

    def fail() -> int:
        ctx.note("file:2")
        raise RuntimeError("unexpected error")

    with ctx.tracking() as failed, pytest.raises(RuntimeError, match="unexpected error"):
        ctx.memo("retry", fail)
    assert failed.keys == {"file:2"}
    assert ctx.memo("retry", lambda: 3) == 3


def test_language_matrix_matches_the_api_model() -> None:
    langs = LanguagesResponse.model_validate({"languages": language_matrix()}).languages
    by_name = {lang.language: lang for lang in langs}
    for name in ("python", "typescript", "javascript", "go", "java", "kotlin", "rust", "c", "cpp"):
        assert name in RESOLVERS
        assert by_name[name].features.symbols == "full"
        assert by_name[name].features.semantic_search == "full"
    assert by_name["python"].tier == "deep"
    assert by_name["go"].tier == "standard"
    assert by_name["markdown"].features.calls == "none"


@pytest.mark.parametrize(
    ("repo", "expected"),
    [
        (
            "pyshop",
            [
                ("project_script", "pyproject.toml", 7, "shop.cli:main"),
                ("python_main", "shop/cli.py", 8, None),
            ],
        ),
        ("goapi", [("go_main", "main.go", 10, None)]),
        ("rscli", [("rust_main", "src/main.rs", 5, None)]),
        ("javalib", [("jvm_main", "src/main/java/com/acme/App.java", 6, None)]),
    ],
)
def test_entry_points(
    indexed: dict[str, sqlite3.Connection], repo: str, expected: list[tuple[object, ...]]
) -> None:
    found = get_meta_json(indexed[repo], "entry_points", [])
    assert [(e["kind"], e["path"], e["line"], e["command"]) for e in found] == expected


def test_config_files_are_detected_not_executed(indexed: dict[str, sqlite3.Connection]) -> None:
    deps = {
        repo: sorted(
            r[0]
            for r in conn.execute(
                "SELECT x.name FROM edges e JOIN externals x ON x.id = e.dst_id "
                "WHERE e.type = 'depends_on'"
            )
        )
        for repo, conn in indexed.items()
    }
    assert deps["pyshop"] == ["fastapi", "requests"]
    assert deps["tsweb"] == ["express", "typescript"]
    assert deps["goapi"] == ["github.com/go-chi/chi/v5"]
    assert deps["rscli"] == ["serde"]  # Cargo.toml read as TOML; build.rs never runs
    configs = {
        r[0] for r in indexed["pyshop"].execute("SELECT path FROM files WHERE is_config = 1")
    }
    assert {"pyproject.toml", "Dockerfile", ".github/workflows/ci.yml", ".env.example"} <= configs
