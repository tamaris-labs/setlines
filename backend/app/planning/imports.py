"""Import d'un planning depuis Excel ou CSV (lot L4, parcours P3).

Deux temps, sans rien garder entre les deux : `preview` lit le fichier et propose la
correspondance des colonnes ; `run` relit le même fichier avec la correspondance validée, crée le
projet (ou remplit un projet sans planning) et rend le rapport.
"""

from __future__ import annotations

import io
import json
from datetime import date, timedelta

from fastapi import APIRouter, File, Form, HTTPException, Response, UploadFile, status
from fastapi.responses import StreamingResponse
from pydantic import ValidationError
from sqlalchemy import select

from app.core.auth import Ctx
from app.core.cells import workbook_bytes
from app.core.i18n import lang_of, plural, translate
from app.core.i18n import t as say
from app.core.refusals import too_large
from app.models import Membership, Method, TaskKind, Team, TrackingMode
from app.planning.assignments import assign_imported, parse_owner
from app.planning.builder import add_business_days, materialize
from app.planning.importer import (
    FIELDS,
    ImportError_,
    build,
    normalize,
    read_table,
    suggest_mapping,
)
from app.projects.create import new_project
from app.projects.lifecycle import settle, watch
from app.projects.projects import log, project_for
from app.schemas import ImportPreview, ImportResult, ImportTarget, ProjectCreate

router = APIRouter(prefix="/api/import", tags=["import"])

MAX_BYTES = 5 * 1024 * 1024
REQUIRED = {"name"}

#: Valeurs lues dans le fichier, jamais traduites : noms, références, cellules (1.2.1)
NAMES = ("team", "name", "ref", "value")


def _read(file: UploadFile) -> tuple[bytes, str]:
    content = file.file.read(MAX_BYTES + 1)  # synchrone : routes en def (B-08, rc.25)
    if len(content) > MAX_BYTES:
        raise too_large(5)
    return content, file.filename or "fichier"


def _table(content: bytes, filename: str):
    try:
        return read_table(content, filename)
    except ImportError_ as error:
        raise HTTPException(status.HTTP_422_UNPROCESSABLE_CONTENT, str(error)) from error


def _show(value) -> str:
    if value is None:
        return ""
    if isinstance(value, date):
        return value.strftime("%d/%m/%Y")
    if isinstance(value, float) and value == int(value):
        return str(int(value))
    return str(value)


@router.post("/preview", response_model=ImportPreview)
def preview(ctx: Ctx, file: UploadFile = File(...)) -> ImportPreview:  # noqa: B008
    """Aperçu des 10 premières lignes et correspondance proposée des colonnes."""
    content, filename = _read(file)
    table = _table(content, filename)
    return ImportPreview(
        filename=filename,
        sheet=table.sheet,
        headers=table.headers,
        rows=[[_show(v) for v in row] for row in table.rows[:10]],
        row_count=len(table.rows),
        mapping=suggest_mapping(table.headers),
        fields=[
            {"key": k, "label": say(lang_of(ctx.user), v), "required": k in REQUIRED}
            for k, v in FIELDS.items()
        ],
        source=table.source,
    )


@router.post("", response_model=ImportResult, status_code=status.HTTP_201_CREATED)
def run(
    ctx: Ctx,
    response: Response,
    file: UploadFile = File(...),  # noqa: B008
    mapping: str = Form(...),
    target: str = Form(...),
    reason: str | None = Form(None),
    dry_run: bool = Form(False),
) -> ImportResult:
    """Importe le fichier dans un nouveau projet ou dans un projet sans planning.

    `dry_run` : le même rapport, rien d'écrit (les droits et les refus sont ceux de l'import)."""
    content, filename = _read(file)
    table = _table(content, filename)
    try:
        columns = {
            k: int(v) for k, v in json.loads(mapping).items() if v is not None and k in FIELDS
        }
        where = ImportTarget.model_validate_json(target)
    except (ValueError, ValidationError) as error:
        raise HTTPException(
            status.HTTP_422_UNPROCESSABLE_CONTENT, "Paramètres d'import invalides"
        ) from error
    if any(not 0 <= i < len(table.headers) for i in columns.values()):
        raise HTTPException(
            status.HTTP_422_UNPROCESSABLE_CONTENT, "Colonne inconnue dans la correspondance"
        )

    session = ctx.session
    teams = {
        normalize(t.name): t.id
        for t in session.scalars(select(Team).where(Team.tenant_id == ctx.tenant.id))
    }
    try:
        items, report = build(table, columns, teams)
    except ImportError_ as error:
        raise HTTPException(status.HTTP_422_UNPROCESSABLE_CONTENT, str(error)) from error
    dated = [i for i in items if i.start]
    if not dated:
        raise HTTPException(
            status.HTTP_422_UNPROCESSABLE_CONTENT,
            "Aucune ligne importable : "
            + "; ".join(f"ligne {r} : {m}" for r, m in report.rejected[:5]),
        )
    start = min(i.start for i in dated)
    end = max(i.end or i.start for i in dated)

    if not dry_run:
        return _apply(ctx, filename, items, report, where, reason, start, end)
    # Rapport à blanc : l'import entier est joué dans un point de reprise, puis défait ; les mêmes
    # refus et les mêmes décalages de dates que l'import réel, sans rien garder
    nested = session.begin_nested()
    try:
        result = _apply(ctx, filename, items, report, where, reason, start, end)
    finally:
        nested.rollback()
    ctx.reset()
    response.status_code = status.HTTP_200_OK
    return result.model_copy(update={"project_id": None, "dry_run": True})


def _apply(ctx, filename, items, report, where, reason, start, end) -> ImportResult:
    session = ctx.session
    if where.project_id:
        project, _ = project_for(ctx, where.project_id, "edit")
        if project.has_plan:
            raise HTTPException(
                status.HTTP_409_CONFLICT,
                "Ce projet a déjà un planning : importez dans un nouveau projet",
            )
        created = False
        ref_before = watch(project)
    else:
        if where.project is None:
            raise HTTPException(status.HTTP_422_UNPROCESSABLE_CONTENT, "Indiquez le projet à créer")
        body = ProjectCreate(**where.project.model_dump(), template_id="import", start_date=start)
        project = new_project(ctx, body, Method.waterfall, start, end)
        created = True
        ref_before = None

    project.tracking_mode = TrackingMode.detailed
    built = materialize(
        project, items, first_order=max((t.sort_order for t in project.tasks), default=0) + 10
    )
    settle(ctx, project, ref_before, reason)
    for item, when in built.shifted:
        report.corrected.append(
            (item.row, f"décalée au {when:%d/%m/%Y} pour respecter ses prédécesseurs")
        )
    for pred, succ in built.dropped_links:
        report.corrected.append(
            (succ.row, f"lien depuis « {pred.name} » ignoré : il créait une boucle")
        )
    report.corrected.sort(key=lambda c: c[0] or 0)
    summary = (
        f"Import de « {filename} » : {report.imported} élément{plural(report.imported)}, "
        f"{len(report.rejected)} ligne{plural(len(report.rejected))} rejetée"
        f"{plural(len(report.rejected))}"
    )
    log(ctx, project, "import", summary)
    session.flush()
    # Plusieurs ressources par tâche, chacune à sa part (0.4.2) : affectations en %
    people = _people(ctx)
    owned = [t for t in project.tasks if t.kind == TaskKind.task and t.owner]
    assign_imported(session, owned, {k: u.id for k, u in people.items()}, normalize)
    session.flush()
    ctx.reset()
    report.corrected.extend(_owners_without_role(ctx, project, items, people))
    lang = lang_of(ctx.user)
    return ImportResult(
        project_id=project.id,
        project_name=project.name,
        created=created,
        imported=report.imported,
        phases=report.phases,
        milestones=report.milestones,
        # Compte rendu dans la langue de l'écran (1.2.1) : modèles d'`EN`, noms gardés tels quels
        rejected=[{"row": r, "reason": translate(m, lang, NAMES)} for r, m in report.rejected],
        corrected=[{"row": r, "note": translate(m, lang, NAMES)} for r, m in report.corrected],
    )


def _people(ctx) -> dict:
    """Personnes actives de l'organisation, par nom normalisé."""
    from app.models import User

    return {
        normalize(u.name): u
        for u in ctx.session.scalars(
            select(User)
            .join(Membership, Membership.user_id == User.id)
            .where(Membership.tenant_id == ctx.tenant.id, Membership.active.is_(True))
        )
    }


def _owners_without_role(ctx, project, items, people) -> list[tuple[int | None, str]]:
    """Un responsable du fichier qui est une personne de l'organisation sans rôle sur le projet :
    la tâche lui est indiquée « à vous », mais il ne peut pas la mettre à jour. L'import le dit
    (0.2.1, F3) au lieu de donner des droits que personne n'a choisis."""
    from app.collaboration.notify import access_of

    out, seen = [], set()
    for item in items:
        users = [people.get(normalize(n)) for n, _ in parse_owner(item.owner)]
        for user in users:
            if user is None or user.id in seen:
                continue
            seen.add(user.id)
            a = access_of(ctx, user.id, project.id)
            if a is None or not a.can_update_progress:
                out.append(
                    (
                        item.row,
                        f"{user.name} n'a pas de rôle sur le projet : il lit ses tâches sans "
                        "pouvoir les mettre à jour ; donnez-lui un rôle dans Équipe et droits",
                    )
                )
    return out


# --- Fichier exemple ---

# N°, WBS, nom, durée (jours ouvrés ou texte), avancement, jalon, liens, équipe, responsable
EXAMPLE = [
    (1, "1", "Cadrage", None, None, "", "", "", ""),
    (2, "1.1", "Recueil des besoins", 10, 100, "", "", "Infrastructure", "Julie Bernard"),
    (
        3,
        "1.2",
        "Inventaire des sites et des postes",
        10,
        100,
        "",
        "2",
        "Infrastructure",
        "Thomas Roux",
    ),
    (4, "1.3", "Choix de la solution", "2 sem.", 80, "", "3", "Infrastructure", "Julie Bernard"),
    (5, "1.4", "Validation du cadrage", 0, 0, "oui", "4", "", "Sophie Garnier"),
    (6, "2", "Consultation", None, None, "", "", "", ""),
    (7, "2.1", "Rédaction du cahier des charges", 15, 40, "", "5", "Applications", "Julie Bernard"),
    (8, "2.2", "Publication et réponses", 20, 0, "", "7", "", "Julie Bernard"),
    (9, "2.3", "Analyse des offres", 10, 0, "", "8", "Infrastructure", "Julie Bernard"),
    (10, "2.4", "Notification du marché", 0, 0, "oui", "9", "", "Sophie Garnier"),
    (11, "3", "Déploiement", None, None, "", "", "", ""),
    (
        12,
        "3.1",
        "Préparation du réseau (QoS, VLAN)",
        15,
        0,
        "",
        "10",
        "Infrastructure",
        "Thomas Roux",
    ),
    (13, "3.2", "Site pilote : hôtel de ville", 10, 0, "", "12", "Infrastructure", "Thomas Roux"),
    (14, "3.3", "Retour d'expérience du pilote", 5, 0, "", "13", "", "Julie Bernard"),
    (15, "3.4", "Vague 1 : écoles", 20, 0, "", "14", "Infrastructure", "Thomas Roux"),
    (16, "3.5", "Vague 2 : services techniques", 15, 0, "", "15", "Infrastructure", "Thomas Roux"),
    (
        17,
        "3.6",
        "Vague 3 : sites sportifs et culturels",
        15,
        0,
        "",
        "16",
        "Infrastructure",
        "Thomas Roux",
    ),
    (18, "3.7", "Portabilité des numéros", 10, 0, "", "13FS+5", "", "Julie Bernard"),
    (
        19,
        "3.8",
        "Bascule de l'accueil téléphonique",
        5,
        0,
        "",
        "18;15",
        "Infrastructure",
        "Thomas Roux",
    ),
    (20, "4", "Accompagnement", None, None, "", "", "", ""),
    (21, "4.1", "Guides utilisateurs", 10, 0, "", "13", "Applications", "Julie Bernard"),
    (22, "4.2", "Formation des standardistes", 5, 0, "", "21", "Applications", "Julie Bernard"),
    (23, "4.3", "Sessions de prise en main", 20, 0, "", "22", "Applications", "Julie Bernard"),
    (24, "4.4", "Support renforcé", 15, 0, "", "17", "Applications", "Thomas Roux"),
    (25, "5", "Clôture", None, None, "", "", "", ""),
    (26, "5.1", "Résiliation des anciens contrats", 10, 0, "", "17", "", "Julie Bernard"),
    (27, "5.2", "Contrôle de la qualité d'appel", 5, 0, "", "17", "Infrastructure", "Thomas Roux"),
    (
        28,
        "5.3",
        "Inventaire final et documentation",
        5,
        0,
        "",
        "26",
        "Infrastructure",
        "Thomas Roux",
    ),
    (29, "5.4", "Bilan du projet", 3, 0, "", "28;27", "", "Julie Bernard"),
    (30, "5.5", "Fin du projet", 0, 0, "oui", "29;24", "", "Sophie Garnier"),
]
HEADERS = [
    "N°",
    "WBS",
    "Nom de la tâche",
    "Début",
    "Fin",
    "Durée",
    "% achevé",
    "Jalon",
    "Prédécesseurs",
    "Équipe",
    "Responsable",
]


def example_rows(first_day: date = date(2027, 1, 4)) -> list[list]:
    """Lignes du fichier exemple, avec des dates cohérentes avec les liens."""
    from app.planning.importer import parse_duration, parse_predecessors

    ends: dict[int, date] = {}
    out = []
    for number, wbs, name, duration, progress, milestone, preds, team, owner in EXAMPLE:
        if duration is None:  # ligne de phase : dates calculées par Setlines
            out.append([number, wbs, name, None, None, None, None, None, None, None, None])
            continue
        days = parse_duration(duration)
        start = first_day
        for ref, _, lag in parse_predecessors(preds):
            after = ends[int(ref)] + timedelta(days=1 + lag)
            start = max(start, after)
        while start.weekday() >= 5:
            start += timedelta(days=1)
        end = start if days == 0 else add_business_days(start, days)
        ends[number] = start - timedelta(days=1) if days == 0 else end
        # La fin est laissée vide sur deux lignes : Setlines la déduit de la durée
        shown_end = None if number in (8, 23) else end
        out.append(
            [number, wbs, name, start, shown_end, duration, progress, milestone, preds, team, owner]
        )
    return out


@router.get("/example.xlsx")
def example(ctx: Ctx) -> StreamingResponse:
    """Modèle téléchargeable proposé sur l'écran d'import."""
    from openpyxl import Workbook
    from openpyxl.styles import Alignment, Font, PatternFill

    book = Workbook()
    sheet = book.active
    sheet.title = "Planning"
    sheet.append(HEADERS)
    for cell in sheet[1]:
        cell.font = Font(bold=True)
        cell.fill = PatternFill("solid", fgColor="E7F1FB")
    for row in example_rows():
        sheet.append(row)
        last = sheet.max_row
        if row[3] is None:
            sheet.cell(last, 3).font = Font(bold=True)
        else:
            sheet.cell(last, 3).alignment = Alignment(indent=1)
        for col in (4, 5):
            sheet.cell(last, col).number_format = "DD/MM/YYYY"
    for letter, width in zip("ABCDEFGHIJK", (6, 7, 40, 12, 12, 9, 10, 8, 14, 16, 18), strict=True):
        sheet.column_dimensions[letter].width = width
    sheet.freeze_panes = "A2"
    buffer = io.BytesIO(workbook_bytes(book))
    return StreamingResponse(
        buffer,
        media_type="application/vnd.openxmlformats-officedocument.spreadsheetml.sheet",
        headers={"Content-Disposition": 'attachment; filename="setline-modele-import.xlsx"'},
    )
