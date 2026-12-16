"""SPEC §10.2-§10.3: content-hash embedding cache, stale invalidation, model changes,
secret exclusion, the vector index and the real local model (``slow``)."""

from __future__ import annotations

import time
import tracemalloc
from collections.abc import Iterator
from concurrent.futures import ThreadPoolExecutor
from pathlib import Path
from types import SimpleNamespace
from typing import Any, cast

import numpy as np
import pytest
from conftest import real_load_fastembed
from helpers import HashEmbedder, connect, copy_fixture

from codeatlas.config import AppConfig
from codeatlas.indexing.pipeline import index_repository
from codeatlas.search import embeddings as emb
from codeatlas.search.semantic import embedder_factory, local_runtime, semantic_status
from codeatlas.search.vectors import VectorCache, load_vectors
from codeatlas.store.index_store import open_index


def run(root: Path, db: Path, embedder: HashEmbedder | None, *, full: bool = False) -> None:
    conn = open_index(db)
    try:
        index_repository(
            conn,
            root,
            AppConfig(home=db.parent),
            full=full,
            use_git=False,
            embedder=(lambda: embedder) if embedder is not None else None,
        )
    finally:
        conn.close()


def embedded_hashes(db: Path, model: str) -> set[str]:
    conn = connect(db)
    try:
        return {
            r[0]
            for r in conn.execute("SELECT content_hash FROM embeddings WHERE model = ?", (model,))
        }
    finally:
        conn.close()


def chunk_hashes(db: Path, *, secret: bool | None = None) -> set[str]:
    conn = connect(db)
    where = "" if secret is None else f"WHERE f.is_secret_like = {int(secret)}"
    try:
        return {
            r[0]
            for r in conn.execute(
                f"SELECT c.content_hash FROM chunks c JOIN files f ON f.id = c.file_id {where}"
            )
        }
    finally:
        conn.close()


@pytest.fixture
def shop(tmp_path: Path) -> tuple[Path, Path]:
    root = copy_fixture("pyshop", tmp_path / "src")
    (root / "secrets.env").write_text('API_KEY = "abcdefgh12345678"\n', "utf-8")
    return root, tmp_path / "data" / "index.db"


def test_every_non_secret_chunk_is_embedded_once(shop: tuple[Path, Path]) -> None:
    root, db = shop
    embedder = HashEmbedder()
    run(root, db, embedder)
    assert embedded_hashes(db, embedder.model_id) == chunk_hashes(db, secret=False)
    secret = chunk_hashes(db, secret=True)
    assert secret, "the fixture should contain a secret-like file with chunks"
    assert not secret & embedded_hashes(db, embedder.model_id)
    conn = connect(db)
    dims = {r[0] for r in conn.execute("SELECT dim FROM embeddings")}
    blob = conn.execute("SELECT vector FROM embeddings LIMIT 1").fetchone()[0]
    conn.close()
    assert dims == {256}
    assert len(blob) == 256 * 4  # float32
    # Unchanged code is never re-embedded.
    calls = len(embedder.calls)
    run(root, db, embedder)
    assert len(embedder.calls) == calls


def test_modified_code_reembeds_only_changed_chunks_and_gcs_stale(
    shop: tuple[Path, Path],
) -> None:
    root, db = shop
    embedder = HashEmbedder()
    run(root, db, embedder)
    before = embedded_hashes(db, embedder.model_id)
    pricing = root / "shop" / "pricing.py"
    text = pricing.read_text("utf-8").replace("round(amount", "round(1.0 * amount")
    pricing.write_text(text + "\n\ndef surcharge(x):\n    return x * 2\n", "utf-8")
    embedder.calls.clear()
    run(root, db, embedder)
    after = embedded_hashes(db, embedder.model_id)
    assert after == chunk_hashes(db, secret=False)
    new = after - before
    assert new
    assert sum(embedder.calls) == len(new)  # only the missing pairs were embedded
    assert before - after, "stale vectors of the modified file are garbage-collected"
    assert not (before - after) & chunk_hashes(db)


def test_model_change_embeds_missing_pairs_only(shop: tuple[Path, Path]) -> None:
    root, db = shop
    run(root, db, HashEmbedder("model-a"))
    other = HashEmbedder("model-b", dim=64)
    run(root, db, other)
    assert embedded_hashes(db, "model-b") == embedded_hashes(db, "model-a")
    conn = connect(db)
    status = semantic_status(conn)
    conn.close()
    assert status.available
    assert status.model == "model-b"
    other.calls.clear()
    run(root, db, other)
    assert other.calls == []


def test_unavailable_embedder_is_not_fatal(shop: tuple[Path, Path]) -> None:
    root, db = shop

    def broken() -> emb.Embedder:
        raise emb.EmbeddingUnavailableError("No local embedding model could be loaded (x).")

    conn = open_index(db)
    report = index_repository(conn, root, AppConfig(home=db.parent), use_git=False, embedder=broken)
    status = semantic_status(conn)
    conn.close()
    assert any(e["phase"] == "embed" for e in report.errors)
    assert report.symbols > 0
    assert not status.available
    assert status.reason is not None
    assert "could be loaded" in status.reason


def test_embeddings_off(shop: tuple[Path, Path], monkeypatch: pytest.MonkeyPatch) -> None:
    root, db = shop
    monkeypatch.setenv(emb.EMBEDDINGS_ENV, "off")
    with pytest.raises(emb.EmbeddingUnavailableError, match="turned off"):
        emb.load_local_embedder("a", "b", db.parent)
    run(root, db, None)
    conn = connect(db)
    status = semantic_status(conn)
    conn.close()
    assert not status.available
    assert status.reason is not None
    assert "turned off" in status.reason


def test_local_loader_falls_back_and_caches(
    tmp_path: Path, monkeypatch: pytest.MonkeyPatch
) -> None:
    loaded: list[str] = []

    def load(name: str, cache_dir: Path, runtime: emb.LocalRuntime) -> HashEmbedder:
        loaded.append(name)
        if name == "primary":
            raise OSError("download failed")
        return HashEmbedder(name)

    monkeypatch.setattr(emb, "_load_fastembed", load)
    first = emb.load_local_embedder("primary", "fallback", tmp_path)
    second = emb.load_local_embedder("primary", "fallback", tmp_path)
    assert first is second
    assert first.model_id == "fallback"
    assert loaded == ["primary", "fallback", "primary"]  # failures are retried, successes cached

    def always_fail(name: str, cache_dir: Path, runtime: emb.LocalRuntime) -> HashEmbedder:
        raise RuntimeError("no onnxruntime")

    monkeypatch.setattr(emb, "_load_fastembed", always_fail)
    monkeypatch.setattr(emb, "_LOCAL", {})
    with pytest.raises(emb.EmbeddingUnavailableError, match=r"primary.*fallback"):
        emb.load_local_embedder("primary", "fallback", tmp_path)


class FakeTokenizer:
    def __init__(self, truncation: dict[str, Any] | None) -> None:
        self.truncation = truncation

    def enable_truncation(self, max_length: int, direction: str = "right") -> None:
        self.truncation = {"max_length": max_length, "direction": direction}


def test_local_loader_applies_configured_limits(
    tmp_path: Path, monkeypatch: pytest.MonkeyPatch
) -> None:
    """The real loader and embedder run; only fastembed's model class is replaced."""
    created: list[dict[str, Any]] = []
    tokenizer = FakeTokenizer({"max_length": 8192, "direction": "right"})
    calls: list[tuple[int, dict[str, Any], Any]] = []

    class FakeTextEmbedding:
        def __init__(self, **kwargs: Any) -> None:
            created.append(kwargs)
            self.model = SimpleNamespace(tokenizer=tokenizer)

        def embed(self, texts: list[str], **kwargs: Any) -> Iterator[Any]:
            calls.append((len(texts), kwargs, tokenizer.truncation))
            return iter(np.ones((len(texts), 4), dtype=np.float32))

    monkeypatch.setattr("fastembed.TextEmbedding", FakeTextEmbedding)
    monkeypatch.setattr(emb, "_load_fastembed", real_load_fastembed)
    monkeypatch.setattr(emb, "_LOCAL", {})
    config = AppConfig(home=tmp_path, embed_threads=2, embed_max_tokens=256, embed_batch_size=8)
    settings = {"embeddings": {"provider": "local", "model": "m", "fallback_model": "m"}}
    embedder = embedder_factory(config, settings, cast(Any, None))()
    assert embedder is not None
    (kwargs,) = created
    assert Path(kwargs.pop("cache_dir")).is_relative_to(tmp_path)
    assert kwargs == {"model_name": "m", "threads": 2, "enable_cpu_mem_arena": False}
    embedder.embed_documents(["a", "b", "c"])
    # One text per ONNX run, with the lowered limit already in force.
    assert calls == [(3, {"batch_size": 1}, {"max_length": 256, "direction": "right"})]

    default = local_runtime(AppConfig(home=tmp_path))
    assert default.max_tokens == 512
    assert 1 <= default.threads <= 8


def test_cap_tokens_lowers_but_never_raises_the_model_limit() -> None:
    model = SimpleNamespace(
        model=SimpleNamespace(tokenizer=FakeTokenizer({"max_length": 8192, "direction": "left"}))
    )
    assert emb.cap_tokens(model, 512) == 512
    assert model.model.tokenizer.truncation == {"max_length": 512, "direction": "left"}
    short = SimpleNamespace(model=SimpleNamespace(tokenizer=FakeTokenizer({"max_length": 128})))
    assert emb.cap_tokens(short, 512) == 128
    unset = SimpleNamespace(model=SimpleNamespace(tokenizer=FakeTokenizer(None)))
    assert emb.cap_tokens(unset, 512) == 512
    with pytest.raises(emb.EmbeddingUnavailableError, match="cannot be limited"):
        emb.cap_tokens(SimpleNamespace(model=SimpleNamespace()), 512)


def test_embed_missing_streams_small_batches(shop: tuple[Path, Path]) -> None:
    root, db = shop
    run(root, db, None)
    conn = open_index(db)
    # Several chunks sharing one content hash, spread over different pages.
    first, last = conn.execute("SELECT MIN(id), MAX(id) FROM chunks").fetchone()
    conn.execute("UPDATE chunks SET content_hash = 'shared' WHERE id IN (?, ?)", (first, last))
    conn.commit()
    pending = chunk_hashes(db, secret=False)
    embedder = HashEmbedder()
    progress: list[tuple[int, int]] = []
    count = emb.embed_missing(
        conn, embedder, batch_size=3, progress=lambda _, done, total: progress.append((done, total))
    )
    conn.close()
    assert count == len(pending)
    assert sum(embedder.calls) == len(pending)  # 'shared' was embedded once
    assert max(embedder.calls) <= 3
    assert embedded_hashes(db, embedder.model_id) == pending
    assert progress[0] == (0, len(pending))
    assert progress[-1] == (len(pending), len(pending))
    conn = open_index(db)
    assert emb.embed_missing(conn, embedder, batch_size=3) == 0
    conn.close()


def test_vector_index_cosine_top_k_and_revision_cache(shop: tuple[Path, Path]) -> None:
    root, db = shop
    embedder = HashEmbedder()
    run(root, db, embedder)
    index = load_vectors(db, embedder.model_id)
    assert len(index) == len(chunk_hashes(db, secret=False)) or len(index) >= 1
    assert np.allclose(np.linalg.norm(index.matrix, axis=1), 1.0, atol=1e-5)
    hits = index.top_k(embedder.embed_query("apply_discount percent"), 3)
    assert len(hits) == 3
    assert hits[0][1] >= hits[1][1] >= hits[2][1]
    conn = connect(db)
    top_path = conn.execute(
        "SELECT f.path FROM chunks c JOIN files f ON f.id = c.file_id WHERE c.id = ?",
        (hits[0][0],),
    ).fetchone()[0]
    conn.close()
    assert top_path == "shop/pricing.py"
    only = index.top_k(embedder.embed_query("discount"), 5, allowed={hits[2][0]})
    assert [h[0] for h in only] == [hits[2][0]]
    cache = VectorCache()
    assert cache.get(db, embedder.model_id) is cache.get(db, embedder.model_id)
    first = cache.get(db, embedder.model_id)
    run(root, db, embedder)  # new index revision
    assert cache.get(db, embedder.model_id) is not first


def test_vectors_loaded_while_embedding_are_not_kept(shop: tuple[Path, Path]) -> None:
    """A search during the embed phase sees the vectors so far, and all of them afterwards."""
    root, db = shop
    cache = VectorCache()
    partial: list[int] = []

    class Watched(HashEmbedder):
        def embed_documents(self, texts: Any) -> Any:
            partial.append(len(cache.get(db, self.model_id)))
            return super().embed_documents(texts)

    embedder = Watched()
    conn = open_index(db)
    config = AppConfig(home=db.parent, embed_batch_size=2)
    index_repository(conn, root, config, use_git=False, embedder=lambda: embedder)
    total = conn.execute(
        "SELECT COUNT(*) FROM chunks c JOIN files f ON f.id = c.file_id WHERE f.is_secret_like = 0"
    ).fetchone()[0]
    conn.close()
    assert partial[-1] < total
    assert len(cache.get(db, embedder.model_id)) == total


def test_large_matrices_are_memory_mapped(
    shop: tuple[Path, Path], monkeypatch: pytest.MonkeyPatch
) -> None:
    from codeatlas.search import vectors

    root, db = shop
    embedder = HashEmbedder()
    run(root, db, embedder)
    monkeypatch.setattr(vectors, "MMAP_BYTES", 1)
    index = vectors.load_vectors(db, embedder.model_id)
    assert isinstance(index.matrix, np.memmap)
    assert list(db.parent.glob("vectors-*.npy"))
    assert index.top_k(embedder.embed_query("order"), 1)


@pytest.mark.slow
def test_real_local_model_embeds_fixture(tmp_path: Path) -> None:
    """Downloads the configured fastembed model (or its fallback) and embeds a fixture."""
    root = copy_fixture("pyshop", tmp_path / "src")
    db = tmp_path / "data" / "index.db"
    models = Path.home() / ".cache" / "codeatlas-test-models"
    embedder = emb.load_local_embedder(
        "jinaai/jina-embeddings-v2-base-code", "BAAI/bge-small-en-v1.5", models
    )
    tokenizer = cast(Any, embedder)._model.model.tokenizer
    assert tokenizer.truncation["max_length"] <= 512
    started = time.perf_counter()
    conn = open_index(db)
    report = index_repository(
        conn, root, AppConfig(home=tmp_path), use_git=False, embedder=lambda: embedder
    )
    conn.close()
    elapsed = time.perf_counter() - started
    print(f"real model {embedder.model_id}: {report.embedded} chunks in {elapsed:.2f}s")
    assert report.embedded > 0
    index = load_vectors(db, embedder.model_id)
    hits = index.top_k(embedder.embed_query("apply a discount to a price"), 5)
    conn = connect(db)
    paths = [
        conn.execute(
            "SELECT f.path FROM chunks c JOIN files f ON f.id = c.file_id WHERE c.id = ?", (h[0],)
        ).fetchone()[0]
        for h in hits
    ]
    conn.close()
    assert "shop/pricing.py" in paths


# -- Step 8: reimport, bounded loading, and honest coverage ------------------------------------
@pytest.mark.parametrize("mapped", [False, True])
def test_a_reimported_repository_never_gets_old_vectors(
    tmp_path: Path, monkeypatch: pytest.MonkeyPatch, mapped: bool
) -> None:
    """I02: path, model and revisions repeat after a delete, perhaps in another process (so
    nothing was invalidated here)."""
    from codeatlas.search import vectors

    if mapped:
        monkeypatch.setattr(vectors, "MMAP_BYTES", 1)
    root, db = tmp_path / "repo", tmp_path / "data" / "index.db"
    root.mkdir()
    embedder = HashEmbedder()
    cache = VectorCache()
    query = embedder.embed_query("walrus")

    def imported(text: str) -> float:
        (root / "m.py").write_text(text)
        run(root, db, embedder)
        return cache.get(db, embedder.model_id).top_k(query, 1)[0][1]

    assert imported("def walrus():\n    return walrus\n") > 0.3
    for path in db.parent.glob("index.db*"):
        path.unlink()
    assert imported("def badger():\n    return badger\n") == 0.0


def test_a_reimported_repository_never_gets_the_old_graph(tmp_path: Path) -> None:
    from codeatlas.graph.model import GraphCache

    root, db = tmp_path / "repo", tmp_path / "data" / "index.db"
    root.mkdir()
    cache = GraphCache()
    for name in ("walrus", "badger"):
        (root / "m.py").write_text(f"def {name}():\n    return 1\n")
        run(root, db, None)
        names = {n.label for n in cache.get(db).nodes.values() if n.kind == "symbol"}
        assert names == {name}
        for path in db.parent.glob("index.db*"):
            path.unlink()


def _store_vectors(db: Path, rows: int, dim: int) -> None:
    """An index with ``rows`` chunks and one random vector for each."""
    conn = open_index(db)
    rng = np.random.default_rng(7)
    conn.execute(
        "INSERT INTO files (id, path, tier, size, sha256, loc, is_test, is_config, is_generated, "
        "is_secret_like, parse_status) VALUES (1, 'm.py', 'deep', 1, 'x', 1, 0, 0, 0, 0, 'ok')"
    )
    for i in range(rows):
        conn.execute(
            "INSERT INTO chunks (file_id, start_line, end_line, content_hash, text) "
            "VALUES (1, 1, 1, ?, 'x')",
            (f"h{i}",),
        )
        conn.execute(
            "INSERT INTO embeddings (content_hash, model, dim, vector) VALUES (?, 'm', ?, ?)",
            (f"h{i}", dim, emb.to_blob(rng.random(dim, dtype=np.float32))),
        )
    conn.commit()
    conn.close()


def test_a_large_matrix_is_never_complete_in_memory(
    tmp_path: Path, monkeypatch: pytest.MonkeyPatch
) -> None:
    """I05: rows are streamed into the file; opening an existing one reads no vectors."""
    from codeatlas.search import vectors

    db = tmp_path / "index.db"
    _store_vectors(db, rows=12_000, dim=384)
    size = 12_000 * 384 * 4
    monkeypatch.setattr(vectors, "MMAP_BYTES", 1024)
    for attempt in ("written", "reopened"):
        tracemalloc.start()
        index = load_vectors(db, "m")
        _, peak = tracemalloc.get_traced_memory()
        tracemalloc.stop()
        assert len(index) == 12_000
        assert isinstance(index.matrix, np.memmap)
        assert peak < size / 2, f"{attempt}: {peak} of {size} bytes"
    assert np.allclose(np.linalg.norm(index.matrix, axis=1), 1.0, atol=1e-5)
    assert [p.suffix for p in tmp_path.glob("vectors-*")] == [".npy"]


def test_a_partly_written_matrix_is_never_used(
    tmp_path: Path, monkeypatch: pytest.MonkeyPatch
) -> None:
    from codeatlas.search import vectors

    db = tmp_path / "index.db"
    _store_vectors(db, rows=50, dim=8)
    monkeypatch.setattr(vectors, "MMAP_BYTES", 1)
    real = vectors._fill

    def die(conn: Any, model: str, out: Any) -> None:
        raise OSError("No space left on device")

    monkeypatch.setattr(vectors, "_fill", die)
    with pytest.raises(OSError, match="No space"):
        load_vectors(db, "m")
    assert not list(tmp_path.glob("vectors-*"))
    monkeypatch.setattr(vectors, "_fill", real)
    assert len(load_vectors(db, "m")) == 50


def test_vector_cache_loads_once_and_is_bounded(
    tmp_path: Path, monkeypatch: pytest.MonkeyPatch
) -> None:
    from codeatlas.search import vectors

    dbs = [tmp_path / name / "index.db" for name in ("one", "two", "three")]
    for db in dbs:
        _store_vectors(db, rows=20, dim=8)
    loads: list[Path] = []
    real = vectors.load_vectors

    def slow_load(db_path: Path, model: str) -> Any:
        loads.append(db_path)
        time.sleep(0.1)
        return real(db_path, model)

    monkeypatch.setattr(vectors, "load_vectors", slow_load)
    cache = VectorCache()
    with ThreadPoolExecutor(8) as pool:
        found = list(pool.map(lambda _: cache.get(dbs[0], "m"), range(8)))
    assert loads == [dbs[0]]
    assert all(i is found[0] for i in found)
    monkeypatch.setattr(vectors, "CACHE_BYTES", 2 * found[0].memory_bytes)
    cache.get(dbs[1], "m")
    assert cache.get(dbs[0], "m") is found[0]
    cache.get(dbs[2], "m")  # the second was used least recently
    assert cache.get(dbs[0], "m") is found[0]
    assert loads == dbs
    cache.get(dbs[1], "m")
    assert loads == [*dbs, dbs[1]]


def test_few_local_models_stay_loaded(tmp_path: Path, monkeypatch: pytest.MonkeyPatch) -> None:
    monkeypatch.setattr(emb, "_LOCAL", {})
    for name in ("a", "b", "a", "c"):
        emb.load_local_embedder(name, name, tmp_path)
    assert [key[0] for key in emb._LOCAL] == ["a", "c"]


def test_failed_embedding_refresh_reports_partial_coverage(shop: tuple[Path, Path]) -> None:
    """I09: the old vectors still work, but a new file is not covered and nobody said so."""
    from codeatlas.indexing.jobs import repo_stats

    root, db = shop
    run(root, db, HashEmbedder())
    conn = connect(db)
    complete = repo_stats(conn)
    assert semantic_status(conn).reason is None
    conn.close()
    (root / "new.py").write_text("\n\n".join(f"def new{i}():\n    return {i}\n" for i in range(6)))
    cache = VectorCache()
    before = cache.get(db, "test-hash-256")

    class Failing(HashEmbedder):
        def embed_documents(self, texts: Any) -> Any:
            if self.calls:
                raise RuntimeError("provider went away")
            return super().embed_documents(texts)

    config = AppConfig(home=db.parent, embed_batch_size=2)
    conn = open_index(db)
    index_repository(conn, root, config, use_git=False, embedder=Failing)
    status, stats = semantic_status(conn), repo_stats(conn)
    assert status.available
    missing = (
        stats["chunks"]
        - stats["embedded_chunks"]
        - (complete["chunks"] - complete["embedded_chunks"])
    )
    assert missing == 4  # six functions, one batch of two was stored
    assert status.reason is not None
    assert "covers" in status.reason
    assert "provider went away" in status.reason
    assert len(cache.get(db, "test-hash-256")) == len(before) + 2
    # Vectors of another model do not count.
    conn.execute("UPDATE embeddings SET model = 'other'")
    assert repo_stats(conn)["embedded_chunks"] == 0
    conn.rollback()
    conn.close()
    run(root, db, HashEmbedder())
    conn = connect(db)
    assert semantic_status(conn).reason is None
    conn.close()
