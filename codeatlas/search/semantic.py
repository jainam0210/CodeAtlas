"""Choosing an embedder and reporting whether semantic search can run (SPEC §10.3).

The index records which model its vectors came from (``meta.embedding_model``). Semantic
queries embed the query with that same model, so changing the model in settings takes
effect at the next index run, which embeds only the missing ``(content_hash, model)``
pairs.
"""

from __future__ import annotations

import os
import sqlite3
from dataclasses import dataclass
from pathlib import Path
from typing import Any

from codeatlas.config import AppConfig
from codeatlas.search.embeddings import (
    Embedder,
    EmbedderFactory,
    EmbeddingUnavailableError,
    LocalRuntime,
    embeddings_disabled,
    load_local_embedder,
)
from codeatlas.store.app_store import RepoRow
from codeatlas.store.index_store import get_meta, get_meta_json, set_meta_json


def models_dir(config: AppConfig) -> Path:
    return config.home / "models"


def local_runtime(config: AppConfig) -> LocalRuntime:
    """Local model limits from configuration (threads 0 = min(8, cpu_count))."""
    threads = config.embed_threads or min(8, os.cpu_count() or 1)
    return LocalRuntime(threads, config.embed_max_tokens)


def embedder_factory(config: AppConfig, settings: dict[str, Any], repo: RepoRow) -> EmbedderFactory:
    """The embedder an index run should use, resolved lazily inside the ``embed`` phase."""
    emb = settings["embeddings"]

    def build() -> Embedder:
        if embeddings_disabled():
            raise EmbeddingUnavailableError("Embeddings are turned off (CODEATLAS_EMBEDDINGS=off).")
        if emb["provider"] == "gemini":
            from codeatlas.ai.embedding import gemini_embedder

            return gemini_embedder(config, settings, repo, emb["model"])
        return load_local_embedder(
            emb["model"], emb["fallback_model"], models_dir(config), local_runtime(config)
        )

    return build


@dataclass(frozen=True, slots=True)
class SemanticStatus:
    """``available`` with a ``reason``: searching works, but not over all of the code."""

    available: bool
    model: str | None
    reason: str | None
    external: bool = False


def embedding_coverage(conn: sqlite3.Connection, model: str) -> tuple[int, int]:
    """``(chunks with a vector of this model, chunks that should have one)``."""
    row = conn.execute(
        "SELECT COUNT(e.content_hash), COUNT(*) FROM chunks c JOIN files f ON f.id = c.file_id "
        "LEFT JOIN embeddings e ON e.content_hash = c.content_hash AND e.model = ? "
        "WHERE f.is_secret_like = 0",
        (model,),
    ).fetchone()
    return int(row[0]), int(row[1])


def store_coverage(conn: sqlite3.Connection) -> None:
    """Keep the coverage of the active model in ``meta``: every search asks for it, and
    counting takes time in proportion to the repository. Called by the indexer, the only
    writer of chunks and embeddings, whenever they changed."""
    model = get_meta(conn, "embedding_model")
    if model:
        covered, eligible = embedding_coverage(conn, model)
        value = {"model": model, "covered": covered, "eligible": eligible}
        set_meta_json(conn, "embedding_coverage", value)


def _stored_coverage(conn: sqlite3.Connection, model: str) -> tuple[int, int]:
    stored = get_meta_json(conn, "embedding_coverage", {})
    if stored.get("model") == model:
        return int(stored["covered"]), int(stored["eligible"])
    return embedding_coverage(conn, model)  # an index of an older version


def semantic_status(conn: sqlite3.Connection) -> SemanticStatus:
    """Whether this index has vectors to search, from its own metadata (no model load)."""
    if embeddings_disabled():
        return SemanticStatus(False, None, "Embeddings are turned off (CODEATLAS_EMBEDDINGS=off).")
    model = get_meta(conn, "embedding_model") or None
    error = get_meta(conn, "embedding_error") or None
    if model is None:
        return SemanticStatus(
            False,
            None,
            error or "The repository has no embeddings yet; refresh it to compute them.",
        )
    external = get_meta(conn, "embedding_provider") == "gemini"
    covered, eligible = _stored_coverage(conn, model)
    if covered == 0:
        return SemanticStatus(False, model, error or "No chunk has been embedded yet.", external)
    if covered < eligible:
        reason = (
            f"Semantic search covers {covered} of {eligible} code chunks; the others have no "
            f"embedding from {model}. {error or 'Refresh the repository to embed them.'}"
        )
        return SemanticStatus(True, model, reason, external)
    return SemanticStatus(True, model, None, external)


def query_embedder(
    config: AppConfig, settings: dict[str, Any], repo: RepoRow, status: SemanticStatus
) -> Embedder:
    """An embedder for queries against the vectors described by ``status``.

    Raises :class:`EmbeddingUnavailableError` when that model cannot be used now (for
    example Gemini vectors without consent or a key).
    """
    model = status.model
    if model is None:
        raise EmbeddingUnavailableError(status.reason or "The repository has no embeddings.")
    if status.external:
        from codeatlas.ai.embedding import gemini_embedder

        return gemini_embedder(config, settings, repo, model)
    return load_local_embedder(model, model, models_dir(config), local_runtime(config))
