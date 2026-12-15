from collections.abc import Callable, Iterator
from dataclasses import dataclass
from pathlib import Path

import click
import pytest
from fastapi import FastAPI
from fastapi.testclient import TestClient
from typer.testing import CliRunner, Result

from codeatlas.ai.providers.mock import MockProvider
from codeatlas.cli import app as cli_app
from codeatlas.config import AppConfig
from codeatlas.search.embeddings import _load_fastembed as real_load_fastembed
from codeatlas.server.app import create_app
from codeatlas.server.security import SESSION_COOKIE

TEST_TOKEN = "test-session-token"

# Typer renders errors and help with Rich, whose output depends on the terminal: CI sets
# GITHUB_ACTIONS/FORCE_COLOR, which adds ANSI codes, and a narrow width wraps text inside
# boxes. Pin a plain, wide terminal for every CLI invocation. Rich ignores COLUMNS on a dumb
# terminal unless LINES is also set.
CLI_ENV: dict[str, str | None] = {
    "NO_COLOR": "1",
    "TERM": "dumb",
    "COLUMNS": "200",
    "LINES": "50",
    "FORCE_COLOR": None,
    "PY_COLORS": None,
}

# Rich box-drawing characters, which interleave with text when a message wraps.
_BOX_CHARS = str.maketrans("", "", "".join(chr(c) for c in range(0x2500, 0x2580)))


def normalise_output(text: str) -> str:
    """Strip ANSI styling and box borders, then collapse all whitespace to single spaces."""
    return " ".join(click.unstyle(text).translate(_BOX_CHARS).split())


@dataclass(frozen=True)
class CliResult:
    exit_code: int
    output: str  # normalised: see normalise_output
    raw: Result


CliInvoker = Callable[..., CliResult]


@pytest.fixture(autouse=True)
def isolated_home(
    tmp_path_factory: pytest.TempPathFactory, monkeypatch: pytest.MonkeyPatch
) -> Path:
    """Point ``AppConfig()`` (CLI, dev app) at a temporary home: no test may touch the real
    data directory, and no test may open a browser."""
    home = tmp_path_factory.mktemp("codeatlas-home")
    monkeypatch.setenv("CODEATLAS_HOME", str(home))
    monkeypatch.setenv("CODEATLAS_NO_BROWSER", "1")
    return home


@pytest.fixture(autouse=True, scope="session")
def offline_ai_and_embeddings() -> Iterator[None]:
    """Session-wide (module-scoped app fixtures index before function fixtures run):

    * AI tests use only the Mock provider; keys from the developer's shell never apply.
    * No test downloads an embedding model: fastembed is replaced by the test-only
      ``HashEmbedder``. Tests marked ``slow`` restore the real loader (``real_embedder``).
    """
    from helpers import HashEmbedder

    from codeatlas.search import embeddings

    shared: dict[str, HashEmbedder] = {}

    def load(model_name: str, cache_dir: Path, runtime: object) -> HashEmbedder:
        return shared.setdefault(model_name, HashEmbedder(model_name))

    with pytest.MonkeyPatch.context() as mp:
        mp.setenv("CODEATLAS_MOCK_PROVIDER", "1")
        for name in ("GEMINI_API_KEY", "GROQ_API_KEY", "CODEATLAS_EMBEDDINGS"):
            mp.delenv(name, raising=False)
        mp.setattr(embeddings, "_load_fastembed", load)
        mp.setattr(embeddings, "_LOCAL", {})
        # Never touch the developer's real keyring from tests.
        mp.setenv("PYTHON_KEYRING_BACKEND", "keyring.backends.null.Keyring")
        yield


@pytest.fixture(autouse=True)
def real_embedder(request: pytest.FixtureRequest, monkeypatch: pytest.MonkeyPatch) -> None:
    if not request.node.get_closest_marker("slow"):
        return
    from codeatlas.search import embeddings

    monkeypatch.setattr(embeddings, "_load_fastembed", real_load_fastembed)
    monkeypatch.setattr(embeddings, "_LOCAL", {})


@pytest.fixture
def cli() -> CliInvoker:
    """Invoke the ``codeatlas`` CLI with a pinned terminal and return normalised output."""
    runner = CliRunner()

    def invoke(*args: str) -> CliResult:
        result = runner.invoke(cli_app, list(args), env=CLI_ENV)
        return CliResult(result.exit_code, normalise_output(result.output), result)

    return invoke


@pytest.fixture
def app(tmp_path: Path) -> FastAPI:
    return create_app(AppConfig(home=tmp_path / "home"), session_token=TEST_TOKEN)


@pytest.fixture
def client(app: FastAPI) -> Iterator[TestClient]:
    with TestClient(app, base_url="http://127.0.0.1:8765") as c:
        c.cookies.set(SESSION_COOKIE, TEST_TOKEN)
        yield c


@pytest.fixture
def anon_client(app: FastAPI) -> Iterator[TestClient]:
    with TestClient(app, base_url="http://127.0.0.1:8765") as c:
        yield c


@pytest.fixture
def mock_provider() -> Iterator[MockProvider]:
    """The process-wide Mock provider, empty before and after the test."""
    from codeatlas.ai.providers.mock import MOCK

    MOCK.reset()
    yield MOCK
    MOCK.reset()
