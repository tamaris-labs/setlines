"""Compteurs d'erreurs de l'instance (0.8.1, Solidité serveur, lot 4d)

Plan `docs/plan-0.8.1-solidite.md`, lot 4d.

- `error_tally` : **table nouvelle**, nombre de réponses en erreur par jour, statut et code
  stable. Table d'instance, comme `management_event` : ni organisation (pas de `tenant_id`, donc
  pas de RLS), ni personne, ni adresse ; rien à exporter ni à effacer pour une personne. Lue par
  l'agent de la machine (portée « observer »), 30 jours gardés.

Additive : aucune donnée transformée. Le retour arrière retire la table (les compteurs sont
perdus, rien d'autre).

Revision ID: d5f7a9b1c3e4
Revises: c4e6a8b0d2f3
Create Date: 2026-12-05 20:00:00.000000

"""

from typing import Sequence, Union

from alembic import op
import sqlalchemy as sa


# revision identifiers, used by Alembic.
revision: str = "d5f7a9b1c3e4"
down_revision: Union[str, Sequence[str], None] = "c4e6a8b0d2f3"
branch_labels: Union[str, Sequence[str], None] = None
depends_on: Union[str, Sequence[str], None] = None


def upgrade() -> None:
    op.create_table(
        "error_tally",
        sa.Column("day", sa.Date(), nullable=False),
        sa.Column("status", sa.Integer(), nullable=False),
        sa.Column("code", sa.String(length=80), nullable=False),
        sa.Column("count", sa.Integer(), nullable=False),
        sa.PrimaryKeyConstraint("day", "status", "code"),
    )


def downgrade() -> None:
    op.drop_table("error_tally")
