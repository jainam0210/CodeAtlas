"""SPEC §6: tree-sitter extraction with per-language queries, the Python ``ast`` pass, and
the bounded parser pool."""

from __future__ import annotations

import multiprocessing
import time
from collections.abc import Iterator
from concurrent.futures.process import BrokenProcessPool
from dataclasses import replace
from pathlib import Path

import pytest

from codeatlas.parsing import worker
from codeatlas.parsing.facts import FileFacts, SymbolFact
from codeatlas.parsing.treesitter import QUERY_DIR, QUERY_KINDS, load_query
from codeatlas.parsing.worker import ParseJob, parse_many, parse_one, parse_source

FIXTURES = Path(__file__).resolve().parent / "fixtures" / "repos"
DEEP_AND_STANDARD = {
    "python": "python",
    "typescript": "typescript",
    "tsx": "typescript",
    "javascript": "javascript",
    "go": "go",
    "java": "java",
    "kotlin": "kotlin",
    "rust": "rust",
    "c": "c",
    "cpp": "cpp",
}


def parse(path: str, language: str, text: str) -> FileFacts:
    return parse_source(ParseJob(root="/nonexistent", path=path, language=language), text.encode())


def by_qn(facts: FileFacts) -> dict[str, SymbolFact]:
    return {s.qualified_name: s for s in facts.symbols}


@pytest.mark.parametrize("grammar", sorted(DEEP_AND_STANDARD))
def test_every_language_has_compiling_query_files(grammar: str) -> None:
    query_dir = {"tsx": "typescript"}.get(grammar, grammar)
    for kind in QUERY_KINDS:
        assert (QUERY_DIR / query_dir / f"{kind}.scm").is_file()
    assert load_query(query_dir, grammar, "symbols") is not None
    assert load_query(query_dir, grammar, "calls") is not None


PYTHON = '''"""Module doc."""
import os
from . import sib
from ..up import thing as t

@decorator(1)
class Widget(Base, metaclass=Meta):
    """A widget."""
    LIMIT = 3

    def __init__(self, n: int) -> None:
        self.n = n

    @property
    def size(self) -> int:
        return self.n

    async def fetch(self, *args, **kw):
        def inner():
            return os.path.join("a")
        return inner()

def helper(x, y=2):
    """Help."""
    return Widget(x).size
'''


def test_python_deep_pass() -> None:
    facts = parse("pkg/mod.py", "python", PYTHON)
    assert facts.parse_status == "ok"
    assert facts.module == "pkg.mod"
    syms = by_qn(facts)
    widget = syms["pkg.mod.Widget"]
    assert widget.kind == "class"
    assert (widget.start_line, widget.end_line) == (6, 21)  # decorator line included
    assert widget.docstring == "A widget."
    assert widget.decorators == ["decorator(1)"]
    assert [b.name for b in widget.bases] == ["Base"]  # keywords (metaclass) are not bases
    assert syms["pkg.mod.Widget.size"].decorators == ["property"]
    assert syms["pkg.mod.Widget.fetch"].signature == "async def fetch(self, *args, **kw)"
    inner = syms["pkg.mod.Widget.fetch.inner"]
    assert inner.kind == "function"
    assert facts.symbols[inner.parent or 0].qualified_name == "pkg.mod.Widget.fetch"
    assert syms["pkg.mod.helper"].docstring == "Help."
    assert syms["pkg.mod.Widget.LIMIT"].kind == "constant"
    imports = [(i.module, i.level, [n.name for n in i.names]) for i in facts.imports]
    assert imports == [("os", 0, []), ("", 1, ["sib"]), ("up", 2, ["thing"])]


def test_python_module_names() -> None:
    assert parse("pkg/__init__.py", "python", "x = 1\n").module == "pkg"
    assert parse("src/app/core.py", "python", "x = 1\n").module.endswith("app.core")


def test_python_syntax_error_falls_back_to_tree_sitter() -> None:
    text = (
        "def ok():\n    return 1\n\ndef broken(:\n    pass\n\n"
        "class Later:\n    def m(self):\n        pass\n"
    )
    facts = parse("pkg/broken.py", "python", text)
    assert facts.parse_status == "partial"
    assert facts.parse_error
    assert "line 4" in facts.parse_error
    assert {"pkg.broken.ok", "pkg.broken.Later", "pkg.broken.Later.m"} <= set(by_qn(facts))


def test_typescript_symbols() -> None:
    text = """/** Shape kinds. */
export enum Kind { Circle, Square }
export interface Shape { area(): number }
export type Id = string;
/** A circle. */
export class Circle implements Shape {
  constructor(private r: number) {}
  area(): number { return Math.PI * this.r ** 2; }
}
export const make = (r: number): Circle => new Circle(r);
function hidden() { return 1; }
"""
    facts = parse("src/lib/shapes.ts", "typescript", text)
    syms = by_qn(facts)
    kinds = {qn.rsplit(".", 1)[-1]: s.kind for qn, s in syms.items()}
    assert kinds["Kind"] == "enum"
    assert kinds["Shape"] == "interface"
    assert kinds["Id"] == "type"
    circle = syms["src/lib/shapes.Circle"]
    assert circle.docstring == "A circle."
    assert circle.exported
    assert [(b.name, b.relation) for b in circle.bases] == [("Shape", "implements")]
    assert syms["src/lib/shapes.Circle.area"].kind == "method"
    assert syms["src/lib/shapes.make"].kind == "function"  # arrow function constant
    assert syms["src/lib/shapes.make"].signature == "make(r: number): Circle"
    assert not syms["src/lib/shapes.hidden"].exported


def test_tsx_parses() -> None:
    text = (
        "export function App(): JSX.Element { return <div onClick={() => go()}>hi</div>; }\n"
        "function go() {}\n"
    )
    facts = parse("src/App.tsx", "typescript", text)
    assert facts.parse_status == "ok"
    assert [c.name for c in facts.calls] == ["go"]


def test_go_symbols() -> None:
    text = """// Package store keeps items.
package store

// Store holds items.
type Store struct{ items []string }

// Count returns the size.
func (s *Store) Count() int { return len(s.items) }

func New() *Store { return &Store{} }
func private() {}
"""
    facts = parse("store/store.go", "go", text)
    syms = by_qn(facts)
    assert syms["store.Store"].kind == "struct"
    assert syms["store.Store"].docstring == "Store holds items."
    count = syms["store.Store.Count"]
    assert count.kind == "method"
    assert count.receiver == "Store"
    assert facts.symbols[count.parent or 0].qualified_name == "store.Store"
    assert syms["store.New"].exported
    assert not syms["store.private"].exported


def test_java_symbols() -> None:
    text = """package com.acme;
/** Greets. */
public class Greeter extends Base implements Named {
    public Greeter(String name) { }
    /** Says hi. */
    public String greet(int times) { return helper(times); }
    private String helper(int t) { return ""; }
}
"""
    facts = parse("src/main/java/com/acme/Greeter.java", "java", text)
    syms = by_qn(facts)
    greeter = syms["com.acme.Greeter"]
    assert [(b.name, b.relation) for b in greeter.bases] == [
        ("Base", "inherits"),
        ("Named", "implements"),
    ]
    assert greeter.docstring == "Greets."
    assert syms["com.acme.Greeter.greet"].signature == "public String greet(int times)"
    assert syms["com.acme.Greeter.greet"].docstring == "Says hi."
    assert not syms["com.acme.Greeter.helper"].exported
    assert syms["com.acme.Greeter.Greeter"].kind == "method"  # constructor


def test_kotlin_symbols() -> None:
    text = """package com.acme
open class Repo(val name: String) {
    open fun find(id: Int): String = "x"
}
object Registry { fun all(): List<Repo> = listOf() }
fun top(): Int = 1
"""
    facts = parse("src/main/kotlin/com/acme/Repo.kt", "kotlin", text)
    syms = by_qn(facts)
    assert syms["com.acme.Repo"].kind == "class"
    assert syms["com.acme.Repo.find"].kind == "method"
    assert syms["com.acme.Registry.all"].kind == "method"
    assert syms["com.acme.top"].kind == "function"


def test_rust_symbols() -> None:
    text = """/// Config doc.
pub struct Config { name: String }
pub trait Describe { fn describe(&self) -> String; }
impl Config {
    /// Load it.
    pub fn load() -> Self { Config { name: String::new() } }
    fn private(&self) {}
}
pub mod inner { pub fn f() {} }
fn main() { println!("{}", Config::load().private()); }
"""
    facts = parse("src/config.rs", "rust", text)
    syms = by_qn(facts)
    config = syms["crate::src::config::Config"]
    assert config.kind == "struct"
    assert config.docstring == "Config doc."
    load = syms["crate::src::config::Config::load"]
    assert load.receiver == "Config"
    assert load.docstring == "Load it."
    assert load.exported
    assert not syms["crate::src::config::Config::private"].exported
    assert syms["crate::src::config::inner::f"].kind == "function"
    # Calls inside macro arguments are recovered from the token tree.
    assert {c.callee for c in facts.calls} >= {"Config::load"}


def test_c_and_cpp_symbols() -> None:
    c = parse(
        "src/mathx.c",
        "c",
        '#include <stdio.h>\n#include "mathx.h"\n'
        "/* Squares. */\nint square(int x) { return x * x; }\n"
        "static int hidden(void) { return 0; }\nstruct point { int x; };\n",
    )
    syms = by_qn(c)
    assert syms["src/mathx.c::square"].docstring == "Squares."
    assert not syms["src/mathx.c::hidden"].exported
    assert syms["src/mathx.c::point"].kind == "struct"
    assert [(i.module, i.system) for i in c.imports] == [("stdio.h", True), ("mathx.h", False)]
    cpp = parse(
        "src/shape.cpp",
        "cpp",
        "namespace geo {\nclass Shape { public: virtual double area() const = 0; };\n"
        "class Circle : public Shape {\n public:\n"
        "  double area() const override { return 1; }\n};\n}\n",
    )
    syms = by_qn(cpp)
    assert syms["src/shape.cpp::geo::Circle"].bases[0].name == "Shape"
    assert syms["src/shape.cpp::geo::Circle::area"].kind == "method"


SUFFIX_LANGUAGE = {
    ".py": "python", ".ts": "typescript", ".js": "javascript", ".go": "go", ".java": "java",
    ".kt": "kotlin", ".rs": "rust", ".c": "c", ".h": "c", ".cpp": "cpp", ".hpp": "cpp",
}  # fmt: skip


@pytest.mark.parametrize("repo", sorted(p.name for p in FIXTURES.iterdir()))
def test_fixture_files_parse_with_valid_spans(repo: str) -> None:
    root = FIXTURES / repo
    total = 0
    for path in sorted(root.rglob("*")):
        language = SUFFIX_LANGUAGE.get(path.suffix)
        if language is None:
            continue
        rel = str(path.relative_to(root))
        facts = parse_one(ParseJob(str(root), rel, language), 10)
        assert facts.parse_status in ("ok", "partial"), (rel, facts.parse_error)
        total += len(facts.symbols)
        lines = path.read_text().count("\n") + 1
        for s in facts.symbols:
            assert 1 <= s.start_line <= s.end_line <= lines, (rel, s.qualified_name)
    assert total > 0


# -- the worker pool -------------------------------------------------------------------------
def _fixture_jobs() -> list[ParseJob]:
    root = FIXTURES / "pyshop"
    return [
        ParseJob(str(root), str(p.relative_to(root)), "python") for p in sorted(root.rglob("*.py"))
    ]


def test_parse_many_uses_a_process_pool() -> None:
    jobs = _fixture_jobs()
    results = {j.path: f for j, f in parse_many(jobs, workers=2, timeout_s=10, inprocess_max=0)}
    assert set(results) == {j.path for j in jobs}
    assert all(f.parse_status == "ok" for f in results.values())
    inproc = {j.path: f for j, f in parse_many(jobs, workers=2, timeout_s=10, inprocess_max=100)}
    assert {p: f.to_json() for p, f in results.items()} == {
        p: f.to_json() for p, f in inproc.items()
    }


class FailingContext(tuple[tuple[str, str], ...]):
    """A parse context that cannot be read, so the parser of its file fails. Workers are
    spawned processes: a patched function would not reach them, but their jobs do."""

    def __iter__(self) -> Iterator[tuple[str, str]]:
        raise RuntimeError(f"fixture failure in {multiprocessing.current_process().name}")


@pytest.mark.parametrize("inprocess_max", [0, 100])
def test_one_failing_file_leaves_the_rest_parsed(inprocess_max: int) -> None:
    jobs = _fixture_jobs()
    bad = jobs[1]
    jobs[1] = replace(bad, context=FailingContext())
    results = {
        j.path: f for j, f in parse_many(jobs, workers=2, timeout_s=10, inprocess_max=inprocess_max)
    }
    assert set(results) == {j.path for j in jobs}
    failed = results.pop(bad.path)
    assert failed.parse_status == "partial"
    process = "MainProcess" if inprocess_max else "SpawnProcess-"
    assert (failed.parse_error or "").startswith(
        f"parse: RuntimeError: fixture failure in {process}"
    )
    assert {f.parse_status for f in results.values()} == {"ok"}


def test_parse_many_recovers_from_a_dead_worker(monkeypatch: pytest.MonkeyPatch) -> None:
    jobs = _fixture_jobs()
    calls = {"n": 0}
    real_round = worker._pool_round

    def flaky_round(pending, ctx, max_workers, timeout_s, lost):  # type: ignore[no-untyped-def]
        calls["n"] += 1
        if calls["n"] == 1:
            lost.append(next(pending))  # the job that was running when the worker died
            raise BrokenProcessPool("worker killed")
        yield from real_round(pending, ctx, max_workers, timeout_s, lost)

    monkeypatch.setattr(worker, "_pool_round", flaky_round)
    results = list(parse_many(jobs, workers=2, timeout_s=10, inprocess_max=0))
    assert len(results) == len(jobs)
    failed = [f for _, f in results if f.parse_status == "error"]
    assert len(failed) == 1
    assert "worker process failed" in (failed[0].parse_error or "")


def test_parse_timeout_and_unsafe_paths(tmp_path: Path, monkeypatch: pytest.MonkeyPatch) -> None:
    (tmp_path / "slow.py").write_text("x = 1\n")
    (tmp_path / "link.py").symlink_to(tmp_path / "slow.py")

    def slow(job: ParseJob, source: bytes) -> FileFacts:
        time.sleep(2)
        raise AssertionError("not reached")

    monkeypatch.setattr(worker, "parse_source", slow)
    facts = parse_one(ParseJob(str(tmp_path), "slow.py", "python"), 0.05)
    assert facts.parse_status == "error"
    assert "timeout" in (facts.parse_error or "")
    monkeypatch.undo()
    facts = parse_one(ParseJob(str(tmp_path), "link.py", "python"), 5)
    assert facts.parse_status == "error"
    assert "symlink" in (facts.parse_error or "")
    facts = parse_one(ParseJob(str(tmp_path), "../etc/passwd", "python"), 5)
    assert facts.parse_status == "error"
