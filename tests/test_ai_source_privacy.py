"""Privacy classifications and source evidence serving the AI pipeline."""

import pytest

from codeatlas.ingest.classify import is_config, is_secret_like


@pytest.mark.parametrize("name", [".env.sample", ".env.template", ".env.dist"])
def test_environment_config_has_only_one_secret_exemption(name: str) -> None:
    assert is_config(name)
    assert is_secret_like(name)
    assert not is_secret_like(".env.example")


def test_redaction_preserves_lines_and_masks_quoted_spaces() -> None:
    from codeatlas.ai.redaction import redact

    text = (
        "heading\n-----BEGIN PRIVATE KEY-----\nsynthetic material\n"
        '-----END PRIVATE KEY-----\npassword = "two words"\ntrailing'
    )
    masked, count = redact(text)
    assert masked.count("\n") == text.count("\n")
    assert "synthetic material" not in masked
    assert "two words" not in masked
    assert masked.splitlines()[5] == "trailing"
    assert count == 2


def test_overlapping_windows_use_whole_file_redaction() -> None:
    from codeatlas.indexing.chunking import chunk_file

    text = "\n".join(
        ["ordinary"] * 49
        + ["-----BEGIN PRIVATE KEY-----", "fictional key body", "-----END PRIVATE KEY-----"]
        + ["ordinary"] * 20
    )
    chunks = chunk_file("readme.md", text, None)
    assert len(chunks) == 2
    assert chunks[1].start_line == 51
    for chunk in chunks:
        provider_text = getattr(chunk, "provider_text", "") or chunk.text
        assert "fictional key body" not in provider_text
        assert len(provider_text.split("\n")) == chunk.end_line - chunk.start_line + 1


def test_outgoing_prompt_bounds_metadata_and_masks_user_text() -> None:
    from codeatlas.ai.prompts import Excerpt, build_messages

    marker = "ghp_" + "x" * 36
    excerpt = Excerpt("C1", f"{marker}.py", 1, 1, marker, None, "    1 | ordinary")
    prompt = build_messages(f"Question: {marker}", [excerpt], extra=f"Graph focus: {marker}")[
        1
    ].content
    assert marker not in prompt
    assert "<repository_metadata>" in prompt
    assert "Graph focus: [REDACTED]" in prompt


def test_interview_facts_stay_in_delimited_evidence(tmp_path, mock_provider) -> None:
    from hashlib import sha256

    from codeatlas.config import AppConfig
    from codeatlas.learning.interview import ai_answers, build_questions, gather, grade
    from codeatlas.search.service import SearchEnv
    from codeatlas.store import app_store
    from codeatlas.store.index_store import open_index

    content = 'Project demo. password = "synthetic-canary"\n'
    root = tmp_path / "repo"
    root.mkdir()
    (root / "README.md").write_text(content)
    config = AppConfig(home=tmp_path / "data")
    with app_store.open_app(config.app_db) as conn:
        repo = app_store.create_repo(
            conn,
            repo_id="demo-00000000",
            name="demo",
            source_kind="local",
            source=str(root),
            local_path=str(root),
            branch=None,
        )
        settings = app_store.put_settings(conn, config, {"ai": {"provider": "mock"}})
        repo = app_store.set_consent(conn, repo.id, granted=True, provider="mock", model=None)
    db = config.index_db(repo.id)
    with open_index(db) as conn:
        conn.execute(
            "INSERT INTO files (id, path, tier, size, sha256, loc, is_test, is_config, "
            "is_generated, "
            "is_secret_like, parse_status) VALUES "
            "(1, 'README.md', 'basic', ?, ?, 1, 0, 0, 0, 0, 'ok')",
            (len(content), sha256(content.encode()).hexdigest()),
        )
    with open_index(db) as conn:
        env = SearchEnv(conn, db, repo, config, settings)
        facts = gather(env, 1)
        mock_provider.script("invalid JSON")
        ai_answers(env, build_questions(facts, {}, None))
        mock_provider.script("invalid JSON")
        grade(env, facts, "iv:motivation", "It is a demo.")

    assert len(mock_provider.payloads) == 4
    for request in mock_provider.payloads:
        prompt = request.text()
        assert "synthetic-canary" not in prompt
        metadata = prompt.split("<repository_metadata>\n", 1)[1].split("</repository_metadata>")[0]
        assert "Project demo." in metadata
        assert "Project demo." not in prompt.split("<repository_metadata>\n", 1)[0]


def test_private_source_stays_out_of_indexed_provider_payloads(tmp_path) -> None:
    from helpers import HashEmbedder

    from codeatlas.ai.context import ContextBuilder
    from codeatlas.config import AppConfig
    from codeatlas.indexing.pipeline import index_repository
    from codeatlas.search.service import chunk_rows
    from codeatlas.store.index_store import open_index

    class RecordingEmbedder(HashEmbedder):
        external = True

        def __init__(self) -> None:
            super().__init__()
            self.texts: list[str] = []

        def embed_documents(self, texts):
            self.texts.extend(texts)
            return super().embed_documents(texts)

    root = tmp_path / "repo"
    root.mkdir()
    for name in (".env.sample", ".env.template", ".env.dist"):
        (root / name).write_text("PASSWORD=fictional-password-body\n")
    (root / "README.md").write_text(
        "\n".join(
            ["ordinary"] * 49
            + ["-----BEGIN PRIVATE KEY-----", "fictional-key-body", "-----END PRIVATE KEY-----"]
            + ["ordinary"] * 20
        )
    )
    (root / ".env.example").write_text("EXAMPLE_CONFIGURATION=sample\n")
    adapter = RecordingEmbedder()
    with open_index(tmp_path / "index.db") as conn:
        index_repository(
            conn, root, AppConfig(home=tmp_path), use_git=False, embedder=lambda: adapter
        )
        builder = ContextBuilder(conn, None, 12_000)
        ids = [r[0] for r in conn.execute("SELECT id FROM chunks")]
        builder.add_rows(chunk_rows(conn, ids).values(), "privacy fixture")
    assert {e.path for e in builder.ctx.excerpts} == {"README.md", ".env.example"}
    assert adapter.texts
    for body in adapter.texts + [e.text for e in builder.ctx.excerpts]:
        assert "fictional-key-body" not in body
        assert "fictional-password-body" not in body
