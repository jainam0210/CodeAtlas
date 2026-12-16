"""SPEC §9: incremental indexing, and the §9.4 invariant (incremental == full rebuild)."""

from __future__ import annotations

import os
import random
import shutil
import sqlite3
from pathlib import Path
from typing import Any

import pytest
from helpers import connect, copy_fixture, edge_set, index, parse_with_timeout

from codeatlas.config import AppConfig
from codeatlas.indexing.pipeline import index_repository
from codeatlas.parsing import worker
from codeatlas.store.index_store import normalized_dump, open_index


def full_dump(conn: sqlite3.Connection) -> dict[str, Any]:
    """The §9.4 dump plus every other derived table that incremental indexing maintains."""
    dump: dict[str, Any] = dict(normalized_dump(conn))
    q = conn.execute
    dump["files"] = sorted(
        tuple(r)
        for r in q(
            "SELECT path, language, tier, size, sha256, loc, is_test, is_config, is_generated, "
            "is_secret_like, parse_status, parse_error FROM files"
        )
    )
    dump["symbol_details"] = sorted(
        tuple(r)
        for r in q(
            "SELECT f.path, s.qualified_name, s.signature, s.docstring, s.exported, "
            "p.qualified_name FROM symbols s JOIN files f ON f.id = s.file_id "
            "LEFT JOIN symbols p ON p.id = s.parent_id"
        )
    )
    dump["edge_lines"] = sorted(
        tuple(r)
        for r in q(
            "SELECT e.type, f.path, e.line, e.confidence, e.dst_name, e.meta_json FROM edges e "
            "JOIN files f ON f.id = e.origin_file_id"
        )
    )
    dump["chunks"] = sorted(
        tuple(r)
        for r in q(
            "SELECT f.path, c.start_line, c.end_line, c.content_hash, s.qualified_name "
            "FROM chunks c JOIN files f ON f.id = c.file_id "
            "LEFT JOIN symbols s ON s.id = c.symbol_id"
        )
    )
    dump["endpoints"] = sorted(
        tuple(r)
        for r in q(
            "SELECT e.method, e.path, e.framework, f.path, s.qualified_name, e.line "
            "FROM endpoints e "
            "JOIN files f ON f.id = e.file_id LEFT JOIN symbols s ON s.id = e.handler_symbol_id"
        )
    )
    dump["externals"] = sorted(tuple(r) for r in q("SELECT name, ecosystem FROM externals"))
    # What the full-text tables themselves store and index, without a join that would hide
    # a row whose source is gone.
    dump["chunks_fts"] = sorted(
        tuple(r) for r in q("SELECT path, text, identifiers FROM chunks_fts")
    )
    dump["symbols_fts"] = sorted(
        tuple(r) for r in q("SELECT qualified_name, name, docstring FROM symbols_fts")
    )
    dump["fts_terms"] = {
        table: _indexed_terms(conn, table) for table in ("chunks_fts", "symbols_fts")
    }
    assert_fts_follows_its_sources(conn)
    return dump


def _indexed_terms(conn: sqlite3.Connection, table: str) -> list[tuple[str, int, int]]:
    """``(term, rows, occurrences)`` of the inverted index, which ``MATCH`` searches. The
    stored columns can be right while this still has the terms of an earlier text."""
    memory = sqlite3.connect(":memory:")
    try:
        conn.backup(memory)
        memory.execute(f"CREATE VIRTUAL TABLE temp.terms USING fts5vocab('main', '{table}', 'row')")
        return memory.execute("SELECT term, doc, cnt FROM temp.terms ORDER BY term").fetchall()
    finally:
        memory.close()


def assert_fts_follows_its_sources(conn: sqlite3.Connection) -> None:
    for fts, source, columns in (
        ("chunks_fts", "SELECT c.id, c.text, f.path FROM chunks c JOIN files f ON f.id = c.file_id",
         "rowid, text, path"),
        ("symbols_fts", "SELECT id, name, qualified_name, COALESCE(docstring, '') FROM symbols",
         "rowid, name, qualified_name, docstring"),
    ):  # fmt: skip
        stored = sorted(tuple(r) for r in conn.execute(f"SELECT {columns} FROM {fts}"))
        assert stored == sorted(tuple(r) for r in conn.execute(source)), fts


def matches(conn: sqlite3.Connection, table: str, term: str) -> int:
    sql = f"SELECT COUNT(*) FROM {table} WHERE {table} MATCH ?"
    return int(conn.execute(sql, (term,)).fetchone()[0])


def assert_matches_full_rebuild(root: Path, inc_db: Path, scratch: Path) -> None:
    fresh = scratch / "fresh.db"
    for p in scratch.glob("fresh.db*"):
        p.unlink()
    index(root, fresh, full=True)
    inc, full = connect(inc_db), connect(fresh)
    try:
        a, b = full_dump(inc), full_dump(full)
        for key in b:
            assert a[key] == b[key], key
    finally:
        inc.close()
        full.close()


# -- targeted incremental behaviour ----------------------------------------------------------
@pytest.fixture
def shop(tmp_path: Path) -> tuple[Path, Path]:
    root = copy_fixture("pyshop", tmp_path / "src")
    db = tmp_path / "data" / "index.db"
    index(root, db, full=True)
    return root, db


def test_noop_refresh_changes_nothing(shop: tuple[Path, Path]) -> None:
    root, db = shop
    before = full_dump(connect(db))
    report = index(root, db)
    assert (report.added, report.modified, report.deleted, report.renamed, report.parsed) == (
        0, 0, 0, 0, 0,
    )  # fmt: skip
    assert full_dump(connect(db)) == before


def test_modify_reparses_only_changed_file(shop: tuple[Path, Path], tmp_path: Path) -> None:
    root, db = shop
    (root / "shop/pricing.py").write_text(
        "DISCOUNT = 0.2\n\n\ndef apply_discount(amount):\n    return amount\n\n\n"
        "def tax(amount):\n    return apply_discount(amount) * 1.2\n"
    )
    report = index(root, db)
    assert (report.modified, report.parsed) == (1, 1)
    assert ("calls", "shop.pricing.tax", "shop.pricing.apply_discount", "confirmed") in edge_set(
        connect(db)
    )
    assert_matches_full_rebuild(root, db, tmp_path)


def test_new_file_resolves_previously_unresolved_imports(
    shop: tuple[Path, Path], tmp_path: Path
) -> None:
    root, db = shop
    (root / "shop/report.py").write_text(
        "from shop.later import summarize\n\n\ndef build():\n    return summarize()\n"
    )
    index(root, db)
    # A missing submodule of a repository package is unresolved (not a third-party package).
    assert ("imports", "shop/report.py", "shop.later", "unresolved") in edge_set(connect(db))
    # report.py does not change, but the module it was waiting for appears.
    (root / "shop/later.py").write_text("def summarize():\n    return 'ok'\n")
    report = index(root, db)
    assert report.added == 1
    assert report.modified == 0
    edges = edge_set(connect(db))
    assert ("imports", "shop/report.py", "shop/later.py", "confirmed") in edges
    assert ("calls", "shop.report.build", "shop.later.summarize", "confirmed") in edges
    assert_matches_full_rebuild(root, db, tmp_path)


def test_rename_keeps_file_identity_and_reresolves_importers(
    shop: tuple[Path, Path], tmp_path: Path
) -> None:
    root, db = shop
    old_id = connect(db).execute("SELECT id FROM files WHERE path = 'shop/models.py'").fetchone()[0]
    (root / "shop/models.py").rename(root / "shop/entities.py")
    report = index(root, db)
    assert (report.renamed, report.added, report.deleted) == (1, 0, 0)
    conn = connect(db)
    assert (
        conn.execute("SELECT id FROM files WHERE path = 'shop/entities.py'").fetchone()[0] == old_id
    )
    edges = edge_set(conn)
    # services.py still imports shop.models, which no longer exists in the repository.
    assert ("imports", "shop/services.py", "shop/models.py", "confirmed") not in edges
    assert ("inherits", "shop.entities.Order", "shop.entities.Base", "confirmed") in edges
    assert_matches_full_rebuild(root, db, tmp_path)


def test_delete_removes_everything_derived_from_the_file(
    shop: tuple[Path, Path], tmp_path: Path
) -> None:
    root, db = shop
    (root / "shop/pricing.py").unlink()
    report = index(root, db)
    assert report.deleted == 1
    conn = connect(db)
    assert not conn.execute("SELECT 1 FROM files WHERE path = 'shop/pricing.py'").fetchall()
    assert not conn.execute(
        "SELECT 1 FROM symbols WHERE qualified_name LIKE 'shop.pricing.%'"
    ).fetchall()
    assert_matches_full_rebuild(root, db, tmp_path)


def test_stale_embeddings_are_collected(shop: tuple[Path, Path]) -> None:
    root, db = shop
    conn = open_index(db)
    pricing_hashes = [
        r[0]
        for r in conn.execute(
            "SELECT c.content_hash FROM chunks c JOIN files f ON f.id = c.file_id "
            "WHERE f.path = 'shop/pricing.py'"
        )
    ]
    kept = conn.execute(
        "SELECT c.content_hash FROM chunks c JOIN files f ON f.id = c.file_id "
        "WHERE f.path = 'shop/models.py' LIMIT 1"
    ).fetchone()[0]
    vec = bytes(16)
    with conn:
        for h in [*pricing_hashes, kept]:
            conn.execute(
                "INSERT INTO embeddings (content_hash, model, dim, vector) VALUES (?, 'm', 4, ?)",
                (h, vec),
            )
    conn.close()
    (root / "shop/pricing.py").write_text("def apply_discount(amount):\n    return amount\n")
    index(root, db)
    remaining = {r[0] for r in connect(db).execute("SELECT content_hash FROM embeddings")}
    assert kept in remaining  # unchanged code keeps its embedding
    assert not remaining & set(pricing_hashes)  # changed chunks lose theirs


def test_file_crossing_the_size_limit_becomes_skipped(
    shop: tuple[Path, Path], tmp_path: Path
) -> None:
    root, db = shop
    cfg = AppConfig(home=tmp_path / "home", max_file_size_bytes=400)
    (root / "shop/pricing.py").write_text("x = 1\n" * 100)  # 600 bytes
    index(root, db, config=cfg)
    row = (
        connect(db)
        .execute("SELECT parse_status, parse_error FROM files WHERE path = 'shop/pricing.py'")
        .fetchone()
    )
    assert row[0] == "skipped"
    assert "size limit" in row[1]
    assert (
        not connect(db)
        .execute("SELECT 1 FROM symbols WHERE qualified_name LIKE 'shop.pricing.%'")
        .fetchall()
    )


# -- §9.4 invariant --------------------------------------------------------------------------
SEQUENCES = 50
STEPS = 4


class RepoModel:
    """A small mixed Python/TypeScript repository whose files import and call each other,
    including names that do not exist yet (so additions must re-resolve dependents)."""

    def __init__(self, rng: random.Random, root: Path) -> None:
        self.rng = rng
        self.root = root
        self.counter = 0
        self.files: dict[str, str] = {}

    def _name(self, prefix: str) -> str:
        self.counter += 1
        return f"{prefix}{self.counter}"

    def _modules(self, ext: str) -> list[str]:
        return sorted(p for p in self.files if p.endswith(ext))

    def _py(self, path: str) -> str:
        rng = self.rng
        others = [p for p in self._modules(".py") if p != path]
        lines: list[str] = []
        imported: list[tuple[str, str]] = []
        for target in rng.sample(others, min(len(others), rng.randint(0, 3))):
            mod = target[:-3].replace("/", ".")
            fname = rng.choice([f"f{rng.randint(0, 3)}", "Thing", "missing_name"])
            if rng.random() < 0.5:
                lines.append(f"from {mod} import {fname}")
                imported.append(("", fname))
            else:
                lines.append(f"import {mod}")
                imported.append((mod + ".", fname))
        if rng.random() < 0.2:
            lines.append(f"from pkg.{self._name('ghost')} import later")  # may appear later
            imported.append(("", "later"))
        lines.append("")
        for i in range(rng.randint(1, 4)):
            lines.append(f"def f{i}(x):")
            calls = rng.sample(imported, min(len(imported), rng.randint(0, 2)))
            body = [f"    {prefix}{name}(x)" for prefix, name in calls]
            if i > 0 and rng.random() < 0.5:
                body.append(f"    f{i - 1}(x)")
            lines.extend(body or ["    return x"])
            lines.append("")
        if rng.random() < 0.5:
            lines += ["class Thing:", "    def run(self):", "        return f0(1)", ""]
        return "\n".join(lines) + "\n"

    def _ts(self, path: str) -> str:
        rng = self.rng
        others = [p for p in self._modules(".ts") if p != path]
        lines: list[str] = []
        names: list[str] = []
        for target in rng.sample(others, min(len(others), rng.randint(0, 2))):
            rel = target[:-3]
            here = path.rsplit("/", 1)[0]
            spec = (
                "./" + rel.rsplit("/", 1)[-1]
                if rel.rsplit("/", 1)[0] == here
                else "/".join([".."] * (here.count("/") + 1)) + "/" + rel
            )
            name = rng.choice(["g0", "g1", "Box"])
            lines.append(f'import {{ {name} }} from "{spec}";')
            names.append(name)
        for i in range(rng.randint(1, 3)):
            calls = [f"  {n}();" for n in rng.sample(names, min(len(names), 1))]
            lines.append(f"export function g{i}() {{")
            lines.extend(calls or ["  return 1;"])
            lines.append("}")
        if rng.random() < 0.4:
            lines.append("export class Box { open() { return g0(); } }")
        return "\n".join(lines) + "\n"

    def render(self, path: str) -> str:
        return self._py(path) if path.endswith(".py") else self._ts(path)

    def write(self, path: str, text: str) -> None:
        self.files[path] = text
        target = self.root / path
        target.parent.mkdir(parents=True, exist_ok=True)
        target.write_text(text)

    def new_path(self) -> str:
        if self.rng.random() < 0.7:
            folder = self.rng.choice(["pkg", "pkg/sub", "app"])
            return f"{folder}/{self._name('m')}.py"
        return f"web/{self.rng.choice(['', 'lib/'])}{self._name('t')}.ts"

    def seed(self) -> None:
        for folder in ("pkg", "pkg/sub", "app"):
            self.write(f"{folder}/__init__.py", "")
        for _ in range(self.rng.randint(4, 7)):
            path = self.new_path()
            self.files[path] = ""
            self.write(path, self.render(path))

    def edit(self) -> str:
        rng = self.rng
        code = [p for p in self.files if not p.endswith("__init__.py")]
        op = rng.choice(["add", "modify", "modify", "delete", "rename", "rename_folder_file"])
        if op == "add" or not code:
            path = self.new_path()
            self.files[path] = ""
            self.write(path, self.render(path))
        elif op == "modify":
            path = rng.choice(sorted(code))
            self.write(path, self.render(path))
        elif op == "delete":
            path = rng.choice(sorted(code))
            del self.files[path]
            (self.root / path).unlink()
        else:
            path = rng.choice(sorted(code))
            ext = path.rsplit(".", 1)[1]
            folder = path.rsplit("/", 1)[0] if op == "rename" else rng.choice(["pkg", "app", "web"])
            new = f"{folder}/{self._name('r')}.{ext}"
            text = self.files.pop(path)
            (self.root / path).unlink()
            self.write(new, text)  # identical content: detected as a rename
        return op


@pytest.mark.parametrize("seed", range(SEQUENCES))
def test_incremental_equals_full_rebuild(seed: int, tmp_path: Path) -> None:
    rng = random.Random(seed)
    root = tmp_path / "repo"
    model = RepoModel(rng, root)
    model.seed()
    db = tmp_path / "inc.db"
    index(root, db, full=True)
    scratch = tmp_path / "scratch"
    scratch.mkdir()
    ops = []
    for _ in range(STEPS):
        for _ in range(rng.randint(1, 3)):  # several edits per refresh
            ops.append(model.edit())
        index(root, db)
        assert_matches_full_rebuild(root, db, scratch)
    assert ops


def test_invariant_sequences_cover_every_operation(tmp_path: Path) -> None:
    """The seeds used above exercise add, modify, delete, rename and moves."""
    seen: set[str] = set()
    for seed in range(SEQUENCES):
        rng = random.Random(seed)
        model = RepoModel(rng, tmp_path / str(seed))
        model.seed()
        for _ in range(STEPS):
            for _ in range(rng.randint(1, 3)):
                seen.add(model.edit())
    assert seen == {"add", "modify", "delete", "rename", "rename_folder_file"}


def test_copying_tree_does_not_affect_invariant(tmp_path: Path) -> None:
    """A whole directory copied elsewhere is a set of additions, never renames."""
    root = copy_fixture("tsweb", tmp_path / "src")
    db = tmp_path / "inc.db"
    index(root, db, full=True)
    shutil.copytree(root / "src/lib", root / "src/lib2")
    report = index(root, db)
    assert report.added == 2
    assert report.renamed == 0
    assert_matches_full_rebuild(root, db, tmp_path)


# -- Step 8: search contents, interruption, bad Unicode and transient failures ----------------
def test_search_terms_follow_an_edit_that_keeps_every_count(tmp_path: Path) -> None:
    """T04: same path, same number of symbols and chunks; only the words change."""
    root, db = tmp_path / "repo", tmp_path / "inc.db"
    root.mkdir()
    (root / "m.py").write_text('def walrus():\n    """Feeds penguins."""\n    return aardvark\n')
    index(root, db, full=True)
    (root / "m.py").write_text('def badger():\n    """Feeds ocelots."""\n    return wombat\n')
    index(root, db)
    conn = connect(db)
    for table, new, old in (
        ("chunks_fts", ["badger", "ocelots", "wombat"], ["walrus", "penguins", "aardvark"]),
        ("symbols_fts", ["badger", "ocelots"], ["walrus", "penguins"]),
    ):
        assert [matches(conn, table, t) for t in new] == [1] * len(new)
        assert [matches(conn, table, t) for t in old] == [0] * len(old)
    assert_matches_full_rebuild(root, db, tmp_path)


def test_go_package_and_manifest_changes_match_a_full_rebuild(tmp_path: Path) -> None:
    """T04: Standard-language files whose meaning depends on go.mod and on their package."""
    root = copy_fixture("goapi", tmp_path / "src")
    db = tmp_path / "inc.db"
    index(root, db, full=True)
    manifest = root / "go.mod"
    module = manifest.read_text().splitlines()[0].split()[1]

    def rename_module(old: str, new: str) -> None:
        for path in [manifest, *sorted(root.rglob("*.go"))]:
            path.write_text(path.read_text().replace(old, new))

    manifest.write_text(manifest.read_text().replace(module, "example.invalid/renamed"))
    index(root, db)  # imports still name the old module
    assert_matches_full_rebuild(root, db, tmp_path)
    rename_module(module, "example.invalid/renamed")
    index(root, db)
    assert_matches_full_rebuild(root, db, tmp_path)
    package = next(p.parent for p in sorted(root.rglob("*.go")) if p.parent != root)
    (package / "extra.go").write_text(
        f"package {package.name}\n\nfunc Extra() int {{ return 1 }}\n"
    )
    index(root, db)
    assert_matches_full_rebuild(root, db, tmp_path)
    (package / "extra.go").unlink()
    index(root, db)
    assert_matches_full_rebuild(root, db, tmp_path)


class InterruptedRunError(Exception):
    pass


@pytest.mark.parametrize("full", [False, True])
def test_an_interrupted_refresh_changes_nothing(tmp_path: Path, full: bool) -> None:
    """I01: stop at every progress report. The old index stays complete (also for readers
    while the run goes on), and the next refresh equals a fresh index."""
    root = tmp_path / "repo"
    root.mkdir()
    (root / "gone.py").write_text("X = 1\n")
    (root / "b.py").write_text("from a import old\n\n\ndef use():\n    return old()\n")
    before_files = {"a.py": "def old():\n    return 1\n"}
    after_files = {"a.py": "def new():\n    return 1\n", "c.py": "import a\n"}
    for name, text in before_files.items():
        (root / name).write_text(text)
    base = tmp_path / "base.db"
    index(root, base, full=True)
    for name, text in after_files.items():
        (root / name).write_text(text)
    (root / "gone.py").unlink()

    def attempt(db: Path, stop_at: int | None) -> list[str]:
        """Run on a copy of the old index; ``progress`` call ``stop_at`` raises."""
        source, conn = connect(base), open_index(db)
        source.backup(conn)
        source.close()
        before = full_dump(conn)
        calls: list[str] = []

        def progress(phase: str, done: int, total: int) -> None:
            calls.append(phase)
            reader = connect(db)
            if phase != "embed":  # the last phase runs after publication
                assert full_dump(reader) == before, f"partial index visible during {phase}"
            reader.close()
            if len(calls) == stop_at:
                raise InterruptedRunError

        config = AppConfig(home=tmp_path)
        try:
            index_repository(conn, root, config, full=full, progress=progress, use_git=False)
        except InterruptedRunError:
            if calls[-1] != "embed":
                conn.rollback()
                assert full_dump(conn) == before
        finally:
            conn.close()
        return calls

    phases = attempt(tmp_path / "complete.db", None)
    assert {"discover", "parse", "resolve", "analyze", "chunk", "embed"} <= set(phases)
    scratch = tmp_path / "scratch"
    scratch.mkdir()
    for stop_at in range(1, len(phases) + 1):
        db = tmp_path / f"stopped{stop_at}.db"
        attempt(db, stop_at)
        index(root, db)
        assert_matches_full_rebuild(root, db, scratch)


def test_an_index_from_before_the_single_transaction_is_rebuilt_once(tmp_path: Path) -> None:
    """Older versions may have stored new hashes without the symbols that belong to them."""
    root, db = tmp_path / "repo", tmp_path / "old.db"
    root.mkdir()
    (root / "a.py").write_text("def f():\n    return 1\n")
    index(root, db, full=True)
    conn = open_index(db)
    conn.execute("DELETE FROM symbols_fts")
    conn.execute("DELETE FROM symbols")
    conn.execute("DELETE FROM meta WHERE key = 'index_format'")
    conn.commit()
    conn.close()
    assert index(root, db).kind == "full"
    assert_matches_full_rebuild(root, db, tmp_path)
    assert index(root, db).kind == "incremental"


@pytest.mark.parametrize("older", ["2", "3"])
def test_an_index_of_an_older_format_is_rebuilt_once(tmp_path: Path, older: str) -> None:
    """Format 3 had two meanings (Step 8 lanes B and C), so neither one is up to date."""
    root, db = tmp_path / "repo", tmp_path / "old.db"
    root.mkdir()
    (root / "a.py").write_text('PASSWORD = "correct horse battery"\n\ndef f():\n    return 1\n')
    index(root, db, full=True)
    conn = open_index(db)
    conn.execute("UPDATE chunks SET provider_text = NULL")
    conn.execute("UPDATE meta SET value = ? WHERE key = 'index_format'", (older,))
    conn.commit()
    conn.close()
    assert index(root, db).kind == "full"
    assert_matches_full_rebuild(root, db, tmp_path)
    conn = open_index(db)
    missing = conn.execute("SELECT count(*) FROM chunks WHERE provider_text IS NULL").fetchone()[0]
    conn.close()
    assert missing == 0
    assert index(root, db).kind == "incremental"


def test_invalid_unicode_costs_one_file_at_most(tmp_path: Path) -> None:
    """R03: a lone surrogate in a manifest and a file name that is not UTF-8."""
    root, db = tmp_path / "repo", tmp_path / "inc.db"
    root.mkdir()
    (root / "package.json").write_text('{"name": "\\ud800", "main": "i.js"}')
    (root / "ok.py").write_text("def fine():\n    return 1\n")
    with open(os.fsencode(str(root)) + b"/bad\xff.py", "wb") as fh:  # noqa: PTH123
        fh.write(b"x = 1\n")
    report = index(root, db, full=True)
    conn = connect(db)
    assert [r[0] for r in conn.execute("SELECT name FROM symbols")] == ["fine"]
    files = {
        r[0]: tuple(r)[1:]
        for r in conn.execute("SELECT path, parse_status, parse_error FROM files")
    }
    assert files["ok.py"] == ("ok", None)
    assert files["package.json"][0] == "partial"
    assert "Unicode" in files["package.json"][1]
    assert set(files) == {"ok.py", "package.json"}
    assert [e["path"] for e in report.errors if e["phase"] == "discover"] == ["bad\ufffd.py"]
    (root / "ok.py").write_text("def finer():\n    return 1\n")
    index(root, db)
    assert_matches_full_rebuild(root, db, tmp_path)


def test_facts_sqlite_rejects_cost_one_file(
    tmp_path: Path, monkeypatch: pytest.MonkeyPatch
) -> None:
    """R03: the savepoint behind the worker's own check."""
    from codeatlas.store import index_store

    root, db = tmp_path / "repo", tmp_path / "inc.db"
    root.mkdir()
    (root / "a.py").write_text("def a():\n    return 1\n")
    (root / "b.py").write_text("def b():\n    return 1\n")
    real = index_store.write_facts

    def write(conn: sqlite3.Connection, file_id: int, facts: Any) -> list[int]:
        ids = real(conn, file_id, facts)
        if facts.path == "a.py":
            conn.execute("INSERT INTO meta (key, value) VALUES ('x', ?)", ("\ud800",))
        return ids

    with monkeypatch.context() as patch:
        patch.setattr(index_store, "write_facts", write)
        report = index(root, db, full=True)
    assert [(e["path"], e["phase"]) for e in report.errors] == [("a.py", "parse")]
    conn = connect(db)
    assert [r[0] for r in conn.execute("SELECT name FROM symbols")] == ["b"]
    index(root, db)  # tried again although the file is unchanged
    assert_matches_full_rebuild(root, db, tmp_path)


def test_a_transient_parse_failure_is_retried(
    tmp_path: Path, monkeypatch: pytest.MonkeyPatch
) -> None:
    """R11: the file did not change, but a timeout says nothing about its content."""
    root, db = tmp_path / "repo", tmp_path / "inc.db"
    root.mkdir()
    (root / "a.py").write_text("def foo():\n    return 1\n")
    (root / "b.py").write_text("from a import foo\n\n\ndef use():\n    return foo()\n")
    with monkeypatch.context() as patch:
        patch.setattr(worker, "parse_one", parse_with_timeout)
        report = index(root, db, full=True)
    assert [e["path"] for e in report.errors] == ["a.py"]
    assert not connect(db).execute("SELECT 1 FROM symbols WHERE name = 'foo'").fetchone()
    assert index(root, db).parsed == 1
    assert_matches_full_rebuild(root, db, tmp_path)
    assert index(root, db).parsed == 0


def test_a_failure_caused_by_the_content_is_not_retried(tmp_path: Path) -> None:
    root, db = tmp_path / "repo", tmp_path / "inc.db"
    root.mkdir()
    (root / "broken.py").write_text("def f(:\n")
    index(root, db, full=True)
    assert connect(db).execute("SELECT parse_status FROM files").fetchone()[0] != "ok"
    assert index(root, db).parsed == 0
