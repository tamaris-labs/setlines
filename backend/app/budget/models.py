"""Modèles du domaine « budget » (A3.4), sortis de `app/models.py`."""

import enum
import uuid
from datetime import date, datetime

from sqlalchemy import (
    Boolean,
    Date,
    DateTime,
    Enum,
    ForeignKey,
    Index,
    Integer,
    Numeric,
    String,
    Text,
    UniqueConstraint,
    event,
    select,
    text,
)
from sqlalchemy.orm import Mapped, mapped_column, relationship

from app.core.codes import Coded
from app.core.db import Base
from app.core.models import _now, _tenant, _uuid
from app.identity.models import Company

# --- Budget et achats (V1) ---


def external_ref_index(table: str) -> Index:
    """Référence externe unique par organisation, là où elle est renseignée (0.5.1)."""
    where = text("external_ref IS NOT NULL")
    return Index(
        f"uq_{table}_external_ref",
        "tenant_id",
        "external_ref",
        unique=True,
        postgresql_where=where,
        sqlite_where=where,
    )


class BudgetSection(enum.StrEnum):
    investment = "investment"  # investissement (public) · CAPEX (privé)
    operating = "operating"  # fonctionnement (public) · OPEX (privé)


class BudgetLine(Base):
    """Budget prévu d'un projet, par exercice et par section."""

    __tablename__ = "budget_line"

    id: Mapped[uuid.UUID] = _uuid()
    tenant_id: Mapped[uuid.UUID] = _tenant()
    version: Mapped[int] = mapped_column(Integer, default=1, server_default="1")
    project_id: Mapped[uuid.UUID] = mapped_column(
        ForeignKey("project.id", ondelete="CASCADE"), index=True
    )
    section: Mapped[BudgetSection] = mapped_column(
        Enum(BudgetSection, native_enum=False, length=20)
    )
    fiscal_year: Mapped[int] = mapped_column(Integer)
    label: Mapped[str] = mapped_column(String(200))
    amount: Mapped[float] = mapped_column(Numeric(14, 2))
    # Imputation comptable (lot AD), facultative : chapitre, nature (compte), fonction
    chapter: Mapped[str | None] = mapped_column(String(10))
    nature: Mapped[str | None] = mapped_column(String(20))
    function_code: Mapped[str | None] = mapped_column(String(10))
    #: Référence externe (0.5.1) : celle du fichier importé ; même référence, la ligne est mise à
    #: jour ; vide : saisie à la main, jamais touchée par un import. Unique dans l'organisation.
    external_ref: Mapped[str | None] = mapped_column(String(80))
    created_by: Mapped[str] = mapped_column(String(120))
    created_at: Mapped[datetime] = mapped_column(DateTime(timezone=True), default=_now)

    __table_args__ = (external_ref_index("budget_line"),)


class ProgramAuthorisation(Base):
    """Autorisation de programme (AP) d'une opération et son échéancier de crédits de paiement
    (lot AD, secteur public). L'AP est le plafond pluriannuel voté ; les CP, sa part par
    exercice. Une AP par projet.

    0.5.1 : elle peut aussi se porter sur un programme ; elle couvre alors ses sous-projets
    (règle du programme), hors ceux qui ont leur AP propre. Dans le privé, le même objet est
    l'« enveloppe pluriannuelle » d'un programme, ses CP les « tranches annuelles »."""

    __tablename__ = "program_authorisation"
    __table_args__ = (UniqueConstraint("project_id"),)

    id: Mapped[uuid.UUID] = _uuid()
    tenant_id: Mapped[uuid.UUID] = _tenant()
    project_id: Mapped[uuid.UUID] = mapped_column(ForeignKey("project.id", ondelete="CASCADE"))
    reference: Mapped[str] = mapped_column(String(40))
    amount: Mapped[float] = mapped_column(Numeric(14, 2))
    voted_on: Mapped[date | None] = mapped_column(Date)  # délibération
    updated_by: Mapped[str] = mapped_column(String(120))
    updated_at: Mapped[datetime] = mapped_column(DateTime(timezone=True), default=_now)

    credits: Mapped[list["PaymentCredit"]] = relationship(
        lazy="selectin", cascade="all, delete-orphan", order_by="PaymentCredit.fiscal_year"
    )
    carryovers: Mapped[list["CreditCarryover"]] = relationship(
        lazy="selectin", cascade="all, delete-orphan", order_by="CreditCarryover.created_at"
    )


class PaymentCredit(Base):
    """Crédits de paiement (CP) d'une AP pour un exercice."""

    __tablename__ = "payment_credit"
    __table_args__ = (UniqueConstraint("authorisation_id", "fiscal_year"),)

    id: Mapped[uuid.UUID] = _uuid()
    tenant_id: Mapped[uuid.UUID] = _tenant()
    authorisation_id: Mapped[uuid.UUID] = mapped_column(
        ForeignKey("program_authorisation.id", ondelete="CASCADE"), index=True
    )
    fiscal_year: Mapped[int] = mapped_column(Integer)
    amount: Mapped[float] = mapped_column(Numeric(14, 2))


class CreditCarryover(Base):
    """Report d'un CP non consommé d'un exercice au suivant (0.5.1, lot 3).

    Les CP votés (`PaymentCredit`) restent tels quels : le CP en vigueur d'un exercice est le
    voté, moins les reports qui en partent, plus ceux qui y arrivent. L'AP ne change pas, et
    réviser l'AP garde les reports. Un report s'annule (suppression tracée au journal)."""

    __tablename__ = "credit_carryover"

    id: Mapped[uuid.UUID] = _uuid()
    tenant_id: Mapped[uuid.UUID] = _tenant()
    authorisation_id: Mapped[uuid.UUID] = mapped_column(
        ForeignKey("program_authorisation.id", ondelete="CASCADE"), index=True
    )
    from_year: Mapped[int] = mapped_column(Integer)
    to_year: Mapped[int] = mapped_column(Integer)
    amount: Mapped[float] = mapped_column(Numeric(14, 2))
    reason: Mapped[str] = mapped_column(String(300))
    created_by: Mapped[str] = mapped_column(String(120))
    created_at: Mapped[datetime] = mapped_column(DateTime(timezone=True), default=_now)


class Contract(Coded, Base):
    """Marché ou contrat avec un fournisseur ; les commandes le consomment."""

    __tablename__ = "contract"
    __table_args__ = (UniqueConstraint("tenant_id", "number", name="uq_contract_number"),)
    __code_kind__ = "contract"

    id: Mapped[uuid.UUID] = _uuid()
    tenant_id: Mapped[uuid.UUID] = _tenant()
    #: Numéro du code lisible (1.2.1), donné à l'écriture en base : app/core/codes.py
    number: Mapped[int] = mapped_column(Integer)
    company_id: Mapped[uuid.UUID] = mapped_column(ForeignKey("company.id", ondelete="CASCADE"))
    reference: Mapped[str] = mapped_column(String(60))
    title: Mapped[str] = mapped_column(String(200))
    start_date: Mapped[date | None] = mapped_column(Date)
    end_date: Mapped[date | None] = mapped_column(Date)
    # Montant maximum du marché (ou du contrat) ; vide : sans plafond
    amount_max: Mapped[float | None] = mapped_column(Numeric(14, 2))
    notes: Mapped[str | None] = mapped_column(Text)
    created_at: Mapped[datetime] = mapped_column(DateTime(timezone=True), default=_now)

    company: Mapped[Company] = relationship(lazy="joined")
    amendments: Mapped[list["ContractAmendment"]] = relationship(
        lazy="selectin",
        cascade="all, delete-orphan",
        order_by="ContractAmendment.number",
    )


class AmendmentKind(enum.StrEnum):
    amendment = "amendment"  # avenant : montant ou durée modifiés
    renewal = "renewal"  # reconduction : nouvelle période


class ContractAmendment(Base):
    """Avenant ou reconduction d'un marché : il change son maximum et/ou sa fin (lot AC).

    Le montant initial reste celui du marché ; le maximum en vigueur est l'initial plus les
    avenants, la fin en vigueur la plus tardive des fins posées."""

    __tablename__ = "contract_amendment"
    __table_args__ = (UniqueConstraint("contract_id", "number"),)

    id: Mapped[uuid.UUID] = _uuid()
    tenant_id: Mapped[uuid.UUID] = _tenant()
    contract_id: Mapped[uuid.UUID] = mapped_column(
        ForeignKey("contract.id", ondelete="CASCADE"), index=True
    )
    number: Mapped[int] = mapped_column(Integer)
    kind: Mapped[AmendmentKind] = mapped_column(Enum(AmendmentKind, native_enum=False, length=20))
    signed_on: Mapped[date] = mapped_column(Date)
    # Variation du maximum (négative pour une réduction) ; vide : montant inchangé
    amount_delta: Mapped[float | None] = mapped_column(Numeric(14, 2))
    end_date: Mapped[date | None] = mapped_column(Date)  # nouvelle fin
    note: Mapped[str | None] = mapped_column(String(500))
    created_by: Mapped[str] = mapped_column(String(120))
    created_at: Mapped[datetime] = mapped_column(DateTime(timezone=True), default=_now)


class OrderStatus(enum.StrEnum):
    ordered = "ordered"  # engagée
    closed = "closed"  # soldée : le reste non facturé est dégagé
    cancelled = "cancelled"  # annulée : ne compte plus


class PurchaseOrder(Coded, Base):
    """Commande (bon de commande, engagement) : le montant engagé."""

    __tablename__ = "purchase_order"

    id: Mapped[uuid.UUID] = _uuid()
    tenant_id: Mapped[uuid.UUID] = _tenant()
    #: Numéro du code lisible (1.2.1), donné à l'écriture en base : app/core/codes.py
    code_number: Mapped[int] = mapped_column(Integer)
    project_id: Mapped[uuid.UUID] = mapped_column(
        ForeignKey("project.id", ondelete="CASCADE"), index=True
    )
    budget_line_id: Mapped[uuid.UUID | None] = mapped_column(
        ForeignKey("budget_line.id", ondelete="SET NULL")
    )
    company_id: Mapped[uuid.UUID | None] = mapped_column(
        ForeignKey("company.id", ondelete="SET NULL")
    )
    contract_id: Mapped[uuid.UUID | None] = mapped_column(
        ForeignKey("contract.id", ondelete="SET NULL"), index=True
    )
    number: Mapped[str] = mapped_column(String(60))
    label: Mapped[str] = mapped_column(String(200))
    amount: Mapped[float] = mapped_column(Numeric(14, 2))
    # Taux de TVA (%) : le montant reste dans l'unité de l'organisation (TTC public, HT privé)
    vat_rate: Mapped[float] = mapped_column(Numeric(5, 2), default=20, server_default="20")
    ordered_on: Mapped[date] = mapped_column(Date)
    #: Exercice de l'engagement (0.5.0) : celui de sa ligne de budget par défaut, à défaut l'année
    #: de commande ; modifiable. La synthèse, l'AP/CP et le comité comptent l'engagé à cet exercice.
    fiscal_year: Mapped[int] = mapped_column(Integer)
    status: Mapped[OrderStatus] = mapped_column(
        Enum(OrderStatus, native_enum=False, length=20), default=OrderStatus.ordered
    )
    #: Référence externe (0.5.1), comme sur une ligne de budget
    external_ref: Mapped[str | None] = mapped_column(String(80))
    created_by: Mapped[str] = mapped_column(String(120))
    created_at: Mapped[datetime] = mapped_column(DateTime(timezone=True), default=_now)

    __table_args__ = (
        external_ref_index("purchase_order"),
        UniqueConstraint("tenant_id", "code_number", name="uq_purchase_order_code_number"),
    )
    __code_kind__ = "purchase_order"
    __code_attr__ = "code_number"

    company: Mapped[Company | None] = relationship(lazy="joined")
    invoices: Mapped[list["Invoice"]] = relationship(
        lazy="selectin", cascade="all, delete-orphan", order_by="Invoice.invoice_date"
    )
    subcontracts: Mapped[list["Subcontract"]] = relationship(
        lazy="selectin", cascade="all, delete-orphan", order_by="Subcontract.created_at"
    )


class Subcontract(Base):
    """Sous-traitance déclarée sur une commande (lot AE) : le sous-traitant, ce qu'il réalise,
    son montant, le paiement direct et la date d'acceptation par l'acheteur."""

    __tablename__ = "subcontract"

    id: Mapped[uuid.UUID] = _uuid()
    tenant_id: Mapped[uuid.UUID] = _tenant()
    order_id: Mapped[uuid.UUID] = mapped_column(
        ForeignKey("purchase_order.id", ondelete="CASCADE"), index=True
    )
    name: Mapped[str] = mapped_column(String(200))
    siret: Mapped[str | None] = mapped_column(String(14))
    scope: Mapped[str] = mapped_column(String(300))
    amount: Mapped[float] = mapped_column(Numeric(14, 2))
    direct_payment: Mapped[bool] = mapped_column(Boolean, default=False)
    accepted_on: Mapped[date | None] = mapped_column(Date)
    created_by: Mapped[str] = mapped_column(String(120))
    created_at: Mapped[datetime] = mapped_column(DateTime(timezone=True), default=_now)


class Invoice(Coded, Base):
    """Facture reçue sur une commande : le montant réalisé."""

    __tablename__ = "invoice"

    id: Mapped[uuid.UUID] = _uuid()
    tenant_id: Mapped[uuid.UUID] = _tenant()
    #: Numéro du code lisible (1.2.1), donné à l'écriture en base : app/core/codes.py
    code_number: Mapped[int] = mapped_column(Integer)
    order_id: Mapped[uuid.UUID] = mapped_column(
        ForeignKey("purchase_order.id", ondelete="CASCADE"), index=True
    )
    number: Mapped[str] = mapped_column(String(60))
    amount: Mapped[float] = mapped_column(Numeric(14, 2))
    vat_rate: Mapped[float] = mapped_column(Numeric(5, 2), default=20, server_default="20")
    invoice_date: Mapped[date] = mapped_column(Date)
    paid_on: Mapped[date | None] = mapped_column(Date)  # mandatée / payée
    #: Référence externe (0.5.1), comme sur une ligne de budget
    external_ref: Mapped[str | None] = mapped_column(String(80))
    created_by: Mapped[str] = mapped_column(String(120))
    created_at: Mapped[datetime] = mapped_column(DateTime(timezone=True), default=_now)

    __table_args__ = (
        external_ref_index("invoice"),
        UniqueConstraint("tenant_id", "code_number", name="uq_invoice_code_number"),
    )
    __code_kind__ = "invoice"
    __code_attr__ = "code_number"


class FundingKind(enum.StrEnum):
    grant = "grant"  # subvention (État, région, Europe…) · aide, crédit d'impôt (privé)
    revenue = "revenue"  # recette attendue : redevance, cession, chiffre d'affaires
    other = "other"  # participation d'un partenaire, mécénat, autre


class FundingStatus(enum.StrEnum):
    expected = "expected"  # attendue, demandée
    granted = "granted"  # notifiée, acquise
    received = "received"  # encaissée


class Funding(Base):
    """Recette ou subvention d'un projet (0.3.0) : ce qui vient en face de la dépense. Mêmes
    droits que le budget : lue par qui voit les montants, saisie par qui modifie le projet."""

    __tablename__ = "funding"

    id: Mapped[uuid.UUID] = _uuid()
    tenant_id: Mapped[uuid.UUID] = _tenant()
    project_id: Mapped[uuid.UUID] = mapped_column(
        ForeignKey("project.id", ondelete="CASCADE"), index=True
    )
    kind: Mapped[FundingKind] = mapped_column(Enum(FundingKind, native_enum=False, length=20))
    status: Mapped[FundingStatus] = mapped_column(
        Enum(FundingStatus, native_enum=False, length=20), default=FundingStatus.expected
    )
    label: Mapped[str] = mapped_column(String(200))
    #: Financeur : État, région, Europe, partenaire, client
    source: Mapped[str | None] = mapped_column(String(200))
    fiscal_year: Mapped[int | None] = mapped_column(Integer)
    amount: Mapped[float] = mapped_column(Numeric(14, 2))
    created_by: Mapped[str] = mapped_column(String(120))
    created_at: Mapped[datetime] = mapped_column(DateTime(timezone=True), default=_now)


def default_fiscal_year(connection, order: PurchaseOrder) -> int:
    """Exercice d'une commande qui n'en dit pas (0.5.0) : celui de sa ligne, à défaut l'année de
    commande. Même règle que la migration qui a rempli les commandes existantes."""
    if order.budget_line_id is not None:
        year = connection.scalar(
            select(BudgetLine.fiscal_year).where(BudgetLine.id == order.budget_line_id)
        )
        if year:
            return int(year)
    return order.ordered_on.year


@event.listens_for(PurchaseOrder, "before_insert")
def _fill_fiscal_year(_mapper, connection, order: PurchaseOrder) -> None:
    if order.fiscal_year is None:
        order.fiscal_year = default_fiscal_year(connection, order)
