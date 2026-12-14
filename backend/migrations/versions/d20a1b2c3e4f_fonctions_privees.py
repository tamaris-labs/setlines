"""fonctions privées

Lot PB (rc.20) : entités du privé, projet client, temps facturable, devise.
- `org_unit.kind` : direction (vide), filiale ou business unit ;
- `project` : client, contrat, chiffre d'affaires et marge prévus et réalisés ;
- `time_entry.billable` : temps facturable (faux pour l'existant) ;
- `tenant.currency` : devise d'affichage (EUR pour l'existant).
Purement additive : aucune donnée existante transformée ni supprimée.

Revision ID: d20a1b2c3e4f
Revises: c19a4d0e7b21
Create Date: 2026-11-03 15:00:00

"""

from typing import Sequence, Union

from alembic import op
import sqlalchemy as sa


# revision identifiers, used by Alembic.
revision: str = "d20a1b2c3e4f"
down_revision: Union[str, Sequence[str], None] = "c19a4d0e7b21"
branch_labels: Union[str, Sequence[str], None] = None
depends_on: Union[str, Sequence[str], None] = None


def upgrade() -> None:
    op.add_column(
        "tenant", sa.Column("currency", sa.String(length=3), server_default="EUR", nullable=False)
    )
    op.add_column("org_unit", sa.Column("kind", sa.String(length=20), nullable=True))
    op.add_column("project", sa.Column("client_name", sa.String(length=200), nullable=True))
    op.add_column("project", sa.Column("contract_ref", sa.String(length=120), nullable=True))
    for name in ("revenue_planned", "revenue_actual", "margin_planned", "margin_actual"):
        op.add_column("project", sa.Column(name, sa.Numeric(14, 2), nullable=True))
    op.add_column(
        "time_entry",
        sa.Column("billable", sa.Boolean(), server_default=sa.false(), nullable=False),
    )


def downgrade() -> None:
    op.drop_column("time_entry", "billable")
    for name in ("margin_actual", "margin_planned", "revenue_actual", "revenue_planned"):
        op.drop_column("project", name)
    op.drop_column("project", "contract_ref")
    op.drop_column("project", "client_name")
    op.drop_column("org_unit", "kind")
    op.drop_column("tenant", "currency")
