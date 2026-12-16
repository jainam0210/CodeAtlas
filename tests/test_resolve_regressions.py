"""Regression tests for the resolver findings of docs/REVIEW.md (R01, R02, R04-R10): names resolve
in the scope that binds them, and an ambiguous target is never a confirmed edge."""

from __future__ import annotations

import json
import sqlite3
from pathlib import Path
from typing import NamedTuple

import pytest
from helpers import connect, index
from test_incremental import assert_matches_full_rebuild


class Edge(NamedTuple):
    src: str
    name: str
    dst: str | None  # qualified name, path or package; None when unresolved
    path: str | None  # file of the destination symbol
    confidence: str


def build(
    tmp_path: Path, files: dict[str, str], *, broken: tuple[str, ...] = ()
) -> sqlite3.Connection:
    root = tmp_path / "repo"
    for rel, text in files.items():
        path = root / rel
        path.parent.mkdir(parents=True, exist_ok=True)
        path.write_text(text)
    db = tmp_path / "data" / "index.db"
    report = index(root, db, full=True)
    assert [e["path"] for e in report.errors] == list(broken)
    return connect(db)


def found(conn: sqlite3.Connection, edge_type: str = "calls") -> set[Edge]:
    rows = conn.execute(
        """
        SELECT COALESCE(ss.qualified_name, sf.path), e.dst_name,
               COALESCE(ds.qualified_name, df.path, x.name), dsf.path, e.confidence
        FROM edges e
        LEFT JOIN symbols ss ON e.src_kind = 'symbol' AND ss.id = e.src_id
        LEFT JOIN files sf ON e.src_kind = 'file' AND sf.id = e.src_id
        LEFT JOIN symbols ds ON e.dst_kind = 'symbol' AND ds.id = e.dst_id
        LEFT JOIN files dsf ON dsf.id = ds.file_id
        LEFT JOIN files df ON e.dst_kind = 'file' AND df.id = e.dst_id
        LEFT JOIN externals x ON e.dst_kind = 'external' AND x.id = e.dst_id
        WHERE e.type = ?
        """,
        (edge_type,),
    )
    return {Edge(*r) for r in rows}


def targets(conn: sqlite3.Connection, edge_type: str = "calls") -> dict[tuple[str, str], object]:
    """(source, name as written) -> (destination, confidence), or the reason if unresolved."""
    out: dict[tuple[str, str], object] = {}
    for e in found(conn, edge_type):
        assert (e.src, e.name) not in out, e
        out[e.src, e.name] = (e.dst, e.confidence) if e.dst else reason(conn, e)
    return out


def reason(conn: sqlite3.Connection, edge: Edge) -> str:
    rows = conn.execute(
        "SELECT meta_json FROM edges WHERE dst_name = ? AND confidence = 'unresolved'", (edge.name,)
    ).fetchall()
    return str(json.loads(rows[0][0])["reason"])


# -- R01: Python scopes ---------------------------------------------------------------------
PY_MODULES = {
    "a.py": "def work(): ...\n\nclass Base:\n    def run(self): ...\n",
    "b.py": "def work(): ...\n\nclass Base:\n    def run(self): ...\n",
}


def test_python_imports_belong_to_the_function_that_contains_them(tmp_path: Path) -> None:
    conn = build(
        tmp_path,
        {
            **PY_MODULES,
            "use.py": (
                "def first():\n"
                "    from a import work\n"
                "    def inner():\n"
                "        work()\n"
                "    work()\n\n"
                "def second():\n"
                "    from b import work\n"
                "    work()\n\n"
                "def module_first():\n"
                "    import a as mod\n"
                "    mod.work()\n\n"
                "def module_second():\n"
                "    import b as mod\n"
                "    mod.work()\n\n"
                "def make_first():\n"
                "    from a import Base\n"
                "    class Child(Base): ...\n"
                "    return Child\n\n"
                "def make_second():\n"
                "    from b import Base\n"
                "    class Child(Base): ...\n"
                "    return Child\n"
            ),
            # A name bound inside a function is not a member of the module.
            "client.py": "from use import work\n\nwork()\n",
        },
    )
    calls = targets(conn)
    assert calls["use.first", "work"] == ("a.work", "confirmed")
    assert calls["use.first.inner", "work"] == ("a.work", "confirmed")
    assert calls["use.second", "work"] == ("b.work", "confirmed")
    assert calls["use.module_first", "mod.work"] == ("a.work", "confirmed")
    assert calls["use.module_second", "mod.work"] == ("b.work", "confirmed")
    assert "ambiguous" in str(calls["client.py", "work"])
    bases = targets(conn, "inherits")
    assert bases["use.make_first.Child", "Base"] == ("a.Base", "confirmed")
    assert bases["use.make_second.Child", "Base"] == ("b.Base", "confirmed")


def test_python_parameters_and_assignments_shadow_imports(tmp_path: Path) -> None:
    conn = build(
        tmp_path,
        {
            **PY_MODULES,
            "use.py": (
                "from a import Base, work\n"
                "import b\n\n"
                "def plain():\n    work()\n\n"
                "def parameter(work):\n    work()\n\n"
                "def assigned(flag):\n    work = flag\n    work()\n\n"
                "def looped(items):\n    for work in items:\n        work()\n\n"
                "def outer(work):\n    def inner():\n        work()\n    return inner\n\n"
                "def in_lambda():\n    return lambda work: work()\n\n"
                "def in_comprehension(items):\n    return [work() for work in items]\n\n"
                "def module_parameter(b):\n    b.work()\n\n"
                "def factory(Base):\n    class Child(Base): ...\n    return Child\n\n"
                "def rebound(flag):\n"
                "    from b import work\n"
                "    if flag:\n"
                "        work = flag\n"
                "    work()\n"
            ),
        },
    )
    calls = targets(conn)
    assert calls["use.plain", "work"] == ("a.work", "confirmed")
    local = [e for e in found(conn) if e.name == "work" and e.dst is None]
    assert {e.src.removeprefix("use.") for e in local} == {
        "parameter",
        "assigned",
        "looped",
        "outer.inner",
        "in_lambda",
        "in_comprehension",
    }
    assert "local" in str(calls["use.parameter", "work"])
    assert ("use.module_parameter", "b.work") not in calls  # no method has that name
    assert targets(conn, "inherits")["use.factory.Child", "Base"] != ("a.Base", "confirmed")
    # The import is one of two values the name can have.
    assert calls["use.rebound", "work"] == ("b.work", "inferred")


def test_python_global_imports_and_conflicting_imports(tmp_path: Path) -> None:
    conn = build(
        tmp_path,
        {
            **PY_MODULES,
            "lazy.py": (
                "def load():\n    global work\n    from a import work\n\ndef use():\n    work()\n"
            ),
            "client.py": "from lazy import work\n\nwork()\n",
            "either.py": (
                "try:\n    from a import work\nexcept ImportError:\n    from b import work\n\n"
                "work()\n"
            ),
            "same.py": (
                "import pkg.one\nimport pkg.two\n\npkg.one.f()\npkg.two.g()\n"
            ),
            "pkg/__init__.py": "",
            "pkg/one.py": "def f(): ...\n",
            "pkg/two.py": "def g(): ...\n",
        },
    )  # fmt: skip
    calls = targets(conn)
    assert calls["lazy.use", "work"] == ("a.work", "confirmed")
    assert calls["client.py", "work"] == ("a.work", "confirmed")
    assert "ambiguous" in str(calls["either.py", "work"])
    assert calls["same.py", "pkg.one.f"] == ("pkg.one.f", "confirmed")
    assert calls["same.py", "pkg.two.g"] == ("pkg.two.g", "confirmed")


DEF = "def work(): ...\n\n"
IMPORT = "from a import work\n\n"
USE = "def use():\n    work()\n"


@pytest.mark.parametrize(
    ("text", "expected"),
    [
        # The later statement counts. An import may be conditional, so it is only inferred.
        (DEF + IMPORT + USE, ("a.work", "inferred")),
        (DEF + USE + "\n" + IMPORT, ("a.work", "inferred")),
        (DEF + "from a import *\n\n" + USE, ("a.work", "inferred")),
        (DEF + "from a import Base as work\n\n" + USE, ("a.Base", "inferred")),
        (DEF + "def load():\n    global work\n    from a import work\n\n" + USE,
         ("a.work", "inferred")),
        (IMPORT + DEF + USE, ("m.work", "confirmed")),
        ("from a import *\n\n" + DEF + USE, ("m.work", "confirmed")),
        # Either of the two can be the one that is used.
        ("try:\n    from a import work\nexcept ImportError:\n    def work(): ...\n\n" + USE,
         ("m.work", "inferred")),
        (DEF + "from a import work\nfrom b import work\n\n" + USE, ("m.work", "inferred")),
        # The import leads out of the repository: the definition is the best guess left.
        (DEF + "from fast import work\n\n" + USE, ("m.work", "inferred")),
        (DEF + "from fast import *\n\n" + USE, ("m.work", "inferred")),
        # Imports of other names say nothing about this one.
        (DEF + "from a import Base\nfrom empty import *\n\n" + USE, ("m.work", "confirmed")),
        # Back to the definition through another module: still the same function.
        (DEF + "from again import work\n\n" + USE, ("m.work", "confirmed")),
    ],
)  # fmt: skip
def test_python_definition_and_import_of_one_name(
    tmp_path: Path, text: str, expected: tuple[str, str]
) -> None:
    conn = build(
        tmp_path,
        {
            **PY_MODULES,
            "empty.py": "",
            "again.py": "from m import work\n",
            "m.py": text,
            "client.py": "import m\n\ndef through_module():\n    m.work()\n",
        },
    )
    calls = targets(conn)
    assert calls["m.use", "work"] == expected
    # Other modules see the same binding.
    assert calls["client.through_module", "m.work"] == expected


def test_python_module_code_runs_in_order(tmp_path: Path) -> None:
    conn = build(
        tmp_path,
        {
            **PY_MODULES,
            "before.py": "from a import work\n\nwork()\n\ndef work(): ...\n",
            "base.py": "from a import Base\n\nclass Child(Base): ...\n\nclass Base: ...\n",
            # A star import that does not provide the name changes nothing.
            "script.py": "from a import *\n\ndef main(): ...\n\nmain()\n",
        },
    )
    calls = targets(conn)
    assert calls["before.py", "work"] == ("before.work", "inferred")  # a.work is called here
    assert calls["script.py", "main"] == ("script.main", "confirmed")
    assert targets(conn, "inherits")["base.Child", "Base"] == ("base.Base", "inferred")


def test_python_names_in_files_with_syntax_errors(tmp_path: Path) -> None:
    conn = build(
        tmp_path,
        {
            **PY_MODULES,
            "m.py": (
                "from a import Base, work\n"
                "import b\n\n"
                "def plain():\n    work()\n\n"
                "def parameter(work):\n    work()\n\n"
                "def assigned(flag):\n    work = flag\n    work()\n\n"
                "def outer(work=None):\n    def inner():\n        work()\n    return inner\n\n"
                "def in_lambda():\n    return lambda work: work()\n\n"
                "def in_comprehension(items):\n    return [work() for work in items]\n\n"
                "def module_parameter(b):\n    b.work()\n\n"
                "class Child(Base): ...\n\n"
                "def broken(work:\n    work()\n"
            ),
        },
        broken=("m.py",),
    )  # fmt: skip
    status = conn.execute("SELECT parse_status FROM files WHERE path = 'm.py'").fetchone()[0]
    assert status == "partial"
    calls = targets(conn)
    assert calls["m.plain", "work"] == ("a.work", "inferred")
    for name in ("parameter", "assigned", "outer.inner", "in_lambda", "in_comprehension"):
        assert "local" in str(calls[f"m.{name}", "work"]), name
    assert ("m.module_parameter", "b.work") not in calls
    assert targets(conn, "inherits")["m.Child", "Base"] == ("a.Base", "inferred")
    # The parser may lose the parameters of the broken line, so nothing here is certain.
    assert not [e for e in found(conn) if e.path and e.confidence == "confirmed"]


# -- R02: CommonJS --------------------------------------------------------------------------
def test_commonjs_exports_are_called_through_the_require_binding(tmp_path: Path) -> None:
    conn = build(
        tmp_path,
        {
            "lib.js": "function run() {}\nmodule.exports = { run, method() {} };\n",
            "single.js": "function run() {}\nmodule.exports = run;\n",
            "klass.js": "class Store { static open() {} get() {} }\n"
            "exports = module.exports = Store;\n",
            "named.js": "function go() {}\nexports.start = go;\n",
            "barrel.js": "module.exports = require('./lib');\n",
            "parts.js": "module.exports = { start: require('./single'), lib: require('./lib') };\n",
            "indirect.js": "const impl = require('./single');\nmodule.exports = impl;\n",
            "typed.js": "class Typed { static make() {} }\nmodule.exports = Typed;\n",
            "typed.d.ts": "declare class Typed {}\nexport = Typed;\n",
            "values.js": "exports.items = [];\nexports.plain = {};\n",
            "use.js": (
                "const Typed = require('./typed');\n"
                "const { items } = require('./values');\n"
                "const values = require('./values');\n"
                "const lib = require('./lib');\n"
                "const start = require('./single');\n"
                "const Store = require('./klass');\n"
                "const named = require('./named');\n"
                "const barrel = require('./barrel');\n"
                "const parts = require('./parts');\n"
                "const indirect = require('./indirect');\n"
                "const picked = require('./lib').run;\n"
                "const express = require('express');\n"
                "const gone = require('./gone');\n"
                "function main() {\n"
                "  lib.run();\n  lib.method();\n  start();\n  new Store();\n  Store.open();\n"
                "  named.start();\n  barrel.run();\n  parts.start();\n  parts.lib.run();\n"
                "  indirect();\n  picked();\n  express();\n  lib.missing();\n  gone.run();\n"
                "  gone();\n  require('./lib').run();\n"
                "  Typed.make();\n  items.filter((x) => x.ok).map(String);\n  new values();\n"
                "}\n"
            ),
        },
    )
    calls = {name: target for (_, name), target in targets(conn).items()}
    run = ("lib.run", "confirmed")
    single = ("single.run", "confirmed")
    assert calls["lib.run"] == run
    assert calls["lib.method"] == ("lib.method", "confirmed")
    assert calls["start"] == single
    assert calls["Store"] == ("klass.Store", "confirmed")
    assert calls["Store.open"] == ("klass.Store.open", "confirmed")
    assert calls["named.start"] == ("named.go", "confirmed")
    assert calls["barrel.run"] == run
    assert calls["parts.start"] == single
    assert calls["parts.lib.run"] == run
    assert calls["indirect"] == single
    assert calls["picked"] == run
    assert calls["require('./lib').run"] == run
    assert calls["Typed.make"] == ("typed.Typed.make", "confirmed")  # not the .d.ts
    assert "is a module" in str(calls["values"])
    assert not [name for name in calls if name.startswith("items")]  # Array methods
    # A package is not in the repository; a binding that fails stays visible as unresolved.
    assert "express" not in calls
    assert "not exported" in str(calls["lib.missing"])
    assert "no file found" in str(calls["gone.run"])
    assert "no file found" in str(calls["gone"])


def test_commonjs_bindings_follow_scopes(tmp_path: Path) -> None:
    conn = build(
        tmp_path,
        {
            "a.js": "function work() {}\nmodule.exports = { work };\n",
            "b.js": "function work() {}\nmodule.exports = { work };\n",
            "use.js": (
                "const lib = require('./a');\n"
                "function first() { const m = require('./a'); m.work(); }\n"
                "function second() { const m = require('./b'); m.work(); }\n"
                "function parameter(lib) { lib.work(); }\n"
                "function local(x) { const lib = x; lib.work(); }\n"
                "function callback(xs) { xs.forEach((lib) => lib.work()); }\n"
                "function block(x) { if (x) { const lib = x; } lib.work(); }\n"
                "function either(x) {\n"
                "  if (x) { const n = require('./a'); n.work(); }\n"
                "  else { const n = require('./b'); n.work(); }\n"
                "}\n"
            ),
        },
    )
    calls = targets(conn)
    assert calls["use.first", "m.work"] == ("a.work", "confirmed")
    assert calls["use.second", "m.work"] == ("b.work", "confirmed")
    assert calls["use.block", "lib.work"] == ("a.work", "confirmed")
    for src in ("parameter", "local", "callback"):
        assert (f"use.{src}", "lib.work") not in calls
    either = {e.dst for e in found(conn) if e.src == "use.either"}
    assert either == {None}


# -- R04: Python method resolution order ----------------------------------------------------
def test_python_diamond_follows_the_c3_order(tmp_path: Path) -> None:
    conn = build(
        tmp_path,
        {
            "m.py": (
                "from vendor import External\n\n"
                "class A:\n    def f(self): ...\n\n"
                "class B(A): ...\n\n"
                "class C(A):\n    def f(self): ...\n\n"
                "class D(B, C):\n"
                "    def own(self):\n        self.f()\n"
                "    def up(self):\n        super().f()\n\n"
                "class Reversed(A, B):\n"  # TypeError at run time: no consistent order
                "    def own(self):\n        self.f()\n\n"
                "class After(External, C):\n"
                "    def own(self):\n        self.f()\n\n"
                "class Before(C, External):\n"
                "    def own(self):\n        self.f()\n\n"
                "class Loop1(Loop2):\n    def own(self):\n        self.f()\n\n"
                "class Loop2(Loop1, A): ...\n"
            ),
        },
    )
    calls = targets(conn)
    assert calls["m.D.own", "self.f"] == ("m.C.f", "confirmed")
    assert calls["m.D.up", "super().f"] == ("m.C.f", "confirmed")
    assert calls["m.Reversed.own", "self.f"] == ("m.A.f", "inferred")
    assert calls["m.After.own", "self.f"] == ("m.C.f", "inferred")  # External may define f
    assert calls["m.Before.own", "self.f"] == ("m.C.f", "confirmed")
    assert calls["m.Loop1.own", "self.f"] == ("m.A.f", "inferred")


# -- R05: star exports ------------------------------------------------------------------------
def test_conflicting_star_exports_are_unresolved(tmp_path: Path) -> None:
    conn = build(
        tmp_path,
        {
            "one.ts": "export function run() {}\nexport function only() {}\n",
            "two.ts": "export function run() {}\n",
            "barrel.ts": "export * from './one';\nexport * from './two';\n",
            "outer.ts": "export * from './barrel';\nexport * from './two';\n",
            "explicit.ts": "export * from './one';\nexport { run } from './two';\n",
            "diamond.ts": "export * from './one';\nexport * from './again';\n",
            "again.ts": "export * from './one';\n",
            "use.ts": (
                "import { run, only } from './barrel';\n"
                "import { run as nested } from './outer';\n"
                "import { run as chosen } from './explicit';\n"
                "import { run as same } from './diamond';\n"
                "run();\nonly();\nnested();\nchosen();\nsame();\n"
            ),
        },
    )
    calls = {name: target for (_, name), target in targets(conn).items()}
    assert "ambiguous" in str(calls["run"])
    assert "ambiguous" in str(calls["nested"])
    assert calls["only"] == ("one.only", "confirmed")
    assert calls["chosen"] == ("two.run", "confirmed")
    assert calls["same"] == ("one.run", "confirmed")  # twice the same function
    meta = conn.execute("SELECT meta_json FROM edges WHERE dst_name = 'run'").fetchone()[0]
    assert json.loads(meta)["candidates"] == ["one.run", "two.run"]


# -- R06: Go package names -------------------------------------------------------------------
def test_go_imports_use_the_declared_package_name(tmp_path: Path) -> None:
    conn = build(
        tmp_path,
        {
            "go.mod": "module example.org/test\n\ngo 1.22\n",
            "v2/widget.go": "package widget\n\ntype Box struct{}\n\nfunc Run() {}\n",
            "v2/gen.go": "//go:build ignore\n\npackage main\n\nfunc main() {}\n",
            "v2/widget_test.go": "package widget_test\n",
            "plain/plain.go": "package plain\n\nfunc Run() {}\n",
            "use/use.go": (
                'package use\n\nimport "example.org/test/v2"\nimport "example.org/test/plain"\n\n'
                "type Mine struct{ widget.Box }\n\n"
                "func Go() {\n\twidget.Run()\n\tplain.Run()\n}\n"
            ),
            "alias/alias.go": (
                'package alias\n\nimport w "example.org/test/v2"\n\n'
                "func Go() {\n\tw.Run()\n\twidget.Run()\n}\n"
            ),
            "blank/blank.go": (
                "package blank\n\nimport (\n"
                '\t_ "example.org/test/v2"\n\t. "example.org/test/plain"\n)\n\n'
                "func Go() { widget.Run() }\n"
            ),
            "ext/ext.go": (
                'package ext\n\nimport "github.com/acme/client/v3"\n\n'
                "type T struct{}\n\nfunc (T) Dial() {}\n\nfunc Go() { client.Dial() }\n"
            ),
        },
    )
    calls = targets(conn)
    base = "example.org/test"
    run = (f"{base}/v2.Run", "confirmed")
    assert calls[f"{base}/use.Go", "widget.Run"] == run
    assert calls[f"{base}/use.Go", "plain.Run"] == (f"{base}/plain.Run", "confirmed")
    assert calls[f"{base}/alias.Go", "w.Run"] == run
    assert (f"{base}/alias.Go", "widget.Run") not in calls
    assert (f"{base}/blank.Go", "widget.Run") not in calls
    assert (f"{base}/ext.Go", "client.Dial") not in calls  # the package, not a method of T
    assert targets(conn, "inherits")[f"{base}/use.Mine", "widget.Box"] == (
        f"{base}/v2.Box",
        "confirmed",
    )
    assert ("blank/blank.go", "example.org/test/v2", "v2/widget.go", None, "confirmed") in found(
        conn, "imports"
    )


# -- R07: JVM overloads ------------------------------------------------------------------------
def test_java_overloads_are_chosen_among_applicable_methods(tmp_path: Path) -> None:
    conn = build(
        tmp_path,
        {
            "p/A.java": (
                "package p;\npublic class A {\n"
                "  void go(int x) {}\n  void many(String a, int... rest) {}\n"
                "  void same(int x) {}\n  void typed(int x) {}\n  void generic(Object x) {}\n"
                "  private void hidden(int x) {}\n}\n"
            ),
            "p/B.java": (
                "package p;\nimport static p.U.max;\npublic class B extends A {\n"
                "  void go() {}\n"
                "  void same(int x) {}\n"
                "  void typed(String x) {}\n"
                "  @Override void generic(String x) {}\n"
                "  void hidden(String x) {}\n"
                "  void fixed(int x) {}\n  void fixed(int... xs) {}\n"
                "  void caller() {\n"
                "    go(7);\n    go();\n    go(1, 2);\n"
                '    many("a");\n    this.many("a", 1, 2);\n'
                "    same(1);\n    typed(1);\n    generic(1);\n    hidden(1);\n    fixed(1);\n"
                "    max(1);\n"
                "  }\n}\n"
            ),
            "p/U.java": (
                "package p;\npublic class U {\n"
                "  static int max(int a) { return a; }\n"
                "  static int max(int a, int b) { return a; }\n}\n"
            ),
        },
    )  # fmt: skip
    edges = {(e.name, e.dst, e.confidence) for e in found(conn)}
    assert ("go", "p.A.go", "confirmed") in edges
    assert ("go", "p.B.go", "confirmed") in edges
    assert ("go", None, "unresolved") in edges  # go(1, 2)
    assert ("many", "p.A.many", "confirmed") in edges
    assert ("this.many", "p.A.many", "confirmed") in edges
    assert ("same", "p.B.same", "confirmed") in edges  # an override, not an overload
    assert ("typed", None, "unresolved") in edges  # typed(int) or typed(String)
    assert ("generic", "p.B.generic", "confirmed") in edges
    assert ("hidden", "p.B.hidden", "confirmed") in edges
    assert ("fixed", "p.B.fixed#1", "confirmed") in edges  # rather than fixed(int...)
    assert ("max", "p.U.max#1", "confirmed") in edges
    assert len([e for e in edges if e[0] == "go"]) == 3


def test_kotlin_defaults_varargs_and_trailing_lambdas(tmp_path: Path) -> None:
    conn = build(
        tmp_path,
        {
            "A.kt": (
                "package p\n\nopen class A {\n"
                "  fun go(x: Int, y: Int = 2) {}\n"
                "  fun each(x: Int, block: () -> Unit) {}\n"
                "  fun all(vararg xs: Int) {}\n}\n"
            ),
            "B.kt": (
                "package p\n\nclass B : A() {\n"
                "  fun go() {}\n  fun each(x: Int) {}\n"
                "  fun caller() {\n    go(7)\n    each(1) { }\n    all(1, 2, 3)\n    go(1, 2, 3)\n"
                "  }\n}\n"
            ),
        },
    )
    edges = {(e.name, e.dst, e.confidence) for e in found(conn)}
    assert ("go", "p.A.go", "confirmed") in edges
    assert ("go", None, "unresolved") in edges  # go(1, 2, 3)
    assert ("go", "p.B.go", "confirmed") not in edges
    assert ("each", "p.A.each", "confirmed") in edges
    assert ("all", "p.A.all", "confirmed") in edges


# -- R08: Rust crates ---------------------------------------------------------------------------
def test_rust_binary_and_library_are_different_crates(tmp_path: Path) -> None:
    conn = build(
        tmp_path,
        {
            "Cargo.toml": '[package]\nname = "kit"\nversion = "0.1.0"\n',
            "src/lib.rs": (
                "pub mod shared;\npub mod library;\npub fn work() {}\npub fn only_lib() {}\n"
                "fn here() { crate::work(); }\n"
            ),
            "src/main.rs": (
                "mod shared;\nmod binary;\nfn work() {}\n"
                "fn main() {\n  crate::work();\n  kit::work();\n  self::work();\n}\n"
            ),
            "src/library.rs": "pub fn f() {\n  crate::work();\n  super::work();\n}\n",
            "src/binary.rs": "use crate::work;\npub fn f() {\n  crate::work();\n  work();\n}\n",
            "src/shared.rs": "pub fn f() { crate::work(); crate::only_lib(); }\n",
            "src/bin/tool.rs": "fn work() {}\nfn main() { crate::work(); kit::only_lib(); }\n",
        },
    )
    calls = {(e.src, e.name): (e.path, e.confidence) for e in found(conn)}
    lib, main = ("src/lib.rs", "inferred"), ("src/main.rs", "inferred")
    assert calls["kit::here", "crate::work"] == lib
    assert calls["kit::main", "crate::work"] == main
    assert calls["kit::main", "self::work"] == main
    assert calls["kit::main", "kit::work"] == lib
    assert calls["kit::library::f", "crate::work"] == lib
    assert calls["kit::library::f", "super::work"] == lib
    assert calls["kit::binary::f", "crate::work"] == main
    assert calls["kit::binary::f", "work"] == main
    assert calls["kit::shared::f", "crate::work"] == (None, "unresolved")  # in both crates
    assert calls["kit::shared::f", "crate::only_lib"] == lib
    assert calls["kit::bin::tool::main", "crate::work"] == ("src/bin/tool.rs", "inferred")
    assert calls["kit::bin::tool::main", "kit::only_lib"] == lib


def test_rust_packages_with_one_name_stay_apart(tmp_path: Path) -> None:
    package = {
        "Cargo.toml": '[package]\nname = "kit"\nversion = "0.1.0"\n',
        "src/lib.rs": "pub mod part;\npub fn work() {}\n",
        "src/part.rs": "pub fn f() { crate::work(); }\n",
        "tests/it.rs": "use kit::part;\nfn t() { part::f(); }\n",
    }
    conn = build(
        tmp_path,
        {f"{version}/{p}": text for version in ("v1", "v2") for p, text in package.items()},
    )
    imports = {(e.src, e.name, e.dst, e.confidence) for e in found(conn, "imports")}
    for version in ("v1", "v2"):
        assert (f"{version}/src/lib.rs", "part", f"{version}/src/part.rs", "confirmed") in imports
        assert (f"{version}/tests/it.rs", "kit", f"{version}/src/lib.rs", "confirmed") in imports
    assert {e.path for e in found(conn)} == {
        f"{v}/src/{f}.rs" for v in ("v1", "v2") for f in ("lib", "part")
    }


def test_rust_cfg_variants_are_ambiguous_in_a_known_file(tmp_path: Path) -> None:
    conn = build(
        tmp_path,
        {
            "Cargo.toml": '[package]\nname = "kit"\nversion = "0.1.0"\n',
            "src/lib.rs": "mod sys;\nuse crate::sys::imp;\nuse crate::sys::imp::open;\n",
            "src/sys.rs": (
                "#[cfg(unix)]\npub mod imp { pub fn open() {} }\n"
                "#[cfg(windows)]\npub mod imp { pub fn open() {} }\n"
            ),
        },
    )
    imports = {(e.name, e.dst, e.confidence) for e in found(conn, "imports")}
    assert ("crate::sys::imp", "src/sys.rs", "confirmed") in imports
    assert ("crate::sys::imp::open", None, None, "unresolved") in {
        e[1:] for e in found(conn, "references")
    }


# -- R09: C system headers -----------------------------------------------------------------------
def test_c_system_includes_are_external(tmp_path: Path) -> None:
    conn = build(
        tmp_path,
        {
            "include/stdio.h": "static inline void hello(void) {}\n",
            "include/api.h": '#include "deep.h"\n',
            "include/deep.h": "static inline void deep(void) {}\n",
            "src/other.c": "void linked(void) {}\nstatic void hidden(void) {}\n",
            "src/system.c": "#include <stdio.h>\nvoid f(void) { hello(); }\n",
            "src/quoted.c": '#include "stdio.h"\nvoid g(void) { hello(); }\n',
            "src/nested.c": '#include "api.h"\nvoid h(void) { deep(); linked(); hidden(); }\n',
        },
    )
    imports = found(conn, "imports")
    assert ("src/system.c", "stdio.h", "stdio.h", None, "confirmed") in imports
    assert ("src/quoted.c", "stdio.h", "include/stdio.h", None, "confirmed") in imports
    externals = conn.execute("SELECT name, ecosystem FROM externals").fetchall()
    assert [tuple(r) for r in externals] == [("stdio.h", "system")]
    calls = {(e.src, e.name): (e.path, e.confidence) for e in found(conn)}
    assert ("src/system.c::f", "hello") not in calls
    assert calls["src/quoted.c::g", "hello"] == ("include/stdio.h", "inferred")
    assert calls["src/nested.c::h", "deep"] == ("include/deep.h", "inferred")
    assert calls["src/nested.c::h", "linked"] == ("src/other.c", "inferred")
    assert calls["src/nested.c::h", "hidden"] == (None, "unresolved")  # static in other.c


# -- R10: JS/TS endpoints ------------------------------------------------------------------------
def routes(conn: sqlite3.Connection) -> dict[str, str | None]:
    rows = conn.execute(
        "SELECT e.path, s.qualified_name FROM endpoints e "
        "LEFT JOIN symbols s ON s.id = e.handler_symbol_id"
    )
    return {str(r[0]): r[1] for r in rows}


def test_http_clients_are_not_endpoints(tmp_path: Path) -> None:
    conn = build(
        tmp_path,
        {
            "client.js": (
                "import axios from 'axios';\nimport fetcher from './fetcher';\n"
                "const server = axios.create();\n"
                "function load() { return fetcher.get('/accounts'); }\n"
                "function save(body) { return fetcher.post('/accounts/new', body); }\n"
                "function raw() { return axios.get('/raw', load); }\n"
                "function viaInstance() { return server.get('/instance', load); }\n"
                "function setting(app) { return app.get('/setting'); }\n"
            ),
            "fetcher.js": "export default { get() {}, post() {} };\n",
        },
    )
    assert routes(conn) == {}
    assert found(conn, "routes_to") == set()


def test_endpoint_handlers_are_the_registered_function(tmp_path: Path) -> None:
    conn = build(
        tmp_path,
        {
            "app.js": (
                "const express = require('express');\n"
                "const { imported } = require('./handlers');\n"
                "const api = express.Router();\n"
                "function list(req, res) {}\n"
                "const show = (req, res) => {};\n"
                "class Other { imported() {} remove() {} }\n"
                "function init(app, custom) {\n"
                "  app.get('/real', (req, res) => { list(req, res); });\n"
                "  app.get('/custom', custom);\n"
                "}\n"
                "function custom() {}\n"
                "api.get('/list', list);\n"
                "api.post('/show', auth, show);\n"
                "api.get('/imported', imported);\n"
                "api.get('/wrapped', wrap(list));\n"
                "api.delete('/member', other.remove);\n"
            ),
            "handlers.js": "exports.imported = function () {};\n",
            "routes.ts": (
                "import type { FastifyInstance } from 'fastify';\n"
                "function ping() {}\n"
                "export async function plugin(f: FastifyInstance) {\n"
                "  f.get('/ping', { schema: {} }, ping);\n"
                "}\n"
            ),
        },
    )
    assert routes(conn) == {
        "/real": None,
        "/custom": None,
        "/list": "app.list",
        "/show": "app.show",
        "/imported": None,
        "/wrapped": None,
        "/member": "app.Other.remove",
        "/ping": "routes.ping",
    }
    edges = {(e.name, e.dst, e.confidence) for e in found(conn, "routes_to")}
    assert ("GET /list", "app.list", "confirmed") in edges
    assert ("DELETE /member", "app.Other.remove", "inferred") in edges
    assert ("imported", None, "unresolved") in edges
    assert not [e for e in edges if e[1] in ("app.init", "app.custom")]


def test_go_requests_are_not_endpoints(tmp_path: Path) -> None:
    conn = build(
        tmp_path,
        {
            "go.mod": "module c\n",
            "c.go": (
                'package c\n\nfunc Load(client C) { client.Get("/accounts") }\n\n'
                'func Routes(r R) { r.Get("/list", List) }\n\nfunc List() {}\n'
            ),
        },
    )
    assert routes(conn) == {"/list": "c.List"}


# -- incremental refreshes see what the new lookups depend on (SPEC §9.4) ------------------------
EDITS: dict[str, tuple[dict[str, str], str, str, str | None, str | None]] = {
    # name: (files, edited file, its new text, call that must change, its new destination)
    "python-mro": (
        {
            "a.py": "class A:\n    def f(self): ...\n\nclass C(A): ...\n",
            "d.py": "from a import A, C\n\nclass B(A): ...\n\n"
            "class D(B, C):\n    def own(self):\n        self.f()\n",
        },
        "a.py",
        "class A:\n    def f(self): ...\n\nclass C(A):\n    def f(self): ...\n",
        "self.f",
        "a.C.f",
    ),
    "python-definition-and-import": (
        {
            "a.py": "def other(): ...\n",
            "m.py": "def work(): ...\n\nfrom a import *\n",
            "use.py": "from m import work\n\nwork()\n",
        },
        "a.py",
        "def other(): ...\n\ndef work(): ...\n",
        "work",
        "a.work",
    ),
    "commonjs-value": (
        {
            "lib.js": "function run() {}\nmodule.exports = { run };\n",
            "use.js": "const lib = require('./lib');\nlib();\n",
        },
        "lib.js",
        "function run() {}\nmodule.exports = run;\n",
        "lib",
        "lib.run",
    ),
    "star-conflict": (
        {
            "one.ts": "export function run() {}\n",
            "two.ts": "export function other() {}\n",
            "barrel.ts": "export * from './one';\nexport * from './two';\n",
            "use.ts": "import { run } from './barrel';\nrun();\n",
        },
        "two.ts",
        "export function other() {}\nexport function run() {}\n",
        "run",
        None,
    ),
    "go-package-name": (
        {
            "go.mod": "module m\n",
            "v2/w.go": "package widget\n\nfunc Run() {}\n",
            "use/u.go": 'package use\n\nimport "m/v2"\n\nfunc Go() { gadget.Run() }\n',
        },
        "v2/w.go",
        "package gadget\n\nfunc Run() {}\n",
        "gadget.Run",
        "m/v2.Run",
    ),
    "java-overload": (
        {
            "A.java": "package p;\nclass A { void go(int x) {} }\n",
            "B.java": "package p;\nclass B extends A { void c() { go(1); } }\n",
        },
        "A.java",
        "package p;\nclass A { void go() {} }\n",
        "go",
        None,
    ),
    "rust-root": (
        {
            "Cargo.toml": '[package]\nname = "kit"\nversion = "0.1.0"\n',
            "src/lib.rs": "mod part;\npub fn work() {}\n",
            "src/main.rs": "fn work() {}\nfn main() {}\n",
            "src/part.rs": "fn f() { crate::work(); }\n",
        },
        "src/main.rs",
        "mod part;\nfn work() {}\nfn main() {}\n",
        "crate::work",
        None,
    ),
    "c-include": (
        {
            "api.h": "\n",
            "deep.h": "static inline void deep(void) {}\n",
            "a.c": '#include "api.h"\nvoid f(void) { deep(); }\n',
        },
        "api.h",
        '#include "deep.h"\n',
        "deep",
        "deep.h::deep",
    ),
}


@pytest.mark.parametrize("name", EDITS)
def test_a_refresh_follows_the_new_lookups(tmp_path: Path, name: str) -> None:
    files, edited, text, call, expected = EDITS[name]
    db = tmp_path / "data" / "index.db"

    def destinations() -> set[str | None]:
        with connect(db) as conn:
            return {e.dst for e in found(conn) if e.name == call}

    build(tmp_path, files).close()
    before = destinations()
    (tmp_path / "repo" / edited).write_text(text)
    report = index(tmp_path / "repo", db)
    assert report.kind == "incremental"
    assert destinations() == {expected} != before
    assert_matches_full_rebuild(tmp_path / "repo", db, tmp_path)
