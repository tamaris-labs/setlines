"""Dossiers d'un projet partagés avec ses prestataires (1.0.4, choix « A » du 11/12).

Le responsable du projet désigne un ou plusieurs dossiers ; un prestataire du projet n'y voit et
n'y dépose que là, rien d'autre des fichiers du projet. Vaut pour les dossiers de Setlines
(sous-dossiers compris) et pour ceux du stockage de l'entreprise (référence stable chez la
source ; la source garde en plus ses propres droits, lus avec le compte du prestataire).

Ce qu'un prestataire ne fait jamais, même dans un dossier partagé : créer, renommer, déplacer ou
retirer un dossier ou un fichier, partager par lien, lire les versions anciennes. Ces routes
gardent leur refus (`files._project`).
"""

from __future__ import annotations

import uuid

from fastapi import APIRouter
from pydantic import BaseModel, Field
from sqlalchemy import delete, select

from app.collaboration.models import Folder, VendorFolder
from app.core.auth import Context, Ctx
from app.core.refusals import invalid, not_found
from app.projects.projects import forbidden, log, project_for

router = APIRouter(prefix="/api", tags=["fichiers"])


class VendorFolderOut(BaseModel):
    id: uuid.UUID
    folder_id: uuid.UUID | None
    source_ref: str | None
    name: str


class VendorFolderIn(BaseModel):
    """Un dossier de Setlines (`folder_id`) ou du stockage de l'entreprise (`source_ref`)."""

    folder_id: uuid.UUID | None = None
    source_ref: str | None = Field(default=None, min_length=1, max_length=300)
    name: str = Field(default="", max_length=255)
    shared: bool


def designated(ctx: Context, project_id: uuid.UUID) -> list[VendorFolder]:
    return list(
        ctx.session.scalars(
            select(VendorFolder)
            .where(VendorFolder.project_id == project_id)
            .order_by(VendorFolder.name)
        )
    )


def reachable(ctx: Context, project_id: uuid.UUID) -> set[uuid.UUID]:
    """Dossiers de Setlines ouverts aux prestataires : les désignés et leurs sous-dossiers."""
    roots = {v.folder_id for v in designated(ctx, project_id) if v.folder_id}
    if not roots:
        return set()
    children: dict[uuid.UUID, list[uuid.UUID]] = {}
    for f in ctx.session.scalars(select(Folder).where(Folder.project_id == project_id)):
        if f.parent_id:
            children.setdefault(f.parent_id, []).append(f.id)
    out, todo = set(), list(roots)
    while todo:
        current = todo.pop()
        if current not in out:
            out.add(current)
            todo.extend(children.get(current, []))
    return out


def source_refs(ctx: Context, project_id: uuid.UUID) -> set[str]:
    """Dossiers du stockage de l'entreprise ouverts aux prestataires (références stables)."""
    return {v.source_ref for v in designated(ctx, project_id) if v.source_ref}


def check_vendor_folder(ctx: Context, project_id: uuid.UUID, folder_id: uuid.UUID | None) -> None:
    """Un prestataire ne dépose et ne lit que dans un dossier partagé avec lui."""
    if folder_id is None or folder_id not in reachable(ctx, project_id):
        raise forbidden("Dossier non partagé avec les prestataires du projet")


def vendor_may_open(ctx: Context, attachment) -> bool:
    """Fichier d'un projet ouvert par un prestataire : seulement dans un dossier partagé avec
    lui. Faux pour toute autre personne, qui passe par la règle commune des documents."""
    _, access = project_for(ctx, attachment.target_id, "read")
    return (
        access.vendor_view
        # Version remplacée : jamais, même par son identifiant (relecture sécurité 1.0.4)
        and attachment.superseded_at is None
        and attachment.folder_id in reachable(ctx, attachment.target_id)
    )


def _out(ctx: Context, project_id: uuid.UUID) -> list[VendorFolderOut]:
    return [
        VendorFolderOut(id=v.id, folder_id=v.folder_id, source_ref=v.source_ref, name=v.name)
        for v in designated(ctx, project_id)
    ]


@router.get("/projects/{project_id}/vendor-folders", response_model=list[VendorFolderOut])
def list_vendor_folders(project_id: uuid.UUID, ctx: Ctx) -> list[VendorFolderOut]:
    """Membres de l'équipe et prestataires du projet ; un invité (partenaire) n'en a pas l'usage."""
    _, access = project_for(ctx, project_id, "read")
    if access.external_view and not access.vendor_view:
        raise forbidden()
    return _out(ctx, project_id)


@router.put("/projects/{project_id}/vendor-folders", response_model=list[VendorFolderOut])
def set_vendor_folder(
    project_id: uuid.UUID, body: VendorFolderIn, ctx: Ctx
) -> list[VendorFolderOut]:
    """Partager un dossier avec les prestataires du projet, ou le leur retirer : responsable du
    projet (modification), jamais un extérieur."""
    project, access = project_for(ctx, project_id, "edit")
    if access.external_view:
        raise forbidden()
    if (body.folder_id is None) == (body.source_ref is None):
        raise invalid("Un dossier de Setlines ou du stockage, l'un des deux", field="folder_id")
    name = body.name.strip()
    if body.folder_id is not None:
        folder = ctx.session.get(Folder, body.folder_id)
        if folder is None or folder.project_id != project.id:
            raise not_found("Dossier")
        name = folder.name
        same = VendorFolder.folder_id == body.folder_id
    else:
        same = VendorFolder.source_ref == body.source_ref
    if not name:
        raise invalid("Nom du dossier manquant", field="name")
    existing = ctx.session.scalar(
        select(VendorFolder).where(VendorFolder.project_id == project.id, same)
    )
    if body.shared and existing is None:
        ctx.session.add(
            VendorFolder(
                tenant_id=ctx.tenant.id,
                project_id=project.id,
                folder_id=body.folder_id,
                source_ref=body.source_ref,
                name=name[:255],
            )
        )
        log(ctx, project, "update", f"Dossier partagé avec les prestataires : {name}")
    elif not body.shared and existing is not None:
        ctx.session.execute(delete(VendorFolder).where(VendorFolder.id == existing.id))
        log(ctx, project, "update", f"Dossier retiré aux prestataires : {existing.name}")
    ctx.session.flush()
    return _out(ctx, project.id)
