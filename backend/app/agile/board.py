"""Kanban (écran E4) : colonnes d'un projet et lien entre colonne et avancement. Module pur.

Chaque colonne appartient à une étape : à faire, en cours ou terminé. Les trois colonnes par
défaut en portent une chacune ; un projet peut en ajouter (« En recette », « Bloqué »…). Une tâche
sans colonne choisie se range selon son avancement : 0 % à faire, 100 % terminé, en cours sinon.
Ranger une carte dans une étape ajuste l'avancement pour que Gantt et Kanban disent la même chose.
"""

from __future__ import annotations

STAGES = ("todo", "doing", "done")
DEFAULT_COLUMNS = [
    {"key": "todo", "label": "À faire", "stage": "todo"},
    {"key": "doing", "label": "En cours", "stage": "doing"},
    {"key": "done", "label": "Terminé", "stage": "done"},
]


def columns_of(custom: list[dict] | None) -> list[dict]:
    return custom or DEFAULT_COLUMNS


def stage_of(progress: int) -> str:
    return "todo" if progress <= 0 else "done" if progress >= 100 else "doing"


def column_of(board_column: str | None, progress: int, columns: list[dict]) -> str:
    """Colonne affichée : celle choisie si elle existe et s'accorde à l'avancement, sinon la
    première colonne de l'étape correspondant à l'avancement."""
    stage = stage_of(progress)
    keys = {c["key"]: c for c in columns}
    if board_column in keys and keys[board_column]["stage"] == stage:
        return board_column
    return next(c["key"] for c in columns if c["stage"] == stage)


def progress_for(stage: str, progress: int) -> int:
    """Avancement après un passage dans une étape : on ne touche qu'au strict nécessaire."""
    if stage == "todo":
        return 0
    if stage == "done":
        return 100
    if progress <= 0:
        return 10
    if progress >= 100:
        return 90
    return progress


def check_columns(columns: list[dict]) -> str | None:
    """Message d'erreur, ou None si les colonnes sont valables."""
    if not 2 <= len(columns) <= 8:
        return "Entre 2 et 8 colonnes"
    keys = [c["key"] for c in columns]
    if len(set(keys)) != len(keys):
        return "Deux colonnes ont la même clé"
    stages = {c["stage"] for c in columns}
    if not stages <= set(STAGES):
        return "Étape inconnue"
    if not set(STAGES) <= stages:
        return "Il faut au moins une colonne « à faire », une « en cours » et une « terminé »"
    return None
