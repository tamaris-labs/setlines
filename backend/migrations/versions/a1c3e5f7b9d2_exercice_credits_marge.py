"""Exercice des commandes, contrôle des crédits, marge calculée et jours vendus (0.5.0)

Plan `docs/plan-0.5.0.md` § 5, décisions du propriétaire du 27/11.

- `purchase_order.fiscal_year` : **remplit une colonne depuis les données**. Chaque commande
  existante prend l'exercice de sa ligne de budget, à défaut l'année de sa date de commande ; la
  colonne devient ensuite obligatoire. La synthèse d'un projet dont des factures sont datées d'un
  autre exercice que leur commande change (facture comptée à sa date) : les notes le disent.
- `tenant.credit_control` (`off`, `warn`, `block`) : « avertir » d'office, organisations
  existantes comprises (décision 2).
- `project.margin_mode` (`entered`, `computed`) : « saisie » d'office, rien ne change à l'écran.
- `project.sold_days` (jours vendus, facultatif).

Aucune table nouvelle : ni RLS ni libellé de `core/privacy.py` à ajouter. Le retour arrière
retire les quatre colonnes (l'exercice choisi à la main sur une commande est perdu ; il se
recalculerait au remontage depuis la ligne ou la date).

Revision ID: a1c3e5f7b9d2
Revises: f7c9e1a3b5d7
Create Date: 2026-11-27 21:00:00.000000

"""

from typing import Sequence, Union

from alembic import op
import sqlalchemy as sa


# revision identifiers, used by Alembic.
revision: str = "a1c3e5f7b9d2"
down_revision: Union[str, Sequence[str], None] = "f7c9e1a3b5d7"
branch_labels: Union[str, Sequence[str], None] = None
depends_on: Union[str, Sequence[str], None] = None


def upgrade() -> None:
    with op.batch_alter_table("purchase_order") as batch:
        batch.add_column(sa.Column("fiscal_year", sa.Integer(), nullable=True))
    # Exercice de la ligne de budget, à défaut l'année de commande
    op.execute(
        """
        UPDATE purchase_order SET fiscal_year = COALESCE(
            (SELECT budget_line.fiscal_year FROM budget_line
              WHERE budget_line.id = purchase_order.budget_line_id),
            CAST(EXTRACT(YEAR FROM purchase_order.ordered_on) AS INTEGER)
        )
        """
    )
    with op.batch_alter_table("purchase_order") as batch:
        batch.alter_column("fiscal_year", existing_type=sa.Integer(), nullable=False)
    with op.batch_alter_table("tenant") as batch:
        batch.add_column(
            sa.Column("credit_control", sa.String(length=10), server_default="warn", nullable=False)
        )
    with op.batch_alter_table("project") as batch:
        batch.add_column(
            sa.Column("margin_mode", sa.String(length=10), server_default="entered", nullable=False)
        )
        batch.add_column(sa.Column("sold_days", sa.Numeric(precision=8, scale=1), nullable=True))


def downgrade() -> None:
    with op.batch_alter_table("project") as batch:
        batch.drop_column("sold_days")
        batch.drop_column("margin_mode")
    with op.batch_alter_table("tenant") as batch:
        batch.drop_column("credit_control")
    with op.batch_alter_table("purchase_order") as batch:
        batch.drop_column("fiscal_year")
