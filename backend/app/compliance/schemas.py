"""Schémas du domaine « compliance » (0.5.3, L12)."""

from __future__ import annotations

import uuid
from datetime import datetime
from typing import Literal

from pydantic import BaseModel, Field

Gate = Literal["launch", "closeout"]
Mode = Literal["warn", "block"]
ScopeKind = Literal["all", "digital", "types"]
State = Literal["todo", "done", "not_applicable"]
Nis2 = Literal["essential", "important", "not_concerned", "unknown"]
Health = Literal["ok", "missing", "blocked"]


class DocumentRef(BaseModel):
    id: uuid.UUID
    filename: str
    url: str


class PointOut(BaseModel):
    item_id: uuid.UUID | None
    label: str
    help: str | None = None
    required: bool
    needs_document: bool
    state: State
    reason: str | None = None
    document: DocumentRef | None = None
    author: str | None = None
    updated_at: datetime | None = None


class ChecklistOut(BaseModel):
    template_id: uuid.UUID | None
    name: str
    gate: Gate | None
    mode: Mode | None
    done: int
    total: int
    missing_required: int
    summary: str
    points: list[PointOut]


class ProjectComplianceOut(BaseModel):
    enabled: bool
    checklists: list[ChecklistOut]
    missing_required: int
    #: Un manque d'une check-list bloquante, à la porte que le projet doit passer ensuite
    health: Health
    can_check: bool
    #: Documents du projet qu'on peut rattacher à un point
    documents: list[DocumentRef] = []


class PointIn(BaseModel):
    state: State
    reason: str | None = Field(default=None, max_length=500)
    attachment_id: uuid.UUID | None = None


class ItemIn(BaseModel):
    id: uuid.UUID | None = None
    label: str = Field(min_length=2, max_length=300)
    help: str | None = Field(default=None, max_length=2000)
    required: bool = True
    needs_document: bool = False


class TemplateIn(BaseModel):
    name: str = Field(min_length=2, max_length=160)
    gate: Gate = "launch"
    mode: Mode = "warn"
    scope: ScopeKind = "all"
    #: Types visés quand la portée vaut « types » (0.9.0) ; ignorés sinon
    type_ids: list[uuid.UUID] = Field(default_factory=list, max_length=200)
    active: bool = True
    items: list[ItemIn] = Field(default_factory=list, max_length=60)


class TemplateCreate(BaseModel):
    #: Clé d'un modèle standard à copier ; sinon `template`
    standard: str | None = None
    template: TemplateIn | None = None


class ItemOut(BaseModel):
    id: uuid.UUID
    label: str
    help: str | None
    required: bool
    needs_document: bool


class TemplateOut(BaseModel):
    id: uuid.UUID
    name: str
    standard: str | None
    gate: Gate
    mode: Mode
    scope: ScopeKind
    #: Types visés quand la portée vaut « types » (0.9.0), vide sinon
    type_ids: list[uuid.UUID] = []
    active: bool
    items: list[ItemOut]


class StandardOut(BaseModel):
    key: str
    name: str
    summary: str
    gate: Gate
    scope: ScopeKind
    points: int
    added: bool


class TypeOut(BaseModel):
    id: uuid.UUID
    name: str
    digital: bool


class PersonOut(BaseModel):
    user_id: uuid.UUID
    name: str
    referent: bool


class SettingsOut(BaseModel):
    enabled: bool
    nis2_status: Nis2
    sector: str
    templates: list[TemplateOut]
    standards: list[StandardOut]
    types: list[TypeOut]
    people: list[PersonOut]


class Nis2In(BaseModel):
    status: Nis2


class IdsIn(BaseModel):
    ids: list[uuid.UUID] = Field(default_factory=list, max_length=500)


class PortfolioProjectOut(BaseModel):
    id: uuid.UUID
    code: str | None = None
    name: str
    health: Health
    #: Check-lists en manque (« AIPD, NIS 2 »)
    templates: list[str]
    missing: int
    gate: Gate | None


class PortfolioComplianceOut(BaseModel):
    enabled: bool
    #: Au moins une check-list active : sinon le bloc n'apparaît pas
    active: bool
    followed: int
    projects: list[PortfolioProjectOut]
