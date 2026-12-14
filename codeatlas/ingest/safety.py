"""Path safety (SPEC §5.3): every path stays under the repository root and symlinks are
never followed.

Repository text, including file names, is untrusted. Any repo-relative path that comes
from a client, from ``git ls-files`` or from a directory walk passes through
:func:`validate_relpath` before it is joined onto the root, and file content is only read
through :func:`safe_open_bytes`, which refuses symlinks anywhere on the path.
"""

from __future__ import annotations

import os
import stat
from pathlib import Path, PurePosixPath


class UnsafePathError(ValueError):
    """The path is absolute, escapes the root, contains NUL, or crosses a symlink."""


def validate_relpath(rel: str) -> str:
    """Return ``rel`` as a normalized repo-relative POSIX path or raise.

    Rejects: empty paths, NUL bytes, absolute paths (POSIX or Windows drive/UNC),
    backslashes, and any ``..`` component. ``.`` components are dropped.
    """
    if not rel or "\x00" in rel:
        raise UnsafePathError("path is empty or contains NUL")
    if "\\" in rel:
        raise UnsafePathError("backslashes are not allowed in repository paths")
    if rel.startswith("/") or (len(rel) > 1 and rel[1] == ":"):
        raise UnsafePathError("absolute paths are not allowed")
    parts = [p for p in PurePosixPath(rel).parts if p not in ("", ".")]
    if not parts:
        raise UnsafePathError("path is empty")
    if any(p == ".." for p in parts):
        raise UnsafePathError("'..' is not allowed in repository paths")
    return "/".join(parts)


def resolve_under_root(root: Path, rel: str) -> Path:
    """Join a validated relative path onto ``root`` (already ``realpath``-resolved) and
    verify that no component is a symlink and the result stays under the root."""
    clean = validate_relpath(rel)
    current = root
    for part in clean.split("/"):
        current = current / part
        try:
            st = os.lstat(current)
        except FileNotFoundError as exc:
            raise FileNotFoundError(clean) from exc
        if stat.S_ISLNK(st.st_mode):
            raise UnsafePathError("symlinks are not followed")
    real = Path(os.path.realpath(current))
    if real != root and root not in real.parents:
        raise UnsafePathError("path resolves outside the repository")
    return current


def safe_open_bytes(root: Path, rel: str, *, max_bytes: int | None = None) -> bytes:
    """Read a regular file under ``root`` without following symlinks.

    ``O_NOFOLLOW`` closes the race between the ``lstat`` checks and the open for the final
    component (where the platform supports it).
    """
    path = resolve_under_root(root, rel)
    flags = os.O_RDONLY | getattr(os, "O_NOFOLLOW", 0) | getattr(os, "O_BINARY", 0)
    fd = os.open(path, flags)
    try:
        st = os.fstat(fd)
        if not stat.S_ISREG(st.st_mode):
            raise UnsafePathError("not a regular file")
        with os.fdopen(fd, "rb", closefd=False) as fh:
            return fh.read() if max_bytes is None else fh.read(max_bytes)
    finally:
        os.close(fd)
