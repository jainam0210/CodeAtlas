"""Consent per repository and provider (SPEC §11.2), and what each provider does with data."""

from __future__ import annotations

from datetime import datetime
from typing import Any, cast

from codeatlas.ai.errors import LABELS, NoConsentError
from codeatlas.server.models.ai import ConsentGrant, ConsentStatus
from codeatlas.server.models.common import ProviderName
from codeatlas.store.app_store import RepoRow

#: Shown before consent is given and whenever it is missing.
DATA_NOTICES: dict[str, str] = {
    "gemini": (
        "Selected code excerpts and your question are sent to Google. Requests made with a "
        "free-tier Gemini API key may be used by Google to improve its products, so do not "
        "use a free-tier key for code you may not share."
    ),
    "groq": (
        "Selected code excerpts and your question are sent to Groq and handled under Groq's "
        "own terms."
    ),
    "mock": "The mock provider runs inside CodeAtlas; nothing leaves this machine.",
}


def require_consent(repo: RepoRow, provider: str) -> None:
    """The gate every AI request passes before anything is prepared or sent."""
    if provider in repo.consents:
        return
    name = LABELS.get(provider, provider)
    notice = DATA_NOTICES.get(provider, "")
    if repo.consents:
        others = " and ".join(LABELS.get(p, p) for p in sorted(repo.consents))
        raise NoConsentError(
            f"Consent was given for {others}, but the active provider is {name}. Grant consent "
            f"for {name} first. {notice}"
        )
    raise NoConsentError(
        f"AI consent has not been granted for this repository and {name}. Selected code "
        "excerpts (never the whole repository) are sent to the provider only after consent. "
        f"{notice}"
    )


def consent_granted(repo: RepoRow, settings: dict[str, Any]) -> bool:
    """Whether AI requests pass the consent gate now: a grant for the active provider, or,
    while no provider is selected, any grant."""
    active = settings["ai"].get("provider")
    return active in repo.consents if active else bool(repo.consents)


def consent_status(repo: RepoRow, settings: dict[str, Any]) -> ConsentStatus:
    active = cast("ProviderName | None", settings["ai"].get("provider"))
    detail: str | None = None
    if active is None:
        detail = "No AI provider is selected. Choose one in Settings."
    else:
        try:
            require_consent(repo, active)
        except NoConsentError as exc:
            detail = str(exc)
    return ConsentStatus(
        active_provider=active,
        granted=active is not None and active in repo.consents,
        needs_reconsent=active is not None and active not in repo.consents and bool(repo.consents),
        detail=detail,
        embedding_model_grant=repo.embedding_consent_model,
        grants=[
            ConsentGrant(
                provider=cast(ProviderName, g.provider),
                model=g.model,
                granted_at=datetime.fromisoformat(g.granted_at.replace("Z", "+00:00")),
            )
            for g in repo.consents.values()
        ],
    )
