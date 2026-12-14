"""Imports en nombre (0.1.10) : une liste de personnes (E22) et un portefeuille existant (E23).

Le fichier (Excel ou CSV, première ligne d'en-têtes) se lit en deux temps : un essai qui dit, ligne
par ligne, ce qui serait fait, puis l'import. Rien n'est écrit pendant l'essai. Les colonnes se
reconnaissent à leur nom, avec ou sans accents ; une colonne inconnue est ignorée.

- Personnes : l'administration seule ; aucun courriel n'est envoyé, chacun se connecte en demandant
  son lien depuis la page de connexion avec son adresse. Une personne déjà dans l'organisation est
  laissée telle quelle. Une personne qui a déjà un compte dans une autre organisation est rattachée
  sous ce compte (rien de l'autre organisation n'est montré ici) et reçoit un avis, comme à l'ajout
  unitaire. L'équipe nommée, si elle existe, la reçoit comme membre.
- Projets : qui peut créer un projet dans le portefeuille visé (les mêmes droits qu'à l'écran) ; le
  projet est créé en suivi global (sans planning), la personne qui importe en devient responsable,
  comme à la création. Un projet du même nom dans le même portefeuille n'est pas recréé s'il est
  lisible par la personne : un projet qu'elle ne lit pas (confidentiel compris) n'est jamais
  confirmé, et le projet importé est alors créé à côté, sans rien modifier de l'autre.
- Une valeur illisible (date, montant, avancement) refuse la ligne avec un message qui la cite :
  l'essai et l'import appliquent la même lecture, rien n'est remplacé en silence.
"""

from __future__ import annotations

import re
import uuid
from datetime import UTC, date, datetime, timedelta

from fastapi import APIRouter, File, Form, HTTPException, Response, UploadFile, status
from pydantic import BaseModel
from sqlalchemy import func, select

from app.compliance.service import import_refusal
from app.core.auth import Context, Ctx, SettingsDep, now, send_mail
from app.core.cells import csv_text
from app.core.elsewhere import elsewhere
from app.core.i18n import lang_of, plural
from app.core.i18n import t as say
from app.core.refusals import Refusal, invalid, too_large
from app.models import (
    AccountType,
    ActivityLog,
    Membership,
    Method,
    OrgUnit,
    Portfolio,
    Project,
    ProjectStatus,
    Role,
    RoleAssignment,
    Scope,
    Team,
    TeamMember,
    TrackingMode,
    User,
    UserSession,
    Weather,
)
from app.organisation.joining import ask_consent, attach, waiting
from app.planning.importer import ImportError_, normalize, parse_date, parse_progress, read_table

router = APIRouter(prefix="/api/import", tags=["import"])

MAX_BYTES = 5 * 1024 * 1024
MAX_ROWS = 2000
EMAIL = re.compile(r"^[^@\s]+@[^@\s]+\.[^@\s]+$")


class LineOut(BaseModel):
    row: int
    name: str
    #: created (créé ou à créer), updated (déjà là, mis à jour), kept (laissé tel quel), error
    outcome: str
    message: str | None = None


class ColumnOut(BaseModel):
    #: Champ attendu (« Courriel »), et l'en-tête du fichier qui l'alimente, ou rien
    field: str
    header: str | None = None
    required: bool = False


class BulkOut(BaseModel):
    applied: bool
    created: int
    updated: int = 0
    kept: int
    errors: int
    lines: list[LineOut]
    #: Correspondance des colonnes du fichier, et en-têtes qu'aucun champ ne lit
    columns: list[ColumnOut] = []
    ignored: list[str] = []
    #: Import fait : son entrée au journal, pour l'annuler (personnes, 0.2.6, N24)
    import_id: uuid.UUID | None = None


def _read(file: UploadFile):
    content = file.file.read(MAX_BYTES + 1)
    if len(content) > MAX_BYTES:
        raise too_large(5)
    try:
        table = read_table(content, file.filename or "fichier")
    except ImportError_ as error:
        raise HTTPException(status.HTTP_422_UNPROCESSABLE_CONTENT, str(error)) from error
    if len(table.rows) > MAX_ROWS:
        raise Refusal(
            status.HTTP_422_UNPROCESSABLE_CONTENT,
            "bulk_import.too_many_rows",
            "{max_rows} lignes au plus par import",
            {"max_rows": MAX_ROWS},
        )
    return table


def _columns(headers: list[str], synonyms: dict[str, tuple[str, ...]]) -> dict[str, int]:
    """Colonne de chaque champ, reconnue à son nom (sans accents ni majuscules)."""
    found: dict[str, int] = {}
    names = [normalize(h) for h in headers]
    for key, words in synonyms.items():
        for i, h in enumerate(names):
            if i not in found.values() and h in words:
                found[key] = i
                break
    return found


def _text(row: list, col: int | None) -> str:
    if col is None or col >= len(row) or row[col] is None:
        return ""
    value = row[col]
    if isinstance(value, float) and value == int(value):
        value = int(value)
    return str(value).strip()


def _say(ctx: Context, template: str, **values) -> str:
    """Message d'une ligne dans la langue de la personne (0.2.2, rejeu du 18/11)."""
    return say(lang_of(ctx.user), template, **values)


def _mapping(
    headers: list[str],
    cols: dict[str, int],
    labels: dict[str, str],
    required: tuple[str, ...],
    lang: str = "fr",
) -> dict:
    """Ce que le fichier alimente : un champ par ligne, avec l'en-tête reconnu (ou rien), et les
    en-têtes ignorés. L'écran le montre avant d'importer."""
    used = set(cols.values())
    return {
        "columns": [
            ColumnOut(
                field=say(lang, label),
                header=headers[cols[key]] if key in cols and cols[key] < len(headers) else None,
                required=key in required,
            )
            for key, label in labels.items()
        ],
        "ignored": [h for i, h in enumerate(headers) if i not in used and str(h).strip()],
    }


def _summary(lines: list[LineOut], applied: bool, mapping: dict | None = None) -> BulkOut:
    return BulkOut(
        **(mapping or {}),
        applied=applied,
        created=sum(1 for x in lines if x.outcome == "created"),
        updated=sum(1 for x in lines if x.outcome == "updated"),
        kept=sum(1 for x in lines if x.outcome == "kept"),
        errors=sum(1 for x in lines if x.outcome == "error"),
        lines=lines,
    )


# --- Personnes (E22) ---

PEOPLE = {
    "name": ("nom", "nom complet", "prenom nom", "nom prenom", "personne", "name", "full name"),
    "email": ("courriel", "email", "e mail", "mail", "adresse", "adresse electronique"),
    "title": ("fonction", "poste", "titre", "title", "job title"),
    "role": ("role", "role organisation", "profil", "role sur l organisation"),
    "team": ("equipe", "service", "team"),
}

ROLES = {
    "lecteur": Role.reader,
    "lectrice": Role.reader,
    "reader": Role.reader,
    "contributeur": Role.contributor,
    "contributrice": Role.contributor,
    "contributor": Role.contributor,
    "responsable": Role.manager,
    "chef de projet": Role.manager,
    "cheffe de projet": Role.manager,
    "manager": Role.manager,
    "pilote": Role.pilot,
    "pilot": Role.pilot,
}

PEOPLE_FIELDS = {
    "name": "Nom",
    "email": "Courriel",
    "title": "Fonction",
    "role": "Rôle",
    "team": "Équipe",
}

ROLE_NAMES = {
    Role.reader: "lecteur",
    Role.contributor: "contributeur",
    Role.manager: "responsable",
    Role.pilot: "pilote",
}


@router.post("/people", response_model=BulkOut)
def import_people(
    ctx: Ctx,
    settings: SettingsDep,
    file: UploadFile = File(...),  # noqa: B008
    apply: bool = Form(False),  # noqa: B008
    default_role: str = Form(""),  # noqa: B008
    default_team: str = Form(""),  # noqa: B008
    update_existing: bool = Form(False),  # noqa: B008
) -> BulkOut:
    """Personnes de l'organisation, depuis un export de l'annuaire (nom, courriel, fonction, rôle,
    équipe). L'essai (`apply` faux) n'écrit rien. `default_role` et `default_team` valent pour
    toute ligne du fichier qui n'a pas le sien. `update_existing` (0.2.6, N24) met à jour les
    personnes déjà là : rôle sur l'organisation, fonction, équipe ajoutée ; jamais le rôle d'un
    administrateur. L'import fait s'annule ensuite (`undo_people`)."""
    ctx.require_admin()
    table = _read(file)
    cols = _columns(table.headers, PEOPLE)
    mapping = _mapping(table.headers, cols, PEOPLE_FIELDS, ("name", "email"), lang_of(ctx.user))
    if "email" not in cols or "name" not in cols:
        raise invalid("Colonnes « Nom » et « Courriel » attendues sur la première ligne")
    session = ctx.session
    fallback_role = ROLES.get(normalize(default_role)) if default_role.strip() else None
    if default_role.strip() and fallback_role is None:
        raise invalid("Rôle par défaut inconnu : lecteur, contributeur, responsable ou pilote")
    fallback_team = None
    if default_team.strip():
        fallback_team = session.scalar(
            select(Team).where(
                Team.tenant_id == ctx.tenant.id,
                func.lower(Team.name) == default_team.strip().lower(),
            )
        )
        if fallback_team is None:
            raise Refusal(
                status.HTTP_422_UNPROCESSABLE_CONTENT,
                "bulk_import.default_team_unknown",
                "Équipe par défaut inconnue : {default_team}",
                {"default_team": default_team},
            )
    members = {
        u.email.lower(): u
        for u in session.scalars(
            select(User)
            .join(Membership, Membership.user_id == User.id)
            .where(Membership.tenant_id == ctx.tenant.id)
        )
    }
    admins = set(
        session.scalars(
            select(RoleAssignment.user_id).where(
                RoleAssignment.tenant_id == ctx.tenant.id,
                RoleAssignment.scope == Scope.tenant,
                RoleAssignment.role == Role.admin,
            )
        )
    )
    to_update: list[dict] = []
    teams = {
        t.name.strip().lower(): t
        for t in session.scalars(select(Team).where(Team.tenant_id == ctx.tenant.id))
    }
    lines: list[LineOut] = []
    seen: set[str] = set()
    to_create: list[tuple[str, str, str, Role | None, Team | None]] = []
    for row, number in zip(table.rows, table.row_numbers, strict=False):
        name, email = _text(row, cols.get("name")), _text(row, cols.get("email")).lower()
        if not name and not email:
            continue
        label = name or email
        if not EMAIL.match(email):
            lines.append(
                LineOut(
                    row=number, name=label, outcome="error", message=_say(ctx, "Courriel invalide")
                )
            )
            continue
        if len(name) < 2:
            lines.append(
                LineOut(row=number, name=label, outcome="error", message=_say(ctx, "Nom manquant"))
            )
            continue
        if email in members and update_existing and email not in seen:
            # Mise à jour d'une personne déjà là (0.2.6, N24) : rôle, fonction, équipe
            seen.add(email)
            change = _update_plan(ctx, members[email], row, cols, teams, admins)
            if isinstance(change, str):
                lines.append(LineOut(row=number, name=name, outcome="error", message=change))
            elif change["notes"]:
                message = " ; ".join(change["notes"] + change["remarks"])
                lines.append(LineOut(row=number, name=name, outcome="updated", message=message))
                to_update.append(change)
            else:
                note = " ; ".join([_say(ctx, "Déjà membre, rien à changer"), *change["remarks"]])
                lines.append(LineOut(row=number, name=name, outcome="kept", message=note))
            continue
        if email in members:
            # Laissée telle quelle : on le dit quand le fichier apportait autre chose (audit 0.1.10)
            ignored = [
                _say(ctx, label)
                for label, key in (("rôle", "role"), ("fonction", "title"), ("équipe", "team"))
                if _text(row, cols.get(key))
            ]
            if update_existing:  # deuxième ligne de la même personne
                lines.append(
                    LineOut(
                        row=number,
                        name=name,
                        outcome="error",
                        message=_say(ctx, "Courriel en double"),
                    )
                )
                continue
            note = _say(ctx, "Déjà membre")
            if ignored:
                note = _say(
                    ctx,
                    "Déjà membre, compte laissé tel quel (non appliqués : {list})",
                    list=", ".join(ignored),
                )
            lines.append(LineOut(row=number, name=name, outcome="kept", message=note))
            continue
        if email in seen:
            lines.append(
                LineOut(
                    row=number, name=name, outcome="error", message=_say(ctx, "Courriel en double")
                )
            )
            continue
        seen.add(email)
        raw_role = normalize(_text(row, cols.get("role")))
        role = ROLES.get(raw_role) if raw_role else fallback_role
        if raw_role and role is None:
            lines.append(
                LineOut(
                    row=number,
                    name=name,
                    outcome="error",
                    message=_say(
                        ctx, "Rôle inconnu : lecteur, contributeur, responsable ou pilote"
                    ),
                )
            )
            continue
        team_name = _text(row, cols.get("team"))
        team = teams.get(team_name.lower()) if team_name else fallback_team
        notes = []
        if role:
            role_name = _say(ctx, ROLE_NAMES[role])
            notes.append(_say(ctx, "rôle « {role} » sur toute l'organisation", role=role_name))
        if team_name and team is None:
            notes.append(_say(ctx, "équipe « {team} » inconnue, ignorée", team=team_name))
        message = " ; ".join(notes) or None
        lines.append(LineOut(row=number, name=name, outcome="created", message=message))
        to_create.append((name[:120], email, _text(row, cols.get("title"))[:120], role, team))
    import_id = None
    if apply and (to_create or to_update):
        from app.platform.quotas import check_members

        if to_create:
            check_members(ctx, len(to_create))
        told: list[User] = []
        # Ce que l'import a fait, gardé au journal pour pouvoir l'annuler (0.2.6, N24)
        done: dict = {"created": [], "updated": []}
        for name, email, title, role, team in to_create:
            user = session.scalar(select(User).where(func.lower(User.email) == email))
            new_account = user is None
            if user is None:
                user = User(email=email, name=name, title=title or None)
                session.add(user)
                session.flush()
            # Compte déjà ouvert ailleurs : rattaché seulement après son accord (1.0.4, C1 bis)
            membership = attach(ctx, settings, user, name, AccountType.member, new=new_account)
            if waiting(membership):
                ask_consent(ctx, settings, user)
            elif not new_account:
                told.append(user)
            if role:
                session.add(
                    RoleAssignment(
                        tenant_id=ctx.tenant.id, user_id=user.id, scope=Scope.tenant, role=role
                    )
                )
            if team:
                session.add(TeamMember(team_id=team.id, user_id=user.id))
            done["created"].append({"user": str(user.id), "new_account": new_account})
        for change in to_update:
            done["updated"].append(_apply_update(ctx, change))
        n, u = len(to_create), len(to_update)
        summary = f"Import de personnes : {n} ajoutée{plural(n)}"
        if u:
            summary += f", {u} mise{plural(u)} à jour"
        entry = ActivityLog(
            tenant_id=ctx.tenant.id,
            action=IMPORT_ACTION,
            summary=summary,
            before={},
            after=done,
            author=ctx.user.name,
            user_id=ctx.user.id,
            account_type=ctx.membership.account_type.value,
        )
        session.add(entry)
        session.flush()
        import_id = entry.id
        if told:
            # Comme l'ajout unitaire (audit droits A5) : sans lien de connexion
            session.commit()  # commit volontaire : durable avant le courriel
            for user in told:
                lang = lang_of(user, fallback_to_request=False)
                send_mail(
                    settings,
                    user.email,
                    say(lang, "Setlines : accès à {organisation}", organisation=ctx.tenant.name),
                    say(
                        lang,
                        "Bonjour {name},\n\nVotre compte Setlines donne désormais accès à "
                        "l'organisation « {organisation} » (ajout par {author}). Vous la trouverez "
                        "dans le choix des organisations à votre prochaine connexion.\n\nSi vous "
                        "ne l'attendiez pas, répondez à l'administration de cette organisation.",
                        name=user.name,
                        organisation=ctx.tenant.name,
                        author=ctx.user.name,
                    ),
                )
    out = _summary(lines, apply, mapping)
    out.import_id = import_id
    return out


# --- Mise à jour et annulation d'un import de personnes (0.2.6, N24) ---

IMPORT_ACTION = "people_import"
UNDO_ACTION = "people_import_undo"
#: Un import s'annule pendant sept jours
UNDO_DAYS = 7


def _tenant_role(ctx: Context, user_id: uuid.UUID) -> Role | None:
    return ctx.session.scalar(
        select(RoleAssignment.role).where(
            RoleAssignment.tenant_id == ctx.tenant.id,
            RoleAssignment.user_id == user_id,
            RoleAssignment.scope == Scope.tenant,
        )
    )


def _update_plan(ctx: Context, user: User, row: list, cols: dict, teams: dict, admins: set):
    """Ce que la ligne change pour une personne déjà là, ou le message qui la refuse."""
    notes: list[str] = []
    remarks: list[str] = []
    change: dict = {
        "user": user,
        "notes": notes,
        "remarks": remarks,
        "role": None,
        "title": None,
        "team": None,
    }
    raw_role = normalize(_text(row, cols.get("role")))
    if raw_role:
        role = ROLES.get(raw_role)
        if role is None:
            return _say(ctx, "Rôle inconnu : lecteur, contributeur, responsable ou pilote")
        if user.id in admins:
            remarks.append(_say(ctx, "administrateur : rôle laissé tel quel"))
        elif _tenant_role(ctx, user.id) != role:
            change["role"] = role
            notes.append(
                _say(
                    ctx,
                    "rôle « {role} » sur toute l'organisation",
                    role=_say(ctx, ROLE_NAMES[role]),
                )
            )
    title = _text(row, cols.get("title"))[:120]
    # Accès ailleurs : la fonction est à elle, jamais comparée à la saisie (sinon l'aperçu dirait
    # qu'elle a un compte ailleurs, relecture sécurité 1.0.4)
    if title and (title != (user.title or "") or elsewhere(ctx.session, user.id, ctx.tenant.id)):
        change["title"] = title
        notes.append(_say(ctx, "fonction « {title} »", title=title))
    team_name = _text(row, cols.get("team"))
    if team_name:
        team = teams.get(team_name.lower())
        if team is None:
            remarks.append(_say(ctx, "équipe « {team} » inconnue, ignorée", team=team_name))
        elif ctx.session.get(TeamMember, (team.id, user.id)) is None:
            change["team"] = team
            notes.append(_say(ctx, "équipe « {team} » ajoutée", team=team.name))
    return change


def _apply_update(ctx: Context, change: dict) -> dict:
    """Applique une mise à jour et rend ce qu'il faut pour la défaire."""
    user: User = change["user"]
    record: dict = {"user": str(user.id)}
    if change["role"] is not None:
        before = _tenant_role(ctx, user.id)
        record["role_before"] = before.value if before else None
        for row in ctx.session.scalars(
            select(RoleAssignment).where(
                RoleAssignment.tenant_id == ctx.tenant.id,
                RoleAssignment.user_id == user.id,
                RoleAssignment.scope == Scope.tenant,
            )
        ):
            ctx.session.delete(row)
        ctx.session.flush()
        ctx.session.add(
            RoleAssignment(
                tenant_id=ctx.tenant.id, user_id=user.id, scope=Scope.tenant, role=change["role"]
            )
        )
    # Accès dans une autre organisation : sa fonction est à elle (intrusion 0.8.1, F4)
    if change["title"] is not None and not elsewhere(ctx.session, user.id, ctx.tenant.id):
        record["title_before"] = user.title
        user.title = change["title"]
    if change["team"] is not None:
        ctx.session.add(TeamMember(team_id=change["team"].id, user_id=user.id))
        record["team"] = str(change["team"].id)
    return record


class ImportEntryOut(BaseModel):
    id: uuid.UUID
    created_at: datetime
    author: str | None
    summary: str
    #: Encore annulable (sept jours, pas déjà annulé)
    undoable: bool


def _undone_ids(ctx: Context) -> set[str]:
    return {
        str(e.before.get("import"))
        for e in ctx.session.scalars(
            select(ActivityLog).where(
                ActivityLog.tenant_id == ctx.tenant.id, ActivityLog.action == UNDO_ACTION
            )
        )
    }


def _undoable(ctx: Context, entry: ActivityLog) -> bool:
    at = entry.created_at if entry.created_at.tzinfo else entry.created_at.replace(tzinfo=UTC)
    return str(entry.id) not in _undone_ids(ctx) and at >= now() - timedelta(days=UNDO_DAYS)


@router.get("/people/last", response_model=ImportEntryOut | None)
def last_people_import(ctx: Ctx) -> ImportEntryOut | None:
    """Dernier import de personnes de l'organisation, et s'il s'annule encore."""
    ctx.require_admin()
    entry = ctx.session.scalar(
        select(ActivityLog)
        .where(ActivityLog.tenant_id == ctx.tenant.id, ActivityLog.action == IMPORT_ACTION)
        .order_by(ActivityLog.created_at.desc())
        .limit(1)
    )
    if entry is None:
        return None
    return ImportEntryOut(
        id=entry.id,
        created_at=entry.created_at,
        author=entry.author,
        summary=entry.summary,
        undoable=_undoable(ctx, entry),
    )


class UndoOut(BaseModel):
    removed: int
    deactivated: int
    restored: int
    lines: list[str]


def _connected(ctx: Context, user_id: uuid.UUID, since: datetime) -> bool:
    """La personne s'est connectée à l'organisation depuis l'import."""
    return (
        ctx.session.scalar(
            select(func.count())
            .select_from(UserSession)
            .where(
                UserSession.tenant_id == ctx.tenant.id,
                UserSession.user_id == user_id,
                UserSession.created_at >= since,
            )
        )
        or 0
    ) > 0


@router.post("/people/{import_id}/undo", response_model=UndoOut)
def undo_people(import_id: uuid.UUID, ctx: Ctx) -> UndoOut:
    """Annule un import de personnes : retire l'accès des personnes ajoutées (désactivées si
    elles se sont déjà connectées), rend leur rôle et leur fonction aux personnes mises à jour,
    les retire des équipes où l'import les avait mises. Tracé au journal."""
    ctx.require_admin()
    session = ctx.session
    entry = session.get(ActivityLog, import_id)
    if entry is None or entry.tenant_id != ctx.tenant.id or entry.action != IMPORT_ACTION:
        raise HTTPException(status.HTTP_404_NOT_FOUND, "Import introuvable")
    if not _undoable(ctx, entry):
        raise Refusal(
            status.HTTP_409_CONFLICT,
            "bulk_import.undo_expired",
            "Cet import ne s'annule plus (déjà annulé, ou fait il y a plus de {undo_days} jours)",
            {"undo_days": UNDO_DAYS},
        )
    since = entry.created_at
    removed = deactivated = restored = 0
    lines: list[str] = []
    tenant_teams = select(Team.id).where(Team.tenant_id == ctx.tenant.id)
    for item in entry.after.get("created", []):
        user = session.get(User, uuid.UUID(item["user"]))
        membership = (
            session.scalar(
                select(Membership).where(
                    Membership.tenant_id == ctx.tenant.id, Membership.user_id == user.id
                )
            )
            if user
            else None
        )
        if membership is None:
            continue
        if _connected(ctx, user.id, since) or ctx.user.id == user.id:
            membership.active = False
            deactivated += 1
            lines.append(
                _say(ctx, "{name} : accès désactivé (une connexion a déjà eu lieu)", name=user.name)
            )
            continue
        for row in session.scalars(
            select(RoleAssignment).where(
                RoleAssignment.tenant_id == ctx.tenant.id, RoleAssignment.user_id == user.id
            )
        ):
            session.delete(row)
        for row in session.scalars(
            select(TeamMember).where(
                TeamMember.user_id == user.id, TeamMember.team_id.in_(tenant_teams)
            )
        ):
            session.delete(row)
        session.delete(membership)
        removed += 1
        lines.append(_say(ctx, "{name} : accès retiré", name=user.name))
    session.flush()
    for item in entry.after.get("updated", []):
        user = session.get(User, uuid.UUID(item["user"]))
        if user is None:
            continue
        if "role_before" in item:
            for row in session.scalars(
                select(RoleAssignment).where(
                    RoleAssignment.tenant_id == ctx.tenant.id,
                    RoleAssignment.user_id == user.id,
                    RoleAssignment.scope == Scope.tenant,
                )
            ):
                session.delete(row)
            session.flush()
            if item["role_before"]:
                session.add(
                    RoleAssignment(
                        tenant_id=ctx.tenant.id,
                        user_id=user.id,
                        scope=Scope.tenant,
                        role=Role(item["role_before"]),
                    )
                )
        if "title_before" in item:
            user.title = item["title_before"]
        if item.get("team"):
            row = session.get(TeamMember, (uuid.UUID(item["team"]), user.id))
            if row is not None:
                session.delete(row)
        restored += 1
        lines.append(_say(ctx, "{name} : rôle, fonction et équipe d'avant rendus", name=user.name))
    session.add(
        ActivityLog(
            tenant_id=ctx.tenant.id,
            action=UNDO_ACTION,
            summary=(
                f"Import de personnes du {since:%d/%m/%Y %H:%M} annulé : {removed} retirée"
                f"{plural(removed)}, {deactivated} désactivée{plural(deactivated)}, "
                f"{restored} rétablie{plural(restored)}"
            ),
            before={"import": str(entry.id)},
            after={},
            author=ctx.user.name,
            user_id=ctx.user.id,
            account_type=ctx.membership.account_type.value,
        )
    )
    return UndoOut(removed=removed, deactivated=deactivated, restored=restored, lines=lines)


# --- Projets (E23) ---

PROJECTS = {
    "name": ("nom", "projet", "nom du projet", "intitule", "name", "project"),
    "portfolio": ("portefeuille", "portfolio"),
    "unit": (
        "direction",
        "service",
        "entite",
        "pole",
        "departement",
        "department",
        "entity",
        "unit",
    ),
    "manager": (
        "chef de projet",
        "cheffe de projet",
        "responsable",
        "pilote",
        "manager",
        "project manager",
        "owner",
    ),  # fmt: skip
    "start": ("debut", "date de debut", "start", "start date"),
    "end": ("fin", "date de fin", "echeance", "end", "end date"),
    "budget": ("budget", "budget prevu", "montant", "budget total", "cout", "planned budget"),
    "committed": ("engage", "budget engage", "committed"),
    "spent": ("consomme", "realise", "depense", "budget consomme", "spent", "actual"),
    "progress": ("avancement", "progression", "progress", "%"),
    "status": ("statut", "etat", "status"),
    "weather": ("meteo", "weather", "sante"),
    "objective": ("objectif", "description", "objet", "objective"),
}

PROJECT_FIELDS = {
    "name": "Projet",
    "portfolio": "Portefeuille",
    "unit": "Direction",
    "manager": "Chef de projet",
    "start": "Début",
    "end": "Fin",
    "budget": "Budget prévu",
    "committed": "Engagé",
    "spent": "Consommé",
    "progress": "Avancement",
    "status": "Statut",
    "weather": "Météo",
    "objective": "Objectif",
}

STATUS = {
    "en preparation": ProjectStatus.draft,
    "brouillon": ProjectStatus.draft,
    "a lancer": ProjectStatus.draft,
    "en cours": ProjectStatus.active,
    "actif": ProjectStatus.active,
    "suspendu": ProjectStatus.suspended,
    "termine": ProjectStatus.done,
    "clos": ProjectStatus.done,
    "arrete": ProjectStatus.stopped,
    "abandonne": ProjectStatus.stopped,
    # Organisation anglaise (rejeu du 18/11)
    "draft": ProjectStatus.draft,
    "in preparation": ProjectStatus.draft,
    "planned": ProjectStatus.draft,
    "in progress": ProjectStatus.active,
    "active": ProjectStatus.active,
    "ongoing": ProjectStatus.active,
    "suspended": ProjectStatus.suspended,
    "on hold": ProjectStatus.suspended,
    "done": ProjectStatus.done,
    "completed": ProjectStatus.done,
    "closed": ProjectStatus.done,
    "stopped": ProjectStatus.stopped,
    "cancelled": ProjectStatus.stopped,
    "canceled": ProjectStatus.stopped,
}

WEATHER = {
    "calme": Weather.calm,
    "vert": Weather.calm,
    "soleil": Weather.calm,
    "houle": Weather.swell,
    "orange": Weather.swell,
    "nuageux": Weather.swell,
    "grosse mer": Weather.rough,
    "rouge": Weather.rough,
    "orage": Weather.rough,
    # Organisation anglaise : l'état de la mer et ses équivalents (rejeu du 18/11)
    "calm": Weather.calm,
    "green": Weather.calm,
    "swell": Weather.swell,
    "amber": Weather.swell,
    "rough": Weather.rough,
    "rough sea": Weather.rough,
    "red": Weather.rough,
}


CURRENCY = re.compile(r"(€|eur|euros?)$", re.IGNORECASE)
GROUPED = re.compile(r"\d{1,3}([.,]\d{3})+")


def _amount(value: str) -> float | None:
    """Montant positif ; « 12 500,00 € », « 1.250.000,00 » et « 1,250,000.50 » se lisent. Lève
    ValueError pour tout le reste (« n/a », négatif, séparateurs incohérents) : un montant n'est
    jamais remplacé par zéro en silence."""
    if not value or not value.strip():
        return None
    text = CURRENCY.sub("", re.sub(r"[\s\u00a0\u202f']", "", value))
    if text.startswith("-"):
        raise ValueError("montant négatif")
    if not re.fullmatch(r"\d[\d.,]*\d|\d", text):
        raise ValueError("pas un nombre")
    marks = [c for c in text if c in ".,"]
    if not marks:
        return float(text)
    last = text.rindex(marks[-1])
    # Le dernier séparateur est décimal s'il diffère des autres, ou s'il est seul et ne suit pas
    # exactement trois chiffres (« 1,5 », « 1.25 ») ; sinon ce sont des milliers (« 12.500 »)
    decimal = (len(set(marks)) == 2) or (len(marks) == 1 and len(text) - last - 1 != 3)
    whole, cents = (text[:last], text[last + 1 :]) if decimal else (text, "")
    if any(c in ".," for c in whole):
        if not GROUPED.fullmatch(whole) or len({c for c in whole if c in ".,"}) > 1:
            raise ValueError("séparateurs incohérents")
        whole = re.sub(r"[.,]", "", whole)
    return float(f"{whole}.{cents}" if cents else whole)


AMOUNTS = (("budget", "Budget prévu"), ("committed", "Engagé"), ("spent", "Consommé"))


def _day(d: date) -> str:
    return d.strftime("%d/%m/%Y")


def _portfolio_for(ctx: Context, row: list, cols: dict[str, int]) -> Portfolio | None | str:
    """Le portefeuille nommé, sinon le plus récent de la direction nommée, sinon le seul où
    la personne peut créer. Renvoie un message si rien ne convient."""
    from app.projects.create import creatable_portfolios

    allowed = creatable_portfolios(ctx)
    if not allowed:
        return _say(ctx, "Vous ne pouvez créer de projet dans aucun portefeuille")
    by_name = {p.name.strip().lower(): p for p in allowed}
    wanted = _text(row, cols.get("portfolio")).lower()
    if wanted:
        return by_name.get(wanted) or _say(
            ctx, "Portefeuille « {name} » inconnu ou non autorisé", name=wanted
        )
    unit = _text(row, cols.get("unit")).lower()
    if unit:
        units = {
            u.id
            for u in ctx.session.scalars(select(OrgUnit).where(OrgUnit.tenant_id == ctx.tenant.id))
            if u.name.strip().lower() == unit
        }
        candidates = [p for p in allowed if p.org_unit_id in units]
        if not candidates:
            return _say(
                ctx, "Direction « {name} » inconnue ou sans portefeuille autorisé", name=unit
            )
        return max(candidates, key=lambda p: (p.fiscal_year or 0, p.name))
    if len(allowed) == 1:
        return allowed[0]
    return _say(ctx, "Indiquez le portefeuille ou la direction")


@router.post("/projects", response_model=BulkOut)
def import_projects(
    ctx: Ctx,
    file: UploadFile = File(...),  # noqa: B008
    apply: bool = Form(False),  # noqa: B008
) -> BulkOut:
    """Portefeuille existant (souvent un tableau Excel) : une ligne par projet. L'essai n'écrit
    rien ; l'import crée les projets en suivi global, sans planning."""
    from app.projects.create import new_project
    from app.schemas import ProjectCreate

    ctx.require_member()
    table = _read(file)
    cols = _columns(table.headers, PROJECTS)
    mapping = _mapping(table.headers, cols, PROJECT_FIELDS, ("name",), lang_of(ctx.user))
    if "name" not in cols:
        raise HTTPException(
            status.HTTP_422_UNPROCESSABLE_CONTENT,
            "Colonne « Projet » attendue sur la première ligne",
        )
    session = ctx.session
    # Doublons cherchés parmi les seuls projets lisibles (audit droits A1) : un projet que la
    # personne ne lit pas n'est jamais confirmé, l'import en crée un autre à côté
    existing = {
        (p.portfolio_id, p.name.strip().lower())
        for p in session.scalars(select(Project).where(Project.tenant_id == ctx.tenant.id))
        if ctx.access(p.id).can_read
    }
    today = ctx.today
    lines: list[LineOut] = []
    created = 0
    for row, number in zip(table.rows, table.row_numbers, strict=False):
        name = _text(row, cols.get("name"))
        if not name:
            continue

        def fail(message: str, name: str = name, number: int = number, **values) -> None:
            text = _say(ctx, message, **values)
            lines.append(LineOut(row=number, name=name, outcome="error", message=text))

        if len(name) < 2:
            fail("Nom trop court")
            continue
        portfolio = _portfolio_for(ctx, row, cols)
        if isinstance(portfolio, str):
            lines.append(LineOut(row=number, name=name, outcome="error", message=portfolio))
            continue
        if (portfolio.id, name.lower()) in existing:
            lines.append(
                LineOut(
                    row=number,
                    name=name,
                    outcome="kept",
                    message=_say(ctx, "Déjà dans ce portefeuille"),
                )
            )
            continue
        found: dict[str, date | None] = {}
        for key, label in (("start", "Date de début"), ("end", "Date de fin")):
            raw = row[cols[key]] if key in cols and cols[key] < len(row) else None
            try:
                found[key] = parse_date(raw)
            except (ValueError, OverflowError):
                fail(
                    "{label} illisible : « {value} » (jj/mm/aaaa attendu)",
                    label=_say(ctx, label),
                    value=_text(row, cols[key]),
                )
                break
        if len(found) < 2:
            continue
        start, end = found["start"], found["end"]
        guessed = []
        if start is None:
            start = today if end is None or end >= today else end
            guessed.append("début")
        if end is None:
            end = date(start.year, 12, 31) if start.month < 12 else date(start.year + 1, 12, 31)
            guessed.append("fin")
        if end < start:
            fail("La fin précède le début")
            continue
        status_text = normalize(_text(row, cols.get("status")))
        weather_text = normalize(_text(row, cols.get("weather")))
        if status_text and status_text not in STATUS:
            fail("Statut inconnu : en préparation, en cours, suspendu, terminé ou arrêté")
            continue
        if weather_text and weather_text not in WEATHER:
            fail("Météo inconnue : calme, houle ou grosse mer")
            continue
        if refusal := import_refusal(ctx, name, STATUS.get(status_text)):  # conformité, 0.5.3
            fail("{refusal}", refusal=refusal)
            continue
        amounts: dict[str, float | None] = {}
        for key, label in AMOUNTS:
            raw_text = _text(row, cols.get(key))
            try:
                amounts[key] = _amount(raw_text)
            except ValueError as error:
                fail(
                    "{label} illisible : « {value} » ({error}), montant positif attendu",
                    label=_say(ctx, label),
                    value=raw_text,
                    error=_say(ctx, str(error)),
                )
                break
        if len(amounts) < len(AMOUNTS):
            continue
        raw_progress = _text(row, cols.get("progress"))
        try:
            progress = parse_progress(raw_progress)
        except (ValueError, OverflowError):
            fail("Avancement illisible : « {value} », un pourcentage attendu", value=raw_progress)
            continue
        if progress is not None and not 0 <= progress <= 100:
            fail("Avancement entre 0 et 100 % attendu, pas « {value} »", value=raw_progress)
            continue
        existing.add((portfolio.id, name.lower()))
        message = portfolio.name
        if guessed:
            absent = (
                _say(ctx, "dates absentes")
                if len(guessed) == 2
                else _say(ctx, "date de " + guessed[0] + " absente")
            )
            message += _say(
                ctx,
                " · {absent} : du {start} au {end}",
                absent=absent,
                start=_day(start),
                end=_day(end),
            )
        lines.append(LineOut(row=number, name=name, outcome="created", message=message))
        if not apply:
            continue
        body = ProjectCreate(
            name=name[:200],
            template_id="import",
            start_date=start,
            end_date=end,
            portfolio_id=portfolio.id,
            manager=_text(row, cols.get("manager"))[:120] or None,
            objective=_text(row, cols.get("objective"))[:2000] or None,
            budget_planned=amounts["budget"],
        )
        project = new_project(ctx, body, Method.waterfall, start, end)
        project.tracking_mode = TrackingMode.global_
        project.status = STATUS.get(status_text, project.status)
        project.weather = WEATHER.get(weather_text, project.weather)
        for key, field in (("committed", "budget_committed"), ("spent", "budget_spent")):
            if amounts[key] is not None:
                setattr(project, field, amounts[key])
        project.progress = progress if progress is not None else project.progress
        created += 1
    if apply and created:
        ctx.log("import", f"Import de projets : {created} créé{plural(created)}")
        session.flush()
    return _summary(lines, apply, mapping)


# --- Modèles à remplir ---


def _csv(rows: list[list[str]], name: str) -> Response:
    return Response(
        "﻿" + csv_text(rows),
        media_type="text/csv; charset=utf-8",
        headers={"Content-Disposition": f'attachment; filename="{name}"'},
    )


# Modèles dans la langue de l'écran (`?lang=en`, 18/11) : un lien n'a pas l'en-tête de langue
EXAMPLES = {
    "people": {
        "fr": (
            [
                ["Nom", "Courriel", "Fonction", "Rôle", "Équipe"],
                [
                    "Camille Martin",
                    "camille.martin@exemple.fr",
                    "Technicienne réseau",
                    "contributeur",
                    "",
                ],
                ["Louis Bernard", "louis.bernard@exemple.fr", "Chef de projet", "responsable", ""],
            ],
            "modele-personnes.csv",
        ),
        "en": (
            [
                ["Name", "Email", "Job title", "Role", "Team"],
                [
                    "Camille Martin",
                    "camille.martin@example.com",
                    "Network technician",
                    "contributor",
                    "",
                ],
                ["Louis Bernard", "louis.bernard@example.com", "Project manager", "manager", ""],
            ],
            "people-template.csv",
        ),
    },
    "projects": {
        "fr": (
            [
                [
                    "Projet",
                    "Direction",
                    "Chef de projet",
                    "Début",
                    "Fin",
                    "Budget prévu",
                    "Engagé",
                    "Consommé",
                    "Avancement",
                    "Statut",
                    "Météo",
                    "Objectif",
                ],
                [
                    "Refonte du site internet",
                    "",
                    "Louis Bernard",
                    "01/02/2027",
                    "30/11/2027",
                    "85000",
                    "20000",
                    "5000",
                    "10",
                    "en cours",
                    "calme",
                    "Un site accessible et à jour",
                ],
            ],
            "modele-projets.csv",
        ),
        "en": (
            [
                [
                    "Project",
                    "Department",
                    "Project manager",
                    "Start",
                    "End",
                    "Planned budget",
                    "Committed",
                    "Spent",
                    "Progress",
                    "Status",
                    "Weather",
                    "Objective",
                ],
                [
                    "Website redesign",
                    "",
                    "Louis Bernard",
                    "2027-02-01",
                    "2027-11-30",
                    "85000",
                    "20000",
                    "5000",
                    "10",
                    "in progress",
                    "calm",
                    "An accessible, up-to-date website",
                ],
            ],
            "projects-template.csv",
        ),
    },
}


def _example(ctx: Context, kind: str, lang: str | None) -> Response:
    wanted = lang if lang in ("fr", "en") else lang_of(ctx.user)
    rows, name = EXAMPLES[kind]["en" if wanted == "en" else "fr"]
    return _csv(rows, name)


@router.get("/people/example.csv")
def people_example(ctx: Ctx, lang: str | None = None) -> Response:
    ctx.require_admin()
    return _example(ctx, "people", lang)


@router.get("/projects/example.csv")
def projects_example(ctx: Ctx, lang: str | None = None) -> Response:
    ctx.require_member()
    return _example(ctx, "projects", lang)


__all__ = ["router", "uuid"]
