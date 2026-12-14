"""lancement d'un projet

rc.27 (option B de l'étude « paramétrage et exécution ») : un projet peut être « En préparation »
(statut `draft`, colonne texte existante, sans contrainte à changer) avant d'être lancé. Le
lancement est daté (`launched_at`) et fige la référence du projet (`reference` : début, fin,
budget prévu, jalons). Ajout de deux colonnes vides : aucune donnée transformée, les projets
existants restent dans leur statut et n'ont pas de référence propre.

Revision ID: f27a8c3e91d4
Revises: c7d8e9f0a1b2
"""

from typing import Sequence, Union

import sqlalchemy as sa
from alembic import op

revision: str = "f27a8c3e91d4"
down_revision: Union[str, Sequence[str], None] = "c7d8e9f0a1b2"
branch_labels: Union[str, Sequence[str], None] = None
depends_on: Union[str, Sequence[str], None] = None


def upgrade() -> None:
    op.add_column("project", sa.Column("launched_at", sa.DateTime(timezone=True), nullable=True))
    op.add_column("project", sa.Column("reference", sa.JSON(), nullable=True))


def downgrade() -> None:
    op.drop_column("project", "reference")
    op.drop_column("project", "launched_at")
