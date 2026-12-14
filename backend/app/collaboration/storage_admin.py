"""Réglage du stockage de l'entreprise par l'administration (1.0.2).

L'organisation choisit où vivent ses fichiers : Setlines (par défaut) ou son stockage. Elle
déclare la source (au socle : Nextcloud ou ownCloud, adresse et client OAuth créé chez eux, ou
un serveur WebDAV, adresse en https seule, chacun y entrant son identifiant ; Microsoft 365 en
Pro : adresse SharePoint, annuaire Entra et application dédiée),
puis le dossier racine sous lequel se crée le dossier de chaque projet. Le secret du
client est chiffré et jamais renvoyé. Revenir à Setlines désactive la source sans rien effacer :
dossiers reliés et comptes restent, prêts si l'on y revient.
"""

from __future__ import annotations

import re
from typing import Annotated
from urllib.parse import urlparse

from fastapi import APIRouter, status
from pydantic import BaseModel, Field
from sqlalchemy import func, select

from app.collaboration import nextcloud
from app.collaboration.docauth import KINDS, NotConnected, callback_url, client_of, token_for
from app.collaboration.sources import (
    CORE_KINDS,
    KIND_VALUES,
    SourceError,
    client_for,
    pro_available,
    uses_password,
)
from app.core.auth import Context, Ctx, SettingsDep
from app.core.config import Settings
from app.core.crypto import encrypt
from app.core.described import one_of
from app.core.outbound import Forbidden, check
from app.core.refusals import Refusal, conflict, invalid
from app.models import DocumentAccount, DocumentSource, FolderLink

router = APIRouter(prefix="/api", tags=["stockage"])

#: Annuaire Entra : identifiant (GUID) ou domaine vérifié
DIRECTORY = re.compile(r"^[A-Za-z0-9][A-Za-z0-9.-]{1,99}$")


def kinds(ctx: Context) -> list[str]:
    """Sources que l'organisation peut choisir."""
    return [*CORE_KINDS, *(k for k in ("graph", "google") if pro_available(k, ctx.tenant))]


class SourceOut(BaseModel):
    configured: bool
    kind: Annotated[str, one_of(*KIND_VALUES)] | None = None
    label: str | None = None
    base_url: str | None = None
    #: Annuaire Entra (Microsoft 365)
    directory: str | None = None
    client_id: str | None = None
    has_secret: bool = False
    enabled: bool = False
    root_name: str | None = None
    root_url: str | None = None
    #: Adresse de retour à déclarer chez la source
    callback_url: str
    #: Personnes qui ont relié leur compte ; projets qui ont un dossier
    accounts: int = 0
    linked_projects: int = 0
    #: Sources proposées : celles du socle, et Microsoft 365 si la licence Pro l'ouvre
    kinds: list[Annotated[str, one_of(*KIND_VALUES)]] = []
    #: La source déclarée n'est plus ouverte (licence) : les fichiers vivent dans Setlines
    unavailable: bool = False


class SourceIn(BaseModel):
    kind: Annotated[str, one_of(*KIND_VALUES)] = "nextcloud"
    #: Nextcloud, ownCloud : adresse du serveur ; serveur WebDAV : adresse du dossier commun ;
    #: Microsoft 365 : adresse SharePoint de l'organisation
    base_url: str = Field(min_length=8, max_length=300)
    directory: str | None = Field(default=None, max_length=100)
    #: Vide pour un serveur WebDAV (pas d'OAuth)
    client_id: str = Field(default="", max_length=200)
    #: Vide : secret inchangé
    client_secret: str | None = Field(default=None, max_length=500)
    enabled: bool = False


class RootIn(BaseModel):
    url: str = Field(min_length=8, max_length=1000)


def _source(ctx: Context) -> DocumentSource | None:
    return ctx.session.scalar(
        select(DocumentSource).where(DocumentSource.tenant_id == ctx.tenant.id)
    )


def _out(ctx: Context, settings: Settings) -> SourceOut:
    source = _source(ctx)
    if source is None:
        return SourceOut(configured=False, callback_url=callback_url(settings), kinds=kinds(ctx))
    count = lambda model: (  # noqa: E731
        ctx.session.scalar(
            select(func.count(model.id)).where(
                model.tenant_id == ctx.tenant.id, model.source_id == source.id
            )
        )
        or 0
    )
    return SourceOut(
        configured=True,
        kind=source.kind,
        label=KINDS.get(source.kind),
        base_url=source.base_url,
        directory=source.directory,
        client_id=source.client_id,
        has_secret=bool(source.client_secret_enc),
        enabled=source.enabled,
        root_name=source.root_name,
        root_url=source.root_url,
        callback_url=callback_url(settings),
        accounts=count(DocumentAccount),
        linked_projects=count(FolderLink),
        kinds=kinds(ctx),
        unavailable=client_for(source.kind, ctx.tenant) is None,
    )


@router.get("/admin/documents", response_model=SourceOut)
def read_source(ctx: Ctx, settings: SettingsDep) -> SourceOut:
    ctx.require_admin()
    return _out(ctx, settings)


@router.put("/admin/documents", response_model=SourceOut)
def save_source(body: SourceIn, ctx: Ctx, settings: SettingsDep) -> SourceOut:
    ctx.require_admin()
    if body.kind not in kinds(ctx):
        raise Refusal(status.HTTP_404_NOT_FOUND, "storage.missing", "Stockage non disponible")
    base = nextcloud.root(body.base_url)
    directory = (body.directory or "").strip() or None
    if body.kind == "graph":
        host = urlparse(base).hostname or ""
        # L'adresse des sites, pas celle des OneDrive (<organisation>-my) : celle-ci s'en déduit
        if (
            urlparse(base).scheme != "https"
            or not host.endswith(".sharepoint.com")
            or (host.removesuffix(".sharepoint.com").endswith("-my"))
        ):
            raise invalid("Adresse attendue : https://<organisation>.sharepoint.com")
        base = f"https://{urlparse(base).hostname}"
        if not directory or not DIRECTORY.match(directory):
            raise invalid("Annuaire Entra attendu : son identifiant ou son domaine")
    elif body.kind == "google":
        # Adresse fixe (appels écrits en dur chez Google) ; le domaine Workspace borne les comptes
        base = "https://drive.google.com"
        if not directory or "." not in directory or not DIRECTORY.match(directory):
            raise invalid("Domaine Google Workspace attendu, par exemple mairie.fr")
        directory = directory.lower()
    password = uses_password(client_for(body.kind, ctx.tenant))
    if password:
        # Chacun y enverra son mot de passe : jamais en clair sur le réseau
        if urlparse(base).scheme != "https":
            raise invalid("Adresse en https attendue")
    elif not body.client_id.strip():
        raise invalid("L'identifiant du client est nécessaire")
    try:
        check(settings, base)
    except Forbidden as error:
        raise invalid(str(error)) from None
    source = _source(ctx)
    if source is None:
        source = DocumentSource(tenant_id=ctx.tenant.id, kind=body.kind, client_id="")
        ctx.session.add(source)
    elif (
        source.kind != body.kind
        or (source.base_url or "") != base
        or (source.directory or None) != directory
    ):
        # Autre serveur : les références et les jetons de l'ancien n'y valent rien
        source.root_ref = source.root_name = source.root_url = None
        for model in (DocumentAccount, FolderLink):
            for row in ctx.session.scalars(
                select(model).where(model.tenant_id == ctx.tenant.id, model.source_id == source.id)
            ):
                ctx.session.delete(row)
    source.kind, source.base_url, source.directory = body.kind, base, directory
    source.client_id = body.client_id.strip()
    if body.client_secret:
        source.client_secret_enc = encrypt(settings, body.client_secret.strip())
    if body.enabled and not password and not source.client_secret_enc:
        raise invalid("Le secret du client est nécessaire")
    source.enabled = body.enabled
    where = "le stockage de l'entreprise" if body.enabled else "Setlines"
    ctx.log("documents", f"Fichiers des projets dans {where} ({KINDS[body.kind]}, {base})")
    ctx.session.flush()
    return _out(ctx, settings)


@router.put("/admin/documents/root", response_model=SourceOut)
def set_root(body: RootIn, ctx: Ctx, settings: SettingsDep) -> SourceOut:
    """Dossier racine des projets, choisi avec le compte de l'administrateur : il doit le voir."""
    ctx.require_admin()
    source = _source(ctx)
    if source is None or not source.enabled:
        raise conflict("Activez d'abord le stockage de l'entreprise")
    if client_for(source.kind, ctx.tenant) is None:
        raise Refusal(status.HTTP_404_NOT_FOUND, "storage.missing", "Stockage non disponible")
    try:
        account, token = token_for(ctx, settings, source)
    except NotConnected:
        raise conflict("Reliez d'abord votre compte (Mes sessions)") from None
    except SourceError:
        raise Refusal(
            status.HTTP_502_BAD_GATEWAY,
            "storage.unavailable",
            "Stockage de l'entreprise injoignable",
        ) from None
    try:
        entry = client_of(source).resolve(settings, source, account, token, body.url)
    except ValueError as error:
        raise invalid(str(error)) from None
    except SourceError as error:
        if error.status >= 500:
            raise Refusal(status.HTTP_502_BAD_GATEWAY, "storage.unavailable", str(error)) from None
        raise conflict(str(error)) from None
    if not entry.folder:
        raise invalid("Cette adresse n'est pas un dossier")
    source.root_ref, source.root_name, source.root_url = entry.ref, entry.name, entry.url
    ctx.log("documents", f"Dossier racine des projets : {entry.name}")
    ctx.session.flush()
    return _out(ctx, settings)
