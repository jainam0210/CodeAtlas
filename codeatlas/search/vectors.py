"""In-memory vector index per repository and model (SPEC §10.3).

Vectors are loaded lazily from ``embeddings`` into one normalized float32 matrix, cached
per ``(index db, model, revision)``. The revision combines ``index_revision`` (chunks
changed) and ``embedding_revision`` (an embed phase finished), so a stale matrix is never
served. Matrices above :data:`MMAP_BYTES` are written once to an ``.npy`` file next to the
index and memory-mapped. Queries are exact cosine top-k.
"""

from __future__ import annotations

import hashlib
import sqlite3
import threading
from dataclasses import dataclass
from pathlib import Path

import numpy as np
import numpy.typing as npt

from codeatlas.search.embeddings import Matrix, Vector, from_blob, normalize
from codeatlas.store.index_store import get_meta, open_index

MMAP_BYTES = 256 * 1024 * 1024


@dataclass(frozen=True, slots=True)
class VectorIndex:
    model: str
    revision: str
    chunk_ids: npt.NDArray[np.int64]
    matrix: Matrix  # (n, dim), rows normalized

    def __len__(self) -> int:
        return int(self.chunk_ids.shape[0])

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


def _cache_file(db_path: Path, model: str, revision: str) -> Path:
    digest = hashlib.sha256(model.encode()).hexdigest()[:12]
    return db_path.parent / f"vectors-{digest}-r{revision}.npy"


def _revision(conn: sqlite3.Connection) -> str:
    parts = (get_meta(conn, key) or "0" for key in ("index_revision", "embedding_revision"))
    return ".".join(parts)


def load_vectors(db_path: Path, model: str) -> VectorIndex:
    conn = open_index(db_path, read_only=True)
    try:
        revision = _revision(conn)
        rows = conn.execute(
            """
            SELECT c.id, e.vector
            FROM chunks c
            JOIN embeddings e ON e.content_hash = c.content_hash AND e.model = ?
            JOIN files f ON f.id = c.file_id
            WHERE f.is_secret_like = 0
            ORDER BY c.id
            """,
            (model,),
        ).fetchall()
    finally:
        conn.close()
    ids = np.array([r[0] for r in rows], dtype=np.int64)
    if not rows:
        return VectorIndex(model, revision, ids, np.zeros((0, 0), dtype=np.float32))
    matrix = normalize(np.vstack([from_blob(r[1]) for r in rows]))
    if matrix.nbytes > MMAP_BYTES:
        path = _cache_file(db_path, model, revision)
        for old in db_path.parent.glob(f"{path.name.rsplit('-r', 1)[0]}-r*.npy"):
            if old != path:
                old.unlink(missing_ok=True)
        if not path.exists():
            np.save(path, matrix)
        matrix = np.load(path, mmap_mode="r")
    return VectorIndex(model, revision, ids, matrix)


class VectorCache:
    def __init__(self) -> None:
        self._lock = threading.Lock()
        self._items: dict[tuple[str, str], VectorIndex] = {}

    def get(self, db_path: Path, model: str) -> VectorIndex:
        conn = open_index(db_path, read_only=True)
        try:
            revision = _revision(conn)
        finally:
            conn.close()
        key = (str(db_path), model)
        with self._lock:
            cached = self._items.get(key)
            if cached is not None and cached.revision == revision:
                return cached
        index = load_vectors(db_path, model)
        with self._lock:
            self._items[key] = index
        return index

    def invalidate(self, db_path: Path) -> None:
        with self._lock:
            for key in [k for k in self._items if k[0] == str(db_path)]:
                del self._items[key]


VECTORS = VectorCache()
