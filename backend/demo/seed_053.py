"""Démonstrations de la 0.5.3 : fil d'une demande et conformité (plan de la 0.5.3, lot 5).

Commune : entité essentielle NIS 2 ; check-lists AIPD, homologation et NIS 2 (avertir) ; le
« Portail citoyen », lancé, à qui manque son analyse d'impact ; un projet « Mise en conformité
NIS 2 » tiré du modèle, dans le programme NIS2 ; une demande dont le fil mêle statuts et messages.
Entreprise (française et anglaise) : entité importante ; RGPD (avertir au lancement) et ISO 27001
(bloquer à la clôture) ; « Refonte du SI logistique », projet numérique, bloqué à sa clôture.

Chaque partie ne s'ajoute qu'une fois : une démonstration en place la reçoit au redémarrage.
"""

from __future__ import annotations

from datetime import UTC, date, datetime, timedelta

from sqlalchemy import select
from sqlalchemy.orm import Session

from app.collaboration.models import Comment
from app.compliance.models import ComplianceItem, ComplianceTemplate, ProjectCompliance
from app.compliance.standards import BY_KEY
from app.models import Project, ProjectKind, ProjectStatus, ProjectType, Tenant, User
from app.requests.models import Request, RequestStatus

# Points faits sur le Portail citoyen : tout sauf l'analyse d'impact validée par le DPO
PORTAL = "Portail citoyen"
PORTAL_MISSING = "Analyse d'impact réalisée et validée par le DPO"
NIS2_PROJECT = "Mise en conformité NIS 2"
NIS2_PROGRAMME = "Programme NIS2"
THREAD = (
    "Pouvez-vous préciser le nombre d'agents concernés et la date souhaitée ? Le comité du "
    "numérique l'examinera sur cette base.",
    "Une quarantaine d'agents, pour la rentrée de septembre si possible. Je joins le planning "
    "des formations du service.",
)

# Entreprise : (français, anglais)
BLOCKED = ("Refonte du SI logistique", "Logistics IT overhaul")
DIGITAL_TYPE = ("Système d'information", "Information system")
COMPANY_EN = {
    "RGPD": "GDPR",
    "Traitement inscrit au registre": "Processing entered in the register",
    "Base légale identifiée": "Legal basis identified",
    "Contrat, intérêt légitime, consentement, obligation légale…": "Contract, legitimate "
    "interest, consent, legal obligation…",
    "Analyse d'impact réalisée si nécessaire": "Impact assessment carried out if needed",
    "Si le traitement présente un risque élevé.": "If the processing presents a high risk.",
    "Information des personnes prévue": "Information to data subjects planned",
    "Sous-traitants encadrés par contrat": "Processors bound by contract",
    "Article 28 du RGPD.": "Article 28 of the GDPR.",
    "ISO 27001": "ISO 27001",
    "Actifs du projet inventoriés": "Project assets inventoried",
    "Risques de sécurité appréciés": "Security risks assessed",
    "Mesures de l'annexe A retenues": "Annex A controls selected",
    "Déclaration d'applicabilité mise à jour.": "Statement of applicability updated.",
    "Mesures mises en œuvre et vérifiées": "Controls implemented and verified",
    "Risques résiduels acceptés par leur propriétaire": "Residual risks accepted by their owner",
}


def _add_standard(
    session: Session, t, key: str, mode: str, position: int, en: bool = False, scope=None
) -> ComplianceTemplate:
    """Copie d'un modèle standard, comme « Ajouter » en Paramétrage › Conformité."""
    std = BY_KEY[key]
    word = (lambda s: COMPANY_EN.get(s, s) if s else s) if en else (lambda s: s)
    template = ComplianceTemplate(
        tenant_id=t,
        name=word(std.name),
        standard=std.key,
        gate=std.gate,
        mode=mode,
        scope=scope or std.scope,
        position=position,
        items=[
            ComplianceItem(
                tenant_id=t,
                label=word(label),
                help=word(help_),
                required=required,
                needs_document=document,
                position=n,
            )
            for n, (label, help_, required, document) in enumerate(std.points)
        ],
    )
    session.add(template)
    session.flush()
    return template


def _member(session: Session, tenant_id, name: str):
    """La personne de ce nom, membre de cette organisation (une copie d'essai a les siennes)."""
    from app.models import Membership

    return session.scalar(
        select(User)
        .join(Membership, Membership.user_id == User.id)
        .where(Membership.tenant_id == tenant_id, User.name == name)
    )


def _check(session: Session, project: Project, template, author: User | None, skip=()) -> None:
    """Coche les points d'une check-list sur un projet, sauf ceux de `skip` (restés à faire)."""
    when = datetime.now(UTC) - timedelta(days=12)
    for item in template.items:
        session.add(
            ProjectCompliance(
                tenant_id=project.tenant_id,
                project_id=project.id,
                item_id=item.id,
                label=item.label,
                template_name=template.name,
                state="todo" if item.label in skip else "done",
                user_id=author.id if author else None,
                author=author.name if author else None,
                updated_at=when,
            )
        )


def _nis2_project(session: Session, tenant: Tenant, projects: dict[str, Project]) -> None:
    """Un projet tiré du modèle « Mise en conformité NIS 2 », en préparation, dans le programme
    NIS2 ; il démarre après les autres projets du programme, dont l'arbitrage reste le même."""
    from app.core.holidays import work_calendar
    from app.planning.builder import materialize
    from app.planning.templates import BY_ID, generate

    programme = projects.get(NIS2_PROGRAMME)
    if NIS2_PROJECT in projects or programme is None:
        return
    template = BY_ID["nis2"]
    start = max(programme.end_date or date.today(), date.today()) + timedelta(days=14)
    end = start + timedelta(weeks=template.weeks)
    project = Project(
        tenant_id=tenant.id,
        portfolio_id=programme.portfolio_id,
        parent_id=programme.id,
        type_id=programme.type_id,
        kind=ProjectKind.project,
        icon="shield-lock",
        method=template.method,
        status=ProjectStatus.draft,
        name=NIS2_PROJECT,
        manager=programme.manager,
        objective="Mettre la commune en conformité avec NIS 2, lot par lot, d'après le "
        "référentiel de l'ANSSI.",
        start_date=start,
        end_date=end,
    )
    session.add(project)
    session.flush()
    calendar = work_calendar(tenant)
    materialize(project, generate(template, start, end, None, calendar), calendar=calendar)


def _thread(session: Session, tenant: Tenant) -> None:
    """Une demande en arbitrage dont le fil mêle statuts et messages."""
    request = session.scalars(
        select(Request)
        .where(Request.tenant_id == tenant.id, Request.status == RequestStatus.arbitration)
        .order_by(Request.number)
    ).first()
    if request is None or not request.events:
        return
    if session.scalar(
        select(Comment.id).where(Comment.target_type == "request", Comment.target_id == request.id)
    ):
        return
    events = sorted(request.events, key=lambda e: e.created_at)
    instructor = next((e.author for e in events if e.status == RequestStatus.review), None)
    if instructor is None:
        return
    first = events[1].created_at if len(events) > 1 else events[0].created_at
    for k, (who, text) in enumerate(((instructor, THREAD[0]), (request.requester_name, THREAD[1]))):
        user = _member(session, tenant.id, who)
        session.add(
            Comment(
                tenant_id=tenant.id,
                project_id=None,
                target_type="request",
                target_id=request.id,
                user_id=user.id if user else None,
                author=who,
                body=f"<p>{text}</p>",
                mentions=[],
                created_at=first + timedelta(days=1 + k, hours=2),
            )
        )


def seed_commune_053(session: Session, tenant: Tenant, author: User | None) -> None:
    t = tenant.id
    author = _member(session, t, author.name) if author else None
    projects = {p.name: p for p in session.scalars(select(Project).where(Project.tenant_id == t))}
    _thread(session, tenant)
    _nis2_project(session, tenant, projects)
    if session.scalar(select(ComplianceTemplate.id).where(ComplianceTemplate.tenant_id == t)):
        session.flush()
        return
    if tenant.nis2_status == "unknown":
        tenant.nis2_status = "essential"
    for kind in session.scalars(
        select(ProjectType).where(
            ProjectType.tenant_id == t, ProjectType.name.in_(["Application", "Infrastructure"])
        )
    ):
        kind.digital = True
    aipd = _add_standard(session, t, "aipd", "warn", 0)
    homologation = _add_standard(session, t, "homologation", "warn", 1)
    _add_standard(session, t, "nis2", "warn", 2)
    portal = projects.get(PORTAL)
    if portal is not None:
        _check(session, portal, aipd, author, skip={PORTAL_MISSING})
        _check(session, portal, homologation, author)
    session.flush()


def seed_company_053(session: Session, tenant: Tenant, en: bool, author: User | None) -> None:
    t = tenant.id
    author = _member(session, t, author.name) if author else None
    if session.scalar(select(ComplianceTemplate.id).where(ComplianceTemplate.tenant_id == t)):
        return
    i = 1 if en else 0
    if tenant.nis2_status == "unknown":
        tenant.nis2_status = "important"
    _add_standard(session, t, "rgpd", "warn", 0, en)
    iso = _add_standard(session, t, "iso27001", "block", 1, en)
    project = session.scalar(
        select(Project).where(Project.tenant_id == t, Project.name.in_(BLOCKED))
    )
    if project is not None:
        kind = ProjectType(tenant_id=t, name=DIGITAL_TYPE[i], digital=True)
        session.add(kind)
        session.flush()
        project.type_id = kind.id
        # Inventaire et appréciation faits ; les mesures restent : la clôture est refusée
        _check(session, project, iso, author, skip={item.label for item in iso.items[2:]})
    session.flush()
