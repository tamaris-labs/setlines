"""Réglages de l'IA d'une organisation : fournisseur, modèle, clé chiffrée.

La clé d'un fournisseur est chiffrée en base (Fernet, clé dérivée de SETLINE_SECRET_KEY) et n'est
jamais renvoyée par l'API. Sans réglage d'organisation, la configuration de l'installation
(variables SETLINE_AI_*) s'applique ; sans fournisseur, l'IA est simplement absente.
"""

from __future__ import annotations

import logging
from dataclasses import dataclass

from sqlalchemy import select
from sqlalchemy.orm import Session

from app.ai.providers import (
    ANTHROPIC_URL,
    DEFAULT_MODELS,
    AnthropicProvider,
    OpenAICompatibleProvider,
    Provider,
)
from app.core.config import Settings
from app.core.crypto import SecretMissing, decrypt, encrypt  # noqa: F401 (réexportés)
from app.core.outbound import Forbidden
from app.core.outbound import check as check_url
from app.models import AiSettings, Tenant

PROVIDERS = ("none", "anthropic", "openai")
LABELS = {
    "none": "Aucune IA",
    "anthropic": "Anthropic (Claude)",
    "openai": "API compatible OpenAI",
}


@dataclass
class Resolved:
    """Configuration effective pour une organisation."""

    source: str  # « organisation » ou « installation »
    enabled: bool
    provider: str
    base_url: str | None
    model: str | None
    api_key: str | None
    web_search: bool = False

    @property
    def web_ready(self) -> bool:
        """Recherche web proposée : réglée, et seulement chez Anthropic (outil exécuté chez lui)."""
        return self.ready and self.provider == "anthropic" and self.web_search

    @property
    def ready(self) -> bool:
        if not self.enabled or self.provider == "none":
            return False
        if self.provider == "anthropic":
            return bool(self.api_key)
        return bool(self.base_url)  # un modèle local peut se passer de clé

    @property
    def model_or_default(self) -> str:
        return self.model or DEFAULT_MODELS.get(self.provider, "")


def row_of(session: Session, tenant_id) -> AiSettings | None:
    return session.scalar(select(AiSettings).where(AiSettings.tenant_id == tenant_id))


def _demo_model(settings: Settings) -> str | None:
    """Démonstration : modèle choisi depuis la console (#199), relu à chaque question."""
    if not settings.demo_login:
        return None
    from app.identity.demo_access import (
        demo_model,  # import local : demo_access dépend de app.core.auth
    )

    return demo_model(settings)


def resolve(session: Session, settings: Settings, tenant_id) -> Resolved:
    row = row_of(session, tenant_id)
    if row is not None:
        return Resolved(
            source="organisation",
            enabled=row.enabled,
            provider=row.provider,
            base_url=row.base_url,
            model=row.model,
            api_key=decrypt(settings, row.api_key_enc) if row.api_key_enc else None,
            web_search=bool(row.web_search),
        )
    provider = settings.ai_provider if settings.ai_provider in PROVIDERS else "none"
    # L'IA de la plateforme se paie par l'opérateur : il l'ouvre et la borne par organisation
    limit = session.scalar(select(Tenant.ai_monthly_questions).where(Tenant.id == tenant_id))
    if limit == 0 or (settings.ai_platform_requires_grant and limit is None):
        provider = "none"
    return Resolved(
        source="installation",
        enabled=provider != "none",
        provider=provider,
        base_url=settings.ai_base_url,
        model=_demo_model(settings) or settings.ai_model,
        api_key=settings.ai_api_key,
        web_search=settings.ai_web_search,
    )


def build(resolved: Resolved, settings: Settings) -> Provider | None:
    if not resolved.ready:
        return None
    if resolved.source == "organisation" and resolved.base_url:
        # Adresse choisie par une organisation : contrôlée avant tout appel (audit T-07)
        try:
            check_url(settings, resolved.base_url)
        except Forbidden as error:
            logging.getLogger("setline.ai").warning("IA désactivée : %s", error)
            return None
    if resolved.provider == "anthropic":
        return AnthropicProvider(
            api_key=resolved.api_key or "",
            model=resolved.model_or_default,
            base_url=resolved.base_url or ANTHROPIC_URL,
            timeout=settings.ai_timeout,
            settings=settings,
            operator=resolved.source != "organisation",
        )
    return OpenAICompatibleProvider(
        base_url=resolved.base_url or "",
        model=resolved.model_or_default,
        api_key=resolved.api_key,
        timeout=settings.ai_timeout,
        settings=settings,
        operator=resolved.source != "organisation",
    )
