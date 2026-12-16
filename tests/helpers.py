"""Shared helpers: fixture copies, sandboxed fixture git repositories, index queries."""

from __future__ import annotations

import os
import re
import select
import shutil
import sqlite3
import subprocess
import time
from collections.abc import Iterable, Sequence
from pathlib import Path
from typing import IO, Any

from codeatlas.config import AppConfig
from codeatlas.gitinfo.runner import SANDBOX_FLAGS
from codeatlas.indexing.pipeline import IndexReport, index_repository
from codeatlas.store.index_store import open_index


def read_until(pipe: IO[bytes] | None, text: str, *, timeout: float = 60) -> str:
    """Read ``pipe`` (unbuffered) up to the end of the line with ``text``, or fail after
    ``timeout`` seconds. A blocking read would wait for ever if the text never comes."""
    assert pipe is not None
    deadline = time.monotonic() + timeout
    seen = b""
    while not re.search(re.escape(text.encode()) + rb"[^\n]*\n", seen):
        left = deadline - time.monotonic()
        ready = select.select([pipe], [], [], max(0.0, left))[0]
        data = os.read(pipe.fileno(), 65536) if ready else b""
        if not data:
            why = f"within {timeout:g} s" if not ready else "before the output ended"
            raise AssertionError(f"{text!r} was not printed {why}: {seen.decode()}")
        seen += data
    return seen.decode()


FIXTURES = Path(__file__).resolve().parent / "fixtures" / "repos"

#: Files a commit would drop because of .gitignore rules; recreated in every copy.
_UNCOMMITTABLE: dict[str, dict[str, str]] = {
    "pyshop": {
        ".env": "EXAMPLE_ONLY=1\n",
        "debug.log": "ignored by .gitignore\n",
        "build_output/artifact.py": "IGNORED = True\n",
        "node_modules/leftpad/index.js": "module.exports = () => 'excluded';\n",
    },
    "tsweb": {"dist/bundle.min.js": "var a=1;\n"},
}


def copy_fixture(name: str, dest_parent: Path) -> Path:
    """Copy ``tests/fixtures/repos/<name>`` into ``dest_parent`` and add ignored files."""
    dest = dest_parent / name
    shutil.copytree(FIXTURES / name, dest)
    for rel, text in _UNCOMMITTABLE.get(name, {}).items():
        target = dest / rel
        target.parent.mkdir(parents=True, exist_ok=True)
        target.write_text(text, "utf-8")
    return dest


def git(repo: Path, *args: str, date: str = "2026-01-05T12:00:00Z") -> str:
    """Run git with the SPEC §5.2 sandbox flags, no user or system config, a fixed identity
    and a fixed date. Used only to build fixture repositories in temporary directories."""
    env = {
        "PATH": os.environ.get("PATH", ""),
        "HOME": str(repo),
        "GIT_CONFIG_GLOBAL": os.devnull,
        "GIT_CONFIG_NOSYSTEM": "1",
        "GIT_TERMINAL_PROMPT": "0",
        "GIT_AUTHOR_NAME": "Fixture",
        "GIT_AUTHOR_EMAIL": "fixture@example.invalid",
        "GIT_COMMITTER_NAME": "Fixture",
        "GIT_COMMITTER_EMAIL": "fixture@example.invalid",
        "GIT_AUTHOR_DATE": date,
        "GIT_COMMITTER_DATE": date,
        "LC_ALL": "C",
    }
    proc = subprocess.run(
        [
            "git",
            *SANDBOX_FLAGS,
            "-c",
            "init.defaultBranch=main",
            "-c",
            "commit.gpgsign=false",
            *args,
        ],
        cwd=repo,
        env=env,
        capture_output=True,
        check=True,
        timeout=60,
    )
    return proc.stdout.decode()


def commit_all(repo: Path, message: str, date: str) -> None:
    git(repo, "add", "-A", date=date)
    git(repo, "commit", "-q", "--no-verify", "-m", message, date=date)


def init_git(repo: Path, message: str = "initial", date: str = "2026-01-05T12:00:00Z") -> None:
    git(repo, "init", "-q")
    commit_all(repo, message, date)


def index(
    root: Path, db: Path, *, full: bool = False, config: AppConfig | None = None
) -> IndexReport:
    conn = open_index(db)
    try:
        return index_repository(conn, root, config or AppConfig(home=db.parent), full=full)
    finally:
        conn.close()


def connect(db: Path) -> sqlite3.Connection:
    return open_index(db, read_only=True)


def edges(conn: sqlite3.Connection, types: Iterable[str] | None = None) -> list[dict[str, object]]:
    """Edges with endpoints rendered as names: a file path, a qualified name, an external
    package name, or (unresolved) the name as written."""
    rows = conn.execute(
        """
        SELECT e.type, e.confidence, e.src_kind, e.dst_kind, e.dst_name,
               COALESCE(ss.qualified_name, sf.path),
               COALESCE(ds.qualified_name, df.path, x.name), e.meta_json
        FROM edges e
        LEFT JOIN symbols ss ON e.src_kind = 'symbol' AND ss.id = e.src_id
        LEFT JOIN files sf ON e.src_kind = 'file' AND sf.id = e.src_id
        LEFT JOIN symbols ds ON e.dst_kind = 'symbol' AND ds.id = e.dst_id
        LEFT JOIN files df ON e.dst_kind = 'file' AND df.id = e.dst_id
        LEFT JOIN externals x ON e.dst_kind = 'external' AND x.id = e.dst_id
        """
    ).fetchall()
    wanted = set(types) if types else None
    out = []
    for r in rows:
        if wanted is not None and r[0] not in wanted:
            continue
        out.append(
            {
                "type": r[0],
                "confidence": r[1],
                "src": r[5],
                "dst": r[6] if r[6] is not None else r[4],  # unresolved: the name as written
                "dst_kind": r[3],
                "name": r[4],
                "meta": r[7],
            }
        )
    return out


def edge_set(conn: sqlite3.Connection, types: Iterable[str] | None = None) -> set[tuple[str, ...]]:
    return {
        (str(e["type"]), str(e["src"]), str(e["dst"]), str(e["confidence"]))
        for e in edges(conn, types)
    }


class HashEmbedder:
    """Test-only embedder: a deterministic bag of split identifiers hashed into 256 buckets.

    Stands in for fastembed in tests so no model is downloaded (CLAUDE.md §3: fixtures and
    test doubles only). Texts sharing identifiers get similar vectors, which is enough to
    exercise caching, ranking and fusion.
    """

    external = False

    def __init__(self, model_id: str = "test-hash-256", dim: int = 256) -> None:
        self._model_id = model_id
        self.dim = dim
        self.calls: list[int] = []  # batch sizes, to assert what was (not) re-embedded

    @property
    def model_id(self) -> str:
        return self._model_id

    def _vector(self, text: str) -> Any:
        import hashlib
        import re

        import numpy as np

        from codeatlas.indexing.chunking import split_identifier

        vec = np.zeros(self.dim, dtype=np.float32)
        for word in re.findall(r"[A-Za-z_][A-Za-z0-9_]*", text):
            for part in {word.lower(), *split_identifier(word)}:
                digest = hashlib.blake2b(part.encode(), digest_size=4).digest()
                vec[int.from_bytes(digest, "little") % self.dim] += 1.0
        norm = float(np.linalg.norm(vec))
        return vec / norm if norm else vec

    def embed_documents(self, texts: Sequence[str]) -> Any:
        import numpy as np

        self.calls.append(len(texts))
        return np.vstack([self._vector(t) for t in texts]).astype(np.float32)

    def embed_query(self, text: str) -> Any:
        return self._vector(text)
