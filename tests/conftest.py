from collections.abc import Iterator
from pathlib import Path

import pytest
from fastapi import FastAPI
from fastapi.testclient import TestClient

from codeatlas.config import AppConfig
from codeatlas.server.app import create_app
from codeatlas.server.security import SESSION_COOKIE

TEST_TOKEN = "test-session-token"


@pytest.fixture
def app(tmp_path: Path) -> FastAPI:
    return create_app(AppConfig(home=tmp_path), session_token=TEST_TOKEN)


@pytest.fixture
def client(app: FastAPI) -> Iterator[TestClient]:
    with TestClient(app, base_url="http://127.0.0.1:8765") as c:
        c.cookies.set(SESSION_COOKIE, TEST_TOKEN)
        yield c


@pytest.fixture
def anon_client(app: FastAPI) -> Iterator[TestClient]:
    with TestClient(app, base_url="http://127.0.0.1:8765") as c:
        yield c
