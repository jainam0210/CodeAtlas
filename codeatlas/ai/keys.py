"""API keys come only from the environment or the OS keyring (SPEC §11.1, D5).

Keys are never logged, stored in settings, exported or sent to the frontend; callers get
only whether a key is configured and where it came from.
"""

from __future__ import annotations

import logging
import os

log = logging.getLogger(__name__)

ENV_VARS = {"gemini": "GEMINI_API_KEY", "groq": "GROQ_API_KEY"}
KEYRING_SERVICE = "codeatlas"
MOCK_ENV = "CODEATLAS_MOCK_PROVIDER"


def mock_enabled() -> bool:
    """The deterministic Mock provider is selectable only in tests and E2E runs."""
    return os.environ.get(MOCK_ENV, "").strip() == "1"


def _keyring_get(provider: str) -> str | None:
    try:
        import keyring

        return keyring.get_password(KEYRING_SERVICE, provider)
    except Exception as exc:  # no backend, locked store, D-Bus errors: treat as absent
        log.debug("keyring lookup for %s failed: %s", provider, type(exc).__name__)
        return None


def find_key(provider: str) -> tuple[str | None, str | None]:
    """``(key, source)`` with source ``'env'`` or ``'keyring'``; ``(None, None)`` if absent."""
    env = ENV_VARS.get(provider)
    if env is None:
        return None, None
    value = os.environ.get(env, "").strip()
    if value:
        return value, "env"
    stored = (_keyring_get(provider) or "").strip()
    if stored:
        return stored, "keyring"
    return None, None


def key_status(provider: str) -> tuple[bool, str | None]:
    """``(configured, source)`` without exposing the key."""
    if provider == "mock":
        return mock_enabled(), None
    key, source = find_key(provider)
    return key is not None, source
