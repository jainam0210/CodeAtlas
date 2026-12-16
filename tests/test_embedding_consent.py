"""Gemini embedding requires an explicit grant for the configured model."""

from pathlib import Path

import pytest

from codeatlas.ai.client import provider_instance
from codeatlas.ai.embedding import gemini_embedder
from codeatlas.config import AppConfig
from codeatlas.search.embeddings import EmbeddingUnavailableError
from codeatlas.store import app_store


def test_chat_grant_does_not_authorize_embeddings(
    tmp_path: Path, monkeypatch: pytest.MonkeyPatch
) -> None:
    config = AppConfig(home=tmp_path)
    with app_store.open_app(config.app_db) as conn:
        repo = app_store.create_repo(
            conn,
            repo_id="demo-00000000",
            name="demo",
            source_kind="local",
            source=str(tmp_path),
            local_path=str(tmp_path),
            branch=None,
        )
        repo = app_store.set_consent(conn, repo.id, granted=True, provider="gemini", model=None)
        settings = app_store.put_settings(
            conn,
            config,
            {"ai": {"provider": "gemini"}, "embeddings": {"provider": "gemini", "model": "embed"}},
        )
    monkeypatch.setattr(
        "codeatlas.ai.client.provider_instance", lambda _: provider_instance("mock")
    )
    with pytest.raises(EmbeddingUnavailableError):
        gemini_embedder(config, settings, repo, "embed")


def test_external_vectors_stop_after_settings_change(
    tmp_path: Path, monkeypatch: pytest.MonkeyPatch
) -> None:
    config = AppConfig(home=tmp_path)
    calls: list[list[str]] = []

    class RecordingProvider:
        def embed_with_usage(self, texts: list[str], **_: object) -> tuple[list[list[float]], None]:
            calls.append(texts)
            return [[1.0, 0.0] for _ in texts], None

    monkeypatch.setattr("codeatlas.ai.client.provider_instance", lambda _: RecordingProvider())
    with app_store.open_app(config.app_db) as conn:
        repo = app_store.create_repo(
            conn,
            repo_id="demo-00000000",
            name="demo",
            source_kind="local",
            source=str(tmp_path),
            local_path=str(tmp_path),
            branch=None,
        )
        settings = app_store.put_settings(
            conn,
            config,
            {"ai": {"provider": "gemini"}, "embeddings": {"provider": "gemini", "model": "embed"}},
        )
        conn.execute("UPDATE repos SET embedding_consent_model = 'embed' WHERE id = ?", (repo.id,))
        repo = app_store.get_repo(conn, repo.id)
        assert repo is not None
    embedder = gemini_embedder(config, settings, repo, "embed")
    embedder.embed_documents(["document"])
    with app_store.open_app(config.app_db) as conn:
        disabled = app_store.put_settings(conn, config, {"ai": {"disable_provider": True}})
    with pytest.raises(EmbeddingUnavailableError, match="disabled"):
        gemini_embedder(config, disabled, repo, "embed")
    with pytest.raises(EmbeddingUnavailableError, match="disabled"):
        embedder.embed_query("query")
    with app_store.open_app(config.app_db) as conn:
        app_store.put_settings(conn, config, {"ai": {"provider": "gemini"}})
        conn.execute("UPDATE repos SET embedding_consent_model = NULL WHERE id = ?", (repo.id,))
    with pytest.raises(EmbeddingUnavailableError, match="Allow Gemini"):
        embedder.embed_documents(["next document"])
    assert calls == [["document"]]
