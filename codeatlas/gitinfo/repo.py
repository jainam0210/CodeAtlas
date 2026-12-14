"""Git repository operations, all through the sandboxed runner (SPEC §5.2).

Local repositories only ever see read commands (``rev-parse``, ``log``, ``ls-files``).
Clones and fetches write only into CodeAtlas's own ``repos/<id>/src`` directory.
"""

from __future__ import annotations

import shutil
from dataclasses import dataclass
from pathlib import Path

from codeatlas.gitinfo.runner import GitError, run_git
from codeatlas.ingest.sources import redact_credentials, validate_branch

READ_TIMEOUT_S = 60.0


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


def clone(url: str, dest: Path, *, branch: str | None, timeout: float, max_pack_bytes: int) -> None:
    """Partial, single-branch clone without submodules (SPEC §5.2).

    ``url`` must already be validated (https, allowlisted host). On any failure, or if the
    pack exceeds ``max_pack_bytes``, the destination is removed.
    """
    if dest.exists():
        raise GitError("clone destination already exists")
    dest.parent.mkdir(parents=True, exist_ok=True)
    args = ["clone", "--filter=blob:none", "--no-recurse-submodules", "--single-branch"]
    if branch:
        args += ["--branch", validate_branch(branch)]
    args += ["--", url, str(dest)]
    try:
        run_git(args, cwd=dest.parent, timeout=timeout, clone=True)
        size = pack_size_bytes(dest)
        if size > max_pack_bytes:
            raise GitError(
                f"repository is larger than the clone limit "
                f"({size // (1024 * 1024)} MB > {max_pack_bytes // (1024 * 1024)} MB)"
            )
    except BaseException:
        shutil.rmtree(dest, ignore_errors=True)
        raise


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


def fetch_and_fast_forward(path: Path, *, branch: str | None, timeout: float) -> str:
    """Refresh a CodeAtlas-owned clone: fetch, then fast-forward (SPEC §9.1).

    If upstream history was rewritten so a fast-forward is impossible, the private clone
    is reset to the fetched commit (it never holds user changes). Returns the new HEAD.
    """
    ref = branch or default_branch(path, timeout=timeout) or "HEAD"
    run_git(["fetch", "--no-tags", "origin", ref], cwd=path, timeout=timeout, clone=True)
    merged = run_git(
        ["merge", "--ff-only", "--no-edit", "FETCH_HEAD"],
        cwd=path,
        timeout=timeout,
        clone=True,
        check=False,
    )
    if merged.returncode != 0:
        run_git(["reset", "--hard", "FETCH_HEAD"], cwd=path, timeout=timeout, clone=True)
    head = head_commit(path, timeout=timeout)
    if head is None:  # pragma: no cover - a successful fetch always leaves a HEAD
        raise GitError(redact_credentials("fetch left no HEAD commit"))
    return head
