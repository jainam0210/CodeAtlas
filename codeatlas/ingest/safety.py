"""Path safety (SPEC §5.3): every path stays under the repository root and symlinks are
never followed.

Repository text, including file names, is untrusted. Any repo-relative path that comes
from a client, from ``git ls-files`` or from a directory walk passes through
:func:`validate_relpath`, and files are only opened through :class:`RootReader`.

A :class:`RootReader` holds a descriptor of the root directory and opens every further path
component relative to its parent's descriptor with ``O_NOFOLLOW``. Checks and reads
therefore apply to the same files: replacing a directory by a symlink at any moment makes
the read fail, it cannot redirect it.
"""

from __future__ import annotations

import errno
import os
import re
import stat
from pathlib import Path, PurePosixPath
from types import TracebackType
from typing import Self

type RootId = tuple[int, int]  # (st_dev, st_ino)

# O_PATH (Linux): passing through a directory needs search permission only, as usual.
_DIR_FLAGS = getattr(os, "O_PATH", os.O_RDONLY) | os.O_DIRECTORY | os.O_NOFOLLOW | os.O_CLOEXEC
# O_NONBLOCK: opening a FIFO must not wait for a writer before its type can be checked.
_FILE_FLAGS = os.O_RDONLY | os.O_NOFOLLOW | os.O_NONBLOCK | os.O_CLOEXEC
_SURROGATES = re.compile("[\ud800-\udfff]")


class UnsafePathError(ValueError):
    """The path is absolute, escapes the root, contains NUL, or crosses a symlink."""


class NotRegularFileError(UnsafePathError):
    """A directory, FIFO, socket or device where a file was expected."""


class RootChangedError(OSError):
    """The repository directory is not the one that was approved at import."""


def validate_relpath(rel: str) -> str:
    """Return ``rel`` as a normalized repo-relative POSIX path or raise.

    Rejects: empty paths, NUL bytes, absolute paths (POSIX or Windows drive/UNC),
    backslashes, any ``..`` component, and names that are not valid Unicode (they cannot be
    stored or sent as text). ``.`` components are dropped.
    """
    if not rel or "\x00" in rel:
        raise UnsafePathError("path is empty or contains NUL")
    try:
        rel.encode("utf-8")
    except UnicodeEncodeError as exc:
        raise UnsafePathError("the file name is not valid UTF-8") from exc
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


def printable(text: str) -> str:
    """``text`` with lone surrogates replaced (undecodable file name bytes, escapes such as
    ``"\\ud800"`` in JSON), so that it can be stored in SQLite and sent as JSON."""
    return _SURROGATES.sub("\ufffd", text)


def _open_component(name: str, flags: int, dir_fd: int | None) -> int:
    try:
        return os.open(name, flags, dir_fd=dir_fd)
    except OSError as exc:
        if exc.errno in (errno.ELOOP, errno.ENOTDIR, errno.EMLINK):
            try:
                st = os.stat(name, dir_fd=dir_fd, follow_symlinks=False)
            except OSError:
                raise exc from None
            if stat.S_ISLNK(st.st_mode):
                raise UnsafePathError("symlinks are not followed") from exc
        if exc.errno == errno.ENXIO:  # a socket
            raise NotRegularFileError("not a regular file") from exc
        raise


def _open_root(root: Path) -> int:
    """Open an absolute directory path in which no component is a symlink."""
    if not root.is_absolute():
        raise ValueError("the repository root must be absolute")
    fd = os.open("/", _DIR_FLAGS)
    try:
        for part in root.parts[1:]:
            parent, fd = fd, _open_component(part, _DIR_FLAGS, fd)
            os.close(parent)
    except UnsafePathError as exc:
        os.close(fd)
        raise RootChangedError(
            "The repository directory, or a directory above it, has been replaced by a "
            "symbolic link since it was imported. To index the new location, import it as a "
            "new repository."
        ) from exc
    except BaseException:
        os.close(fd)
        raise
    return fd


class RootReader:
    """Read-only access to the files below one pinned repository directory.

    ``root`` must be the resolved path stored at import. ``expected`` (from :attr:`id` of
    another reader) makes sure that this is still the same directory.
    """

    def __init__(self, root: Path, expected: RootId | None = None) -> None:
        self.root = root
        self._fd = _open_root(root)
        st = os.fstat(self._fd)
        self.id: RootId = (st.st_dev, st.st_ino)
        if expected is not None and self.id != expected:
            self.close()
            raise RootChangedError("The repository directory was replaced while it was read.")

    def close(self) -> None:
        if self._fd >= 0:
            os.close(self._fd)
            self._fd = -1

    def __enter__(self) -> Self:
        return self

    def __exit__(
        self,
        kind: type[BaseException] | None,
        exc: BaseException | None,
        tb: TracebackType | None,
    ) -> None:
        self.close()

    def verify(self) -> None:
        """Raise :class:`RootChangedError` if the path no longer leads to this directory."""
        with RootReader(self.root, self.id):
            pass

    def _parent(self, rel: str) -> tuple[int, str]:
        """A new descriptor for the directory holding ``rel``, and the last component."""
        *directories, name = validate_relpath(rel).split("/")
        fd = os.dup(self._fd)
        try:
            for part in directories:
                parent, fd = fd, _open_component(part, _DIR_FLAGS, fd)
                os.close(parent)
        except BaseException:
            os.close(fd)
            raise
        return fd, name

    def lstat(self, rel: str) -> os.stat_result:
        fd, name = self._parent(rel)
        try:
            return os.stat(name, dir_fd=fd, follow_symlinks=False)
        finally:
            os.close(fd)

    def readlink(self, rel: str) -> str:
        fd, name = self._parent(rel)
        try:
            return os.readlink(name, dir_fd=fd)
        finally:
            os.close(fd)

    def open(self, rel: str) -> int:
        """A descriptor of the regular file ``rel``; the caller closes it."""
        directory, name = self._parent(rel)
        try:
            fd = _open_component(name, _FILE_FLAGS, directory)
        finally:
            os.close(directory)
        if not stat.S_ISREG(os.fstat(fd).st_mode):
            os.close(fd)
            raise NotRegularFileError("not a regular file")
        return fd

    def read(self, rel: str, max_bytes: int | None = None) -> bytes:
        """The content of ``rel``, at most its first ``max_bytes`` bytes."""
        fd = self.open(rel)
        with os.fdopen(fd, "rb") as fh:
            return fh.read() if max_bytes is None else fh.read(max_bytes)


def resolve_under_root(root: Path, rel: str) -> Path:
    """The absolute path of an existing file or directory under ``root``. Raises if any
    component is a symlink. Use :class:`RootReader` to read it."""
    clean = validate_relpath(rel)
    with RootReader(root) as reader:
        if stat.S_ISLNK(reader.lstat(clean).st_mode):
            raise UnsafePathError("symlinks are not followed")
    return root / clean


def safe_open_bytes(root: Path, rel: str, *, max_bytes: int | None = None) -> bytes:
    """Read one regular file under ``root`` without following symlinks anywhere."""
    with RootReader(root) as reader:
        return reader.read(rel, max_bytes)
