"""SPEC §10.1: keyword search (FTS5 bm25) and symbol search (exact > prefix > substring >
fuzzy), including hostile queries."""

from __future__ import annotations

import sqlite3

import pytest
from helpers import connect, copy_fixture, index

from codeatlas.indexing.chunking import chunk_file, identifier_terms, split_identifier
from codeatlas.parsing.worker import ParseJob, parse_source
from codeatlas.store.fts import keyword_search, query_terms, symbol_search


@pytest.fixture(scope="module")
def conn(tmp_path_factory: pytest.TempPathFactory) -> sqlite3.Connection:
    base = tmp_path_factory.mktemp("search")
    root = copy_fixture("pyshop", base / "src")
    (root / "shop" / "inventory.py").write_text(
        "class InventoryCounter:\n    def count_items(self):\n        return 1\n\n\n"
        "def apply_discount_rules():\n    return 2\n"
    )
    db = base / "data" / "index.db"
    index(root, db, full=True)
    return connect(db)


def test_identifier_splitting() -> None:
    assert split_identifier("parseHTTPResponse_v2") == ["parse", "http", "response", "v", "2"]
    assert "order" in identifier_terms("class OrderService: placeOrder()")


def test_keyword_finds_code_with_line_snippets(conn: sqlite3.Connection) -> None:
    hits, total = keyword_search(conn, "apply_discount")
    assert total >= 2
    paths = [h.path for h in hits]
    # Whole-identifier matches outrank apply_discount_rules (a longer identifier).
    assert paths.index("shop/pricing.py") < paths.index("shop/inventory.py")
    assert paths.index("tests/test_pricing.py") < paths.index("shop/inventory.py")
    top = next(h for h in hits if h.path == "shop/pricing.py")
    assert top.snippet
    assert "apply_discount" in top.snippet
    assert top.start_line is not None
    assert top.snippet_start_line is not None
    for h in top.highlights:
        line = top.snippet.splitlines()[h.line - top.snippet_start_line]
        assert line[h.start_col : h.end_col].lower() in {"apply_discount", "apply", "discount"}


def test_keyword_matches_split_identifiers_and_prefixes(conn: sqlite3.Connection) -> None:
    hits, _ = keyword_search(conn, "inventory counter")
    assert hits
    assert hits[0].path == "shop/inventory.py"
    prefix, _ = keyword_search(conn, "Invent")  # last word is a prefix
    assert any(h.path == "shop/inventory.py" for h in prefix)


def test_keyword_path_matches_rank_first(conn: sqlite3.Connection) -> None:
    hits, _ = keyword_search(conn, "pricing")
    assert hits[0].kind == "file"
    assert hits[0].path == "shop/pricing.py"


def test_keyword_filters(conn: sqlite3.Connection) -> None:
    hits, _ = keyword_search(conn, "fixture", langs=["markdown"])
    assert hits
    assert all(h.language == "markdown" for h in hits)
    hits, _ = keyword_search(conn, "apply_discount", path_glob="tests/*")
    assert hits
    assert all(h.path.startswith("tests/") for h in hits)
    with_secret, _ = keyword_search(conn, "EXAMPLE_ONLY")
    assert ".env" in {h.path for h in with_secret}
    without, _ = keyword_search(conn, "EXAMPLE_ONLY", exclude_secrets=True)
    assert ".env" not in {h.path for h in without}


def test_keyword_pagination_is_stable(conn: sqlite3.Connection) -> None:
    every, total = keyword_search(conn, "def", page_size=100)
    pages = [keyword_search(conn, "def", page=p, page_size=3)[0] for p in (1, 2, 3)]
    flat = [(h.path, h.start_line) for page in pages for h in page]
    assert flat == [(h.path, h.start_line) for h in every[:9]]
    assert total == len(every)


@pytest.mark.parametrize(
    "hostile",
    [
        '"', "'", "*", "AND", "OR NOT", "NEAR(a b)", "a:b", "col:text", "(((", "^x",
        "\x00", "' OR 1=1 --", "apply_discount\" OR \"x", "🙂", "a" * 2000,
    ],
)  # fmt: skip
def test_hostile_queries_never_error(conn: sqlite3.Connection, hostile: str) -> None:
    hits, total = keyword_search(conn, hostile)
    assert total >= 0
    assert isinstance(hits, list)
    symbol_search(conn, hostile)


def test_query_terms_are_plain_words() -> None:
    assert query_terms('foo" OR bar NEAR(x)') == ["foo", "or", "bar", "near", "x"]


def test_symbol_search_tiers(conn: sqlite3.Connection) -> None:
    hits, _ = symbol_search(conn, "apply_discount")
    assert [(h.qualified_name, h.match) for h in hits[:2]] == [
        ("shop.pricing.apply_discount", "exact"),
        ("shop.inventory.apply_discount_rules", "prefix"),
    ]
    sub, _ = symbol_search(conn, "ntoryCount")
    assert [(h.qualified_name, h.match) for h in sub] == [
        ("shop.inventory.InventoryCounter", "substring"),  # the name itself matches
        ("shop.inventory.InventoryCounter.count_items", "substring"),  # only its parent does
    ]
    fuzzy, _ = symbol_search(conn, "invcnt")
    assert fuzzy
    assert fuzzy[0].match == "fuzzy"
    assert fuzzy[0].qualified_name == "shop.inventory.InventoryCounter"
    dotted, _ = symbol_search(conn, "OrderService.place")
    assert dotted[0].qualified_name == "shop.services.OrderService.place"
    assert dotted[0].match == "exact"


def test_symbol_search_filters_and_boosts(conn: sqlite3.Connection) -> None:
    hits, _ = symbol_search(conn, "save", kinds=["method"])
    assert hits
    assert all(h.kind == "method" for h in hits)
    ids = {h.qualified_name: h.id for h in hits}
    base, order = ids["shop.models.Base.save"], ids["shop.models.Order.save"]
    boosted, _ = symbol_search(conn, "save", kinds=["method"], pagerank={base: 0.0, order: 1.0})
    assert boosted[0].qualified_name == "shop.models.Order.save"
    boosted, _ = symbol_search(conn, "save", kinds=["method"], pagerank={base: 1.0, order: 0.0})
    assert boosted[0].qualified_name == "shop.models.Base.save"
    in_tests, _ = symbol_search(conn, None, path_glob="tests/*")
    assert [h.qualified_name for h in in_tests] == ["tests.test_pricing.test_discount"]
    langs, _ = symbol_search(conn, "apply", langs=["typescript"])
    assert langs == []


def test_chunks_follow_symbols() -> None:
    text = (
        "import os\n\n\nclass A:\n    def m(self):\n        return 1\n\n\n"
        "def f():\n    def g():\n        return 2\n    return g()\n"
    )
    facts = parse_source(ParseJob("/x", "m.py", "python"), text.encode())
    chunks = chunk_file("m.py", text, facts)
    spans = [(c.start_line, c.end_line) for c in chunks]
    assert (5, 6) in spans  # method m: one chunk
    assert (9, 12) in spans  # f, with its nested g kept inside
    assert all(c.content_hash for c in chunks)
    assert len({c.content_hash for c in chunks}) == len(chunks)


def test_symbol_fuzzy_total_does_not_depend_on_page_size(tmp_path) -> None:
    from codeatlas.store.index_store import open_index

    with open_index(tmp_path / "index.db") as db:
        db.execute(
            "INSERT INTO files (id, path, tier, size, sha256, loc, is_test, is_config, "
            "is_generated, is_secret_like, parse_status) VALUES "
            "(1, 'a.py', 'deep', 1, 'x', 2, 0, 0, 0, 0, 'ok')"
        )
        db.executemany(
            "INSERT INTO symbols (file_id, name, qualified_name, kind, start_line, start_col, "
            "end_line, end_col, decorators_json, exported, content_hash) "
            "VALUES (1, ?, ?, 'function', 1, 0, 1, 1, '[]', 0, 'x')",
            [(key, key) for key in ("abc", "axbyc")],
        )
        first, total = symbol_search(db, "abc", page_size=1)
        second, next_total = symbol_search(db, "abc", page=2, page_size=1)
        assert [h.name for h in first + second] == ["abc", "axbyc"]
        assert total == next_total == 2


def test_keyword_path_terms_are_literal_and_use_shell_globs(tmp_path) -> None:
    from codeatlas.store.index_store import open_index

    with open_index(tmp_path / "index.db") as db:
        db.executemany(
            "INSERT INTO files (path, tier, size, sha256, loc, is_test, is_config, "
            "is_generated, is_secret_like, parse_status) VALUES "
            "(?, 'basic', 1, 'x', 1, 0, 0, 0, 0, 'ok')",
            [(name,) for name in ("axb.txt", "a_b.txt", "b_a_b.txt")],
        )
        hits, _ = keyword_search(db, "a_b")
        assert [hit.path for hit in hits] == ["a_b.txt", "b_a_b.txt"]
        hits, _ = keyword_search(db, "a_b", path_glob="[!a]*.txt")
        assert [hit.path for hit in hits] == ["b_a_b.txt"]


def test_keyword_builds_only_the_page_snippets(conn, monkeypatch) -> None:
    from codeatlas.store import fts

    original = fts.make_snippet
    calls = []

    def snippet(*args):
        calls.append(args[1])
        return original(*args)

    monkeypatch.setattr(fts, "make_snippet", snippet)
    hits, total = fts.keyword_search(conn, "def", page_size=1)
    assert total > 1
    assert len(calls) == len(hits) == 1
