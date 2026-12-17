"""Schémas du domaine « risks » (A3.4), sortis de `app/schemas.py`."""

import uuid
from datetime import date
from typing import Annotated, Literal

from pydantic import BaseModel, ConfigDict, Field, model_validator

from app.models import (
    RiskCategory,
    RiskSeverity,
    RiskState,
    RiskStrategy,
    TaskKind,
)


class RiskOwner(BaseModel):
    model_config = ConfigDict(from_attributes=True)

    id: uuid.UUID
    name: str


#: Zone de la matrice : faible (≤ 3), modérée (4 à 8), forte (9 à 11), critique (12 et plus)
RiskZone = Literal["low", "moderate", "high", "critical"]


#: Probabilité ou impact sur l'échelle 4 × 4
ScaleValue = Annotated[int, Field(ge=1, le=4)]


class RiskTask(BaseModel):
    model_config = ConfigDict(from_attributes=True)

    id: uuid.UUID
    #: Code de la tâche ou du jalon menacé (1.2.0) : « T-45 »
    code: str | None = None
    name: str
    kind: TaskKind


class RiskProblem(BaseModel):
    model_config = ConfigDict(from_attributes=True)

    id: uuid.UUID
    done: bool


class RiskOut(BaseModel):
    """Risques : la gravité (`severity`) est calculée depuis la criticité."""

    model_config = ConfigDict(from_attributes=True)

    id: uuid.UUID
    #: Code lisible (0.8.4, app/core/codes.py) : « P-12 », « T-4 »…
    code: str | None = None
    label: str
    severity: RiskSeverity
    action: str | None
    due_date: date | None
    closed: bool
    probability: int = 2
    impact: int = 2
    criticality: int = 4
    zone: RiskZone = "moderate"
    residual_probability: int | None = None
    residual_impact: int | None = None
    residual_criticality: int | None = None
    residual_zone: RiskZone | None = None
    owner: RiskOwner | None = None
    category: RiskCategory | None = None
    strategy: RiskStrategy | None = None
    state: RiskState = RiskState.identified
    #: Jalon ou tâche menacé, du même projet (rc.10, lot R2)
    task: RiskTask | None = None
    #: Action qui suit le problème d'un risque survenu (rc.10, lot R2)
    problem: RiskProblem | None = None


def _residual_pair(model):
    """Le résiduel se saisit en entier (probabilité et impact) ou pas du tout."""
    fields = model.model_fields_set
    if "residual_probability" in fields or "residual_impact" in fields:
        if (model.residual_probability is None) != (model.residual_impact is None):
            raise ValueError("Le résiduel demande une probabilité et un impact")
    return model


class RiskIn(BaseModel):
    label: str = Field(min_length=2, max_length=300)
    #: Ancienne saisie : sans probabilité ni impact, la gravité donne la place du risque
    severity: RiskSeverity = RiskSeverity.medium
    probability: ScaleValue | None = None
    impact: ScaleValue | None = None
    residual_probability: ScaleValue | None = None
    residual_impact: ScaleValue | None = None
    owner_id: uuid.UUID | None = None
    category: RiskCategory | None = None
    strategy: RiskStrategy | None = None
    state: RiskState = RiskState.identified
    action: str | None = Field(default=None, max_length=5000)
    due_date: date | None = None
    #: Jalon ou tâche menacé, du même projet
    task_id: uuid.UUID | None = None

    @model_validator(mode="after")
    def residual_pair(self):
        return _residual_pair(self)


class RiskPatch(BaseModel):
    """Seuls les champs envoyés changent ; `null` efface un champ facultatif."""

    label: str | None = Field(default=None, min_length=2, max_length=300)
    #: Ancienne saisie : place le risque selon la gravité (faible 1 × 2, moyenne 3 × 2…)
    severity: RiskSeverity | None = None
    probability: ScaleValue | None = None
    impact: ScaleValue | None = None
    residual_probability: ScaleValue | None = None
    residual_impact: ScaleValue | None = None
    owner_id: uuid.UUID | None = None
    category: RiskCategory | None = None
    strategy: RiskStrategy | None = None
    state: RiskState | None = None
    action: str | None = Field(default=None, max_length=5000)
    due_date: date | None = None
    closed: bool | None = None
    #: Jalon ou tâche menacé, du même projet ; `null` retire le lien
    task_id: uuid.UUID | None = None

    @model_validator(mode="after")
    def residual_pair(self):
        return _residual_pair(self)


class CrossRiskIn(BaseModel):
    """Risque transverse (rc.10, lot R4) : une direction ou un portefeuille, pas un projet."""

    scope: Literal["direction", "portfolio"]
    target_id: uuid.UUID
    label: str = Field(min_length=2, max_length=300)
    probability: ScaleValue = 2
    impact: ScaleValue = 2
    residual_probability: ScaleValue | None = None
    residual_impact: ScaleValue | None = None
    owner_id: uuid.UUID | None = None
    category: RiskCategory | None = None
    strategy: RiskStrategy | None = None
    state: RiskState = RiskState.identified
    action: str | None = Field(default=None, max_length=5000)
    due_date: date | None = None

    @model_validator(mode="after")
    def residual_pair(self):
        return _residual_pair(self)


class CrossRiskPatch(BaseModel):
    label: str | None = Field(default=None, min_length=2, max_length=300)
    probability: ScaleValue | None = None
    impact: ScaleValue | None = None
    residual_probability: ScaleValue | None = None
    residual_impact: ScaleValue | None = None
    owner_id: uuid.UUID | None = None
    category: RiskCategory | None = None
    strategy: RiskStrategy | None = None
    state: RiskState | None = None
    action: str | None = Field(default=None, max_length=5000)
    due_date: date | None = None
    closed: bool | None = None

    @model_validator(mode="after")
    def residual_pair(self):
        return _residual_pair(self)


class CrossRiskOut(BaseModel):
    id: uuid.UUID
    #: Code lisible (0.8.4, app/core/codes.py) : « P-12 », « T-4 »…
    code: str | None = None
    scope: Literal["direction", "portfolio"]
    target_id: uuid.UUID
    #: Nom de la direction ou du portefeuille
    target: str
    label: str
    severity: RiskSeverity
    probability: int
    impact: int
    criticality: int
    zone: RiskZone
    residual_probability: int | None = None
    residual_impact: int | None = None
    residual_criticality: int | None = None
    residual_zone: RiskZone | None = None
    owner: RiskOwner | None = None
    category: RiskCategory | None = None
    strategy: RiskStrategy | None = None
    state: RiskState
    action: str | None
    due_date: date | None
    closed: bool
    #: La personne peut le modifier (administration ou pilotage du périmètre)
    can_edit: bool = False


class CrossRiskTarget(BaseModel):
    """Direction ou portefeuille où la personne peut poser un risque transverse."""

    scope: Literal["direction", "portfolio"]
    id: uuid.UUID
    name: str
