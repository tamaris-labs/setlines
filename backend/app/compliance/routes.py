"""Routes de la conformité (0.5.3, L12).

Droits (plan § 6) :
- lire l'état d'un projet : un membre qui lit le projet (ni prestataire, ni invité) ;
- cocher un point : le responsable du projet (`can_edit`), ou un référent conformité désigné par
  l'administration, sur les projets qu'il lit, par un contrôle propre à la route (membre, projet
  lu, jamais un prestataire), sans élargir `can_edit` ; « sans objet » demande son motif ;
- régler les check-lists, les types numériques, les référents et le statut NIS 2 :
  l'administration ;
- module coupé : rien n'est rendu, rien ne s'écrit ; le statut NIS 2 reste, car il vaut pour
  toute organisation.
Un projet invisible est « introuvable » ; ses points ne sont ni nommés ni comptés.
"""

from __future__ import annotations

import uuid
from typing import cast

from fastapi import APIRouter, HTTPException, status
from sqlalchemy import select

from app.compliance.gate import CLOSED_STATES, summary
from app.compliance.models import (
    ComplianceItem,
    ComplianceTemplate,
    ComplianceTemplateType,
    ProjectCompliance,
)
from app.compliance.schemas import (
    ChecklistOut,
    DocumentRef,
    Gate,
    Health,
    IdsIn,
    ItemIn,
    ItemOut,
    Mode,
    Nis2,
    Nis2In,
    PersonOut,
    PointIn,
    PointOut,
    PortfolioComplianceOut,
    PortfolioProjectOut,
    ProjectComplianceOut,
    ScopeKind,
    SettingsOut,
    StandardOut,
    State,
    TemplateCreate,
    TemplateIn,
    TemplateOut,
    TypeOut,
)
from app.compliance.service import (
    active_templates,
    applies,
    digital_types,
    enabled,
    item_of,
    rows_of,
)
from app.compliance.standards import BY_KEY, NIS2_NOTE, for_sector
from app.core.auth import Context, Ctx, now
from app.core.refusals import invalid
from app.core.switches import require_module
from app.models import Attachment, Membership, Project, ProjectStatus, ProjectType, User
from app.projects.projects import log, project_for

router = APIRouter(prefix="/api", tags=["conformité"])

NIS2_LABEL = {
    "essential": "entité essentielle",
    "important": "entité importante",
    "not_concerned": "non concernée",
    "unknown": "à déterminer",
}
STATE_LABEL = {"todo": "à faire", "done": "fait", "not_applicable": "sans objet"}
NEXT_GATE: dict[ProjectStatus, Gate] = {
    ProjectStatus.draft: "launch",
    ProjectStatus.active: "closeout",
    ProjectStatus.suspended: "closeout",
}


def is_referent(ctx: Context) -> bool:
    return bool(ctx.actor.is_member and getattr(ctx.membership, "compliance_referent", False))


def _read_project(ctx: Context, project_id: uuid.UUID):
    """Le projet, lu par un membre ; sinon « introuvable », comme un projet invisible."""
    project, access = project_for(ctx, project_id, "read")
    if not ctx.actor.is_member or access.vendor_view or access.masked:
        raise HTTPException(status.HTTP_404_NOT_FOUND, "Projet introuvable")
    return project, access


def _documents(ctx: Context, project: Project) -> list[DocumentRef]:
    rows = ctx.session.scalars(
        select(Attachment)
        .where(
            Attachment.tenant_id == ctx.tenant.id,
            Attachment.project_id == project.id,
            Attachment.deleted_at.is_(None),
            Attachment.superseded_at.is_(None),
        )
        .order_by(Attachment.filename)
    )
    return [DocumentRef(id=a.id, filename=a.filename, url=f"/api/attachments/{a.id}") for a in rows]


def project_state(ctx: Context, project: Project, with_people: bool = True) -> ProjectComplianceOut:
    """L'état de conformité d'un projet déjà lu avec ses droits : check-lists actives qui
    s'appliquent, puis les points cochés dont le modèle a été retiré (libellé figé)."""
    templates = active_templates(ctx)
    digital = digital_types(ctx)
    rows = rows_of(ctx, [project.id])
    docs = {d.id: d for d in _documents(ctx, project)}
    next_gate = NEXT_GATE.get(project.status)
    lists, missing_all, blocked = [], 0, False
    for t in templates:
        if not applies(t, project, digital):
            continue
        pts = []
        for item in t.items:
            row = rows.get((project.id, item.id))
            pts.append(
                PointOut(
                    item_id=item.id,
                    label=row.label if row and row.state != "todo" else item.label,
                    help=item.help,
                    required=item.required,
                    needs_document=item.needs_document,
                    state=cast(State, row.state) if row else "todo",
                    reason=row.reason if row else None,
                    document=docs.get(row.attachment_id) if row and row.attachment_id else None,
                    author=row.author if row and with_people else None,
                    updated_at=row.updated_at if row else None,
                )
            )
        done = sum(1 for p in pts if p.state in CLOSED_STATES)
        missing = sum(1 for p in pts if p.required and p.state not in CLOSED_STATES)
        missing_all += missing
        blocked = blocked or (missing > 0 and t.mode == "block" and t.gate == next_gate)
        lists.append(
            ChecklistOut(
                template_id=t.id, name=t.name, gate=cast(Gate, t.gate), mode=cast(Mode, t.mode),
                done=done,
                total=len(pts), missing_required=missing, summary=summary(done, len(pts), missing),
                points=pts,
            )
        )  # fmt: skip
    health: Health = "blocked" if blocked else "missing" if missing_all else "ok"
    return ProjectComplianceOut(
        enabled=True,
        checklists=lists,
        missing_required=missing_all,
        health=health,
        can_check=False,
        documents=list(docs.values()),
    )


def _empty() -> ProjectComplianceOut:
    return ProjectComplianceOut(
        enabled=False, checklists=[], missing_required=0, health="ok", can_check=False
    )


def can_check(ctx: Context, access) -> bool:
    return not access.closed and (access.can_edit or is_referent(ctx))


@router.get("/projects/{project_id}/compliance", response_model=ProjectComplianceOut)
def read_project_compliance(project_id: uuid.UUID, ctx: Ctx) -> ProjectComplianceOut:
    project, access = _read_project(ctx, project_id)
    if not enabled(ctx):
        return _empty()
    out = project_state(ctx, project)
    out.can_check = can_check(ctx, access)
    if not out.can_check:
        out.documents = []
    return out


@router.put("/projects/{project_id}/compliance/{item_id}", response_model=ProjectComplianceOut)
def check_point(
    project_id: uuid.UUID, item_id: uuid.UUID, body: PointIn, ctx: Ctx
) -> ProjectComplianceOut:
    project, access = _read_project(ctx, project_id)
    require_module(ctx.tenant, "compliance")
    if not can_check(ctx, access):
        raise HTTPException(
            status.HTTP_403_FORBIDDEN,
            "Le responsable du projet ou un référent conformité coche les points",
        )
    item = item_of(ctx, item_id)
    template = ctx.session.get(ComplianceTemplate, item.template_id)
    applied = template is not None and applies(template, project, digital_types(ctx))
    if template is None or not template.active or not applied:
        raise HTTPException(status.HTTP_404_NOT_FOUND, "Point de conformité introuvable")
    reason = (body.reason or "").strip() or None
    if body.state == "not_applicable" and (reason is None or len(reason) < 3):
        raise HTTPException(
            status.HTTP_422_UNPROCESSABLE_CONTENT,
            "Dites en une phrase pourquoi ce point ne s'applique pas",
        )
    if body.attachment_id is not None:
        doc = ctx.session.get(Attachment, body.attachment_id)
        if (
            doc is None
            or doc.tenant_id != ctx.tenant.id
            or doc.project_id != project.id
            or doc.deleted_at is not None
            or doc.superseded_at is not None  # une version remplacée : la liste ne la propose pas
        ):
            raise HTTPException(
                status.HTTP_422_UNPROCESSABLE_CONTENT, "Choisissez un document de ce projet"
            )
    row = ctx.session.scalar(
        select(ProjectCompliance).where(
            ProjectCompliance.project_id == project.id, ProjectCompliance.item_id == item.id
        )
    )
    if row is None:
        row = ProjectCompliance(tenant_id=ctx.tenant.id, project_id=project.id, item_id=item.id)
        ctx.session.add(row)
    before = row.state
    # Libellé et modèle figés au moment du geste : un modèle changé ne réécrit pas l'historique
    row.label, row.template_name = item.label, template.name
    row.state = body.state
    row.reason = reason if body.state == "not_applicable" else None
    row.attachment_id = body.attachment_id
    row.user_id, row.author, row.updated_at = ctx.user.id, ctx.user.name, now()
    ctx.session.flush()
    if before != body.state:
        text = f"Conformité : {template.name} : {item.label} : {STATE_LABEL[body.state]}"
        log(ctx, project, "compliance", text + (f" ({reason})" if row.reason else ""))
    out = project_state(ctx, project)
    out.can_check = True
    return out


@router.get("/compliance/portfolio", response_model=PortfolioComplianceOut)
def portfolio_compliance(ctx: Ctx) -> PortfolioComplianceOut:
    """État du portefeuille (Panorama) : les projets en cours que la personne lit, jamais un
    projet invisible ni masqué (ni nommé ni compté)."""
    if not ctx.actor.is_member or not enabled(ctx):
        return PortfolioComplianceOut(enabled=False, active=False, followed=0, projects=[])
    templates = active_templates(ctx)
    if not templates:
        return PortfolioComplianceOut(enabled=True, active=False, followed=0, projects=[])
    return portfolio_rows(ctx, templates)


def portfolio_rows(ctx: Context, templates=None) -> PortfolioComplianceOut:
    templates = active_templates(ctx) if templates is None else templates
    projects = ctx.session.scalars(
        select(Project).where(
            Project.tenant_id == ctx.tenant.id,
            Project.status.in_(list(NEXT_GATE)),
        )
    )
    digital = digital_types(ctx)
    out, followed = [], 0
    for p in projects:
        a = ctx.access(p.id)
        if not a.can_read or a.masked or a.vendor_view:
            continue
        if not any(applies(t, p, digital) for t in templates):
            continue
        followed += 1
        state = project_state(ctx, p, with_people=False)
        if state.health == "ok":
            continue
        out.append(
            PortfolioProjectOut(
                id=p.id,
                code=p.code,
                name=p.name,
                health=state.health,
                templates=[c.name for c in state.checklists if c.missing_required],
                missing=state.missing_required,
                gate=NEXT_GATE.get(p.status),
            )
        )
    out.sort(key=lambda r: (r.health != "blocked", r.name.lower()))
    return PortfolioComplianceOut(enabled=True, active=True, followed=followed, projects=out)


# --- Paramétrage (administration) ---


def _template_out(t: ComplianceTemplate) -> TemplateOut:
    return TemplateOut(
        id=t.id, name=t.name, standard=t.standard, gate=cast(Gate, t.gate),
        mode=cast(Mode, t.mode), scope=cast(ScopeKind, t.scope),
        type_ids=sorted(t.type_ids, key=str) if t.scope == "types" else [],
        active=t.active,
        items=[
            ItemOut(id=i.id, label=i.label, help=i.help, required=i.required,
                    needs_document=i.needs_document)
            for i in t.items
        ],
    )  # fmt: skip


def settings_out(ctx: Context) -> SettingsOut:
    session, tenant = ctx.session, ctx.tenant
    templates = list(
        session.scalars(
            select(ComplianceTemplate)
            .where(ComplianceTemplate.tenant_id == tenant.id)
            .order_by(ComplianceTemplate.position, ComplianceTemplate.name)
        )
    )
    added = {t.standard for t in templates if t.standard}
    types = session.scalars(
        select(ProjectType).where(ProjectType.tenant_id == tenant.id).order_by(ProjectType.name)
    )
    people = session.execute(
        select(Membership.user_id, User.name, Membership.compliance_referent)
        .join(User, User.id == Membership.user_id)
        .where(
            Membership.tenant_id == tenant.id,
            Membership.active.is_(True),
            Membership.account_type == "member",
        )
        .order_by(User.name)
    )
    return SettingsOut(
        enabled=enabled(ctx),
        nis2_status=cast(Nis2, tenant.nis2_status or "unknown"),
        sector=tenant.sector,
        templates=[_template_out(t) for t in templates],
        standards=[
            StandardOut(
                key=s.key, name=s.name, summary=s.summary, gate=s.gate, scope=s.scope,
                points=len(s.points), added=s.key in added,
            )
            for s in for_sector(tenant.sector)
        ],
        types=[TypeOut(id=t.id, name=t.name, digital=t.digital) for t in types],
        people=[PersonOut(user_id=u, name=n, referent=r) for u, n, r in people],
    )  # fmt: skip


@router.get("/admin/compliance", response_model=SettingsOut)
def read_settings(ctx: Ctx) -> SettingsOut:
    ctx.require_admin()
    return settings_out(ctx)


@router.put("/admin/compliance/nis2", response_model=SettingsOut)
def set_nis2(body: Nis2In, ctx: Ctx) -> SettingsOut:
    """Statut NIS 2 de l'organisation : un fait de l'organisation, réglé même module coupé."""
    ctx.require_admin()
    if body.status != ctx.tenant.nis2_status:
        ctx.tenant.nis2_status = body.status
        ctx.log("setup", f"Statut NIS 2 de l'organisation : {NIS2_LABEL[body.status]}")
        ctx.session.flush()
    return settings_out(ctx)


def _types_of(ctx: Context, body: TemplateIn) -> set[uuid.UUID]:
    """Types visés d'une portée « types choisis » (0.9.0) : au moins un, tous de l'organisation."""
    if body.scope != "types":
        return set()
    wanted = set(body.type_ids)
    if not wanted:
        raise invalid("Choisissez au moins un type de projet", field="type_ids")
    own = set(
        ctx.session.scalars(
            select(ProjectType.id).where(
                ProjectType.tenant_id == ctx.tenant.id, ProjectType.id.in_(wanted)
            )
        )
    )
    if own != wanted:
        raise invalid("Type de projet inconnu", field="type_ids")
    return wanted


def _fill(t: ComplianceTemplate, body: TemplateIn, types: set[uuid.UUID] | None = None) -> None:
    t.name, t.gate, t.mode, t.scope, t.active = (
        body.name.strip(), body.gate, body.mode, body.scope, body.active
    )  # fmt: skip
    wanted = types or set()
    t.type_links = [link for link in t.type_links if link.project_type_id in wanted] + [
        ComplianceTemplateType(tenant_id=t.tenant_id, project_type_id=type_id)
        for type_id in sorted(wanted - t.type_ids, key=str)
    ]
    existing = {i.id: i for i in t.items}
    kept = []
    for pos, raw in enumerate(body.items):
        item = existing.get(raw.id) if raw.id else None
        if item is None:
            item = ComplianceItem(tenant_id=t.tenant_id)
        item.label, item.help = raw.label.strip(), (raw.help or "").strip() or None
        item.required, item.needs_document, item.position = (
            raw.required, raw.needs_document, pos
        )  # fmt: skip
        kept.append(item)
    t.items = kept  # un point retiré l'est du modèle ; un projet garde son libellé figé


@router.post("/admin/compliance/templates", response_model=SettingsOut, status_code=201)
def add_template(body: TemplateCreate, ctx: Ctx) -> SettingsOut:
    """Ajouter une check-list : copie d'un modèle standard (au premier « Ajouter », puis
    modifiable), ou check-list créée."""
    ctx.require_admin()
    require_module(ctx.tenant, "compliance")
    count = len(settings_out(ctx).templates)
    t = ComplianceTemplate(tenant_id=ctx.tenant.id, position=count, items=[])
    if body.standard:
        std = BY_KEY.get(body.standard)
        if std is None or std.sector not in (None, ctx.tenant.sector):
            raise HTTPException(status.HTTP_422_UNPROCESSABLE_CONTENT, "Modèle inconnu")
        _fill(
            t,
            TemplateIn(
                name=std.name, gate=std.gate, mode="warn", scope=std.scope,
                items=[
                    ItemIn(label=label, help=help_, required=req, needs_document=doc)
                    for label, help_, req, doc in std.points
                ],
            ),
        )  # fmt: skip
        t.standard = std.key
    elif body.template:
        _fill(t, body.template, _types_of(ctx, body.template))
    else:
        raise HTTPException(status.HTTP_422_UNPROCESSABLE_CONTENT, "Choisissez un modèle")
    ctx.session.add(t)
    ctx.log("setup", f"Check-list de conformité ajoutée : {t.name}")
    ctx.session.flush()
    return settings_out(ctx)


def _own_template(ctx: Context, template_id: uuid.UUID) -> ComplianceTemplate:
    t = ctx.session.get(ComplianceTemplate, template_id)
    if t is None or t.tenant_id != ctx.tenant.id:
        raise HTTPException(status.HTTP_404_NOT_FOUND, "Check-list introuvable")
    return t


@router.put("/admin/compliance/templates/{template_id}", response_model=SettingsOut)
def update_template(template_id: uuid.UUID, body: TemplateIn, ctx: Ctx) -> SettingsOut:
    ctx.require_admin()
    require_module(ctx.tenant, "compliance")
    t = _own_template(ctx, template_id)
    if any(i.id and i.id not in {x.id for x in t.items} for i in body.items):
        raise HTTPException(status.HTTP_422_UNPROCESSABLE_CONTENT, "Point inconnu")
    _fill(t, body, _types_of(ctx, body))
    ctx.log("setup", f"Check-list de conformité modifiée : {t.name}")
    ctx.session.flush()
    return settings_out(ctx)


@router.delete("/admin/compliance/templates/{template_id}", response_model=SettingsOut)
def remove_template(template_id: uuid.UUID, ctx: Ctx) -> SettingsOut:
    """Retirer une check-list : les projets gardent les points cochés, libellé figé."""
    ctx.require_admin()
    require_module(ctx.tenant, "compliance")
    t = _own_template(ctx, template_id)
    ctx.log("setup", f"Check-list de conformité retirée : {t.name}")
    ctx.session.delete(t)
    ctx.session.flush()
    return settings_out(ctx)


@router.put("/admin/compliance/digital-types", response_model=SettingsOut)
def set_digital_types(body: IdsIn, ctx: Ctx) -> SettingsOut:
    """Types de projet comptés comme numériques (question 2 : par le type, réglé une fois)."""
    ctx.require_admin()
    wanted = set(body.ids)
    for t in ctx.session.scalars(select(ProjectType).where(ProjectType.tenant_id == ctx.tenant.id)):
        t.digital = t.id in wanted
    ctx.log("setup", "Types de projet numériques réglés (conformité)")
    ctx.session.flush()
    return settings_out(ctx)


@router.put("/admin/compliance/referents", response_model=SettingsOut)
def set_referents(body: IdsIn, ctx: Ctx) -> SettingsOut:
    """Référents conformité (RSSI, DPO), désignés parmi les membres (question 3)."""
    ctx.require_admin()
    wanted = set(body.ids)
    for m in ctx.session.scalars(select(Membership).where(Membership.tenant_id == ctx.tenant.id)):
        m.compliance_referent = m.user_id in wanted and m.account_type == "member"
    ctx.log("setup", "Référents conformité désignés")
    ctx.session.flush()
    return settings_out(ctx)


__all__ = ["router", "NIS2_NOTE", "project_state", "portfolio_rows"]
