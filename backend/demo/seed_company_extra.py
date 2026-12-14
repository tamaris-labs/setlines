"""Compléments de la démonstration « entreprise » (audit rc.24, B-05, constat S-08).

La graine de base (`seed_company.py`) pose l'organisation, ses projets, leurs tâches, le chiffre
d'affaires, la marge et les temps. Ce module ajoute ce que la carte de connexion promet et que les
écrans montrent : objectifs, risques, météos récentes, lignes de budget (CAPEX et OPEX),
fournisseurs, marchés et commandes, demandes (déposées, instruites, décidées), séances, projets
placés au plan pluriannuel, plan de référence et bénéfices attendus. Aucun projet n'est ajouté ;
tout est relatif à la date du jour. Le jeu anglais passe par le même chemin (textes traduits
ensuite par `seed_company_en.translate_tenant`).
"""

from __future__ import annotations

from datetime import UTC, date, datetime, timedelta

from sqlalchemy import select
from sqlalchemy.orm import Session

from app.core.holidays import next_working_day
from app.models import (
    Action,
    BudgetLine,
    BudgetSection,
    Company,
    CompanyKind,
    Contract,
    Decision,
    Invoice,
    Meeting,
    MeetingKind,
    MeetingNote,
    MeetingParticipant,
    MeetingStatus,
    OrgUnit,
    PlanTier,
    Portfolio,
    Project,
    ProjectTheme,
    ProjectType,
    PurchaseOrder,
    Request,
    RequestCriterion,
    RequestEvent,
    RequestScore,
    RequestStatus,
    Risk,
    RiskCategory,
    RiskSeverity,
    RiskState,
    RiskStrategy,
    Team,
    Tenant,
    Theme,
    Urgency,
    User,
    Weather,
    WeatherReport,
)
from app.risks.risk_matrix import criticality, severity_of

# Objectif de chaque projet (la qualité des données demande « à quoi sert ce projet ? »)
OBJECTIVES = {
    "Unité de méthanisation": "Livrer à Hydris Énergie une unité de méthanisation clé en main, "
    "conforme au contrat de performance, et tenir la marge de l'affaire.",
    "Audit énergétique d'un site industriel": "Identifier les gisements d'économie d'énergie de "
    "la laiterie et chiffrer trois scénarios de réduction.",
    "Refonte du SI logistique": "Remplacer le système de gestion des transports de Valmont par "
    "une solution unique, sans interruption des tournées.",
    "Portail client B2B": "Donner aux clients de Céleste Distribution un espace de commande et de "
    "suivi en ligne, pour réduire les appels au service client.",
    "Jumeau numérique des procédés": "Valider sur un site pilote un jumeau numérique des procédés "
    "et décider de son industrialisation.",
    "Offre de maintenance prédictive": "Lancer une offre de maintenance prédictive vendue en "
    "abonnement aux clients industriels du groupe.",
    "Déploiement de l'ERP groupe": "Unifier la finance et les achats des deux filiales sur un "
    "seul ERP et supprimer les ressaisies.",
    "Certification ISO 9001 des filiales": "Obtenir la certification ISO 9001 des deux filiales "
    "pour répondre aux exigences des grands donneurs d'ordre.",
}

# Place au plan pluriannuel : projet phare (visible des clients) ou structurant (interne)
PLAN_TIERS = {
    "Unité de méthanisation": PlanTier.flagship,
    "Refonte du SI logistique": PlanTier.flagship,
    "Jumeau numérique des procédés": PlanTier.flagship,
    "Offre de maintenance prédictive": PlanTier.flagship,
    "Déploiement de l'ERP groupe": PlanTier.structural,
    "Certification ISO 9001 des filiales": PlanTier.structural,
}
PLAN_MILESTONES = [
    (120, "Revue de direction du plan stratégique"),
    (300, "Décision d'industrialisation du jumeau numérique"),
]

# Capacité mensuelle (j/h) des équipes, pour le plan de référence et l'arbitrage
CAPACITY = {
    "Ingénierie procédés": 60,
    "Bureau d'études": 40,
    "Conseil numérique": 50,
    "Développement": 70,
}

# Risques : projet, libellé, action, catégorie, probabilité, impact, stratégie, état,
# (probabilité, impact) résiduels ou None, porteur, échéance (jours)
RISKS = [
    (
        "Unité de méthanisation",
        "Retard de livraison du digesteur par le fabricant",
        "Pénalités de retard au contrat et point hebdomadaire avec l'usine",
        RiskCategory.vendor,
        3,
        3,
        RiskStrategy.reduce,
        RiskState.treating,
        (2, 3),
        "Julien Faure",
        20,
    ),
    (
        "Unité de méthanisation",
        "Dépassement du budget des études d'exécution",
        "Gel du périmètre technique avant la fin de l'été",
        RiskCategory.budget,
        2,
        3,
        RiskStrategy.reduce,
        RiskState.identified,
        None,
        "Leïla Mansouri",
        35,
    ),
    (
        "Audit énergétique d'un site industriel",
        "Données de mesure incomplètes sur une ligne de production",
        "Campagne de mesures complémentaire de trois jours",
        RiskCategory.technical,
        2,
        2,
        RiskStrategy.reduce,
        RiskState.controlled,
        None,
        "Julien Faure",
        10,
    ),
    (
        "Refonte du SI logistique",
        "Perte de données lors de la reprise de l'historique des tournées",
        "Reprise à blanc deux fois avant la bascule, avec contrôle par le client",
        RiskCategory.technical,
        3,
        4,
        RiskStrategy.reduce,
        RiskState.treating,
        (2, 3),
        "Julien Faure",
        25,
    ),
    (
        "Refonte du SI logistique",
        "Désaccord avec le client sur le périmètre de la recette",
        "Cahier de recette signé avant le début du développement",
        RiskCategory.organisation,
        3,
        3,
        RiskStrategy.avoid,
        RiskState.identified,
        None,
        "Olivier Marchand",
        15,
    ),
    (
        "Refonte du SI logistique",
        "Départ d'un développeur clé avant la mise en production",
        "Documentation et binômage sur les modules critiques",
        RiskCategory.organisation,
        2,
        3,
        RiskStrategy.accept,
        RiskState.identified,
        None,
        "Olivier Marchand",
        40,
    ),
    (
        "Portail client B2B",
        "Charge d'accompagnement des utilisateurs sous-estimée",
        "Webinaires et guide de prise en main par client",
        RiskCategory.planning,
        2,
        2,
        RiskStrategy.reduce,
        RiskState.identified,
        None,
        "Julien Faure",
        50,
    ),
    (
        "Jumeau numérique des procédés",
        "Données du site pilote difficilement exploitables",
        "Nettoyage des historiques avec les équipes du site, avant les essais",
        RiskCategory.technical,
        3,
        3,
        RiskStrategy.reduce,
        RiskState.treating,
        (2, 2),
        "Leïla Mansouri",
        30,
    ),
    (
        "Jumeau numérique des procédés",
        "Financement de l'industrialisation non confirmé",
        "Présenter le dossier à la direction générale avant la décision",
        RiskCategory.budget,
        2,
        4,
        RiskStrategy.reduce,
        RiskState.identified,
        None,
        "Olivier Marchand",
        60,
    ),
    (
        "Offre de maintenance prédictive",
        "Marché plus étroit que prévu pour l'offre en abonnement",
        "Étude de marché auprès de dix clients avant tout développement",
        RiskCategory.organisation,
        2,
        3,
        RiskStrategy.accept,
        RiskState.identified,
        None,
        "Olivier Marchand",
        45,
    ),
    (
        "Déploiement de l'ERP groupe",
        "Résistance au changement des équipes finance des deux filiales",
        "Référents dans chaque filiale et formation avant la bascule",
        RiskCategory.organisation,
        3,
        3,
        RiskStrategy.reduce,
        RiskState.treating,
        (2, 3),
        "Olivier Marchand",
        20,
    ),
    (
        "Déploiement de l'ERP groupe",
        "Retard de paramétrage de la finance sur la date de bascule",
        "Renfort de l'éditeur sur le plan comptable commun",
        RiskCategory.planning,
        3,
        4,
        RiskStrategy.reduce,
        RiskState.treating,
        (2, 4),
        "Olivier Marchand",
        12,
    ),
    (
        "Déploiement de l'ERP groupe",
        "Dépendance à l'éditeur pour les évolutions futures",
        "Clauses de réversibilité et d'évolution négociées au contrat",
        RiskCategory.vendor,
        2,
        3,
        RiskStrategy.transfer,
        RiskState.identified,
        None,
        "Olivier Marchand",
        70,
    ),
    (
        "Certification ISO 9001 des filiales",
        "Documentation des processus incomplète à l'audit de certification",
        "Audit à blanc trois mois avant l'audit réel",
        RiskCategory.planning,
        2,
        3,
        RiskStrategy.reduce,
        RiskState.identified,
        None,
        "Olivier Marchand",
        80,
    ),
]

# Météos récentes : projet, commentaire d'il y a trois semaines (ou None), commentaire récent
# (jours écoulés), auteur
WEATHER_NOTES = {
    "Unité de méthanisation": (
        ("Livraison du digesteur annoncée avec deux semaines de retard.", Weather.swell, 22),
        ("Retard absorbé sur le suivi de fabrication ; marge à surveiller.", 3),
        "Julien Faure",
    ),
    "Audit énergétique d'un site industriel": (
        ("Campagne de mesures terminée dans les délais.", Weather.calm, 20),
        ("Analyse en cours, restitution au client confirmée pour la date prévue.", 2),
        "Julien Faure",
    ),
    "Refonte du SI logistique": (
        ("Ateliers de cadrage terminés, périmètre de recette encore discuté.", Weather.swell, 24),
        ("Développement en retard et marge négative : plan de rattrapage présenté au client.", 4),
        "Julien Faure",
    ),
    "Portail client B2B": (
        ("Parcours de commande validé par le client.", Weather.calm, 21),
        ("Espace documentaire en cours, aucun point bloquant.", 5),
        "Julien Faure",
    ),
    "Jumeau numérique des procédés": (
        ("Prototype opérationnel, données du site pilote à fiabiliser.", Weather.calm, 23),
        ("Nettoyage des données plus long que prévu ; essais décalés de deux semaines.", 6),
        "Leïla Mansouri",
    ),
    "Offre de maintenance prédictive": (
        ("Projet lancé, étude de marché en préparation.", Weather.calm, 20),
        ("Dix entretiens clients planifiés ; rien à signaler.", 7),
        "Olivier Marchand",
    ),
    "Déploiement de l'ERP groupe": (
        ("Paramétrage de la finance entamé sur les deux filiales.", Weather.calm, 25),
        ("Plan comptable commun en retard : renfort de l'éditeur demandé.", 2),
        "Olivier Marchand",
    ),
    "Certification ISO 9001 des filiales": (
        ("Cartographie des processus lancée dans les deux filiales.", Weather.calm, 21),
        ("Cartographie à moitié faite, audit à blanc prévu à l'automne.", 8),
        "Olivier Marchand",
    ),
}

# Fournisseurs : nom, SIRET fictif, contact (un service, jamais une personne)
SUPPLIERS = {
    "Métalfab Industries": ("90123456700011", "Service commercial"),
    "Altéa Éditions": ("90234567800012", "Service clients"),
    "Nexel Services": ("90345678900013", "Service commercial"),
}

# Budget par projet : lignes (section, libellé, montant en k€), l'exercice courant, puis les
# suivants ; la somme est le budget prévu du projet
BUDGET = {
    "Unité de méthanisation": [
        (BudgetSection.investment, 0, "Équipements et fabrication", 290),
        (BudgetSection.operating, 0, "Ingénierie et suivi de chantier", 130),
    ],
    "Audit énergétique d'un site industriel": [
        (BudgetSection.investment, 0, "Instrumentation de mesure", 25),
        (BudgetSection.operating, 0, "Mission d'analyse", 60),
    ],
    "Refonte du SI logistique": [
        (BudgetSection.investment, 0, "Développement de la solution", 190),
        (BudgetSection.operating, 0, "Recette et hébergement", 70),
    ],
    "Portail client B2B": [
        (BudgetSection.investment, 0, "Développement du portail", 100),
        (BudgetSection.operating, 0, "Accompagnement des utilisateurs", 40),
    ],
    "Jumeau numérique des procédés": [
        (BudgetSection.investment, 0, "Prototype et capteurs du site pilote", 210),
        (BudgetSection.operating, 0, "Essais et exploitation du pilote", 90),
    ],
    "Offre de maintenance prédictive": [
        (BudgetSection.investment, 0, "Démonstrateur", 80),
        (BudgetSection.operating, 0, "Étude de marché et lancement", 40),
    ],
    "Déploiement de l'ERP groupe": [
        (BudgetSection.investment, 0, "Licences et intégration", 340),
        (BudgetSection.investment, 1, "Bascule et reprise des données", 70),
        (BudgetSection.operating, 0, "Formation des équipes", 60),
        (BudgetSection.operating, 1, "Support et maintenance de la première année", 50),
    ],
    "Certification ISO 9001 des filiales": [
        (BudgetSection.operating, 0, "Cabinet d'accompagnement et audits", 50),
        (BudgetSection.investment, 0, "Outil de gestion documentaire", 10),
    ],
}

# Marchés : fournisseur, référence, titre, mois, plafond (k€)
CONTRACTS = [
    ("Métalfab Industries", "AC-01", "Fabrication d'équipements de procédé", 24, 600),
    ("Altéa Éditions", "AC-02", "Licences et intégration de l'ERP groupe", 36, 700),
    ("Nexel Services", "AC-03", "Prestations de développement et de recette", 18, 400),
]

# Commandes : projet, ligne de budget (indice), fournisseur, numéro, libellé, montant (k€),
# jours écoulés, factures (numéro, k€, jours écoulés, payée)
ORDERS = [
    (
        "Unité de méthanisation",
        0,
        "Métalfab Industries",
        "BC-001",
        "Digesteur et équipements de procédé",
        180,
        110,
        [("MF-0412", 90, 75, True), ("MF-0467", 45, 20, False)],
    ),
    (
        "Refonte du SI logistique",
        0,
        "Nexel Services",
        "BC-002",
        "Développement des modules de tournées",
        95,
        70,
        [("NX-1180", 45, 40, True)],
    ),
    (
        "Portail client B2B",
        0,
        "Nexel Services",
        "BC-003",
        "Parcours de commande du portail",
        55,
        50,
        [("NX-1203", 28, 30, False)],
    ),
    (
        "Déploiement de l'ERP groupe",
        0,
        "Altéa Éditions",
        "BC-004",
        "Licences et intégration, tranche 1",
        210,
        160,
        [("AL-7701", 120, 120, True), ("AL-7790", 50, 25, False)],
    ),
    (
        "Déploiement de l'ERP groupe",
        2,
        "Altéa Éditions",
        "BC-005",
        "Formation des équipes finance",
        20,
        15,
        [],
    ),
]

# Thèmes des demandes
THEMES = ["Performance industrielle", "Digital", "Qualité et conformité"]

# Demandes : demandeur, titre, besoin, bénéfices, entité, portefeuille, type, thème, urgence,
# statut, notes par critère (0 à 5, dans l'ordre des critères), estimation
# (k€, équipe, j/h par mois, mois) ou None, note de décision, projet issu de la demande
REQUESTS = [
    (
        "Emma Girard",
        "Suivi en ligne des interventions pour les clients de maintenance",
        "Les clients appellent le service pour connaître l'état d'une intervention ; aucun suivi "
        "n'est visible de leur côté.",
        "Moins d'appels au service client et une meilleure image de l'offre de maintenance.",
        "tra",
        "clients-num",
        "Projet client",
        "Digital",
        Urgency.normal,
        RequestStatus.submitted,
        [4, 2, 4, 2, 3],
        None,
        None,
        None,
    ),
    (
        "Leïla Mansouri",
        "Capteurs de vibration sur les pompes du site pilote",
        "Le jumeau numérique manque de mesures sur les pompes pour détecter les dérives avant la "
        "panne.",
        "Des données réelles pour l'offre de maintenance prédictive.",
        "ene",
        "rd",
        "R&D",
        "Performance industrielle",
        Urgency.normal,
        RequestStatus.review,
        [4, 3, 5, 3, 3],
        (60, "Ingénierie procédés", 10, 4),
        None,
        None,
    ),
    (
        "Julien Faure",
        "Outil de chiffrage des affaires partagé entre les deux filiales",
        "Chaque filiale chiffre ses offres dans ses propres tableurs ; les marges ne sont pas "
        "comparables.",
        "Offres plus rapides à produire et marges comparables d'une affaire à l'autre.",
        "ene",
        "interne",
        "Transformation",
        "Digital",
        Urgency.high,
        RequestStatus.arbitration,
        [4, 2, 4, 3, 2],
        (120, "Développement", 14, 5),
        None,
        None,
    ),
    (
        "Leïla Mansouri",
        "Jumeau numérique des procédés",
        "Les essais de procédé immobilisent le site pilote ; un jumeau numérique les réduirait.",
        "Moins d'essais physiques, des réglages optimisés avant l'installation chez le client.",
        "ene",
        "rd",
        "R&D",
        "Performance industrielle",
        Urgency.normal,
        RequestStatus.accepted,
        [5, 2, 5, 3, 3],
        (300, "Ingénierie procédés", 20, 7),
        "Acceptée au comité de direction : devient le projet « Jumeau numérique des procédés ».",
        "Jumeau numérique des procédés",
    ),
    (
        "Olivier Marchand",
        "Nouvel outil de gestion de la relation client",
        "Les contacts clients sont répartis entre trois bases ; un outil commun serait plus "
        "fiable.",
        "Vision unique du portefeuille clients.",
        "dg",
        "interne",
        "Transformation",
        "Digital",
        Urgency.low,
        RequestStatus.rejected,
        [3, 1, 3, 2, 2],
        (150, "Développement", 10, 6),
        "Refusée : le besoin sera couvert par le module commercial de l'ERP groupe.",
        None,
    ),
    (
        "Nathalie Perrin",
        "Certification ISO 14001 des sites industriels",
        "Plusieurs appels d'offres demandent désormais un management environnemental certifié.",
        "Accès à des appels d'offres aujourd'hui fermés, meilleure image auprès des clients.",
        "dg",
        "interne",
        "Transformation",
        "Qualité et conformité",
        Urgency.normal,
        RequestStatus.on_hold,
        [3, 3, 4, 3, 3],
        (80, "Bureau d'études", 8, 8),
        "En attente : à reprendre quand la certification ISO 9001 sera obtenue.",
        None,
    ),
]

# Bénéfices attendus des projets qui n'ont pas de gain financier : projet, libellé, indicateur,
# unité, départ, cible, échéance (jours), nature
BENEFITS = [
    (
        "Unité de méthanisation",
        "Production de biogaz conforme au contrat",
        "Biogaz produit",
        "Nm³/h",
        0,
        250,
        170,
        "functional",
    ),
    (
        "Audit énergétique d'un site industriel",
        "Économies d'énergie identifiées pour le client",
        "Consommation évitée",
        "MWh/an",
        0,
        900,
        60,
        "functional",
    ),
    (
        "Refonte du SI logistique",
        "Tournées planifiées sans ressaisie",
        "Part des tournées planifiées automatiquement",
        "%",
        20,
        90,
        150,
        "quality",
    ),
    (
        "Portail client B2B",
        "Moins d'appels au service client",
        "Appels hebdomadaires de suivi de commande",
        "appels",
        120,
        40,
        120,
        "satisfaction",
    ),
    (
        "Jumeau numérique des procédés",
        "Réduction des essais physiques sur le site pilote",
        "Essais physiques par an",
        "essais",
        24,
        12,
        200,
        "functional",
    ),
    (
        "Certification ISO 9001 des filiales",
        "Accès aux appels d'offres exigeant la certification",
        "Filiales certifiées",
        "filiales",
        0,
        2,
        170,
        "compliance",
    ),
]


def _now_minus(days: int, hour: int = 10) -> datetime:
    return (datetime.now(UTC) - timedelta(days=days)).replace(hour=hour, minute=0, second=0)


def enrich(session: Session, tenant_id, today: date, users: dict[str, User]) -> None:
    """Complète la démonstration d'entreprise (voir le docstring du module)."""
    t = tenant_id
    d = lambda n: today + timedelta(days=n)  # noqa: E731
    projects = {p.name: p for p in session.scalars(select(Project).where(Project.tenant_id == t))}
    teams = {x.name: x for x in session.scalars(select(Team).where(Team.tenant_id == t))}
    units = {u.name: u for u in session.scalars(select(OrgUnit).where(OrgUnit.tenant_id == t))}

    # Objectifs, place au plan pluriannuel, capacité des équipes
    for name, project in projects.items():
        project.objective = OBJECTIVES.get(name)
        project.plan_tier = PLAN_TIERS.get(name)
    tenant = session.get(Tenant, t)
    tenant.plan_milestones = [
        {"date": d(days).isoformat(), "label": label} for days, label in PLAN_MILESTONES
    ]
    for name, days in CAPACITY.items():
        if name in teams:
            teams[name].monthly_capacity_days = days
            teams[name].reserve_pct = 20

    # Risques
    for row in RISKS:
        name, label, action, category, prob, impact, strategy, state, residual, owner, due = row
        project = projects.get(name)
        if project is None:
            continue
        risk = Risk(
            tenant_id=t,
            project_id=project.id,
            label=label,
            action=action,
            category=category,
            probability=prob,
            impact=impact,
            severity=RiskSeverity(severity_of(criticality(prob, impact))),
            strategy=strategy,
            state=state,
            owner_id=users[owner].id if owner in users else None,
            due_date=d(due),
        )
        if residual:
            risk.residual_probability, risk.residual_impact = residual
        session.add(risk)
    session.flush()

    # Météos récentes (la plus récente date de quelques jours : aucun projet « en tunnel »)
    for name, (old, recent, author) in WEATHER_NOTES.items():
        project = projects.get(name)
        if project is None:
            continue
        old_text, old_weather, old_days = old
        recent_text, recent_days = recent
        for text, weather, days in (
            (old_text, old_weather, old_days),
            (recent_text, project.weather, recent_days),
        ):
            session.add(
                WeatherReport(
                    tenant_id=t,
                    project_id=project.id,
                    weather=weather,
                    comment=text,
                    author=author,
                    created_at=_now_minus(days),
                )
            )

    _procurement_and_budget(session, t, today, projects)
    _benefits(session, t, d, projects)
    _requests(session, t, today, users, units, projects)
    session.flush()

    # Plan de référence : après les équipes, les tâches, la capacité
    from app.arbitrage.arbitrage import initial_baseline

    initial_baseline(session, t, today, "Olivier Marchand")
    session.flush()
    _meetings(session, t, today, users, projects)


def _procurement_and_budget(session: Session, t, today: date, projects: dict) -> None:
    from app.budget.budget import recompute

    year = today.year
    suppliers: dict[str, Company] = {}
    for name, (siret, contact) in SUPPLIERS.items():
        company = Company(
            tenant_id=t, kind=CompanyKind.supplier, name=name, siret=siret, contact_name=contact
        )
        session.add(company)
        suppliers[name] = company
    session.flush()
    contracts: dict[str, Contract] = {}
    for company, reference, title, months, ceiling in CONTRACTS:
        contract = Contract(
            tenant_id=t,
            company_id=suppliers[company].id,
            reference=f"{year}-{reference}",
            title=title,
            start_date=today - timedelta(days=200),
            end_date=today + timedelta(days=30 * months),
            amount_max=ceiling * 1000,
        )
        session.add(contract)
        contracts[company] = contract
    session.flush()

    lines: dict[str, list[BudgetLine]] = {}
    for name, rows in BUDGET.items():
        project = projects.get(name)
        if project is None:
            continue
        out = []
        for section, offset, label, amount in rows:
            line = BudgetLine(
                tenant_id=t,
                project_id=project.id,
                section=section,
                fiscal_year=year + offset,
                label=label,
                amount=amount * 1000,
                created_by="Olivier Marchand",
            )
            session.add(line)
            out.append(line)
        lines[name] = out
        # Le budget prévu du projet est la somme de ses lignes : on l'aligne sur le jeu de base
        project.budget_planned = sum(a for *_, a in rows) * 1000
    session.flush()

    for name, index, company, number, label, amount, days_ago, invoices in ORDERS:
        project = projects.get(name)
        if project is None:
            continue
        order = PurchaseOrder(
            tenant_id=t,
            project_id=project.id,
            budget_line_id=lines[name][index].id,
            company_id=suppliers[company].id,
            contract_id=contracts[company].id,
            number=f"{number}-{year}",
            label=label,
            amount=amount * 1000,
            vat_rate=20,
            ordered_on=today - timedelta(days=days_ago),
            created_by="Olivier Marchand",
        )
        session.add(order)
        session.flush()
        for inv_number, inv_amount, inv_days, paid in invoices:
            session.add(
                Invoice(
                    tenant_id=t,
                    order_id=order.id,
                    number=f"{inv_number}",
                    amount=inv_amount * 1000,
                    vat_rate=20,
                    invoice_date=today - timedelta(days=inv_days),
                    paid_on=today - timedelta(days=max(inv_days - 20, 1)) if paid else None,
                    created_by="Olivier Marchand",
                )
            )
        session.flush()
    session.flush()
    for name in {row[0] for row in ORDERS}:
        if name in projects:
            session.refresh(projects[name])
            recompute(session, projects[name])


def _benefits(session: Session, t, d, projects: dict) -> None:
    from app.models import Benefit

    for name, label, indicator, unit, base, target, due, nature in BENEFITS:
        project = projects.get(name)
        if project is None:
            continue
        session.add(
            Benefit(
                tenant_id=t,
                project_id=project.id,
                label=label,
                indicator=indicator,
                unit=unit,
                baseline=base,
                target=target,
                target_date=d(due),
                nature=nature,
            )
        )


def _requests(session: Session, t, today: date, users: dict, units: dict, projects: dict) -> None:
    from app.requests.lineup import seed_criteria

    if (
        session.scalars(select(RequestCriterion).where(RequestCriterion.tenant_id == t)).first()
        is None
    ):
        seed_criteria(session, t, "private")
        session.flush()
    criteria = list(
        session.scalars(
            select(RequestCriterion)
            .where(RequestCriterion.tenant_id == t)
            .order_by(RequestCriterion.sort_order)
        )
    )
    themes = {}
    for name in THEMES:
        theme = Theme(tenant_id=t, name=name)
        session.add(theme)
        themes[name] = theme
    session.flush()
    ordered_portfolios = list(session.scalars(select(Portfolio).where(Portfolio.tenant_id == t)))
    pf_of = {
        "clients-ind": ordered_portfolios_by(ordered_portfolios, "Énergie et procédés"),
        "clients-num": ordered_portfolios_by(ordered_portfolios, "Transformation numérique"),
        "rd": ordered_portfolios_by(ordered_portfolios, "R&D"),
        "interne": ordered_portfolios_by(ordered_portfolios, "Transformation interne"),
    }
    types = {
        x.name: x for x in session.scalars(select(ProjectType).where(ProjectType.tenant_id == t))
    }
    teams = {x.name: x for x in session.scalars(select(Team).where(Team.tenant_id == t))}
    unit_key = {
        "dg": "Direction générale",
        "ene": "BU Énergie et procédés",
        "tra": "BU Transformation numérique",
    }
    for number, row in enumerate(REQUESTS, start=1):
        (
            who,
            title,
            need,
            benefits,
            unit,
            pf,
            kind,
            theme,
            urgency,
            state,
            notes,
            est,
            note,
            built,
        ) = row
        user = users.get(who)
        request = Request(
            tenant_id=t,
            number=number,
            title=title,
            need=need,
            benefits=benefits,
            requester_id=user.id if user else None,
            requester_name=who,
            org_unit_id=units[unit_key[unit]].id,
            portfolio_id=pf_of[pf].id if pf_of.get(pf) else None,
            type_id=types[kind].id if kind in types else None,
            theme_id=themes[theme].id,
            urgency=urgency,
            status=state,
            decision_note=note,
            project_id=projects[built].id if built and built in projects else None,
        )
        if est:
            budget, team, days, months = est
            request.estimate_budget = budget * 1000
            request.estimate_team_id = teams[team].id
            request.estimate_days_per_month, request.estimate_months = days, months
            request.desired_date = today + timedelta(days=60 + 30 * number)
        request.scores = [
            RequestScore(criterion_id=criteria[i].id, value=v) for i, v in enumerate(notes)
        ]
        by = "Olivier Marchand"
        events = [RequestEvent(author=who, status=RequestStatus.submitted)]
        if state != RequestStatus.submitted:
            events.append(RequestEvent(author=by, status=RequestStatus.review))
        if state not in (RequestStatus.submitted, RequestStatus.review):
            events.append(RequestEvent(author=by, status=state, comment=note))
        start = datetime.now(UTC) - timedelta(days=60 - 8 * number)
        request.created_at = start
        for i, event in enumerate(events):
            event.created_at = start + timedelta(days=4 * i, hours=i)
        request.updated_at = events[-1].created_at
        request.events = events
        session.add(request)
        built_project = projects.get(built) if built else None
        if built_project is not None and not built_project.themes:
            built_project.themes.append(ProjectTheme(theme_id=themes[theme].id, is_primary=True))
    # Retour du 12 novembre : le filtre Thème du portefeuille ne donnait aucun projet, les thèmes
    # n'étant posés que sur les demandes. Chaque projet reçoit le thème de son portefeuille.
    by_portfolio = {
        "Énergie et procédés": "Performance industrielle",
        "Transformation numérique": "Digital",
        "R&D": "Performance industrielle",
        "Transformation interne": "Qualité et conformité",
    }
    names = {p.id: p.name for p in ordered_portfolios}
    for project in projects.values():
        if project.themes or project.portfolio_id is None:
            continue
        name = next(
            (v for k, v in by_portfolio.items() if k in names.get(project.portfolio_id, "")),
            None,
        )
        if name:
            project.themes.append(ProjectTheme(theme_id=themes[name].id, is_primary=True))


def ordered_portfolios_by(portfolios: list[Portfolio], fragment: str) -> Portfolio | None:
    return next((p for p in portfolios if fragment in p.name), None)


def _meetings(session: Session, t, today: date, users: dict, projects: dict) -> None:
    from app.governance.instances import support_full_raw

    now = datetime.now(UTC).replace(minute=0, second=0, microsecond=0)
    erp = projects.get("Déploiement de l'ERP groupe")
    methane = projects.get("Unité de méthanisation")

    def people(names, guests=()):
        out = [MeetingParticipant(user_id=users[n].id, name=n) for n in names if n in users]
        return out + [MeetingParticipant(name=g) for g in guests]

    if erp is not None:
        held = now - timedelta(days=14)
        copil = Meeting(
            tenant_id=t,
            project_id=erp.id,
            kind=MeetingKind.copil,
            title="Copil · Déploiement de l'ERP groupe",
            scheduled_at=held.replace(hour=14),
            location="Siège, salle du comité",
            status=MeetingStatus.closed,
            agenda=[
                {"title": "Météo et avancement", "kind": "point"},
                {"title": "Budget : prévu et engagé", "kind": "point"},
                {"title": "Date de bascule des deux filiales", "kind": "decision"},
            ],
            summary="Le paramétrage de la finance avance mais le plan comptable commun a pris "
            "du retard. Le comité demande un renfort de l'éditeur et maintient la bascule.",
            closed_by="Olivier Marchand",
            created_by="Olivier Marchand",
        )
        copil.participants = people(
            ["Nathalie Perrin", "Olivier Marchand", "Leïla Mansouri"],
            ["Chef de projet de l'éditeur"],
        )
        for p in copil.participants:
            p.present = True
        copil.notes = [
            MeetingNote(
                text="Paramétrage finance et achats : 75 % réalisé, plan comptable commun à finir.",
                sort_order=10,
            ),
            MeetingNote(
                text="Formation des équipes finance à planifier avant la bascule.", sort_order=20
            ),
        ]
        session.add(copil)
        session.flush()
        copil.snapshot = support_full_raw(session, erp, copil, held.date())
        copil.frozen_at = copil.scheduled_at
        copil.closed_at = copil.scheduled_at + timedelta(days=1)
        session.add(
            Decision(
                tenant_id=t,
                project_id=erp.id,
                meeting_id=copil.id,
                text="La bascule des deux filiales est maintenue à la date prévue, avec un renfort "
                "de l'éditeur sur le plan comptable.",
                decided_on=copil.scheduled_at.date(),
                author="Olivier Marchand",
            )
        )
        for text, owner, days in (
            ("Obtenir le renfort de l'éditeur sur le plan comptable", "Olivier Marchand", 7),
            ("Planifier la formation des équipes finance", "Leïla Mansouri", 21),
        ):
            user = users.get(owner)
            session.add(
                Action(
                    tenant_id=t,
                    project_id=erp.id,
                    meeting_id=copil.id,
                    text=text,
                    owner_id=user.id if user else None,
                    owner_name=owner,
                    due_date=(now + timedelta(days=days)).date(),
                )
            )
    if methane is not None:
        coproj = Meeting(
            tenant_id=t,
            project_id=methane.id,
            kind=MeetingKind.coproj,
            title="Comité de projet · Unité de méthanisation",
            scheduled_at=next_working_day(now + timedelta(days=6)).replace(hour=10),
            location="Visio",
            agenda=[
                {"title": "Météo et avancement", "kind": "point"},
                {"title": "Retard du digesteur et marge de l'affaire", "kind": "point"},
                {"title": "Plan de rattrapage du suivi de fabrication", "kind": "decision"},
            ],
            created_by="Julien Faure",
        )
        coproj.participants = people(["Julien Faure", "Leïla Mansouri", "Olivier Marchand"])
        session.add(coproj)
    session.flush()
