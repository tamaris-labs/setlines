"""Tableau de bord composable (lot EI, rc.12) : la disposition de chacun.

Chaque personne masque, réaffiche et range les cartes de son tableau de bord ; la disposition
est gardée sur son appartenance à l'organisation (comme ses premiers pas et ses notifications),
pour la retrouver sur un autre appareil. Elle n'appartient qu'à elle : on ne lit et n'écrit que
la sienne, sans identifiant dans l'adresse.

Composer ne donne accès à rien : la disposition ne fait que filtrer et ranger les cartes que le
tableau de bord montre déjà selon le profil, les modules et les droits (une carte réservée à un
autre profil reste absente même si sa clé figure dans la disposition). Les clés forment une
liste fermée, validée ici et reprise dans `frontend/src/lib/dashboardLayout.ts`.
"""

from __future__ import annotations

from fastapi import APIRouter, HTTPException, status
from pydantic import BaseModel, Field

from app.core.auth import Context, Ctx

router = APIRouter(prefix="/api/dashboard", tags=["indicateurs"])

#: Cartes du tableau de bord, dans l'ordre par défaut de l'écran
CARDS: tuple[str, ...] = (
    "counts",
    "my_work",
    "my_week",
    "onboarding",
    "watch",
    "top_risks",
    "my_arbitrations",
    "pending_arbitrations",
    "meetings",
    "deadlines",
    "my_projects",
    "risk_matrix",
    "benefits",
    "team_load",
    # 0.4.3 : ajoutées seulement si la personne les choisit
    "my_load",
    "team_overload",
    "time_to_validate",
)


class LayoutIn(BaseModel):
    #: Ordre choisi ; les cartes absentes gardent leur place par défaut
    order: list[str] = Field(default_factory=list, max_length=len(CARDS))
    #: Cartes masquées
    hidden: list[str] = Field(default_factory=list, max_length=len(CARDS))


class LayoutOut(BaseModel):
    order: list[str]
    hidden: list[str]
    #: Vrai si la personne a composé son tableau de bord ; faux : disposition de son profil
    custom: bool


def _check(keys: list[str]) -> list[str]:
    unknown = [k for k in keys if k not in CARDS]
    if unknown:
        raise HTTPException(status.HTTP_422_UNPROCESSABLE_CONTENT, "Carte inconnue")
    if len(set(keys)) != len(keys):
        raise HTTPException(status.HTTP_422_UNPROCESSABLE_CONTENT, "Carte en double")
    return keys


def layout_out(ctx: Context) -> LayoutOut:
    raw = ctx.membership.dashboard
    if not isinstance(raw, dict):
        return LayoutOut(order=[], hidden=[], custom=False)
    # Une clé retirée du produit depuis l'enregistrement est ignorée, sans erreur
    order = [k for k in raw.get("order", []) if k in CARDS]
    hidden = [k for k in raw.get("hidden", []) if k in CARDS]
    return LayoutOut(order=order, hidden=hidden, custom=True)


@router.get("/layout", response_model=LayoutOut)
def read_layout(ctx: Ctx) -> LayoutOut:
    return layout_out(ctx)


@router.put("/layout", response_model=LayoutOut)
def save_layout(body: LayoutIn, ctx: Ctx) -> LayoutOut:
    """Ma disposition : ordre et cartes masquées, rangés sur mon appartenance."""
    ctx.membership.dashboard = {"order": _check(body.order), "hidden": _check(body.hidden)}
    ctx.session.flush()
    return layout_out(ctx)


@router.delete("/layout", response_model=LayoutOut)
def reset_layout(ctx: Ctx) -> LayoutOut:
    """Revenir à la disposition par défaut de mon profil."""
    ctx.membership.dashboard = None
    ctx.session.flush()
    return layout_out(ctx)
