"""SPEC §10.2 chunking: stored text stays proportional to the source (docs/REVIEW.md I06)."""

from __future__ import annotations

from pathlib import Path

import pytest
from helpers import connect, index

from codeatlas.indexing.chunking import GROWTH_ALLOWANCE, MAX_GROWTH


def _stored(tmp_path: Path, name: str, source: str) -> tuple[list[tuple[str | None, str]], int]:
    """``(symbol, text)`` of every stored chunk, and the size of all stored text."""
    root, db = tmp_path / "repo", tmp_path / "index.db"
    root.mkdir()
    (root / name).write_text(source, "utf-8")
    index(root, db, full=True)
    conn = connect(db)
    rows = conn.execute(
        "SELECT s.name, c.text FROM chunks c LEFT JOIN symbols s ON s.id = c.symbol_id "
        "ORDER BY c.id"
    ).fetchall()
    (total,) = conn.execute("SELECT SUM(LENGTH(text)) FROM chunks").fetchone()
    conn.close()
    return [(r[0], r[1]) for r in rows], int(total)


@pytest.mark.parametrize("count", [10, 400])
def test_functions_on_one_line_do_not_multiply_it(tmp_path: Path, count: int) -> None:
    # Text of several bytes per character before the functions: columns are byte offsets.
    line = "var title = 'größe→';" + " ".join(f"function f{i}(){{}}" for i in range(count))
    filler = "".join(f"// line {i}\n" for i in range(count))  # keeps it from being "minified"
    source = f"{filler}{line}\n"
    chunks, total = _stored(tmp_path, "dense.js", source)
    assert total <= 3 * len(source)
    own = {name: text for name, text in chunks if name}
    assert own == {f"f{i}": f"function f{i}(){{}}" for i in range(count)}
    assert any("var title = 'größe→'" in text for name, text in chunks if name is None)


def test_deeply_nested_classes_do_not_multiply_the_file(tmp_path: Path) -> None:
    depth = 80
    source = "".join(f"{' ' * i}class C{i}:\n" for i in range(depth))
    source += "".join(f"{' ' * depth}value_{i} = {i}\n" for i in range(200))
    _, total = _stored(tmp_path, "nested.py", source)
    assert total <= MAX_GROWTH * len(source) + GROWTH_ALLOWANCE


def test_ordinary_symbols_keep_whole_lines(tmp_path: Path) -> None:
    source = (
        "export const one = () => {\n  return 1;\n};\n\nexport function two() {\n  return 2;\n}\n"
    )
    chunks, _ = _stored(tmp_path, "m.ts", source)
    assert {n: t for n, t in chunks if n} == {
        "one": "export const one = () => {\n  return 1;\n};",
        "two": "export function two() {\n  return 2;\n}",
    }
