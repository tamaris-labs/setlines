"""Projet client (lot PB, rc.20 ; marge calculée 0.5.0, lot 6) : règles de modification.

Les montants du projet client, le mode de marge et les jours vendus ne se modifient que par qui
voit les montants du projet. En mode `computed`, la marge réalisée se calcule
(`portfolio/margin.py`) : elle ne se saisit plus.
"""

from __future__ import annotations

from fastapi import HTTPException, status

#: Montants du projet client : modifiables seulement par qui voit les montants
CLIENT_AMOUNTS = {
    "revenue_planned",
    "revenue_actual",
    "margin_planned",
    "margin_actual",
    "margin_mode",
    "sold_days",
}


def check_client_changes(project, access, changes: dict) -> None:
    """403 sans les montants ; 422 pour une marge saisie sur un projet à marge calculée. Un mode
    vide n'est pas un changement (la colonne est obligatoire)."""
    if CLIENT_AMOUNTS & changes.keys() and not access.can_see_amounts:
        raise HTTPException(
            status.HTTP_403_FORBIDDEN, "Vous ne voyez pas les montants de ce projet"
        )
    if "margin_mode" in changes and changes["margin_mode"] is None:
        changes.pop("margin_mode")
    if changes.get("margin_mode") not in (None, project.margin_mode) and not access.chooses_margin:
        raise HTTPException(
            status.HTTP_403_FORBIDDEN, "Le mode de marge se choisit par le responsable du projet"
        )
    computed = changes.get("margin_mode", project.margin_mode) == "computed"
    if changes.get("margin_actual") is not None and computed:
        raise HTTPException(
            status.HTTP_422_UNPROCESSABLE_CONTENT,
            "La marge réalisée de ce projet se calcule : chiffre d'affaires − achats − temps",
        )
