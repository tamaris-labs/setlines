"""Orvane, de quoi jouer le parcours PMO du scénario (0.2.1, D3) : un comité de direction
préparé, une décision à rendre par le directeur général, et le retour sur investissement chiffré
de la demande acceptée (« Jumeau numérique des procédés »).

À part, pour qu'une démonstration en place les reçoive au redémarrage ; chaque objet n'est créé
qu'une fois. Les textes sont écrits dans la langue de l'organisation (démo anglaise comprise).
"""

from __future__ import annotations

from datetime import date, timedelta

from sqlalchemy import select
from sqlalchemy.orm import Session

from app.core.holidays import next_working_day
from app.models import (
    ArbitrationRequest,
    ArbitrationStatus,
    Benefit,
    Committee,
    Membership,
    Project,
    Request,
    Tenant,
    User,
)

DIGITAL_TWIN = "Jumeau numérique des procédés"
COMMITTEE = ("Comité de direction", "Executive committee")
COMMITTEE_PROJECTS = (
    "Unité de méthanisation",
    "Déploiement de l'ERP groupe",
    "Refonte du SI logistique",
    "Portail client B2B",
    "Jumeau numérique des procédés",
)
QUESTION = (
    "Renforcer l'équipe de mise en service de l'unité de méthanisation, ou décaler la réception ?",
    "Strengthen the commissioning team of the anaerobic digestion unit, or move the handover?",
)
OPTIONS = (
    [
        {
            "label": "Renforcer de deux techniciens",
            "delay": "aucun",
            "cost": "38 000 €",
            "load": "+24 j/h",
        },
        {
            "label": "Décaler la réception",
            "delay": "+4 semaines",
            "cost": "pénalités possibles",
            "load": None,
        },
    ],
    [
        {"label": "Add two technicians", "delay": "none", "cost": "€38,000", "load": "+24 d"},
        {
            "label": "Move the handover",
            "delay": "+4 weeks",
            "cost": "possible penalties",
            "load": None,
        },
    ],
)
RATIONALE = (
    "La réception est contractuelle : le renfort coûte moins que les pénalités de retard.",
    "The handover is contractual: the extra staff cost less than the late penalties.",
)
ROI = (
    ("Essais physiques évités sur le site pilote", "€/an"),
    ("Physical trials avoided on the pilot site", "€/yr"),
)


def seed_company_showcase(session: Session, tenant: Tenant, en: bool = False) -> int:
    """Comité, décision à rendre et retour sur investissement d'Orvane ; renvoie le nombre
    d'objets créés."""
    from demo.seed_company_en import EN

    i = 1 if en else 0
    t = tenant.id

    def named(name: str) -> Project | None:
        return projects.get(name) or projects.get(EN.get(name, ""))

    members = select(Membership.user_id).where(Membership.tenant_id == t)
    users = {u.name: u for u in session.scalars(select(User).where(User.id.in_(members)))}
    projects = {p.name: p for p in session.scalars(select(Project).where(Project.tenant_id == t))}
    olivier, julien = users.get("Olivier Marchand"), users.get("Julien Faure")
    made = 0
    titles = set(session.scalars(select(Committee.title).where(Committee.tenant_id == t)))
    ids = [str(p.id) for p in map(named, COMMITTEE_PROJECTS) if p is not None]
    if COMMITTEE[i] not in titles and ids:
        session.add(
            Committee(
                tenant_id=t,
                title=COMMITTEE[i],
                held_on=next_working_day(date.today() + timedelta(days=12)),
                location="Siège, salle du comité" if not en else "Head office, board room",
                project_ids=ids,
                author="Olivier Marchand",
                user_id=olivier.id if olivier else None,
            )
        )
        made += 1
    plant = named("Unité de méthanisation")
    asked = session.scalars(
        select(ArbitrationRequest).where(
            ArbitrationRequest.tenant_id == t, ArbitrationRequest.question == QUESTION[i]
        )
    ).first()
    if plant is not None and olivier and julien and asked is None:
        session.add(
            ArbitrationRequest(
                tenant_id=t,
                project_id=plant.id,
                requester_id=julien.id,
                requester_name=julien.name,
                recipient_id=olivier.id,
                recipient_name=olivier.name,
                question=QUESTION[i],
                options=OPTIONS[i],
                recommended=0,
                rationale=RATIONALE[i],
                due_date=date.today() + timedelta(days=4),
                status=ArbitrationStatus.pending,
            )
        )
        made += 1
    request = session.scalar(
        select(Request).where(
            Request.tenant_id == t, Request.title.in_([DIGITAL_TWIN, EN.get(DIGITAL_TWIN, "")])
        )
    )
    if request is not None and (
        session.scalars(select(Benefit).where(Benefit.request_id == request.id)).first() is None
    ):
        label, unit = ROI[i]
        session.add(
            Benefit(
                tenant_id=t,
                request_id=request.id,
                project_id=request.project_id,
                label=label,
                nature="financial",
                unit=unit,
                annual_value=90_000,
                value_years=5,
            )
        )
        made += 1
    session.flush()
    # Scénario « Remplacer par… » (0.5.2) : une demande à la place d'un projet
    from demo.seed_052 import seed_company_052

    seed_company_052(session, tenant, en, olivier)
    # Conformité (0.5.3) : RGPD, ISO 27001, un projet bloqué à la clôture
    from demo.seed_053 import seed_company_053

    seed_company_053(session, tenant, en, olivier)
    # Gouvernance d'entreprise (0.8.2) : instances, comité d'investissement, demande chiffrée
    from demo.seed_082 import seed_company_082

    seed_company_082(session, tenant, en, julien)
    return made
