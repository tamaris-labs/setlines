"""Reprise d'un backlog par fichier CSV (0.6.3, lot 1, décision D12).

Les tickets d'un export de Jira, de Linear ou de GitHub Issues deviennent des stories du backlog
d'un projet agile : titre, type, statut, points, étiquettes, epic. Deux temps, sans rien garder
entre les deux : l'aperçu lit le fichier et dit ce qu'il y a reconnu ; l'import le relit, avec
la possibilité d'un rapport à blanc (`dry_run`) qui rend les mêmes comptes sans rien écrire.

Droits : ceux de la modification du projet (un projet invisible est « introuvable ») ; un
compte invité ou prestataire est refusé. Personnes : l'assigné est rapproché d'un membre de
l'organisation par courriel, puis par nom (seulement si un seul membre porte ce nom et lit le
projet) ; sinon son nom reste en texte sur la story. Jamais de compte créé, jamais d'étiquette
créée. Le fichier est lu puis jeté.
"""

from __future__ import annotations

import re
import uuid
from dataclasses import dataclass, field
from datetime import UTC, datetime
from typing import Annotated, TypedDict

from fastapi import APIRouter, File, Form, HTTPException, Response, UploadFile, status
from pydantic import BaseModel
from sqlalchemy import func, select

from app.agile.sprints import scrum_progress
from app.collaboration.notify import access_of
from app.core.auth import Context, Ctx
from app.core.cells import safe
from app.core.described import one_of, shaped
from app.core.i18n import plural
from app.core.refusals import too_large
from app.core.tables import ImportError_, Table, blank, csv_table, normalize
from app.governance.instances import project_read
from app.models import (
    AccountType,
    Epic,
    Label,
    Membership,
    Method,
    Project,
    Story,
    StoryEvent,
    StoryKind,
    StoryStatus,
    User,
)
from app.projects.projects import forbidden, log

router = APIRouter(prefix="/api/projects/{project_id}/backlog/import", tags=["agilité"])

MAX_BYTES = 5 * 1024 * 1024
# Noms de colonnes (normalisés) de chaque champ ; Jira, Linear et GitHub Issues, français compris
COLUMNS = {
    "key": ["issue key", "cle de ticket", "cle du ticket", "id", "number", "numero", "identifier"],
    "alt_key": ["issue id", "id de ticket", "id du ticket"],
    "title": ["summary", "title", "resume", "titre", "nom", "name", "sujet", "subject"],
    "description": ["description", "body", "corps"],
    "status": ["status", "statut", "state", "etat"],
    "kind": ["issue type", "type de ticket", "type", "type d element"],
    "points": [
        "story point estimate",
        "story points",
        "story point",
        "custom field story points",
        "custom field story point estimate",
        "points",
        "estimate",
        "estimation",
        "points d effort",
    ],
    "labels": ["labels", "label", "etiquettes", "etiquette", "tags"],
    "assignee": ["assignee", "assignees", "assigne", "assigne a", "responsable"],
    "assignee_email": ["assignee email", "courriel de l assigne", "email de l assigne"],
    "epic_name": [
        "parent summary",
        "resume du parent",
        "epic name",
        "nom de l epic",
        "epic",
        "milestone",
        "jalon",
        "project",
        "projet",
    ],
    "epic_ref": [
        "parent",
        "parent id",
        "parent key",
        "parent issue",
        "id du parent",
        "cle du parent",
        "epic link",
        "custom field epic link",
        "lien d epic",
    ],
}
FIELD_LABELS = {
    "title": "Titre",
    "kind": "Type",
    "status": "Statut",
    "points": "Points",
    "labels": "Étiquettes",
    "epic_name": "Epic",
    "assignee": "Assigné",
    "description": "Description",
}
DONE = {
    "done",
    "closed",
    "resolved",
    "complete",
    "completed",
    "finished",
    "fixed",
    "merged",
    "termine",
    "terminee",
    "ferme",
    "fermee",
    "resolu",
    "resolue",
    "fini",
    "finie",
    "livre",
    "livree",
    "clos",
    "cloture",
    "cloturee",
    "pret a livrer",
}
DOING = {
    "in progress",
    "doing",
    "started",
    "in review",
    "review",
    "testing",
    "in test",
    "en cours",
    "en revue",
    "en test",
    "en developpement",
    "a valider",
    "in development",
}
DROPPED = {
    "canceled",
    "cancelled",
    "duplicate",
    "won t do",
    "wont do",
    "rejected",
    "annule",
    "annulee",
    "doublon",
    "rejete",
    "abandonne",
}
BUG = {"bug", "defect", "anomalie", "incident", "defaut", "erreur"}
TECH = {
    "task",
    "tache",
    "sub task",
    "subtask",
    "sous tache",
    "technical task",
    "chore",
    "tech",
    "technique",
    "technical",
    "spike",
    "maintenance",
    "improvement",
    "amelioration",
}
SUBTASK = {"sub task", "subtask", "sous tache"}
EPIC = {"epic", "epique", "epopee"}
KEY = re.compile(r"^[A-Za-z][A-Za-z0-9]*-\d+$|^#?\d+$")


@dataclass
class Ticket:
    row: int
    key: str | None
    alt_key: str | None
    title: str
    description: str | None
    kind: StoryKind
    is_epic: bool
    status: StoryStatus | None  # None : ticket annulé, non repris
    points: int | None
    labels: list[str]
    epic: str | None
    assignee: str | None
    email: str | None


@dataclass
class Backlog:
    source: str | None
    mapping: dict[str, str]  # champ → en-tête reconnu
    tickets: list[Ticket] = field(default_factory=list)
    rejected: list[tuple[int, str]] = field(default_factory=list)
    corrected: list[tuple[int, str]] = field(default_factory=list)


def _source(names: set[str]) -> str | None:
    if "issue key" in names or "cle de ticket" in names or "cle du ticket" in names:
        return "jira"
    if "team" in names and "title" in names:
        return "linear"
    if "title" in names and ("state" in names or "number" in names):
        return "github"
    return None


def read_backlog(content: bytes) -> Backlog:
    """Les tickets d'un export CSV. `ImportError_` si le fichier n'est pas lisible ou sans titre."""
    table = csv_table(content)
    names = {normalize(h) for h in table.headers}
    return parse_backlog(table, _source(names))


def _columns(table: Table) -> dict[str, list[int]]:
    normalized = [normalize(h) for h in table.headers]
    found: dict[str, list[int]] = {}
    for field_name, options in COLUMNS.items():
        # Une seule colonne par champ, dans l'ordre des synonymes ; les étiquettes peuvent
        # occuper plusieurs colonnes (export de Jira)
        for option in options:
            hits = [i for i, h in enumerate(normalized) if h == option]
            if hits:
                found[field_name] = hits if field_name == "labels" else hits[:1]
                break
    return found


def _kind(raw: str | None) -> tuple[StoryKind, bool]:
    text = normalize(raw or "")
    if text in EPIC:
        return StoryKind.story, True
    if text in BUG:
        return StoryKind.bug, False
    if text in TECH:
        return StoryKind.tech, False
    return StoryKind.story, False


def _state(raw: str | None) -> StoryStatus | None:
    text = normalize(raw or "")
    if text in DROPPED:
        return None
    if text in DONE:
        return StoryStatus.done
    if text in DOING:
        return StoryStatus.doing
    return StoryStatus.todo


def _points(raw: object) -> int | None:
    """Points entiers ; ValueError si la valeur n'est pas un nombre positif."""
    if blank(raw):
        return None
    number = float(str(raw).strip().replace(",", "."))
    if number < 0 or number != number:
        raise ValueError(str(raw))
    return int(number + 0.5)


def parse_backlog(table: Table, source: str | None = None) -> Backlog:
    cols = _columns(table)
    if "title" not in cols:
        raise ImportError_(
            "Colonne du titre introuvable : le fichier doit avoir une colonne Summary, Title ou "
            "Titre"
        )
    mapping = {key: table.headers[cols[key][0]] for key in FIELD_LABELS if key in cols}
    if "epic_name" not in cols and "epic_ref" in cols:
        mapping["epic_name"] = table.headers[cols["epic_ref"][0]]
    backlog = Backlog(source, mapping)

    def text(values: list[object], key: str) -> str | None:
        i = cols[key][0] if key in cols else None
        value = values[i] if i is not None and i < len(values) else None
        return None if blank(value) else str(value).strip()

    # Première passe : les lignes, pour retrouver l'epic d'un ticket par la clé de son parent
    parsed: list[Ticket] = []
    by_ref: dict[str, int] = {}
    parent_ref: dict[int, str] = {}
    subtask: set[int] = set()
    for values, number in zip(table.rows, table.row_numbers, strict=True):
        title = text(values, "title")
        if not title:
            backlog.rejected.append((number, "titre manquant"))
            continue
        kind_text = text(values, "kind")
        kind, is_epic = _kind(kind_text)
        state = _state(text(values, "status"))
        if state is None and not is_epic:
            backlog.rejected.append((number, "ticket annulé ou doublon : non repris"))
            continue
        try:
            points = _points(text(values, "points"))
        except ValueError:
            points = None
            backlog.corrected.append((number, f"points illisibles ({text(values, 'points')})"))
        labels: list[str] = []
        for i in cols.get("labels", []):
            if i < len(values) and not blank(values[i]):
                labels += [p.strip() for p in re.split(r"[,;]", str(values[i])) if p.strip()]
        if len(title) > 300:
            backlog.corrected.append((number, "titre coupé à 300 caractères"))
            title = title[:300]
        assignee = text(values, "assignee")
        email = text(values, "assignee_email")
        if assignee and "@" in assignee:
            assignee, email = None, email or assignee
        elif assignee:
            assignee = re.split(r"[,;]", assignee)[0].strip() or None
        epic = text(values, "epic_name") if normalize(kind_text or "") not in SUBTASK else None
        ticket = Ticket(
            row=number,
            key=text(values, "key"),
            alt_key=text(values, "alt_key"),
            title=title,
            description=text(values, "description"),
            kind=kind,
            is_epic=is_epic,
            status=state,
            points=points,
            labels=labels,
            epic=epic,
            assignee=assignee,
            email=email,
        )
        index = len(parsed)
        for ref in (ticket.key, ticket.alt_key):
            if ref:
                by_ref.setdefault(_ref(ref), index)
        raw_parent = text(values, "epic_ref")
        if raw_parent:
            parent_ref[index] = raw_parent
        if normalize(kind_text or "") in SUBTASK:
            subtask.add(index)
        parsed.append(ticket)

    # Seconde passe : l'epic d'un ticket sans nom d'epic vient du parent (remonté jusqu'à l'epic)
    for index, ticket in enumerate(parsed):
        if ticket.is_epic or ticket.epic or index not in parent_ref:
            continue
        found = _epic_of(index, parsed, parent_ref, by_ref)
        if found:
            ticket.epic = found
        elif not KEY.match(parent_ref[index]):
            ticket.epic = parent_ref[index]
        else:
            backlog.corrected.append(
                (
                    ticket.row,
                    f"epic {parent_ref[index]} absente du fichier : story reprise sans epic",
                )
            )
    for ticket in parsed:
        # Un nom commençant par « = », « + », « - » ou « @ » ne s'écrit jamais tel quel
        # (coupé après coup : l'apostrophe ajoutée ne fait pas déborder la colonne)
        ticket.title = safe(ticket.title)[:300]
        if ticket.epic:
            ticket.epic = safe(ticket.epic)[:160]
        if ticket.assignee:
            ticket.assignee = safe(ticket.assignee)[:120]
    backlog.tickets = parsed
    return backlog


def _ref(value: str) -> str:
    found = re.search(r"#\s*(\d+)$", value.strip())
    return found.group(1) if found else value.strip().lower()


def _epic_of(
    index: int, parsed: list[Ticket], parent_ref: dict[int, str], by_ref: dict[str, int]
) -> str | None:
    """Nom de l'epic qui contient ce ticket, en remontant ses parents (au plus cinq étages)."""
    seen = {index}
    current = index
    for _ in range(5):
        raw = parent_ref.get(current)
        if raw is None:
            return None
        up = by_ref.get(_ref(raw))
        if up is None or up in seen:
            return None
        if parsed[up].is_epic:
            return parsed[up].title
        if parsed[up].epic:
            return parsed[up].epic
        seen.add(up)
        current = up
    return None


# --- Interface de programmation ---


class TicketRow(TypedDict):
    row: int
    title: str
    kind: str
    status: str
    points: int | None
    epic: str | None
    assignee: str | None


class RejectedTicket(TypedDict):
    row: int
    reason: str


class CorrectedTicket(TypedDict):
    row: int
    note: str


class BacklogPreview(BaseModel):
    filename: str
    #: Outil d'origine reconnu à ses en-têtes ; vide quand le fichier est un CSV ordinaire
    source: Annotated[str, one_of("jira", "linear", "github")] | None = None
    row_count: int
    #: Champ Setlines → en-tête du fichier qui l'alimente
    mapping: dict[str, str]
    #: Libellés des champs reconnus, pour l'écran
    fields: dict[str, str]
    #: Les dix premiers tickets, tels qu'ils seraient repris
    rows: Annotated[list[dict], shaped(list[TicketRow])]
    epics: list[str]
    rejected: Annotated[list[dict], shaped(list[RejectedTicket])]


class BacklogImportResult(BaseModel):
    dry_run: bool
    imported: int
    epics_created: int
    epics_reused: int
    #: Assignés rapprochés d'un membre / gardés en texte
    assigned: int
    assigned_as_text: int
    rejected: Annotated[list[dict], shaped(list[RejectedTicket])]
    corrected: Annotated[list[dict], shaped(list[CorrectedTicket])]


def _read(file: UploadFile) -> Backlog:
    content = file.file.read(MAX_BYTES + 1)  # synchrone : routes en def
    if len(content) > MAX_BYTES:
        raise too_large(5)
    name = (file.filename or "").lower()
    if not name.endswith((".csv", ".txt")):
        raise HTTPException(
            status.HTTP_422_UNPROCESSABLE_CONTENT,
            "Format non pris en charge : déposez l'export CSV de Jira, Linear ou GitHub",
        )
    try:
        return read_backlog(content)
    except ImportError_ as error:
        raise HTTPException(status.HTTP_422_UNPROCESSABLE_CONTENT, str(error)) from error


def _project(ctx: Context, project_id: uuid.UUID) -> Project:
    """Projet que la personne modifie : invisible = introuvable, lecteur ou prestataire refusé ;
    un compte invité ou prestataire ne reprend rien (la reprise est un acte de membre)."""
    project, access = project_read(ctx, project_id, "edit")
    if access.account_type != AccountType.member:
        raise forbidden("La reprise d'un backlog est réservée aux membres de l'organisation")
    if project.method not in (Method.scrum, Method.kanban):
        raise HTTPException(
            status.HTTP_409_CONFLICT, "Ce projet n'est pas un projet agile : il n'a pas de backlog"
        )
    return project


@router.post("/preview", response_model=BacklogPreview)
def preview(
    project_id: uuid.UUID,
    ctx: Ctx,
    file: UploadFile = File(...),  # noqa: B008
) -> BacklogPreview:
    """Ce que le fichier contient : l'outil reconnu, les colonnes reprises, dix tickets."""
    _project(ctx, project_id)
    backlog = _read(file)
    stories = [t for t in backlog.tickets if not t.is_epic]
    epics = list(dict.fromkeys([t.title for t in backlog.tickets if t.is_epic]))
    for t in stories:
        if t.epic and t.epic not in epics:
            epics.append(t.epic)
    return BacklogPreview(
        filename=file.filename or "fichier",
        source=backlog.source,
        row_count=len(stories),
        mapping=backlog.mapping,
        fields={k: v for k, v in FIELD_LABELS.items() if k in backlog.mapping},
        rows=[
            {
                "row": t.row,
                "title": t.title,
                "kind": t.kind.value,
                "status": (t.status or StoryStatus.todo).value,
                "points": t.points,
                "epic": t.epic,
                "assignee": t.assignee or t.email,
            }
            for t in stories[:10]
        ],
        epics=epics,
        rejected=[{"row": r, "reason": m} for r, m in backlog.rejected[:50]],
    )


def _people(ctx: Context, project: Project) -> tuple[dict[str, User], dict[str, list[User]]]:
    """Membres actifs de l'organisation qui lisent le projet : par courriel, puis par nom."""
    by_email: dict[str, User] = {}
    by_name: dict[str, list[User]] = {}
    users = ctx.session.scalars(
        select(User)
        .join(Membership, Membership.user_id == User.id)
        .where(Membership.tenant_id == ctx.tenant.id, Membership.active.is_(True))
    )
    for user in users:
        access = access_of(ctx, user.id, project.id)
        if access is None or not access.can_read:
            continue
        by_email[user.email.lower()] = user
        by_name.setdefault(normalize(user.name), []).append(user)
    return by_email, by_name


@router.post("", response_model=BacklogImportResult, status_code=status.HTTP_201_CREATED)
def run(
    project_id: uuid.UUID,
    ctx: Ctx,
    response: Response,
    file: UploadFile = File(...),  # noqa: B008
    dry_run: bool = Form(False),
) -> BacklogImportResult:
    """Ajoute les tickets du fichier au backlog ; `dry_run` : le même rapport, rien d'écrit."""
    project = _project(ctx, project_id)
    backlog = _read(file)
    session = ctx.session
    report = BacklogImportResult(
        dry_run=dry_run,
        imported=0,
        epics_created=0,
        epics_reused=0,
        assigned=0,
        assigned_as_text=0,
        rejected=[],
        corrected=[],
    )
    rejected = list(backlog.rejected)
    corrected = list(backlog.corrected)

    epics = {
        normalize(e.name): e
        for e in session.scalars(select(Epic).where(Epic.project_id == project.id))
    }
    epic_rank = session.scalar(select(func.max(Epic.rank)).where(Epic.project_id == project.id))
    rank = session.scalar(select(func.max(Story.rank)).where(Story.project_id == project.id)) or 0
    existing = {
        normalize(t)
        for t in session.scalars(select(Story.title).where(Story.project_id == project.id))
    }
    labels = {
        normalize(label.name): label.id
        for label in session.scalars(select(Label).where(Label.tenant_id == ctx.tenant.id))
    }
    by_email, by_name = _people(ctx, project)
    new_epics: set[str] = set()
    seen_reused: set[str] = set()
    now = datetime.now(UTC)

    def epic_for(name: str, done: bool = False) -> uuid.UUID | None:
        nonlocal epic_rank
        key = normalize(name)
        epic = epics.get(key)
        if epic is None:
            new_epics.add(key)
            report.epics_created += 1
            epic_rank = (epic_rank or 0) + 1
            epic = Epic(
                id=uuid.uuid4(),
                tenant_id=ctx.tenant.id,
                project_id=project.id,
                name=name[:160],
                rank=epic_rank,
                done=done,
            )
            epics[key] = epic
            if not dry_run:
                session.add(epic)
            return epic.id
        if key not in new_epics:
            seen_reused.add(key)
        return epic.id

    for ticket in backlog.tickets:
        if ticket.is_epic:
            epic_for(ticket.title, ticket.status == StoryStatus.done)
    for ticket in backlog.tickets:
        if ticket.is_epic:
            continue
        key = normalize(ticket.title)
        if key in existing:
            rejected.append((ticket.row, "déjà dans le backlog : ticket non repris"))
            continue
        existing.add(key)
        owner: User | None = None
        if ticket.email:
            owner = by_email.get(ticket.email.lower())
        if owner is None and ticket.assignee:
            same = by_name.get(normalize(ticket.assignee), [])
            owner = same[0] if len(same) == 1 else None
        if owner is not None:
            report.assigned += 1
        elif ticket.assignee or ticket.email:
            report.assigned_as_text += 1
        label_ids = []
        for name in ticket.labels:
            found = labels.get(normalize(name))
            if found is None:
                corrected.append((ticket.row, f"étiquette « {name} » inconnue, non reprise"))
            elif str(found) not in label_ids:
                label_ids.append(str(found))
        epic_id = epic_for(ticket.epic) if ticket.epic else None
        rank += 1
        report.imported += 1
        if dry_run:
            continue
        state = ticket.status or StoryStatus.todo
        story = Story(
            id=uuid.uuid4(),
            tenant_id=ctx.tenant.id,
            project_id=project.id,
            title=ticket.title,
            description=ticket.description,
            points=ticket.points,
            kind=ticket.kind,
            rank=rank,
            labels=label_ids,
            status=state,
            epic_id=epic_id,
            owner_id=owner.id if owner else None,
            owner_name=None if owner else (ticket.assignee or (ticket.email or "")[:120] or None),
        )
        if state != StoryStatus.todo:
            story.started_at = now
            story.events.append(StoryEvent(id=uuid.uuid4(), at=now, status=state))
        if state == StoryStatus.done:
            story.done_at = now
        session.add(story)

    report.epics_reused = len(seen_reused)
    report.rejected = [{"row": r, "reason": m} for r, m in sorted(rejected)]
    report.corrected = [{"row": r, "note": m} for r, m in sorted(corrected)]
    if dry_run:
        response.status_code = status.HTTP_200_OK
        return report
    session.flush()
    scrum_progress(ctx, project)
    log(
        ctx,
        project,
        "import",
        f"Reprise du backlog « {file.filename or 'fichier'} » : {report.imported} "
        f"stor{'ies' if report.imported > 1 else 'y'}, {len(rejected)} ligne"
        f"{plural(len(rejected))} non reprise{plural(len(rejected))}",
    )
    session.flush()
    return report
