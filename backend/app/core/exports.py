"""Journal des exports (cahier des charges, 8 bis : les exports sont tracés).

La plupart des fichiers sont produits dans le navigateur à partir de données déjà filtrées par
les droits ; le serveur autorise l'export et le note au journal. Les classeurs Excel (lot EF)
sont produits ici, à partir des mêmes vues filtrées, et tracés de la même façon. Invités et
prestataires n'exportent pas.
"""

import uuid
from typing import Literal

from fastapi import APIRouter, HTTPException, Response, status
from pydantic import BaseModel, Field
from sqlalchemy import select

from app.arbitrage.workbooks import EN as WORKBOOK_EN
from app.arbitrage.workbooks import XLSX, Column, peak_workbook, plan_workbook, slug, to_bytes
from app.core.auth import Context, Ctx
from app.core.extensions import licence_allows
from app.core.i18n import lang_of
from app.models import Project, SavedScenario
from app.projects.projects import log, project_for
from app.schemas import PeakScenario

router = APIRouter(prefix="/api", tags=["exports"])

LABEL = {
    "gantt-pdf": "Planning exporté en PDF",
    "gantt-png": "Planning exporté en image",
    "map-csv": "Carte du portefeuille exportée en CSV",
    "requests-csv": "Demandes exportées en CSV",
    "projects-csv": "Liste des projets exportée en CSV",
    "support-pdf": "Support d'instance exporté en PDF",
    "support-pptx": "Support d'instance exporté en PowerPoint",
    "decisions-csv": "Registre des décisions exporté en CSV",
    "budget-csv": "Commandes et factures exportées en CSV",
    "budget-xlsx": "Budget exporté en Excel",
    "portfolio-budget-xlsx": "Budget du portefeuille exporté en Excel",
    "plan-pdf": "Plan pluriannuel exporté en PDF",
    "plan-pptx": "Plan pluriannuel exporté en PowerPoint",
    "gantt-xlsx": "Planning exporté en Excel",
    "gantt-msproject": "Planning exporté pour MS Project",
    "peak-xlsx": "Comparaison de scénarios Arbitrage exportée en Excel",
    "peak-xlsx-current": "Scénario Arbitrage en cours exporté en Excel (non enregistré)",
    "committee-xlsx": "Dossier de comité exporté en Excel",
    "committee-pdf": "Dossier de comité exporté en PDF",
    "project-pdf": "Dossier du projet exporté en PDF",
    "programme-pdf": "Dossier du programme exporté en PDF",
    "portfolio-pdf": "Tableau de bord du portefeuille exporté en PDF",
}
#: Exports qui disent qu'un budget a été lu : retirés du journal de qui ne voit pas les montants
BUDGET_EXPORTS = [LABEL[k] for k in ("budget-csv", "budget-xlsx", "portfolio-budget-xlsx")]


class ExportIn(BaseModel):
    kind: Literal[
        "gantt-pdf",
        "gantt-png",
        "map-csv",
        "requests-csv",
        "projects-csv",
        "support-pdf",
        "support-pptx",
        "decisions-csv",
        "budget-csv",
        "plan-pdf",
        "plan-pptx",
        "committee-pdf",
    ]
    project_id: uuid.UUID | None = None


@router.post("/exports", status_code=status.HTTP_204_NO_CONTENT)
def record_export(body: ExportIn, ctx: Ctx) -> Response:
    ctx.require_member()
    # Export PowerPoint : version Pro (0.6.0, § 12.14) ; PDF, PNG, Excel et CSV restent au socle
    if body.kind.endswith("-pptx") and not licence_allows("pptx", ctx.tenant):
        raise HTTPException(status.HTTP_404_NOT_FOUND, "Introuvable")
    project = project_for(ctx, body.project_id, "read")[0] if body.project_id else None
    trace(ctx, body.kind, project)
    ctx.session.commit()
    return Response(status_code=status.HTTP_204_NO_CONTENT)


def trace(ctx: Context, kind: str, project: Project | None = None) -> None:
    """Inscrit l'export au journal du projet, ou au journal global."""
    if project is not None:
        log(ctx, project, "export", LABEL[kind])
    else:
        ctx.log("export", LABEL[kind])


def _file(content: bytes, name: str) -> Response:
    return Response(
        content,
        media_type=XLSX,
        headers={"Content-Disposition": f'attachment; filename="{name}.xlsx"'},
    )


# --- Classeurs Excel (lot EF) ---


@router.get("/projects/{project_id}/plan.xlsx")
def plan_xlsx(project_id: uuid.UUID, ctx: Ctx) -> Response:
    """Le planning tel que la personne le lit : une ligne par phase, tâche et jalon."""
    from app.planning.plan import plan_out

    ctx.require_member()
    project, _ = project_for(ctx, project_id, "read")
    lang = lang_of(ctx.user)
    content = to_bytes(plan_workbook(plan_out(ctx, project), ctx.today, lang))
    trace(ctx, "gantt-xlsx", project)
    ctx.session.commit()
    # Nom du fichier dans la langue de l'écran (0.2.1, L2)
    stem = "schedule" if lang == "en" else "planning"
    fallback = "project" if lang == "en" else "projet"
    return _file(content, f"{stem}-{slug(project.name) or fallback}-{ctx.today.isoformat()}")


@router.get("/projects/{project_id}/plan.xml")
def plan_msproject(project_id: uuid.UUID, ctx: Ctx) -> Response:
    """Le planning tel que la personne le lit, au format XML de MS Project (0.4.0) : ouvert à qui
    lit le planning, comme l'export Excel, sans montant (décision 6 du 25/11)."""
    from app.core.holidays import work_calendar
    from app.planning.msproject_export import MEDIA_TYPE, file_name, write_msproject
    from app.planning.plan import plan_out

    ctx.require_member()
    project, _ = project_for(ctx, project_id, "read")
    plan = plan_out(ctx, project)
    content = write_msproject(plan, work_calendar(ctx.tenant))
    trace(ctx, "gantt-msproject", project)
    return Response(
        content,
        media_type=MEDIA_TYPE,
        headers={"Content-Disposition": f'attachment; filename="{file_name(plan, ctx.today)}"'},
    )


MAX_COMPARED = 3


def _scenario_ids(raw: str) -> list[uuid.UUID]:
    ids: list[uuid.UUID] = []
    for part in filter(None, (s.strip() for s in raw.split(","))):
        try:
            ids.append(uuid.UUID(part))
        except ValueError as error:
            raise HTTPException(status.HTTP_404_NOT_FOUND, "Scénario introuvable") from error
    ids = list(dict.fromkeys(ids))
    if len(ids) > MAX_COMPARED:
        raise HTTPException(
            status.HTTP_422_UNPROCESSABLE_CONTENT, "Trois scénarios comparés au plus"
        )
    return ids


class CurrentExport(BaseModel):
    """Export du scénario en cours (0.5.2) : envoyé dans la requête, jamais enregistré."""

    scenario: PeakScenario
    #: Scénarios gardés à mettre à côté, trois au plus avec le scénario en cours
    scenarios: list[uuid.UUID] = Field(default_factory=list, max_length=MAX_COMPARED - 1)


def _peak_file(ctx: Context, ids: list[uuid.UUID], current: PeakScenario | None) -> Response:
    """Le plan validé, les scénarios gardés `ids` et, s'il est donné, le scénario en cours,
    recalculés comme sur l'écran Arbitrage ; le journal note l'export sans son contenu."""
    from app.arbitrage.arbitrage import _require_simulate, view

    _require_simulate(ctx)
    rows: dict[uuid.UUID, SavedScenario] = {}
    if ids:
        query = select(SavedScenario).where(
            SavedScenario.tenant_id == ctx.tenant.id, SavedScenario.id.in_(ids)
        )
        rows = {r.id: r for r in ctx.session.scalars(query)}
    if len(rows) != len(ids):
        raise HTTPException(status.HTTP_404_NOT_FOUND, "Scénario introuvable")
    lang = lang_of(ctx.user)
    validated = WORKBOOK_EN["Plan validé"] if lang == "en" else "Plan validé"
    columns = [Column(validated, view(ctx, None))]
    described: list[dict] = []
    for sid in ids:
        row = rows[sid]
        scenario = PeakScenario.model_validate(row.content or {})
        names = {e.key: e.name for e in scenario.extras}
        columns.append(Column(row.name, view(ctx, scenario), names))
        described.append(
            {"name": row.name, "author": row.author, "created_at": row.created_at, "note": row.note}
        )
    if current is not None:
        label = "Scénario en cours (non enregistré)"
        name = WORKBOOK_EN[label] if lang == "en" else label
        names = {e.key: e.name for e in current.extras}
        columns.append(Column(name, view(ctx, current), names))
        described.append(
            {"name": name, "author": ctx.user.name, "created_at": ctx.today, "note": None}
        )
    content = to_bytes(peak_workbook(columns, described, ctx.today, lang))
    trace(ctx, "peak-xlsx" if current is None else "peak-xlsx-current")
    ctx.session.commit()
    stem = "prioritisation-scenarios" if lang == "en" else "arbitrage-scenarios"
    return _file(content, f"{stem}-{ctx.today.isoformat()}")


@router.post("/peak/export.xlsx")
def current_peak_xlsx(body: CurrentExport, ctx: Ctx) -> Response:
    """Le plan validé, les scénarios gardés choisis et le scénario tel qu'à l'écran ; rien n'est
    gardé."""
    return _peak_file(ctx, list(dict.fromkeys(body.scenarios)), body.scenario)


@router.get("/peak/export.xlsx")
def peak_xlsx(ctx: Ctx, scenarios: str = "") -> Response:
    """Le plan validé et jusqu'à trois scénarios gardés, recalculés comme sur l'écran Peak."""
    return _peak_file(ctx, _scenario_ids(scenarios), None)
