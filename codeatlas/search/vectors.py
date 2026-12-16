"""In-memory vector index per repository and model (SPEC §10.3).

Vectors are loaded lazily from ``embeddings`` into one normalized float32 matrix, cached
per ``(index db, model, revision)``. The revision combines the index version (its random
generation and ``index_revision``: chunks changed) with ``embedding_revision`` (an embed
phase ended), so a stale matrix is never served, not even after a repository was deleted and
imported again. Rows are read in batches. Matrices above :data:`MMAP_BYTES` are written
straight to an ``.npy`` file next to the index and memory-mapped, so they are never complete
in memory. Queries are exact cosine top-k.
"""

from __future__ import annotations

import hashlib
import os
import sqlite3
import tempfile
import threading
import time
from collections import OrderedDict
from contextlib import suppress
from dataclasses import dataclass
from pathlib import Path

import numpy as np
import numpy.typing as npt

from codeatlas.search.embeddings import Matrix, Vector, from_blob, normalize
from codeatlas.store.index_store import get_meta, index_version, open_index

MMAP_BYTES = 256 * 1024 * 1024
#: Memory of all cached matrices together, not counting memory-mapped ones (the kernel can
#: drop their pages), and how many are cached at all.
CACHE_BYTES = 512 * 1024 * 1024
CACHE_ENTRIES = 16
BATCH = 1024


@dataclass(frozen=True, slots=True)
class VectorIndex:
    model: str
    revision: str
    chunk_ids: npt.NDArray[np.int64]
    matrix: Matrix  # (n, dim), rows normalized

    def __len__(self) -> int:
        return int(self.chunk_ids.shape[0])

    @property
    def memory_bytes(self) -> int:
        mapped = isinstance(self.matrix, np.memmap)
        return int(self.chunk_ids.nbytes + (0 if mapped else self.matrix.nbytes))

    def top_k(
        self, query: Vector, k: int, allowed: set[int] | None = None
    ) -> list[tuple[int, float]]:
        """``(chunk_id, cosine)`` best first. ``allowed`` restricts to those chunk ids."""
        if len(self) == 0 or k <= 0:
            return []
        q = query.astype(np.float32)
        norm = float(np.linalg.norm(q))
        if norm == 0.0 or q.shape[0] != self.matrix.shape[1]:
            return []
        scores = self.matrix @ (q / norm)
        if allowed is not None:
            mask = np.isin(self.chunk_ids, np.fromiter(allowed, dtype=np.int64))
            scores = np.where(mask, scores, -np.inf)
        k = min(k, len(self))
        idx = np.argpartition(-scores, k - 1)[:k]
        idx = idx[np.argsort(-scores[idx], kind="stable")]
        return [
            (int(self.chunk_ids[i]), round(float(scores[i]), 6))
            for i in idx
            if np.isfinite(scores[i])
        ]


def _revision(conn: sqlite3.Connection) -> str:
    return f"{index_version(conn)}.{get_meta(conn, 'embedding_revision') or '0'}"


def _file_prefix(model: str) -> str:
    return f"vectors-{hashlib.sha256(model.encode()).hexdigest()[:12]}-r"


_FROM = """
    FROM chunks c
    JOIN embeddings e ON e.content_hash = c.content_hash AND e.model = ?
    JOIN files f ON f.id = c.file_id
    WHERE f.is_secret_like = 0
"""


def _fill(conn: sqlite3.Connection, model: str, out: Matrix) -> None:
    """Write the normalized vectors into ``out``, :data:`BATCH` rows at a time."""
    rows = conn.execute(
        f"SELECT e.vector {_FROM} AND e.dim = ? ORDER BY c.id", (model, out.shape[1])
    )
    at = 0
    while batch := rows.fetchmany(BATCH):
        out[at : at + len(batch)] = normalize(np.vstack([from_blob(r[0]) for r in batch]))
        at += len(batch)


def _mapped(conn: sqlite3.Connection, path: Path, model: str, shape: tuple[int, int]) -> Matrix:
    """The matrix in the file ``path``, written first if it does not exist.

    It is built in a temporary file and renamed, so ``path`` is complete whenever it exists,
    also for other processes."""
    if not path.exists():
        fd, name = tempfile.mkstemp(prefix=f"{path.name}.", suffix=".tmp", dir=path.parent)
        os.close(fd)
        temporary = Path(name)
        try:
            out = np.lib.format.open_memmap(temporary, mode="w+", dtype=np.float32, shape=shape)
            _fill(conn, model, out)
            out.flush()
            del out
            temporary.replace(path)
        finally:
            temporary.unlink(missing_ok=True)
    matrix: Matrix = np.load(path, mmap_mode="r")
    return matrix


def _remove_old_files(directory: Path, model: str, keep: Path | None) -> None:
    """Files of earlier revisions, and temporary files of processes that died. A matrix that
    is still mapped stays readable after its file is removed."""
    for old in directory.glob(f"{_file_prefix(model)}*"):
        with suppress(OSError):
            stale = old.suffix == ".npy" or time.time() - old.stat().st_mtime > 3600
            if old != keep and stale:
                old.unlink()


def load_vectors(db_path: Path, model: str) -> VectorIndex:
    conn = open_index(db_path, read_only=True)
    try:
        conn.execute("BEGIN")  # one snapshot: revision, ids and vectors agree
        revision = _revision(conn)
        first = conn.execute(f"SELECT e.dim {_FROM} ORDER BY c.id LIMIT 1", (model,)).fetchone()
        if first is None:
            empty = np.zeros((0, 0), dtype=np.float32)
            return VectorIndex(model, revision, np.zeros(0, dtype=np.int64), empty)
        dim = int(first[0])
        ids = np.fromiter(
            (r[0] for r in conn.execute(f"SELECT c.id {_FROM} AND e.dim = ? ORDER BY c.id", (model, dim))),  # noqa: E501
            dtype=np.int64,
        )  # fmt: skip
        shape = (len(ids), dim)
        path: Path | None = None
        if len(ids) * dim * 4 > MMAP_BYTES:
            path = db_path.parent / f"{_file_prefix(model)}{revision}.npy"
            matrix = _mapped(conn, path, model, shape)
        else:
            matrix = np.empty(shape, dtype=np.float32)
            _fill(conn, model, matrix)
        _remove_old_files(db_path.parent, model, path)
        return VectorIndex(model, revision, ids, matrix)
    finally:
        conn.close()


type _Key = tuple[str, str]  # index database, model


class VectorCache:
    """Least recently used matrices are dropped beyond :data:`CACHE_BYTES` in memory or
    :data:`CACHE_ENTRIES`; the one in use is always kept."""

    def __init__(self) -> None:
        self._lock = threading.Lock()
        self._items: OrderedDict[_Key, VectorIndex] = OrderedDict()  # oldest use first
        self._loading: dict[_Key, threading.Lock] = {}

    def _cached(self, db_path: Path, model: str) -> VectorIndex | None:
        conn = open_index(db_path, read_only=True)
        try:
            revision = _revision(conn)
        finally:
            conn.close()
        key = (str(db_path), model)
        with self._lock:
            cached = self._items.get(key)
            if cached is None or cached.revision != revision:
                return None
            self._items.move_to_end(key)
            return cached

    def get(self, db_path: Path, model: str) -> VectorIndex:
        found = self._cached(db_path, model)
        if found is not None:
            return found
        key = (str(db_path), model)
        with self._lock:
            loading = self._loading.setdefault(key, threading.Lock())
        with loading:  # concurrent misses wait for one load
            found = self._cached(db_path, model)
            if found is not None:
                return found
            with self._lock:
                self._items.pop(key, None)  # free the old matrix before building the new one
            index = load_vectors(db_path, model)
            with self._lock:
                self._items[key] = index
                while len(self._items) > 1 and (
                    len(self._items) > CACHE_ENTRIES
                    or sum(i.memory_bytes for i in self._items.values()) > CACHE_BYTES
                ):
                    self._items.popitem(last=False)
            return index

    def invalidate(self, db_path: Path) -> None:
        with self._lock:
            for key in [k for k in self._items if k[0] == str(db_path)]:
                del self._items[key]


VECTORS = VectorCache()
