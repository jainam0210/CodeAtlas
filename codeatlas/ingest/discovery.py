"""File discovery (SPEC §5.3).

* Git repositories: ``git ls-files -co --exclude-standard`` (tracked plus untracked,
  minus ignored). Other directories: ``os.walk(followlinks=False)`` with ``.gitignore``
  rules applied through ``pathspec`` (gitwildmatch), nested ``.gitignore`` files included.
* Built-in excludes, binary/minified/generated detection, lockfiles as metadata only.
* Limits: per-file size, file count and total text. Files over a limit are recorded as
  ``skipped`` with the reason; discovery never fails because of a limit.
* Symlinks are never followed; they are reported as metadata only.
"""

from __future__ import annotations

import hashlib
import os
import stat
from collections.abc import Iterable, Iterator
from dataclasses import dataclass, field
from pathlib import Path

import pathspec

from codeatlas.ingest import classify
from codeatlas.ingest.languages import TierName, detect_language
from codeatlas.ingest.safety import UnsafePathError, validate_relpath

HEAD_BYTES = 8192


@dataclass(frozen=True, slots=True)
class Limits:
    max_file_size_bytes: int
    max_files: int
    max_total_text_bytes: int


@dataclass(slots=True)
class DiscoveredFile:
    path: str  # repo-relative POSIX path
    size: int
    sha256: str
    language: str | None
    tier: TierName
    loc: int = 0
    is_test: bool = False
    is_config: bool = False
    is_generated: bool = False
    is_secret_like: bool = False
    #: None = index normally; otherwise the reason the file is ``skipped``.
    skip_reason: str | None = None
    #: Lockfiles: recorded as config metadata, never parsed or chunked.
    metadata_only: bool = False


@dataclass(frozen=True, slots=True)
class SymlinkEntry:
    path: str
    target: str  # link text, untrusted, never resolved


@dataclass(slots=True)
class DiscoveryResult:
    files: list[DiscoveredFile] = field(default_factory=list)
    symlinks: list[SymlinkEntry] = field(default_factory=list)
    #: Paths rejected as unsafe (e.g. traversal attempts from a crafted index).
    rejected: list[str] = field(default_factory=list)
    used_git: bool = False

    def by_path(self) -> dict[str, DiscoveredFile]:
        return {f.path: f for f in self.files}


def _walk(root: Path) -> Iterator[tuple[str, bool]]:
    """Yield ``(relpath, is_symlink)`` for every non-directory entry, honouring nested
    ``.gitignore`` files and the built-in directory excludes. Never follows symlinks."""
    specs: dict[str, pathspec.GitIgnoreSpec] = {}
    for dirpath, dirnames, filenames in os.walk(root, followlinks=False):
        rel_dir = os.path.relpath(dirpath, root)
        rel_dir = "" if rel_dir == "." else rel_dir.replace(os.sep, "/")
        gitignore = Path(dirpath) / ".gitignore"
        if gitignore.is_file() and not gitignore.is_symlink():
            try:
                lines = gitignore.read_text("utf-8", "replace").splitlines()
                specs[rel_dir] = pathspec.GitIgnoreSpec.from_lines(lines)
            except (OSError, ValueError):
                pass

        def ignored(rel: str, is_dir: bool) -> bool:
            for base, spec in specs.items():
                if base and not (rel == base or rel.startswith(base + "/")):
                    continue
                sub = rel[len(base) + 1 :] if base else rel
                if spec.match_file(sub + "/" if is_dir else sub):
                    return True
            return False

        keep: list[str] = []
        for d in sorted(dirnames):
            rel = f"{rel_dir}/{d}" if rel_dir else d
            full = Path(dirpath) / d
            if full.is_symlink():
                if not ignored(rel, False):
                    yield rel, True
                continue
            if classify.is_excluded_dir(d) or ignored(rel, True):
                continue
            keep.append(d)
        dirnames[:] = keep
        for name in sorted(filenames):
            rel = f"{rel_dir}/{name}" if rel_dir else name
            if not ignored(rel, False):
                yield rel, (Path(dirpath) / name).is_symlink()


def _git_candidates(root: Path, listed: Iterable[str]) -> Iterator[tuple[str, bool]]:
    for rel in listed:
        try:
            validate_relpath(rel)
        except UnsafePathError:
            yield rel, False  # never touch the filesystem with it; discover() rejects it
            continue
        parts = rel.split("/")
        if any(classify.is_excluded_dir(p) for p in parts[:-1]):
            continue
        full = root / rel
        try:
            st = os.lstat(full)
        except OSError:
            continue  # tracked but deleted in the work tree
        if stat.S_ISDIR(st.st_mode):
            continue  # e.g. a submodule gitlink; submodules are never recursed
        yield rel, stat.S_ISLNK(st.st_mode)


def _hash_and_head(path: Path, size: int, read_limit: int) -> tuple[str, bytes, bytes | None]:
    """sha256 of the whole file (streamed), its head, and the full content when the file
    is within ``read_limit`` (so callers can count lines without a second read)."""
    digest = hashlib.sha256()
    flags = os.O_RDONLY | getattr(os, "O_NOFOLLOW", 0) | getattr(os, "O_BINARY", 0)
    fd = os.open(path, flags)
    with os.fdopen(fd, "rb") as fh:
        if size <= read_limit:
            data = fh.read()
            digest.update(data)
            return digest.hexdigest(), data[:HEAD_BYTES], data
        head = fh.read(HEAD_BYTES)
        digest.update(head)
        for chunk in iter(lambda: fh.read(1 << 20), b""):
            digest.update(chunk)
        return digest.hexdigest(), head, None


def count_loc(data: bytes) -> int:
    """Non-blank lines."""
    return sum(1 for line in data.splitlines() if line.strip())


def discover(root: Path, limits: Limits, *, git_files: list[str] | None = None) -> DiscoveryResult:
    """Discover the files of the repository at ``root`` (a realpath-resolved directory).

    ``git_files`` is the output of ``git ls-files -co --exclude-standard`` for git
    repositories; ``None`` walks the directory with ``.gitignore`` rules instead.
    """
    result = DiscoveryResult(used_git=git_files is not None)
    candidates = _git_candidates(root, git_files) if git_files is not None else _walk(root)
    indexed = 0
    total_text = 0
    seen: set[str] = set()
    for raw_rel, is_link in candidates:
        try:
            rel = validate_relpath(raw_rel)
        except UnsafePathError:
            result.rejected.append(raw_rel)
            continue
        if rel in seen:
            continue
        seen.add(rel)
        full = root / rel
        if is_link:
            try:
                target = str(full.readlink())
            except OSError:
                target = ""
            result.symlinks.append(SymlinkEntry(rel, target))
            continue
        real = Path(os.path.realpath(full))
        if real.parent != Path(os.path.realpath(full.parent)) or root not in real.parents:
            result.rejected.append(rel)  # a parent directory is a symlink or escapes root
            continue
        try:
            st = os.lstat(full)
        except OSError:
            continue
        if not stat.S_ISREG(st.st_mode):
            continue
        size = st.st_size
        try:
            sha, head, data = _hash_and_head(full, size, limits.max_file_size_bytes)
        except OSError as exc:
            result.files.append(
                DiscoveredFile(rel, size, "", None, "basic", skip_reason=f"unreadable: {exc}")
            )
            continue
        spec = detect_language(rel, head)
        language = spec.name if spec else None
        tier: TierName = spec.tier if spec else "basic"
        entry = DiscoveredFile(
            path=rel,
            size=size,
            sha256=sha,
            language=language,
            tier=tier,
            is_test=classify.is_test(rel),
            is_config=classify.is_config(rel),
            is_secret_like=classify.is_secret_like(rel),
        )
        result.files.append(entry)
        if classify.is_binary(head):
            entry.skip_reason = "binary file"
            entry.tier = "basic"
            continue
        if classify.is_lockfile(rel):
            entry.metadata_only = True
            entry.skip_reason = "lockfile: recorded as config metadata only"
            continue
        if data is None:
            entry.skip_reason = (
                f"larger than the {limits.max_file_size_bytes // 1024} KB file size limit"
            )
            continue
        if classify.has_generated_marker(head):
            entry.is_generated = True
            entry.skip_reason = "generated file (marker in header)"
            continue
        if classify.is_minified(rel, data):
            entry.is_generated = True
            entry.skip_reason = "minified file"
            continue
        if indexed >= limits.max_files:
            entry.skip_reason = f"file count limit ({limits.max_files}) reached"
            continue
        if total_text + size > limits.max_total_text_bytes:
            entry.skip_reason = (
                f"total text limit ({limits.max_total_text_bytes // (1024 * 1024)} MB) reached"
            )
            continue
        indexed += 1
        total_text += size
        entry.loc = count_loc(data)
    result.files.sort(key=lambda f: f.path)
    result.symlinks.sort(key=lambda s: s.path)
    return result
