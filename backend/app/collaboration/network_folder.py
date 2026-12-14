"""Dossier réseau au nom de chaque personne (1.0.8, lot 4) : routes du panneau Fichiers.

Le chemin `\\\\serveur\\partage\\dossier` relié au projet (1.0.2) s'ouvre ici avec les droits
Windows de la personne : double garde, d'abord ses droits sur le projet dans Setlines (un projet
invisible reste introuvable, même sans ticket), puis ceux de Windows, appliqués par le serveur
de fichiers à son identité déléguée. Un invité ou un prestataire n'y a pas accès : le chemin lui
est déjà masqué.

Rien n'est gardé : ni ticket, ni liste du dossier, ni contenu (réponses en `no-store`). Le
nom Windows de la personne (`membership.kerberos_name`) est réglé par l'administration.
"""

from __future__ import annotations

import re
import uuid
from collections.abc import Callable, Iterator
from datetime import datetime
from typing import Annotated, Any
from urllib.parse import quote

from fastapi import APIRouter, Depends, File, Form, Query, Request, Response, UploadFile, status
from fastapi.responses import StreamingResponse
from pydantic import BaseModel, Field
from sqlalchemy import func, select

from app.collaboration import negotiate, smb
from app.collaboration.negotiate import Acceptor, GssAcceptor, NegotiateRefused
from app.collaboration.smb import DelegatedShare, Location, Share, SmbError
from app.collaboration.storage import _numbered
from app.collaboration.uploads import checked
from app.core import kerberos
from app.core.auth import Context, Ctx, SettingsDep
from app.core.config import Settings
from app.core.refusals import Refusal, conflict, forbidden, invalid, not_found
from app.models import AccountType, FolderLink, Membership, Project
from app.projects.projects import log, project_for

router = APIRouter(prefix="/api", tags=["stockage"])

NO_STORE = {"Cache-Control": "no-store"}
#: Profondeur de sous-dossiers admise sous le dossier relié
MAX_DEPTH = 20
#: Essais de nom quand le fichier existe déjà (« plan (2).pdf »)
TRIES = 20


# --- Dépendances : remplacées dans les tests par un accepteur et un partage simulés ---


def acceptor(settings: SettingsDep) -> Acceptor | None:
    """Résolue avant la route : None quand le serveur n'est pas réglé (la garde refuse alors,
    après le contrôle du projet)."""
    cfg = kerberos.config(settings)
    return GssAcceptor(cfg) if cfg is not None else None


def opener() -> Callable[[Location, Any], Share]:
    return DelegatedShare


AcceptorDep = Annotated[Acceptor | None, Depends(acceptor)]
OpenerDep = Annotated[Callable[[Location, Any], Share], Depends(opener)]


def server_ready(settings: SettingsDep) -> bool:
    """Le serveur est réglé et sans défaut (lu au démarrage de chaque processus)."""
    return kerberos.ready()


ReadyDep = Annotated[bool, Depends(server_ready)]


# --- Modèles ---


class NetworkEntryOut(BaseModel):
    name: str
    folder: bool
    size: int
    modified: datetime | None


class NetworkOut(BaseModel):
    #: Chemin affiché, depuis le dossier relié (« Voirie › 2027 »)
    path: list[str]
    entries: list[NetworkEntryOut]
    can_upload: bool


class NetworkSettingsOut(BaseModel):
    #: Activé par l'organisation
    enabled: bool
    #: Serveur réglé pour (royaume, table de clés, serveurs de fichiers déclarés)
    server_ready: bool
    realm: str | None = None
    #: Nom à porter par le compte de service (`setspn -S HTTP/<nom>`)
    service_host: str | None = None
    servers: list[str] = []
    #: Membres dont le nom Windows est renseigné
    named_members: int = 0


class NetworkSettingsIn(BaseModel):
    enabled: bool


class KerberosNameIn(BaseModel):
    #: Vide : retiré (l'adresse de la personne sert alors de nom Windows)
    name: str | None = Field(default=None, max_length=256)


# --- Gardes ---


def _external(ctx: Context) -> bool:
    return ctx.membership.account_type in (AccountType.guest, AccountType.vendor)


def _unavailable() -> Refusal:
    return Refusal(
        status.HTTP_404_NOT_FOUND,
        "network_folder.off",
        "Dossier réseau au nom de chaque personne non activé",
    )


def _enabled(ctx: Context, ready: bool) -> None:
    if not ready or not ctx.tenant.network_folder:
        raise _unavailable()


def _sub(path: str | None) -> tuple[str, ...]:
    """Sous-chemin demandé (« Voirie/2027 ») : chaque segment vérifié, profondeur bornée."""
    parts = tuple(p for p in re.split(r"[/\\]", path or "") if p)
    if len(parts) > MAX_DEPTH:
        raise invalid("Chemin trop profond")
    try:
        return tuple(smb.segment(p) for p in parts)
    except SmbError as error:
        raise _refused(error) from None


def _refused(error: SmbError) -> Refusal:
    codes = {
        403: "network_folder.denied",
        404: "network_folder.missing",
        409: "network_folder.exists",
        422: "network_folder.name_refused",
        504: "network_folder.slow",
    }
    return Refusal(
        error.status if error.status in codes else status.HTTP_502_BAD_GATEWAY,
        codes.get(error.status, "network_folder.unavailable"),
        str(error),
    )


def _location(ctx: Context, settings: Settings, project: Project) -> Location:
    link = ctx.session.scalar(
        select(FolderLink).where(
            FolderLink.tenant_id == ctx.tenant.id,
            FolderLink.project_id == project.id,
            FolderLink.kind == "smb",
        )
    )
    if link is None or not link.path:
        raise conflict("Aucun chemin réseau relié à ce projet")
    cfg = kerberos.config(settings)
    try:
        return smb.locate(link.path, cfg.servers if cfg else ())
    except SmbError as error:
        if error.status == 403:
            raise Refusal(
                status.HTTP_403_FORBIDDEN, "network_folder.server_undeclared", str(error)
            ) from None
        raise _refused(error) from None


def _open(
    ctx: Context,
    settings: Settings,
    request: Request,
    project_id: uuid.UUID,
    need: str,
    ready: bool,
    acceptor: Acceptor | None,
    opener: Callable[[Location, Any], Share],
) -> tuple[Project, Any, Share, bytes | None]:
    """Double garde, dans cet ordre : droits Setlines sur le projet (404 si invisible), accès
    interne, fonction activée, chemin relié et serveur déclaré ; puis ticket Windows de la
    personne connectée. Rend le partage ouvert en son nom."""
    project, access = project_for(ctx, project_id, need)
    if _external(ctx) or access.vendor_view:
        raise forbidden("Le dossier réseau est réservé aux membres de l'organisation")
    _enabled(ctx, ready)
    location = _location(ctx, settings, project)
    cfg = kerberos.config(settings)
    if cfg is None or acceptor is None:
        raise _unavailable()
    try:
        accepted = negotiate.accept(
            acceptor,
            request.headers.get("authorization"),
            cfg.realm,
            ctx.membership.kerberos_name,
            ctx.user.email,
        )
    except NegotiateRefused as refused:
        raise refused.refusal() from None
    try:
        share = opener(location, accepted.delegated)
    except SmbError as error:
        raise _refused(error) from None
    return project, access, share, accepted.reply


def _headers(reply: bytes | None) -> dict[str, str]:
    """`no-store`, et la réponse d'authentification mutuelle quand la bibliothèque en donne."""
    import base64

    headers = dict(NO_STORE)
    if reply:
        headers["WWW-Authenticate"] = "Negotiate " + base64.b64encode(reply).decode()
    return headers


def _listing(share: Share, sub: tuple[str, ...], can_upload: bool) -> NetworkOut:
    try:
        entries = share.list(*sub)
    except SmbError as error:
        raise _refused(error) from None
    entries.sort(key=lambda e: (not e.folder, e.name.casefold()))
    return NetworkOut(
        path=list(sub),
        entries=[
            NetworkEntryOut(name=e.name, folder=e.folder, size=e.size, modified=e.modified)
            for e in entries
        ],
        can_upload=can_upload,
    )


# --- Routes du projet ---


@router.get("/projects/{project_id}/network", response_model=NetworkOut)
def read_network(
    project_id: uuid.UUID,
    request: Request,
    response: Response,
    ctx: Ctx,
    settings: SettingsDep,
    ready: ReadyDep,
    acceptor: AcceptorDep,
    opener: OpenerDep,
    path: Annotated[str | None, Query(max_length=2000)] = None,
) -> NetworkOut:
    """Le dossier relié (ou un sous-dossier), lu au nom de la personne."""
    sub = _sub(path)
    _, access, share, reply = _open(
        ctx, settings, request, project_id, "read", ready, acceptor, opener
    )
    with _closing(share):
        out = _listing(share, sub, access.can_update_progress)
    response.headers.update(_headers(reply))
    return out


@router.get("/projects/{project_id}/network/file")
def download_network(
    project_id: uuid.UUID,
    request: Request,
    ctx: Ctx,
    settings: SettingsDep,
    ready: ReadyDep,
    acceptor: AcceptorDep,
    opener: OpenerDep,
    path: Annotated[str, Query(max_length=2000)],
) -> StreamingResponse:
    """Un fichier du dossier, lu en flux au nom de la personne ; toujours en téléchargement."""
    sub = _sub(path)
    if not sub:
        raise invalid("Fichier attendu")
    _, _, share, reply = _open(ctx, settings, request, project_id, "read", ready, acceptor, opener)
    try:
        chunks = share.read(*sub)
    except SmbError as error:
        share.close()
        raise _refused(error) from None

    def stream() -> Iterator[bytes]:
        try:
            yield from chunks
        finally:
            share.close()

    name = sub[-1]
    headers = {
        **_headers(reply),
        "Content-Disposition": "attachment; filename*=UTF-8''" + quote(name, safe=""),
        "X-Content-Type-Options": "nosniff",
        "Content-Security-Policy": "sandbox; default-src 'none'",
    }
    return StreamingResponse(stream(), media_type="application/octet-stream", headers=headers)


@router.post("/projects/{project_id}/network/files", response_model=NetworkOut, status_code=201)
def upload_network(
    project_id: uuid.UUID,
    request: Request,
    response: Response,
    ctx: Ctx,
    settings: SettingsDep,
    ready: ReadyDep,
    acceptor: AcceptorDep,
    opener: OpenerDep,
    file: Annotated[UploadFile, File()],
    path: Annotated[str | None, Form(max_length=2000)] = None,
) -> NetworkOut:
    """Dépôt au nom de la personne : mêmes contrôles qu'un dépôt dans Setlines (type, plafond lu
    avant tout, macros, antivirus), puis écrit sur le partage, sans jamais remplacer un fichier
    existant ; rien sur le disque de Setlines."""
    sub = _sub(path)
    project, access, share, reply = _open(
        ctx, settings, request, project_id, "progress", ready, acceptor, opener
    )
    with _closing(share):
        name, data, _ = checked(ctx, settings, file, project, quota=False, user_id=ctx.user.id)
        try:
            name = smb.segment(name)
        except SmbError as error:
            raise _refused(error) from None

        for candidate in _numbered(name, TRIES):
            try:
                share.write(data, *sub, candidate)
                break
            except SmbError as error:
                if error.status != 409:
                    raise _refused(error) from None
        else:
            raise _refused(SmbError(409, "Un fichier porte déjà ce nom dans le dossier"))
        log(ctx, project, "update", f"Fichier déposé dans le dossier réseau : {candidate}")
        out = _listing(share, sub, access.can_update_progress)
    response.headers.update(_headers(reply))
    return out


class _closing:
    def __init__(self, share: Share) -> None:
        self.share = share

    def __enter__(self) -> Share:
        return self.share

    def __exit__(self, *exc: object) -> None:
        self.share.close()


# --- Administration ---


def _settings_out(ctx: Context, settings: Settings, ready: bool) -> NetworkSettingsOut:
    cfg = kerberos.config(settings)
    named = ctx.session.scalar(
        select(func.count(Membership.id)).where(
            Membership.tenant_id == ctx.tenant.id, Membership.kerberos_name.is_not(None)
        )
    )
    return NetworkSettingsOut(
        enabled=ctx.tenant.network_folder,
        server_ready=ready,
        realm=cfg.realm if cfg else None,
        service_host=cfg.service_host if cfg else None,
        servers=list(cfg.servers) if cfg else [],
        named_members=named or 0,
    )


@router.get("/admin/network-folder", response_model=NetworkSettingsOut)
def read_network_settings(ctx: Ctx, settings: SettingsDep, ready: ReadyDep) -> NetworkSettingsOut:
    ctx.require_admin()
    return _settings_out(ctx, settings, ready)


@router.put("/admin/network-folder", response_model=NetworkSettingsOut)
def set_network_settings(
    body: NetworkSettingsIn, ctx: Ctx, settings: SettingsDep, ready: ReadyDep
) -> NetworkSettingsOut:
    ctx.require_admin()
    if body.enabled and not ready:
        raise conflict(
            "Le serveur n'est pas réglé pour le dossier réseau : voir le guide d'installation"
        )
    if ctx.tenant.network_folder != body.enabled:
        ctx.tenant.network_folder = body.enabled
        ctx.log(
            "documents",
            "Dossier réseau au nom de chaque personne "
            + ("activé" if body.enabled else "désactivé"),
        )
    ctx.session.flush()
    return _settings_out(ctx, settings, ready)


@router.put("/admin/people/{membership_id}/kerberos-name", status_code=204)
def set_kerberos_name(
    membership_id: uuid.UUID, body: KerberosNameIn, ctx: Ctx, settings: SettingsDep
) -> Response:
    """Nom Windows d'un membre (`jdupont@AD.EXEMPLE.FR`) : seul un ticket à ce nom ouvre le
    dossier réseau en son nom. Un même nom ne sert qu'à un membre de l'organisation."""
    ctx.require_admin()
    m = ctx.session.get(Membership, membership_id)
    if m is None or m.tenant_id != ctx.tenant.id:
        raise not_found("Personne", code="person.not_found")
    name = (body.name or "").strip() or None
    if name is not None:
        cfg = kerberos.config(settings)
        expected = cfg.realm if cfg else None
        local, _, realm = name.rpartition("@")
        realm = realm.upper()
        if (
            not local
            or re.search(r"[\s/\\@]", local)
            or not kerberos.REALM.match(realm)
            or (expected is not None and realm != expected)
        ):
            raise invalid(
                f"Nom Windows attendu : identifiant@{expected or 'ROYAUME'}",
                field="name",
                code="network_folder.name_invalid",
            )
        name = f"{local}@{realm}"
        taken = ctx.session.scalar(
            select(Membership.id).where(
                Membership.tenant_id == ctx.tenant.id,
                Membership.id != m.id,
                func.lower(Membership.kerberos_name) == name.lower(),
            )
        )
        if taken is not None:
            raise conflict("Ce nom Windows est déjà celui d'un autre membre")
    if m.kerberos_name != name:
        m.kerberos_name = name
        ctx.log("people", "Nom Windows d'un membre " + ("renseigné" if name else "retiré"))
    ctx.session.flush()
    return Response(status_code=204)
