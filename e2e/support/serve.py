"""Serve the Playwright build from its temporary directory."""

import os
from pathlib import Path

from fastapi import FastAPI

from codeatlas.server.app import create_app


def app() -> FastAPI:
    return create_app(
        session_token=os.environ["CODEATLAS_SESSION_TOKEN"],
        static_dir=Path(os.environ["CODEATLAS_E2E_STATIC"]),
    )
