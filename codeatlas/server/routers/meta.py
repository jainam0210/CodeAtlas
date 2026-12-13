"""Settings, providers, language support matrix and AI usage (SPEC §11.1, §15)."""

from __future__ import annotations

from datetime import date
from typing import Annotated

from fastapi import Query

from codeatlas.config import REPO_ID_PATTERN
from codeatlas.server.models.settings import (
    LanguagesResponse,
    ProvidersResponse,
    Settings,
    SettingsUpdate,
    UsageResponse,
)
from codeatlas.server.problems import not_implemented
from codeatlas.server.routers.params import api_router

router = api_router("meta")


@router.get("/settings", summary="Current settings (never contains secrets)")
def get_settings() -> Settings:
    raise not_implemented("get_settings", "Phase 1")


@router.put("/settings", summary="Partially update settings")
def put_settings(body: SettingsUpdate) -> Settings:
    raise not_implemented("put_settings", "Phase 1")


@router.get("/providers", summary="AI and embedding providers: configured flags and models")
def get_providers() -> ProvidersResponse:
    raise not_implemented("get_providers", "Phase 2")


@router.get("/languages", summary="Language support matrix, generated from the resolver registry")
def get_languages() -> LanguagesResponse:
    raise not_implemented("get_languages", "Phase 1")


@router.get("/usage", summary="AI usage totals per repository, provider and day")
def get_usage(
    repo_id: Annotated[str | None, Query(pattern=REPO_ID_PATTERN)] = None,
    since: date | None = None,
) -> UsageResponse:
    raise not_implemented("get_usage", "Phase 2")
