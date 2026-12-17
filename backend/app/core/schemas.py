"""Schémas du domaine « core » (A3.4), sortis de `app/schemas.py`."""

import uuid
from typing import Annotated

from pydantic import BaseModel

from app.core.described import one_of
from app.models import (
    Role,
    Scope,
)


class NamedRef(BaseModel):
    id: uuid.UUID
    name: str


class CodedRef(NamedRef):
    """Objet cité avec son code lisible (1.2.1, codes partout)."""

    code: str | None = None


class PortfolioRef(NamedRef):
    org_unit: NamedRef | None
    #: Code lisible du portefeuille (PF-3, 1.2.1)
    code: str | None = None


class ThemeRef(BaseModel):
    id: uuid.UUID
    name: str
    is_primary: bool
    icon: str | None = None


class AccessOut(BaseModel):
    """Ce que la personne connectée peut faire sur ce projet : l'interface s'y adapte."""

    role: Role | None
    can_edit: bool
    can_update_progress: bool
    can_check_milestones: bool
    can_see_amounts: bool
    can_see_risks: bool
    can_manage_team: bool
    can_rank: bool
    vendor_view: bool
    #: D10 : a demandé ce projet et le suit en contributeur (budget lu, échanges écrits)
    business_referent: bool = False
    #: Clôture qui fige (CL, 0.1.20) : projet terminé ou arrêté, en lecture seule ; qui le rouvre
    closed: bool = False
    can_reopen: bool = False
    can_close_out: bool = False
    #: Écrire dans les échanges du projet et y demander un point (E15, 0.3.0)
    can_comment: bool = False
    #: Choisir le mode de marge d'un projet client (0.5.0) : le responsable du projet seul
    chooses_margin: bool = False


class Meta(BaseModel):
    tenant: str
    #: public : investissement / fonctionnement, TTC ; private : CAPEX / OPEX, HT
    sector: Annotated[str, one_of("public", "private")] = "public"
    #: Devise d'affichage (lot PB) ; libellé de l'axe des entités : Direction, ou Entité (privé)
    currency: str = "EUR"
    unit_label: str = "Direction"
    org_units: list[NamedRef]
    portfolios: list[PortfolioRef]
    types: list[NamedRef]
    themes: list[NamedRef]
    #: Exercice affiché (0.2.1, C2) : le même pour toute l'organisation, quel que soit le profil
    fiscal_year: int | None = None


class Health(BaseModel):
    status: str
    database: str
    version: str
    #: Commit de l'image servie : rattacher une recette ou une anomalie à un build précis
    build: str = "dev"


class ScopeRef(BaseModel):
    scope: Scope
    scope_id: uuid.UUID | None
