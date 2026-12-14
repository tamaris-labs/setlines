"""Demande d'investissement (0.8.2, gouvernance d'entreprise, choix A du propriétaire du 05/12)

Plan `docs/plan-0.8.2.md`, lot 2b : un arbitrage peut être une demande d'investissement,
adressée au comité d'investissement, avec le montant demandé.

- `arbitration_request.kind` : « decision » (l'arbitrage d'avant) ou « investment » ; non nul,
  « decision » par défaut, donc tous les arbitrages existants restent des décisions.
- `arbitration_request.amount` : montant demandé, vide pour une décision. Un montant, pas une
  donnée personnelle : rien de neuf à exporter ni à effacer ; la table garde sa RLS.

Additive : aucune donnée transformée. Le retour arrière retire les deux colonnes (le type et le
montant des demandes d'investissement sont perdus, la demande reste un arbitrage).

Revision ID: e6a8c0d2f4b5
Revises: d5f7a9b1c3e4
Create Date: 2026-12-05 22:00:00.000000

"""

from typing import Sequence, Union

from alembic import op
import sqlalchemy as sa


# revision identifiers, used by Alembic.
revision: str = "e6a8c0d2f4b5"
down_revision: Union[str, Sequence[str], None] = "d5f7a9b1c3e4"
branch_labels: Union[str, Sequence[str], None] = None
depends_on: Union[str, Sequence[str], None] = None


def upgrade() -> None:
    op.add_column(
        "arbitration_request",
        sa.Column(
            "kind", sa.String(length=20), server_default=sa.text("'decision'"), nullable=False
        ),
    )
    op.add_column(
        "arbitration_request",
        sa.Column("amount", sa.Numeric(precision=14, scale=2), nullable=True),
    )


def downgrade() -> None:
    op.drop_column("arbitration_request", "amount")
    op.drop_column("arbitration_request", "kind")
