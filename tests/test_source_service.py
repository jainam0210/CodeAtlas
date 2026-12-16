"""Source reads after the file changed on disk (docs/REVIEW.md I10): text of one version is never
paired with line numbers, outline or commit of another."""

from __future__ import annotations

import hashlib
from pathlib import Path

import pytest
from helpers import connect, index, init_git

from codeatlas.server.source_service import CHANGED, definition, file_content, references
from codeatlas.store.app_store import RepoRow, create_repo, get_repo, open_app

A = "def target():\n    return 1\n"
B = "from a import target\n\n\ndef use():\n    return target()\n"


@pytest.fixture
def indexed(tmp_path: Path) -> tuple[Path, Path, RepoRow]:
    root, db = tmp_path / "repo", tmp_path / "data" / "index.db"
    root.mkdir()
    (root / "a.py").write_text(A)
    (root / "b.py").write_text(B)
    init_git(root)
    index(root, db, full=True)
    app = open_app(tmp_path / "app.db")
    create_repo(
        app, repo_id="demo-00000000", name="demo", source_kind="local", source=str(root),
        local_path=str(root), branch=None,
    )  # fmt: skip
    repo = get_repo(app, "demo-00000000")
    app.close()
    assert repo is not None
    return root, db, repo


def test_an_unchanged_file_has_its_metadata(indexed: tuple[Path, Path, RepoRow]) -> None:
    _, db, repo = indexed
    conn = connect(db)
    found = file_content(conn, repo, "b.py")
    assert (found.text, found.parse_status, found.parse_error) == (B, "ok", None)
    assert [s.name for s in found.outline] == ["use"]
    assert found.commit
    assert [c.symbol.name for c in definition(conn, repo, "b.py", 5, 13).candidates] == ["target"]


def test_a_changed_file_is_shown_without_old_metadata(
    indexed: tuple[Path, Path, RepoRow],
) -> None:
    root, db, repo = indexed
    changed = "# one\n# two\n# three\n" + B
    (root / "b.py").write_text(changed)
    conn = connect(db)
    found = file_content(conn, repo, "b.py")
    assert found.text == changed
    assert found.sha256 == hashlib.sha256(changed.encode()).hexdigest()
    assert (found.size, found.line_count) == (len(changed), 8)
    assert (found.outline, found.commit) == ([], None)
    assert (found.parse_status, found.parse_error) == ("partial", CHANGED)
    # Line 5 was the call; now it is an import-free line of another meaning.
    there = definition(conn, repo, "b.py", 8, 13)
    assert (there.token, there.candidates, there.unresolved_reason) == ("target", [], CHANGED)
    symbol = conn.execute("SELECT id FROM symbols WHERE name = 'target'").fetchone()[0]
    items = references(conn, repo, symbol, 1, 50).items
    assert items
    assert all(i.excerpt is None for i in items if i.path == "b.py")
    index(root, db)
    conn = connect(db)
    assert file_content(conn, repo, "b.py").parse_error is None
    assert any(i.excerpt == "return target()" for i in references(conn, repo, symbol, 1, 50).items)


def test_a_replaced_root_is_not_served(indexed: tuple[Path, Path, RepoRow]) -> None:
    """F01 for reads: the approved path became a symlink to another directory."""
    root, db, repo = indexed
    other = root.with_name("other")
    other.mkdir()
    (other / "a.py").write_text("SECRET = 1\n")
    root.rename(root.with_name("moved"))
    root.symlink_to(other, target_is_directory=True)
    assert file_content(connect(db), repo, "a.py").text is None
