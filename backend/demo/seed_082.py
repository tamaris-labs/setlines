"""Démonstration de la 0.8.2 : gouvernance d'entreprise d'Orvane (plan de la 0.8.2, lot 2d).

Les deux instances proposées au privé (comité de direction, comité d'investissement), l'option
des instances ouverte, le comité de direction existant rattaché à la sienne, une séance du comité
d'investissement et une demande d'investissement qui l'attend : 450 000 € pour le portail client
B2B, options engager, différer, refuser.

Chaque partie ne s'ajoute qu'une fois : une démonstration en place la reçoit au redémarrage.
"""

from __future__ import annotations

from datetime import date, timedelta

from sqlalchemy import select
from sqlalchemy.orm import Session

from app.arbitrage.investment import INVESTMENT_OPTIONS
from app.core.holidays import next_working_day
from app.models import (
    ArbitrationRequest,
    ArbitrationStatus,
    Committee,
    GoverningBody,
    Project,
    Tenant,
    User,
)

# (français, anglais)
BOARD = ("Comité de direction", "Executive committee")
INVESTMENT = ("Comité d'investissement", "Investment committee")
SESSION = ("Comité d'investissement du trimestre", "Quarterly investment committee")
PORTAL = ("Portail client B2B", "B2B customer portal")
# Le montant n'est que dans `amount`, retiré selon le rôle : jamais dans le texte de la question,
# que lit quiconque lit le projet (vérification des profils de la 0.8.2)
QUESTION = (
    "Engager la seconde tranche du portail client B2B (commandes en ligne et suivi des "
    "livraisons) ?",
    "Commit the second phase of the B2B customer portal (online orders and delivery tracking)?",
)
RATIONALE = (
    "Les commandes en ligne réduisent les saisies du service client : retour estimé en trois ans.",
    "Online orders cut the customer service's data entry: payback estimated at three years.",
)


def seed_company_082(session: Session, tenant: Tenant, en: bool, requester: User | None) -> None:
    i = 1 if en else 0
    t = tenant.id
    tenant.bodies_enabled = True
    known = session.scalars(select(GoverningBody).where(GoverningBody.tenant_id == t))
    bodies = {b.name: b for b in known}
    for position, names in enumerate((BOARD, INVESTMENT)):
        if names[i] not in bodies:
            body = GoverningBody(tenant_id=t, name=names[i], active=True, position=position)
            session.add(body)
            bodies[names[i]] = body
    session.flush()
    board, investment = bodies[BOARD[i]], bodies[INVESTMENT[i]]
    for committee in session.scalars(
        select(Committee).where(Committee.tenant_id == t, Committee.title == BOARD[i])
    ):
        committee.body_id = committee.body_id or board.id
    portal = session.scalar(
        # Nom français ou anglais : la démo anglaise traduit ses projets après la vitrine
        select(Project).where(Project.tenant_id == t, Project.name.in_(PORTAL))
    )
    if portal is None:
        return
    if (
        session.scalar(
            select(Committee.id).where(Committee.tenant_id == t, Committee.title == SESSION[i])
        )
        is None
    ):
        session.add(
            Committee(
                tenant_id=t,
                title=SESSION[i],
                held_on=next_working_day(date.today() + timedelta(days=19)),
                location="Siège, salle du comité" if not en else "Head office, board room",
                project_ids=[str(portal.id)],
                author=requester.name if requester else None,
                user_id=requester.id if requester else None,
                body_id=investment.id,
            )
        )
    asked = session.scalar(
        select(ArbitrationRequest.id).where(
            ArbitrationRequest.tenant_id == t, ArbitrationRequest.question == QUESTION[i]
        )
    )
    if asked is None and requester is not None:
        session.add(
            ArbitrationRequest(
                tenant_id=t,
                project_id=portal.id,
                requester_id=requester.id,
                requester_name=requester.name,
                recipient_id=None,
                recipient_name=investment.name,
                body_id=investment.id,
                kind="investment",
                amount=450_000,
                question=QUESTION[i],
                # Libellés fixes du serveur, traduits à l'affichage (démo anglaise comprise)
                options=[{"label": label} for label in INVESTMENT_OPTIONS],
                recommended=0,
                rationale=RATIONALE[i],
                due_date=next_working_day(date.today() + timedelta(days=19)),
                status=ArbitrationStatus.pending,
            )
        )
    session.flush()
    # Photos du portefeuille : la revue de fin de cycle du Plan pluriannuel compare au début du
    # cycle (vérification des profils de la 0.8.2 : sans photo, le bouton n'apparaissait pas)
    from app.models import ProjectSnapshot
    from demo.seed import seed_snapshots

    if session.scalar(select(ProjectSnapshot.id).where(ProjectSnapshot.tenant_id == t)) is None:
        seed_snapshots(session, tenant)
