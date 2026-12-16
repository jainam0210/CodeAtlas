"""SPEC §5.2 sandboxed git and §8 git analysis (churn, hotspots, history, co-change)."""

from __future__ import annotations

import hashlib
import os
import stat
import subprocess
import time
import tracemalloc
from pathlib import Path
from typing import Any

import pytest
from helpers import commit_all, connect, git, index, init_git

from codeatlas.config import AppConfig
from codeatlas.gitinfo import history, runner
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
from codeatlas.gitinfo.runner import (
    SANDBOX_FLAGS,
    GitError,
    GitSizeLimitError,
    GitTimeoutError,
    build_argv,
    git_env,
)
from codeatlas.indexing.pipeline import NO_LINE_COUNTS
from codeatlas.server.git_service import history_page, hotspot_list
from codeatlas.server.problems import ProblemError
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
#: Found by tests/test_security.py: signature checks run a program the repository names.
EXTRA_FLAGS = [
    "-c", "log.showSignature=false",
    "-c", "gpg.program=false",
    "-c", "gpg.ssh.program=false",
    "-c", "gpg.x509.program=false",
    "-c", "core.pager=cat",
]  # fmt: skip


def test_every_git_call_carries_the_spec_flags() -> None:
    assert list(SANDBOX_FLAGS) == SPEC_FLAGS + EXTRA_FLAGS
    assert build_argv(["log", "-1"]) == ["git", *SPEC_FLAGS, *EXTRA_FLAGS, "log", "-1"]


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


def test_clone_arguments_and_blobless_fallback(
    tmp_path: Path, monkeypatch: pytest.MonkeyPatch
) -> None:
    """B1: a full clone first; over the limit, the SPEC §5.2 blobless clone; then an error."""
    calls: list[tuple[list[str], bool]] = []
    sizes = iter([2048, 5000, 10, 5000, 5000])  # KiB, one per finished clone

    class Done:
        returncode = 0

        def __init__(self, stdout: bytes = b"") -> None:
            self.stdout = stdout

    def fake_run_git(args: list[str], *, cwd: Path | None, timeout: float, **kw: object) -> Done:
        if args[0] == "clone":
            calls.append((list(args), bool(kw.get("clone"))))
            Path(args[-1]).mkdir(parents=True)
            return Done()
        return Done(b"size-pack: %d\n" % next(sizes))

    monkeypatch.setattr(gitrepo, "run_git", fake_run_git)
    url, limit = "https://github.com/a/b", 4096 * 1024

    def expected(dest: Path, *filters: str) -> tuple[list[str], bool]:
        head = ["clone", *filters, "--no-recurse-submodules", "--single-branch"]
        return [*head, "--branch", "dev", "--", url, str(dest)], True

    fits, big, huge = tmp_path / "fits", tmp_path / "big", tmp_path / "huge"
    gitrepo.clone(url, fits, branch="dev", timeout=5, max_pack_bytes=limit)
    assert calls == [expected(fits)]
    calls.clear()
    gitrepo.clone(url, big, branch="dev", timeout=5, max_pack_bytes=limit)
    assert calls == [expected(big), expected(big, "--filter=blob:none")]
    assert fits.exists()
    assert big.exists()
    with pytest.raises(GitSizeLimitError, match="clone limit"):
        gitrepo.clone(url, huge, branch="dev", timeout=5, max_pack_bytes=limit)
    assert not huge.exists()  # removed on failure


def test_clone_processes_get_the_sandbox_and_only_https(
    tmp_path: Path, monkeypatch: pytest.MonkeyPatch
) -> None:
    """What each child process is really given: argv, directory and environment."""
    started: list[tuple[list[str], dict[str, Any]]] = []
    sizes = iter([5000, 10])  # KiB: the full clone is too large, the blobless one fits

    real_popen = subprocess.Popen

    def fake_popen(argv: list[str], **kwargs: Any) -> subprocess.Popen[bytes]:
        """Record what git would get; run a harmless child with the expected output."""
        started.append((argv, kwargs))
        if "clone" in argv:
            Path(argv[-1]).mkdir()
            return real_popen(["true"], **kwargs)
        return real_popen(["printf", "size-pack: %s\\n", str(next(sizes))], **kwargs)

    monkeypatch.setattr(runner.subprocess, "Popen", fake_popen)
    monkeypatch.setenv("GIT_SSH_COMMAND", "evil")
    monkeypatch.setenv("GIT_CONFIG_COUNT", "1")
    url, dest = "https://github.com/a/b", tmp_path / "data" / "src"
    gitrepo.clone(url, dest, branch=None, timeout=5, max_pack_bytes=4096 * 1024)

    head = ["git", *SANDBOX_FLAGS]
    tail = ["--no-recurse-submodules", "--single-branch", "--", url, str(dest)]
    assert [argv for argv, _ in started] == [
        [*head, "clone", *tail],
        [*head, "count-objects", "-v"],
        [*head, "clone", "--filter=blob:none", *tail],
        [*head, "count-objects", "-v"],
    ]
    for argv, kwargs in started:
        env = kwargs["env"]
        cloning = "clone" in argv
        assert kwargs["shell"] is False
        assert kwargs["cwd"] == (dest.parent if cloning else dest)
        assert env["GIT_ALLOW_PROTOCOL"] == ("https" if cloning else "")
        assert env.get("GIT_NO_LAZY_FETCH") == (None if cloning else "1")
        assert env["GIT_TERMINAL_PROMPT"] == "0"
        assert not {"GIT_SSH_COMMAND", "GIT_CONFIG_COUNT"} & set(env)


@pytest.fixture
def file_protocol(monkeypatch: pytest.MonkeyPatch) -> None:
    """Let clones read a local fixture repository; the product only ever allows https."""
    flags = tuple(f for f in SANDBOX_FLAGS if f != "protocol.file.allow=never")
    cleaned = [
        f for i, f in enumerate(flags) if not (f == "-c" and flags[i + 1 : i + 2] == ("-c",))
    ]
    real_env = runner.git_env

    def env(*, clone: bool = False) -> dict[str, str]:
        return real_env(clone=clone) | ({"GIT_ALLOW_PROTOCOL": "file"} if clone else {})

    monkeypatch.setattr(runner, "SANDBOX_FLAGS", tuple(cleaned))
    monkeypatch.setattr(runner, "git_env", env)


def test_url_clone_has_full_history(
    history_repo: Path, tmp_path: Path, file_protocol: None
) -> None:
    dest = tmp_path / "src"
    gitrepo.clone(f"file://{history_repo}", dest, branch=None, timeout=30, max_pack_bytes=10**9)
    db = tmp_path / "data" / "index.db"
    report = index(dest, db, full=True)
    assert report.git_available
    assert [e for e in report.errors if e["phase"] == "git"] == []
    page = history_page(connect(db), "a.py", 1, 50)
    assert page.total == 4
    assert page.stats is not None
    assert page.stats.lines_added == 1 + 2 + 3 + 40
    assert page.stats.line_counts_complete


def test_blobless_clone_still_has_history_without_network(
    history_repo: Path, tmp_path: Path, file_protocol: None
) -> None:
    """B1: history of a blobless clone never downloads old blobs; only line counts are lost."""
    git(history_repo, "config", "uploadpack.allowFilter", "true")
    dest = tmp_path / "src"
    gitrepo._clone_once(
        f"file://{history_repo}",
        dest,
        branch=None,
        timeout=30,
        max_pack_bytes=10**9,
        blobless=True,
    )
    missing = ["rev-list", "--objects", "--all", "--missing=print"]
    before = runner.run_git(missing, cwd=dest, timeout=30).stdout
    assert b"?" in before  # old file versions are really absent
    db = tmp_path / "data" / "index.db"
    report = index(dest, db, full=True)
    assert runner.run_git(missing, cwd=dest, timeout=30).stdout == before
    assert report.git_available
    assert [e["message"] for e in report.errors if e["phase"] == "git"] == [NO_LINE_COUNTS]
    conn = connect(db)
    assert {s.path: s.commits for s in file_stats(conn)} == {"a.py": 4, "b.py": 3, "c.py": 1}
    assert hotspots(conn, window_months=12, top=10)[0].path == "a.py"
    assert cochange_for(conn, "a.py")[0].path == "b.py"
    page = history_page(conn, "a.py", 1, 50)
    assert page.stats is not None
    assert not page.stats.line_counts_complete
    assert all(i.added is None for i in page.items)


def test_unreadable_history_is_reported_not_shown_as_empty(
    history_repo: Path, tmp_path: Path, monkeypatch: pytest.MonkeyPatch
) -> None:
    def fail(*args: object, **kw: object) -> None:
        raise GitTimeoutError("git log timed out after 120 s")

    monkeypatch.setattr(history, "read_log", fail)
    db = tmp_path / "data" / "index.db"
    report = index(history_repo, db, full=True)
    assert not report.git_available
    with pytest.raises(ProblemError, match=r"could not be read.*timed out"):
        history_page(connect(db), None, 1, 50)


def _fake_git(tmp_path: Path, monkeypatch: pytest.MonkeyPatch) -> Path:
    """A ``git`` that starts a helper which inherits its pipes, as git-remote-https does."""
    bin_dir = tmp_path / "bin"
    bin_dir.mkdir()
    pid_file = tmp_path / "helper.pid"
    script = bin_dir / "git"
    script.write_text(f'#!/bin/sh\nsleep 60 &\necho $! > "{pid_file}"\nwait\n')
    script.chmod(0o755)
    monkeypatch.setenv("PATH", f"{bin_dir}{os.pathsep}{os.environ['PATH']}")
    return pid_file


def _gone(pid: int) -> bool:
    for _ in range(100):
        try:
            os.kill(pid, 0)
            state = Path(f"/proc/{pid}/stat").read_text().rsplit(")", 1)[1].split()[0]
        except (ProcessLookupError, FileNotFoundError):
            return True  # it can also go between the two calls
        if state == "Z":
            return True
        time.sleep(0.02)
    return False


def test_timeout_is_hard_and_kills_helpers(tmp_path: Path, monkeypatch: pytest.MonkeyPatch) -> None:
    pid_file = _fake_git(tmp_path, monkeypatch)
    started = time.monotonic()
    with pytest.raises(GitTimeoutError, match="timed out"):
        runner.run_git(["log"], cwd=tmp_path, timeout=0.5)
    assert time.monotonic() - started < 10
    assert _gone(int(pid_file.read_text()))


def test_size_limit_stops_a_running_download(
    tmp_path: Path, monkeypatch: pytest.MonkeyPatch
) -> None:
    pid_file = _fake_git(tmp_path, monkeypatch)
    monkeypatch.setattr(runner, "WATCH_INTERVAL_S", 0.2)
    monkeypatch.setattr(gitrepo, "_dir_size", lambda path: 10**9)
    started = time.monotonic()
    with pytest.raises(GitSizeLimitError, match="clone limit"):
        gitrepo.clone(
            "https://github.com/a/b", tmp_path / "c", branch=None, timeout=50, max_pack_bytes=1024
        )
    assert time.monotonic() - started < 10  # long before the time limit
    assert _gone(int(pid_file.read_text()))


def test_only_clones_may_use_the_network() -> None:
    assert git_env()["GIT_ALLOW_PROTOCOL"] == ""
    assert git_env()["GIT_NO_LAZY_FETCH"] == "1"
    assert git_env(clone=True)["GIT_ALLOW_PROTOCOL"] == "https"
    assert "GIT_NO_LAZY_FETCH" not in git_env(clone=True)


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


# -- Step 8: bounded output, the history window, stale history and refreshed clones ------------
def _scripted_git(tmp_path: Path, monkeypatch: pytest.MonkeyPatch, body: str) -> None:
    bin_dir = tmp_path / "fake-bin"
    bin_dir.mkdir()
    script = bin_dir / "git"
    script.write_text(f"#!/bin/sh\n{body}\n")
    script.chmod(0o755)
    monkeypatch.setenv("PATH", f"{bin_dir}{os.pathsep}{os.environ['PATH']}")


def test_output_over_the_limit_stops_git(tmp_path: Path, monkeypatch: pytest.MonkeyPatch) -> None:
    """F03: the command is ended when it has printed too much, not when its time is up."""
    _scripted_git(tmp_path, monkeypatch, "head -c 1000000 /dev/zero\nsleep 60")
    monkeypatch.setattr(runner, "MAX_OUTPUT_BYTES", 100_000, raising=False)
    started = time.monotonic()
    with pytest.raises(GitError, match="printed more than"):
        runner.run_git(["ls-files"], cwd=tmp_path, timeout=8)
    assert time.monotonic() - started < 5


def test_only_the_end_of_the_diagnostics_is_kept(
    tmp_path: Path, monkeypatch: pytest.MonkeyPatch
) -> None:
    noise = "head -c 3000000 /dev/zero | tr '\\0' 'x' >&2"
    _scripted_git(tmp_path, monkeypatch, f"{noise}\necho >&2\necho 'fatal: the reason' >&2\nexit 3")
    with pytest.raises(GitError, match="fatal: the reason") as caught:
        runner.run_git(["log"], cwd=tmp_path, timeout=20)
    assert caught.value.returncode == 3
    proc = runner.run_git(["log"], cwd=tmp_path, timeout=20, check=False)
    assert len(proc.stderr) <= 64 * 1024


def _log_record(n: int, files: int) -> bytes:
    raw = b"".join(b":100644 100644 a b M\0dir/file%d.py\0" % i for i in range(files))
    numstat = b"".join(b"1\t2\tdir/file%d.py\0" % i for i in range(files))
    return b"\0\x01%040x\0a@example.invalid\x001700000000\0subject %d\0\n%s%s" % (
        n, n, raw, numstat,
    )  # fmt: skip


def test_history_is_parsed_in_bounded_memory(
    tmp_path: Path, monkeypatch: pytest.MonkeyPatch
) -> None:
    """F03: 100,000 changed files arrive in small pieces and go to SQLite in batches."""
    conn = open_index(tmp_path / "index.db")
    commits, files = 500, 200

    def fake_run_git(args: list[str], *, sink: Any = None, **kw: object) -> Any:
        if sink is None:
            return subprocess.CompletedProcess(args, 0, b"".join(
                _log_record(n, files) for n in range(commits)
            ))  # fmt: skip
        for n in range(commits):
            record = _log_record(n, files)
            for at in range(0, len(record), 1000):
                sink(record[at : at + 1000])
        return subprocess.CompletedProcess(args, 0, b"")

    monkeypatch.setattr(history, "run_git", fake_run_git)
    history._create_staging(conn)
    tracemalloc.start()
    result = history.read_log(conn, tmp_path, "HEAD", max_commits=commits, timeout=30)
    _, peak = tracemalloc.get_traced_memory()
    tracemalloc.stop()
    assert result == (commits, False, False)
    staged = conn.execute(
        "SELECT COUNT(*), SUM(added), SUM(deleted) FROM staged_changes"
    ).fetchone()
    assert tuple(staged) == (commits * files, commits * files, 2 * commits * files)
    assert peak < 12 * 1024 * 1024  # all records together would take more than twice that


def test_a_field_without_end_is_cut(monkeypatch: pytest.MonkeyPatch) -> None:
    monkeypatch.setattr(history, "MAX_FIELD_BYTES", 100)
    commits: list[history.Commit] = []
    parser = history.LogParser(commits.append)
    parser.feed(b"\0\x01" + b"a" * 40 + b"\0x\x001700000000\0")
    for _ in range(50):
        parser.feed(b"s" * 90)
    assert len(parser._rest) <= 100
    parser.feed(b"\0:1 1 a b M\0m.py\0")
    parser.finish()
    assert [(c.subject, [ch.path for ch in c.changes]) for c in commits] == [("s" * 100, ["m.py"])]


def _history_dump(db: Path) -> dict[str, list[tuple[Any, ...]]]:
    conn = connect(db)
    try:
        return {
            table: sorted(tuple(r) for r in conn.execute(f"SELECT * FROM {table}"))
            for table in ("git_commits", "git_file_changes", "cochange")
        }
    finally:
        conn.close()


def _assert_like_a_new_import(repo: Path, db: Path, config: AppConfig, tmp_path: Path) -> None:
    fresh = tmp_path / "fresh.db"
    for p in tmp_path.glob("fresh.db*"):
        p.unlink()
    index(repo, fresh, full=True, config=config)
    assert _history_dump(db) == _history_dump(fresh)


def test_too_much_history_is_cut_to_the_newest_commits_and_reported(
    history_repo: Path, tmp_path: Path, monkeypatch: pytest.MonkeyPatch
) -> None:
    """F03: an explicit partial history instead of an unbounded one."""
    monkeypatch.setattr(history, "MAX_FILE_CHANGES", 3, raising=False)
    config = AppConfig(home=tmp_path / "home")
    db = tmp_path / "index.db"
    report = index(history_repo, db, full=True, config=config)
    subjects = [r[0] for r in connect(db).execute(
        "SELECT message_subject FROM git_commits ORDER BY committed_at DESC"
    )]  # fmt: skip
    assert subjects == ["only a", "touch a and b #2"]
    messages = [e["message"] for e in report.errors if e["phase"] == "git"]
    assert len(messages) == 1
    assert "only the newest 2 commits" in messages[0]
    assert hotspot_list(connect(db), config, config.git_max_commits, 10).history_truncated
    (history_repo / "c.py").write_text("c = 1\n")
    commit_all(history_repo, "touch c", "2025-08-04T10:00:00Z")
    index(history_repo, db, config=config)
    _assert_like_a_new_import(history_repo, db, config, tmp_path)


def test_the_history_window_moves_with_each_refresh(history_repo: Path, tmp_path: Path) -> None:
    """F05: a refresh keeps the same latest commits that a new import reads."""
    db = tmp_path / "index.db"

    def refresh(limit: int) -> None:
        config = AppConfig(home=tmp_path / "home", git_max_commits=limit, cochange_min_support=1)
        index(history_repo, db, config=config)
        _assert_like_a_new_import(history_repo, db, config, tmp_path)
        assert len(_history_dump(db)["git_commits"]) == limit

    refresh(2)
    for i in range(5):  # one commit, then more than the window holds
        (history_repo / "b.py").write_text(f"b = {i}00\n")
        (history_repo / "c.py").write_text(f"c = {i}00\n")
        commit_all(history_repo, f"later {i}", f"2025-09-0{i + 1}T10:00:00Z")
        if i in (0, 4):
            refresh(2)
    refresh(4)  # a larger window needs older commits
    refresh(3)


def test_a_failed_history_update_is_not_shown_as_current(
    history_repo: Path, tmp_path: Path, monkeypatch: pytest.MonkeyPatch
) -> None:
    """F11: the index moves on to the new commit, its history does not."""
    db = tmp_path / "index.db"
    index(history_repo, db, full=True)
    old_head = get_meta(connect(db), "git_last_commit")
    assert old_head
    (history_repo / "c.py").write_text("c = 1\n")
    commit_all(history_repo, "touch c", "2025-08-04T10:00:00Z")

    def fail(*args: object, **kw: object) -> None:
        raise GitTimeoutError("git log timed out after 120 s")

    with monkeypatch.context() as patch:
        patch.setattr(history, "read_log", fail)
        for _ in range(2):  # it stays marked until a refresh succeeds
            report = index(history_repo, db)
            assert report.git_available
            assert report.git_reason is not None
            assert old_head[:12] in report.git_reason
            assert "timed out" in report.git_reason
            conn = connect(db)
            assert get_meta(conn, "git_reason") == report.git_reason
            assert get_meta(conn, "git_last_commit") == old_head
            assert history_page(conn, None, 1, 50).total == 4
    report = index(history_repo, db)
    assert (report.git_available, report.git_reason) == (True, None)
    _assert_like_a_new_import(history_repo, db, AppConfig(home=tmp_path / "home"), tmp_path)


def test_line_counts_of_names_with_tabs(tmp_path: Path) -> None:
    """F15: a later change to the file, not only its rename."""
    repo = tmp_path / "r"
    repo.mkdir()
    (repo / "a\tb\tc.py").write_text("x = 1\n")
    init_git(repo, "first", "2026-01-01T00:00:00Z")
    (repo / "a\tb\tc.py").write_text("x = 2\ny = 3\nz = 4\n")
    commit_all(repo, "second", "2026-01-02T00:00:00Z")
    db = tmp_path / "index.db"
    index(repo, db, full=True)
    rows = connect(db).execute("SELECT added, deleted FROM git_file_changes ORDER BY added")
    assert [tuple(r) for r in rows] == [(1, 0), (3, 1)]


@pytest.fixture
def upstream(history_repo: Path, tmp_path: Path, file_protocol: None) -> tuple[Path, Path]:
    """``(remote repository, CodeAtlas's clone of it)``."""
    clone = tmp_path / "clone"
    gitrepo.clone(f"file://{history_repo}", clone, branch=None, timeout=30, max_pack_bytes=10**9)
    return history_repo, clone


def _update(clone: Path, limit: int = 10**9) -> str:
    return gitrepo.fetch_and_fast_forward(clone, branch=None, timeout=30, max_pack_bytes=limit)


def test_the_clone_follows_every_move_of_the_branch(upstream: tuple[Path, Path]) -> None:
    """F09: forward, back to an ancestor, and to a diverged commit."""
    remote, clone = upstream
    old = git(remote, "rev-parse", "HEAD").strip()
    (remote / "c.py").write_text("c = 'removed later'\n")
    commit_all(remote, "to be removed", "2025-08-04T10:00:00Z")
    assert _update(clone) == git(remote, "rev-parse", "HEAD").strip()
    assert "removed later" in (clone / "c.py").read_text()
    git(remote, "reset", "-q", "--hard", old)
    assert _update(clone) == old
    assert gitrepo.head_commit(clone) == old
    assert (clone / "c.py").read_text() == "c = 0\n"
    git(remote, "commit", "-q", "--amend", "-m", "rewritten", date="2025-08-05T10:00:00Z")
    assert _update(clone) == git(remote, "rev-parse", "HEAD").strip() != old


def test_an_update_over_the_size_limit_is_undone(upstream: tuple[Path, Path]) -> None:
    """F04: the limit covers refreshes, and what was downloaded does not stay."""
    remote, clone = upstream
    head = gitrepo.head_commit(clone)
    limit = gitrepo._dir_size(clone / ".git") + 200_000
    (remote / "big.bin").write_bytes(os.urandom(2_000_000))
    commit_all(remote, "big", "2025-08-04T10:00:00Z")
    for _ in range(2):
        with pytest.raises(GitSizeLimitError, match="clone limit"):
            _update(clone, limit)
        assert gitrepo._dir_size(clone / ".git") < limit
        assert gitrepo.head_commit(clone) == head
        assert not (clone / "big.bin").exists()
        assert gitrepo.probe(clone).is_git
        git(clone, "fsck", "--connectivity-only")
    assert _update(clone) == git(remote, "rev-parse", "HEAD").strip()
    assert (clone / "big.bin").stat().st_size == 2_000_000


def test_an_interrupted_update_is_repaired(upstream: tuple[Path, Path]) -> None:
    """A killed update leaves git's lock file and perhaps half-written files behind."""
    _, clone = upstream
    (clone / ".git" / "index.lock").write_text("")
    (clone / "a.py").write_text("half written")
    _update(clone)
    assert (clone / "a.py").read_text() == "a = 9\n" * 40
