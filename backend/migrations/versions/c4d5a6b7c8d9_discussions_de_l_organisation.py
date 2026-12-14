"""tenant : réglage « Discussions » (interne ou délégué à un outil)

Lot DK (rc.10, décision du 31 octobre sur l'issue #117) : pas de chat interne ; l'organisation
choisit entre les fils d'échanges seuls (« internal ») et un outil délégué (Teams, Slack,
Mattermost, autre) ouvert par le bouton « Discuter ». Trois colonnes ajoutées à `tenant`, aucune
table neuve (`tenant` n'a pas de `tenant_id` : pas de cloisonnement RLS à poser).

Purement additive : toutes les organisations existantes restent en mode interne.

Revision ID: c4d5a6b7c8d9
Revises: c1a2d3e4f5a6
Create Date: 2026-10-31 18:00:00

"""

from typing import Sequence, Union

from alembic import op
import sqlalchemy as sa


# revision identifiers, used by Alembic.
revision: str = "c4d5a6b7c8d9"
down_revision: Union[str, Sequence[str], None] = "c1a2d3e4f5a6"
branch_labels: Union[str, Sequence[str], None] = None
depends_on: Union[str, Sequence[str], None] = None


def upgrade() -> None:
    with op.batch_alter_table("tenant", schema=None) as batch:
        batch.add_column(
            sa.Column(
                "discussion_mode", sa.String(length=20), nullable=False, server_default="internal"
            )
        )
        batch.add_column(sa.Column("discussion_tool", sa.String(length=20), nullable=True))
        batch.add_column(sa.Column("discussion_template", sa.String(length=500), nullable=True))


def downgrade() -> None:
    with op.batch_alter_table("tenant", schema=None) as batch:
        batch.drop_column("discussion_template")
        batch.drop_column("discussion_tool")
        batch.drop_column("discussion_mode")
