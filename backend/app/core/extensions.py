"""Points d'extension du socle (0.6.0, lot 1) : la version Pro s'y inscrit, le socle les appelle.

Le socle ne connaît pas `app.pro` : il ne l'importe jamais (`scripts/structure.py imports`). Au
démarrage, `load_pro()` charge `app.pro` s'il est présent dans l'image et lui laisse inscrire ses
routes, ses travaux de nuit, ses outils MCP, ses jeux de démonstration et la lecture de la
licence. Sans `app.pro` (image du socle), tous les registres restent vides et `licence_allows`
répond non : le socle se construit, se teste et démarre sans rien de la Pro.

Ce que la Pro ajoute ne remplace rien du socle : une route Pro absente répond 404 « introuvable »,
un outil Pro absent disparaît de la liste, une donnée apportée par un connecteur reste lisible.
"""

from __future__ import annotations

import importlib
import logging
from collections.abc import Callable
from dataclasses import dataclass, field
from typing import Any

log = logging.getLogger("setline.extensions")

#: Fonctions Pro qu'une licence ouvre (clés des modules Pro de `organisation/modules.py`, plus
#: l'écriture par l'API publique)
FEATURES: frozenset[str] = frozenset(
    {
        "api_write",  # écriture par l'API publique et propose_changes (MCP)
        "code_link",  # lien avec le dépôt de code
        "absence_feed",  # flux iCal des absences relu chaque nuit
        "skills",  # compétences
        "entity_margin",  # chiffre d'affaires et marge consolidés par entité
        "pptx",  # export PowerPoint
        "ai_actions",  # gestes de l'assistant (propositions validées)
        "scim",  # comptes et groupes poussés par l'annuaire (SCIM 2.0, 0.6.1)
        "deputy",  # suppléance déclarée pendant une absence (0.6.1)
        "webhooks",  # événements envoyés aux outils de l'organisation (0.6.1)
        "scheduled_reports",  # envoi mensuel du tableau de bord ou du dossier (0.6.3)
        "org_groups",  # mutualisation : groupes d'organisations, panorama de la tête (0.6.4)
        "scale_capacity",  # répartition de la capacité d'un incrément à l'échelle (0.6.7)
        "scale_dependencies",  # dépendances entre features d'un incrément (0.6.8)
        "scale_priority",  # notes et priorité des features (WSJF, 0.6.8)
        "documents_m365",  # SharePoint et OneDrive, stockage des fichiers des projets (1.0.3)
        "documents_google",  # Google Drive, stockage des fichiers des projets (1.0.7)
    }
)

#: Vérifie une fonction pour une organisation : (fonction, `Tenant` lié à sa session) -> bool
LicenceCheck = Callable[[str, Any], bool]


@dataclass
class Registry:
    """Ce que la Pro a inscrit. Vide dans l'image du socle."""

    #: Routeurs FastAPI à inclure dans l'application
    routers: list[Any] = field(default_factory=list)
    #: Travaux de nuit : nom → « module:fonction(session, settings, today) -> int »
    nightly: dict[str, str] = field(default_factory=dict)
    #: Travaux de fond, chaque minute : nom → « module:fonction(session, settings) -> int »
    background: dict[str, str] = field(default_factory=dict)
    #: Outils MCP : (définition, fonction, sorte) comme `publicapi/outils.TOOLS`
    mcp_tools: list[Any] = field(default_factory=list)
    #: Jeux de démonstration : fonction(session, today) -> vrai si elle a ajouté quelque chose
    demo: dict[str, Callable[..., Any]] = field(default_factory=dict)
    #: Outils de proposition de l'assistant : fonction(ctx) -> liste de définitions
    proposal_tools: Callable[[Any], list[Any]] | None = None
    #: Exécute un outil de proposition : fonction(ctx, nom, arguments) -> résultat, ou None
    run_proposal: Callable[[Any, str, dict], Any] | None = None
    #: Lecture de la licence
    licence: LicenceCheck | None = None
    #: Fonctions ou objets que le socle appelle par leur nom, s'il y en a un (capacité par
    #: compétence…, client Graph des fichiers en 1.0.3)
    hooks: dict[str, Any] = field(default_factory=dict)
    #: Vrai une fois `app.pro` chargé
    present: bool = False


REGISTRY = Registry()


def load_pro() -> bool:
    """Charge `app.pro` s'il est dans l'image ; vrai s'il s'est inscrit. Idempotent."""
    if REGISTRY.present:
        return True
    try:
        pro = importlib.import_module("app.pro")
    except ModuleNotFoundError as exc:
        if exc.name not in ("app.pro",):
            raise  # une dépendance manquante de la Pro n'est pas une image du socle
        return False
    pro.register(REGISTRY)
    REGISTRY.present = True
    log.info("Version Pro chargée")
    return True


def pro_present() -> bool:
    return REGISTRY.present


def licence_allows(feature: str, tenant: Any) -> bool:
    """La licence ouvre-t-elle cette fonction Pro pour cette organisation ? Sans `app.pro` ou
    sans licence valide : non. Le socle ne demande jamais rien d'autre que ce oui ou ce non."""
    if feature not in FEATURES:
        raise ValueError(f"Fonction Pro inconnue : {feature}")
    check = REGISTRY.licence
    if check is None:
        return False
    try:
        return bool(check(feature, tenant))
    except Exception:  # noqa: BLE001 - une licence illisible n'ouvre rien et ne casse rien
        log.exception("Lecture de la licence en échec")
        return False


def proposal_tools(ctx: Any) -> list[Any]:
    """Outils de proposition de l'assistant permis à cette personne : vide sans la Pro ou sans
    licence (au socle, l'assistant répond, cherche et cite)."""
    if REGISTRY.proposal_tools is None:
        return []
    if not licence_allows("ai_actions", ctx.tenant):
        return []
    return REGISTRY.proposal_tools(ctx)


def hook(name: str) -> Callable[..., Any] | None:
    """Fonction Pro inscrite sous ce nom, ou None (image du socle)."""
    return REGISTRY.hooks.get(name)
