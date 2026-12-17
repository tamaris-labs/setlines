"""Création de projets (lot L4, parcours P2) : un modèle, un nom, des dates, une équipe.

Qui peut créer :
- un projet de premier niveau : l'administrateur, ou un responsable (ou plus) donné sur
  l'organisation, la direction ou le portefeuille visés ;
- un sous-projet : le responsable du projet parent (invité compris).
La personne qui crée devient responsable du nouveau projet.
"""

from __future__ import annotations

import uuid
from datetime import date, timedelta

from fastapi import APIRouter, HTTPException, status
from sqlalchemy import func, select

from app.core.access import LEVEL
from app.core.auth import Context, Ctx, SettingsDep, now
from app.core.holidays import work_calendar
from app.core.i18n import lang_of
from app.core.refusals import Refusal, invalid
from app.models import (
    OrgUnit,
    Portfolio,
    Project,
    ProjectKind,
    ProjectStatus,
    ProjectTheme,
    ProjectType,
    Role,
    RoleAssignment,
    Scope,
    Sprint,
    SprintKind,
    SprintStatus,
    TaskKind,
    Team,
    Theme,
    TrackingMode,
)
from app.planning.builder import materialize
from app.planning.org_templates import saved_template, saved_templates
from app.planning.plan import plan_out
from app.planning.templates import (
    BY_ID,
    ORG_PREFIX,
    SPRINTS_TASK,
    for_sector,
    from_saved,
    generate,
    outline,
    shown,
    sprint_windows,
)
from app.planning.templates_en import label
from app.projects.lifecycle import settle, watch
from app.projects.projects import detail, forbidden, log, project_for
from app.schemas import (
    CreateOptions,
    NamedRef,
    PlanOut,
    PortfolioRef,
    ProjectCreate,
    ProjectDetail,
    TemplateApply,
    TemplateOut,
)

router = APIRouter(prefix="/api", tags=["création"])


def template_out(t, lang: str | None = None) -> TemplateOut:
    name, description = shown(t, lang)
    return TemplateOut(
        id=t.id,
        name=name,
        method=t.method,
        description=description,
        weeks=t.weeks,
        detailed=t.detailed,
        outline=[{"phase": phase, "steps": steps} for phase, steps in outline(t, lang)],
    )


def _all_templates(ctx: Context) -> list[TemplateOut]:
    """Les modèles standard du secteur, puis ceux de l'organisation (A3), dans la langue de la
    personne (P8)."""
    lang = lang_of(ctx.user)
    own = [from_saved(row) for row in saved_templates(ctx)]
    out = [template_out(x, lang) for x in [*for_sector(ctx.tenant.sector), *own]]
    from app.organisation.modules import hidden_of

    # NIS 2 : seulement conformité montrée, à une entité essentielle ou importante (29/11)
    concerned = ctx.tenant.nis2_status in ("essential", "important")
    if "compliance" in hidden_of(ctx.tenant) or not concerned:
        out = [t for t in out if t.id != "nis2"]
    if concerned:
        for t in out:
            if t.id == "nis2":
                essential = ctx.tenant.nis2_status == "essential"
                t.suggested_for = "essential" if essential else "important"
    return out


@router.get("/templates", response_model=list[TemplateOut])
def list_templates(ctx: Ctx) -> list[TemplateOut]:
    return _all_templates(ctx)


def creatable_portfolios(ctx: Context) -> list[Portfolio]:
    """Portefeuilles où la personne peut créer un projet de premier niveau."""
    if not ctx.actor.is_member:
        return []
    portfolios = ctx.session.scalars(
        select(Portfolio).where(Portfolio.tenant_id == ctx.tenant.id).order_by(Portfolio.name)
    ).all()
    strong = [g for g in ctx.actor.grants if LEVEL[g.role] >= LEVEL[Role.manager]]
    out = []
    for pf in portfolios:
        units, unit = set(), pf.org_unit_id
        while unit is not None and unit not in units:
            units.add(unit)
            unit = ctx.directory.unit_parent.get(unit)
        if any(
            g.scope == Scope.tenant
            or (g.scope == Scope.portfolio and g.scope_id == pf.id)
            or (g.scope == Scope.org_unit and g.scope_id in units)
            for g in strong
        ):
            out.append(pf)
    return out


def own_work(project: Project) -> bool:
    """Planning (hors jalons), budget ou avancement propres : un projet qui les a ne devient pas
    programme, car ses sous-projets seuls feraient sa synthèse et son travail disparaîtrait
    (audit 0.1.9, B1). Un programme n'en a jamais."""
    return project.kind != ProjectKind.program and bool(
        any(t.kind != TaskKind.milestone for t in project.tasks)
        or project.budget_planned
        or project.budget_committed
        or project.progress
    )


def has_own_work(project: Project) -> bool:
    """Un projet de premier niveau qui a son propre travail (`own_work`) : il ne reçoit pas de
    sous-projet à la création (un sous-projet parent est refusé ailleurs)."""
    return project.kind == ProjectKind.project and own_work(project)


@router.get("/projects/new/options", response_model=CreateOptions)
def create_options(ctx: Ctx) -> CreateOptions:
    """Ce que la personne peut choisir pour créer un projet : portefeuilles, parents, équipes."""
    session, t = ctx.session, ctx.tenant.id
    portfolios = creatable_portfolios(ctx)
    parents = [
        p
        for p in session.scalars(
            select(Project).where(Project.tenant_id == t).order_by(Project.rank, Project.name)
        )
        if ctx.access(p.id).can_edit and p.kind != ProjectKind.subproject and not has_own_work(p)
    ]
    teams = session.scalars(select(Team).where(Team.tenant_id == t).order_by(Team.name)).all()
    types = session.scalars(
        select(ProjectType).where(ProjectType.tenant_id == t).order_by(ProjectType.name)
    ).all()
    themes = session.scalars(select(Theme).where(Theme.tenant_id == t).order_by(Theme.name)).all()
    return CreateOptions(
        templates=_all_templates(ctx),
        portfolios=[
            PortfolioRef(id=p.id, name=p.name, org_unit=_unit(ctx, p.org_unit_id), code=p.code)
            for p in portfolios
        ],
        parents=[NamedRef(id=p.id, name=p.name) for p in parents],
        teams=[NamedRef(id=x.id, name=x.name) for x in teams] if ctx.actor.is_member else [],
        types=[NamedRef(id=x.id, name=x.name) for x in types],
        themes=[NamedRef(id=x.id, name=x.name) for x in themes],
        today=date.today(),
    )


def _unit(ctx: Context, unit_id: uuid.UUID | None) -> NamedRef | None:
    unit = ctx.session.get(OrgUnit, unit_id) if unit_id else None
    return NamedRef(id=unit.id, name=unit.name) if unit else None


def _template(ctx: Context, template_id: str):
    if template_id.startswith(ORG_PREFIX):
        row = saved_template(ctx, template_id)
        template = from_saved(row) if row else None
    else:
        template = BY_ID.get(template_id)
    if template is None:
        raise invalid("Modèle inconnu", field="template_id")
    return template


def _apply(ctx: Context, project: Project, template, start: date, end: date) -> None:
    try:
        items = generate(template, start, end, lang_of(ctx.user), work_calendar(ctx.tenant))
    except ValueError as error:
        raise HTTPException(status.HTTP_422_UNPROCESSABLE_CONTENT, str(error)) from error
    # Un jalon qui existe déjà n'est pas recréé : même nom, ou même jour (N40, 0.1.17 : « Mise en
    # service » du modèle et « Ouverture au public » du projet tombaient le même jour)
    kept = [t for t in project.tasks if t.kind == TaskKind.milestone]
    names = {t.name.strip().lower() for t in kept}
    days = {t.start_date for t in kept}
    items = [
        i
        for i in items
        if not (i.kind == TaskKind.milestone and (i.name.lower() in names or i.start in days))
    ]
    project.method = template.method
    project.tracking_mode = TrackingMode.detailed if template.detailed else TrackingMode.global_
    if not template.detailed:
        project.start_date, project.end_date = start, end
    after = max((t.sort_order for t in project.tasks), default=0) + 10
    materialize(project, items, first_order=after, calendar=work_calendar(ctx.tenant))
    if template.sprints:
        _plan_sprints(ctx, project, items)


def _plan_sprints(ctx: Context, project: Project, items) -> None:
    """Modèle Scrum (D4, 0.1.20) : de vrais sprints planifiés sur la période de développement,
    sauf si le projet a déjà les siens."""
    names = {SPRINTS_TASK, label(SPRINTS_TASK, "en")}
    window = next((i for i in items if i.name in names and i.end), None)
    has = ctx.session.scalar(select(func.count(Sprint.id)).where(Sprint.project_id == project.id))
    if window is None or has:
        return
    for name, first, last in sprint_windows(window.start, window.end):
        ctx.session.add(
            Sprint(
                id=uuid.uuid4(),
                tenant_id=ctx.tenant.id,
                project_id=project.id,
                kind=SprintKind.sprint,
                name=name,
                start_date=first,
                end_date=last,
                status=SprintStatus.planned,
            )
        )


def new_project(
    ctx: Context,
    body: ProjectCreate,
    method,
    start: date,
    end: date,
) -> Project:
    """Crée la fiche d'un projet (sans planning) après contrôle des droits ; la personne qui crée
    devient responsable, l'équipe choisie contribue. Sert à la création et à l'import."""
    session, tenant = ctx.session, ctx.tenant
    if end < start:
        raise invalid("La fin ne peut pas précéder le début", field="end_date")
    parent = None
    if body.parent_id:
        parent, _ = project_for(ctx, body.parent_id, "edit")
        grand = session.get(Project, parent.parent_id) if parent.parent_id else None
        if (grand is not None and grand.agile_scale) or (
            parent.agile_scale and (parent.kind != ProjectKind.program or body.program)
        ):
            # Agile à l'échelle (0.6.6, § 12.34) : un seul niveau d'équipes sous le programme
            raise Refusal(
                status.HTTP_422_UNPROCESSABLE_CONTENT,
                "scaled_team.subprogramme_refused",
                "« {name} » est une équipe d'un programme Agile à l'échelle : on ne crée pas de "
                "sous-programme dessous",
                {"name": parent.name},
            )
        if has_own_work(parent):
            raise Refusal(
                status.HTTP_422_UNPROCESSABLE_CONTENT,
                "project.parent_has_work",
                "« {name} » a déjà son planning ou son budget : un sous-projet le viderait. "
                "Créez-le sous un programme, ou déposez une demande.",
                {"name": parent.name},
            )
        portfolio_id = parent.portfolio_id
    else:
        allowed = creatable_portfolios(ctx)
        if body.portfolio_id is None:
            # Rejeu du 18/11 : sans portefeuille autorisé, le dire ; un seul, il va de soi
            if not allowed:
                raise forbidden(
                    "Vous ne pouvez créer de projet dans aucun portefeuille : créez un "
                    "sous-projet sous un programme, ou proposez le projet par une demande"
                )
            if len(allowed) > 1:
                raise invalid("Choisissez un portefeuille", field="portfolio_id")
            body.portfolio_id = allowed[0].id
        if body.portfolio_id not in {p.id for p in allowed}:
            raise forbidden("Vous ne pouvez pas créer de projet dans ce portefeuille")
        portfolio_id = body.portfolio_id

    if body.type_id:
        kind = session.get(ProjectType, body.type_id)
        if kind is None or kind.tenant_id != tenant.id:
            raise invalid("Type de projet inconnu", field="type_id")
    themes = []
    for i, theme_id in enumerate(dict.fromkeys(body.theme_ids)):
        theme = session.get(Theme, theme_id)
        if theme is None or theme.tenant_id != tenant.id:
            raise invalid("Thème inconnu", field="theme_ids")
        themes.append(ProjectTheme(theme_id=theme.id, is_primary=i == 0))
    team = None
    if body.team_id:
        team = session.get(Team, body.team_id)
        if team is None or team.tenant_id != tenant.id or not ctx.actor.is_member:
            raise invalid("Équipe inconnue", field="team_id")

    rank = None
    if parent is None:
        top = session.scalar(
            select(func.max(Project.rank)).where(
                Project.tenant_id == tenant.id, Project.parent_id.is_(None)
            )
        )
        rank = (top or 0) + 1
    elif parent.kind == ProjectKind.project:
        parent.kind = ProjectKind.program

    project = Project(
        id=uuid.uuid4(),
        tenant_id=tenant.id,
        portfolio_id=portfolio_id,
        parent_id=parent.id if parent else None,
        type_id=body.type_id or (parent.type_id if parent else None),
        kind=ProjectKind.program
        if body.program
        else ProjectKind.subproject
        if parent
        else ProjectKind.project,
        method=method,
        rank=rank,
        name=body.name.strip(),
        objective=(body.objective or "").strip() or None,
        manager=(body.manager or "").strip() or ctx.user.name,
        visibility=body.visibility,
        progress=0,
        budget_planned=0 if body.program else body.budget_planned or 0,
        budget_committed=0,
        start_date=start,
        end_date=end,
    )
    if body.draft:
        project.status = ProjectStatus.draft
    else:
        # Créé actif, il est lancé à sa création : pas de « Sans nouvelles, aucune météo
        # déclarée » sous la météo de départ le jour même (retour du 15 novembre 2026)
        project.launched_at = now()
    # Porte de lancement (0.5.3) : un projet créé lancé la passe comme « Lancer le projet »
    from app.compliance.service import creation_gate, warned

    missing = [] if body.draft else creation_gate(ctx, project)
    project.themes = themes
    session.add(project)
    session.flush()
    if missing:
        log(ctx, project, "compliance", f"Projet créé lancé{warned(missing)}")
    session.add(
        RoleAssignment(
            tenant_id=tenant.id,
            user_id=ctx.user.id,
            scope=Scope.project,
            scope_id=project.id,
            role=Role.manager,
        )
    )
    if team:
        session.add(
            RoleAssignment(
                tenant_id=tenant.id,
                team_id=team.id,
                scope=Scope.project,
                scope_id=project.id,
                role=Role.contributor,
            )
        )
    return project


@router.post("/projects", response_model=ProjectDetail, status_code=status.HTTP_201_CREATED)
def create_project(body: ProjectCreate, ctx: Ctx, settings: SettingsDep) -> ProjectDetail:
    template = _template(ctx, body.template_id)
    end = body.end_date or body.start_date + timedelta(weeks=template.weeks) - timedelta(days=1)
    project = new_project(ctx, body, template.method, body.start_date, end)
    ctx.session.flush()  # numéro du code lisible, cité au journal (0.8.4)
    if body.program:
        # Un programme n'a pas de planning propre : ses projets font sa synthèse (0.8.2)
        log(ctx, project, "create", f"Programme {project.code} créé")
    else:
        _apply(ctx, project, template, body.start_date, end)
        log(
            ctx,
            project,
            "create",
            f"Projet {project.code} créé à partir du modèle « {template.name} »",
        )
    ctx.session.commit()  # commit volontaire : durable avant l'envoi aux canaux
    ctx.reset()
    # Dossier du projet chez la source, si l'organisation a choisi son stockage (1.0.2)
    from app.collaboration.storage import prepare

    prepare(ctx, settings, project)
    from app.collaboration.channels import dispatch, safely

    safely(
        dispatch,
        ctx.session,
        settings,
        project,
        "project",
        f"Nouveau projet · {project.name}",
        f"Créé par {ctx.user.name}, du {project.start_date:%d/%m/%Y} "
        f"au {project.end_date:%d/%m/%Y}.",
    )
    return detail(ctx, project)


@router.post("/projects/{project_id}/template", response_model=PlanOut)
def apply_template(project_id: uuid.UUID, body: TemplateApply, ctx: Ctx) -> PlanOut:
    """Écran vide du planning : appliquer un modèle à un projet qui n'a pas encore de tâches."""
    project, _ = project_for(ctx, project_id, "edit")
    ref_before = watch(project)
    if project.has_plan:
        raise HTTPException(
            status.HTTP_409_CONFLICT, "Ce projet a déjà un planning : modifiez-le dans le Gantt"
        )
    template = _template(ctx, body.template_id)
    start = body.start_date or project.start_date or date.today()
    end = body.end_date or project.end_date or start + timedelta(weeks=template.weeks - 1)
    _apply(ctx, project, template, start, end)
    settle(ctx, project, ref_before, body.reason)
    log(ctx, project, "plan", f"Modèle « {template.name} » appliqué au planning")
    ctx.session.flush()
    return plan_out(ctx, project)
