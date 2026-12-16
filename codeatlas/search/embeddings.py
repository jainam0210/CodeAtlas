"""Chunk embeddings (SPEC §10.2, §10.3).

* The local default is ``fastembed`` (SPEC D3): the configured model, then the fallback
  model when the first cannot be downloaded or loaded. Models are cached under
  ``$CODEATLAS_HOME/models``.
* Embeddings are keyed by ``(content_hash, model)``. ``content_hash`` already covers the
  path, qualified name and text the embedder sees (``indexing/chunking.py``), so unchanged
  code is never re-embedded, and changing the model embeds only the missing pairs.
* Chunks of secret-like files are never embedded, locally or externally (SPEC §10.2).
* ``CODEATLAS_EMBEDDINGS=off`` turns embedding off; semantic modes then say why.
* Memory is bounded (DESIGN_DECISIONS "Indexing memory"): the local model sees at most
  ``max_tokens`` tokens of a chunk and one chunk per call, chunks are read from SQLite,
  embedded and written ``batch_size`` at a time, and onnxruntime runs with a fixed thread
  count and without its CPU memory arena, which would otherwise keep the largest batch's
  buffers for the life of the process.
"""

from __future__ import annotations

import logging
import os
import sqlite3
import threading
from collections.abc import Callable, Iterator, Sequence
from dataclasses import dataclass
from pathlib import Path
from typing import Any, Protocol

import numpy as np
import numpy.typing as npt

from codeatlas.ai.redaction import redact

log = logging.getLogger(__name__)

EMBEDDINGS_ENV = "CODEATLAS_EMBEDDINGS"
#: Characters of chunk text sent to the embedder. Chunks are at most 120 lines; this only
#: bounds tokenizer work on unusually long lines. ``LocalRuntime.max_tokens`` bounds memory.
MAX_EMBED_CHARS = 6000
#: Chunks per onnxruntime call. Measured with jina-embeddings-v2-base-code, 8 threads and
#: 512-token inputs: one chunk per call peaked at 991 MB RSS, while 2, 4 and 8 per call
#: peaked at 1.5-1.6 GB, for about 10% more time per chunk. Unpadded single inputs also
#: waste no work on chunks of very different lengths.
MODEL_BATCH = 1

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


def document_text(
    path: str, qualified_name: str | None, text: str, *, external: bool = False
) -> str:
    """What the embedder sees for a chunk: path and qualified name, then the code."""
    composed = f"{path}\n{qualified_name or ''}\n{text}"
    return (redact(composed)[0] if external else composed)[:MAX_EMBED_CHARS]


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


@dataclass(frozen=True, slots=True)
class LocalRuntime:
    """Resource limits for a local model (``AppConfig.embed_*``)."""

    threads: int = 8
    max_tokens: int = 512


def cap_tokens(model: Any, max_tokens: int) -> int:
    """Lower the truncation length of a fastembed model's tokenizer to ``max_tokens``.

    Returns the limit now in force. Raises :class:`EmbeddingUnavailableError` when the model
    has no tokenizer to cap: running it uncapped could take gigabytes on long chunks.
    """
    tokenizer = getattr(getattr(model, "model", None), "tokenizer", None)
    if tokenizer is None or not hasattr(tokenizer, "enable_truncation"):
        raise EmbeddingUnavailableError(
            "The embedding model's input length cannot be limited, so it was not used."
        )
    current = tokenizer.truncation or {}
    limit = min(int(current.get("max_length") or max_tokens), max_tokens)
    tokenizer.enable_truncation(max_length=limit, direction=current.get("direction", "right"))
    return limit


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
            rows = list(self._model.embed(list(texts), batch_size=MODEL_BATCH))
        return normalize(np.vstack(rows).astype(np.float32))

    def embed_query(self, text: str) -> Vector:
        with self._lock:
            rows = list(self._model.query_embed(text))
        out: Vector = normalize(np.vstack(rows).astype(np.float32))[0]
        return out


def _load_fastembed(model_name: str, cache_dir: Path, runtime: LocalRuntime) -> Embedder:
    """Load one fastembed model (downloads it on first use) within ``runtime``'s limits."""
    from fastembed import TextEmbedding

    cache_dir.mkdir(parents=True, exist_ok=True)
    model = TextEmbedding(
        model_name=model_name,
        cache_dir=str(cache_dir),
        threads=runtime.threads,
        enable_cpu_mem_arena=False,
    )
    cap_tokens(model, runtime.max_tokens)
    return FastEmbedEmbedder(model, model_name)


#: Loaded models take hundreds of megabytes each. Two are enough to index with a new model
#: while searches still use the old one.
MAX_LOCAL_MODELS = 2
_LOCAL: dict[tuple[str, str, LocalRuntime], Embedder] = {}  # least recently used first
_LOCAL_LOCK = threading.Lock()


def load_local_embedder(
    model: str, fallback: str, cache_dir: Path, runtime: LocalRuntime | None = None
) -> Embedder:
    """The configured local model, else the fallback; each model is loaded once per process.

    Raises :class:`EmbeddingUnavailableError` with both failure reasons when neither loads.
    """
    if embeddings_disabled():
        raise EmbeddingUnavailableError(f"Embeddings are turned off ({EMBEDDINGS_ENV}=off).")
    limits = runtime or LocalRuntime()
    errors: list[str] = []
    with _LOCAL_LOCK:
        for name in dict.fromkeys((model, fallback)):
            key = (name, str(cache_dir), limits)
            cached = _LOCAL.get(key)
            if cached is not None:
                _LOCAL[key] = _LOCAL.pop(key)
                return cached
            try:
                embedder = _load_fastembed(name, cache_dir, limits)
            except Exception as exc:  # download, disk or onnxruntime failures
                log.warning("could not load embedding model %s: %s", name, type(exc).__name__)
                errors.append(f"{name}: {type(exc).__name__}: {str(exc)[:200]}")
                continue
            _LOCAL[key] = embedder
            while len(_LOCAL) > MAX_LOCAL_MODELS:
                del _LOCAL[next(iter(_LOCAL))]
            return embedder
    raise EmbeddingUnavailableError(
        "No local embedding model could be loaded (" + "; ".join(errors) + ")."
    )


type EmbedderFactory = Callable[[], Embedder]
type ProgressFn = Callable[[str, int, int], None]


_PENDING_SQL = """
    FROM chunks c
    JOIN files f ON f.id = c.file_id
    LEFT JOIN symbols s ON s.id = c.symbol_id
    WHERE f.is_secret_like = 0
      AND (NOT ? OR c.provider_text IS NOT NULL)
      AND NOT EXISTS (
          SELECT 1 FROM embeddings e WHERE e.content_hash = c.content_hash AND e.model = ?
      )
"""


def _pending_count(conn: sqlite3.Connection, model: str, external: bool) -> int:
    row = conn.execute(
        f"SELECT COUNT(DISTINCT c.content_hash) {_PENDING_SQL}", (external, model)
    ).fetchone()
    return int(row[0])


def _pending_batches(
    conn: sqlite3.Connection, model: str, size: int, external: bool
) -> Iterator[list[tuple[str, str, str | None, str]]]:
    """Chunks still missing a vector, ``size`` rows at a time in chunk id order.

    Pages are read by id, not held in memory, and each page is queried after the previous
    one was written, so a hash shared by several chunks is embedded once.
    """
    last_id = 0
    while True:
        rows = conn.execute(
            "SELECT c.id, c.content_hash, f.path, s.qualified_name, "
            "CASE WHEN ? THEN COALESCE(NULLIF(c.provider_text, ''), c.text) ELSE c.text END "
            f"{_PENDING_SQL} "
            "AND c.id > ? ORDER BY c.id LIMIT ?",
            (external, external, model, last_id, size),
        ).fetchall()
        if not rows:
            return
        last_id = rows[-1][0]
        batch: dict[str, tuple[str, str, str | None, str]] = {}
        for _, h, path, qn, text in rows:
            batch.setdefault(h, (h, path, qn, text))
        yield list(batch.values())


def embed_missing(
    conn: sqlite3.Connection,
    embedder: Embedder,
    *,
    progress: ProgressFn | None = None,
    batch_size: int = 16,
) -> int:
    """Embed every chunk whose ``(content_hash, model)`` pair is missing. Returns the count.

    Each batch is committed on its own, so an interrupted run keeps finished work, and only
    one batch of chunk text and vectors is in memory at a time.
    """
    total = _pending_count(conn, embedder.model_id, embedder.external)
    report = progress or (lambda phase, done, n: None)
    report("embed", 0, total)
    done = 0
    for batch in _pending_batches(conn, embedder.model_id, batch_size, embedder.external):
        vectors = embedder.embed_documents(
            [document_text(p, qn, t, external=embedder.external) for _, p, qn, t in batch]
        )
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
        del vectors
        report("embed", done, total)
    return done


def embedding_count(conn: sqlite3.Connection, model: str) -> int:
    row = conn.execute("SELECT COUNT(*) FROM embeddings WHERE model = ?", (model,)).fetchone()
    return int(row[0])
