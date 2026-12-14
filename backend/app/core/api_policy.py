"""Politique des assistants de l'organisation (0.3.3, etudes/oauth-assistants.md § 4) : qui peut
obtenir un accès à l'API, depuis quel réseau, par quelle application. Fonctions pures, appelées
par `auth.token_context`, le serveur d'autorisation (`identity/oauth.py`) et les réglages."""

from __future__ import annotations

import ipaddress
from datetime import date

from sqlalchemy import select
from sqlalchemy.orm import Session

from app.core.config import Settings, get_settings
from app.models import AccountType, Membership, Tenant

#: Politiques de l'organisation (etudes/oauth-assistants.md § 4)
POLICIES = ("off", "internal", "external")
#: Outil interne sans OAuth : jetons personnels courts, en lecture seule
INTERNAL_TOKEN_DAYS = 30


def closed_refusal(tenant: Tenant, settings: Settings | None = None) -> str | None:
    """API fermée pour tout le monde (démonstration, serveur, organisation), ou None."""
    if tenant.is_demo:
        return "API fermée dans la démonstration"
    if not (settings or get_settings()).api_enabled:
        return "API fermée sur ce serveur"
    if tenant.api_policy not in POLICIES[1:]:
        return "API non activée par l'organisation"
    return None


def token_refusal(
    tenant: Tenant,
    membership: Membership | None,
    today: date,
    settings: Settings | None = None,
) -> str | None:
    """Raison pour laquelle un accès de la personne ne vaut pas (aujourd'hui), ou None."""
    closed = closed_refusal(tenant, settings)
    if closed:
        return closed
    if membership is None or membership.account_type != AccountType.member:
        return "Réservée aux membres de l'organisation"
    if not membership.active or membership.assisted_until is not None:
        # Accès retiré, ou accès accompagné (temporaire) : pas de jeton (revue de sécurité)
        return "Accès expiré ou retiré"
    until = membership.api_allowed_until
    if until is None or until < today:
        return "Autorisation de l'administrateur absente ou expirée"
    if membership.api_charter_at is None:
        return "Charte non acceptée"
    return None


def personal_tokens_refusal(tenant: Tenant) -> str | None:
    """Jetons personnels copiés : permis en « outils externes », et en « outils de l'entreprise »
    seulement en mode « outil interne sans OAuth »."""
    if tenant.api_policy == "internal" and not tenant.api_internal_tokens:
        return "Jetons personnels non permis par l'organisation : branchez l'outil par OAuth"
    return None


def networks_of(tenant: Tenant) -> list:
    """Réseaux permis par l'organisation ; une valeur illisible est ignorée (elle est vérifiée
    à l'enregistrement)."""
    nets = []
    for part in (tenant.api_networks or "").replace(";", ",").split(","):
        part = part.strip()
        if part:
            try:
                nets.append(ipaddress.ip_network(part, strict=False))
            except ValueError:
                continue
    return nets


def network_refusal(tenant: Tenant, ip: str | None, required: bool = False) -> str | None:
    """Filtre réseau : l'adresse vue par le serveur (X-Real-IP posé par le frontal) doit être
    dans un réseau de l'organisation. `required` : sans réseau déclaré, refus (outil interne)."""
    nets = networks_of(tenant)
    if not nets:
        return "Réseaux de l'organisation non déclarés" if required else None
    try:
        address = ipaddress.ip_address((ip or "").strip())
    except ValueError:
        return "Accès hors du réseau de l'organisation"
    if any(address in net for net in nets):
        return None
    return "Accès hors du réseau de l'organisation"


def client_refusal(session: Session, tenant: Tenant, client) -> str | None:
    """Application permise par la politique de l'organisation ? (client : OAuthClient)"""
    from app.models import OAuthApproval, OAuthBlock

    if client is None:
        return "Application inconnue"
    if client.owner_tenant_id is not None:
        # Application déclarée : seulement dans l'organisation qui l'a déclarée
        return None if client.owner_tenant_id == tenant.id else "Application inconnue"
    if tenant.api_policy != "external":
        return "Application non autorisée par votre organisation"
    blocked = session.scalar(
        select(OAuthBlock.id).where(
            OAuthBlock.tenant_id == tenant.id, OAuthBlock.client_id == client.id
        )
    )
    if blocked:
        return "Application bloquée par votre organisation"
    # Nom et adresse de retour libres : approuvée par l'administration avant tout consentement
    # (1.0.4, test d'intrusion 0.8.1, M4)
    approved = session.scalar(
        select(OAuthApproval.approved_at).where(
            OAuthApproval.tenant_id == tenant.id, OAuthApproval.client_id == client.id
        )
    )
    if approved is None:
        return PENDING
    return None


#: Application enregistrée seule, pas encore approuvée par l'organisation
PENDING = "Application à faire approuver par l'administration de votre organisation"
