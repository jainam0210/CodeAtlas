"""Settings, providers, language support matrix and AI usage (SPEC §11.1, §15)."""

from __future__ import annotations

from collections import defaultdict
from datetime import date
from typing import Annotated, Any

from fastapi import Query, Request

from codeatlas.ai.consent import DATA_NOTICES
from codeatlas.ai.keys import key_status, mock_enabled
from codeatlas.ai.models import LIVE_PROVIDERS, MODELS, model_options
from codeatlas.config import REPO_ID_PATTERN
from codeatlas.resolve.registry import language_matrix
from codeatlas.search.embeddings import embeddings_disabled
from codeatlas.server.models.common import ProviderName
from codeatlas.server.models.settings import (
    EmbeddingProviderInfo,
    LanguagesResponse,
    ProviderInfo,
    ProvidersResponse,
    Settings,
    SettingsUpdate,
    UsageByDay,
    UsageByProvider,
    UsageByRepo,
    UsageResponse,
    UsageTotals,
)
from codeatlas.server.problems import ProblemError
from codeatlas.server.routers.params import api_router
from codeatlas.server.services import app_db, services
from codeatlas.store import app_store

router = api_router("meta")

#: (provider, supports embeddings, supports structured output)
PROVIDER_FEATURES: tuple[tuple[ProviderName, bool, bool], ...] = (
    ("gemini", True, True),
    ("groq", False, False),
    ("mock", True, True),
)
#: Suggested Gemini embedding model (SPEC D3); the active id lives in settings.
GEMINI_EMBEDDING = "gemini-embedding-2"


@router.get("/settings", summary="Current settings (never contains secrets)")
def get_settings(request: Request) -> Settings:
    with app_db(request) as conn:
        return Settings.model_validate(app_store.get_settings(conn, services(request).config))


@router.put("/settings", summary="Partially update settings")
def put_settings(body: SettingsUpdate, request: Request) -> Settings:
    config = services(request).config
    with app_db(request) as conn:
        current = app_store.get_settings(conn, config)
        patch = body.model_dump(exclude_none=True)
        ai = patch.get("ai", {})
        if not ai.get("disable_provider") and ai.get("provider") == "mock" and not mock_enabled():
            raise ProblemError(
                422,
                "The mock provider is only available in tests (CODEATLAS_MOCK_PROVIDER=1).",
                slug="validation",
            )
        # Validate the merged result before storing anything.
        Settings.model_validate(app_store.merge_settings(current, patch))
        return Settings.model_validate(app_store.put_settings(conn, config, patch))


@router.get("/providers", summary="AI and embedding providers: configured flags and models")
def get_providers(request: Request) -> ProvidersResponse:
    config = services(request).config
    with app_db(request) as conn:
        settings = app_store.get_settings(conn, config)
    models = settings["ai"]["models"]
    live = MODELS.live([name for name in LIVE_PROVIDERS if key_status(name)[0]])
    infos = []
    for name, embeds, structured in PROVIDER_FEATURES:
        if name == "mock" and not mock_enabled():
            continue
        configured, source = key_status(name)
        pair = models[name]
        infos.append(
            ProviderInfo(
                name=name,
                configured=configured,
                key_source=source,
                models=list(dict.fromkeys([pair["answer"], pair["fast"]])),
                default_model=pair["answer"],
                supports_embeddings=embeds,
                supports_structured_output=structured,
                available_models=model_options(config, settings, name, live.get(name)),
                models_source="live" if name in live and live[name].ids is not None else "static",
                models_error=live[name].error if name in live else None,
                data_notice=DATA_NOTICES[name],
            )
        )
    emb = settings["embeddings"]
    gemini_ok, _ = key_status("gemini")
    local_reason_free = not embeddings_disabled()
    return ProvidersResponse(
        providers=infos,
        embeddings=[
            EmbeddingProviderInfo(
                name="local",
                available=local_reason_free,
                models=list(dict.fromkeys([emb["model"], emb["fallback_model"]])),
                external=False,
            ),
            EmbeddingProviderInfo(
                name="gemini",
                available=gemini_ok and local_reason_free,
                models=[emb["model"]] if emb["provider"] == "gemini" else [GEMINI_EMBEDDING],
                external=True,
            ),
        ],
        active_provider=settings["ai"]["provider"],
    )


@router.get("/languages", summary="Language support matrix, generated from the resolver registry")
def get_languages() -> LanguagesResponse:
    return LanguagesResponse.model_validate({"languages": language_matrix()})


@router.get("/usage", summary="AI usage totals per repository, provider and day")
def get_usage(
    request: Request,
    repo_id: Annotated[str | None, Query(pattern=REPO_ID_PATTERN)] = None,
    since: date | None = None,
) -> UsageResponse:
    with app_db(request) as conn:
        rows = app_store.ai_usage_rows(
            conn, repo_id=repo_id, since=since.isoformat() if since else None
        )
    return usage_report(rows, since)


def _totals(rows: list[Any]) -> dict[str, Any]:
    latencies = [r["latency_ms"] for r in rows if r["latency_ms"] is not None and not r["cached"]]
    return {
        "requests": len(rows),
        "cached_requests": sum(1 for r in rows if r["cached"]),
        "failed_requests": sum(1 for r in rows if r["status"] != "ok"),
        "unknown_embedding_input_requests": sum(
            1 for r in rows if r["purpose"] == "embed" and r["input_tokens"] == 0
        ),
        "input_tokens": sum(int(r["input_tokens"]) for r in rows),
        "output_tokens": sum(int(r["output_tokens"]) for r in rows),
        "avg_latency_ms": round(sum(latencies) / len(latencies), 1) if latencies else None,
    }


def usage_report(rows: list[Any], since: date | None) -> UsageResponse:
    by_repo: dict[str | None, list[Any]] = defaultdict(list)
    by_provider: dict[tuple[str, str], list[Any]] = defaultdict(list)
    by_day: dict[tuple[str, str], list[Any]] = defaultdict(list)
    names: dict[str | None, str | None] = {}
    for r in rows:
        by_repo[r["repo_id"]].append(r)
        names[r["repo_id"]] = r["repo_name"]
        by_provider[(r["provider"], r["model"])].append(r)
        by_day[(r["day"], r["provider"])].append(r)
    return UsageResponse(
        since=since,
        totals=UsageTotals(**_totals(rows)),
        by_repo=[
            UsageByRepo(repo_id=k, repo_name=names[k], **_totals(v))
            for k, v in sorted(by_repo.items(), key=lambda kv: kv[0] or "")
        ],
        by_provider=[
            UsageByProvider(provider=p, model=m, **_totals(v))
            for (p, m), v in sorted(by_provider.items())
        ],
        by_day=[
            UsageByDay(day=date.fromisoformat(d), provider=p, **_totals(v))
            for (d, p), v in sorted(by_day.items())
        ],
    )
