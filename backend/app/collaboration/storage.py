"""Dossier d'un projet dans le stockage de l'entreprise (1.0.2) et chemin Samba.

Quand l'organisation a choisi son stockage (Nextcloud au socle), le panneau Fichiers d'un projet
montre le dossier du projet chez la source, lu et écrit au nom de la personne ; Setlines ne garde
que sa référence stable, jamais le contenu ni la liste. Les équipes y travaillent aussi hors de
Setlines : ce qu'elles y déposent apparaît ici, et inversement.

**Double garde** : le droit Setlines (projet visible, sinon « introuvable » ; contribution pour
déposer ; modification du projet pour relier ou créer le dossier) et le droit de la source (jeton
de la personne). L'un ne remplace jamais l'autre ; Setlines ne modifie jamais les droits de la
source. Les prestataires ne lisent pas les fichiers d'un projet, comme dans Setlines.

Le chemin d'un partage réseau Samba (`\\\\serveur\\partage\\…`) se garde sur le projet, quel que
soit le mode, et se copie en un clic : un navigateur n'ouvre pas `file://` depuis une page https.
Il nomme des serveurs internes : masqué aux invités et aux prestataires.
"""

from __future__ import annotations

import re
import uuid
from datetime import datetime
from typing import Annotated

from fastapi import APIRouter, File, Form, HTTPException, Response, UploadFile, status
from pydantic import BaseModel, Field
from sqlalchemy import func, select

from app.collaboration.discussion import safe_name
from app.collaboration.docauth import (
    KINDS,
    NotConnected,
    account_of,
    client_of,
    forget,
    source_of,
    token_for,
)
from app.collaboration.sources import KIND_VALUES, Entry, SourceError
from app.collaboration.uploads import checked
from app.collaboration.vendor_folders import designated, source_refs
from app.core import kerberos
from app.core.auth import Context, Ctx, SettingsDep
from app.core.config import Settings
from app.core.described import one_of
from app.core.refusals import Refusal, conflict, invalid
from app.models import AccountType, Attachment, DocumentSource, FolderLink, Project
from app.projects.projects import forbidden, log, project_for

router = APIRouter(prefix="/api", tags=["stockage"])

NO_STORE = {"Cache-Control": "no-store"}
#: Sous-dossiers du dossier du projet : pièces jointes des tâches, et celles de la demande
TASKS = "Tâches"
REQUEST = "Demande"


class LinkOut(BaseModel):
    name: str
    url: str | None
    author: str


class EntryOut(BaseModel):
    ref: str
    name: str
    folder: bool
    size: int
    modified: datetime | None
    url: str
    #: Dossier partagé avec les prestataires du projet (1.0.4)
    vendors: bool = False


class StorageOut(BaseModel):
    #: « setlines » : les fichiers vivent dans Setlines (panneau habituel) ; « source » : chez
    #: le stockage de l'entreprise
    mode: Annotated[str, one_of("setlines", "source")]
    kind: Annotated[str, one_of(*KIND_VALUES)] | None = None
    label: str | None = None
    #: unlinked : aucun dossier relié ; connect : compte de la personne à relier ; ok ;
    #: denied : la source refuse ; missing : dossier disparu ; unavailable : source injoignable
    state: Annotated[
        str, one_of("unlinked", "connect", "ok", "denied", "missing", "unavailable")
    ] = "unlinked"
    link: LinkOut | None = None
    #: Dossier affiché (le dossier du projet ou l'un de ses sous-dossiers)
    folder: EntryOut | None = None
    entries: list[EntryOut] = []
    can_link: bool = False
    can_upload: bool = False
    #: Fichiers déjà dans Setlines avant le choix du stockage (« Documents d'avant »)
    earlier: int = 0
    #: Chemin Samba du projet ; vide pour un invité ou un prestataire
    smb_path: str | None = None
    #: Le chemin s'ouvre dans le panneau au nom de la personne (1.0.8, dossier réseau) : serveur
    #: réglé, fonction activée par l'organisation, membre interne ; sinon, chemin à copier
    network: bool = False
    #: Prestataire (1.0.4) : il ne voit et ne dépose que dans les dossiers partagés avec lui
    vendor: bool = False


def _entry(e: Entry) -> EntryOut:
    return EntryOut(
        ref=e.ref, name=e.name, folder=e.folder, size=e.size, modified=e.modified, url=e.url
    )


def _link(ctx: Context, project: Project, kind: str) -> FolderLink | None:
    return ctx.session.scalar(
        select(FolderLink).where(
            FolderLink.tenant_id == ctx.tenant.id,
            FolderLink.project_id == project.id,
            FolderLink.kind == kind,
        )
    )


def _project(ctx: Context, project_id: uuid.UUID, need: str = "read", vendor: bool = False):
    """`vendor` : la route sert aussi un prestataire, limité aux dossiers partagés (1.0.4)."""
    project, access = project_for(ctx, project_id, need)
    if access.vendor_view and not vendor:
        raise forbidden()
    return project, access


def _vendor_find(
    ctx: Context,
    settings: Settings,
    source: DocumentSource,
    account: str,
    token: str,
    project: Project,
    link: FolderLink,
    item: str | None,
) -> str | None:
    """Prestataire (1.0.4) : adresse de `item` s'il est l'un des dossiers partagés avec lui ou
    s'y trouve ; None sans `item` (sa racine : la liste de ses dossiers partagés)."""
    if item is None:
        return None
    for ref in sorted(source_refs(ctx, project.id)):
        try:
            # Le dossier partagé doit être dans celui du projet, puis `item` dans lui
            root = _find(settings, source, account, token, link, ref)
            if item == ref:
                return root
            return _find(settings, source, account, token, FolderLink(ref=ref), item)
        except SourceError as error:
            if error.status != 404:
                raise
    raise SourceError(404, "Dossier introuvable dans ce projet")


def _external(ctx: Context) -> bool:
    return ctx.membership.account_type in (AccountType.guest, AccountType.vendor)


def _earlier(ctx: Context, project: Project) -> int:
    return (
        ctx.session.scalar(
            select(func.count(Attachment.id)).where(
                Attachment.tenant_id == ctx.tenant.id,
                Attachment.target_type == "project",
                Attachment.target_id == project.id,
                Attachment.deleted_at.is_(None),
                Attachment.superseded_at.is_(None),
                Attachment.source_ref.is_(None),
            )
        )
        or 0
    )


def _refused(error: SourceError, link: FolderLink | None = None) -> HTTPException:
    """Refus de la source rendu à la personne ; 401 devient 409 (l'interface prend un 401 pour
    une session Setlines terminée)."""
    if error.status == 401:
        return conflict("Connexion au stockage expirée : reliez votre compte")
    if error.status == 403:
        # Le panneau nomme qui a relié le dossier : le message reste fixe, donc traduit
        return forbidden("Vous n'avez pas accès à ce dossier dans le stockage")
    if error.status == 404:
        return Refusal(status.HTTP_404_NOT_FOUND, "storage.missing", str(error))
    if error.status == 409:
        return conflict(str(error))
    if error.status == 503:
        # Coupe-circuit ouvert (1.0.4) : la source n'est pas rappelée tout de suite
        return Refusal(
            status.HTTP_503_SERVICE_UNAVAILABLE,
            "storage.paused",
            "Stockage de l'entreprise injoignable : nouvel essai dans quelques secondes",
        )
    if error.status == 504:
        return Refusal(
            status.HTTP_504_GATEWAY_TIMEOUT,
            "storage.slow",
            "Stockage de l'entreprise trop lent à répondre : réessayez",
        )
    return Refusal(
        status.HTTP_502_BAD_GATEWAY, "storage.unavailable", "Stockage de l'entreprise injoignable"
    )


def _session(ctx: Context, settings: Settings, source: DocumentSource) -> tuple[str, str]:
    """Compte et jeton de la personne ; 409 si elle doit relier son compte."""
    try:
        return token_for(ctx, settings, source)
    except NotConnected:
        raise conflict("Reliez d'abord votre compte au stockage de l'entreprise") from None
    except SourceError as error:
        raise _refused(error) from None


def _located(
    ctx: Context,
    settings: Settings,
    source: DocumentSource,
    link: FolderLink,
    item: str | None = None,
) -> tuple[str, str]:
    """Jeton, et chemin WebDAV du dossier relié, ou d'un de ses sous-dossiers (`item`) dont on
    vérifie qu'il est bien dedans."""
    account, token = _session(ctx, settings, source)
    try:
        href = _find(settings, source, account, token, link, item)
    except SourceError as error:
        if error.status == 401:
            forget(ctx, source)
        raise _refused(error, link) from None
    return token, href


def _find(
    settings: Settings,
    source: DocumentSource,
    account: str,
    token: str,
    link: FolderLink,
    item: str | None,
) -> str:
    """Adresse du dossier relié, ou d'un de ses sous-dossiers dont on vérifie qu'il est dedans."""
    client = client_of(source)
    href = client.locate(settings, source, account, token, link.ref or "")
    if item and item != link.ref:
        inner = client.locate(settings, source, account, token, item)
        if not client.within(settings, source, token, href, inner):
            raise SourceError(404, "Dossier introuvable dans ce projet")
        href = inner
    return href


def storage_out(
    ctx: Context, settings: Settings, project: Project, access, item: str | None = None
) -> StorageOut:
    smb = _link(ctx, project, "smb")
    out = StorageOut(
        mode="setlines",
        can_link=access.can_edit,
        smb_path=smb.path if smb is not None and not _external(ctx) else None,
        vendor=access.vendor_view,
    )
    out.network = bool(
        out.smb_path and ctx.tenant.network_folder and kerberos.ready() and not access.vendor_view
    )
    source = source_of(ctx)
    if source is None:
        return out
    out.mode, out.kind, out.label = "source", source.kind, KINDS.get(source.kind)
    # Un prestataire ne compte pas les fichiers du projet hors de ses dossiers (relecture 1.0.4)
    out.earlier = 0 if access.vendor_view else _earlier(ctx, project)
    link = _link(ctx, project, source.kind)
    if link is None or link.source_id != source.id:
        out.state = "unlinked"
        return out
    connected = account_of(ctx, source) is not None
    # Un invité sans compte chez la source ne voit ni le nom ni l'adresse du dossier ; un
    # prestataire jamais : il n'a que les dossiers partagés avec lui (1.0.4)
    if (connected or not _external(ctx)) and not access.vendor_view:
        out.link = LinkOut(name=link.name, url=link.web_url, author=link.author)
    try:
        account, token = token_for(ctx, settings, source)
    except NotConnected:
        out.state = "connect"
        return out
    except SourceError:
        out.state = "unavailable"
        return out
    try:
        if access.vendor_view:
            found = _vendor_find(ctx, settings, source, account, token, project, link, item)
            if found is None:
                out.state = "ok"
                out.entries = [
                    EntryOut(
                        ref=v.source_ref or "", name=v.name, folder=True, size=0, modified=None,
                        url="", vendors=True,
                    )
                    for v in designated(ctx, project.id)
                    if v.source_ref
                ]  # fmt: skip
                return out
            href = found
        else:
            href = _find(settings, source, account, token, link, item)
        here, inside = client_of(source).listing(settings, source, token, href)
    except SourceError as error:
        if error.status == 401:
            forget(ctx, source)
            out.state = "connect"
        else:
            out.state = {403: "denied", 404: "missing"}.get(error.status, "unavailable")
        return out
    out.state = "ok"
    out.folder = _entry(here)
    shared = source_refs(ctx, project.id)
    out.entries = [_entry(e) for e in inside]
    for entry in out.entries:
        entry.vendors = entry.ref in shared
    out.can_upload = access.can_update_progress and here.writable
    return out


@router.get("/projects/{project_id}/storage", response_model=StorageOut)
def read_storage(
    project_id: uuid.UUID,
    ctx: Ctx,
    settings: SettingsDep,
    response: Response,
    item: str | None = None,
) -> StorageOut:
    """Le dossier du projet chez la source, lu à chaque ouverture avec le jeton de la personne ;
    rien n'est gardé, ni par le serveur ni par l'application installée."""
    project, access = _project(ctx, project_id, vendor=True)
    response.headers.update(NO_STORE)
    return storage_out(ctx, settings, project, access, item)


class LinkIn(BaseModel):
    url: str = Field(min_length=8, max_length=1000)


def _keep(
    ctx: Context, project: Project, source: DocumentSource, entry: Entry, verb: str
) -> FolderLink:
    link = _link(ctx, project, source.kind)
    if link is None:
        link = FolderLink(tenant_id=ctx.tenant.id, project_id=project.id, kind=source.kind)
        ctx.session.add(link)
    link.source_id = source.id
    link.ref = entry.ref
    link.name = entry.name[:255]
    link.web_url = entry.url
    link.user_id, link.author = ctx.user.id, ctx.user.name
    log(ctx, project, "update", f"Dossier {KINDS[source.kind]} {verb} : {entry.name}")
    ctx.session.flush()
    return link


@router.post("/projects/{project_id}/storage/link", response_model=StorageOut)
def link_folder(
    project_id: uuid.UUID, body: LinkIn, ctx: Ctx, settings: SettingsDep, response: Response
) -> StorageOut:
    """Relier un dossier existant en collant son adresse : on ne relie que ce qu'on voit chez la
    source. Seule la référence stable est gardée, jamais l'adresse collée."""
    project, access = _project(ctx, project_id, "edit")
    source = _source(ctx)
    account, token = _session(ctx, settings, source)
    try:
        entry = client_of(source).resolve(settings, source, account, token, body.url)
    except ValueError as error:
        raise invalid(str(error)) from None
    except SourceError as error:
        raise _refused(error) from None
    if not entry.folder:
        raise invalid("Cette adresse n'est pas un dossier")
    _keep(ctx, project, source, entry, "relié")
    response.headers.update(NO_STORE)
    return storage_out(ctx, settings, project, access)


def _source(ctx: Context) -> DocumentSource:
    source = source_of(ctx)
    if source is None:
        raise conflict("Les fichiers de l'organisation vivent dans Setlines")
    return source


def folder_name(project: Project) -> str:
    return safe_name(f"{project.code} {project.name}" if project.code else project.name)[:120]


def _create(ctx: Context, settings: Settings, project: Project, source: DocumentSource) -> Entry:
    if not source.root_ref:
        raise conflict(
            "Aucun dossier racine choisi par l'administration : reliez un dossier existant"
        )
    account, token = _session(ctx, settings, source)
    client = client_of(source)
    try:
        parent = client.locate(settings, source, account, token, source.root_ref)
        return client.make_folder(settings, source, token, parent, folder_name(project))
    except SourceError as error:
        raise _refused(error) from None


@router.post("/projects/{project_id}/storage/create", response_model=StorageOut)
def create_folder(
    project_id: uuid.UUID, ctx: Ctx, settings: SettingsDep, response: Response
) -> StorageOut:
    """Créer le dossier du projet sous le dossier racine, avec l'identité de la personne."""
    project, access = _project(ctx, project_id, "edit")
    source = _source(ctx)
    _keep(ctx, project, source, _create(ctx, settings, project, source), "créé")
    response.headers.update(NO_STORE)
    return storage_out(ctx, settings, project, access)


def prepare(ctx: Context, settings: Settings, project: Project) -> None:
    """À la création d'un projet : son dossier chez la source, si l'organisation a choisi son
    stockage et un dossier racine, et que la personne a relié son compte. Sans quoi le panneau
    propose de le créer ou de le relier ; la création du projet n'échoue jamais pour autant."""
    source = source_of(ctx)
    if source is None or not source.root_ref or account_of(ctx, source) is None:
        return
    if _link(ctx, project, source.kind) is not None:
        return
    try:
        entry = _create(ctx, settings, project, source)
    except HTTPException:
        return
    _keep(ctx, project, source, entry, "créé")


@router.delete("/projects/{project_id}/storage/link", response_model=StorageOut)
def unlink_folder(
    project_id: uuid.UUID, ctx: Ctx, settings: SettingsDep, response: Response
) -> StorageOut:
    """Délier : le dossier et ses fichiers restent chez la source, intacts."""
    project, access = _project(ctx, project_id, "edit")
    source = _source(ctx)
    link = _link(ctx, project, source.kind)
    if link is not None:
        log(ctx, project, "update", f"Dossier {KINDS[source.kind]} délié : {link.name}")
        ctx.session.delete(link)
        ctx.session.flush()
    response.headers.update(NO_STORE)
    return storage_out(ctx, settings, project, access)


class SubfolderIn(BaseModel):
    name: str = Field(min_length=1, max_length=120)
    item: str | None = Field(default=None, max_length=300)


@router.post("/projects/{project_id}/storage/folders", response_model=StorageOut)
def new_subfolder(
    project_id: uuid.UUID,
    body: SubfolderIn,
    ctx: Ctx,
    settings: SettingsDep,
    response: Response,
) -> StorageOut:
    project, access = _project(ctx, project_id, "progress")
    source = _source(ctx)
    link = _link(ctx, project, source.kind)
    if link is None:
        raise conflict("Aucun dossier relié à ce projet")
    token, href = _located(ctx, settings, source, link, body.item)
    name = safe_name(body.name)
    try:
        client_of(source).make_folder(settings, source, token, href, name)
    except SourceError as error:
        raise _refused(error, link) from None
    log(ctx, project, "update", f"Dossier créé chez {KINDS[source.kind]} : {name}")
    response.headers.update(NO_STORE)
    return storage_out(ctx, settings, project, access, body.item)


@router.post("/projects/{project_id}/storage/files", response_model=StorageOut, status_code=201)
def upload_to_source(
    project_id: uuid.UUID,
    ctx: Ctx,
    settings: SettingsDep,
    response: Response,
    file: Annotated[UploadFile, File()],
    item: Annotated[str | None, Form(max_length=300)] = None,
) -> StorageOut:
    """Dépôt au nom de la personne : mêmes contrôles qu'un dépôt dans Setlines (type, plafond,
    macros, antivirus), puis écrit chez la source et oublié ; rien sur le disque de Setlines."""
    project, access = _project(ctx, project_id, "progress", vendor=True)
    source = _source(ctx)
    link = _link(ctx, project, source.kind)
    if link is None:
        raise conflict("Aucun dossier relié à ce projet")
    name, data, _ = checked(ctx, settings, file, project, quota=False, user_id=ctx.user.id)
    if access.vendor_view:
        # Prestataire : seulement dans un dossier partagé avec lui, ou l'un de ses sous-dossiers
        account, token = _session(ctx, settings, source)
        try:
            found = _vendor_find(ctx, settings, source, account, token, project, link, item)
        except SourceError as error:
            raise _refused(error, link) from None
        if found is None:
            raise forbidden("Dossier non partagé avec les prestataires du projet")
        href = found
    else:
        token, href = _located(ctx, settings, source, link, item)
    try:
        client_of(source).upload(settings, source, token, href, name, data)
    except SourceError as error:
        raise _refused(error, link) from None
    log(ctx, project, "update", f"Fichier déposé chez {KINDS[source.kind]} : {name}")
    response.headers.update(NO_STORE)
    return storage_out(ctx, settings, project, access, item)


def to_source(
    ctx: Context, settings: Settings, project: Project, subfolder: str, name: str, data: bytes
) -> Entry | None:
    """Pièce jointe rangée dans un sous-dossier du dossier du projet (« Tâches », « Demande »),
    au nom de la personne. None : le projet n'a pas de dossier chez la source, ou un invité ou
    un prestataire n'y a pas de compte (la pièce reste dans Setlines). 409 : la personne doit
    relier son compte. Un nom déjà pris reçoit un numéro (« compte-rendu (2).pdf »)."""
    source = source_of(ctx)
    if source is None:
        return None
    link = _link(ctx, project, source.kind)
    if link is None or (_external(ctx) and account_of(ctx, source) is None):
        return None
    token, href = _located(ctx, settings, source, link)
    client = client_of(source)
    try:
        inner = client.child_folder(settings, source, token, href, subfolder)
        for candidate in _numbered(name):
            try:
                return client.upload(settings, source, token, inner.href, candidate, data)
            except SourceError as error:
                if error.status != 409:
                    raise
        raise SourceError(409, "Un élément porte déjà ce nom à cet endroit")
    except SourceError as error:
        raise _refused(error, link) from None


def _numbered(name: str, tries: int = 20):
    """Le nom, puis « nom (2).ext », « nom (3).ext »…"""
    stem, dot, ext = name.rpartition(".")
    if not stem:
        stem, dot, ext = name, "", ""
    yield name
    for n in range(2, tries + 1):
        yield f"{stem} ({n}){dot}{ext}"


# --- Chemin Samba ---

SMB = re.compile(r"^\\\\[^\\/:*?\"<>|\x00-\x1f]+(\\[^\\/:*?\"<>|\x00-\x1f]+)+\\?$")


class SmbIn(BaseModel):
    #: Vide : chemin retiré
    path: str | None = Field(default=None, max_length=500)


@router.put("/projects/{project_id}/smb", response_model=StorageOut)
def set_smb(
    project_id: uuid.UUID, body: SmbIn, ctx: Ctx, settings: SettingsDep, response: Response
) -> StorageOut:
    """Chemin du dossier sur un partage réseau (`\\\\serveur\\partage\\…`) ; Setlines ne lit rien,
    les droits restent ceux de Windows."""
    project, access = _project(ctx, project_id, "edit")
    path = (body.path or "").strip()
    link = _link(ctx, project, "smb")
    if not path:
        if link is not None:
            ctx.session.delete(link)
            log(ctx, project, "update", "Chemin du partage réseau retiré")
    else:
        if not SMB.match(path):
            raise invalid("Chemin attendu : \\\\serveur\\partage\\dossier")
        if link is None:
            link = FolderLink(tenant_id=ctx.tenant.id, project_id=project.id, kind="smb")
            ctx.session.add(link)
        link.path, link.name = path, path.rstrip("\\").rsplit("\\", 1)[-1][:255]
        link.user_id, link.author = ctx.user.id, ctx.user.name
        log(ctx, project, "update", f"Chemin du partage réseau : {path}")
    ctx.session.flush()
    response.headers.update(NO_STORE)
    return storage_out(ctx, settings, project, access)
