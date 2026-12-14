"""Jeux d'exemple d'une organisation d'essai : les charger et les retirer depuis la console.

Un jeu ne se charge que dans une organisation vide, pour ne jamais se mêler à de vraies données.
Le retirer vide donc tout le contenu de l'organisation ; restent son paramétrage technique (IA,
connexion unique, canaux, boîte de réception, experts), ses vraies personnes, son journal et sa
consommation d'IA, pour qu'on ne remette pas sa limite à zéro en la vidant.
"""

from __future__ import annotations

from importlib import import_module
from typing import Literal

from sqlalchemy import delete, or_, select
from sqlalchemy.orm import Session

from app.core.db import Base
from app.models import (
    Membership,
    OrgUnit,
    Portfolio,
    Project,
    ProjectType,
    RoleAssignment,
    Scope,
    Tenant,
    User,
)

#: Les jeux proposés à un essai, dans l'ordre de la liste. Chacun : libellé, puis la fonction
#: « module:fonction » qui le charge, appelée avec (session, tenant, domain). Un jeu n'est fait que
#: pour les essais : la démonstration publique garde les siens (demo/seed.py et suivants).
DatasetName = Literal[
    "service",
    "commune",
    "commune-enrichie",
    "petite-commune",
    "metropole",
    "entreprise",
    "entreprise-en",
    "artisan",
]
DATASETS: dict[str, tuple[str, str]] = {
    "service": ("Service numérique", "demo.seed_team:load_dataset"),
    "commune": ("Commune", "demo.seed:load_dataset"),
    "commune-enrichie": ("Commune enrichie", "demo.seed_commune_plus:load_dataset"),
    "petite-commune": ("Petite commune", "demo.seed_small_town:load_dataset"),
    "metropole": ("Métropole", "demo.seed_metropole:load_dataset"),
    "entreprise": ("Entreprise", "demo.seed_company:load_dataset"),
    "entreprise-en": ("Entreprise (anglais)", "demo.seed_company_en:load_dataset"),
    "artisan": ("Artisan", "demo.seed_workshop:load_dataset"),
}
DOMAIN_SUFFIX = ".exemple.invalid"

#: Tables gardées quand on vide. Toute autre table d'organisation, future comprise, est vidée.
KEPT = {
    "ai_settings",
    "ai_usage",
    "calendar_feed",
    "channel_hook",
    "expert",
    "expert_document",
    "feedback",
    "login_event",
    "mailbox_setting",
    "membership",
    "role_assignment",
    "sso_identity",
    "sso_provider",
    "user_session",
}


def is_empty(session: Session, tenant: Tenant) -> bool:
    """Ni projet ni structure : rien avec quoi le jeu se mélangerait."""
    return all(
        session.scalars(select(model).where(model.tenant_id == tenant.id)).first() is None
        for model in (Project, OrgUnit, ProjectType)
    )
    # Un portefeuille sans projet (celui créé d'office, D3) ne gêne pas un jeu d'exemple


def load(session: Session, tenant: Tenant, dataset: str) -> None:
    """Charge le jeu. Une erreur en chemin ne laisse pas un jeu à moitié chargé."""
    slug = "".join(c for c in tenant.name.lower() if c.isalnum())[:30] or "prospect"
    domain = f"{slug}{DOMAIN_SUFFIX}"
    try:
        # Le portefeuille vide créé d'office (D3) laisse la place à ceux du jeu
        for empty in session.scalars(select(Portfolio).where(Portfolio.tenant_id == tenant.id)):
            session.delete(empty)
        session.flush()
        module, function = DATASETS[dataset][1].split(":")
        getattr(import_module(module), function)(session, tenant, domain)
        tenant.sample_dataset = dataset
        session.flush()
    except Exception:
        session.rollback()
        clear(session, tenant)
        session.commit()
        raise


def clear(session: Session, tenant: Tenant) -> None:
    """Vide l'organisation. L'appelant efface ensuite les fichiers déposés, après validation."""
    t = tenant.id
    fictional = list(
        session.scalars(
            select(User.id)
            .join(Membership, Membership.user_id == User.id)
            .where(Membership.tenant_id == t, User.email.endswith(DOMAIN_SUFFIX))
        )
    )
    # Une vraie personne garde son rôle sur l'organisation, pas ceux sur les projets disparus
    session.execute(
        delete(RoleAssignment).where(
            RoleAssignment.tenant_id == t,
            or_(RoleAssignment.user_id.in_(fictional), RoleAssignment.scope != Scope.tenant),
        )
    )
    session.execute(
        delete(Membership).where(Membership.tenant_id == t, Membership.user_id.in_(fictional))
    )
    for table in reversed(Base.metadata.sorted_tables):
        if "tenant_id" in table.c and table.name not in KEPT:
            session.execute(table.delete().where(table.c.tenant_id == t))
    for user_id in fictional:
        if session.scalar(select(Membership).where(Membership.user_id == user_id)) is None:
            session.execute(delete(User).where(User.id == user_id))
    tenant.sample_dataset = None
    tenant.plan_milestones = []
    session.flush()
    session.expire_all()
