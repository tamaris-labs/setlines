"""Moteur de droits (cahier des charges, section 8 bis). Module pur : aucune requête en base.

Deux axes :
- le type de compte (membre, invité, prestataire) plafonne les rôles et décide de la facturation ;
- les rôles s'attribuent sur un périmètre (organisation, direction, portefeuille, projet) et valent
  pour tout ce qui est en dessous.

La visibilité du projet filtre ensuite les rôles venus d'en haut :
- ouvert : tous les membres lisent ; les rôles hérités s'appliquent ;
- restreint : seuls l'équipe du projet et les pilotes (ou plus) des niveaux supérieurs ;
- confidentiel : seule l'équipe déclarée ; les pilotes au-dessus voient une ligne masquée.
"""

from __future__ import annotations

import uuid
from dataclasses import dataclass, field
from datetime import date

from app.models import AccountType, Role, Scope, Visibility

LEVEL = {Role.reader: 1, Role.contributor: 2, Role.manager: 3, Role.pilot: 4, Role.admin: 5}
CEILING = {
    AccountType.member: Role.admin,
    AccountType.guest: Role.manager,
    AccountType.vendor: Role.contributor,
}
STRICTNESS = {Visibility.open: 0, Visibility.restricted: 1, Visibility.confidential: 2}


def highest(roles) -> Role | None:
    roles = [r for r in roles if r is not None]
    return max(roles, key=LEVEL.__getitem__) if roles else None


def capped(role: Role | None, account_type: AccountType) -> Role | None:
    if role is None:
        return None
    ceiling = CEILING[account_type]
    return ceiling if LEVEL[role] > LEVEL[ceiling] else role


@dataclass(frozen=True)
class Grant:
    scope: Scope
    scope_id: uuid.UUID | None
    role: Role
    via_team: str | None = None  # nom de l'équipe si le rôle est reçu par elle


@dataclass(frozen=True)
class Actor:
    user_id: uuid.UUID
    name: str
    account_type: AccountType
    company_id: uuid.UUID | None = None
    grants: tuple[Grant, ...] = ()
    active: bool = True
    expires_on: date | None = None

    @property
    def is_member(self) -> bool:
        return self.account_type == AccountType.member

    def valid(self, today: date) -> bool:
        return self.active and (self.expires_on is None or self.expires_on >= today)

    def tenant_role(self) -> Role | None:
        """Rôle reçu sur toute l'organisation (membres seulement)."""
        if not self.is_member:
            return None
        return highest(g.role for g in self.grants if g.scope == Scope.tenant)

    @property
    def is_admin(self) -> bool:
        return self.tenant_role() == Role.admin


@dataclass(frozen=True)
class Place:
    """Où se trouve un projet : lui et ses parents, son portefeuille, sa direction et au-dessus."""

    project_ids: tuple[uuid.UUID, ...]  # le projet d'abord, puis ses parents
    portfolio_id: uuid.UUID | None = None
    org_unit_ids: tuple[uuid.UUID, ...] = ()
    visibility: Visibility = Visibility.open  # la plus stricte du projet et de ses parents
    #: Commanditaires du projet et de ses parents (D9) : ils le lisent, montants compris
    sponsor_ids: tuple[uuid.UUID, ...] = ()
    #: Projet terminé ou arrêté (CL, 0.1.20) : lecture seule pour tous
    closed: bool = False


@dataclass(frozen=True)
class Access:
    role: Role | None
    masked: bool = False  # ligne « Projet confidentiel » : montants consolidés, rien d'autre
    account_type: AccountType = AccountType.member
    sources: tuple[Grant, ...] = field(default=())
    #: Commanditaire du projet ou d'un parent (D9) : lecture, montants compris, sans rien modifier
    sponsor: bool = False
    #: Projet clos (CL, 0.1.20) : plus d'écriture, sauf le bilan de clôture et les bénéfices
    closed: bool = False

    def at_least(self, role: Role) -> bool:
        return self.role is not None and LEVEL[self.role] >= LEVEL[role]

    @property
    def can_read(self) -> bool:
        return self.role is not None

    @property
    def can_edit(self) -> bool:
        """Fiche, planning, jalons, risques, météo : le responsable du projet et au-dessus."""
        return self.at_least(Role.manager) and not self.closed

    @property
    def can_update_progress(self) -> bool:
        return self.at_least(Role.contributor) and not self.closed

    @property
    def can_check_milestones(self) -> bool:
        """Cocher un jalon atteint : contributeur membre ou responsable ; pas un prestataire."""
        if self.account_type == AccountType.vendor:
            return False
        return self.at_least(Role.contributor) and not self.closed

    @property
    def oversees(self) -> bool:
        """Lecture de direction (D8) : un rôle de lecteur donné sur toute l'organisation, une
        direction ou un portefeuille (DGS, élus) lit tout ce périmètre, montants compris, sans
        rien modifier ni arbitrer. Les élus votent un budget public."""
        return any(g.role == Role.reader and g.scope != Scope.project for g in self.sources)

    @property
    def can_comment(self) -> bool:
        """Écrire dans les échanges du projet et y demander un point (E15, 0.3.0) : qui fait
        avancer le projet, et les décideurs qui le lisent sans le modifier, élus et DGS en
        public, commanditaire et dirigeant en entreprise (lecture de direction ou
        commanditaire). Rien d'autre ne s'ouvre : fiche, planning et météo restent fermés."""
        if self.closed:
            return False
        if self.can_update_progress:
            return True
        return self.account_type == AccountType.member and (self.oversees or self.sponsor)

    @property
    def can_see_amounts(self) -> bool:
        return self.masked or self.at_least(Role.manager) or self.oversees or self.sponsor

    @property
    def can_see_risks(self) -> bool:
        """Risques et commentaires de météo : les membres qui lisent le projet, et l'invité qui
        le mène (Responsable). Ni prestataire, ni invité lecteur ou contributeur, client par
        exemple (Q3, décision du 17 novembre 2026)."""
        if self.account_type == AccountType.guest:
            return self.at_least(Role.manager)
        return self.can_read and self.account_type != AccountType.vendor

    @property
    def external_view(self) -> bool:
        """Invité qui ne mène pas le projet : il ne lit ni les courriels ni les rôles hérités de
        l'organisation (R1, 0.2.1)."""
        return self.account_type == AccountType.guest and not self.at_least(Role.manager)

    @property
    def can_manage_team(self) -> bool:
        return self.at_least(Role.manager) and not self.closed

    @property
    def can_close_out(self) -> bool:
        """Bilan de clôture et bénéfices : le responsable du projet, même clos (CL)."""
        return self.at_least(Role.manager)

    @property
    def chooses_margin(self) -> bool:
        """Mode de marge d'un projet client (0.5.0, décision du propriétaire du 27/11) : le
        responsable du projet seul, membre de l'organisation ; l'administration et le pilote
        voient la marge sans choisir son mode."""
        return (
            self.account_type == AccountType.member
            and not self.closed
            and any(g.role == Role.manager for g in self.sources)
        )

    @property
    def can_rank(self) -> bool:
        return self.at_least(Role.pilot)

    @property
    def vendor_view(self) -> bool:
        """Un prestataire ne voit que ce qui est confié à son entreprise."""
        return self.account_type == AccountType.vendor


NO_ACCESS = Access(role=None)

# Prestataire sur un projet qu’il lit : le dire, plutôt que « Projet introuvable » (I8, N27)
VENDOR_REFUSAL = "Réservé à l’équipe du projet : un prestataire n’y a pas accès"


def _matches(grant: Grant, place: Place) -> str | None:
    """« project » si le rôle vise le projet ou un parent, « upper » s'il vient d'au-dessus."""
    if grant.scope == Scope.project:
        return "project" if grant.scope_id in place.project_ids else None
    if grant.scope == Scope.tenant:
        return "upper"
    if grant.scope == Scope.portfolio:
        return "upper" if grant.scope_id == place.portfolio_id else None
    if grant.scope == Scope.org_unit:
        return "upper" if grant.scope_id in place.org_unit_ids else None
    return None


def access(actor: Actor, place: Place, today: date) -> Access:
    if not actor.valid(today):
        return NO_ACCESS
    project, upper = [], []
    for grant in actor.grants:
        level = _matches(grant, place)
        if level == "project":
            project.append(grant)
        elif level == "upper" and actor.is_member:
            # Invités et prestataires n'ont de droits que projet par projet
            upper.append(grant)

    visibility = place.visibility
    if visibility == Visibility.open:
        retained = project + upper
        floor = [Role.reader] if actor.is_member else []
    elif visibility == Visibility.restricted:
        # Les pilotes au-dessus, et la lecture de direction de ce périmètre (D8)
        retained = project + [
            g for g in upper if LEVEL[g.role] >= LEVEL[Role.pilot] or g.role == Role.reader
        ]
        floor = []
    else:
        retained = project
        floor = []

    # Le commanditaire lit le projet qu'il porte, quelle que soit sa visibilité (D9)
    sponsor = actor.is_member and actor.user_id in place.sponsor_ids
    if sponsor:
        floor = [*floor, Role.reader]
    role = capped(highest([g.role for g in retained] + floor), actor.account_type)
    if role is not None:
        return Access(
            role=role,
            account_type=actor.account_type,
            sources=tuple(retained),
            sponsor=sponsor,
            closed=place.closed,
        )

    masked = (
        visibility == Visibility.confidential
        and actor.is_member
        and any(LEVEL[g.role] >= LEVEL[Role.pilot] for g in upper)
    )
    return Access(role=None, masked=masked, account_type=actor.account_type)


def strictest(visibilities) -> Visibility:
    return max(visibilities, key=STRICTNESS.__getitem__, default=Visibility.open)


# --- Sièges (proposition de facturation, section 8 bis) ---


class Seat:
    paid = "paid"  # membre avec au moins un rôle de contributeur
    reader = "reader"  # membre en lecture seule : gratuit, illimité
    guest = "guest"
    vendor = "vendor"
    inactive = "inactive"


def seat_of(actor: Actor, today: date) -> str:
    if not actor.valid(today):
        return Seat.inactive
    if actor.account_type == AccountType.guest:
        return Seat.guest
    if actor.account_type == AccountType.vendor:
        return Seat.vendor
    top = highest(g.role for g in actor.grants)
    return Seat.paid if top is not None and LEVEL[top] >= LEVEL[Role.contributor] else Seat.reader
