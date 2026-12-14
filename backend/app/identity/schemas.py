"""Schémas du domaine « identity » (A3.4), sortis de `app/schemas.py`."""

import uuid
from datetime import date, datetime
from typing import Literal

from pydantic import BaseModel, ConfigDict, Field

from app.models import (
    AccountType,
    CompanyKind,
    Role,
)

# --- Comptes, droits, équipage (section 8 bis) ---


class CompanyOut(BaseModel):
    model_config = ConfigDict(from_attributes=True)

    id: uuid.UUID
    name: str
    kind: CompanyKind


class UserOut(BaseModel):
    model_config = ConfigDict(from_attributes=True)

    id: uuid.UUID
    name: str
    email: str
    title: str | None


class OrganisationOut(BaseModel):
    id: uuid.UUID
    name: str
    current: bool


class OrganisationSwitch(BaseModel):
    tenant_id: uuid.UUID


class AssistedBrief(BaseModel):
    name: str
    until: datetime


class MeOut(BaseModel):
    user: UserOut
    tenant: str
    account_type: AccountType
    company: CompanyOut | None
    expires_on: date | None
    tenant_role: Role | None
    #: Rôle le plus élevé reçu, quelle que soit sa portée (organisation, direction, projet,
    #: équipe) : il choisit le menu et l'écran d'accueil, jamais un droit
    top_role: Role | None = None
    is_admin: bool
    is_member: bool
    #: Peut ouvrir Arbitrage (pilote ou administrateur)
    can_arbitrate: bool = False
    #: Ouvrir Arbitrage en lecture et simulation : pilotes et responsables d'équipe (E12)
    can_read_peak: bool = False
    #: Comités de portefeuille (E4) : direction (organisation, direction) et pilotes
    can_read_committees: bool = False
    #: Membre d'au moins une équipe (0.1.8) : la page Équipes lui est proposée
    in_team: bool = False
    #: Demandeur d'au moins une demande en cours (N41, 0.2.4) : « Demandes » dans la barre du bas
    has_open_requests: bool = False
    #: Gère ou lit les marchés, ou lit un projet passé sur un marché (P7, 0.6.5) : Achats au menu
    reads_procurement: bool = False
    #: Compétences saisies pour la personne (P7, 0.6.5) : Compétences au menu d'un contributeur
    has_skills: bool = False
    demo: bool
    #: Organisation de démonstration (partagée) ; `demo` dit seulement que le serveur offre la
    #: démonstration, à côté peut-être de vraies organisations (audit du 16 novembre 2026)
    demo_organisation: bool = False
    #: Opérateur de la plateforme (console des organisations)
    platform_admin: bool = False
    #: Auditeur de la console (lot AU3) : lecture seule
    platform_read_only: bool = False
    #: Modules masqués par l'organisation (préréglage Équipe, Structure ou Portefeuille)
    hidden_modules: list[str] = []
    #: Discussions de l'organisation (lot DK) : « internal », ou « delegated » à un outil
    discussion_mode: str = "internal"
    discussion_tool: str | None = None
    #: Organisations où la personne peut se connecter (plus d'une : elle peut en changer)
    organisations: list[OrganisationOut] = []
    #: Secteur et devise de l'organisation (lot PB, rc.20) : vocabulaire et affichage des montants
    sector: str = "public"
    currency: str = "EUR"
    #: Style proposé par l'organisation (0.1.2) ; vide : celui de l'application
    proposed_style: Literal["registre", "pilotage", "editorial", "tech"] | None = None
    #: Second facteur (lot EK) : actif sur le compte ; administration fermée faute de second facteur
    second_factor_enabled: bool = False
    second_factor_due: bool = False
    #: Double facteur exigé de toute l'organisation, à poser avant tout autre écran (0.2.6, S2)
    second_factor_enroll_due: bool = False
    #: Accès accompagné temporaire (0.2.6, G13) : fin du sien, et pour l'administration, ceux
    #: en cours dans l'organisation (nom, fin)
    assisted_until: datetime | None = None
    assisted_open: list[AssistedBrief] = []
    #: Langue enregistrée dans le compte (lot LA, rc.21) ; vide : celle du navigateur. Toujours
    #: vide en démonstration, où un profil sert à plusieurs visiteurs.
    language: Literal["fr", "en"] | None = None
    #: Heures sans activité avant la fermeture de la session (RGAA 13.1, 0.9.2) : l'interface
    #: prévient avant ; 0 : sans limite
    session_idle_hours: int = 12


class LanguageIn(BaseModel):
    language: Literal["fr", "en"]


class LoginIn(BaseModel):
    email: str = Field(min_length=3, max_length=254)
    #: Langue de la page de connexion (lot LB) : celle du courriel si le compte n'en a pas
    lang: Literal["fr", "en"] | None = None


class LoginSent(BaseModel):
    sent: bool = True
    #: En démonstration seulement : le lien, pour se connecter sans messagerie
    link: str | None = None


class PersonaOut(BaseModel):
    user: UserOut
    account_type: AccountType
    company: str | None
    summary: str
    #: Organisation de démonstration et son préréglage (Équipe, Structure, Portefeuille)
    organisation: str | None = None
    preset: str | None = None
    #: Profil recommandé à l'entrée de la démonstration : ce qu'il permet de voir
    recommended: str | None = None
    #: Groupe « formation » : stagiaires d'un binôme, avec le projet qu'ils montent
    group: str | None = None
    practice: str | None = None
    #: Langue de l'organisation de démonstration (« en » pour le jumeau anglais, rc.20) :
    #: l'écran de connexion ne montre que celles de la langue choisie
    lang: str = "fr"


class DemoLoginIn(BaseModel):
    user_id: uuid.UUID
