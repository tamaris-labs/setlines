"""Données d'un essai, par son administrateur (0.2.5) : charger un jeu d'exemple, repartir de zéro,
ou recharger un jeu, depuis les Paramètres, sans passer par la console de la plateforme.

Réservé à une organisation d'essai : à durée limitée (créée par la console avec une échéance) ou
installée en mode évaluation. Jamais la démonstration publique, jamais une organisation en
production. Repartir de zéro vide tout le contenu (app/organisation/sample_data.py, `clear`) : le
nom de
l'organisation est retapé, l'export est proposé avant, et l'opération est écrite au journal.
"""

from __future__ import annotations

import logging
import shutil
from pathlib import Path

from fastapi import APIRouter, HTTPException, status
from pydantic import BaseModel

from app.core.auth import Context, Ctx, SettingsDep
from app.core.config import Settings
from app.organisation import sample_data

router = APIRouter(prefix="/api/admin/trial-data", tags=["essai"])
logger = logging.getLogger(__name__)


class DatasetOut(BaseModel):
    id: str
    label: str


class TrialDataOut(BaseModel):
    #: Faux : organisation réelle ou démonstration publique, rien à proposer ici
    applicable: bool
    sample_dataset: str | None = None
    #: Vide : un jeu peut se charger sans repartir de zéro
    empty: bool = False
    datasets: list[DatasetOut] = []


class LoadIn(BaseModel):
    dataset: sample_data.DatasetName


class ResetIn(BaseModel):
    #: Le nom exact de l'organisation, retapé : tout son contenu part
    confirm_name: str
    #: Le jeu à charger ensuite ; aucun : l'organisation reste vide
    dataset: sample_data.DatasetName | None = None


def applicable(ctx: Context, settings: Settings) -> bool:
    tenant = ctx.tenant
    if tenant.is_demo:
        return False
    return bool(tenant.is_trial) or tenant.expires_at is not None or settings.env == "evaluation"


def _guard(ctx: Context, settings: Settings) -> None:
    ctx.require_admin()
    if not applicable(ctx, settings):
        raise HTTPException(status.HTTP_404_NOT_FOUND, "Réservé à une organisation d'essai")


def _state(ctx: Context, settings: Settings) -> TrialDataOut:
    if not applicable(ctx, settings):
        return TrialDataOut(applicable=False)
    return TrialDataOut(
        applicable=True,
        sample_dataset=ctx.tenant.sample_dataset,
        empty=sample_data.is_empty(ctx.session, ctx.tenant),
        datasets=[DatasetOut(id=k, label=v[0]) for k, v in sample_data.DATASETS.items()],
    )


def _label(dataset: str) -> str:
    return sample_data.DATASETS[dataset][0]


@router.get("", response_model=TrialDataOut)
def trial_data(ctx: Ctx, settings: SettingsDep) -> TrialDataOut:
    ctx.require_admin()
    return _state(ctx, settings)


@router.post("/load", response_model=TrialDataOut)
def load(body: LoadIn, ctx: Ctx, settings: SettingsDep) -> TrialDataOut:
    """Charge un jeu dans l'organisation vide ; sinon, il faut d'abord repartir de zéro."""
    _guard(ctx, settings)
    if not sample_data.is_empty(ctx.session, ctx.tenant):
        raise HTTPException(
            status.HTTP_409_CONFLICT,
            "L'organisation a déjà des données : repartez de zéro pour charger un jeu",
        )
    sample_data.load(ctx.session, ctx.tenant, body.dataset)
    ctx.log("settings", f"Jeu d'exemple chargé : {_label(body.dataset)}")
    ctx.session.flush()
    return _state(ctx, settings)


@router.post("/reset", response_model=TrialDataOut)
def reset(body: ResetIn, ctx: Ctx, settings: SettingsDep) -> TrialDataOut:
    """Vide l'organisation, puis charge le jeu demandé. Restent ses réglages, ses vraies
    personnes et leurs rôles sur l'organisation, et le journal des connexions."""
    _guard(ctx, settings)
    if body.confirm_name.strip() != ctx.tenant.name:
        raise HTTPException(status.HTTP_422_UNPROCESSABLE_CONTENT, "Le nom ne correspond pas")
    tenant_id = ctx.tenant.id
    before = ctx.tenant.sample_dataset
    sample_data.clear(ctx.session, ctx.tenant)
    # Le journal des actions est vidé avec le reste : l'entrée s'écrit après
    ctx.log(
        "settings",
        "Organisation remise à zéro"
        + (f" (jeu retiré : {_label(before)})" if before in sample_data.DATASETS else ""),
    )
    ctx.session.commit()  # commit volontaire : vider avant d'effacer les fichiers
    # Les fichiers déposés partent une fois le vidage validé, avant qu'un jeu en dépose d'autres
    root = Path(settings.storage_dir)
    for folder in (root / str(tenant_id), root / "attachments" / str(tenant_id)):
        shutil.rmtree(folder, ignore_errors=True)
    logger.warning("Essai : l'administrateur remet l'organisation %s à zéro", tenant_id)
    if body.dataset:
        sample_data.load(ctx.session, ctx.tenant, body.dataset)
        ctx.log("settings", f"Jeu d'exemple chargé : {_label(body.dataset)}")
        ctx.session.flush()
    return _state(ctx, settings)
