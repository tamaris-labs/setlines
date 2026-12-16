"""Types de temps (1.1.8, docs/etudes/interventions-exceptionnelles.md) : un jour non travaillé
de l'organisation se saisit avec un type ; module pur, sorti de `timesheet.py`."""

from __future__ import annotations

from datetime import date
from typing import Literal

from app.core.holidays import WorkCalendar
from app.core.refusals import forbidden as refused
from app.core.refusals import invalid

#: Types de temps (1.1.8) : `normal` un jour travaillé ; un jour non travaillé de l'organisation
#: (week-end, férié, fermeture) en exige un autre (propriétaire, 16/12 : « Tous les jours non
#: travailles »). Coûtés au taux de l'équipe, sans majoration (« Au taux normal »).
KINDS = ("normal", "on_call", "overtime", "intervention")
TimeKind = Literal["normal", "on_call", "overtime", "intervention"]
EXCEPTIONAL_KINDS = KINDS[1:]
#: Le seul type d'un prestataire : son surcoût est dans la commande
VENDOR_KIND = "intervention"
#: Libellés des types dans l'export, traduits par `t`
KIND_LABELS = {
    "normal": "normal",
    "on_call": "astreinte",
    "overtime": "heures supplémentaires",
    "intervention": "intervention",
}


def kind_for(
    calendar: WorkCalendar, day: date, asked: str | None, held: str | None, vendor: bool
) -> str:
    """Type d'un temps saisi (1.1.8). Un jour non travaillé exige un type ; un temps déjà saisi
    garde le sien quand on ne le précise pas (les temps d'avant la 1.1.8 restent `normal`). Un
    jour travaillé reste `normal`. Un prestataire ne saisit que l'intervention."""
    if calendar.is_working(day):
        if asked not in (None, "normal"):
            raise invalid(
                "Le type d'intervention ne se saisit qu'un jour non travaillé", field="kind"
            )
        return "normal"
    kind = asked or held
    if vendor and asked in EXCEPTIONAL_KINDS and asked != VENDOR_KIND:
        raise refused(
            "Un prestataire saisit une intervention, pas une astreinte ni des heures "
            "supplémentaires"
        )
    if kind is None or (kind == "normal" and asked is not None):
        # Un jour non travaillé sans type (0.5.1, lot 5 ; type exigé en 1.1.8)
        raise invalid(
            "Ce jour n'est pas travaillé dans votre organisation : indiquez le type d'intervention",
            field="kind",
        )
    return kind
