"""Routes de lecture du portefeuille. Chaque réponse est filtrée selon les droits du demandeur."""

import uuid
from datetime import date
from typing import Any

from fastapi import APIRouter
from sqlalchemy import event, inspect, select, text
from sqlalchemy.orm import Session, lazyload, noload, selectinload
from sqlalchemy.orm.attributes import set_committed_value

from app.core.access import Access
from app.core.auth import Context, Ctx, DbSession
from app.core.version import BUILD, VERSION
from app.models import (
    MilestoneKind,
    OrgUnit,
    Portfolio,
    Project,
    ProjectType,
    Role,
    Task,
    TaskKind,
    Theme,
    Weather,
    WeatherReport,
)
from app.organisation.modules import pro_on
from app.planning.schedule import milestone_late
from app.portfolio.portfolio_count import counted, tally
from app.schemas import (
    AccessOut,
    Health,
    Meta,
    NamedRef,
    PortfolioRef,
    PortfolioSummary,
    ProjectOut,
    ThemeRef,
)

router = APIRouter(prefix="/api")


def milestone_at_risk(project: Project) -> bool:
    """Même règle que la fiche : date prévue (planning ou fin du projet) au-delà de la date due."""
    return any(milestone_late(m, project) for m in project.milestones)


def access_out(a: Access, referent: bool = False) -> AccessOut:
    return AccessOut(
        business_referent=referent,
        role=a.role,
        can_edit=a.can_edit,
        can_update_progress=a.can_update_progress,
        can_check_milestones=a.can_check_milestones,
        can_see_amounts=a.can_see_amounts,
        can_see_risks=a.can_see_risks,
        can_manage_team=a.can_manage_team,
        can_rank=a.can_rank,
        vendor_view=a.vendor_view,
        closed=a.closed,
        can_reopen=a.closed and a.can_rank,
        can_close_out=a.can_close_out and not a.vendor_view,
        can_comment=a.can_comment,
        chooses_margin=a.chooses_margin,
    )


class PortfolioIndex:
    """Noms des portefeuilles et directions, chargés une fois par requête."""

    def __init__(self, session: Session, tenant_id) -> None:
        units = {
            u.id: u for u in session.scalars(select(OrgUnit).where(OrgUnit.tenant_id == tenant_id))
        }
        self.portfolios = {}
        for pf in session.scalars(select(Portfolio).where(Portfolio.tenant_id == tenant_id)):
            unit = units.get(pf.org_unit_id)
            self.portfolios[pf.id] = PortfolioRef(
                id=pf.id,
                name=pf.name,
                org_unit=NamedRef(id=unit.id, name=unit.name) if unit else None,
                code=pf.code,
            )

        # Météo déclarée avant la dernière, par projet (#311), en une requête
        self.previous_weather: dict = {}
        seen: dict = {}
        rows = session.execute(
            select(WeatherReport.project_id, WeatherReport.weather)
            .where(WeatherReport.tenant_id == tenant_id)
            .order_by(WeatherReport.created_at.desc())
        )
        for project_id, weather in rows:
            count = seen.get(project_id, 0)
            if count == 1:
                self.previous_weather[project_id] = weather
            seen[project_id] = count + 1

    def get(self, portfolio_id) -> PortfolioRef | None:
        return self.portfolios.get(portfolio_id)

    def effort(self, ctx: Context, project: Project) -> float:
        """Charge totale (j/h) du projet, lue une fois par liste (règle d'un programme, 0.5.0)."""
        from app.portfolio.indicators import _efforts, request_load

        if not hasattr(self, "facts"):
            self.profiles, self.facts = request_load(ctx.session, ctx.tenant.id)
        total, _ = _efforts(ctx.session, project, ctx.today, self.profiles, self.facts)
        return round(total, 1)

    def _task_facts(self, ctx: Context) -> None:
        """Planning détaillé et jalons protégés en retard, lus par colonnes (1.2.0, profilage) :
        la liste des projets ne charge plus toutes les tâches de l'organisation en objets."""
        plans = set(
            ctx.session.scalars(
                select(Task.project_id)
                .where(Task.tenant_id == ctx.tenant.id, Task.kind == TaskKind.task)
                .distinct()
            )
        )
        milestones: dict = {}
        for pid, start, due in ctx.session.execute(
            select(Task.project_id, Task.start_date, Task.due_date).where(
                Task.tenant_id == ctx.tenant.id,
                Task.kind == TaskKind.milestone,
                # `Task.protected` : un jalon contractuel ou réglementaire (pas « interne »)
                Task.milestone_kind.is_not(None),
                Task.milestone_kind != MilestoneKind.internal,
                Task.done.is_not(True),
                Task.due_date.is_not(None),
            )
        ):
            milestones.setdefault(pid, []).append((start, due))
        self.plans, self.milestones = plans, milestones

    def has_plan(self, ctx: Context, project: Project) -> bool:
        if "tasks" not in inspect(project).unloaded:
            return project.has_plan
        if not hasattr(self, "plans"):
            self._task_facts(ctx)
        return project.id in self.plans

    def milestone_at_risk(self, ctx: Context, project: Project) -> bool:
        """La règle de `milestone_late`, sur les colonnes quand les tâches ne sont pas lues."""
        if "tasks" not in inspect(project).unloaded:
            return milestone_at_risk(project)
        if not hasattr(self, "plans"):
            self._task_facts(ctx)
        planned = project.id in self.plans
        end = project.end_date
        return any(
            (start > due) if planned else (end is not None and end > due)
            for start, due in self.milestones.get(project.id, ())
        )

    def margin(self, ctx: Context, project: Project) -> dict:
        """Marge calculée et jours consommés (0.5.0, lot 6) ; vide pour un projet ordinaire."""
        from app.portfolio.margin import margin_figures

        if project.margin_mode != "computed" and project.sold_days is None:
            return {}
        return margin_figures(ctx.session, ctx.tenant.id, [project]).get(project.id, {})


_SEVERITY = {Weather.calm: 0, Weather.swell: 1, Weather.rough: 2}


def weather_trend(current: Weather | None, previous: Weather | None) -> str | None:
    """« better » si la mer s'est calmée depuis la déclaration précédente, « worse » si elle
    s'est creusée, rien sinon (#311, flèche de tendance à côté de la météo)."""
    if current is None or previous is None or current == previous:
        return None
    return "better" if _SEVERITY[current] < _SEVERITY[previous] else "worse"


def visible(ctx: Context, project: Project) -> bool:
    a = ctx.access(project.id)
    return a.can_read or a.masked


def programme_figures(programme, children: list) -> dict | None:
    """Cumul d'un programme (N31) pour les autres écrans (Gantt multi-projets, 0.4.1) : le même
    calcul que la liste des projets, sur des sous-projets déjà filtrés par les droits."""
    from app.governance.committee import programme_rollup

    return programme_rollup(programme, children)


def shared_programme_figures(ctx: Context) -> dict:
    """Météo et avancement de chaque programme, les mêmes pour tous ses lecteurs (décision « A »
    du 09/12, 1.0.0) : `governance.programme.shared_figures`, pour les autres écrans."""
    from app.governance.programme import shared_figures

    return shared_figures(ctx)


def visible_children(ctx: Context, project: Project) -> list[Project]:
    """Enfants visibles ; un enfant caché laisse remonter ses propres enfants visibles."""
    out: list[Project] = []
    for child in project.children:
        out.extend([child] if visible(ctx, child) else visible_children(ctx, child))
    return out


def _referent(project: Project, a: Access, index: PortfolioIndex, ctx: Context) -> bool:
    """Référent métier (D10) : une requête par liste, seulement pour qui est contributeur."""
    from app.projects.referent import is_referent, requested_projects

    if a.role != Role.contributor:
        return False
    if not hasattr(index, "requested"):
        index.requested = requested_projects(ctx.session, ctx.tenant.id, ctx.user.id)
    return is_referent(a.role, project.id, index.requested)


def to_out(project: Project, index: PortfolioIndex, ctx: Context) -> ProjectOut:
    a = ctx.access(project.id)
    children = [to_out(c, index, ctx) for c in visible_children(ctx, project)]
    if a.masked:
        return ProjectOut(
            id=project.id,
            parent_id=project.parent_id,
            portfolio=index.get(project.portfolio_id),
            kind=project.kind,
            method=project.method,
            status=project.status,
            rank=project.rank,
            name="Projet confidentiel",
            objective=None,
            manager=None,
            # Ligne masquée : seuls les montants restent, pour les totaux consolidés
            # (cahier des charges, 8 bis) ; ni météo, ni avancement, ni dates.
            weather=None,
            progress=None,
            budget_planned=float(project.budget_planned or 0),
            budget_committed=float(project.budget_committed or 0),
            budget_spent=float(project.budget_spent or 0),
            **_client_amounts(project, True, index.margin(ctx, project), detail=False),
            start_date=None,
            end_date=None,
            protected_milestone_at_risk=False,
            type_id=None,
            type_name=None,
            has_plan=False,
            visibility=project.visibility,
            masked=True,
            access=access_out(a),
            themes=[],
            children=children,
        )
    amounts = a.can_see_amounts
    own: dict[str, Any] = {
        "weather": project.weather,
        "progress": project.progress,
        "budget_planned": float(project.budget_planned or 0) if amounts else None,
        "budget_committed": float(project.budget_committed or 0) if amounts else None,
        "budget_spent": float(project.budget_spent or 0) if amounts else None,
        "effort_total": index.effort(ctx, project),
    }
    if children:
        # Un programme porte le cumul de ses sous-projets lus (N31), comme le comité
        from app.governance.committee import programme_rollup
        from app.governance.programme import RULE

        draft = ProjectOut.model_construct(status=project.status, children=children, **own)
        own.update(programme_rollup(draft, children) or {})
        own["programme_rule"] = RULE
    # Météo et avancement d'un programme, les mêmes pour tous ses lecteurs, sur tous ses
    # sous-projets, même ceux que la personne ne lit pas (décision « A » du 09/12, 1.0.0)
    from app.governance.programme import shared_figures

    if (shared := shared_figures(ctx).get(project.id)) is not None:
        own.update(shared)
    return ProjectOut(
        id=project.id,
        code=project.code,
        parent_id=project.parent_id,
        portfolio=index.get(project.portfolio_id),
        kind=project.kind,
        method=project.method,
        status=project.status,
        archived_at=project.archived_at,
        rank=None if a.vendor_view else project.rank,
        name=project.name,
        objective=project.objective,
        manager=project.manager,
        weather=own["weather"],
        weather_trend=weather_trend(project.weather, index.previous_weather.get(project.id)),
        progress=own["progress"],
        effort_total=own["effort_total"],
        programme_rule=own.get("programme_rule"),
        budget_planned=own["budget_planned"],
        budget_committed=own["budget_committed"],
        budget_spent=own["budget_spent"],
        start_date=project.start_date,
        end_date=project.end_date,
        protected_milestone_at_risk=index.milestone_at_risk(ctx, project),
        type_id=project.type_id,
        type_name=project.project_type.name if project.project_type else None,
        has_plan=index.has_plan(ctx, project),
        visibility=project.visibility,
        masked=False,
        access=access_out(a, _referent(project, a, index, ctx)),
        themes=[
            ThemeRef(
                id=pt.theme.id, name=pt.theme.name, is_primary=pt.is_primary, icon=pt.theme.icon
            )
            for pt in sorted(project.themes, key=lambda pt: not pt.is_primary)
        ],
        plan_tier=project.plan_tier,
        time_required=bool(project.time_required),
        time_validation=bool(project.time_validation),
        icon=project.icon,
        client_name=project.client_name,
        contract_ref=project.contract_ref,
        **_client_amounts(project, amounts, index.margin(ctx, project) if amounts else None),
        children_total=len(project.children) if 0 < len(children) < len(project.children) else None,
        children=children,
    )


def _money(value) -> float | None:
    return float(value) if value is not None else None


def _client_amounts(
    project: Project, amounts: bool, figures: dict | None = None, detail: bool = True
) -> dict:
    """Chiffre d'affaires et marge du projet client (lot PB) : vides sans les montants. Marge
    calculée et jours vendus (0.5.0, lot 6) : `figures` de `margin.margin_figures` ; une ligne
    confidentielle (`detail` faux) n'en porte que la marge, pour les totaux."""
    keys = ("revenue_planned", "revenue_actual", "margin_planned", "margin_actual")
    out: dict[str, object] = {k: _money(getattr(project, k)) if amounts else None for k in keys}
    if detail:
        out["margin_mode"] = project.margin_mode or "entered"
    if not amounts or figures is None:
        return out
    computed = project.margin_mode == "computed"
    margin = figures.get("margin_actual") if computed else out["margin_actual"]
    if not detail:
        return {**out, "margin_actual": margin}
    return {
        **out,
        "margin_actual": margin,
        "margin_time_cost": figures.get("time_cost"),
        "unrated_days": figures.get("unrated_days"),
        "pending_days": figures.get("pending_days"),
        "sold_days": _money(project.sold_days),
        "consumed_days": figures.get("consumed_days"),
    }


def leaves(projects: list[Project]) -> list[Project]:
    """Projets sans enfants : base de toutes les consolidations."""
    out: list[Project] = []
    for project in projects:
        out.extend(leaves(project.children) if project.children else [project] * project.is_leaf)
    return out


#: Arbre déjà lu dans cette requête (0.1.16) : le tableau de bord le lisait deux fois, tâches
#: comprises. Propre à la session de la requête, oublié à toute écriture, validation ou annulation
_TREE = "setline.tree"


@event.listens_for(Session, "after_flush")
@event.listens_for(Session, "after_commit")
@event.listens_for(Session, "after_rollback")
def _forget_tree(session: Session, *_args) -> None:
    session.info.pop(_TREE, None)
    session.info.pop("setline.load", None)  # indicators.LOAD


def load_tree(
    session: Session, tenant_id, risks: bool = False, tasks: bool = True
) -> list[Project]:
    """Tous les projets de l'organisation, enfants rattachés en mémoire (rc.18, lot RC).

    `Project.children` est auto-référent : SQLAlchemy ne le charge pas d'avance et chaque projet
    relisait ses enfants, avec leurs tâches, thèmes et risques (une série de requêtes par projet).
    Ici : la même lecture qu'avant (même requête, donc même ordre de la base), sans les enfants,
    puis une lecture légère (identifiant, parent) dans l'ordre de la relation (`Project.name`,
    collation de la base) pour poser chaque liste d'enfants comme si elle venait de la base.

    Ne donne aucun droit : les routes filtrent ensuite par le contexte de droits. Réservé aux
    lectures : une liste d'enfants modifiée et non écrite serait remplacée. `risks` : charger
    aussi les risques d'un coup (tableau de bord) ; sinon ils restent lus à la demande.
    `tasks` faux : sans les tâches (liste des projets, 1.2.0) ; un appel suivant qui les veut
    relit l'arbre.
    """
    cached = session.info.get(_TREE)
    if cached and cached[0] == tenant_id and (cached[1] or not risks) and (cached[3] or not tasks):
        return list(cached[2])
    later = [lazyload(Project.dependencies)] + ([] if risks else [lazyload(Project.risks)])
    task_load = selectinload(Project.tasks).defer(Task.labels) if tasks else lazyload(Project.tasks)
    # Les étiquettes des tâches (JSON) ne servent à aucune vue de portefeuille : les décoder
    # coûtait près de la moitié du tableau de bord sur 1 700 tâches (0.1.16, #380)
    projects = list(
        session.scalars(
            select(Project)
            .where(Project.tenant_id == tenant_id)
            .options(
                noload(Project.children),
                task_load,
                *later,
            )
        )
    )
    by_id = {p.id: p for p in projects}
    kids: dict = {p.id: [] for p in projects}
    for pid, parent in session.execute(
        select(Project.id, Project.parent_id)
        .where(Project.tenant_id == tenant_id, Project.parent_id.is_not(None))
        .order_by(Project.name)
    ):
        if parent in kids and pid in by_id:
            kids[parent].append(by_id[pid])
    for p in projects:
        set_committed_value(p, "children", kids[p.id])
    session.info[_TREE] = (tenant_id, risks, projects, tasks)
    return list(projects)


def roots(session: Session, tenant_id, tasks: bool = True) -> list[Project]:
    by_id = {p.id: p for p in load_tree(session, tenant_id, tasks=tasks)}
    # L'ordre reste celui de la base (rang, puis nom selon sa collation)
    order = session.scalars(
        select(Project.id)
        .where(Project.tenant_id == tenant_id, Project.parent_id.is_(None))
        .order_by(Project.rank.nulls_last(), Project.name)
    )
    return [by_id[i] for i in order if i in by_id]


def visible_roots(ctx: Context, tasks: bool = True) -> list[Project]:
    """Premier niveau visible : un projet dont le parent est caché remonte au premier niveau."""
    out: list[Project] = []
    for project in roots(ctx.session, ctx.tenant.id, tasks):
        out.extend([project] if visible(ctx, project) else visible_children(ctx, project))
    return out


@router.get("/health", response_model=Health)
def health(session: DbSession) -> Health:
    try:
        session.execute(text("select 1"))
        database = "ok"
    except Exception:  # noqa: BLE001
        database = "unavailable"
    return Health(status="ok", database=database, version=VERSION, build=BUILD)


@router.get("/meta", response_model=Meta)
def meta(ctx: Ctx) -> Meta:
    """Référentiels pour les filtres et les formulaires."""
    session, tenant = ctx.session, ctx.tenant
    t = tenant.id
    return Meta(
        tenant=tenant.name,
        sector=tenant.sector,
        currency=tenant.currency or "EUR",
        unit_label="Entité" if tenant.sector == "private" else "Direction",
        org_units=[
            NamedRef(id=u.id, name=u.name)
            for u in session.scalars(
                select(OrgUnit).where(OrgUnit.tenant_id == t).order_by(OrgUnit.name)
            )
        ],
        portfolios=list(PortfolioIndex(session, t).portfolios.values()),
        types=[
            NamedRef(id=x.id, name=x.name)
            for x in session.scalars(
                select(ProjectType).where(ProjectType.tenant_id == t).order_by(ProjectType.name)
            )
        ],
        themes=[
            NamedRef(id=x.id, name=x.name)
            for x in session.scalars(select(Theme).where(Theme.tenant_id == t).order_by(Theme.name))
        ],
        fiscal_year=fiscal_year(
            session.execute(
                select(Project.start_date, Project.end_date).where(
                    Project.tenant_id == t,
                    Project.parent_id.is_(None),
                    Project.archived_at.is_(None),
                )
            ).all()
        ),
    )


def fiscal_year(spans, today: date | None = None) -> int:
    """Exercice de l'organisation (0.2.1, C2) : l'année que couvrent le plus de ses projets de
    premier niveau, l'année en cours sans projet. Calculé sur tous ses projets et non sur ceux
    qu'une personne lit : deux profils de la même organisation affichent le même exercice (règle
    de `fiscalYear` dans l'interface, qui le reprend)."""
    count: dict[int, int] = {}
    for start, end in spans:
        if start is None:
            continue
        last = (end or start).year
        for y in range(start.year, min(last, start.year + 10) + 1):
            count[y] = count.get(y, 0) + 1
    best, most = (today or date.today()).year, 0
    # L'année en cours dès qu'un projet la couvre (rejeu du 18/11 : « Exercice 2027 » affiché
    # le 18/11/2026) ; sinon celle que couvrent le plus de projets
    if count.get(best):
        return best
    for y in sorted(count):
        if count[y] > most:
            best, most = y, count[y]
    return best


@router.get("/projects", response_model=list[ProjectOut])
def list_projects(ctx: Ctx) -> list[ProjectOut]:
    """Projets visibles de premier niveau, triés par rang, avec leurs sous-projets visibles."""
    index = PortfolioIndex(ctx.session, ctx.tenant.id)
    # Sans les tâches en objets (1.2.0, profilage) : planning et jalons lus par colonnes
    out = [to_out(p, index, ctx) for p in visible_roots(ctx, tasks=False)]
    with_scores(ctx, out)
    return out


def with_scores(ctx: Context, rows: list[ProjectOut]) -> None:
    """La note des projets en cours (0.5.2), en une requête : jamais pour une ligne masquée, un
    prestataire ou un invité."""
    if not ctx.actor.is_member:
        return
    from app.requests.project_scores import latest

    def walk(items):
        for o in items:
            yield o
            yield from walk(o.children)

    readable = [o for o in walk(rows) if not o.masked and not ctx.access(o.id).vendor_view]
    scores = latest(ctx, [o.id for o in readable])
    for o in readable:
        if o.id in scores:
            o.score, o.score_previous = scores[o.id]["score"], scores[o.id]["previous"]


def visible_leaves(ctx: Context) -> list[Project]:
    """Projets feuilles visibles (lisibles ou confidentiels masqués), programmes exclus."""

    def walk(projects):
        out = []
        for p in projects:
            kids = visible_children(ctx, p)
            # Un programme vide (0.8.2) n'est pas une feuille ; sans enfant visible, comme avant
            out.extend(walk(kids) if kids else [p] if p.children or p.is_leaf else [])
        return out

    return walk(visible_roots(ctx))


def unread_leaves(ctx: Context, seen: set, keep=lambda projects: projects) -> int:
    """Projets en cours que ne lit pas qui lit toute l'organisation (DGS, élu) : ses totaux sont
    partiels et l'écran le dit, comme le comité, sans nom ni montant (audit 0.1.18, P5). Zéro pour
    qui n'a de droit que sur une partie : son périmètre n'est pas un total partiel."""
    if ctx.actor.tenant_role() is None:
        return 0
    everything = keep([p for p in load_tree(ctx.session, ctx.tenant.id) if p.is_leaf])
    return sum(1 for p in everything if p.id not in seen and counted(p))


@router.get("/portfolio/summary", response_model=PortfolioSummary)
def portfolio_summary(
    ctx: Ctx,
    org_unit_id: uuid.UUID | None = None,
    theme_id: uuid.UUID | None = None,
    type_id: uuid.UUID | None = None,
) -> PortfolioSummary:
    """Indicateurs consolidés selon le catalogue (cahier des charges, section 6).

    Sur les seuls projets visibles. Les montants totalisent ceux que la personne voit ;
    `amounts_projects` dit sur combien de projets (#302, USA-06 : « sur 8 projets »).
    Les filtres de la liste (entité, thème, type) s'y appliquent aussi : le chiffre d'affaires
    et la marge se lisent par BU comme pour le groupe (audit privé, C29).
    """
    ctx.require_member()
    # Règle unique (D-22, #302) : les projets en cours, confidentiels compris ; le reste dit à côté
    units = (
        dict(ctx.session.execute(select(Portfolio.id, Portfolio.org_unit_id)).all())
        if org_unit_id
        else {}
    )

    def kept(projects):
        if org_unit_id:
            projects = [p for p in projects if units.get(p.portfolio_id) == org_unit_id]
        if theme_id:
            projects = [p for p in projects if any(t.theme_id == theme_id for t in p.themes)]
        if type_id:
            projects = [p for p in projects if p.type_id == type_id]
        return projects

    leaves = kept(visible_leaves(ctx))
    count = tally(leaves, lambda p: ctx.access(p.id).masked)
    # Qui lit toute l'organisation sans voir un confidentiel (DGS, élu) l'apprend comme au comité :
    # « total partiel », sans nom ni montant (audit 0.1.18, P5 ; aucun droit ne change)
    hidden = unread_leaves(ctx, {p.id for p in leaves}, kept)
    items = [p for p in leaves if counted(p)]
    priced = [p for p in items if ctx.access(p.id).can_see_amounts]

    def total(key):
        return sum(float(getattr(p, key) or 0) for p in priced) if priced else None

    # Un projet confidentiel masqué compte dans les montants, pas dans la météo ni l'avancement
    open_items = [p for p in items if not ctx.access(p.id).masked]
    open_planned = sum(float(p.budget_planned or 0) for p in open_items)
    # Même pondération que la carte (audit DSI, C7) : par la charge, à défaut par le budget
    from app.portfolio.indicators import _efforts, _profiles

    profiles = _profiles(ctx.session, ctx.tenant.id)
    effort = {p.id: _efforts(ctx.session, p, ctx.today, profiles)[0] for p in open_items}
    effort_total = sum(effort.values())
    if effort_total:
        weighted = round(sum(effort[p.id] * (p.progress or 0) for p in open_items) / effort_total)
    elif open_planned:
        weighted = round(
            sum(float(p.budget_planned or 0) * (p.progress or 0) for p in open_items) / open_planned
        )
    else:
        weighted = 0
    # Marge calculée (0.5.0, lot 6) : la marge réalisée d'un projet à marge calculée
    from app.portfolio.margin import margin_figures

    figures = margin_figures(
        ctx.session, ctx.tenant.id, [p for p in priced if p.margin_mode == "computed"]
    )

    def client(p: Project, k: str):
        if k == "margin_actual" and p.id in figures:
            return figures[p.id]["margin_actual"]
        return getattr(p, k)

    # Chiffre d'affaires et marge **consolidés par entité** : version Pro (0.6.0, § 12.12). Sans
    # elle, sous le filtre d'entité, les montants clients valent `null` ; le total sans filtre et
    # la marge de chaque projet restent au socle
    by_entity = org_unit_id is not None and not pro_on(ctx.tenant, "entity_margin")

    return PortfolioSummary(
        projects=count.count,
        masked=count.masked,
        hidden=hidden,
        preparing=count.preparing,
        closed=count.closed,
        weather={w: sum(1 for p in open_items if p.weather == w) for w in Weather},
        budget_planned=total("budget_planned"),
        budget_committed=total("budget_committed"),
        budget_spent=total("budget_spent"),
        amounts_projects=len(priced),
        progress_weighted=weighted,
        protected_milestones_at_risk=sum(
            1 for p in items if not ctx.access(p.id).masked and milestone_at_risk(p)
        ),
        client_projects=sum(1 for p in open_items if p.client_name),
        # Chiffre d'affaires et marge : sur les projets dont on voit les montants, comme le budget ;
        # le chef de projet lit ceux de ses projets clients (Q6, décision du 17 novembre 2026)
        **{
            k: sum(float(client(p, k) or 0) for p in priced)
            if not by_entity and any(client(p, k) is not None for p in priced)
            else None
            for k in ("revenue_planned", "revenue_actual", "margin_planned", "margin_actual")
        },
    )
