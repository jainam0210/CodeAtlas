"""Settings, providers, language support matrix and AI usage (SPEC §11.1, §15)."""

from __future__ import annotations

from datetime import date
from typing import Annotated

from fastapi import Query, Request

from codeatlas.config import REPO_ID_PATTERN
from codeatlas.resolve.registry import language_matrix
from codeatlas.server.models.settings import (
    LanguagesResponse,
    ProvidersResponse,
    Settings,
    SettingsUpdate,
    UsageResponse,
)
from codeatlas.server.problems import not_implemented
from codeatlas.server.routers.params import api_router
from codeatlas.server.services import app_db, services
from codeatlas.store import app_store

router = api_router("meta")


@router.get("/settings", summary="Current settings (never contains secrets)")
def get_settings(request: Request) -> Settings:
    with app_db(request) as conn:
        return Settings.model_validate(app_store.get_settings(conn, services(request).config))


@router.put("/settings", summary="Partially update settings")
def put_settings(body: SettingsUpdate, request: Request) -> Settings:
    with app_db(request) as conn:
        current = app_store.get_settings(conn, services(request).config)
        patch = body.model_dump(exclude_none=True)
        # Validate the merged result before storing anything.
        merged = Settings.model_validate(app_store.merge_settings(current, patch))
        app_store.put_settings(conn, services(request).config, patch)
        return merged


@router.get("/providers", summary="AI and embedding providers: configured flags and models")
def get_providers() -> ProvidersResponse:
    raise not_implemented("get_providers", "Phase 2")


@router.get("/languages", summary="Language support matrix, generated from the resolver registry")
def get_languages() -> LanguagesResponse:
    return LanguagesResponse.model_validate({"languages": language_matrix()})


@router.get("/usage", summary="AI usage totals per repository, provider and day")
def get_usage(
    repo_id: Annotated[str | None, Query(pattern=REPO_ID_PATTERN)] = None,
    since: date | None = None,
) -> UsageResponse:
    raise not_implemented("get_usage", "Phase 2")
