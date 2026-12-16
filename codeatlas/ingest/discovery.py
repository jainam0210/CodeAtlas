"""File discovery (SPEC §5.3).

* Git repositories: ``git ls-files -co --exclude-standard`` (tracked plus untracked,
  minus ignored). Other directories: ``os.walk(followlinks=False)`` with ``.gitignore``
  rules applied through ``pathspec`` (gitwildmatch). As in git, the last matching rule of
  the deepest ``.gitignore`` decides, and nothing inside an ignored directory comes back.
* Built-in excludes, binary/minified/generated detection, lockfiles as metadata only.
* Limits: per-file size, file count and total text. Files over a limit are recorded as
  ``skipped`` with the reason; discovery never fails because of a limit. Their content is
  not read beyond the head that classification needs, so they have no hash (``sha256`` is
  empty) and changes to them are recognized by size.
* Everything is read through one :class:`~codeatlas.ingest.safety.RootReader`.
* Symlinks are never followed; they are reported as metadata only.
"""

from __future__ import annotations

import hashlib
import os
import stat
from collections.abc import Iterable, Iterator
from dataclasses import dataclass, field
from pathlib import Path
from typing import IO

import pathspec

from codeatlas.ingest import classify
from codeatlas.ingest.languages import TierName, detect_language
from codeatlas.ingest.safety import (
    NotRegularFileError,
    RootReader,
    UnsafePathError,
    printable,
    validate_relpath,
)

HEAD_BYTES = 8192
#: ``.gitignore`` files are repository content too: rules past these limits are not read.
MAX_IGNORE_BYTES = 256 * 1024
MAX_IGNORE_RULES = 5_000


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
    #: Paths rejected as unsafe (e.g. traversal attempts from a crafted index, names that
    #: are not valid UTF-8), in printable form.
    rejected: list[str] = field(default_factory=list)
    used_git: bool = False

    def by_path(self) -> dict[str, DiscoveredFile]:
        return {f.path: f for f in self.files}


def _ignore_rules(reader: RootReader, rel: str) -> pathspec.GitIgnoreSpec | None:
    try:
        data = reader.read(rel, MAX_IGNORE_BYTES + 1)
    except (OSError, UnsafePathError):
        return None  # absent, unreadable or a symlink
    lines = data[:MAX_IGNORE_BYTES].decode("utf-8", "replace").splitlines()
    if len(data) > MAX_IGNORE_BYTES and lines:
        lines.pop()  # cut in the middle
    try:
        return pathspec.GitIgnoreSpec.from_lines(lines[:MAX_IGNORE_RULES])
    except ValueError:
        return None


def _walk(reader: RootReader) -> Iterator[tuple[str, bool]]:
    """Yield ``(relpath, is_symlink)`` for every non-directory entry, honouring nested
    ``.gitignore`` files and the built-in directory excludes. Never follows symlinks."""
    root = reader.root
    specs: dict[str, pathspec.GitIgnoreSpec] = {}  # by directory: the current one's ancestry
    for dirpath, dirnames, filenames in os.walk(root, followlinks=False):
        rel_dir = os.path.relpath(dirpath, root)
        rel_dir = "" if rel_dir == "." else rel_dir.replace(os.sep, "/")
        specs = {d: s for d, s in specs.items() if not d or f"{rel_dir}/".startswith(f"{d}/")}
        if ".gitignore" in filenames:
            rules = _ignore_rules(reader, f"{rel_dir}/.gitignore" if rel_dir else ".gitignore")
            if rules is not None:
                specs[rel_dir] = rules
        deepest_first = sorted(specs.items(), key=lambda item: -len(item[0]))

        def ignored(
            rel: str,
            is_dir: bool,
            rules: list[tuple[str, pathspec.GitIgnoreSpec]] = deepest_first,
        ) -> bool:
            for base, spec in rules:
                sub = rel[len(base) + 1 :] if base else rel
                verdict = spec.check_file(sub + "/" if is_dir else sub).include
                if verdict is not None:
                    return verdict
            return False

        keep: list[str] = []
        for d in sorted(dirnames):
            rel = f"{rel_dir}/{d}" if rel_dir else d
            if (Path(dirpath) / d).is_symlink():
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


def _git_candidates(reader: RootReader, listed: Iterable[str]) -> Iterator[tuple[str, bool]]:
    for rel in listed:
        try:
            clean = validate_relpath(rel)
            if any(classify.is_excluded_dir(p) for p in clean.split("/")[:-1]):
                continue
            st = reader.lstat(clean)
        except UnsafePathError:
            yield rel, False  # discover() rejects it
            continue
        except OSError:
            continue  # tracked but deleted in the work tree
        if stat.S_ISDIR(st.st_mode):
            continue  # e.g. a submodule gitlink; submodules are never recursed
        yield rel, stat.S_ISLNK(st.st_mode)


def count_loc(data: bytes) -> int:
    """Non-blank lines."""
    return sum(1 for line in data.splitlines() if line.strip())


def discover(root: Path, limits: Limits, *, git_files: list[str] | None = None) -> DiscoveryResult:
    """Discover the files of the repository at ``root`` (a realpath-resolved directory).

    ``git_files`` is the output of ``git ls-files -co --exclude-standard`` for git
    repositories; ``None`` walks the directory with ``.gitignore`` rules instead.
    """
    with RootReader(root) as reader:
        return discover_with(reader, limits, git_files=git_files)


def discover_with(
    reader: RootReader, limits: Limits, *, git_files: list[str] | None = None
) -> DiscoveryResult:
    """:func:`discover` through an already pinned root."""
    result = DiscoveryResult(used_git=git_files is not None)
    candidates = _git_candidates(reader, git_files) if git_files is not None else _walk(reader)
    indexed = 0
    total_text = 0
    seen: set[str] = set()
    for raw_rel, is_link in candidates:
        try:
            rel = validate_relpath(raw_rel)
            if rel in seen:
                continue
            seen.add(rel)
            if is_link:
                result.symlinks.append(SymlinkEntry(rel, _link_target(reader, rel)))
                continue
            fd = reader.open(rel)
        except NotRegularFileError:
            continue  # sockets, FIFOs and devices: nothing to list
        except UnsafePathError:
            result.rejected.append(printable(raw_rel))
            continue
        except FileNotFoundError:
            continue  # removed since it was listed
        except OSError as exc:
            reason = f"unreadable: {exc.strerror or type(exc).__name__}"
            result.files.append(DiscoveredFile(rel, 0, "", None, "basic", skip_reason=reason))
            continue
        with os.fdopen(fd, "rb") as fh:
            try:
                entry = _examine(fh, rel, limits, indexed, total_text)
            except OSError as exc:
                reason = f"unreadable: {exc.strerror or type(exc).__name__}"
                entry = DiscoveredFile(rel, 0, "", None, "basic", skip_reason=reason)
        result.files.append(entry)
        if entry.skip_reason is None:
            indexed += 1
            total_text += entry.size
    result.files.sort(key=lambda f: f.path)
    result.symlinks.sort(key=lambda s: s.path)
    return result


def _link_target(reader: RootReader, rel: str) -> str:
    try:
        return printable(reader.readlink(rel))
    except OSError:
        return ""


def _examine(
    fh: IO[bytes], rel: str, limits: Limits, indexed: int, total_text: int
) -> DiscoveredFile:
    """Classify one open file. At most its head, or ``max_file_size_bytes`` + 1 bytes when it
    may be indexed, are read."""
    size = os.fstat(fh.fileno()).st_size
    head = fh.read(HEAD_BYTES)
    spec = detect_language(rel, head)
    entry = DiscoveredFile(
        path=rel,
        size=size,
        sha256="",
        language=spec.name if spec else None,
        tier=spec.tier if spec else "basic",
        is_test=classify.is_test(rel),
        is_config=classify.is_config(rel),
        is_secret_like=classify.is_secret_like(rel),
    )
    too_large = f"larger than the {limits.max_file_size_bytes // 1024} KB file size limit"
    if classify.is_binary(head):
        entry.skip_reason = "binary file"
        entry.tier = "basic"
        return entry
    if classify.is_lockfile(rel):
        entry.metadata_only = True
        entry.skip_reason = "lockfile: recorded as config metadata only"
    elif size > limits.max_file_size_bytes:
        entry.skip_reason = too_large
    elif classify.has_generated_marker(head):
        entry.is_generated = True
        entry.skip_reason = "generated file (marker in header)"
    elif indexed >= limits.max_files:
        entry.skip_reason = f"file count limit ({limits.max_files}) reached"
    elif total_text + size > limits.max_total_text_bytes:
        entry.skip_reason = (
            f"total text limit ({limits.max_total_text_bytes // (1024 * 1024)} MB) reached"
        )
    if entry.skip_reason is not None:
        return entry
    data = head + fh.read(max(0, limits.max_file_size_bytes + 1 - len(head)))
    if len(data) > limits.max_file_size_bytes:  # it grew after its size was read
        entry.size = len(data)
        entry.skip_reason = too_large
        return entry
    entry.size = len(data)
    entry.sha256 = hashlib.sha256(data).hexdigest()
    if classify.is_minified(rel, data):
        entry.is_generated = True
        entry.skip_reason = "minified file"
        return entry
    entry.loc = count_loc(data)
    return entry
