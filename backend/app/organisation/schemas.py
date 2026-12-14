"""Schémas du domaine « organisation » (A3.4), sortis de `app/schemas.py`."""

import uuid
from datetime import date

from pydantic import BaseModel, Field, model_validator

from app.core.schemas import NamedRef
from app.identity.schemas import CompanyOut, UserOut
from app.models import (
    AccountType,
    Role,
    Visibility,
)
from app.projects.schemas import ActivityOut


class CrewUserOut(UserOut):
    """Personne de l'équipe d'un projet : le courriel est retiré pour un invité extérieur."""

    email: str | None = None


class CrewMember(BaseModel):
    """Une personne ou une équipe ayant un rôle sur le projet, avec l'origine de ce rôle."""

    assignment_id: uuid.UUID
    #: Sans courriel pour un invité extérieur (R1, 0.2.1)
    user: CrewUserOut | None
    team: NamedRef | None
    account_type: AccountType | None
    company: CompanyOut | None
    expires_on: date | None
    role: Role
    #: « Ce projet », « Programme X », « Portefeuille Y », « Direction Z », « Organisation »
    source: str
    removable: bool
    #: D10 : référent métier du projet (a demandé le projet, contributeur)
    business_referent: bool = False


class CompanyShare(BaseModel):
    company: CompanyOut
    task_ids: list[uuid.UUID]


class CrewOut(BaseModel):
    visibility: Visibility
    can_manage: bool
    members: list[CrewMember]
    companies: list[CompanyShare]


class CrewIn(BaseModel):
    user_id: uuid.UUID | None = None
    team_id: uuid.UUID | None = None
    role: Role

    @model_validator(mode="after")
    def one_principal(self):
        if (self.user_id is None) == (self.team_id is None):
            raise ValueError("Choisissez une personne ou une équipe")
        return self


class InviteIn(BaseModel):
    email: str = Field(min_length=3, max_length=254, pattern=r"^[^@\s]+@[^@\s]+\.[^@\s]+$")
    name: str = Field(min_length=2, max_length=120)
    account_type: AccountType
    company_name: str = Field(min_length=2, max_length=200)
    role: Role
    expires_on: date
    task_ids: list[uuid.UUID] = Field(default_factory=list, max_length=500)


class InviteOut(BaseModel):
    crew: CrewOut
    #: En démonstration seulement : le lien envoyé à la personne invitée
    link: str | None = None


class CompanyTasksIn(BaseModel):
    task_ids: list[uuid.UUID] = Field(max_length=500)


class DirectoryOut(BaseModel):
    people: list[UserOut]
    teams: list[NamedRef]


class PersonOut(BaseModel):
    membership_id: uuid.UUID
    user: UserOut
    account_type: AccountType
    company: CompanyOut | None
    expires_on: date | None
    active: bool
    #: Invitation pas encore prise (1.0.4) : compte neuf jamais ouvert, ou accord attendu d'une
    #: personne déjà inscrite ailleurs ; les deux se montrent pareils, sous le nom saisi
    invited: bool = False
    tenant_role: Role | None
    #: Rôle le plus élevé reçu (organisation, portefeuille, projet, équipe)
    highest_role: Role | None
    projects: int
    seat: str
    #: Nom Windows (1.0.8, dossier réseau) : `jdupont@AD.EXEMPLE.FR`, ou vide
    kerberos_name: str | None = None


class PersonPatch(BaseModel):
    active: bool | None = None
    tenant_role: Role | None = None
    clear_tenant_role: bool = False
    expires_on: date | None = None


class SeatsOut(BaseModel):
    paid: int
    readers: int
    guests: int
    guest_quota: int
    vendors: int
    vendor_quota: int
    inactive: int


class MemberIn(BaseModel):
    """Ajout d'un membre de l'organisation par l'administrateur."""

    email: str = Field(min_length=3, max_length=254, pattern=r"^[^@\s]+@[^@\s]+\.[^@\s]+$")
    name: str = Field(min_length=2, max_length=120)
    title: str | None = Field(default=None, max_length=120)
    tenant_role: Role | None = None


class GlobalActivityOut(ActivityOut):
    project_name: str | None = None
