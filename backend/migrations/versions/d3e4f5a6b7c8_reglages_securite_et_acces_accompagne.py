"""double facteur pour toute l'organisation, refus des fichiers à macros, accès accompagné,
organisation d'essai

0.2.6 (S2, S3, G13) : deux réglages de l'organisation, désactivés par défaut, la fin d'un accès
accompagné temporaire (vide pour toute personne existante) et la case « organisation d'essai »
de la console (fausse pour l'existant). Le double facteur pour
tous est une date (vide = désactivé) : seules les sessions ouvertes après elle le demandent, les
personnes sans second facteur le posent à leur connexion suivante. Quatre colonnes ajoutées ; rien
ne change pour l'existant.

Revision ID: d3e4f5a6b7c8
Revises: c2d3e4f5a6b7
Create Date: 2026-11-19 12:00:00

"""

from typing import Sequence, Union

from alembic import op
import sqlalchemy as sa


revision: str = "d3e4f5a6b7c8"
down_revision: Union[str, Sequence[str], None] = "c2d3e4f5a6b7"
branch_labels: Union[str, Sequence[str], None] = None
depends_on: Union[str, Sequence[str], None] = None


def upgrade() -> None:
    op.add_column(
        "tenant",
        sa.Column("is_trial", sa.Boolean(), nullable=False, server_default=sa.false()),
    )
    op.add_column(
        "membership", sa.Column("assisted_until", sa.DateTime(timezone=True), nullable=True)
    )
    op.add_column(
        "tenant", sa.Column("second_factor_all_since", sa.DateTime(timezone=True), nullable=True)
    )
    op.add_column(
        "tenant",
        sa.Column("macro_files_refused", sa.Boolean(), nullable=False, server_default=sa.false()),
    )


def downgrade() -> None:
    op.drop_column("membership", "assisted_until")
    op.drop_column("tenant", "is_trial")
    op.drop_column("tenant", "macro_files_refused")
    op.drop_column("tenant", "second_factor_all_since")
