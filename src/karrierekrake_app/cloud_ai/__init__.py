"""Cloud-AI system of the phone app: the only AI on the phone, with the user's own key and revocable consent.

The phone talks to the shared core (``core.cloud_ai``, ``core.cover_quality``) only through this package.
``CloudAi`` is what the app services use (``contracts.CloudAssist``); the settings screen uses the re-exported names
below. Nothing leaves the phone without consent: ``core.cloud_ai.active_settings`` returns None until the user agreed.
"""
from __future__ import annotations

from dataclasses import replace

from core import cloud_ai as _core
from core.cloud_ai import (
    CONSENT_VERSION,
    PROVIDERS,
    CloudAiError,
    CloudAiSettings,
    list_models,
    load_api_key,
    load_settings,
    save_settings,
    store_api_key,
)

__all__ = ["CONSENT_VERSION", "PROVIDERS", "CloudAiError", "CloudAiSettings", "CloudAi", "consent_given",
           "list_models", "load_api_key", "load_settings", "save_settings", "store_api_key"]


def consent_given(settings: CloudAiSettings) -> bool:
    return settings.consent_version >= CONSENT_VERSION


class CloudAi:
    """State, consent and the cover-letter refinement, read fresh from the stored settings on every call."""

    def state(self, task: str = "cover") -> str:
        """'off' (not set up for this task), 'needs_consent' (set up, not yet agreed) or 'on'."""
        settings = _core.load_settings()
        if not (settings.provider and settings.model and settings.uses(task) and _core.load_api_key(settings.provider)):
            return "off"
        return "on" if settings.consent_version >= _core.CONSENT_VERSION else "needs_consent"

    def provider_label(self) -> str:
        provider = _core.PROVIDERS.get(_core.load_settings().provider)
        return provider.label if provider else ""

    def set_consent(self, agreed: bool) -> None:
        """Record or withdraw consent. Withdrawing stops every transfer at once; key and choices stay."""
        _core.save_settings(replace(_core.load_settings(), consent_version=_core.CONSENT_VERSION if agreed else 0))

    def refine_cover(self, job, config) -> str:
        """The cloud model's version of the checked letter, or '' (not set up, no consent, failed check)."""
        if _core.active_settings("cover") is None:
            return ""
        from core.cover_quality import rewrite_cover_letter

        rewrite = rewrite_cover_letter(job, config)
        if getattr(rewrite, "ok", False) and getattr(rewrite, "text", ""):
            return rewrite.text
        return ""
