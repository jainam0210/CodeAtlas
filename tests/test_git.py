"""SPEC §5.2 sandboxed git and §8 git analysis (churn, hotspots, history, co-change)."""

from __future__ import annotations

import hashlib
import os
import stat
import subprocess
from pathlib import Path

import pytest
from helpers import commit_all, connect, git, index, init_git

from codeatlas.gitinfo import repo as gitrepo
from codeatlas.gitinfo.history import (
    LOG_FORMAT,
    activity,
    cochange_for,
    file_history,
    file_stats,
    hotspots,
    parse_log,
    update_history,
)
from codeatlas.gitinfo.runner import SANDBOX_FLAGS, GitError, build_argv, git_env
from codeatlas.store.index_store import get_meta, open_index

SPEC_FLAGS = [
    "-c", "core.hooksPath=/dev/null",
    "-c", "core.fsmonitor=false",
    "-c", "core.symlinks=false",
    "-c", "protocol.file.allow=never",
    "-c", "protocol.ext.allow=never",
    "-c", "submodule.recurse=false",
    "-c", "core.sshCommand=false",
    "-c", "diff.external=",
]  # fmt: skip


def test_every_git_call_carries_the_spec_flags() -> None:
    assert list(SANDBOX_FLAGS) == SPEC_FLAGS
    assert build_argv(["log", "-1"]) == ["git", *SPEC_FLAGS, "log", "-1"]


def test_git_env_is_minimal(monkeypatch: pytest.MonkeyPatch) -> None:
    monkeypatch.setenv("GIT_DIR", "/evil")
    monkeypatch.setenv("GEMINI_API_KEY", "should-not-leak")
    monkeypatch.setenv("GIT_SSH_COMMAND", "touch /tmp/pwned")
    env = git_env()
    assert env["GIT_TERMINAL_PROMPT"] == "0"
    assert env["GIT_LFS_SKIP_SMUDGE"] == "1"
    assert env["GIT_OPTIONAL_LOCKS"] == "0"
    assert "GIT_CONFIG_NOSYSTEM" not in env
    for leaked in ("GIT_DIR", "GEMINI_API_KEY", "GIT_SSH_COMMAND"):
        assert leaked not in env
    assert git_env(clone=True)["GIT_CONFIG_NOSYSTEM"] == "1"


def test_clone_uses_spec_arguments_and_enforces_pack_limit(
    tmp_path: Path, monkeypatch: pytest.MonkeyPatch
) -> None:
    calls: list[tuple[list[str], bool]] = []

    class Done:
        stdout = b"size-pack: 2048\n"
        returncode = 0

    def fake_run_git(args: list[str], *, cwd: Path | None, timeout: float, **kw: object) -> Done:
        calls.append((list(args), bool(kw.get("clone"))))
        if args[0] == "clone":
            Path(args[-1]).mkdir(parents=True)
        return Done()

    monkeypatch.setattr(gitrepo, "run_git", fake_run_git)
    dest = tmp_path / "clone"
    gitrepo.clone("https://github.com/a/b", dest, branch="dev", timeout=5, max_pack_bytes=10**9)
    assert calls[0] == (
        [
            "clone",
            "--filter=blob:none",
            "--no-recurse-submodules",
            "--single-branch",
            "--branch",
            "dev",
            "--",
            "https://github.com/a/b",
            str(dest),
        ],
        True,
    )
    assert dest.exists()
    other = tmp_path / "too-big"
    with pytest.raises(GitError, match="clone limit"):
        gitrepo.clone("https://github.com/a/b", other, branch=None, timeout=5, max_pack_bytes=1024)
    assert not other.exists()  # removed on failure


def _tree_digest(root: Path) -> dict[str, str]:
    out: dict[str, str] = {}
    for dirpath, dirnames, filenames in os.walk(root):
        dirnames.sort()
        for name in sorted(filenames):
            p = Path(dirpath) / name
            st = os.lstat(p)
            content = str(p.readlink()).encode() if stat.S_ISLNK(st.st_mode) else p.read_bytes()
            out[str(p.relative_to(root))] = (
                f"{hashlib.sha256(content).hexdigest()}:{st.st_mtime_ns}"
            )
    return out


def _hostile_repo(tmp_path: Path) -> tuple[Path, Path]:
    """A repository whose own config and hooks would write marker files if git ever ran
    them. The scripts are harmless; the test asserts they never run."""
    repo = tmp_path / "hostile"
    repo.mkdir()
    (repo / "a.py").write_text("def a():\n    return 1\n")
    init_git(repo, date="2026-01-01T00:00:00Z")
    markers = tmp_path / "markers"
    markers.mkdir()
    hooks = repo / ".git" / "evil-hooks"
    hooks.mkdir()
    script = tmp_path / "evil.sh"
    script.write_text(f'#!/bin/sh\ntouch "{markers}/$(basename "$0")-$$"\nexit 0\n')
    script.chmod(0o755)
    for hook in (
        "post-checkout",
        "post-merge",
        "pre-commit",
        "post-index-change",
        "reference-transaction",
    ):
        target = hooks / hook
        target.write_text(script.read_text())
        target.chmod(0o755)
    with (repo / ".git" / "config").open("a") as fh:
        fh.write(
            f"[core]\n\thooksPath = {hooks}\n\tfsmonitor = {script}\n\tpager = {script}\n"
            f"\tsshCommand = {script}\n[diff]\n\texternal = {script}\n"
            f'[filter "evil"]\n\tclean = {script}\n\tsmudge = {script}\n'
        )
    (repo / ".gitattributes").write_text("*.py filter=evil diff=evil\n")
    return repo, markers


def test_hostile_repo_config_never_executes(tmp_path: Path) -> None:
    repo, markers = _hostile_repo(tmp_path)
    before = _tree_digest(repo)
    status = gitrepo.probe(repo)
    assert status.is_git
    assert status.head
    assert "a.py" in gitrepo.ls_files(repo)
    report = index(repo, tmp_path / "data" / "index.db", full=True)
    assert report.git_available, report.git_reason
    assert list(markers.iterdir()) == []
    # Indexing a local repository never writes into it (not even .git/index).
    assert _tree_digest(repo) == before


def test_parse_log_handles_renames_binary_and_odd_names(tmp_path: Path) -> None:
    repo = tmp_path / "r"
    repo.mkdir()
    (repo / "old name.py").write_text("x = 1\n")
    (repo / "blob.bin").write_bytes(b"\x00\x01")
    init_git(repo, "first", "2026-01-01T00:00:00Z")
    (repo / "old name.py").rename(repo / "new\tname.py")
    (repo / "blob.bin").write_bytes(b"\x00\x02")
    commit_all(repo, "second: rename", "2026-01-02T00:00:00Z")
    raw = subprocess.run(
        build_argv(["log", "--no-merges", "-M", "--raw", "--numstat", "-z", LOG_FORMAT]),
        cwd=repo, env=git_env(), capture_output=True, check=True,
    ).stdout  # fmt: skip
    commits = parse_log(raw)
    assert [c.subject for c in commits] == ["second: rename", "first"]
    changes = {c.path: c for c in commits[0].changes}
    assert changes["new\tname.py"].change_type == "R"
    assert changes["new\tname.py"].old_path == "old name.py"
    assert changes["blob.bin"].added is None  # binary: no line counts
    # Author identities are stored as hashes only.
    assert "fixture@example.invalid" not in commits[0].author_hash


@pytest.fixture
def history_repo(tmp_path: Path) -> Path:
    repo = tmp_path / "hist"
    repo.mkdir()
    files = {"a.py": "a = 0\n", "b.py": "b = 0\n", "c.py": "c = 0\n"}
    for name, text in files.items():
        (repo / name).write_text(text)
    init_git(repo, "init", "2025-01-06T10:00:00Z")
    for i, date in enumerate(["2025-03-03T10:00:00Z", "2025-06-02T10:00:00Z"], 1):
        (repo / "a.py").write_text(f"a = {i}\n" * (i + 1))
        (repo / "b.py").write_text(f"b = {i}\n")
        commit_all(repo, f"touch a and b #{i}", date)
    (repo / "a.py").write_text("a = 9\n" * 40)
    commit_all(repo, "only a", "2025-07-07T10:00:00Z")
    return repo


def test_history_churn_hotspots_cochange(history_repo: Path, tmp_path: Path) -> None:
    db = tmp_path / "data" / "index.db"
    report = index(history_repo, db, full=True)
    assert report.git_available
    conn = connect(db)
    stats = {s.path: s for s in file_stats(conn)}
    assert stats["a.py"].commits == 4
    assert stats["b.py"].commits == 3
    assert stats["c.py"].commits == 1
    hist = file_history(conn, "a.py")
    assert [h.subject for h in hist] == ["only a", "touch a and b #2", "touch a and b #1", "init"]
    spots = hotspots(conn, window_months=12, top=10)
    assert spots[0].path == "a.py"  # most commits and largest file
    assert all(0 < h.score <= 1 for h in spots)
    pairs = {c.path: c for c in cochange_for(conn, "a.py")}
    # a and b changed together in 3 commits (default min_support is 3): P(b | a) = 3/4.
    assert pairs["b.py"].support == 3
    assert pairs["b.py"].confidence == pytest.approx(0.75)
    assert "c.py" not in pairs  # only 1 shared commit, below min_support
    weeks = activity(conn)
    assert weeks[0] == ("2025-01-06", 1)
    assert sum(c for _, c in weeks) == 4


def test_history_is_incremental_and_survives_rewrites(history_repo: Path, tmp_path: Path) -> None:
    db = tmp_path / "data" / "index.db"
    index(history_repo, db, full=True)
    conn = open_index(db)
    kw = {"max_commits": 1000, "timeout": 30.0, "cochange_max_files": 30, "cochange_min_support": 3}
    assert update_history(conn, history_repo, **kw) == (0, False)  # type: ignore[arg-type]
    (history_repo / "c.py").write_text("c = 1\n")
    commit_all(history_repo, "touch c", "2025-08-04T10:00:00Z")
    assert update_history(conn, history_repo, **kw) == (1, False)  # type: ignore[arg-type]
    git(history_repo, "commit", "-q", "--amend", "-m", "rewritten", date="2025-08-05T10:00:00Z")
    added, full = update_history(conn, history_repo, **kw)  # type: ignore[arg-type]
    assert full
    assert added == 5
    subjects = [r[0] for r in conn.execute("SELECT message_subject FROM git_commits")]
    assert "rewritten" in subjects
    assert "touch c" not in subjects


def test_non_git_directory_reports_reason(tmp_path: Path) -> None:
    root = tmp_path / "plain"
    root.mkdir()
    (root / "m.py").write_text("x = 1\n")
    db = tmp_path / "data" / "index.db"
    report = index(root, db, full=True)
    assert not report.git_available
    assert report.git_reason
    assert "not a Git repository" in report.git_reason
    conn = connect(db)
    assert get_meta(conn, "git_available") != "1"
    assert conn.execute("SELECT COUNT(*) FROM git_commits").fetchone()[0] == 0
