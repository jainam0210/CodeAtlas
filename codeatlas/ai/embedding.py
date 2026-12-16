"""Optional Gemini embeddings (SPEC D3, §10.3). Chunk text leaves the machine, so they
need repository consent for Gemini and a key; every text is secret-redacted first."""

from __future__ import annotations

import time
from collections.abc import Sequence
from typing import Any

import numpy as np

from codeatlas.ai.errors import AiError
from codeatlas.ai.redaction import redact
from codeatlas.config import AppConfig
from codeatlas.search.embeddings import (
    Embedder,
    EmbeddingUnavailableError,
    Matrix,
    Vector,
    normalize,
)
from codeatlas.store import app_store
from codeatlas.store.app_store import RepoRow

BATCH = 100


class GeminiEmbedder:
    external = True

    def __init__(
        self, provider: Any, model: str, timeout: float, config: AppConfig, repo: RepoRow
    ) -> None:
        self._provider = provider
        self._model = model
        self._timeout = timeout
        self._config = config
        self._repo = repo

    @property
    def model_id(self) -> str:
        return self._model

    def _embed(self, texts: Sequence[str], *, query: bool) -> Matrix:
        rows: list[list[float]] = []
        for i in range(0, len(texts), BATCH):
            batch = [redact(t)[0] for t in texts[i : i + BATCH]]
            conn = app_store.open_app(self._config.app_db)
            try:
                repo = app_store.get_repo(conn, self._repo.id)
                settings = app_store.get_settings(conn, self._config)
            finally:
                conn.close()
            if repo is not None and repo.created_at != self._repo.created_at:
                repo = None
            require_embedding_consent(settings, repo, self._model)
            started = time.perf_counter()
            status = "ok"
            input_tokens = None
            try:
                vectors, input_tokens = self._provider.embed_with_usage(
                    batch, model=self._model, timeout=self._timeout, query=query
                )
                if len(vectors) != len(batch):
                    status = "error"
                    raise EmbeddingUnavailableError(
                        "Gemini returned an unexpected number of vectors."
                    )
                rows.extend(vectors)
            except AiError as exc:
                status = exc.usage_status
                raise EmbeddingUnavailableError(f"Gemini embeddings failed: {exc}") from exc
            finally:
                conn = app_store.open_app(self._config.app_db)
                try:
                    app_store.record_ai_usage(
                        conn,
                        repo_id=self._repo.id,
                        provider="gemini",
                        model=self._model,
                        purpose="embed",
                        input_tokens=input_tokens or 0,
                        output_tokens=0,
                        latency_ms=int((time.perf_counter() - started) * 1000),
                        cached=False,
                        status=status,
                    )
                finally:
                    conn.close()
        return normalize(np.asarray(rows, dtype=np.float32))

    def embed_documents(self, texts: Sequence[str]) -> Matrix:
        return self._embed(texts, query=False)

    def embed_query(self, text: str) -> Vector:
        out: Vector = self._embed([text], query=True)[0]
        return out


def gemini_embedder(
    config: AppConfig, settings: dict[str, Any], repo: RepoRow, model: str
) -> Embedder:
    from codeatlas.ai.client import provider_instance
    from codeatlas.ai.errors import NoProviderError

    require_embedding_consent(settings, repo, model)
    try:
        provider = provider_instance("gemini")
    except NoProviderError as exc:
        raise EmbeddingUnavailableError(str(exc)) from exc
    return GeminiEmbedder(provider, model, float(settings["ai"]["timeout_s"]), config, repo)


def require_embedding_consent(settings: dict[str, Any], repo: RepoRow | None, model: str) -> None:
    active = settings["embeddings"]
    if not settings["ai"]["provider"] or active["provider"] != "gemini" or active["model"] != model:
        raise EmbeddingUnavailableError(
            "External embedding is disabled for this model. Refresh to use the current settings."
        )
    if repo is None or repo.embedding_consent_model != model:
        raise EmbeddingUnavailableError(
            "Allow Gemini to embed this repository and its semantic queries in repository Settings."
        )
