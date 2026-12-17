"""Schémas de réponse des décisions et actions (sortis de `instances.py` en 0.8.4)."""

import uuid
from datetime import date

from pydantic import BaseModel


class DecisionOut(BaseModel):
    id: uuid.UUID
    #: Code lisible (0.8.4, app/core/codes.py) : « P-12 », « T-4 »…
    code: str | None = None
    project_id: uuid.UUID
    meeting_id: uuid.UUID | None
    meeting: str | None
    text: str
    decided_on: date
    replaces_id: uuid.UUID | None
    replaced: bool
    author: str | None
    locked: bool


class ActionOut(BaseModel):
    id: uuid.UUID
    #: Code lisible (0.8.4, app/core/codes.py) : « P-12 », « T-4 »…
    code: str | None = None
    project_id: uuid.UUID
    project: str
    meeting_id: uuid.UUID | None
    meeting: str | None
    text: str
    owner_id: uuid.UUID | None
    owner: str | None
    due_date: date | None
    done: bool
    late: bool
    can_check: bool
    #: Tâche du planning créée à partir de l'action (« en faire une tâche »)
    task_id: uuid.UUID | None = None
    #: Risque survenu dont l'action suit le problème (rc.10, lot R2)
    risk_id: uuid.UUID | None = None
    #: Code et libellé de ce risque (1.2.0) : seulement pour qui voit les risques du projet
    risk_code: str | None = None
    risk_label: str | None = None
