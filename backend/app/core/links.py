"""Adresses des objets dans l'interface (rc.19, lot SJ) : chaque « Ouvrir » mène à l'objet.

Une seule fonction par type d'objet, utilisée par les notifications, les fils, les échéances et le
contexte de l'assistant : jamais une chaîne écrite à la main. L'interface lit l'identifiant de
l'adresse et ouvre l'objet (fiche, ou ligne mise en évidence dans son onglet). Les anciennes
adresses (onglet seul) restent valables : elles ouvrent l'onglet.
"""

from __future__ import annotations

import uuid

Id = uuid.UUID | str


def project(project_id: Id) -> str:
    return f"#/projets/{project_id}"


def task(project_id: Id, task_id: Id, kanban: bool = False) -> str:
    """Tâche ou jalon : sa fiche, dans le planning ; dans le Kanban pour un projet mené en Kanban,
    où la carte vit (audit 0.1.18, P28 : la mention d'une carte menait au planning)."""
    return f"#/projets/{project_id}/{'kanban' if kanban else 'planning'}?tache={task_id}"


def story(project_id: Id, story_id: Id) -> str:
    return f"#/projets/{project_id}/agile?story={story_id}"


def sprint(project_id: Id, sprint_id: Id) -> str:
    return f"#/projets/{project_id}/agile?sprint={sprint_id}"


def action(project_id: Id, action_id: Id) -> str:
    return f"#/projets/{project_id}?onglet=instances&action={action_id}"


def decision(project_id: Id, decision_id: Id) -> str:
    return f"#/projets/{project_id}?onglet=gouvernance&decision={decision_id}"


def arbitration(project_id: Id, arbitration_id: Id) -> str:
    return f"#/projets/{project_id}?onglet=arbitrages&arbitrage={arbitration_id}"


def risk(project_id: Id, risk_id: Id) -> str:
    """Risque : sa ligne mise en évidence dans l'onglet Gouvernance (E33)."""
    return f"#/projets/{project_id}?onglet=gouvernance&risque={risk_id}"


def epic(project_id: Id) -> str:
    """Epic (0.8.4, recherche par code) : le carnet du projet, où l'epic regroupe ses stories."""
    return f"#/projets/{project_id}/agile"


def feature(programme_id: Id) -> str:
    """Feature (0.8.4, recherche par code) : l'onglet des incréments de son programme."""
    return f"#/projets/{programme_id}?onglet=increments"


#: Risques transverses (0.8.4, recherche par code) : le tableau de bord, qui les montre
CROSS_RISKS = "#/tableau-de-bord"


def meeting(meeting_id: Id) -> str:
    return f"#/seances/{meeting_id}"


def request(request_id: Id) -> str:
    return f"#/demandes/{request_id}"


def thread(kind: str, target_link: str) -> str:
    """Le fil d'un objet : pour un projet, son onglet Échanges ; sinon l'objet, dont la fiche porte
    son fil."""
    if kind == "project":
        return f"{target_link}?onglet=echanges"
    return target_link


def message(kind: str, target_link: str, comment_id: Id) -> str:
    """Un message précis, dans le fil de son objet : il est mis en évidence à l'ouverture."""
    base = thread(kind, target_link)
    return f"{base}{'&' if '?' in base else '?'}message={comment_id}"
