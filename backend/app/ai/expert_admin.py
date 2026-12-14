"""Paramétrage des experts (rc.14) : créer, compléter, exporter, importer. Administration seule.

- Un expert de l'éditeur se **complète** : consignes en plus, documents, plafond, masqué ou non.
  Ses consignes et son référentiel ne sont jamais renvoyés ni exportés.
- Un expert de l'organisation se crée : nom, description, consignes, outils, documents.
- L'export est un fichier JSON (« setlines-expert ») : ce que l'organisation a écrit, rien de
  l'éditeur. L'import crée un expert de l'organisation, ou complète l'expert de l'éditeur visé
  s'il ne l'est pas encore. Pas de bibliothèque partagée pour l'instant (cadrage, § 2).
"""

from __future__ import annotations

import json
import uuid
from typing import Annotated

from fastapi import APIRouter, File, HTTPException, UploadFile, status
from fastapi.responses import Response
from pydantic import BaseModel, Field, ValidationError

from app.ai.experts import DEFAULT_TOKEN_CAP, PUBLISHER, complement_of, offered
from app.ai.providers import MODEL_CHOICES
from app.ai.settings import resolve
from app.ai.tools import TOOLS
from app.core.auth import Context, Ctx, SettingsDep
from app.core.extensions import hook, licence_allows
from app.core.refusals import Refusal
from app.models import Expert, ExpertDocument

router = APIRouter(prefix="/api/ai/experts")

FORMAT = "setlines-expert"
MAX_DOCUMENTS = 20
MAX_CONTENT = 60_000
MAX_IMPORT = 2 * 1024 * 1024
#: Un nom de modèle : pas d'espace ni de caractère qui sortirait du champ (rc.17)
MODEL_PATTERN = r"^[\w.:/-]+$"


class DocumentOut(BaseModel):
    id: uuid.UUID
    title: str
    size: int
    created_by: str


class ExpertAdminOut(BaseModel):
    id: str  # clé de l'éditeur (« dsi ») ou identifiant
    origin: str  # « editeur » ou « organisation »
    name: str
    description: str
    #: consignes de l'organisation (jamais celles de l'éditeur)
    instructions: str
    tools: list[str]
    token_cap: int | None
    default_token_cap: int
    model: str | None
    active: bool
    documents: list[DocumentOut]


class ToolOut(BaseModel):
    name: str
    label: str
    description: str


class ModelsOut(BaseModel):
    default: str  # modèle de l'organisation, utilisé quand l'expert n'en a pas
    choices: list[str]
    #: modèle conseillé par expert de l'éditeur (rc.18) ; vide hors Anthropic
    advised: dict[str, str] = Field(default_factory=dict)


class ExpertIn(BaseModel):
    name: str = Field(min_length=2, max_length=80)
    description: str | None = Field(default=None, max_length=300)
    instructions: str | None = Field(default=None, max_length=8000)
    tools: list[str] = Field(default_factory=list, max_length=40)
    token_cap: int | None = Field(default=None, ge=5_000, le=400_000)
    model: str | None = Field(default=None, max_length=120, pattern=MODEL_PATTERN)
    active: bool = True


class ComplementIn(BaseModel):
    instructions: str | None = Field(default=None, max_length=8000)
    token_cap: int | None = Field(default=None, ge=5_000, le=400_000)
    model: str | None = Field(default=None, max_length=120, pattern=MODEL_PATTERN)
    active: bool = True


class ExportedDocument(BaseModel):
    title: str = Field(min_length=1, max_length=200)
    content: str = Field(min_length=1, max_length=MAX_CONTENT)


class ExportedExpert(BaseModel):
    format: str
    version: int = 1
    base: str | None = None  # expert de l'éditeur complété
    name: str = Field(min_length=2, max_length=80)
    description: str | None = Field(default=None, max_length=300)
    instructions: str | None = Field(default=None, max_length=8000)
    tools: list[str] = Field(default_factory=list, max_length=40)
    token_cap: int | None = Field(default=None, ge=5_000, le=400_000)
    model: str | None = Field(default=None, max_length=120, pattern=MODEL_PATTERN)
    documents: list[ExportedDocument] = Field(default_factory=list, max_length=MAX_DOCUMENTS)


# --- Lecture ---


def _docs(row: Expert | None) -> list[DocumentOut]:
    if row is None:
        return []
    return [
        DocumentOut(id=d.id, title=d.title, size=len(d.content), created_by=d.created_by)
        for d in row.documents
    ]


def _out_publisher(ctx: Context, key: str) -> ExpertAdminOut:
    e = PUBLISHER[key]
    row = complement_of(ctx, key)
    return ExpertAdminOut(
        id=key,
        origin="editeur",
        name=e.name,
        description=e.description,
        instructions=(row.instructions or "") if row else "",
        tools=[],
        token_cap=row.token_cap if row else None,
        default_token_cap=e.token_cap,
        model=row.model if row else None,
        active=row.active if row else True,
        documents=_docs(row),
    )


def _out_org(row: Expert) -> ExpertAdminOut:
    return ExpertAdminOut(
        id=str(row.id),
        origin="organisation",
        name=row.name,
        description=row.description or "",
        instructions=row.instructions or "",
        tools=list(row.tools or []),
        token_cap=row.token_cap,
        default_token_cap=DEFAULT_TOKEN_CAP,
        model=row.model,
        active=row.active,
        documents=_docs(row),
    )


def _org_rows(ctx: Context) -> list[Expert]:
    from sqlalchemy import select

    return list(
        ctx.session.scalars(
            select(Expert)
            .where(Expert.tenant_id == ctx.tenant.id, Expert.key.is_(None))
            .order_by(Expert.name)
        )
    )


@router.get("/admin", response_model=list[ExpertAdminOut])
def admin_list(ctx: Ctx) -> list[ExpertAdminOut]:
    ctx.require_admin()
    return [_out_publisher(ctx, k) for k in PUBLISHER if offered(k, ctx.tenant.sector)] + [
        _out_org(r) for r in _org_rows(ctx)
    ]


@router.get("/tools", response_model=list[ToolOut])
def tool_list(ctx: Ctx) -> list[ToolOut]:
    """Outils qu'un expert de l'organisation peut recevoir (toujours bornés par le profil)."""
    ctx.require_admin()
    return [
        ToolOut(name=t.name, label=t.label, description=t.description)
        for t in [*TOOLS.values(), *catalogue(ctx).values()]
    ]


@router.get("/models", response_model=ModelsOut)
def model_list(ctx: Ctx, settings: SettingsDep) -> ModelsOut:
    """Modèle de l'organisation et suggestions pour le paramétrage d'un expert (rc.17)."""
    ctx.require_admin()
    resolved = resolve(ctx.session, settings, ctx.tenant.id)
    advised = (
        {k: e.advised_model for k, e in PUBLISHER.items() if e.advised_model}
        if resolved.provider == "anthropic"
        else {}
    )
    return ModelsOut(
        default=resolved.model_or_default,
        choices=list(MODEL_CHOICES.get(resolved.provider, ())),
        advised=advised,
    )


# --- Écriture ---


def catalogue(ctx: Context) -> dict:
    """Gestes de l'assistant qu'un expert peut recevoir : version Pro avec licence (0.6.0)."""
    listed = hook("action_catalogue")
    if listed is None or not licence_allows("ai_actions", ctx.tenant):
        return {}
    return {t.name: t for t in listed()}


def _check_tools(ctx: Context, tools: list[str]) -> list[str]:
    known = catalogue(ctx)
    unknown = [t for t in tools if t not in TOOLS and t not in known]
    if unknown:
        raise Refusal(
            status.HTTP_422_UNPROCESSABLE_CONTENT,
            "expert.unknown_tool",
            "Outil inconnu : {names}",
            {"names": ", ".join(unknown)},
        )
    return list(dict.fromkeys(tools))


def _org_expert(ctx: Context, ref: str) -> Expert:
    try:
        expert_id = uuid.UUID(ref)
    except ValueError as error:
        raise HTTPException(status.HTTP_404_NOT_FOUND, "Expert introuvable") from error
    row = ctx.session.get(Expert, expert_id)
    if row is None or row.tenant_id != ctx.tenant.id or row.key:
        raise HTTPException(status.HTTP_404_NOT_FOUND, "Expert introuvable")
    return row


def _row_for(ctx: Context, ref: str, create: bool = False) -> Expert | None:
    """Ligne d'un expert : complément d'un expert de l'éditeur (créé au besoin) ou expert créé."""
    if ref in PUBLISHER:
        row = complement_of(ctx, ref)
        if row is None and create:
            row = Expert(
                tenant_id=ctx.tenant.id,
                key=ref,
                name=PUBLISHER[ref].name,
                tools=[],
                active=True,
                created_by=ctx.user.name,
            )
            ctx.session.add(row)
            ctx.session.flush()
        return row
    return _org_expert(ctx, ref)


@router.post("", response_model=ExpertAdminOut, status_code=201)
def create_expert(body: ExpertIn, ctx: Ctx) -> ExpertAdminOut:
    ctx.require_admin()
    row = Expert(
        tenant_id=ctx.tenant.id,
        key=None,
        name=body.name.strip(),
        description=(body.description or "").strip() or None,
        instructions=(body.instructions or "").strip() or None,
        tools=_check_tools(ctx, body.tools),
        token_cap=body.token_cap,
        model=body.model,
        active=body.active,
        created_by=ctx.user.name,
    )
    ctx.session.add(row)
    ctx.log("ai.expert", f"Expert créé : {row.name}")
    ctx.session.flush()
    return _out_org(row)


@router.put("/{ref}", response_model=ExpertAdminOut)
def update_expert(ref: str, body: ExpertIn | ComplementIn, ctx: Ctx) -> ExpertAdminOut:
    ctx.require_admin()
    if ref in PUBLISHER:
        data = ComplementIn.model_validate(body.model_dump(include=set(ComplementIn.model_fields)))
        row = _row_for(ctx, ref, create=True)
        row.instructions = (data.instructions or "").strip() or None
        row.token_cap = data.token_cap
        row.model = data.model
        row.active = data.active
        ctx.log("ai.expert", f"Expert de l'éditeur complété : {PUBLISHER[ref].name}")
        ctx.session.flush()
        return _out_publisher(ctx, ref)
    if not isinstance(body, ExpertIn):
        raise HTTPException(status.HTTP_422_UNPROCESSABLE_CONTENT, "Nom de l'expert manquant")
    row = _org_expert(ctx, ref)
    row.name = body.name.strip()
    row.description = (body.description or "").strip() or None
    row.instructions = (body.instructions or "").strip() or None
    row.tools = _check_tools(ctx, body.tools)
    row.token_cap = body.token_cap
    row.model = body.model
    row.active = body.active
    ctx.log("ai.expert", f"Expert modifié : {row.name}")
    ctx.session.flush()
    return _out_org(row)


@router.delete("/{ref}", status_code=204)
def delete_expert(ref: str, ctx: Ctx) -> Response:
    """Supprime un expert de l'organisation, ou retire le complément d'un expert de l'éditeur."""
    ctx.require_admin()
    row = _row_for(ctx, ref)
    if row is not None:
        ctx.log("ai.expert", f"Expert supprimé : {row.name} ({len(row.documents)} document(s))")
        ctx.session.delete(row)
        ctx.session.flush()
    return Response(status_code=204)


# --- Documents de référence ---


@router.post("/{ref}/documents", response_model=ExpertAdminOut, status_code=201)
def add_document(ref: str, ctx: Ctx, file: Annotated[UploadFile, File()]) -> ExpertAdminOut:
    """Texte d'un document (texte, Markdown, Word, PDF), gardé pour la recherche plein texte."""
    from app.ai.documents import DocumentError, extract_text

    ctx.require_admin()
    row = _row_for(ctx, ref, create=True)
    if len(row.documents) >= MAX_DOCUMENTS:
        raise Refusal(
            status.HTTP_422_UNPROCESSABLE_CONTENT,
            "expert.too_many_documents",
            "{max_documents} documents au plus par expert",
            {"max_documents": MAX_DOCUMENTS},
        )
    try:
        text = extract_text(file.filename or "", file.file.read())
    except DocumentError as error:
        raise HTTPException(status.HTTP_422_UNPROCESSABLE_CONTENT, str(error)) from error
    title = (file.filename or "Document").rsplit(".", 1)[0][:200]
    row.documents.append(
        ExpertDocument(tenant_id=ctx.tenant.id, title=title, content=text, created_by=ctx.user.name)
    )
    ctx.log("ai.expert", f"Document ajouté à l'expert {row.name} : {title}")
    ctx.session.flush()
    return _out_publisher(ctx, ref) if ref in PUBLISHER else _out_org(row)


@router.delete("/{ref}/documents/{document_id}", response_model=ExpertAdminOut)
def remove_document(ref: str, document_id: uuid.UUID, ctx: Ctx) -> ExpertAdminOut:
    ctx.require_admin()
    row = _row_for(ctx, ref)
    doc = next((d for d in (row.documents if row else []) if d.id == document_id), None)
    if doc is None:
        raise HTTPException(status.HTTP_404_NOT_FOUND, "Document introuvable")
    row.documents.remove(doc)
    ctx.log("ai.expert", f"Document retiré de l'expert {row.name} : {doc.title}")
    ctx.session.flush()
    return _out_publisher(ctx, ref) if ref in PUBLISHER else _out_org(row)


# --- Export et import ---


@router.get("/{ref}/export")
def export_expert(ref: str, ctx: Ctx) -> Response:
    """Ce que l'organisation a écrit : jamais les consignes ni le référentiel de l'éditeur."""
    ctx.require_admin()
    row = _row_for(ctx, ref)
    if ref in PUBLISHER:
        name, description, tools = PUBLISHER[ref].name, None, []
    else:
        name, description, tools = row.name, row.description, list(row.tools or [])
    payload = ExportedExpert(
        format=FORMAT,
        base=ref if ref in PUBLISHER else None,
        name=name,
        description=description,
        instructions=row.instructions if row else None,
        tools=tools,
        token_cap=row.token_cap if row else None,
        model=row.model if row else None,
        documents=[
            ExportedDocument(title=d.title, content=d.content[:MAX_CONTENT])
            for d in (row.documents if row else [])
        ],
    )
    ctx.log("ai.expert", f"Expert exporté : {name}")
    ctx.session.flush()
    return Response(
        json.dumps(payload.model_dump(), ensure_ascii=False, indent=2),
        media_type="application/json",
        headers={"Cache-Control": "private, no-store"},
    )


@router.post("/import", response_model=ExpertAdminOut, status_code=201)
def import_expert(ctx: Ctx, file: Annotated[UploadFile, File()]) -> ExpertAdminOut:
    ctx.require_admin()
    raw = file.file.read(MAX_IMPORT + 1)
    if len(raw) > MAX_IMPORT:
        raise HTTPException(status.HTTP_422_UNPROCESSABLE_CONTENT, "Fichier trop volumineux")
    try:
        data = ExportedExpert.model_validate(json.loads(raw.decode("utf-8")))
    except (ValueError, ValidationError) as error:
        raise HTTPException(
            status.HTTP_422_UNPROCESSABLE_CONTENT, "Ce fichier n'est pas un expert Setlines"
        ) from error
    if data.format != FORMAT:
        raise HTTPException(
            status.HTTP_422_UNPROCESSABLE_CONTENT, "Ce fichier n'est pas un expert Setlines"
        )
    tools = _check_tools(ctx, data.tools)
    if data.base:
        if data.base not in PUBLISHER:
            raise HTTPException(status.HTTP_422_UNPROCESSABLE_CONTENT, "Expert de base inconnu")
        if complement_of(ctx, data.base) is not None:
            raise Refusal(
                status.HTTP_409_CONFLICT,
                "expert.already_extended",
                "L'expert {name} est déjà complété : retirez son complément avant d'importer "
                "celui-ci",
                {"name": PUBLISHER[data.base].name},
            )
        row = _row_for(ctx, data.base, create=True)
    else:
        row = Expert(
            tenant_id=ctx.tenant.id,
            key=None,
            name=data.name.strip(),
            description=(data.description or "").strip() or None,
            tools=tools,
            active=True,
            created_by=ctx.user.name,
        )
        ctx.session.add(row)
    row.instructions = (data.instructions or "").strip() or None
    row.token_cap = data.token_cap
    row.model = data.model
    for d in data.documents:
        row.documents.append(
            ExpertDocument(
                tenant_id=ctx.tenant.id,
                title=d.title.strip(),
                content=d.content,
                created_by=ctx.user.name,
            )
        )
    ctx.log("ai.expert", f"Expert importé : {data.name} ({len(data.documents)} document(s))")
    ctx.session.flush()
    return _out_publisher(ctx, data.base) if data.base else _out_org(row)
