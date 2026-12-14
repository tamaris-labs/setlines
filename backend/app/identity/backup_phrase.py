"""Phrase de chiffrement des sauvegardes (0.2.3, S5) : montrée à l'administrateur de
l'installation, qui confirme l'avoir rangée (coffre). Sans elle, les sauvegardes d'une machine
perdue sont illisibles. La phrase vient de l'environnement du serveur (BACKUP_PASSPHRASE) ; elle
n'est jamais écrite en base, dans un export, ni dans le journal (seule la consultation l'est,
sans la valeur)."""

from __future__ import annotations

from datetime import datetime

from fastapi import APIRouter, HTTPException, Response, status
from pydantic import BaseModel

from app.core.auth import Context, Ctx, SettingsDep, now
from app.core.config import Settings

router = APIRouter(prefix="/api", tags=["sauvegardes"])


class PhraseState(BaseModel):
    #: Faux : pas de phrase à montrer ici (démonstration, serveur hébergeant plusieurs
    #: organisations, ou installation sans chiffrement des sauvegardes)
    applicable: bool
    confirmed_at: datetime | None = None
    #: Production : le rappel reste affiché tant que la phrase n'est pas confirmée rangée.
    #: Évaluation : facultatif, sans rappel.
    reminder: bool = False


class PhraseOut(BaseModel):
    phrase: str


def applicable(ctx: Context, settings: Settings) -> bool:
    """Installation d'une seule organisation, avec une phrase : la phrase est celle du client.
    Sur un serveur hébergeant plusieurs organisations (opérateurs de plateforme), elle
    appartient à l'hébergeur et ne se montre à personne."""
    if not settings.backup_passphrase or ctx.tenant.is_demo:
        return False
    return not settings.platform_admins


@router.get("/admin/backup-phrase", response_model=PhraseState)
def phrase_state(ctx: Ctx, settings: SettingsDep) -> PhraseState:
    ctx.require_admin()
    if not applicable(ctx, settings):
        return PhraseState(applicable=False)
    confirmed = ctx.tenant.backup_phrase_confirmed_at
    return PhraseState(
        applicable=True,
        confirmed_at=confirmed,
        reminder=settings.env == "production" and confirmed is None,
    )


@router.post("/admin/backup-phrase/show", response_model=PhraseOut)
def phrase_show(response: Response, ctx: Ctx, settings: SettingsDep) -> PhraseOut:
    """Affiche la phrase à la demande de l'administrateur (jamais dans l'état ci-dessus)."""
    ctx.require_admin()
    if not applicable(ctx, settings):
        raise HTTPException(status.HTTP_404_NOT_FOUND, "Aucune phrase de sauvegarde à montrer")
    response.headers["Cache-Control"] = "no-store"
    ctx.log("settings", "Phrase des sauvegardes consultée")
    return PhraseOut(phrase=settings.backup_passphrase)


@router.post("/admin/backup-phrase/confirm", response_model=PhraseState)
def phrase_confirm(ctx: Ctx, settings: SettingsDep) -> PhraseState:
    ctx.require_admin()
    if not applicable(ctx, settings):
        raise HTTPException(status.HTTP_404_NOT_FOUND, "Aucune phrase de sauvegarde à confirmer")
    if ctx.tenant.backup_phrase_confirmed_at is None:
        ctx.tenant.backup_phrase_confirmed_at = now()
        ctx.log("settings", "Phrase des sauvegardes confirmée rangée")
    return PhraseState(applicable=True, confirmed_at=ctx.tenant.backup_phrase_confirmed_at)
