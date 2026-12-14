"""Chunk embeddings (SPEC §10.2, §10.3).

* The local default is ``fastembed`` (SPEC D3): the configured model, then the fallback
  model when the first cannot be downloaded or loaded. Models are cached under
  ``$CODEATLAS_HOME/models``.
* Embeddings are keyed by ``(content_hash, model)``. ``content_hash`` already covers the
  path, qualified name and text the embedder sees (``indexing/chunking.py``), so unchanged
  code is never re-embedded, and changing the model embeds only the missing pairs.
* Chunks of secret-like files are never embedded, locally or externally (SPEC §10.2).
* ``CODEATLAS_EMBEDDINGS=off`` turns embedding off; semantic modes then say why.
"""

from __future__ import annotations

import logging
import os
import sqlite3
import threading
from collections.abc import Callable, Iterable, Sequence
from pathlib import Path
from typing import Any, Protocol

import numpy as np
import numpy.typing as npt

log = logging.getLogger(__name__)

EMBEDDINGS_ENV = "CODEATLAS_EMBEDDINGS"
#: Characters of chunk text sent to the embedder. Chunks are at most 120 lines; this bounds
#: the attention cost of 8k-token models on unusually long lines.
MAX_EMBED_CHARS = 6000
BATCH_SIZE = 16

type Vector = npt.NDArray[np.float32]
type Matrix = npt.NDArray[np.float32]


class EmbeddingUnavailableError(Exception):
    """No embedder can be used; ``str(exc)`` is a user-readable reason."""


class Embedder(Protocol):
    @property
    def model_id(self) -> str:
        """The id stored in ``embeddings.model``."""
        ...

    @property
    def external(self) -> bool:
        """True when text leaves the machine (requires repository consent)."""
        ...

    def embed_documents(self, texts: Sequence[str]) -> Matrix: ...

    def embed_query(self, text: str) -> Vector: ...


def embeddings_disabled() -> bool:
    return os.environ.get(EMBEDDINGS_ENV, "").strip().lower() in {"off", "0", "false", "no"}


def document_text(path: str, qualified_name: str | None, text: str) -> str:
    """What the embedder sees for a chunk: path and qualified name, then the code."""
    return f"{path}\n{qualified_name or ''}\n{text}"[:MAX_EMBED_CHARS]


def normalize(matrix: Matrix) -> Matrix:
    norms = np.linalg.norm(matrix, axis=1, keepdims=True)
    norms[norms == 0] = 1.0
    out: Matrix = (matrix / norms).astype(np.float32, copy=False)
    return out


def to_blob(vector: Vector) -> bytes:
    return np.asarray(vector, dtype="<f4").tobytes()


def from_blob(blob: bytes) -> Vector:
    out: Vector = np.frombuffer(blob, dtype="<f4").astype(np.float32)
    return out


class FastEmbedEmbedder:
    """A loaded fastembed ``TextEmbedding`` model."""

    external = False

    def __init__(self, model: Any, model_id: str) -> None:
        self._model = model
        self._model_id = model_id
        self._lock = threading.Lock()  # onnxruntime sessions are not re-entrant here

    @property
    def model_id(self) -> str:
        return self._model_id

    def embed_documents(self, texts: Sequence[str]) -> Matrix:
        if not texts:
            return np.zeros((0, 0), dtype=np.float32)
        with self._lock:
            rows = list(self._model.embed(list(texts), batch_size=BATCH_SIZE))
        return normalize(np.vstack(rows).astype(np.float32))

    def embed_query(self, text: str) -> Vector:
        with self._lock:
            rows = list(self._model.query_embed(text))
        out: Vector = normalize(np.vstack(rows).astype(np.float32))[0]
        return out


def _load_fastembed(model_name: str, cache_dir: Path) -> Embedder:
    """Load one fastembed model (downloads it on first use)."""
    from fastembed import TextEmbedding

    cache_dir.mkdir(parents=True, exist_ok=True)
    model = TextEmbedding(model_name=model_name, cache_dir=str(cache_dir))
    return FastEmbedEmbedder(model, model_name)


_LOCAL: dict[tuple[str, str], Embedder] = {}
_LOCAL_LOCK = threading.Lock()


def load_local_embedder(model: str, fallback: str, cache_dir: Path) -> Embedder:
    """The configured local model, else the fallback; each model is loaded once per process.

    Raises :class:`EmbeddingUnavailableError` with both failure reasons when neither loads.
    """
    if embeddings_disabled():
        raise EmbeddingUnavailableError(f"Embeddings are turned off ({EMBEDDINGS_ENV}=off).")
    errors: list[str] = []
    with _LOCAL_LOCK:
        for name in dict.fromkeys((model, fallback)):
            key = (name, str(cache_dir))
            cached = _LOCAL.get(key)
            if cached is not None:
                return cached
            try:
                embedder = _load_fastembed(name, cache_dir)
            except Exception as exc:  # download, disk or onnxruntime failures
                log.warning("could not load embedding model %s: %s", name, type(exc).__name__)
                errors.append(f"{name}: {type(exc).__name__}: {str(exc)[:200]}")
                continue
            _LOCAL[key] = embedder
            return embedder
    raise EmbeddingUnavailableError(
        "No local embedding model could be loaded (" + "; ".join(errors) + ")."
    )


type EmbedderFactory = Callable[[], Embedder]
type ProgressFn = Callable[[str, int, int], None]


def _missing(conn: sqlite3.Connection, model: str) -> list[tuple[str, str, str | None, str]]:
    rows = conn.execute(
        """
        SELECT c.content_hash, f.path, s.qualified_name, c.text
        FROM chunks c
        JOIN files f ON f.id = c.file_id
        LEFT JOIN symbols s ON s.id = c.symbol_id
        WHERE f.is_secret_like = 0
          AND NOT EXISTS (
              SELECT 1 FROM embeddings e WHERE e.content_hash = c.content_hash AND e.model = ?
          )
        ORDER BY c.id
        """,
        (model,),
    ).fetchall()
    seen: dict[str, tuple[str, str, str | None, str]] = {}
    for h, path, qn, text in rows:
        seen.setdefault(h, (h, path, qn, text))
    return list(seen.values())


def _batches[T](items: Sequence[T], size: int) -> Iterable[Sequence[T]]:
    for i in range(0, len(items), size):
        yield items[i : i + size]


def embed_missing(
    conn: sqlite3.Connection,
    embedder: Embedder,
    *,
    progress: ProgressFn | None = None,
    batch_size: int = 64,
) -> int:
    """Embed every chunk whose ``(content_hash, model)`` pair is missing. Returns the count.

    Each batch is committed on its own, so an interrupted run keeps finished work.
    """
    todo = _missing(conn, embedder.model_id)
    total = len(todo)
    report = progress or (lambda phase, done, n: None)
    report("embed", 0, total)
    done = 0
    for batch in _batches(todo, batch_size):
        vectors = embedder.embed_documents([document_text(p, qn, t) for _, p, qn, t in batch])
        with conn:
            conn.executemany(
                "INSERT OR REPLACE INTO embeddings (content_hash, model, dim, vector) "
                "VALUES (?, ?, ?, ?)",
                [
                    (h, embedder.model_id, int(vec.shape[0]), to_blob(vec))
                    for (h, _, _, _), vec in zip(batch, vectors, strict=True)
                ],
            )
        done += len(batch)
        report("embed", done, total)
    return total


def embedding_count(conn: sqlite3.Connection, model: str) -> int:
    row = conn.execute("SELECT COUNT(*) FROM embeddings WHERE model = ?", (model,)).fetchone()
    return int(row[0])
