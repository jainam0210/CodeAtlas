"""Which models each provider offers (for the model dropdown).

The provider's models API says what the key can call; the curated free-tier list in
``AppConfig.ai_free_tier_models`` says what is worth offering. The result is their
intersection, or the curated list alone when the API cannot be asked (no key, offline).
The models in use are always included, so a saved choice never disappears from the list.
Asking sends the API key and nothing about any repository.
"""

from __future__ import annotations

import threading
import time
from collections.abc import Callable
from concurrent.futures import ThreadPoolExecutor
from dataclasses import dataclass
from typing import Any

from codeatlas.ai.budget import context_budget
from codeatlas.ai.client import provider_instance
from codeatlas.ai.errors import AiError
from codeatlas.config import AppConfig
from codeatlas.server.models.settings import ModelOption

LIST_TIMEOUT_S = 5.0
TTL_S = 3600.0
#: A failed lookup is retried sooner than a good list expires.
ERROR_TTL_S = 60.0
LIVE_PROVIDERS = ("gemini", "groq")

clock: Callable[[], float] = time.monotonic


@dataclass(frozen=True, slots=True)
class LiveModels:
    ids: frozenset[str] | None  # None: could not be determined
    error: str | None = None


class ModelDirectory:
    """Caches each provider's model list for this process."""

    def __init__(self) -> None:
        self._lock = threading.Lock()
        self._items: dict[str, tuple[float, LiveModels]] = {}

    def clear(self) -> None:
        with self._lock:
            self._items.clear()

    def _fetch(self, name: str) -> LiveModels:
        try:
            provider: Any = provider_instance(name)
            return LiveModels(frozenset(provider.list_models(LIST_TIMEOUT_S)))
        except AiError as exc:
            return LiveModels(None, str(exc))

    def live(self, names: list[str]) -> dict[str, LiveModels]:
        """The models each of ``names`` lists now; expired entries are fetched in parallel."""
        now = clock()
        with self._lock:
            fresh = {n: item for n in names if (item := self._items.get(n)) and item[0] > now}
        missing = [n for n in names if n not in fresh]
        out = {n: item[1] for n, item in fresh.items()}
        if missing:
            with ThreadPoolExecutor(max_workers=len(missing)) as pool:
                for name, found in zip(missing, pool.map(self._fetch, missing), strict=True):
                    out[name] = found
                    ttl = ERROR_TTL_S if found.ids is None else TTL_S
                    with self._lock:
                        self._items[name] = (now + ttl, found)
        return out


MODELS = ModelDirectory()


def model_options(
    config: AppConfig, settings: dict[str, Any], name: str, live: LiveModels | None
) -> list[ModelOption]:
    """Free-tier models first, then any other model currently selected for ``name``."""
    ids = live.ids if live is not None else None
    free = config.ai_free_tier_models.get(name, ())
    pair = settings["ai"]["models"][name]
    offered = [m for m in free if ids is None or m in ids]
    selected = [m for m in (pair["answer"], pair["fast"]) if m not in offered]

    def budget(model: str) -> int:
        models = settings["ai"]["models"] | {name: {"answer": model, "fast": model}}
        return context_budget({"ai": settings["ai"] | {"provider": name, "models": models}})

    return [
        ModelOption(
            id=m,
            free_tier=m in free,
            available=None if ids is None else m in ids,
            context_token_budget=budget(m),
        )
        for m in dict.fromkeys([*offered, *selected])
    ]
