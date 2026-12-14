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
        self, provider: Any, model: str, timeout: float, config: AppConfig, repo_id: str
    ) -> None:
        self._provider = provider
        self._model = model
        self._timeout = timeout
        self._config = config
        self._repo_id = repo_id

    @property
    def model_id(self) -> str:
        return self._model

    def _embed(self, texts: Sequence[str]) -> Matrix:
        rows: list[list[float]] = []
        for i in range(0, len(texts), BATCH):
            batch = [redact(t)[0] for t in texts[i : i + BATCH]]
            started = time.perf_counter()
            status = "ok"
            try:
                rows.extend(self._provider.embed(batch, model=self._model, timeout=self._timeout))
            except AiError as exc:
                status = exc.usage_status
                raise EmbeddingUnavailableError(f"Gemini embeddings failed: {exc}") from exc
            finally:
                conn = app_store.open_app(self._config.app_db)
                try:
                    app_store.record_ai_usage(
                        conn,
                        repo_id=self._repo_id,
                        provider="gemini",
                        model=self._model,
                        purpose="embed",
                        input_tokens=0,
                        output_tokens=0,
                        latency_ms=int((time.perf_counter() - started) * 1000),
                        cached=False,
                        status=status,
                    )
                finally:
                    conn.close()
        return normalize(np.asarray(rows, dtype=np.float32))

    def embed_documents(self, texts: Sequence[str]) -> Matrix:
        return self._embed(texts)

    def embed_query(self, text: str) -> Vector:
        out: Vector = self._embed([text])[0]
        return out


def gemini_embedder(
    config: AppConfig, settings: dict[str, Any], repo: RepoRow, model: str
) -> Embedder:
    from codeatlas.ai.client import provider_instance
    from codeatlas.ai.errors import NoProviderError

    if not repo.ai_consent or repo.ai_consent_provider != "gemini":
        raise EmbeddingUnavailableError(
            "Gemini embeddings send code excerpts to Google and need this repository's AI "
            "consent for Gemini. Grant it, or use local embeddings."
        )
    try:
        provider = provider_instance("gemini")
    except NoProviderError as exc:
        raise EmbeddingUnavailableError(str(exc)) from exc
    return GeminiEmbedder(provider, model, float(settings["ai"]["timeout_s"]), config, repo.id)
