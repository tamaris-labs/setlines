"""Données personnelles et réversibilité (V1).

- **Export complet d'une organisation** : une archive ZIP avec toutes ses données en JSON, un
  classeur Excel lisible (une feuille par table, noms de projets en clair) et les documents
  déposés. C'est ce qu'une collectivité récupère si elle quitte Setlines.
- **Export des données d'une personne** (droit d'accès et de portabilité) : tout ce qui la
  désigne, par son identifiant ou par son nom, dans son organisation.
- **Effacement d'une personne** : son compte, ses accès et ses notifications disparaissent ; son
  nom est remplacé par « Personne supprimée » partout où il apparaît (fiches, commentaires,
  comptes rendus). Le journal des connexions est conservé tel quel jusqu'à sa purge (un an),
  pour la sécurité de l'organisation.

Les secrets (jetons, clés chiffrées) ne sortent jamais : leurs colonnes sont retirées.
"""

from __future__ import annotations

import io
import json
import re
import unicodedata
import uuid
import zipfile
from datetime import UTC, date, datetime, timedelta
from decimal import Decimal
from enum import Enum
from pathlib import Path
from typing import Annotated, Any

from fastapi import APIRouter, Depends, HTTPException, status
from fastapi.responses import Response
from pydantic import BaseModel, Field
from sqlalchemy import Table, delete, func, select, update
from sqlalchemy.orm import Session

from app.core.auth import Ctx, SystemSession, org_today
from app.core.cells import workbook_bytes
from app.core.config import Settings, get_settings
from app.core.db import Base
from app.core.privacy_register import RETENTION, Retention
from app.core.privacy_trim import trimmed
from app.core.version import VERSION
from app.models import (
    AccountType,
    ActivityLog,
    LoginEvent,
    Membership,
    Role,
    RoleAssignment,
    SavedView,
    Scope,
    Tenant,
    User,
    UserSession,
)
from app.platform.platform import Op

router = APIRouter(prefix="/api")
SettingsDep = Annotated[Settings, Depends(get_settings)]

ERASED = "Personne supprimée"
#: Tables jamais exportées : secrets ou état technique éphémère
#: `tenant_counter` (0.8.4) : derniers numéros des codes lisibles, aucune donnée personnelle
SKIPPED = {
    "login_token",
    "sso_state",
    "document_state",
    "user_session",
    "tenant",
    "oauth_code",
    "tenant_counter",
}
#: Feuilles Excel nommées en clair (les autres gardent le nom de la table)
SHEETS = {
    "project": "Projets",
    "task": "Tâches et jalons",
    "dependency": "Dépendances",
    "risk": "Risques",
    "weather_report": "Météo",
    "budget_line": "Budget",
    "funding": "Financements",
    "credit_carryover": "Reports de crédits",
    "purchase_order": "Commandes",
    "invoice": "Factures",
    "contract": "Marchés",
    "company": "Entreprises",
    "decision": "Décisions",
    "action": "Actions",
    "meeting": "Séances",
    "request": "Demandes",
    "project_score": "Notes des projets",
    "project_compliance": "Conformité des projets",
    "compliance_template": "Check-lists de conformité",
    "compliance_item": "Points de conformité",
    "compliance_template_type": "Types des check-lists",
    "governing_body": "Instances de décision",
    "request_event_moved": "Anciens commentaires repris",
    "benefit": "Bénéfices",
    "membership": "Personnes",
    "comment": "Échanges",
    "attachment": "Documents",
    "portfolio": "Portefeuilles",
    "org_unit": "Directions",
    "team": "Équipes",
    "absence": "Absences",
    "task_assignment": "Affectations",
    "skill": "Compétences",
    "licence": "Licences de la version Pro",
    "person_skill": "Compétences des personnes",
    "timesheet_week": "Semaines de temps",
    "saved_view": "Vues enregistrées",
    "theme": "Thèmes",
    "project_type": "Types de projet",
    "sprint": "Sprints",
    "story": "Récits",
    "api_token": "Jetons d'API",
    "api_usage": "Usages de l'API",
    "oauth_grant": "Applications autorisées",
    "oauth_block": "Applications bloquées",
    "oauth_approval": "Applications approuvées",
    "absence_deputy": "Suppléances",
    "arbitration_on_behalf": "Arbitrages rendus par un suppléant",
    "webhook": "Webhooks",
    "webhook_delivery": "Livraisons des webhooks",
}


def _secret(column: str) -> bool:
    return column.endswith("_enc") or column.endswith("_hash")


def _plain(value: Any) -> Any:
    if isinstance(value, uuid.UUID):
        return str(value)
    if isinstance(value, datetime | date):
        return value.isoformat()
    if isinstance(value, Decimal):
        return float(value)
    if isinstance(value, Enum):
        return value.value
    return value


def _parent_of(table: Table) -> tuple[str, Table] | None:
    """Pour une table sans tenant_id : la colonne qui la rattache à une table d'organisation."""
    for column in table.columns:
        for fk in column.foreign_keys:
            parent = fk.column.table
            if "tenant_id" in parent.c and parent.name != "app_user":
                return column.name, parent
    return None


def tables() -> list[Table]:
    out = []
    for table in Base.metadata.sorted_tables:
        if table.name in SKIPPED or table.name == "app_user":
            continue
        if "tenant_id" in table.c or _parent_of(table) is not None:
            out.append(table)
    return out


def collect(session: Session, tenant_id: uuid.UUID) -> dict[str, list[dict]]:
    """Toutes les lignes de l'organisation, table par table, sans les colonnes secrètes."""
    data: dict[str, list[dict]] = {}
    for table in tables():
        if "tenant_id" in table.c:
            query = select(table).where(table.c.tenant_id == tenant_id)
        else:
            column, parent = _parent_of(table)
            ids = select(parent.c.id).where(parent.c.tenant_id == tenant_id)
            query = select(table).where(table.c[column].in_(ids))
        rows = session.execute(query).mappings().all()
        data[table.name] = [
            {k: _plain(v) for k, v in row.items() if not _secret(k)} for row in rows
        ]
    members = {uuid.UUID(r["user_id"]) for r in data.get("membership", [])}
    data["app_user"] = [
        # Secret du second facteur et empreintes des codes de secours : jamais exportés (lot EK)
        {k: _plain(v) for k, v in row.items() if not _secret(k)}
        for row in session.execute(select(User.__table__).where(User.id.in_(members)))
        .mappings()
        .all()
    ]
    return data


# --- Réversibilité : export complet d'une organisation ---


def _workbook(data: dict[str, list[dict]]) -> bytes:
    from openpyxl import Workbook
    from openpyxl.styles import Font

    projects = {p["id"]: p["name"] for p in data.get("project", [])}
    wb = Workbook()
    summary = wb.active
    summary.title = "Sommaire"
    summary.append(["Feuille", "Table", "Lignes"])
    summary["A1"].font = summary["B1"].font = summary["C1"].font = Font(bold=True)
    used: set[str] = {"Sommaire"}
    order = sorted(data, key=lambda n: (n not in SHEETS, SHEETS.get(n, n)))
    for name in order:
        rows = data[name]
        title = SHEETS.get(name, name)[:31]
        while title in used:
            title = (title[:28] + "_" + str(len(used)))[:31]
        used.add(title)
        summary.append([title, name, len(rows)])
        ws = wb.create_sheet(title)
        columns = list(rows[0]) if rows else []
        with_project = "project_id" in columns
        header = columns + (["projet (nom)"] if with_project else [])
        ws.append(header)
        for cell in ws[1]:
            cell.font = Font(bold=True)
        for row in rows:
            values = [
                json.dumps(v, ensure_ascii=False) if isinstance(v, dict | list) else v
                for v in (row[c] for c in columns)
            ]
            if with_project:
                values.append(projects.get(row["project_id"]))
            ws.append(values)
    return workbook_bytes(wb)


def _readme(tenant: Tenant, data: dict[str, list[dict]]) -> str:
    total = sum(len(v) for v in data.values())
    return (
        f"Export complet de « {tenant.name} » depuis Setlines {VERSION}\n"
        f"Date : {datetime.now().isoformat(timespec='minutes')}\n\n"
        "Contenu :\n"
        "- donnees.json : toutes les données, table par table (identifiants conservés : les\n"
        "  relations se reconstituent par les colonnes *_id) ;\n"
        "- setline.xlsx : les mêmes données, lisibles dans un tableur (une feuille par table) ;\n"
        "- documents/ : les fichiers déposés, rangés par identifiant, avec leur nom d'origine.\n\n"
        f"{total} lignes au total. Les secrets (jetons, clés) ne sont jamais exportés.\n"
        "Format ouvert, réutilisable sans Setlines (réversibilité, cahier des charges section 9).\n"
    )


def export_archive(
    session: Session, settings: Settings, tenant: Tenant, recordings: bool = False
) -> bytes:
    data = collect(session, tenant.id)
    root = Path(settings.storage_dir)
    out = io.BytesIO()
    with zipfile.ZipFile(out, "w", zipfile.ZIP_DEFLATED) as z:
        z.writestr("LISEZMOI.txt", _readme(tenant, data))
        payload = {
            "format": "setline-export",
            "version": 1,
            "setline": VERSION,
            "organisation": {"id": str(tenant.id), "name": tenant.name, "sector": tenant.sector},
            "tables": data,
        }
        z.writestr("donnees.json", json.dumps(payload, ensure_ascii=False, indent=1))
        z.writestr("setline.xlsx", _workbook(data))
        for a in data.get("attachment", []):
            path = root / (a.get("storage_key") or "")
            if a.get("storage_key") and path.is_file() and not a.get("deleted_at"):
                z.write(path, f"documents/{a['id']}/{_safe(a.get('filename') or 'document')}")
        if recordings:
            for r in data.get("recording", []):
                path = root / (r.get("storage_key") or "")
                if r.get("storage_key") and path.is_file():
                    z.write(path, f"enregistrements/{r['id']}{path.suffix}")
    return out.getvalue()


def _safe(name: str) -> str:
    return re.sub(r"[\\/:*?\"<>|\x00-\x1f]", "_", name)[:150] or "document"


def _slug(name: str, fallback: str) -> str:
    """« Commune de Démonstration » → « commune-de-demonstration »."""
    plain = unicodedata.normalize("NFKD", name).encode("ascii", "ignore").decode()
    return re.sub(r"[^a-z0-9]+", "-", plain.lower()).strip("-") or fallback


def _zip_response(content: bytes, name: str) -> Response:
    slug = _slug(name, "organisation")
    filename = f"setlines-{slug}-{org_today().isoformat()}.zip"
    return Response(
        content,
        media_type="application/zip",
        headers={"Content-Disposition": f'attachment; filename="{filename}"'},
    )


@router.get("/admin/export")
def export_organisation(ctx: Ctx, settings: SettingsDep, recordings: bool = False) -> Response:
    """Administration : l'export complet de son organisation (réversibilité)."""
    ctx.require_admin()
    content = export_archive(ctx.session, settings, ctx.tenant, recordings)
    ctx.log("privacy", "Export complet de l'organisation")
    ctx.session.commit()
    return _zip_response(content, ctx.tenant.name)


@router.get("/platform/tenants/{tenant_id}/export")
def export_for_platform(
    tenant_id: uuid.UUID,
    op: Op,
    session: SystemSession,
    settings: SettingsDep,
) -> Response:
    """Opérateur : remettre ses données à une organisation avant de la supprimer. Jamais
    l'auditeur, et toujours inscrit au journal de l'organisation (audit RSSI du 12 novembre)."""
    if op.read_only:
        raise HTTPException(status.HTTP_403_FORBIDDEN, "L'auditeur n'exporte pas les données")
    tenant = session.get(Tenant, tenant_id)
    if tenant is None:
        raise HTTPException(status.HTTP_404_NOT_FOUND, "Organisation introuvable")
    content = export_archive(session, settings, tenant, recordings=True)
    session.add(
        ActivityLog(
            tenant_id=tenant.id,
            action="privacy",
            summary=f"Export complet de l'organisation par l'opérateur de la plateforme "
            f"({op.name})",
            before={},
            after={},
            author=op.name,
        )
    )
    session.commit()  # commit volontaire : la trace de l'export avant de remettre l'archive
    return _zip_response(content, tenant.name)


# --- Données d'une personne ---


def _mentioned_in(value: Any, user_id: str, name: str, email: str) -> bool:
    """La personne apparaît dans une valeur, à toute profondeur (JSON imbriqué compris)."""
    if isinstance(value, str):
        return bool(value) and (
            value == name or value.lower() == email or (len(name) >= 5 and name in value)
        )
    if isinstance(value, dict):
        return value.get("id") == user_id or any(
            _mentioned_in(v, user_id, name, email) for v in value.values()
        )
    if isinstance(value, list):
        return any(_mentioned_in(v, user_id, name, email) for v in value)
    return False


def _about(row: dict, user_id: str, name: str, email: str) -> bool:
    for key, value in row.items():
        if value == user_id and (key.endswith("_id") or key == "created_by"):
            return True
        if _mentioned_in(value, user_id, name, email):
            return True
    return False


def person_data(
    session: Session,
    tenant_id: uuid.UUID,
    user: User,
    personal: bool = False,
    shown: str | None = None,
    since: datetime | None = None,
) -> dict:
    """`personal` : demandé par la personne, qui reçoit aussi ses passkeys (0.7.0, jamais à
    l'administration : noms d'appareils, autres organisations). `shown` : invitation pas encore
    prise (1.0.4), l'administration ne reçoit que le nom saisi, sans la fonction du compte, et
    le même export qu'une personne neuve (`since` : date de l'invitation ; ni l'état ni l'attente
    de l'appartenance, qui diraient qu'elle a un compte ailleurs)."""
    data = collect(session, tenant_id)
    uid, name, email = str(user.id), shown or user.name, user.email.lower()
    found = {
        table: [trimmed(table, r) for r in rows if _about(r, uid, name, email)]
        for table, rows in data.items()
        if table != "app_user"
    }
    if shown:
        found["membership"] = [
            {k: v for k, v in r.items() if k not in ("active", "awaiting_consent")}
            for r in found.get("membership", [])
        ]
    sessions = session.execute(
        select(UserSession.__table__).where(
            UserSession.user_id == user.id, UserSession.tenant_id == tenant_id
        )
    ).mappings()
    found["sessions"] = [{k: _plain(v) for k, v in s.items() if not _secret(k)} for s in sessions]
    events = session.execute(
        select(LoginEvent.__table__).where(
            LoginEvent.user_id == user.id, LoginEvent.tenant_id == tenant_id
        )
    ).mappings()
    found["login_event"] = [{k: _plain(v) for k, v in e.items()} for e in events]
    if personal:
        from app.identity.passkeys import exported

        found["passkeys"] = exported(session, user)
    return {
        "format": "setline-personal-data",
        "version": 2,
        "person": {
            "id": uid,
            "name": shown or user.name,
            "email": user.email,
            "title": None if shown else user.title,
            "created_at": _plain(since if shown and since else user.created_at),
        },
        "data": {k: v for k, v in found.items() if v},
    }


def _person_response(payload: dict, name: str) -> Response:
    slug = _slug(name, "personne")
    return Response(
        json.dumps(payload, ensure_ascii=False, indent=1),
        media_type="application/json",
        headers={
            "Content-Disposition": f'attachment; filename="setlines-donnees-{slug}.json"',
        },
    )


@router.get("/me/export")
def export_me(ctx: Ctx) -> Response:
    """Chacun peut télécharger les données qui le concernent (droit d'accès et de portabilité)."""
    payload = person_data(ctx.session, ctx.tenant.id, ctx.user, personal=True)
    return _person_response(payload, ctx.user.name)


def _member(ctx, membership_id: uuid.UUID) -> Membership:
    ctx.require_admin()
    m = ctx.session.get(Membership, membership_id)
    if m is None or m.tenant_id != ctx.tenant.id:
        raise HTTPException(status.HTTP_404_NOT_FOUND, "Personne introuvable")
    return m


@router.get("/admin/people/{membership_id}/export")
def export_person(membership_id: uuid.UUID, ctx: Ctx) -> Response:
    """Administration : répondre à une demande d'accès d'une personne de l'organisation."""
    m = _member(ctx, membership_id)
    user = ctx.session.get(User, m.user_id)
    # Invitation pas encore prise : le nom saisi, rien du compte (1.0.4)
    shown = m.invited_name if m.invited_at is not None and m.invited_name else None
    ctx.log("privacy", f"Export des données personnelles de {shown or user.name}")
    ctx.session.commit()
    payload = person_data(ctx.session, ctx.tenant.id, user, shown=shown, since=m.invited_at)
    return _person_response(payload, shown or user.name)


class EraseIn(BaseModel):
    #: Le nom de la personne, retapé : l'effacement est définitif
    confirm_name: str = Field(min_length=1)


class EraseOut(BaseModel):
    erased: str
    rows_changed: int


def _replace(value: Any, uid: str, name: str, email: str) -> Any:
    """Remplace le nom (et l'adresse) de la personne, à toute profondeur."""
    if isinstance(value, str):
        if value == name or value.lower() == email:
            return ERASED
        if len(name) >= 5 and name in value:
            return value.replace(f"@{name}", f"@{ERASED}").replace(name, ERASED)
        return value
    if isinstance(value, dict):
        if value.get("id") == uid:  # mention : {"id": …, "name": …}
            value = {**value, "id": None}
        return {k: _replace(v, uid, name, email) for k, v in value.items()}
    if isinstance(value, list):
        return [_replace(v, uid, name, email) for v in value]
    return value


def _key(table: Table, row: dict):
    """Condition sur la clé primaire d'une ligne exportée (identifiants remis en UUID)."""
    from sqlalchemy import Uuid, and_

    parts = []
    for column in table.primary_key.columns:
        value = row[column.name]
        if isinstance(column.type, Uuid) and isinstance(value, str):
            value = uuid.UUID(value)
        parts.append(column == value)
    return and_(*parts)


def erase(session: Session, tenant_id: uuid.UUID, user: User) -> int:
    """Efface une personne de l'organisation et remplace son nom partout. Renvoie les lignes
    modifiées. Le journal des connexions est conservé (sécurité, purgé au bout d'un an)."""
    uid, name, email = str(user.id), user.name, user.email.lower()
    changed = 0
    # Ce qui n'existe que pour elle disparaît
    from app.core.doc_accounts import disconnect_all

    changed += disconnect_all(session, tenant_id, user.id)
    for model in (UserSession, RoleAssignment):
        changed += (
            session.execute(
                delete(model).where(model.user_id == user.id, model.tenant_id == tenant_id)
            ).rowcount
            or 0
        )
    # Ses vues personnelles (0.4.3) : leur nom peut la dire ; une vue partagée reste, signée
    # d'un nom remplacé
    views = session.scalars(
        select(SavedView.id).where(
            SavedView.owner_id == user.id,
            SavedView.tenant_id == tenant_id,
            SavedView.shared.is_(False),
        )
    ).all()
    if views:
        session.execute(delete(SavedView).where(SavedView.id.in_(views)))
        changed += len(views)
    # Le nom saisi par l'administration à l'invitation (1.0.4) s'efface comme celui du compte
    typed = session.scalar(
        select(Membership.invited_name).where(
            Membership.user_id == user.id, Membership.tenant_id == tenant_id
        )
    )

    def scrub(who: str) -> int:
        count = 0
        data = collect(session, tenant_id)
        by_name = {t.name: t for t in tables()}
        for table_name, rows in data.items():
            table = by_name.get(table_name)
            # Le journal des connexions reste tel quel (sécurité), jusqu'à sa purge à un an
            if table is None or table_name in ("membership", "login_event"):
                continue
            user_fks = [
                c
                for c in table.columns
                if any(fk.target_fullname == "app_user.id" for fk in c.foreign_keys)
            ]
            for row in rows:
                if not _about(row, uid, who, email):
                    continue
                if any(row.get(c.name) == uid and not c.nullable for c in user_fks):
                    # Ligne propre à la personne (notification, appartenance à une équipe)
                    session.execute(delete(table).where(_key(table, row)))
                    count += 1
                    continue
                values = {}
                for key, value in row.items():
                    column = table.c.get(key)
                    if column is None or column.primary_key:
                        continue
                    if column in user_fks and value == uid:
                        values[key] = None
                        continue
                    new = _replace(value, uid, who, email)
                    if new != value:
                        values[key] = new
                if values:
                    session.execute(update(table).where(_key(table, row)).values(**values))
                    count += 1
        return count

    # Le nom saisi n'est effacé que s'il ne désigne personne d'autre de l'organisation : un
    # homonyme garderait sinon son nom effacé partout (relecture 1.0.4)
    others = set(
        session.scalars(
            select(User.name)
            .join(Membership, Membership.user_id == User.id)
            .where(Membership.tenant_id == tenant_id, User.id != user.id)
        )
    )
    if typed and any(typed in o or o in typed for o in others if o):
        typed = None
    for who in dict.fromkeys(n for n in (name, typed) if n):
        changed += scrub(who)
    session.execute(
        delete(Membership).where(Membership.user_id == user.id, Membership.tenant_id == tenant_id)
    )
    session.flush()
    others = session.scalar(select(Membership).where(Membership.user_id == user.id))
    if others is None:
        # Plus aucune organisation : le compte lui-même disparaît (le journal garde son nom)
        session.execute(
            update(LoginEvent.__table__).where(LoginEvent.user_id == user.id).values(user_id=None)
        )
        session.execute(delete(User).where(User.id == user.id))
    return changed


def _admins(session, tenant_id) -> set[uuid.UUID]:
    return set(
        session.scalars(
            select(RoleAssignment.user_id).where(
                RoleAssignment.tenant_id == tenant_id,
                RoleAssignment.scope == Scope.tenant,
                RoleAssignment.role == Role.admin,
            )
        )
    )


@router.post("/admin/people/{membership_id}/erase", response_model=EraseOut)
def erase_person(membership_id: uuid.UUID, body: EraseIn, ctx: Ctx) -> EraseOut:
    """Droit à l'effacement : définitif, après export si la personne le demande."""
    m = _member(ctx, membership_id)
    user = ctx.session.get(User, m.user_id)
    if user.id == ctx.user.id:
        raise HTTPException(status.HTTP_409_CONFLICT, "On ne s'efface pas soi-même")
    # Invitation pas encore prise : le nom que l'administration a saisi, jamais celui du compte
    # (1.0.4, aucune réponse ne doit le dire)
    shown = m.invited_name if m.invited_at is not None and m.invited_name else user.name
    if body.confirm_name.strip() != shown:
        raise HTTPException(status.HTTP_422_UNPROCESSABLE_CONTENT, "Le nom ne correspond pas")
    if _admins(ctx.session, ctx.tenant.id) == {user.id}:
        raise HTTPException(status.HTTP_409_CONFLICT, "Dernier administrateur : nommez-en un autre")
    name = shown
    changed = erase(ctx.session, ctx.tenant.id, user)
    ctx.log("privacy", "Effacement des données d'une personne à sa demande")
    ctx.session.commit()
    return EraseOut(erased=name, rows_changed=changed)


# --- Registre : durées de conservation appliquées par Setlines ---


@router.get("/admin/privacy", response_model=list[Retention])
def privacy_register(ctx: Ctx) -> list[Retention]:
    ctx.require_admin()
    return RETENTION


# --- Comptes externes inactifs (0.1.2, #164) ---
#
# Réglage de l'organisation, désactivé par défaut. Une fois activé, la veille du matin relit les
# invités et prestataires : sans connexion depuis `external_warn_days` jours, la personne reçoit
# un courriel qui donne la date d'effacement ; sans connexion `external_erase_days` jours plus
# tard, ses données sont effacées comme par « Effacer » (nom remplacé partout). Une connexion
# entre-temps annule l'avertissement. La démonstration n'est jamais concernée.

EXTERNAL = (AccountType.guest, AccountType.vendor)


class InactiveSettings(BaseModel):
    enabled: bool = False
    #: Jours sans connexion avant l'avertissement (30 jours à 3 ans)
    warn_days: int = Field(default=365, ge=30, le=1095)
    #: Jours entre l'avertissement et l'effacement (7 jours à 1 an)
    erase_days: int = Field(default=30, ge=7, le=365)


def _settings_of(tenant: Tenant) -> InactiveSettings:
    return InactiveSettings(
        enabled=bool(tenant.external_cleanup),
        warn_days=tenant.external_warn_days or 365,
        erase_days=tenant.external_erase_days or 30,
    )


@router.get("/admin/privacy/inactive", response_model=InactiveSettings)
def read_inactive(ctx: Ctx) -> InactiveSettings:
    ctx.require_admin()
    return _settings_of(ctx.tenant)


@router.put("/admin/privacy/inactive", response_model=InactiveSettings)
def write_inactive(body: InactiveSettings, ctx: Ctx) -> InactiveSettings:
    """Effacement des comptes externes inactifs : activer, régler les deux délais."""
    ctx.require_admin()
    if ctx.tenant.is_demo and body.enabled:
        raise HTTPException(
            status.HTTP_409_CONFLICT, "Démonstration : les comptes y sont remis à zéro chaque nuit"
        )
    before = _settings_of(ctx.tenant)
    ctx.tenant.external_cleanup = body.enabled
    ctx.tenant.external_warn_days = body.warn_days
    ctx.tenant.external_erase_days = body.erase_days
    if body != before:
        state = "activé" if body.enabled else "désactivé"
        ctx.log(
            "privacy",
            f"Effacement des comptes externes inactifs {state} : avertissement après "
            f"{body.warn_days} jours sans connexion, effacement {body.erase_days} jours après",
            before=before.model_dump(),
            after=body.model_dump(),
        )
    ctx.session.flush()
    return _settings_of(ctx.tenant)


def _aware(value: datetime) -> datetime:
    return value if value.tzinfo else value.replace(tzinfo=UTC)


def last_activity(session: Session, m: Membership) -> datetime:
    """Dernière connexion connue dans l'organisation ; à défaut, la création de l'accès."""
    seen = session.scalar(
        select(func.max(LoginEvent.created_at)).where(
            LoginEvent.tenant_id == m.tenant_id,
            LoginEvent.user_id == m.user_id,
            LoginEvent.kind == "login",
        )
    )
    used = session.scalar(
        select(func.max(UserSession.last_seen_at)).where(
            UserSession.tenant_id == m.tenant_id, UserSession.user_id == m.user_id
        )
    )
    return max(_aware(v) for v in (m.created_at, seen, used) if v is not None)


def inactive_step(
    last: datetime, warned_at: datetime | None, now: datetime, warn_days: int, erase_days: int
) -> str:
    """Que faire d'un compte externe (pur) : « keep », « reset » (revenu après l'avertissement),
    « warn » ou « erase »."""
    if warned_at is not None and last > warned_at:
        return "reset"
    if warned_at is None:
        return "warn" if now - last >= timedelta(days=warn_days) else "keep"
    return "erase" if now - warned_at >= timedelta(days=erase_days) else "keep"


def purge_inactive_externals(session: Session, settings: Settings, now: datetime) -> dict:
    """Veille quotidienne : avertit puis efface les comptes externes inactifs des organisations
    qui l'ont activé. Renvoie le nombre d'avertissements et d'effacements."""
    from app.core.auth import send_mail

    warned = erased = 0
    tenants = session.scalars(
        select(Tenant).where(Tenant.external_cleanup.is_(True), Tenant.is_demo.is_(False))
    ).all()
    for tenant in tenants:
        admins = _admins(session, tenant.id)
        rows = session.scalars(
            select(Membership).where(
                Membership.tenant_id == tenant.id, Membership.account_type.in_(EXTERNAL)
            )
        ).all()
        for m in rows:
            if m.user_id in admins:
                continue
            step = inactive_step(
                last_activity(session, m),
                _aware(m.inactive_warned_at) if m.inactive_warned_at else None,
                now,
                tenant.external_warn_days or 365,
                tenant.external_erase_days or 30,
            )
            if step == "reset":
                m.inactive_warned_at = None
            elif step == "warn":
                m.inactive_warned_at = now
                when = (now + timedelta(days=tenant.external_erase_days or 30)).date()
                send_mail(
                    settings,
                    m.user.email,
                    f"{tenant.name} : votre accès sera effacé le {when:%d/%m/%Y}",
                    f"Bonjour {m.user.name},\n\n"
                    f"Vous ne vous êtes pas connecté à l'espace de {tenant.name} depuis plus de "
                    f"{tenant.external_warn_days} jours. Sans connexion d'ici le "
                    f"{when:%d/%m/%Y}, votre accès et vos données personnelles y seront "
                    "effacés.\n\n"
                    f"Pour les garder, connectez-vous : {settings.public_url.rstrip('/')}\n",
                )
                warned += 1
            elif step == "erase":
                erase(session, tenant.id, m.user)
                session.add(
                    ActivityLog(
                        tenant_id=tenant.id,
                        project_id=None,
                        action="privacy",
                        summary="Effacement automatique d'un compte externe inactif",
                        before={},
                        after={},
                        author="Veille de Setlines",
                        user_id=None,
                    )
                )
                erased += 1
    session.flush()
    return {"warned": warned, "erased": erased}
