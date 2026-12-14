"""Balayage des routes d'écriture (B-15, rc.26 ; audit rc.24, DP-03).

Trois balayages parcourent toutes les routes d'écriture déclarées (schéma OpenAPI) : une route
ajoutée plus tard est couverte d'office, ou fait échouer `test_every_write_route_is_covered`
tant qu'elle n'a ni balayage, ni test de droits qui la cite, ni exception motivée.

1. Sans session : refus (401), sauf les routes publiques listées.
2. Sur un objet d'un projet que la personne ne lit pas : « introuvable » ou « interdit », sans
   jamais renvoyer le nom du projet.
3. Plateforme et administration : refusées à une personne qui n'en a pas le rôle.
4. Autres routes réservées à un rôle (arbitrage, achats, experts…) : refusées au profil nommé.
"""

from __future__ import annotations

import re
import uuid
from datetime import UTC, datetime, timedelta
from pathlib import Path

import pytest
from rights_routes import PARAM, body_for, call, fill, read_routes, write_routes
from sqlalchemy import select

from app.models import (
    Action,
    ArbitrationRequest,
    Attachment,
    Benefit,
    BudgetLine,
    ChannelHook,
    Comment,
    Company,
    Contract,
    CreditCarryover,
    Decision,
    Dependency,
    Epic,
    Feedback,
    Folder,
    Invoice,
    Meeting,
    MeetingNote,
    MeetingParticipant,
    PokerRound,
    ProgramAuthorisation,
    Project,
    ProjectLocation,
    PurchaseOrder,
    Recording,
    Request,
    RetroItem,
    Risk,
    RoleAssignment,
    Scope,
    ShareLink,
    Sprint,
    Story,
    Subcontract,
    Task,
    TaskKind,
    TrashItem,
    Visibility,
    WorkItem,
)

# --- 1. Sans session ---

#: Routes d'écriture ouvertes sans session, et pourquoi
PUBLIC = {
    (
        "post",
        "/api/auth/login",
    ): "demande d'un lien de connexion (réponse identique, adresse connue ou non)",
    ("post", "/api/auth/logout"): "déconnexion : sans session, rien à fermer",
    ("post", "/api/auth/demo"): "connexion par profil, démonstration seulement (404 sinon)",
    ("post", "/api/auth/verify"): "bouton du lien de connexion : le jeton tient lieu de session",
    ("post", "/api/public/share/{token}/code"): "partage externe : le jeton tient lieu de session",
    ("post", "/api/public/share/{token}/verify"): "partage externe : code reçu par courriel",
    ("post", "/api/public/share/{token}/files"): "partage externe : dépôt autorisé par le jeton",
    ("post", "/api/inbound/mail"): "réponse par courriel : signée par le relais, pas une session",
    ("post", "/api/auth/passkey/options"): "défi de connexion par passkey, anonyme par nature",
    ("post", "/api/auth/passkey"): "connexion par passkey : la signature tient lieu de session",
}


def test_every_write_route_requires_a_session(anonymous):
    opened = []
    for method, path in write_routes():
        if (method, path) in PUBLIC:
            continue
        response = call(anonymous, method, fill(path), body_for(method, path))
        # 404 : routes de la plateforme, qui taisent leur existence hors de son organisation
        if response.status_code not in (401, 403, 404):
            opened.append(f"{method.upper()} {path} → {response.status_code}")
    assert not opened, opened


def test_public_routes_are_still_declared():
    """La liste des exceptions ne garde pas une route disparue."""
    assert set(PUBLIC) <= set(write_routes())


# --- 2. Objet d'un projet illisible ---

#: Paramètre de chemin → (modèle, colonne qui mène au projet, modèle intermédiaire éventuel)
OBJECTS = {
    "project_id": (Project, "id", None),
    "task_id": (Task, "project_id", None),
    "milestone_id": (Task, "project_id", None),
    "dependency_id": (Dependency, "project_id", None),
    "sprint_id": (Sprint, "project_id", None),
    "story_id": (Story, "project_id", None),
    "epic_id": (Epic, "project_id", None),
    "round_id": (PokerRound, "project_id", None),
    "meeting_id": (Meeting, "project_id", None),
    "decision_id": (Decision, "project_id", None),
    "attachment_id": (Attachment, "project_id", None),
    "folder_id": (Folder, "project_id", None),
    "order_id": (PurchaseOrder, "project_id", None),
    "risk_id": (Risk, "project_id", None),
    "benefit_id": (Benefit, "project_id", None),
    "line_id": (BudgetLine, "project_id", None),
    "carryover_id": (CreditCarryover, "authorisation_id", ProgramAuthorisation),
    "action_id": (Action, "project_id", None),
    "hook_id": (ChannelHook, "project_id", None),
    "comment_id": (Comment, "project_id", None),
    "invoice_id": (Invoice, "order_id", PurchaseOrder),
    "subcontract_id": (Subcontract, "order_id", PurchaseOrder),
    "recording_id": (Recording, "meeting_id", Meeting),
    "note_id": (MeetingNote, "meeting_id", Meeting),
    "participant_id": (MeetingParticipant, "meeting_id", Meeting),
    "trash_id": (TrashItem, "project_id", None),
    "share_id": (ShareLink, "project_id", None),
    "assignment_id": (RoleAssignment, "scope_id", None),
}
#: Même nom de paramètre, objets différents selon la route
BY_PREFIX = {
    ("/api/retro/", "item_id"): (RetroItem, "sprint_id", Sprint),
    ("/api/work-items/", "item_id"): (WorkItem, "project_id", None),
    ("/api/arbitrations/", "request_id"): (ArbitrationRequest, "project_id", None),
    # Entreprise de l'organisation, atteinte par le projet : refusée par lui d'abord
    ("/api/projects/", "company_id"): (Company, None, None),
}

#: Pilote des services techniques : ne lit ni le projet confidentiel ni « Portail citoyen »
OUTSIDER = "Marc Lefèvre"


def _readable(client) -> set[str]:
    out, stack = set(), list(client.get("/api/projects").json())
    while stack:
        p = stack.pop()
        stack += p["children"]
        if not p["masked"]:
            out.add(p["id"])
    return out


def _owner(session, spec, object_id):
    """(projet, objet intermédiaire) d'un objet."""
    model, column, parent = spec
    obj = session.get(model, object_id)
    if column is None:
        return None, None
    if parent is None:
        return (obj.id if model is Project else getattr(obj, column)), None
    via = session.get(parent, getattr(obj, column))
    return via.project_id, via.id


def _pick(session, spec, readable: set[uuid.UUID], secret: uuid.UUID):
    """Un objet d'un projet illisible ; à défaut, un objet existant rattaché au projet
    confidentiel le temps du test (la démonstration n'a pas de tout dans chaque projet)."""
    model, column, parent = spec
    if model is Project:
        return secret
    query = select(model)
    if model is Task:
        kind = TaskKind.milestone if spec is OBJECTS["milestone_id"] else TaskKind.task
        query = query.where(Task.kind == kind)
    if model is RoleAssignment:
        query = query.where(RoleAssignment.scope == Scope.project)
    if column is None:
        return session.scalar(query.limit(1).with_only_columns(model.id))
    candidates = list(session.scalars(query))
    for obj in candidates:
        project, _ = _owner(session, spec, obj.id)
        if project is not None and project not in readable:
            return obj.id
    if not candidates:
        return None
    obj = candidates[0]
    if parent is None:
        setattr(obj, column, secret)
    else:
        session.get(parent, getattr(obj, column)).project_id = secret
    session.flush()
    return obj.id


def _spec(path: str, param: str):
    for (prefix, name), spec in BY_PREFIX.items():
        if name == param and path.startswith(prefix):
            return spec
    return OBJECTS.get(param)


def _add_missing(session, secret: uuid.UUID) -> None:
    """Objets que la démonstration n'a dans aucun projet : créés dans le projet confidentiel."""
    tenant = session.get(Project, secret).tenant_id
    meeting = session.scalar(select(Meeting).limit(1))
    story = session.scalar(select(Story).limit(1))
    folder = session.scalar(select(Folder).limit(1))
    order = session.scalar(select(PurchaseOrder).limit(1))
    common = {"tenant_id": tenant}
    session.add_all(
        [
            Attachment(
                **common,
                project_id=secret,
                target_type="project",
                target_id=secret,
                filename="note.pdf",
                content_type="application/pdf",
                size=1,
                sha256="0" * 64,
                storage_key="balayage",
                author="Balayage",
            ),
            PokerRound(**common, project_id=story.project_id, story_id=story.id),
            ChannelHook(
                **common,
                project_id=secret,
                kind="teams",
                name="Canal",
                url_enc="x",
                created_by="Balayage",
            ),
            Subcontract(
                **common,
                order_id=order.id,
                name="Sous-traitant",
                scope="Lot",
                amount=1,
                created_by="Balayage",
            ),
            Recording(
                **common,
                meeting_id=meeting.id,
                storage_key="balayage",
                filename="a.webm",
                mime="audio/webm",
                size=1,
            ),
            TrashItem(
                **common,
                project_id=secret,
                kind="task",
                label="Tâche supprimée",
                payload={},
                deleted_by="Balayage",
            ),
            ShareLink(
                **common,
                project_id=folder.project_id,
                folder_id=folder.id,
                email="personne@exemple.fr",
                name="Externe",
                token_hash=uuid.uuid4().hex,
                expires_at=datetime.now(UTC) + timedelta(days=7),
                created_by="Balayage",
            ),
        ]
    )
    session.flush()


@pytest.fixture()
def hidden(db, as_user, secret_project):
    """Pour chaque route d'écriture dont tous les paramètres désignent un objet de projet : un
    objet d'un projet que OUTSIDER ne lit pas. Les routes sans tel objet (aucun dans la
    démonstration) restent à couvrir par un test de droits."""
    person = as_user(OUTSIDER)
    readable = {uuid.UUID(i) for i in _readable(person)}
    secret = uuid.UUID(secret_project)
    assert secret not in readable
    routes = {}
    with db() as session:
        _add_missing(session, secret)
        for method, path in [*write_routes(), *read_routes()]:
            params = PARAM.findall(path)
            specs = {p: _spec(path, p) for p in params}
            if not params or None in specs.values():
                continue
            # L'objet le plus précis d'abord ; ses parents (séance, projet) en découlent
            values = {}
            for param in reversed(params):
                spec = specs[param]
                if param in values:
                    continue
                found = _pick(session, spec, readable, secret)
                if found is None:
                    break
                values[param] = str(found)
                project, via = _owner(session, spec, found)
                for other, other_spec in specs.items():
                    if other == param or other in values:
                        continue
                    if other_spec[0] is Project and project is not None:
                        values[other] = str(project)
                    elif via is not None and other_spec[0] is spec[2]:
                        values[other] = str(via)
            if len(values) == len(params):
                routes[(method, path)] = values
        session.commit()
        hidden_names = [p.name for p in session.scalars(select(Project)) if p.id not in readable]
    return person, routes, hidden_names


@pytest.fixture()
def secret_project(db):
    with db() as session:
        return str(
            session.scalar(select(Project.id).where(Project.visibility == Visibility.confidential))
        )


def test_writes_on_an_unreadable_project_are_refused(hidden):
    """Écritures, et lectures d'un objet désigné dans le chemin (version d'un fichier, mesures
    d'un sprint, audio d'une séance…) : la personne qui ne lit pas le projet n'obtient rien."""
    person, routes, hidden_names = hidden
    assert sum(m != "get" for m, _ in routes) > 100  # le balayage voit les écritures
    assert sum(m == "get" for m, _ in routes) > 40  # et les lectures d'objets
    leaks = []
    for (method, path), values in routes.items():
        response = call(person, method, fill(path, values), body_for(method, path))
        # 422 en lecture : paramètre de requête obligatoire manquant, refusé avant toute lecture
        allowed = (403, 404, 422) if method == "get" else (403, 404)
        if response.status_code not in allowed:
            leaks.append(f"{method.upper()} {path} → {response.status_code}")
        if any(name in response.text for name in hidden_names):
            leaks.append(f"{method.upper()} {path} : nom d'un projet illisible dans la réponse")
    assert not leaks, leaks


# --- 3. Plateforme et administration ---

#: Responsable de projet, ni administratrice de l'organisation ni opératrice de la plateforme
NOT_ADMIN = "Julie Bernard"
RESERVED = ("/api/platform/", "/api/admin/", "/api/management/")


def reserved_routes():
    return [(m, p) for m, p in write_routes() if p.startswith(RESERVED)]


def test_platform_and_admin_writes_are_refused(as_user):
    """Écritures de la plateforme et de l'administration, et lectures de la plateforme (export
    d'une organisation, quotas, journaux…)."""
    julie = as_user(NOT_ADMIN)
    opened = []
    platform_reads = [(m, p) for m, p in read_routes() if p.startswith("/api/platform/")]
    for method, path in [*reserved_routes(), *platform_reads]:
        response = call(julie, method, fill(path), body_for(method, path))
        if response.status_code not in (401, 403, 404):
            opened.append(f"{method.upper()} {path} → {response.status_code}")
    assert len(reserved_routes()) > 30
    assert not opened, opened


# --- 4. Routes réservées à un rôle, hors objet de projet ---

NADIA, KARIM = "Nadia Haddad", "Karim Benali"  # lectrice ; prestataire
EXPERTS = (NADIA, "experts : administration")
PURCHASES = (NADIA, "achats : pilotes et administration")
REQUESTS = (KARIM, "demandes : pas un prestataire")

#: Route → personne qui doit être refusée (403), et la règle
ROLE_REFUSED = {
    ("post", "/api/peak/simulate"): (NADIA, "arbitrage : pilotes et direction"),
    ("post", "/api/peak/validate"): (NADIA, "arbitrage : pilotes et direction"),
    ("put", "/api/requests/criteria"): (NADIA, "grille des demandes : administration"),
    ("put", "/api/requests/{request_id}/scores"): REQUESTS,
    ("post", "/api/requests/{request_id}/comments"): REQUESTS,
    ("post", "/api/requests/{request_id}/status"): REQUESTS,
    ("post", "/api/requests/{request_id}/project"): REQUESTS,
    ("post", "/api/exports"): (KARIM, "exports du portefeuille : pas un prestataire"),
    ("patch", "/api/sites/{site_id}"): (NADIA, "sites : responsables et administration"),
    ("delete", "/api/sites/{site_id}"): (NADIA, "sites : responsables et administration"),
    ("post", "/api/notifications/digest"): (NADIA, "résumé envoyé : administration"),
    ("post", "/api/ai/setup"): (NADIA, "assistant : paramétrage par l'administration"),
    ("post", "/api/ai/extract-project"): (KARIM, "création d'un projet : pas un prestataire"),
    ("put", "/api/ai/experts/{ref}"): EXPERTS,
    ("delete", "/api/ai/experts/{ref}"): EXPERTS,
    ("post", "/api/ai/experts/{ref}/documents"): EXPERTS,
    ("delete", "/api/ai/experts/{ref}/documents/{document_id}"): EXPERTS,
    ("post", "/api/ai/experts/import"): EXPERTS,
    ("post", "/api/suppliers"): PURCHASES,
    ("patch", "/api/suppliers/{company_id}"): PURCHASES,
    ("post", "/api/contracts/{contract_id}/amendments"): PURCHASES,
    ("patch", "/api/feedback/{feedback_id}"): (NADIA, "retours : administration"),
    ("post", "/api/feedback/{feedback_id}/github"): (NADIA, "retours : administration"),
}

#: Paramètre → modèle dont un objet réel remplit le chemin : la règle ne se juge pas sur un
#: identifiant inventé, qui répondrait « introuvable » avant tout contrôle de rôle
REAL = {
    "request_id": Request,
    "site_id": ProjectLocation,
    "company_id": Company,
    "contract_id": Contract,
    "feedback_id": Feedback,
}


@pytest.mark.parametrize("route", sorted(ROLE_REFUSED), ids=lambda r: f"{r[0]} {r[1]}")
def test_role_reserved_writes_are_refused(db, as_user, route):
    method, path = route
    profile, _ = ROLE_REFUSED[route]
    values = {}
    with db() as session:
        for param in PARAM.findall(path):
            if param in REAL:
                found = session.scalar(select(REAL[param].id).limit(1))
                if found is not None:
                    values[param] = str(found)
    response = call(as_user(profile), method, fill(path, values), body_for(method, path))
    assert response.status_code == 403, f"{profile} : {response.status_code} {response.text}"


# --- Couverture : chaque route d'écriture a son test de droits ---

TESTS = Path(__file__).parent
#: Fichiers des tests de droits par profil (règle « Droits »)
RIGHTS_FILES = sorted(TESTS.glob("test_rights*.py"))

#: Routes d'écriture sans balayage ni citation dans tests/test_rights*.py : le fichier de test
#: qui en vérifie les droits (et doit la citer), ou None pour une route qui n'agit que sur la
#: personne connectée ; puis pourquoi
EXCEPTIONS: dict[tuple[str, str], tuple[str | None, str]] = {
    ("post", "/api/notifications/read"): (None, "ses propres notifications"),
    ("put", "/api/notifications/preferences"): (None, "ses propres préférences"),
    ("post", "/api/me/second-factor/confirm"): ("test_second_factor.py", "son second facteur"),
    ("post", "/api/ai/render/docx"): (None, "met en forme le texte reçu, ne lit rien en base"),
    ("post", "/api/ai/ask"): (
        "test_assistants.py",
        "l'assistant agit avec les droits de la personne : outils testés par profil",
    ),
    ("post", "/api/feedback"): ("test_feedback.py", "toute personne connectée peut signaler"),
    ("post", "/api/import/preview"): ("test_import.py", "aperçu d'un fichier, rien n'est écrit"),
}


#: Routes de la version Pro, absentes quand le socle tourne seul (pas jugées périmées alors)
PRO_EXCEPTIONS: dict[tuple[str, str], tuple[str | None, str]] = (
    {
        (method, base + tail): (
            "pro/test_scim.py",
            "jeton d'annuaire, pas une personne : licence, organisation et révocation testées",
        )
        for base in ("/api/scim/v2/Users", "/api/scim/v2/Groups")
        for method, tail in (
            ("post", ""),
            ("put", "/{resource_id}"),
            ("patch", "/{resource_id}"),
            ("delete", "/{resource_id}"),
        )
    }
    | {
        (method, "/api/scheduled-reports" + tail): (
            "pro/test_scheduled_reports.py",
            "administration ou gestion du portefeuille seules, licence et destinataires testés",
        )
        for method, tail in (
            ("post", ""),
            ("patch", "/{report_id}"),
            ("delete", "/{report_id}"),
            ("post", "/{report_id}/try"),
        )
    }
    | {
        (method, path): (
            "pro/test_groups.py",
            "plateforme, membre, tête : par profil et par organisation, consentement et retrait",
        )
        for method, path in (
            ("post", "/api/platform/groups"),
            ("post", "/api/platform/groups/{group_id}/members"),
            ("delete", "/api/platform/groups/{group_id}/members/{tenant_id}"),
            ("delete", "/api/platform/groups/{group_id}"),
            ("put", "/api/groups/memberships/{membership_id}"),
        )
    }
    | {
        (
            "put",
            "/api/projects/{project_id}/scale/increments/{increment_id}/capacity",
        ): (
            "pro/test_capacity_split.py",
            "responsable du programme seul, lecteur refusé, sans licence introuvable",
        )
    }
)


def _cited(path: str, text: str) -> bool:
    pattern = re.escape(PARAM.sub("§", path)).replace("§", r"[^/\"'\s?]+")
    return re.search(pattern + r"(?![\w-])", text) is not None


def _rights_text(exclude_self: bool = False) -> str:
    files = [f for f in RIGHTS_FILES if not (exclude_self and f.name == Path(__file__).name)]
    return "\n".join(f.read_text(encoding="utf-8") for f in files)


def test_every_write_route_is_covered(hidden):
    _, swept, _ = hidden
    text = _rights_text()
    covered = set(PUBLIC) | set(swept) | set(reserved_routes()) | set(ROLE_REFUSED)
    covered |= set(EXCEPTIONS) | set(PRO_EXCEPTIONS)
    orphans = [
        f"{m.upper()} {p}"
        for m, p in write_routes()
        if (m, p) not in covered and not _cited(p, text)
    ]
    assert not orphans, (
        f"{len(orphans)} route(s) d'écriture sans test de droits : ajoutez-en un dans "
        f"tests/test_rights*.py, ou une exception motivée dans EXCEPTIONS : {orphans}"
    )


def test_exceptions_are_still_needed(hidden):
    """Une exception devenue inutile (route disparue, ou désormais testée) est retirée ; celle
    qui renvoie à un fichier de test est bien citée par lui."""
    _, swept, _ = hidden
    text = _rights_text(exclude_self=True)
    routes = set(write_routes())
    stale = [k for k in EXCEPTIONS if k not in routes or k in swept or _cited(k[1], text)]
    stale += [k for k in ROLE_REFUSED if k not in routes]
    stale += [k for k in PRO_EXCEPTIONS if k in routes and (k in swept or _cited(k[1], text))]
    unproven = [
        k
        for k, (name, _) in {
            **EXCEPTIONS,
            **{k: v for k, v in PRO_EXCEPTIONS.items() if k in routes},
        }.items()
        if name and not _cited(k[1], (TESTS / name).read_text(encoding="utf-8"))
    ]
    assert not stale and not unproven, (stale, unproven)


def test_amendment_removal_is_reserved_to_purchasing(db, client, as_user):
    """Retirer un avenant : pilotes et administration seulement ; la lectrice est refusée et
    l'avenant reste en place."""
    from app.models import ContractAmendment

    with db() as session:
        contract = session.scalar(select(Contract.id).limit(1))
    added = client.post(
        f"/api/contracts/{contract}/amendments",
        json={"kind": "amendment", "signed_on": "2027-03-01", "amount_delta": 1000},
    )
    assert added.status_code == 201, added.text
    with db() as session:
        amendment = session.scalar(
            select(ContractAmendment.id).where(ContractAmendment.contract_id == contract)
        )
    refused = as_user(NADIA).delete(f"/api/amendments/{amendment}")
    assert refused.status_code == 403
    with db() as session:
        assert session.get(ContractAmendment, amendment) is not None
