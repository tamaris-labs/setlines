"""Nom montré à l'arbitrage pour un projet que la personne ne lit pas (1.0.6, constat 0.9.3)."""

import uuid

from app.core.auth import Context

HIDDEN_NAME = "Projet non visible"
CONFIDENTIAL_NAME = "Projet confidentiel"


def hidden_name(ctx: Context, project_id: uuid.UUID) -> str:
    """Un pilote voit le poids d'un projet confidentiel sans son contenu, le libellé le dit ;
    ailleurs, « non visible »."""
    return CONFIDENTIAL_NAME if ctx.access(project_id).masked else HIDDEN_NAME
