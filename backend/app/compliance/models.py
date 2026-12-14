"""Modèles du domaine « compliance » (0.5.3, L12) : check-lists de conformité par projet.

Un modèle (`ComplianceTemplate`) est réglé par l'administration : ses points, sa porte (lancement
ou clôture), son mode en cas de manque (avertir ou bloquer) et sa portée : tous les projets, les
projets numériques (types cochés « numérique »), ou des types choisis (0.9.0,
`ComplianceTemplateType`). Sur un projet, chaque point coché garde son libellé et
le nom de son modèle figés (`ProjectCompliance`) : un modèle changé ne réécrit pas l'historique.
"""

import uuid
from datetime import datetime

from sqlalchemy import Boolean, DateTime, ForeignKey, Integer, String, Text, UniqueConstraint
from sqlalchemy.orm import Mapped, mapped_column, relationship

from app.core.db import Base
from app.core.models import _now, _tenant, _uuid

GATES = ("launch", "closeout")
MODES = ("warn", "block")
SCOPES = ("all", "digital", "types")
STATES = ("todo", "done", "not_applicable")
NIS2 = ("essential", "important", "not_concerned", "unknown")


class ComplianceTemplate(Base):
    __tablename__ = "compliance_template"

    id: Mapped[uuid.UUID] = _uuid()
    tenant_id: Mapped[uuid.UUID] = _tenant()
    name: Mapped[str] = mapped_column(String(160))
    #: Clé du modèle standard d'origine (« aipd », « nis2 »…), vide pour une check-list créée
    standard: Mapped[str | None] = mapped_column(String(40))
    gate: Mapped[str] = mapped_column(String(10), default="launch")
    mode: Mapped[str] = mapped_column(String(10), default="warn")
    scope: Mapped[str] = mapped_column(String(10), default="all")
    active: Mapped[bool] = mapped_column(Boolean, default=True)
    position: Mapped[int] = mapped_column(Integer, default=0)
    created_at: Mapped[datetime] = mapped_column(DateTime(timezone=True), default=_now)

    items: Mapped[list["ComplianceItem"]] = relationship(
        cascade="all, delete-orphan", order_by="ComplianceItem.position"
    )
    #: Types visés quand la portée vaut « types » (0.9.0)
    type_links: Mapped[list["ComplianceTemplateType"]] = relationship(cascade="all, delete-orphan")

    @property
    def type_ids(self) -> set[uuid.UUID]:
        return {link.project_type_id for link in self.type_links}


class ComplianceTemplateType(Base):
    """Un type de projet visé par une check-list de portée « types choisis » (0.9.0). Un type
    cité ici compte comme utilisé : sa suppression est refusée (`setup.value_in_use`), on le
    renomme. La cascade de la clé ne joue qu'à l'effacement de l'organisation."""

    __tablename__ = "compliance_template_type"
    __table_args__ = (UniqueConstraint("template_id", "project_type_id"),)

    id: Mapped[uuid.UUID] = _uuid()
    tenant_id: Mapped[uuid.UUID] = _tenant()
    template_id: Mapped[uuid.UUID] = mapped_column(
        ForeignKey("compliance_template.id", ondelete="CASCADE"), index=True
    )
    project_type_id: Mapped[uuid.UUID] = mapped_column(
        ForeignKey("project_type.id", ondelete="CASCADE"), index=True
    )


class ComplianceItem(Base):
    __tablename__ = "compliance_item"

    id: Mapped[uuid.UUID] = _uuid()
    tenant_id: Mapped[uuid.UUID] = _tenant()
    template_id: Mapped[uuid.UUID] = mapped_column(
        ForeignKey("compliance_template.id", ondelete="CASCADE"), index=True
    )
    label: Mapped[str] = mapped_column(String(300))
    help: Mapped[str | None] = mapped_column(Text)
    required: Mapped[bool] = mapped_column(Boolean, default=True)
    needs_document: Mapped[bool] = mapped_column(Boolean, default=False)
    position: Mapped[int] = mapped_column(Integer, default=0)


class ProjectCompliance(Base):
    """Un point de conformité sur un projet : son état, son motif, sa pièce, qui l'a changé."""

    __tablename__ = "project_compliance"
    __table_args__ = (UniqueConstraint("project_id", "item_id"),)

    id: Mapped[uuid.UUID] = _uuid()
    tenant_id: Mapped[uuid.UUID] = _tenant()
    project_id: Mapped[uuid.UUID] = mapped_column(
        ForeignKey("project.id", ondelete="CASCADE"), index=True
    )
    item_id: Mapped[uuid.UUID | None] = mapped_column(
        ForeignKey("compliance_item.id", ondelete="SET NULL")
    )
    label: Mapped[str] = mapped_column(String(300))
    template_name: Mapped[str] = mapped_column(String(160))
    state: Mapped[str] = mapped_column(String(20), default="todo")
    reason: Mapped[str | None] = mapped_column(String(500))
    attachment_id: Mapped[uuid.UUID | None] = mapped_column(
        ForeignKey("attachment.id", ondelete="SET NULL")
    )
    user_id: Mapped[uuid.UUID | None] = mapped_column(
        ForeignKey("app_user.id", ondelete="SET NULL")
    )
    author: Mapped[str | None] = mapped_column(String(120))
    updated_at: Mapped[datetime] = mapped_column(DateTime(timezone=True), default=_now)
