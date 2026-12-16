"""Git repository operations, all through the sandboxed runner (SPEC §5.2).

Local repositories only ever see read commands (``rev-parse``, ``log``, ``ls-files``).
Clones and fetches write only into CodeAtlas's own ``repos/<id>/src`` directory.
"""

from __future__ import annotations

import logging
import os
import shutil
import time
from dataclasses import dataclass
from pathlib import Path

from codeatlas.gitinfo.runner import GitError, GitSizeLimitError, GitTimeoutError, run_git
from codeatlas.ingest.sources import validate_branch

log = logging.getLogger(__name__)

READ_TIMEOUT_S = 60.0
#: Share of the clone time limit a full clone may use before the blobless clone is tried.
FULL_CLONE_TIME_SHARE = 0.6


@dataclass(frozen=True, slots=True)
class GitStatus:
    is_git: bool
    reason: str | None = None
    head: str | None = None
    branch: str | None = None


def probe(path: Path, *, timeout: float = READ_TIMEOUT_S) -> GitStatus:
    """Is ``path`` the top level of a git work tree with at least one commit?"""
    if not (path / ".git").exists():
        return GitStatus(False, "This directory is not a Git repository (no .git at its root).")
    try:
        top = run_git(["rev-parse", "--show-toplevel"], cwd=path, timeout=timeout)
    except GitError as exc:
        return GitStatus(False, f"Git could not read this repository ({exc}).")
    if Path(top.stdout.decode("utf-8", "replace").strip()).resolve() != path.resolve():
        return GitStatus(False, "The directory is inside a Git repository but not its root.")
    head = run_git(["rev-parse", "--verify", "-q", "HEAD"], cwd=path, timeout=timeout, check=False)
    if head.returncode != 0:
        return GitStatus(False, "The Git repository has no commits yet.")
    branch = (
        run_git(["rev-parse", "--abbrev-ref", "HEAD"], cwd=path, timeout=timeout, check=False)
        .stdout.decode("utf-8", "replace")
        .strip()
    )
    return GitStatus(
        True, None, head.stdout.decode().strip(), None if branch in ("", "HEAD") else branch
    )


def head_commit(path: Path, *, timeout: float = READ_TIMEOUT_S) -> str | None:
    proc = run_git(["rev-parse", "--verify", "-q", "HEAD"], cwd=path, timeout=timeout, check=False)
    return proc.stdout.decode().strip() or None if proc.returncode == 0 else None


def ls_files(path: Path, *, timeout: float = READ_TIMEOUT_S) -> list[str]:
    """Tracked plus untracked-but-not-ignored files (``ls-files -co --exclude-standard``).

    ``-z`` keeps unusual file names intact; the caller validates every path.
    """
    proc = run_git(["ls-files", "-z", "-c", "-o", "--exclude-standard"], cwd=path, timeout=timeout)
    names = proc.stdout.decode("utf-8", "surrogateescape").split("\0")
    return sorted({n for n in names if n})


def is_ancestor(path: Path, older: str, newer: str, *, timeout: float = READ_TIMEOUT_S) -> bool:
    proc = run_git(
        ["merge-base", "--is-ancestor", older, newer], cwd=path, timeout=timeout, check=False
    )
    return proc.returncode == 0


def commit_exists(path: Path, sha: str, *, timeout: float = READ_TIMEOUT_S) -> bool:
    proc = run_git(["cat-file", "-e", f"{sha}^{{commit}}"], cwd=path, timeout=timeout, check=False)
    return proc.returncode == 0


def pack_size_bytes(path: Path, *, timeout: float = READ_TIMEOUT_S) -> int:
    """``size-pack`` from ``git count-objects -v`` (reported in KiB), in bytes."""
    proc = run_git(["count-objects", "-v"], cwd=path, timeout=timeout)
    total = 0
    for line in proc.stdout.decode().splitlines():
        key, _, value = line.partition(":")
        if key.strip() in ("size-pack", "size"):
            total += int(value.strip() or 0)
    return total * 1024


def _dir_size(path: Path) -> int:
    """Bytes of regular files under ``path``; files may vanish while git is writing."""
    total = 0
    for dirpath, _, names in os.walk(path):
        for name in names:
            try:
                total += os.lstat(os.path.join(dirpath, name)).st_size  # noqa: PTH118 - hot loop
            except OSError:
                continue
    return total


def _size_error(size: int, limit: int) -> GitSizeLimitError:
    mib = 1024 * 1024
    return GitSizeLimitError(
        f"repository is larger than the clone limit ({size // mib} MB > {limit // mib} MB)"
    )


def _clone_once(
    url: str, dest: Path, *, branch: str | None, timeout: float, max_pack_bytes: int, blobless: bool
) -> None:
    args = ["clone", "--no-recurse-submodules", "--single-branch"]
    if blobless:
        args.insert(1, "--filter=blob:none")
    if branch:
        args += ["--branch", validate_branch(branch)]
    args += ["--", url, str(dest)]

    def watch() -> None:
        size = _dir_size(dest / ".git")
        if size > max_pack_bytes:
            raise _size_error(size, max_pack_bytes)

    try:
        run_git(args, cwd=dest.parent, timeout=timeout, clone=True, watch=watch)
        size = pack_size_bytes(dest)
        if size > max_pack_bytes:
            raise _size_error(size, max_pack_bytes)
    except BaseException:
        shutil.rmtree(dest, ignore_errors=True)
        raise


def clone(url: str, dest: Path, *, branch: str | None, timeout: float, max_pack_bytes: int) -> None:
    """Single-branch clone without submodules (SPEC §5.2).

    ``url`` must already be validated (https, allowlisted host). The clone is complete when
    it fits: history analysis needs every old file version to count changed lines, and
    fetching those one by one from a blobless clone takes minutes. A repository whose full
    history exceeds ``max_pack_bytes`` or its share of ``timeout`` gets the blobless clone
    instead, whose history is read without line counts. ``timeout`` covers both attempts and
    the size limit is enforced during the download. On failure the destination is removed.
    """
    if dest.exists():
        raise GitError("clone destination already exists")
    dest.parent.mkdir(parents=True, exist_ok=True)
    deadline = time.monotonic() + timeout
    try:
        _clone_once(
            url,
            dest,
            branch=branch,
            timeout=timeout * FULL_CLONE_TIME_SHARE,
            max_pack_bytes=max_pack_bytes,
            blobless=False,
        )
        return
    except (GitSizeLimitError, GitTimeoutError) as exc:
        log.info("full clone abandoned (%s); trying a blobless clone", exc)
    _clone_once(
        url,
        dest,
        branch=branch,
        timeout=max(1.0, deadline - time.monotonic()),
        max_pack_bytes=max_pack_bytes,
        blobless=True,
    )


def default_branch(path: Path, *, timeout: float = READ_TIMEOUT_S) -> str | None:
    """The remote's default branch as recorded by the clone (``origin/HEAD``), else the
    current branch."""
    proc = run_git(
        ["rev-parse", "--abbrev-ref", "origin/HEAD"], cwd=path, timeout=timeout, check=False
    )
    ref = proc.stdout.decode().strip()
    if proc.returncode == 0 and ref.startswith("origin/"):
        return ref[len("origin/") :]
    current = (
        run_git(["rev-parse", "--abbrev-ref", "HEAD"], cwd=path, timeout=timeout, check=False)
        .stdout.decode()
        .strip()
    )
    return current if current and current != "HEAD" else None


def _object_files(path: Path) -> set[Path]:
    root = path / ".git" / "objects"
    return {Path(d) / name for d, _, names in os.walk(root) for name in names}


def fetch_and_fast_forward(
    path: Path, *, branch: str | None, timeout: float, max_pack_bytes: int
) -> str:
    """Refresh a CodeAtlas-owned clone: fetch, then fast-forward (SPEC §9.1).

    The private clone always ends on the fetched commit: it never holds user changes, so it
    is reset when upstream history was rewritten or moved back. The clone size limit covers
    the whole clone, as for the first import. An update over the limit is removed again and
    the checkout stays as it was. Returns the new HEAD.
    """
    git_dir = path / ".git"
    ref = branch or default_branch(path, timeout=timeout) or "HEAD"
    # Only a killed update leaves this lock (one job runs at a time); the files may be mixed.
    interrupted = (git_dir / "index.lock").exists()
    (git_dir / "index.lock").unlink(missing_ok=True)
    before = _object_files(path)

    def watch() -> None:
        size = _dir_size(git_dir)
        if size > max_pack_bytes:
            raise _size_error(size, max_pack_bytes)

    try:
        # --refmap= moves no branch and --no-auto-gc repacks nothing, so that the new object
        # files can be removed again.
        run_git(
            ["fetch", "--no-tags", "--no-auto-gc", "--refmap=", "origin", ref],
            cwd=path,
            timeout=timeout,
            clone=True,
            watch=watch,
        )
        size = pack_size_bytes(path)
        if size > max_pack_bytes:
            raise _size_error(size, max_pack_bytes)
    except GitSizeLimitError:
        (git_dir / "FETCH_HEAD").unlink(missing_ok=True)
        for added in _object_files(path) - before:
            added.unlink(missing_ok=True)
        raise
    fetched = (
        run_git(["rev-parse", "--verify", "FETCH_HEAD^{commit}"], cwd=path, timeout=timeout)
        .stdout.decode()
        .strip()
    )
    # A blobless clone downloads the new file versions here, so the limit applies again.
    merged = run_git(
        ["merge", "--ff-only", "--no-edit", fetched],
        cwd=path,
        timeout=timeout,
        clone=True,
        check=False,
        watch=watch,
    )
    # "Already up to date" also succeeds when the branch moved back to an older commit.
    if interrupted or merged.returncode != 0 or head_commit(path, timeout=timeout) != fetched:
        run_git(["reset", "--hard", fetched], cwd=path, timeout=timeout, clone=True, watch=watch)
    head = head_commit(path, timeout=timeout)
    if head != fetched:  # pragma: no cover - reset succeeded, so HEAD is the fetched commit
        raise GitError("the clone could not be moved to the fetched commit")
    return fetched
