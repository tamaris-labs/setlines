"""Jeu de démonstration : une commune fictive, 3 directions, 4 types, 6 thèmes.

Les données sont fictives. Le jeu n'est créé que si la base ne contient aucune organisation ;
l'équipage de démonstration (personnes, entreprises, rôles) est ajouté s'il manque, ce qui équipe
aussi une base créée avant les comptes.
"""

import calendar
import uuid
from contextvars import ContextVar
from datetime import UTC, date, datetime, timedelta

from sqlalchemy import delete, select
from sqlalchemy.orm import Session

from app.core import links
from app.core.holidays import next_working_day
from app.models import (
    Absence,
    AccountType,
    Action,
    Baseline,
    BudgetLine,
    BudgetSection,
    Comment,
    Company,
    CompanyKind,
    Contract,
    CrossRisk,
    CrossRiskScope,
    DailyRate,
    Decision,
    Dependency,
    Epic,
    Invoice,
    LoadProfile,
    Meeting,
    MeetingKind,
    MeetingNote,
    MeetingParticipant,
    MeetingStatus,
    Membership,
    Method,
    MilestoneKind,
    Notification,
    OrgUnit,
    PlanTier,
    Portfolio,
    Project,
    ProjectKind,
    ProjectTheme,
    ProjectType,
    PurchaseOrder,
    Request,
    RequestCriterion,
    RequestEvent,
    RequestScore,
    RequestStatus,
    RetroItem,
    Risk,
    RiskCategory,
    RiskSeverity,
    Role,
    RoleAssignment,
    Scope,
    Sprint,
    SprintKind,
    SprintStatus,
    Story,
    StoryEvent,
    StoryStatus,
    Task,
    TaskEvent,
    TaskKind,
    Team,
    TeamMember,
    Tenant,
    Theme,
    Urgency,
    User,
    Visibility,
    Weather,
    WeatherReport,
    WorkItem,
)
from app.planning.schedule import sync_project

# --- Calendrier de la démonstration (arbitrage du 29 octobre, A7) ---
# Le jeu est écrit pour un « aujourd'hui » de début mai 2027 : projets de l'exercice 2027,
# avancements de printemps. Il glisse avec la date du jour, par mois entiers : en octobre 2026,
# tout recule de sept mois, et un projet à 72 % a bien commencé il y a plusieurs mois. Les
# tests figent ce glissement (SETLINE_DEMO_SLIDING=false) pour garder des dates connues.
REFERENCE = date(2027, 5, 1)
_offset = 0  # mois ajoutés à toute date écrite en dur ; fixé au début de seed_demo


def demo_offset(today: date) -> int:
    """Mois entre l'« aujourd'hui » pour lequel le jeu est écrit et la date du jour."""
    return (today.year - REFERENCE.year) * 12 + today.month - REFERENCE.month


def shifted(day: date) -> date:
    """Date du jeu replacée dans le calendrier courant."""
    year, month = divmod(day.month - 1 + _offset, 12)
    year, month = day.year + year, month + 1
    return date(year, month, min(day.day, calendar.monthrange(year, month)[1]))


def risk_due(start: date, end: date, share: float, rank: int = 0) -> date:
    """Échéance de l'action d'un risque ouvert : à `share` de la durée du projet, jamais dans le
    passé du jeu (N28, rejeu du 18/11 : sept actions échues, dates fixes au lieu de relatives).
    Au plus tôt cinq semaines après le début du mois présenté, une semaine de plus par rang."""
    planned = start + timedelta(days=round((end - start).days * share))
    soonest = shifted(REFERENCE) + timedelta(days=35 + 7 * rank)
    return min(max(planned, soonest), max(end, soonest))


def demo_year() -> int:
    """Exercice présenté : celui de l'« aujourd'hui » de la démonstration."""
    return shifted(REFERENCE).year


MONTHS_FR = "janvier février mars avril mai juin juillet août septembre octobre novembre décembre"


def french_day(day: date) -> str:
    return f"{day.day} {MONTHS_FR.split()[day.month - 1]} {day.year}"


W = {"ok": Weather.calm, "warn": Weather.swell, "bad": Weather.rough}
M = {"V": Method.waterfall, "S": Method.scrum, "K": Method.kanban}

DIRECTIONS = [
    ("Systèmes d'information", [("num", "Numérique {year}")], ["Infrastructure", "Applications"]),
    ("Services techniques", [("pat", "Patrimoine bâti"), ("esp", "Espace public")], ["Bâtiments"]),
    ("Éducation, jeunesse, restauration", [("eco", "Écoles et restauration")], ["Vie scolaire"]),
]
TYPES = ["Infrastructure", "Application", "Travaux", "Organisation"]
THEMES = ["Bâtiments", "Éducation", "Restauration", "Sécurité", "Numérique", "Mobilité"]

# (portefeuille, nom, thèmes (le premier est principal), type, méthode, budget k€,
#  météo, avancement %, début, fin, jalon protégé menacé, sous-projets)
PROJECTS = [
    ("num", "Messagerie et agendas", ["Numérique"], "Infrastructure", "V", 260, "ok", 72, (1, 6)),
    (
        "num",
        "Renouvellement des postes",
        ["Numérique", "Éducation"],
        "Infrastructure",
        "K",
        240,
        "bad",
        48,
        (1, 5),
    ),
    (
        "num",
        "Wi-Fi des bâtiments communaux",
        ["Numérique"],
        "Infrastructure",
        "K",
        160,
        "ok",
        64,
        (2, 9),
    ),
    ("num", "Portail citoyen", ["Numérique"], "Application", "S", 230, "ok", 56, (1, 9)),
    (
        "num",
        "Vidéoprotection, phase 2",
        ["Sécurité"],
        "Infrastructure",
        "V",
        0,
        "ok",
        0,
        (3, 12),
        [
            ("Caméras du centre-ville", 220, "ok", 40, False),
            ("Centre de supervision", 200, "bad", 20, True),
        ],
    ),
    (
        "num",
        "Programme NIS2",
        ["Sécurité", "Numérique"],
        "Infrastructure",
        "V",
        0,
        "ok",
        0,
        (1, 12),
        [
            ("Gouvernance et analyse des risques", 30, "ok", 55, False),
            ("Sauvegardes et plan de reprise", 85, "warn", 30, False),
            ("Authentification multifacteur", 45, "ok", 40, False),
            ("Sensibilisation des agents", 15, "ok", 25, False),
        ],
    ),
    (
        "pat",
        "Rénovation énergétique des écoles",
        ["Bâtiments", "Éducation"],
        "Travaux",
        "V",
        0,
        "ok",
        0,
        (1, 12),
        [
            ("Groupe scolaire Nord", 700, "ok", 60, False),
            ("Groupe scolaire Centre", 600, "warn", 35, False),
            ("Groupe scolaire Sud", 500, "bad", 15, True),
        ],
    ),
    (
        "pat",
        "Mise en accessibilité des bâtiments",
        ["Bâtiments"],
        "Travaux",
        "V",
        640,
        "ok",
        50,
        (2, 11),
    ),
    ("pat", "Toiture du gymnase", ["Bâtiments"], "Travaux", "V", 260, "bad", 25, (3, 8), True),
    ("esp", "Requalification de l'avenue", ["Mobilité"], "Travaux", "V", 950, "ok", 20, (4, 12)),
    ("esp", "Pistes cyclables", ["Mobilité"], "Travaux", "V", 380, "warn", 10, (5, 12)),
    (
        "esp",
        "Éclairage public LED",
        ["Sécurité", "Mobilité"],
        "Travaux",
        "K",
        450,
        "ok",
        70,
        (1, 7),
    ),
    ("eco", "Cuisine centrale", ["Restauration"], "Travaux", "V", 1200, "warn", 40, (1, 12)),
    (
        "eco",
        "Réservation des repas en ligne",
        ["Restauration", "Éducation"],
        "Application",
        "V",
        90,
        "ok",
        65,
        (2, 6),
    ),
    (
        "eco",
        "Écrans numériques en classe",
        ["Éducation", "Numérique"],
        "Infrastructure",
        "K",
        310,
        "ok",
        80,
        (1, 8),
    ),
    ("eco", "Plan mercredi", ["Éducation"], "Organisation", "K", 60, "ok", 30, (3, 9)),
    (
        "eco",
        "Sécurisation des écoles",
        ["Sécurité", "Éducation"],
        "Travaux",
        "V",
        340,
        "bad",
        45,
        (2, 8),
        True,
    ),
]


MANAGERS = {
    "num": "Cheffe de projet SI",
    "pat": "Chef de projet patrimoine",
    "esp": "Cheffe de projet espace public",
    "eco": "Responsable vie scolaire",
}
OBJECTIVES = {
    "Messagerie et agendas": "Remplacer la messagerie et les agendas Microsoft par BlueMind, "
    "hébergé en France, pour les 420 agents, sans interruption de service.",
    "Rénovation énergétique des écoles": "Réduire d'au moins 40 % la consommation d'énergie des "
    "trois groupes scolaires, sans fermer de classe pendant les travaux.",
    "Groupe scolaire Nord": "Isoler et rééquiper le groupe scolaire Nord pour consommer 40 % "
    "d'énergie de moins, sans fermer de classe.",
    "Groupe scolaire Centre": "Rénover l'enveloppe et la chaufferie du groupe scolaire Centre, "
    "classes ouvertes en période scolaire.",
    "Groupe scolaire Sud": "Terminer la rénovation du groupe scolaire Sud pour la rentrée 2027, "
    "malgré le retard du chantier.",
    "Cuisine centrale": "Produire sur place les repas des écoles et des crèches, en circuit court.",
    "Portail citoyen": "Permettre aux habitants de faire leurs démarches en ligne, sur mobile.",
    "Programme NIS2": "Porter la sécurité du système d'information au niveau attendu par la "
    "directive NIS2 : gouvernance, sauvegardes, authentification renforcée, sensibilisation.",
    # Un objectif pour chaque projet de la démo (audit DSI, C9 : « 10 projets sans objectif »)
    "Mise en accessibilité des bâtiments": "Rendre accessibles aux personnes à mobilité réduite "
    "les bâtiments recevant du public, selon l'agenda d'accessibilité programmée.",
    "Pistes cyclables": "Relier les écoles, la gare et le centre-ville par un réseau cyclable "
    "continu et sécurisé.",
    "Plan mercredi": "Proposer aux enfants un accueil du mercredi éducatif et labellisé, avec les "
    "associations de la commune.",
    "Renouvellement des postes": "Remplacer les postes de plus de six ans des agents, sans "
    "interrompre le service, et reprendre les anciens en filière de réemploi.",
    "Requalification de l'avenue": "Rendre l'avenue aux piétons et aux cyclistes : trottoirs "
    "élargis, arbres, stationnement réorganisé.",
    "Réservation des repas en ligne": "Permettre aux familles de réserver et payer la cantine en "
    "ligne, et ajuster les commandes de la cuisine au nombre de repas.",
    "Sécurisation des écoles": "Mettre les écoles en conformité avec le plan particulier de mise "
    "en sûreté : alarmes, contrôle d'accès, exercices.",
    "Toiture du gymnase": "Refaire l'étanchéité et l'isolation de la toiture du gymnase avant "
    "l'hiver, sans fermer la salle aux clubs plus de deux semaines.",
    "Vidéoprotection, phase 2": "Étendre la vidéoprotection aux abords des écoles et des "
    "équipements sportifs, sous le contrôle du comité d'éthique.",
    "Wi-Fi des bâtiments communaux": "Offrir un Wi-Fi sûr aux agents et au public dans tous les "
    "bâtiments communaux.",
    "Éclairage public LED": "Passer l'éclairage public en LED pilotées pour réduire de moitié la "
    "consommation, avec extinction en cœur de nuit.",
    "Écrans numériques en classe": "Équiper chaque classe élémentaire d'un écran numérique "
    "interactif, avec la formation des enseignants.",
}
FINAL_MILESTONE = {
    "Travaux": ("Réception des travaux", MilestoneKind.contractual),
    "Infrastructure": ("Mise en service", MilestoneKind.internal),
    "Application": ("Ouverture au public", MilestoneKind.internal),
    "Organisation": ("Bilan", MilestoneKind.internal),
}
RISKS = {
    "Travaux": [
        ("Retard de livraison des matériaux", "Commander les fournitures critiques en avance"),
        (
            "Disponibilité des entreprises sur les périodes chargées",
            "Caler le planning avec les lots",
        ),
    ],
    "Infrastructure": [
        ("Disponibilité des référents métier pendant la bascule", "Planning de présence validé"),
        ("Compatibilité des applications métier", "Recette sur un échantillon de postes"),
    ],
    "Application": [
        ("Reprise des données existantes incomplète", "Contrôle qualité avant migration"),
        ("Adoption par les usagers", "Campagne d'information et accompagnement"),
    ],
    "Organisation": [
        ("Adhésion des équipes", "Associer les encadrants dès le cadrage"),
        ("Charge de travail des agents", "Étaler le déploiement par service"),
    ],
}


# Risques (rc.7) : catégorie, place dans la matrice (probabilité, impact) d'un risque
# de gravité moyenne, puis celle d'un risque élevé (premier risque d'un projet en grosse mer) et
# son résiduel attendu une fois l'action faite
RISK_DETAIL = {
    "Retard de livraison des matériaux": ("vendor", (3, 2), (3, 4), (2, 2)),
    "Disponibilité des entreprises sur les périodes chargées": ("vendor", (2, 3), (3, 3), (2, 2)),
    # Risques propres à un projet (audit 0.1.9, E30)
    "Amiante découverte en cours de chantier": ("technical", (2, 4), (3, 4), (1, 3)),
    "Travaux en site occupé : classes à déplacer": ("organisation", (3, 2), (3, 4), (2, 2)),
    "Étanchéité de la charpente plus dégradée que prévu": ("technical", (3, 3), (3, 4), (2, 3)),
    "Gymnase fermé aux clubs pendant le chantier": ("organisation", (3, 2), (3, 3), (2, 2)),
    "Emprises foncières non acquises sur deux tronçons": ("planning", (2, 3), (3, 4), (1, 3)),
    "Continuité du service de restauration pendant les travaux": (
        "organisation",
        (3, 3),
        (3, 4),
        (2, 2),
    ),
    "Délai d'homologation des contrôles d'accès": ("legal", (2, 3), (3, 4), (2, 2)),
    "Interventions limitées aux vacances scolaires": ("planning", (3, 2), (3, 3), (2, 2)),
    "Pénurie de postes chez le titulaire du marché": ("vendor", (3, 2), (3, 4), (2, 2)),
    "Profils itinérants des enseignants non recensés": ("organisation", (2, 2), (3, 3), (1, 2)),
    "Fibre du centre de supervision non livrée": ("vendor", (3, 3), (3, 4), (2, 3)),
    "Avis de la CNIL et arrêté préfectoral à obtenir": ("legal", (2, 3), (3, 4), (1, 3)),
    "Restauration jamais testée en conditions réelles": ("technical", (3, 3), (3, 4), (1, 3)),
    "Disponibilité des référents métier pendant la bascule": (
        "organisation",
        (3, 2),
        (4, 3),
        (2, 3),
    ),
    "Compatibilité des applications métier": ("technical", (2, 3), (3, 4), (2, 2)),
    "Reprise des données existantes incomplète": ("technical", (2, 4), (3, 4), (1, 4)),
    "Adoption par les usagers": ("organisation", (2, 2), (3, 3), (2, 2)),
    "Adhésion des équipes": ("organisation", (3, 2), (3, 3), (2, 2)),
    "Charge de travail des agents": ("planning", (2, 3), (3, 4), (2, 3)),
}


#: Risques propres à un projet de démonstration, plutôt que ceux de son type recopiés à
#: l'identique d'un projet à l'autre (audit 0.1.9, E30) ; le premier est le plus grave
PROJECT_RISKS = {
    "Groupe scolaire Centre": [
        (
            "Travaux en site occupé : classes à déplacer",
            "Phaser le chantier avec la direction de l'école",
        ),
    ],
    "Groupe scolaire Sud": [
        (
            "Amiante découverte en cours de chantier",
            "Diagnostic complémentaire avant les lots de démolition",
        ),
        ("Retard de livraison des matériaux", "Commander les menuiseries en avance"),
    ],
    "Toiture du gymnase": [
        ("Étanchéité de la charpente plus dégradée que prévu", "Sondages avant la consultation"),
        ("Gymnase fermé aux clubs pendant le chantier", "Créneaux de repli dans les autres salles"),
    ],
    "Pistes cyclables": [
        (
            "Emprises foncières non acquises sur deux tronçons",
            "Négociation amiable, puis déclaration d'utilité publique",
        ),
    ],
    "Cuisine centrale": [
        (
            "Continuité du service de restauration pendant les travaux",
            "Liaison froide depuis un prestataire",
        ),
    ],
    "Sécurisation des écoles": [
        ("Délai d'homologation des contrôles d'accès", "Dossier déposé dès le choix du matériel"),
        (
            "Interventions limitées aux vacances scolaires",
            "Planning calé sur les congés de printemps et d'été",
        ),
    ],
    "Renouvellement des postes": [
        (
            "Pénurie de postes chez le titulaire du marché",
            "Livraisons fractionnées, priorité aux écoles",
        ),
        (
            "Profils itinérants des enseignants non recensés",
            "Enquête auprès des directeurs d'école",
        ),
    ],
    "Centre de supervision": [
        (
            "Fibre du centre de supervision non livrée",
            "Relance de l'opérateur, lien radio provisoire",
        ),
        ("Avis de la CNIL et arrêté préfectoral à obtenir", "Analyse d'impact déposée au cadrage"),
    ],
    "Sauvegardes et plan de reprise": [
        (
            "Restauration jamais testée en conditions réelles",
            "Exercice de restauration chaque trimestre",
        ),
    ],
}


GLOBAL_TRACKING = {"Plan mercredi", "Pistes cyclables"}
PHASES = {
    "Travaux": ("Études", "Chantier", "Réception"),
    "Infrastructure": ("Cadrage", "Déploiement", "Bilan"),
    "Application": ("Cadrage", "Réalisation", "Mise en service"),
    "Organisation": ("Cadrage", "Expérimentation", "Généralisation"),
}
TASKS = {
    "Travaux": (
        "Diagnostic",
        "Consultation des entreprises",
        "Gros œuvre",
        "Second œuvre",
        "Levée des réserves",
    ),
    "Infrastructure": (
        "Audit de l'existant",
        "Choix de la solution",
        "Pilote",
        "Généralisation",
        "Retour d'expérience",
    ),
    "Application": ("Recueil des besoins", "Paramétrage", "Développements", "Recette", "Formation"),
    "Organisation": ("Diagnostic", "Concertation", "Premier site", "Extension", "Évaluation"),
}
# Travaux sans bâtiment (0.1.2) : pas de « gros œuvre » sur une voirie ni sur un éclairage
TASKS_OF_PROJECT = {
    "Requalification de l'avenue": (
        "Diagnostic",
        "Consultation des entreprises",
        "Terrassement et réseaux",
        "Chaussée et trottoirs",
        "Levée des réserves",
    ),
    "Pistes cyclables": (
        "Diagnostic",
        "Consultation des entreprises",
        "Terrassement",
        "Revêtement et signalisation",
        "Levée des réserves",
    ),
    "Éclairage public LED": (
        "Diagnostic",
        "Consultation des entreprises",
        "Dépose des luminaires",
        "Pose des luminaires LED",
        "Levée des réserves",
    ),
}


def _review_name(project, type_name: str) -> str:
    """Jalon de fin de chantier : « Fin du gros œuvre » pour un bâtiment seulement."""
    if type_name != "Travaux":
        return "Recette"
    return "Fin des travaux" if project.name in TASKS_OF_PROJECT else "Fin du gros œuvre"


# Découpage du projet en fractions de sa durée : (phase, tâche, début, fin, prédécesseur)
LAYOUT = (
    (0, 0, 0.00, 0.18, None),
    (0, 1, 0.12, 0.30, None),
    (1, 2, 0.30, 0.55, 0),
    (1, 3, 0.55, 0.80, 2),
    (2, 4, 0.80, 1.00, 3),
)


# Projets de la démonstration déjà commencés (jours écoulés depuis leur début)
ALREADY_STARTED = {"Portail citoyen": (77, 22)}  # (jours écoulés, avancement %)


# Place dans le plan de mandat (démonstration)
PLAN_TIERS = {
    "Portail citoyen": PlanTier.flagship,
    "Requalification de l'avenue": PlanTier.flagship,
    "Pistes cyclables": PlanTier.flagship,
    "Rénovation énergétique des écoles": PlanTier.flagship,
    "Vidéoprotection, phase 2": PlanTier.flagship,
    "Messagerie et agendas": PlanTier.structural,
    "Programme NIS2": PlanTier.structural,
    "Renouvellement des postes": PlanTier.structural,
    "Wi-Fi des bâtiments communaux": PlanTier.structural,
    "Mise en accessibilité des bâtiments": PlanTier.structural,
}


def _months(span: tuple[int, int]) -> tuple[date, date]:
    start, end = span
    return shifted(date(2027, start, 1)), shifted(date(2027, end, 28))


DEMO_NAME = "Commune de démonstration"


def demo_tenant(session: Session) -> Tenant | None:
    """L'organisation de démonstration principale, marquée comme telle (jamais « la première
    venue »). Les démonstrations secondaires (équipe, entreprise, atelier) ne le sont jamais,
    même quand leur nom passe avant dans l'ordre alphabétique (« Atelier Morel », 0.1.14)."""
    from demo import seed_company, seed_company_en, seed_team, seed_workshop

    secondary = {seed_team.NAME, seed_company.NAME, seed_company_en.NAME, seed_workshop.NAME}
    rows = session.scalars(select(Tenant).where(Tenant.is_demo).order_by(Tenant.name)).all()
    main = next((t for t in rows if t.name == DEMO_NAME), None)
    return main or next((t for t in rows if t.name not in secondary), None)


def seed_demo(session: Session, today: date | None = None) -> None:
    global _offset
    from app.core.config import get_settings

    _offset = demo_offset(today or date.today()) if get_settings().demo_sliding else 0
    if demo_tenant(session) is None:
        _seed_portfolio(session)
    _fill_portfolio(session, demo_tenant(session), today)
    if get_settings().demo_team:
        from demo.seed_team import seed_team_demo, seed_team_icons

        if seed_team_demo(session) is not None:
            session.commit()
        seed_team_icons(session)
        # Petite équipe du privé (0.1.14) : un artisan, mêmes fonctions, vocabulaire d'entreprise
        from demo.seed_workshop import seed_workshop_demo, seed_workshop_links

        if seed_workshop_demo(session, today) is not None:
            session.commit()
        # Liens entre étapes (0.2.1, D2) : une démonstration en place les reçoit aussi
        if seed_workshop_links(session):
            session.commit()
    if get_settings().demo_company:
        from demo.seed_company import seed_company_demo

        if seed_company_demo(session, today) is not None:
            session.commit()
        # Démonstration anglaise de l'entreprise (lot PE, rc.20)
        if seed_company_demo(session, today, en=True) is not None:
            session.commit()
        else:
            from demo.seed_company_en import retranslate_demo

            retranslate_demo(session)
            session.commit()
        # Parcours PMO d'Orvane (0.2.1, D3) : une démonstration en place le reçoit aussi
        from demo import seed_company, seed_company_en
        from demo.seed_company_showcase import seed_company_showcase

        for name, en in ((seed_company.NAME, False), (seed_company_en.NAME, True)):
            tenant = session.scalar(select(Tenant).where(Tenant.name == name))
            if tenant is not None and seed_company_showcase(session, tenant, en=en):
                session.commit()
    # Descriptions développées, documents joints et sources publiques (0.2.6) : du texte seulement
    from demo.seed_enrich import enrich_demo

    if enrich_demo(session):
        session.commit()
    # Compétences, temps validés et absence importée (0.4.3) : la Commune, où le propriétaire fait
    # ses essais, et Orvane. Dans la Commune, un projet et des personnes que les tests n'emploient
    # pas : « Connexion unique et annuaire » (Aurélie Martin), l'absence de Camille Dubois
    from demo.seed_skills import seed_commune_skills

    if seed_commune_skills(session, demo_tenant(session), today or date.today()):
        session.commit()
    # AP de programme et report (Commune), enveloppe CAPEX (Orvane) : 0.5.1
    from demo.seed_ap import seed_ap

    if seed_ap(session, today or date.today()):
        session.commit()
    if get_settings().demo_company:
        from demo import seed_company
        from demo.seed_skills import seed_skills

        tenant = session.scalar(select(Tenant).where(Tenant.name == seed_company.NAME))
        if tenant is not None and seed_skills(session, tenant, today or date.today()):
            session.commit()
    # Jeux de la version Pro (0.6.3) : Jira, envois planifiés ; vide dans l'image du socle
    from app.core.extensions import REGISTRY

    for seed_pro in REGISTRY.demo.values():
        if seed_pro(session, today or date.today()):
            session.commit()
    _no_first_steps(session)


#: Domaines des comptes créés par le jeu de démonstration (agents, prestataire, invité)
DEMO_DOMAINS = (
    "demo.setline.fr",
    "numerique.demo.setline.fr",
    "entreprise.demo.setline.fr",
    "en.entreprise.demo.setline.fr",
    "hexa-reseaux.fr",
    "azur-conseil.fr",
)


def _no_first_steps(session: Session) -> None:
    """Les profils de la démo sont des comptes en service : « Créer mon premier projet » sur le
    tableau de bord d'une DSI qui en a vingt-quatre faisait « logiciel neuf » (audits 0.1.9).
    Les premiers pas restent dans l'aide."""
    rows = session.execute(select(Membership, User).join(User, User.id == Membership.user_id)).all()
    for membership, user in rows:
        if not membership.onboarding and user.email.split("@")[-1] in DEMO_DOMAINS:
            membership.onboarding = {"dismissed": True}
    session.commit()


def seed_commune(
    session: Session, tenant: Tenant, domain: str, today: date | None = None
) -> Tenant:
    """La même commune dans une organisation ordinaire, pour un essai : ses personnes sur leur
    propre domaine. Une personne n'appartient qu'à une organisation : le domaine les sépare."""
    global _offset

    _offset = demo_offset(today or date.today())
    token = _domain.set(domain)
    try:
        _seed_portfolio(session, tenant=tenant)
        _fill_portfolio(session, tenant, today)
    finally:
        _domain.reset(token)
    return tenant


def _fill_portfolio(session: Session, tenant: Tenant, today: date | None) -> None:
    if session.scalars(select(Membership).where(Membership.tenant_id == tenant.id)).first() is None:
        seed_crew(session, tenant)
    # Le Scrum d'abord : son planning (jalons de livraison) entre dans la référence de Peak
    if session.scalars(select(Sprint).where(Sprint.tenant_id == tenant.id)).first() is None:
        seed_agile(session, tenant)
    # Second projet Scrum (lot DD) : sa propre garde, pour qu'une démonstration en place le
    # reçoive ; avant Peak, pour qu'un jeu neuf l'inscrive dans le plan de référence
    seed_intranet(session, tenant)
    if session.scalars(select(Baseline).where(Baseline.tenant_id == tenant.id)).first() is None:
        seed_peak(session, tenant)
    # Équipes (0.1.8) : responsables, tâches portées par des personnes, absences
    if session.scalars(select(Absence).where(Absence.tenant_id == tenant.id)).first() is None:
        seed_teams(session, tenant)
    criteria = select(RequestCriterion).where(RequestCriterion.tenant_id == tenant.id)
    if session.scalars(criteria).first() is None:
        seed_lineup(session, tenant)
    if session.scalars(select(Meeting).where(Meeting.tenant_id == tenant.id)).first() is None:
        seed_instances(session, tenant)
    if session.scalars(select(Contract).where(Contract.tenant_id == tenant.id)).first() is None:
        seed_budget(session, tenant)
    # Programme « Autonomie numérique » (#389) : le fil rouge « Messagerie et agendas » y entre,
    # avec sept autres projets ; après le plan de référence et le budget, à part, pour qu'une
    # démonstration en place le reçoive
    from demo.seed_autonomy import seed_autonomy, seed_autonomy_follow_up

    seed_autonomy(session, tenant)
    if session.scalars(select(Comment).where(Comment.tenant_id == tenant.id)).first() is None:
        seed_discussion(session, tenant)
    # Pièces jointes de démonstration (retour du 12 novembre) : à part, pour la démo en place
    seed_documents(session, tenant)
    # Répondre et risques transverses (rc.11, issue #119) : à part, pour qu'une démonstration en
    # place les reçoive
    seed_mentions(session, tenant)
    seed_cross_risks(session, tenant)
    # Arbitrages en attente (rc.12, lot ED) : l'indicateur et l'alerte de retard se voient
    seed_arbitrations(session, tenant)
    # Comité de portefeuille (E4, 0.1.10) : un comité du numérique à venir, avec son dossier
    seed_committee(session, tenant)
    # Comité en séance et notation des projets en cours (0.5.2) : à part, pour la démo en place
    from demo.seed_052 import seed_commune_052

    sophie = session.scalar(select(User).where(User.email == demo_email("sophie.garnier")))
    seed_commune_052(session, tenant, sophie)
    # Fil d'une demande et conformité (0.5.3) : à part, pour la démo en place
    from demo.seed_053 import seed_commune_053

    seed_commune_053(session, tenant, sophie)
    # Icônes et étiquettes : gardées à part, pour qu'une démonstration déjà en place les reçoive
    # aussi (retour du 30 octobre : rc.3 déployée sans elles avant la remise à zéro de la nuit)
    from app.models import Label

    if session.scalars(select(Label).where(Label.tenant_id == tenant.id)).first() is None:
        seed_marks(session, tenant)
    # Demandes d'origine des projets : à part, pour qu'une démonstration en place les reçoive
    # (retour du 30 octobre, rc.4 : aucun projet de la démo ne montrait sa demande d'origine)
    seed_origins(session, tenant)
    # Risques : à part, pour qu'une démonstration en place les reçoive aussi (rc.7)
    seed_showcase_risks(session, tenant)
    seed_risk_details(session, tenant)
    # Bénéfices attendus et bilan de clôture (lot EC, rc.12) : à part, pour qu'une démonstration
    # en place les reçoive ; après le plan de référence de Peak, que le sous-projet clos qu'il
    # ajoute (sans budget ni planning) ne change pas, avant les photos de Spot, qui le comptent
    seed_benefits(session, tenant)
    # Cycle de vie (rc.27) : un projet en préparation et un écart motivé, avant l'historique et les
    # photos, qui les comptent
    seed_lifecycle(session, tenant)
    # Bénéfices, dépendance et arbitrage du programme « Autonomie numérique » : après ceux de la
    # démonstration, que leur présence arrêterait
    seed_autonomy_follow_up(session, tenant)
    # Fonctions de la 0.1.10 (audit des jeux de démonstration) : liens entre objets,
    # commanditaires, demande suivie par sa demandeuse, porteurs de stories
    seed_showcase_0110(session, tenant)
    # Fonctions de la 0.1.11 : congés de fin d'année, tâches pour Julie, Sandrine et Antoine
    seed_showcase_0111(session, tenant)
    # Cloche utile (0.1.12, N34) : arbitrages à rendre, projets en grosse mer, dates qui glissent
    seed_notifications_0112(session, tenant)
    # Historique de démonstration : celui qu'enregistre la création du jeu est d'aujourd'hui
    old = datetime.now(UTC) - timedelta(days=7)
    if (
        session.scalars(
            select(TaskEvent).where(TaskEvent.tenant_id == tenant.id, TaskEvent.at < old)
        ).first()
        is None
    ):
        seed_history(session, tenant)
    from app.models import ProjectSnapshot

    if (
        session.scalars(
            select(ProjectSnapshot).where(ProjectSnapshot.tenant_id == tenant.id)
        ).first()
        is None
    ):
        seed_snapshots(session, tenant, today)
    from app.models import Location

    if session.scalars(select(Location).where(Location.tenant_id == tenant.id)).first() is None:
        seed_sites(session, tenant)
    # Scénarios préparés : à part, pour qu'une démonstration en place les reçoive (audit A07)
    from app.models import SavedScenario

    saved = select(SavedScenario).where(SavedScenario.tenant_id == tenant.id)
    if session.scalars(saved).first() is None:
        seed_scenarios(session, tenant, today)
    # Icônes (lot DD) : à part et en dernier, pour que tout objet de la graine en reçoive une
    seed_icons(session, tenant)


def _seed_portfolio(session: Session, tenant: Tenant | None = None) -> Tenant:
    year = date.today().year
    if tenant is None:
        tenant = Tenant(name="Commune de démonstration", is_demo=True)
        session.add(tenant)
    # Jalons du mandat sur la frise du plan (lot CN) ; le mi-mandat est calculé
    tenant.plan_milestones = [
        {"date": f"{year}-12-15", "label": f"Vote du budget {year + 1}"},
        {"date": f"{year + 5}-03-15", "label": "Élections municipales"},
    ]
    session.flush()
    t = tenant.id

    portfolios: dict[str, Portfolio] = {}
    for dir_name, pfs, teams in DIRECTIONS:
        unit = OrgUnit(tenant_id=t, name=dir_name)
        session.add(unit)
        session.flush()
        for team in teams:
            session.add(Team(tenant_id=t, org_unit_id=unit.id, name=team))
        for key, pf_name in pfs:
            pf = Portfolio(
                tenant_id=t,
                org_unit_id=unit.id,
                name=pf_name.format(year=demo_year()),
                fiscal_year=demo_year(),
            )
            session.add(pf)
            portfolios[key] = pf
    types = {name: ProjectType(tenant_id=t, name=name) for name in TYPES}
    themes = {name: Theme(tenant_id=t, name=name) for name in THEMES}
    session.add_all([*types.values(), *themes.values()])
    session.flush()

    # Rang unique dans le portefeuille de démonstration, dans l'ordre de la liste
    for rank, row in enumerate(PROJECTS, start=1):
        pf_key, name, theme_names, type_name, method, budget, weather, progress, span = row[:9]
        extra = row[9] if len(row) > 9 else None
        subs = extra if isinstance(extra, list) else []
        at_risk = extra is True
        start, end = _months(span)
        if name in ALREADY_STARTED:
            # Projet agile déjà lancé : ses sprints passés et en cours tombent dans ses dates
            elapsed, progress = ALREADY_STARTED[name]
            start = date.today() - timedelta(days=elapsed)
        project = Project(
            tenant_id=t,
            portfolio_id=portfolios[pf_key].id,
            type_id=types[type_name].id,
            kind=ProjectKind.program if subs else ProjectKind.project,
            method=M[method],
            rank=rank,
            name=name,
            objective=OBJECTIVES.get(name),
            manager=MANAGERS[pf_key],
            weather=W[weather],
            progress=progress,
            budget_planned=budget * 1000,
            budget_committed=_committed(budget, progress),
            budget_spent=_spent(budget, progress),
            start_date=start,
            end_date=end,
            plan_tier=PLAN_TIERS.get(name),
        )
        project.themes = [
            ProjectTheme(theme_id=themes[n].id, is_primary=i == 0)
            for i, n in enumerate(theme_names)
        ]
        session.add(project)
        session.flush()
        if not subs:
            _follow_up(session, project, type_name, at_risk)
        for sub_name, sub_budget, sub_weather, sub_progress, sub_risk in subs:
            child = Project(
                tenant_id=t,
                portfolio_id=project.portfolio_id,
                parent_id=project.id,
                type_id=project.type_id,
                kind=ProjectKind.subproject,
                method=project.method,
                name=sub_name,
                manager=MANAGERS[pf_key],
                weather=W[sub_weather],
                progress=sub_progress,
                budget_planned=sub_budget * 1000,
                budget_committed=_committed(sub_budget, sub_progress),
                budget_spent=_spent(sub_budget, sub_progress),
                start_date=start,
                end_date=end,
            )
            child.themes = [
                ProjectTheme(theme_id=themes[n].id, is_primary=i == 0)
                for i, n in enumerate(theme_names)
            ]
            session.add(child)
            session.flush()
            _follow_up(session, child, type_name, sub_risk)
    session.commit()
    return tenant


def _committed(budget_k: float, progress: int) -> float:
    """Engagé d'un projet de démonstration, arrondi au millier (audit 0.1.9)."""
    return float(round(budget_k * progress / 100 * 1.1) * 1000)


def _spent(budget_k: float, progress: int) -> float:
    """Mandaté : une part de l'engagé qui croît avec l'avancement, jamais nulle passé 15 %."""
    share = 0.0 if progress < 15 else 0.35 if progress < 40 else 0.55 if progress < 75 else 0.75
    return float(round(_committed(budget_k, progress) / 1000 * share) * 1000)


#: Météo déclarée avant celle du jour, pour que la liste montre des tendances (#311) : deux
#: projets qui se calment, trois qui se creusent
PREVIOUS_WEATHER = {
    "Cuisine centrale": Weather.rough,
    "Pistes cyclables": Weather.rough,
    "Renouvellement des postes": Weather.calm,
    "Vidéoprotection, phase 2": Weather.swell,
    "Sécurisation des écoles": Weather.swell,
}


def _follow_up(session: Session, project: Project, type_name: str, at_risk: bool) -> None:
    """Planning (ou jalons seuls), risques et météo initiale d'un projet de démonstration."""
    t, start, end = project.tenant_id, project.start_date, project.end_date
    final_name, final_kind = FINAL_MILESTONE[type_name]
    if at_risk:
        final_kind = MilestoneKind.contractual
    # Un jalon protégé menacé est dû deux semaines avant sa date prévue
    final_due = end - timedelta(days=14) if at_risk else end
    if project.name in GLOBAL_TRACKING:
        _milestones_only(project, type_name, final_name, final_kind, final_due)
    else:
        _plan(project, type_name, final_name, final_kind, final_due)
        session.flush()
        sync_project(project)
    risks = PROJECT_RISKS.get(project.name, RISKS[type_name])
    count = {Weather.calm: 0, Weather.swell: 1, Weather.rough: 2}[project.weather]
    for i, (label, action) in enumerate(risks[:count]):
        session.add(
            Risk(
                tenant_id=t,
                project_id=project.id,
                label=label,
                action=action,
                severity=RiskSeverity.high
                if project.weather == Weather.rough and i == 0
                else RiskSeverity.medium,
                due_date=risk_due(start, end, 0.4, i),
            )
        )
    previous = PREVIOUS_WEATHER.get(project.name)
    if previous is not None:
        # Déclaration d'il y a deux semaines : la liste montre la tendance (#311)
        session.add(
            WeatherReport(
                tenant_id=t,
                project_id=project.id,
                weather=previous,
                comment="Point d'avancement précédent",
                created_at=datetime.now(UTC) - timedelta(days=14),
            )
        )
    session.add(
        WeatherReport(
            tenant_id=t,
            project_id=project.id,
            weather=project.weather,
            comment="Météo initiale du jeu de démonstration",
        )
    )


# Projet du fil rouge de la démonstration (scénario, étape « Julie · Gouvernance ») : calme, il
# n'aurait aucun risque par la règle générale ; il en reçoit deux, modérés, pour que la matrice
# ait quelque chose à montrer (compte rendu du déploiement de la rc.7, issue #100)
SHOWCASE_RISKS = {
    "Messagerie et agendas": [
        ("Disponibilité des référents métier pendant la bascule", "Planning de présence validé"),
        ("Compatibilité des applications métier", "Recette sur un échantillon de postes"),
    ],
}


def seed_showcase_risks(session: Session, tenant: Tenant) -> None:
    """Risques du projet du fil rouge, s'il n'en a aucun (une fois, sans toucher aux autres)."""
    for name, risks in SHOWCASE_RISKS.items():
        project = session.scalars(
            select(Project).where(Project.tenant_id == tenant.id, Project.name == name)
        ).first()
        if project is None:
            continue
        if session.scalars(select(Risk).where(Risk.project_id == project.id)).first():
            continue
        for i, (label, action) in enumerate(risks):
            session.add(
                Risk(
                    tenant_id=tenant.id,
                    project_id=project.id,
                    label=label,
                    action=action,
                    severity=RiskSeverity.medium,
                    # Échéances à venir : la synthèse du scénario ne change pas (rien d'échu)
                    due_date=project.end_date - timedelta(days=14 - 7 * i),
                )
            )
    session.flush()


def seed_risk_details(session: Session, tenant: Tenant) -> None:
    """Probabilité, impact, catégorie, stratégie et porteur des risques de la démonstration.

    Ne touche qu'aux risques du catalogue jamais détaillés (sans catégorie) : une démonstration
    en place les reçoit une fois, sans écraser ce que les visiteurs ont déplacé. La gravité
    reste celle d'origine (moyenne ou élevée). Le porteur est le responsable du projet quand il
    a un compte, sinon le pilote de la direction, sinon l'administration ; le second risque d'un
    projet va de préférence à un membre de son équipage. Jamais quelqu'un qui ne voit pas les
    risques du projet (prestataire).
    """
    from app.core.access import access as compute_access
    from app.core.auth import Directory, load_actor
    from app.models import RiskCategory, RiskState, RiskStrategy

    risks = session.scalars(
        select(Risk)
        .where(
            Risk.tenant_id == tenant.id,
            Risk.category.is_(None),
            Risk.label.in_(list(RISK_DETAIL)),
        )
        .order_by(Risk.created_at)
    ).all()
    if not risks:
        return
    directory = Directory(session, tenant.id)
    members = session.scalars(
        select(Membership).where(
            Membership.tenant_id == tenant.id,
            Membership.active.is_(True),
            Membership.account_type != AccountType.vendor,
        )
    ).all()
    actors = [(m, load_actor(session, m)) for m in members]
    names = {m.user_id: u.name for m in members if (u := session.get(User, m.user_id))}
    candidates: dict = {}

    def ranked(project: Project) -> list:
        if project.id not in candidates:
            place = directory.place(project.id)
            out = []
            for m, actor in actors:
                a = compute_access(actor, place, date.today())
                if not a.can_see_risks:
                    continue
                crew = any(g.scope == Scope.project for g in a.sources)
                if names.get(m.user_id) == project.manager:
                    rank = 0
                elif a.at_least(Role.pilot) and not actor.is_admin:
                    rank = 1
                elif actor.is_admin:
                    rank = 2
                elif crew and a.at_least(Role.contributor):
                    rank = 3  # équipage : porteur du second risque
                else:
                    continue
                out.append((rank, names.get(m.user_id, ""), m.user_id))
            candidates[project.id] = sorted(out)
        return candidates[project.id]

    given: dict = {}
    for risk in risks:
        category, usual, severe, residual = RISK_DETAIL[risk.label]
        high = risk.severity == RiskSeverity.high
        risk.probability, risk.impact = severe if high else usual
        risk.category = RiskCategory(category)
        risk.strategy = RiskStrategy.reduce
        if high:
            # Le risque élevé est en traitement : son résiduel montre l'effet attendu de l'action
            risk.state = RiskState.treating
            risk.residual_probability, risk.residual_impact = residual
        people = ranked(session.get(Project, risk.project_id))
        if people:
            crew = [uid for rank, _, uid in people if rank == 3]
            second = risk.project_id in given
            given.setdefault(risk.project_id, people[0][2])
            risk.owner_id = crew[0] if second and crew else people[0][2]
    session.commit()


def _milestone(
    project, name, when, kind=MilestoneKind.internal, due=None, done=False, parent=None, order=0
):
    return Task(
        id=uuid.uuid4(),
        tenant_id=project.tenant_id,
        project_id=project.id,
        parent_id=parent.id if parent else None,
        kind=TaskKind.milestone,
        name=name,
        start_date=when,
        end_date=when,
        milestone_kind=kind,
        due_date=due if kind != MilestoneKind.internal else None,
        done=done,
        sort_order=order,
    )


def _milestones_only(project, type_name, final_name, final_kind, final_due) -> None:
    """Projet suivi en global : pas de tâches, seulement ses jalons."""
    start, end = project.start_date, project.end_date
    span = (end - start).days
    project.tasks = [
        _milestone(project, "Lancement", start, done=project.progress > 0, order=10),
        _milestone(
            project,
            _review_name(project, type_name),
            start + timedelta(days=round(span * 0.7)),
            done=project.progress >= 70,
            order=20,
        ),
        _milestone(project, final_name, final_due, final_kind, final_due, order=30),
    ]


def _elapsed(begin: date, finish: date) -> float:
    """Part du temps de la tâche écoulée : 0 avant son début, 1 une fois son échéance passée."""
    today = date.today()
    if today < begin:
        return 0.0
    if today > finish:
        return 1.0
    return (today - begin).days / ((finish - begin).days + 1)


def _plan(project, type_name, final_name, final_kind, final_due) -> None:
    """Planning détaillé : trois phases, cinq tâches liées, trois jalons."""
    start, end = project.start_date, project.end_date
    span = (end - start).days + 1
    at = lambda f: start + timedelta(days=min(span - 1, round(span * f)))  # noqa: E731
    progress = project.progress / 100
    order = 0

    def next_order():
        nonlocal order
        order += 10
        return order

    phases = []
    for name in PHASES[type_name]:
        phases.append(
            Task(
                id=uuid.uuid4(),
                tenant_id=project.tenant_id,
                project_id=project.id,
                kind=TaskKind.phase,
                name=name,
                start_date=start,
                end_date=end,
                sort_order=0,
            )
        )
    items: list[Task] = []
    tasks: list[Task] = []
    deps: list[tuple[Task, Task]] = []
    launch = _milestone(
        project, "Lancement", start, done=project.progress > 0 and start <= date.today()
    )
    for phase_index, phase in enumerate(phases):
        phase.sort_order = next_order()
        items.append(phase)
        if phase_index == 0:
            launch.parent_id, launch.sort_order = phase.id, next_order()
            items.append(launch)
        for p_i, t_i, f_start, f_end, pred in LAYOUT:
            if p_i != phase_index:
                continue
            begin = at(f_start)
            finish = max(begin, at(f_end) - timedelta(days=1))
            # Avancement de la tâche selon la part du projet déjà réalisée, borné par le temps
            # écoulé : rien avant son début, pas finie avant son échéance (audit 0.1.9)
            share = (progress - f_start) / (f_end - f_start)
            share = min(share, _elapsed(begin, finish))
            task = Task(
                id=uuid.uuid4(),
                tenant_id=project.tenant_id,
                project_id=project.id,
                parent_id=phase.id,
                kind=TaskKind.task,
                name=TASKS_OF_PROJECT.get(project.name, TASKS[type_name])[t_i],
                start_date=begin,
                end_date=finish,
                progress=round(100 * min(1, max(0, share))),
                vendor=t_i in (2, 3) and type_name in ("Travaux", "Infrastructure"),
                sort_order=next_order(),
            )
            items.append(task)
            tasks.append(task)
            if pred is not None:
                deps.append((tasks[pred], task))
        if phase_index == 1:
            review = _milestone(
                project,
                _review_name(project, type_name),
                at(0.80),
                done=project.progress >= 80 and at(0.80) <= date.today(),
                parent=phase,
                order=next_order(),
            )
            items.append(review)
            deps.append((tasks[3], review))
        if phase_index == 2:
            final = _milestone(
                project,
                final_name,
                end,
                final_kind,
                final_due,
                parent=phase,
                order=next_order(),
            )
            items.append(final)
            deps.append((tasks[4], final))
    project.tasks = items
    project.dependencies = [
        Dependency(
            tenant_id=project.tenant_id,
            project_id=project.id,
            predecessor_id=a.id,
            successor_id=b.id,
        )
        for a, b in deps
    ]


# --- Équipage de démonstration (section 8 bis) : un profil par façon de voir l'outil ---

DEMO_DOMAIN = "demo.setline.fr"
_domain: ContextVar[str] = ContextVar("seed_domain", default=DEMO_DOMAIN)
ACCESS_END = date(2027, 12, 31)  # replacée par shifted() à la création des comptes
# courriel, nom, fonction, type de compte, entreprise, rôles (périmètre, cible, rôle), équipes
PEOPLE = [
    (
        "sophie.garnier",
        "Sophie Garnier",
        "Directrice des systèmes d'information",
        AccountType.member,
        None,
        # Elle dirige les SI (0.1.9) : leurs équipes sont « les siennes » dans Équipes
        [(Scope.tenant, None, Role.admin), (Scope.org_unit, "Systèmes d'information", Role.pilot)],
        ["Applications"],
    ),
    (
        "marc.lefevre",
        "Marc Lefèvre",
        "Directeur des services techniques",
        AccountType.member,
        None,
        [(Scope.org_unit, "Services techniques", Role.pilot)],
        ["Bâtiments"],
    ),
    (
        "julie.bernard",
        "Julie Bernard",
        "Cheffe de projet SI",
        AccountType.member,
        None,
        [
            (Scope.project, "Messagerie et agendas", Role.manager),
            (Scope.project, "Portail citoyen", Role.manager),
        ],
        ["Applications"],
    ),
    (
        "thomas.roux",
        "Thomas Roux",
        "Technicien réseau",
        AccountType.member,
        None,
        [],
        ["Infrastructure"],
    ),
    (
        "antoine.pages",
        "Antoine Pagès",
        "Responsable foncier",
        AccountType.member,
        None,
        [(Scope.project, "Requalification de l'avenue", Role.manager)],
        [],
    ),
    (
        "nadia.haddad",
        "Nadia Haddad",
        "Chargée de communication",
        AccountType.member,
        None,
        [],
        [],
    ),
    (
        "paul.mercier@azur-conseil.fr",
        "Paul Mercier",
        "AMO restauration collective",
        AccountType.guest,
        "Azur Conseil",
        [(Scope.project, "Cuisine centrale", Role.manager)],
        [],
    ),
    (
        "karim.benali@hexa-reseaux.fr",
        "Karim Benali",
        "Chef de projet intégration",
        AccountType.vendor,
        "Hexa Réseaux",
        [(Scope.project, "Messagerie et agendas", Role.contributor)],
        [],
    ),
    (
        "lea.fabre",
        "Léa Fabre",
        "Développeuse",
        AccountType.member,
        None,
        [
            (Scope.project, "Portail citoyen", Role.contributor),
            (Scope.project, "Programme NIS2", Role.contributor),
        ],
        ["Applications"],
    ),
    (
        "yanis.belkacem",
        "Yanis Belkacem",
        "Développeur",
        AccountType.member,
        None,
        [
            (Scope.project, "Portail citoyen", Role.contributor),
            (Scope.project, "Réservation des repas en ligne", Role.contributor),
        ],
        ["Applications"],
    ),
    # Rôles tenus par des intitulés sans personne jusqu'à la 0.1.2 : chaque projet a désormais un
    # chef de projet nommé. Placés après Paul Mercier et Antoine Pagès, qui gardent leurs droits
    # sur la Cuisine centrale (l'AMO tient le planning pour la commune) et sur l'avenue (volet
    # foncier) : le chef de projet affiché est celui de la commune.
    (
        "romain.garcia",
        "Romain Garcia",
        "Chef de projet patrimoine bâti",
        AccountType.member,
        None,
        [
            (Scope.project, "Rénovation énergétique des écoles", Role.manager),
            (Scope.project, "Mise en accessibilité des bâtiments", Role.manager),
            (Scope.project, "Toiture du gymnase", Role.manager),
            # Référent métier du Wi-Fi des bâtiments, qu'il a demandé (N41)
            (Scope.project, "Wi-Fi des bâtiments communaux", Role.contributor),
        ],
        ["Bâtiments"],
    ),
    (
        "camille.dubois",
        "Camille Dubois",
        "Cheffe de projet espace public",
        AccountType.member,
        None,
        [
            (Scope.project, "Requalification de l'avenue", Role.manager),
            (Scope.project, "Pistes cyclables", Role.manager),
            (Scope.project, "Éclairage public LED", Role.manager),
        ],
        ["Bâtiments"],
    ),
    (
        "sandrine.leroy",
        "Sandrine Leroy",
        "Responsable vie scolaire et restauration",
        AccountType.member,
        None,
        [
            (Scope.project, "Cuisine centrale", Role.manager),
            (Scope.project, "Réservation des repas en ligne", Role.manager),
            (Scope.project, "Écrans numériques en classe", Role.manager),
            (Scope.project, "Plan mercredi", Role.manager),
            (Scope.project, "Sécurisation des écoles", Role.manager),
        ],
        ["Vie scolaire"],
    ),
    (
        "aurelie.martin",
        "Aurélie Martin",
        "Cheffe de projet infrastructure",
        AccountType.member,
        None,
        [
            (Scope.project, "Renouvellement des postes", Role.manager),
            (Scope.project, "Wi-Fi des bâtiments communaux", Role.manager),
            (Scope.project, "Vidéoprotection, phase 2", Role.manager),
            (Scope.project, "Programme NIS2", Role.manager),
        ],
        ["Infrastructure"],
    ),
    # Commanditaires (0.1.2) : la direction générale et deux élus, en lecture
    (
        "helene.vidal",
        "Hélène Vidal",
        "Directrice générale des services",
        AccountType.member,
        None,
        [(Scope.tenant, None, Role.reader)],
        [],
    ),
    (
        "bernard.lacroix",
        "Bernard Lacroix",
        "Adjoint au maire chargé de l'éducation",
        AccountType.member,
        None,
        [
            (Scope.org_unit, "Éducation, jeunesse, restauration", Role.reader),
            (Scope.project, "Rénovation énergétique des écoles", Role.reader),
        ],
        [],
    ),
    (
        "isabelle.moreau",
        "Isabelle Moreau",
        "Adjointe au maire chargée des travaux et des mobilités",
        AccountType.member,
        None,
        [
            (Scope.org_unit, "Services techniques", Role.reader),
            (Scope.project, "Requalification de l'avenue", Role.reader),
        ],
        [],
    ),
]
# Commanditaire de chaque projet (0.1.2, #164) : celui qui l'a demandé et en répond. Les projets
# techniques internes (postes, Wi-Fi, accessibilité, écrans, repas, plan mercredi) n'en ont pas :
# leur pilote en répond, et une demande d'accord lui revient.
SPONSORS = {
    "Rénovation énergétique des écoles": "Bernard Lacroix",
    "Cuisine centrale": "Bernard Lacroix",
    "Sécurisation des écoles": "Bernard Lacroix",
    "Requalification de l'avenue": "Isabelle Moreau",
    "Pistes cyclables": "Isabelle Moreau",
    "Éclairage public LED": "Isabelle Moreau",
    "Toiture du gymnase": "Isabelle Moreau",
    "Messagerie et agendas": "Hélène Vidal",
    "Portail citoyen": "Hélène Vidal",
    "Programme NIS2": "Hélène Vidal",
    "Vidéoprotection, phase 2": "Hélène Vidal",
}
# Rôles donnés à une équipe entière
TEAM_ROLES = [
    ("Infrastructure", "Messagerie et agendas", Role.contributor),
    ("Infrastructure", "Wi-Fi des bâtiments communaux", Role.contributor),
    # L'équipe intervient sur les projets d'infrastructure où elle a des tâches (audit 0.1.9) :
    # sans ce rôle, son technicien ne lit pas le travail qu'on lui confie
    ("Infrastructure", "Renouvellement des postes", Role.contributor),
    ("Infrastructure", "Centre de supervision", Role.contributor),
    ("Infrastructure", "Authentification multifacteur", Role.contributor),
    ("Infrastructure", "Gouvernance et analyse des risques", Role.contributor),
    ("Infrastructure", "Sensibilisation des agents", Role.contributor),
]
# Retour du 30 octobre : on ne voit pas les projets auxquels on ne participe pas. Un projet est
# « restreint » (son équipe et les pilotes au-dessus) sauf ces projets ouverts à tous les agents,
# qui les concernent tous ou que la communication relaie.
OPEN = {
    "Messagerie et agendas",
    "Wi-Fi des bâtiments communaux",
    "Rénovation énergétique des écoles",
    "Pistes cyclables",
    "Réservation des repas en ligne",
}
VISIBILITY = {
    "Portail citoyen": Visibility.restricted,  # équipe Applications et pilotes
    "Requalification de l'avenue": Visibility.confidential,  # négociations foncières
}
# Entreprise à qui sont confiées les tâches « prestataire » de chaque projet (0.1.2) : un marché
# par métier, comme dans une commune (allotissement). None : le projet est mené en interne.
VENDOR_OF = {
    "Messagerie et agendas": "Hexa Réseaux",
    "Renouvellement des postes": "Hexa Réseaux",
    "Wi-Fi des bâtiments communaux": "Hexa Réseaux",
    "Caméras du centre-ville": "Vigie Sécurité",
    "Centre de supervision": "Vigie Sécurité",
    "Raccordement fibre des caméras": "Hexa Réseaux",
    "Sauvegardes et plan de reprise": "Hexa Réseaux",
    "Authentification multifacteur": "Hexa Réseaux",
    "Gouvernance et analyse des risques": None,
    "Sensibilisation des agents": None,
    "Écrans numériques en classe": "Numéclasse",
    "Groupe scolaire Nord": "BTP Littoral",
    "Groupe scolaire Centre": "BTP Littoral",
    "Groupe scolaire Sud": "BTP Littoral",
    "Mise en accessibilité des bâtiments": "BTP Littoral",
    "Cuisine centrale": "BTP Littoral",
    "Toiture du gymnase": "Couvertures du Midi",
    "Requalification de l'avenue": "Routes et Réseaux du Sud",
    "Pistes cyclables": "Routes et Réseaux du Sud",
    "Éclairage public LED": "Sud Lumière",
    "Sécurisation des écoles": "Vigie Sécurité",
}


def demo_email(login: str) -> str:
    domain = _domain.get()
    if "@" not in login:
        return f"{login}@{domain}"
    if domain == DEMO_DOMAIN:
        return login
    # Prestataire d'un jeu de prospect : pas d'adresse à sa vraie entreprise, ni de doublon
    person, company = login.split("@")
    return f"{person}@{company.split('.')[0]}.{domain}"


def _users_by_name(session: Session, tenant: Tenant) -> dict[str, User]:
    """Les personnes de cette organisation : plusieurs jeux peuvent porter les mêmes noms."""
    members = select(Membership.user_id).where(Membership.tenant_id == tenant.id)
    return {u.name: u for u in session.scalars(select(User).where(User.id.in_(members)))}


def reference_emails() -> set[str]:
    """Adresses des personnes de la graine (les deux démonstrations) : seules proposées comme
    profils à la connexion. Les comptes créés par les visiteurs ou par le parcours de démarrage
    restent utilisables par lien, mais n'apparaissent pas dans la liste (audit du 30 octobre,
    A07). Calculé depuis la graine : aucune colonne à ajouter."""
    from app.core.extensions import REGISTRY
    from demo.seed_company import emails as company_emails
    from demo.seed_team import DOMAIN as TEAM_DOMAIN
    from demo.seed_team import PEOPLE as TEAM_PEOPLE
    from demo.seed_workshop import emails as workshop_emails

    # Version Pro : profils des jeux qu'elle ajoute (CCAS de la mutualisation, 0.6.4)
    extra = REGISTRY.hooks.get("demo_emails")
    return (
        {demo_email(p[0]).lower() for p in PEOPLE}
        | {f"{p[0]}@{TEAM_DOMAIN}".lower() for p in TEAM_PEOPLE}
        | company_emails()
        | workshop_emails()
        | (extra() if extra else set())
    )


# Profils recommandés à l'entrée de la démonstration (audit du 30 octobre, A08) : ce que chacun
# permet de voir. Les autres profils de la graine restent sous « Tous les profils ».
RECOMMENDED = {
    demo_email("sophie.garnier"): "Direction et administration : toute l'organisation, la vue "
    "d'ensemble, l'arbitrage et les réglages.",
    demo_email("marc.lefevre"): "Pilote : sa direction, ses alertes et l'arbitrage de capacité.",
    demo_email("julie.bernard"): "Cheffe de projet : ses projets, dont le Portail citoyen mené "
    "en Scrum, leur planning, leurs instances et leur budget.",
    demo_email("thomas.roux"): "Contributeur : ses tâches, leur avancement et ses demandes.",
    # Direction générale et élus : un public de la présentation, au premier plan (audit élu, C20)
    demo_email("helene.vidal"): "Direction générale : tout le portefeuille en lecture, les projets "
    "dont elle est commanditaire et ce qui attend une décision.",
    demo_email("bernard.lacroix"): "Élu : les projets de sa délégation, leur état et leurs "
    "échéances, en lecture.",
    demo_email("isabelle.moreau"): "Élue aux travaux et aux mobilités : ses projets, leur état et "
    "leurs échéances, et le guichet d'urbanisme dont elle est commanditaire.",
    "claire.morel@numerique.demo.setline.fr": "Petite équipe : projets, planning et Kanban, "
    "sans portefeuille ni arbitrage.",
    "camille.morel@atelier.demo.setline.fr": "Petite entreprise : chantiers et demandes des "
    "clients, planning et Kanban, montants hors taxes.",
    "olivier.marchand@entreprise.demo.setline.fr": "Entreprise : portefeuille par filiale, "
    "projets clients avec chiffre d'affaires et marge, temps facturables.",
    # Jumeau anglais (rc.20) : même texte, traduit par l'interface
    "olivier.marchand@en.entreprise.demo.setline.fr": "Entreprise : portefeuille par filiale, "
    "projets clients avec chiffre d'affaires et marge, temps facturables.",
}
COMPANY_KIND = {
    "Hexa Réseaux": CompanyKind.supplier,
    "BTP Littoral": CompanyKind.supplier,
    "Couvertures du Midi": CompanyKind.supplier,
    "Routes et Réseaux du Sud": CompanyKind.supplier,
    "Sud Lumière": CompanyKind.supplier,
    "Vigie Sécurité": CompanyKind.supplier,
    "Numéclasse": CompanyKind.supplier,
    "Azur Conseil": CompanyKind.partner,
}


def seed_crew(session: Session, tenant: Tenant) -> None:
    t = tenant.id
    projects = {p.name: p for p in session.scalars(select(Project).where(Project.tenant_id == t))}
    units = {u.name: u for u in session.scalars(select(OrgUnit).where(OrgUnit.tenant_id == t))}
    teams = {x.name: x for x in session.scalars(select(Team).where(Team.tenant_id == t))}
    companies = {}
    for name, kind in COMPANY_KIND.items():
        companies[name] = Company(tenant_id=t, kind=kind, name=name)
    session.add_all(companies.values())
    session.flush()

    for login, name, title, kind, company, grants, team_names in PEOPLE:
        email = demo_email(login)
        user = session.scalar(select(User).where(User.email == email))
        if user is None:
            user = User(email=email, name=name, title=title)
            session.add(user)
            session.flush()
        session.add(
            Membership(
                tenant_id=t,
                user_id=user.id,
                account_type=kind,
                company_id=companies[company].id if company else None,
                expires_on=None if kind == AccountType.member else shifted(ACCESS_END),
            )
        )
        for scope, target, role in grants:
            scope_id = {
                Scope.tenant: lambda _: None,
                Scope.org_unit: lambda n: units[n].id,
                Scope.project: lambda n: projects[n].id,
            }[scope](target)
            session.add(
                RoleAssignment(
                    tenant_id=t, user_id=user.id, scope=scope, scope_id=scope_id, role=role
                )
            )
            if scope == Scope.project and role == Role.manager:
                projects[target].manager = name
        for team_name in team_names:
            session.add(TeamMember(team_id=teams[team_name].id, user_id=user.id))

    for team_name, project_name, role in TEAM_ROLES:
        session.add(
            RoleAssignment(
                tenant_id=t,
                team_id=teams[team_name].id,
                scope=Scope.project,
                scope_id=projects[project_name].id,
                role=role,
            )
        )
    for project_name, project in projects.items():
        if project.parent_id is None and project_name not in OPEN:
            project.visibility = Visibility.restricted
    for project_name, visibility in VISIBILITY.items():
        projects[project_name].visibility = visibility

    for project in projects.values():
        if project.name not in VENDOR_OF:
            continue
        company = VENDOR_OF[project.name]
        for task in project.tasks:
            if not task.vendor or task.company_id is not None:
                continue
            if company is None:
                task.vendor = False  # mené en interne
            else:
                task.company_id = companies[company].id
    # Sous-projets : le chef de projet du programme ; puis les commanditaires
    users = _users_by_name(session, tenant)
    for project in projects.values():
        if project.parent_id is not None:
            parent = session.get(Project, project.parent_id)
            if parent is not None:
                project.manager = parent.manager
        sponsor = users.get(SPONSORS.get(project.name, ""))
        if sponsor is not None:
            project.sponsor_id = sponsor.id
    # Accord du commanditaire (0.1.2) : activé dans la démonstration, au-delà de 15 jours ou de
    # 10 % ; l'éclairage public, reculé de 21 jours, attend celui d'Isabelle Moreau
    tenant.sponsor_check, tenant.sponsor_days, tenant.sponsor_budget_pct = True, 15, 10
    session.commit()


# --- Arbitrage (lot L5) : capacité des équipes et charge des projets ---

# Capacité mensuelle brute (j/h), avant la réserve de 30 % pour l'activité courante
CAPACITY = {"Infrastructure": 60, "Applications": 50, "Bâtiments": 90, "Vie scolaire": 30}
TEAM_OF_TYPE = {
    "Infrastructure": "Infrastructure",
    "Application": "Applications",
    "Travaux": "Bâtiments",
    "Organisation": "Vie scolaire",
}
# Tâche confiée à une équipe sans rôle sur le projet (D-23 B) : l'équipe Infrastructure prépare
# l'hébergement de la réservation des repas, projet ouvert à tous mais mené par les Applications
FOLLOWED_BY = {"Réservation des repas en ligne": "Infrastructure"}
# Projets suivis en global : équipe et charge mensuelle (j/h)
GLOBAL_LOAD = {"Plan mercredi": ("Vie scolaire", 6), "Pistes cyclables": ("Bâtiments", 14)}


def seed_peak(session: Session, tenant: Tenant) -> None:
    """Équipes de capacité, tâches affectées, profils de charge, puis plan de référence initial."""
    from app.arbitrage.arbitrage import initial_baseline, month_start

    t = tenant.id
    teams = {x.name: x for x in session.scalars(select(Team).where(Team.tenant_id == t))}
    for name, days in CAPACITY.items():
        if name in teams:
            teams[name].monthly_capacity_days = days
            teams[name].reserve_pct = 30
    types = {
        pt.id: pt.name
        for pt in session.scalars(select(ProjectType).where(ProjectType.tenant_id == t))
    }
    for project in session.scalars(select(Project).where(Project.tenant_id == t)):
        # D-23 B (#305) : une tâche confiée à une équipe qui n'a pas la main sur le projet ; ses
        # membres la voient dans « À suivre » de Mon travail, en lecture
        followed = teams.get(FOLLOWED_BY.get(project.name, ""))
        if followed is not None:
            open_tasks = sorted(
                (
                    x
                    for x in project.tasks
                    if x.kind == TaskKind.task and not x.vendor and (x.progress or 0) < 100
                ),
                key=lambda x: x.start_date,
            )
            if open_tasks:
                open_tasks[0].team_id = followed.id
        team = teams.get(TEAM_OF_TYPE.get(types.get(project.type_id), ""))
        if team is None:
            continue
        for task in project.tasks:
            if task.kind == TaskKind.task and not task.vendor and task.team_id is None:
                task.team_id = team.id
        load = GLOBAL_LOAD.get(project.name)
        if load and not project.has_plan and project.start_date and project.end_date:
            month = month_start(project.start_date)
            while month <= project.end_date:
                session.add(
                    LoadProfile(
                        tenant_id=t,
                        project_id=project.id,
                        team_id=teams[load[0]].id,
                        month=month,
                        days=load[1],
                    )
                )
                month = (month + timedelta(days=32)).replace(day=1)
    session.flush()
    initial_baseline(session, t, date.today(), "Jeu de démonstration")
    session.commit()


# --- Demandes (lot L6b) ---

# (demandeur, titre, besoin, bénéfices, direction, portefeuille, type, thème, urgence,
#  statut, notes par critère dans l'ordre, estimation (k€, équipe, j/h par mois, mois), décision)
REQUESTS = [
    (
        "Nadia Haddad",
        "Application de signalement sur la voirie",
        "Les habitants signalent les nids-de-poule, dépôts sauvages et lampadaires en panne par "
        "téléphone ou courriel ; rien n'est suivi ni géolocalisé et personne ne sait où en est "
        "son signalement.",
        "Délais d'intervention mesurés, habitants informés, moins d'appels à l'accueil.",
        "Services techniques",
        "esp",
        "Application",
        "Mobilité",
        Urgency.normal,
        RequestStatus.review,
        [4, 2, 3],
        (45, "Applications", 5, 4),
        None,
    ),
    (
        "Thomas Roux",
        "Climatisation de la salle serveurs",
        "La salle serveurs de l'hôtel de ville a dépassé 32 °C trois fois cet été ; un "
        "climatiseur est tombé en panne et l'autre a quinze ans.",
        "Continuité de service de tous les logiciels métier ; garantie constructeur préservée.",
        "Systèmes d'information",
        "num",
        "Infrastructure",
        "Numérique",
        Urgency.critical,
        RequestStatus.arbitration,
        [3, 5, 3, 5, 4],
        (120, "Infrastructure", 8, 4),
        None,
    ),
    (
        None,
        "Végétalisation des cours d'école",
        "Les cours des écoles Jean-Jaurès et Pagnol atteignent 45 °C au sol en juin. Les parents "
        "d'élèves demandent des arbres, des sols perméables et des zones d'ombre.",
        "Confort d'été des enfants, gestion des eaux de pluie, cours ouvertes au quartier.",
        "Éducation, jeunesse, restauration",
        "pat",
        "Travaux",
        "Bâtiments",
        Urgency.high,
        RequestStatus.submitted,
        [],
        None,
        None,
    ),
    (
        "Julie Bernard",
        "Billetterie en ligne du centre culturel",
        "Les spectacles se réservent par téléphone et se paient sur place ; les annulations ne "
        "sont pas suivies.",
        "Réservation et paiement en ligne, jauges suivies, moins de places perdues.",
        "Systèmes d'information",
        None,
        "Application",
        "Numérique",
        Urgency.low,
        RequestStatus.on_hold,
        [3, 1, 2],
        None,
        "En attente du choix du futur logiciel de la médiathèque, qui propose une billetterie.",
    ),
    (
        "Nadia Haddad",
        "Gestion des salles municipales",
        "Les associations réservent les salles par courriel et tableur ; doubles réservations et "
        "clés non rendues sont fréquentes.",
        "Planning partagé, réservation en ligne pour les associations, états des lieux suivis.",
        "Systèmes d'information",
        "num",
        "Application",
        "Numérique",
        Urgency.normal,
        RequestStatus.accepted,
        [4, 2, 4, 3, 4],
        (60, "Applications", 6, 5),
        "Acceptée au comité du numérique : à lancer au premier trimestre.",
    ),
    (
        "Antoine Pagès",
        "Bornes de recharge pour véhicules électriques",
        "Installer des bornes sur les parkings de la mairie et du centre-ville.",
        None,
        "Services techniques",
        "esp",
        "Travaux",
        "Mobilité",
        Urgency.normal,
        RequestStatus.rejected,
        [3, 1, 2, 1, 2],
        None,
        "Compétence de la métropole, qui déploie son propre réseau de bornes : demande transmise.",
    ),
]


def seed_lineup(session: Session, tenant: Tenant) -> None:
    from app.requests.lineup import seed_criteria

    t = tenant.id
    seed_criteria(session, t)
    session.flush()
    criteria = list(
        session.scalars(
            select(RequestCriterion)
            .where(RequestCriterion.tenant_id == t)
            .order_by(RequestCriterion.sort_order)
        )
    )
    users = _users_by_name(session, tenant)
    units = {u.name: u for u in session.scalars(select(OrgUnit).where(OrgUnit.tenant_id == t))}
    portfolios = {
        p.name: p for p in session.scalars(select(Portfolio).where(Portfolio.tenant_id == t))
    }
    pf_names = {key: name.format(year=demo_year()) for _, pfs, _ in DIRECTIONS for key, name in pfs}
    types = {
        x.name: x for x in session.scalars(select(ProjectType).where(ProjectType.tenant_id == t))
    }
    themes = {x.name: x for x in session.scalars(select(Theme).where(Theme.tenant_id == t))}
    teams = {x.name: x for x in session.scalars(select(Team).where(Team.tenant_id == t))}
    instructor = {"esp": "Marc Lefèvre", "pat": "Marc Lefèvre"}
    for number, row in enumerate(REQUESTS, start=1):
        who, title, need, benefits, unit, pf, kind, theme, urgency, state, notes, est, note = row
        user = users.get(who) if who else None
        r = Request(
            tenant_id=t,
            number=number,
            title=title,
            need=need,
            benefits=benefits,
            requester_id=user.id if user else None,
            requester_name=who or "École Jean-Jaurès (direction)",
            org_unit_id=units[unit].id,
            portfolio_id=portfolios[pf_names[pf]].id if pf else None,
            type_id=types[kind].id,
            theme_id=themes[theme].id,
            urgency=urgency,
            status=state,
            decision_note=note,
        )
        if est:
            budget, team, days, months = est
            r.estimate_budget = budget * 1000
            r.estimate_team_id = teams[team].id
            r.estimate_days_per_month, r.estimate_months = days, months
            # Préprojet : démarrage souhaité au-delà de l'année des projets en cours ; une
            # obligation de sécurité, dans les mois qui viennent (audit DSI, C9)
            r.desired_date = shifted(date(2028 + number % 3, 1 + (number * 4) % 12, 1))
            if urgency == Urgency.critical:
                soon = date.today() + timedelta(days=120)
                r.desired_date = date(soon.year, soon.month, 1)
        r.scores = [RequestScore(criterion_id=criteria[i].id, value=v) for i, v in enumerate(notes)]
        by = instructor.get(pf, "Sophie Garnier")
        events = [RequestEvent(author=r.requester_name, status=RequestStatus.submitted)]
        if state != RequestStatus.submitted:
            events.append(RequestEvent(author=by, status=RequestStatus.review))
        if state not in (RequestStatus.submitted, RequestStatus.review):
            events.append(RequestEvent(author=by, status=state, comment=note))
        # Une histoire étalée sur quelques semaines, la plus ancienne demande en premier
        start = datetime.now(UTC) - timedelta(days=60 - 8 * number)
        r.created_at = start
        for i, event in enumerate(events):
            event.created_at = start + timedelta(days=4 * i, hours=i)
        r.updated_at = events[-1].created_at
        r.events = events
        session.add(r)
    session.commit()


# Demandes acceptées devenues projets : le fil du travail part de la demande (lot CS)
# (projet, demandeur, titre, besoin, décision)
ORIGINS = [
    (
        "Messagerie et agendas",
        "Julie Bernard",
        "Remplacer la messagerie historique",
        "Le contrat Microsoft 365 arrive à échéance et son prix augmente ; la commune veut une "
        "messagerie et des agendas hébergés en France, accessibles depuis un téléphone.",
        "Acceptée au comité du numérique : devient le projet « Messagerie et agendas ».",
    ),
    (
        "Wi-Fi des bâtiments communaux",
        # Référent métier en exemple (N41, rejeu du 18/11) : il a demandé le Wi-Fi pour ses
        # écoles et contribue au projet (rôle contributeur, voir PEOPLE)
        "Romain Garcia",
        "Wi-Fi dans les écoles et les salles municipales",
        "Les classes mobiles et les associations n'ont pas de réseau fiable dans les bâtiments.",
        "Acceptée : regroupée avec le Wi-Fi des autres bâtiments communaux.",
    ),
    (
        "Création de l'intranet",
        "Nadia Haddad",
        "Un intranet pour informer les agents",
        "Les notes de service partent par courriel et se perdent ; les agents de terrain n'ont "
        "ni annuaire à jour ni accès aux formulaires RH.",
        "Acceptée au comité du numérique : devient le projet « Création de l'intranet », mené "
        "en Scrum.",
    ),
]


#: Notes des demandes d'origine (mêmes critères que `lineup.DEFAULT_CRITERIA`) : la matrice de
#: priorisation du portefeuille (lot EB, rc.12) place ces projets par la valeur de leur demande
ORIGIN_NOTES = {
    "Messagerie et agendas": [4, 5, 4, 4, 2],
    "Wi-Fi des bâtiments communaux": [4, 3, 3, 3, 4],
    "Création de l'intranet": [3, 1, 3, 2, 3],
}


def seed_origins(session: Session, tenant: Tenant) -> None:
    t = tenant.id
    criteria = list(
        session.scalars(
            select(RequestCriterion)
            .where(RequestCriterion.tenant_id == t)
            .order_by(RequestCriterion.sort_order)
        )
    )
    projects = {p.name: p for p in session.scalars(select(Project).where(Project.tenant_id == t))}
    users = _users_by_name(session, tenant)
    # Seules les demandes d'origine déjà là comptent : une autre demande rattachée n'en tient pas
    # lieu (retour de la rc.5, #93)
    present = set(
        session.execute(
            select(Request.project_id, Request.title).where(Request.tenant_id == t)
        ).tuples()
    )
    number = max(session.scalars(select(Request.number).where(Request.tenant_id == t)), default=0)
    start = datetime.now(UTC) - timedelta(days=200)
    for name, who, title, need, note in ORIGINS:
        project = projects.get(name)
        if project is None or (project.id, title) in present:
            continue
        portfolio = session.get(Portfolio, project.portfolio_id) if project.portfolio_id else None
        number += 1
        user = users.get(who)
        r = Request(
            tenant_id=t,
            number=number,
            title=title,
            need=need,
            requester_id=user.id if user else None,
            requester_name=who,
            org_unit_id=portfolio.org_unit_id if portfolio else None,
            portfolio_id=project.portfolio_id,
            type_id=project.type_id,
            theme_id=next((x.theme_id for x in project.themes if x.is_primary), None),
            urgency=Urgency.normal,
            status=RequestStatus.accepted,
            decision_note=note,
            project_id=project.id,
        )
        r.created_at = start
        r.events = [
            RequestEvent(author=who, status=RequestStatus.submitted, created_at=start),
            RequestEvent(
                author="Julie Bernard",
                status=RequestStatus.accepted,
                comment=note,
                created_at=start + timedelta(days=21),
            ),
        ]
        r.updated_at = start + timedelta(days=21)
        notes = ORIGIN_NOTES.get(name, [])
        r.scores = [
            RequestScore(criterion_id=c.id, value=v) for c, v in zip(criteria, notes, strict=False)
        ]
        session.add(r)
    session.commit()


# --- Bénéfices attendus et résultat (lot EC, rc.12) ---

#: Sous-projet clos de la démonstration : livré, adopté, résultat mesuré
CLOSED_DEMO = "Raccordement fibre des caméras"

#: (projet, titre de la demande d'origine ou vide, bénéfices :
#:  (libellé, indicateur, unité, départ, cible, date cible, obtenu, date de mesure, commentaire))
BENEFITS = [
    (
        "Messagerie et agendas",
        "Remplacer la messagerie historique",
        [
            (
                "Messagerie et agenda accessibles depuis un téléphone",
                "Agents équipés d'un accès mobile",
                "%",
                0,
                80,
                (9, 30),
                None,
                None,
                None,
            ),
            (
                "Moins d'incidents de messagerie au support",
                "Tickets messagerie par mois",
                "tickets/mois",
                45,
                15,
                (12, 31),
                None,
                None,
                None,
            ),
        ],
    ),
    (
        "Création de l'intranet",
        "Un intranet pour informer les agents",
        [
            (
                "Les agents de terrain lisent l'information interne",
                "Agents de terrain connectés chaque semaine",
                "%",
                0,
                60,
                (12, 31),
                None,
                None,
                None,
            ),
            (
                "Moins de notes de service par courriel",
                "Notes envoyées à tous par courriel",
                "notes/mois",
                30,
                5,
                (12, 31),
                None,
                None,
                None,
            ),
        ],
    ),
    (
        CLOSED_DEMO,
        None,
        [
            (
                "Images des caméras toujours disponibles",
                "Disponibilité des flux au centre de supervision, sur un mois",
                "%",
                92,
                98,
                (4, 30),
                99.4,
                (4, 28),
                "Mesure d'avril : deux coupures courtes, contre une douzaine avec la radio.",
            ),
            (
                "Coût des liaisons louées",
                "Abonnements opérateurs",
                "€/an",
                18000,
                6000,
                (4, 30),
                7200,
                (4, 28),
                "Deux sites restent en liaison louée jusqu'à la fin du contrat opérateur, en juin.",
            ),
            (
                "Images transmises plus vite à la police municipale",
                "Délai moyen de transmission d'une séquence",
                "minutes",
                30,
                5,
                (6, 30),
                None,
                None,
                None,
            ),
        ],
    ),
]


def _closed_demo_project(session: Session, tenant: Tenant) -> Project | None:
    """Le sous-projet clos de la phase 2 de vidéoprotection, créé s'il manque : sans budget ni
    planning (les totaux et la charge de la démonstration ne changent pas)."""
    from app.models import Adoption, Delivery, ProjectStatus

    t = tenant.id
    existing = session.scalar(
        select(Project).where(Project.tenant_id == t, Project.name == CLOSED_DEMO)
    )
    if existing is not None:
        return existing
    parent = session.scalar(
        select(Project).where(Project.tenant_id == t, Project.name == "Vidéoprotection, phase 2")
    )
    if parent is None:
        return None
    start, _ = _months((3, 3))
    _, end = _months((4, 4))
    child = Project(
        tenant_id=t,
        portfolio_id=parent.portfolio_id,
        parent_id=parent.id,
        type_id=parent.type_id,
        kind=ProjectKind.subproject,
        method=parent.method,
        status=ProjectStatus.done,
        name=CLOSED_DEMO,
        objective="Remplacer les liaisons radio et louées des caméras par la fibre communale.",
        manager=parent.manager,
        weather=Weather.calm,
        progress=100,
        # Coût connu (audit 0.1.9) : l'écran des bénéfices calcule un retour sur investissement
        budget_planned=45_000,
        budget_committed=43_000,
        budget_spent=43_000,
        start_date=start,
        end_date=end,
        outcome_delivered=Delivery.yes,
        outcome_adopted=Adoption.yes,
        outcome_note="Fibre posée sur les douze sites ; le centre de supervision ne passe plus "
        "par les liaisons radio. Reste deux liaisons louées jusqu'en juin.",
        outcome_on=shifted(date(2027, 4, 28)),
    )
    child.themes = [
        ProjectTheme(theme_id=x.theme_id, is_primary=x.is_primary) for x in parent.themes
    ]
    session.add(child)
    session.flush()
    return child


#: Retour sur investissement (lot RB, rc.21) : nature des bénéfices de la démonstration ; pour un
#: financier, gain par an prévu et mesuré, et durée du gain
BENEFIT_ROI = {
    "Messagerie et agenda accessibles depuis un téléphone": ("functional", None, None, None),
    "Moins d'incidents de messagerie au support": ("quality", None, None, None),
    "Les agents de terrain lisent l'information interne": ("functional", None, None, None),
    "Moins de notes de service par courriel": ("quality", None, None, None),
    "Images des caméras toujours disponibles": ("quality", None, None, None),
    # 18 000 €/an de liaisons louées, 6 000 visés : 12 000 de gain par an, 10 800 mesurés
    "Coût des liaisons louées": ("financial", 12000.0, 10800.0, 8),
    "Images transmises plus vite à la police municipale": ("risk", None, None, None),
}


def _benefit_roi(session: Session, tenant_id) -> None:
    """Nature et gain des bénéfices de la démonstration ; ne remplit qu'une nature vide, et
    seulement dans une organisation de démonstration (jamais de vraies données)."""
    from app.models import Benefit

    tenant = session.get(Tenant, tenant_id)
    if tenant is None or not tenant.is_demo:
        return
    for b in session.scalars(select(Benefit).where(Benefit.tenant_id == tenant_id)):
        if b.nature is None and b.label in BENEFIT_ROI:
            b.nature, b.annual_value, b.annual_value_actual, b.value_years = BENEFIT_ROI[b.label]


def seed_benefits(session: Session, tenant: Tenant) -> None:
    from app.models import Benefit

    t = tenant.id
    if session.scalars(select(Benefit).where(Benefit.tenant_id == t)).first() is not None:
        _benefit_roi(session, t)
        session.commit()
        return
    _closed_demo_project(session, tenant)
    projects = {p.name: p for p in session.scalars(select(Project).where(Project.tenant_id == t))}
    for name, origin, rows in BENEFITS:
        project = projects.get(name)
        if project is None:
            continue
        request = (
            session.scalar(
                select(Request).where(
                    Request.tenant_id == t,
                    Request.project_id == project.id,
                    Request.title == origin,
                )
            )
            if origin
            else None
        )
        for i, row in enumerate(rows):
            label, indicator, unit, base, target, due, actual, measured, comment = row
            session.add(
                Benefit(
                    tenant_id=t,
                    project_id=project.id,
                    request_id=request.id if request else None,
                    label=label,
                    indicator=indicator,
                    unit=unit,
                    baseline=base,
                    target=target,
                    target_date=shifted(date(2027, *due)),
                    actual=actual,
                    measured_on=shifted(date(2027, *measured)) if measured else None,
                    comment=comment,
                    sort_order=i,
                )
            )
    # Bénéfice attendu de la demande D-2, notée en priorisation (audit DSI, C9)
    clim = session.scalar(
        select(Request).where(
            Request.tenant_id == t, Request.title == "Climatisation de la salle serveurs"
        )
    )
    if clim is not None:
        session.add(
            Benefit(
                tenant_id=t,
                request_id=clim.id,
                label="Aucun arrêt des logiciels métier dû à la chaleur",
                indicator="Arrêts de service liés à la température de la salle",
                unit="arrêts/an",
                baseline=3,
                target=0,
                target_date=date.today() + timedelta(days=365),
                nature="risk",
                sort_order=0,
            )
        )
    session.flush()
    _benefit_roi(session, t)
    session.commit()


# --- Instances (lot L8) : un Copil tenu, deux séances à venir ---


def seed_instances(session: Session, tenant: Tenant) -> None:
    from app.governance.instances import support_full_raw

    t = tenant.id
    now = datetime.now(UTC).replace(minute=0, second=0, microsecond=0)
    users = _users_by_name(session, tenant)
    projects = {p.name: p for p in session.scalars(select(Project).where(Project.tenant_id == t))}
    m365 = projects["Messagerie et agendas"]
    schools = projects.get("Rénovation énergétique des écoles")

    def people(names, guests=()):
        out = [MeetingParticipant(user_id=users[n].id, name=n) for n in names if n in users]
        return out + [MeetingParticipant(name=g) for g in guests]

    held = now - timedelta(days=21)
    copil = Meeting(
        tenant_id=t,
        project_id=m365.id,
        kind=MeetingKind.copil,
        title="Copil · Messagerie et agendas",
        scheduled_at=held.replace(hour=14),
        location="Salle du conseil",
        status=MeetingStatus.closed,
        agenda=[
            {"title": "Météo et avancement", "kind": "point"},
            {"title": "Bilan du pilote", "kind": "point"},
            {"title": "Budget : prévu et engagé", "kind": "point"},
            {"title": "Date de bascule de la messagerie", "kind": "decision"},
        ],
        summary="Le pilote auprès de 40 agents est concluant : messagerie et agendas adoptés, deux "
        "incidents d'authentification résolus. Le comité valide la généralisation par vagues et "
        "fixe la bascule de la messagerie. Point d'attention : la formation des agents de terrain.",
        closed_by="Julie Bernard",
        created_by="Julie Bernard",
    )
    copil.participants = people(
        ["Sophie Garnier", "Julie Bernard", "Thomas Roux"], ["M. Benali (Hexa Réseaux)"]
    )
    for p in copil.participants:
        p.present = True
    copil.notes = [
        MeetingNote(
            text="Pilote : 40 agents, 85 % utilisent BlueMind chaque jour après trois semaines.",
            sort_order=10,
        ),
        MeetingNote(
            text="Deux incidents d'authentification, corrigés par Hexa Réseaux.", sort_order=20
        ),
    ]
    session.add(copil)
    session.flush()
    copil.snapshot = support_full_raw(session, m365, copil, held.date())
    copil.frozen_at = copil.scheduled_at
    copil.closed_at = copil.scheduled_at + timedelta(days=1)
    for text in (
        f"La messagerie bascule le week-end du {french_day(shifted(date(2027, 3, 13)))}.",
        "La généralisation se fait en trois vagues : services centraux, écoles, "
        "services techniques.",
    ):
        session.add(
            Decision(
                tenant_id=t,
                project_id=m365.id,
                meeting_id=copil.id,
                text=text,
                decided_on=copil.scheduled_at.date(),
                author="Julie Bernard",
            )
        )
    for text, owner, days in (
        ("Planifier les sessions de formation des agents de terrain", "Julie Bernard", -4),
        ("Préparer la communication aux agents avant la bascule", "Nadia Haddad", 10),
        ("Vérifier les licences des comptes partagés", "Thomas Roux", 18),
    ):
        user = users.get(owner)
        session.add(
            Action(
                tenant_id=t,
                project_id=m365.id,
                meeting_id=copil.id,
                text=text,
                owner_id=user.id if user else None,
                owner_name=owner,
                due_date=(now + timedelta(days=days)).date(),
            )
        )

    coproj = Meeting(
        tenant_id=t,
        project_id=m365.id,
        kind=MeetingKind.coproj,
        title="Coproj · Messagerie et agendas",
        scheduled_at=next_working_day(now + timedelta(days=5)).replace(hour=10),
        location="Visio",
        agenda=[
            {"title": "Météo et avancement", "kind": "point"},
            {"title": "Suivi des actions du Copil", "kind": "point"},
            {"title": "Calendrier des vagues de généralisation", "kind": "decision"},
        ],
        created_by="Julie Bernard",
    )
    coproj.participants = people(["Julie Bernard", "Thomas Roux", "Sophie Garnier"])
    session.add(coproj)
    if schools is not None:
        copil2 = Meeting(
            tenant_id=t,
            project_id=schools.id,
            kind=MeetingKind.copil,
            title="Copil · Rénovation énergétique des écoles",
            scheduled_at=next_working_day(now + timedelta(days=10)).replace(hour=17),
            location="Mairie annexe",
            agenda=[
                {"title": "Météo et avancement des trois groupes scolaires", "kind": "point"},
                {"title": "Date de réception menacée au groupe scolaire Sud", "kind": "point"},
                {"title": "Renfort ou décalage du chantier Sud", "kind": "decision"},
            ],
            created_by="Marc Lefèvre",
        )
        copil2.participants = people(["Marc Lefèvre", "Romain Garcia", "Bernard Lacroix"])
        session.add(copil2)
    session.commit()


# --- Agilité (lot L9) : le Portail citoyen en Scrum, à côté des projets en V ---

# Épics du portail (lot BD) : titre de story → épic
AGILE_EPICS = {
    "Compte citoyen": ("FranceConnect", "Consulter mes démarches", "changement d'adresse"),
    "Paiements en ligne": ("cantine", "facture d'eau", "paiement"),
    "Démarches et rendez-vous": (
        "état civil",
        "Suivre l'avancement",
        "passeport",
        "rappel",
        "centre de loisirs",
        "Réserver une salle",
    ),
    "Signalements": ("voirie", "photo", "alertes de travaux"),
}
AGILE_TASKS = {
    "Accessibilité RGAA du parcours de paiement": [
        ("Audit automatique des pages de paiement", 0, "done"),
        ("Contrastes et focus clavier", 0, "doing"),
        ("Bouton « payer » lisible au lecteur d'écran", 1, "todo"),
        ("Recette avec un utilisateur non voyant", 0, "todo"),
    ],
    "Statistiques de fréquentation pour la communication": [
        ("Choisir les indicateurs avec la communication", 0, "todo"),
        ("Export mensuel", 0, "todo"),
    ],
}
#: Type et blocage de quelques éléments de la démo (E25, E27), sans changer leurs points
AGILE_KIND = {"Accessibilité RGAA du parcours de paiement": "tech"}
AGILE_BLOCKED = {
    "Statistiques de fréquentation pour la communication": (
        "Accès aux journaux du portail demandé à l'hébergeur, sans réponse"
    ),
}

AGILE_BACKLOG = [
    # (titre, points, sprint (1 à 4, 0 = backlog), statut)
    ("Se connecter avec FranceConnect", 5, 1, "done"),
    ("Consulter les horaires des services", 3, 1, "done"),
    ("Payer la cantine en ligne", 8, 1, "done"),
    ("Recevoir un accusé de réception par courriel", 2, 1, "done"),
    ("Demander un acte d'état civil", 8, 2, "done"),
    ("Suivre l'avancement de ma demande", 5, 2, "done"),
    ("Prendre rendez-vous pour un passeport", 8, 2, "done"),
    ("Signaler un problème sur la voirie", 5, 3, "done"),
    ("Joindre une photo à un signalement", 3, 3, "done"),
    ("Inscrire mon enfant au centre de loisirs", 8, 3, "done"),
    ("Tableau de bord des demandes pour les agents", 5, 3, "done"),
    ("Réserver une salle municipale", 8, 4, "done"),
    ("Recevoir un rappel avant mon rendez-vous", 3, 4, "done"),
    ("Accessibilité RGAA du parcours de paiement", 5, 4, "doing"),
    ("Statistiques de fréquentation pour la communication", 3, 4, "todo"),
    ("S'abonner aux alertes de travaux de mon quartier", 5, 0, "todo"),
    ("Déclarer un changement d'adresse", 5, 0, "todo"),
    ("Payer une facture d'eau", 8, 0, "todo"),
    ("Consulter mes démarches passées", 3, 0, "todo"),
    # Reste à faire jusqu'en mars : sans lui, le projet paraîtrait fini aux trois quarts (audit
    # Scrum du 12 novembre)
    ("Demander une place en crèche", 8, 0, "todo"),
    ("Payer les activités périscolaires", 8, 0, "todo"),
    ("S'inscrire sur les listes électorales", 5, 0, "todo"),
    ("Carte des équipements municipaux", 5, 0, "todo"),
    ("Notifications sur téléphone", 8, 0, "todo"),
    ("Délais de traitement par service", 5, 0, "todo"),
    ("Espace des associations", 8, 0, "todo"),
    ("Avis des usagers après une démarche", 3, 0, "todo"),
    ("Archivage électronique des démarches", 8, 0, "todo"),
    ("Version anglaise des pages d'accueil", None, 0, "todo"),
    ("Messagerie avec les agents", None, 0, "todo"),
]


def seed_agile(session: Session, tenant: Tenant) -> None:
    from app.agile.agile import default_definitions

    t = tenant.id
    project = session.scalar(
        select(Project).where(Project.tenant_id == t, Project.name == "Portail citoyen")
    )
    if project is None:
        return
    defs = default_definitions()
    project.agile = defs
    dor = [c["id"] for c in defs["dor"]]
    dod = [c["id"] for c in defs["dod"]]
    today = date.today()
    # Sprints de deux semaines ; un Lull d'une semaine avant le sprint en cours
    spans = [(-63, -50), (-49, -36), (-35, -22), (-14, 0)]
    sprints = []
    for i, (a, b) in enumerate(spans, start=1):
        sprints.append(
            Sprint(
                tenant_id=t,
                project_id=project.id,
                kind=SprintKind.sprint,
                name=f"Sprint {i}",
                goal=[
                    "Premières démarches en ligne, connexion sécurisée",
                    "État civil et rendez-vous",
                    "Signalements et inscriptions",
                    "Réservations et accessibilité",
                ][i - 1],
                start_date=today + timedelta(days=a),
                end_date=today + timedelta(days=b + (7 if i == 4 else 0)),
                status=SprintStatus.active if i == 4 else SprintStatus.closed,
            )
        )
    lull = Sprint(
        tenant_id=t,
        project_id=project.id,
        kind=SprintKind.lull,
        name="Inter-sprint",
        notes="Finaliser la mise en production du lot 3, préparer le sprint 4 avec les services, "
        "formation RGAA de l'équipe, traitement des demandes du support.",
        start_date=today - timedelta(days=21),
        end_date=today - timedelta(days=15),
        status=SprintStatus.closed,
    )
    kickoff = Sprint(
        tenant_id=t,
        project_id=project.id,
        kind=SprintKind.kickoff,
        name="Amorçage",
        notes="Cadrage et recueil des besoins avec les services, maquettes, socle technique.",
        start_date=today - timedelta(days=77),
        end_date=today - timedelta(days=64),
        status=SprintStatus.closed,
    )
    session.add_all([kickoff, *sprints, lull])
    session.flush()
    # Lot CD : un projet Scrum n'a pas de phases ; des jalons de livraison entre les sprints
    # Sa charge pour Peak devient un profil mensuel de l'équipe (ce que portaient ses tâches)
    from app.arbitrage.arbitrage import add_months, month_start, task_profile
    from app.planning.schedule import remove_task

    base = month_start(today)
    apps = session.scalar(select(Team).where(Team.tenant_id == t, Team.name == "Applications"))
    for x in project.tasks:
        if x.kind == TaskKind.task and not x.vendor and x.team_id is None and apps:
            x.team_id = apps.id
    for team_id, months in task_profile(project, base, today, 0).items():
        for k, days_ in enumerate(months):
            if days_:
                session.add(
                    LoadProfile(
                        tenant_id=t,
                        project_id=project.id,
                        team_id=uuid.UUID(team_id),
                        month=add_months(base, k),
                        days=round(days_, 1),
                    )
                )
    # Les éléments d'une phase d'abord : la base supprimerait sinon les enfants en cascade
    for item in sorted(project.tasks, key=lambda x: x.parent_id is None):
        if item in project.tasks:
            remove_task(project, item)
    session.flush()
    releases = {}
    for key, name, day, kind in (
        ("demo", "Démonstration aux services", sprints[1].end_date, MilestoneKind.internal),
        ("mvp", "MVP en ligne", sprints[3].end_date, MilestoneKind.internal),
        (
            "final",
            "Mise en ligne complète",
            project.end_date or today + timedelta(days=63),
            MilestoneKind.contractual,
        ),
    ):
        releases[key] = Task(
            tenant_id=t,
            project_id=project.id,
            kind=TaskKind.milestone,
            name=name,
            start_date=day,
            end_date=day,
            milestone_kind=kind,
            due_date=day if kind != MilestoneKind.internal else None,
            done=day < today,
            progress=100 if day < today else 0,
            sort_order=len(releases) * 10,
        )
        project.tasks.append(releases[key])
    session.flush()
    rank = 0
    for title, points, number, state in AGILE_BACKLOG:
        rank += 1
        sprint = sprints[number - 1] if number else None
        created = datetime.combine(
            (sprint.start_date if sprint else today) - timedelta(days=10), datetime.min.time(), UTC
        )
        story = Story(
            tenant_id=t,
            project_id=project.id,
            sprint_id=sprint.id if sprint else None,
            title=title,
            points=points,
            rank=rank,
            status=StoryStatus(state),
            owner_name="Julie Bernard" if state == "doing" else None,
            dor_checked=dor if points else dor[:2],
            dod_checked=dod if state == "done" else dod[:2] if state == "doing" else [],
            kind=AGILE_KIND.get(title, "story"),
            blocked_reason=AGILE_BLOCKED.get(title),
            created_at=created,
        )
        events = []
        if sprint and state in ("doing", "done"):
            start = sprint.start_date + timedelta(days=(rank * 2) % 5)
            story.started_at = datetime.combine(start, datetime.min.time(), UTC)
            events.append(StoryEvent(at=story.started_at, status=StoryStatus.doing))
        if sprint and state == "done":
            span = (min(sprint.end_date, today) - sprint.start_date).days
            done_day = sprint.start_date + timedelta(days=min(span, 3 + (rank * 3) % max(span, 1)))
            story.done_at = datetime.combine(done_day, datetime.min.time(), UTC) + timedelta(
                hours=16
            )
            events.append(StoryEvent(at=story.done_at, status=StoryStatus.done))
        story.events = events
        session.add(story)
    session.flush()
    epics = {}
    target = {
        "Compte citoyen": "mvp",
        "Démarches et rendez-vous": "mvp",
        "Paiements en ligne": "final",
        "Signalements": "final",
    }
    for i, name in enumerate(AGILE_EPICS):
        epics[name] = Epic(
            tenant_id=t,
            project_id=project.id,
            name=name,
            rank=(i + 1) * 10,
            release_id=releases[target[name]].id,
        )
        session.add(epics[name])
    session.flush()
    people = _users_by_name(session, tenant)
    lea = people.get("Léa Fabre")
    # Retour du 12 novembre : « Mon plan de charge » de Sophie Garnier était vide. Les tâches de
    # sprint à faire sont portées tour à tour par Yanis Belkacem et elle (recette, validation).
    takers = [u for u in (people.get("Yanis Belkacem"), people.get("Sophie Garnier")) if u]
    turn = 0
    for story in session.scalars(select(Story).where(Story.project_id == project.id)):
        story.epic_id = next(
            (epics[n].id for n, keys in AGILE_EPICS.items() if any(k in story.title for k in keys)),
            None,
        )
        last = None
        for i, (title, depth, state) in enumerate(AGILE_TASKS.get(story.title, [])):
            item = WorkItem(
                tenant_id=t,
                project_id=project.id,
                story_id=story.id,
                parent_id=last.id if depth and last else None,
                title=title,
                status=StoryStatus(state),
                rank=(i + 1) * 10,
                estimate_hours=(4, 6, 3, 8)[i % 4],
            )
            who = lea if state == "doing" else None
            if state == "todo" and takers:
                who = takers[turn % len(takers)]
                turn += 1
            if who is not None:
                item.assignee_id, item.assignee_name = who.id, who.name
            session.add(item)
            session.flush()
            if not depth:
                last = item
    # Engagement et vélocité des sprints clos
    stories = session.scalars(select(Story).where(Story.project_id == project.id)).all()
    for sp in sprints:
        mine = [x for x in stories if x.sprint_id == sp.id]
        sp.committed_points = sum(x.points or 0 for x in mine) + (2 if sp.name == "Sprint 2" else 0)
        if sp.status == SprintStatus.closed:
            sp.done_points = sum(x.points or 0 for x in mine if x.status == StoryStatus.done)
            sp.closed_at = datetime.combine(sp.end_date, datetime.min.time(), UTC)
    # Kanban de démonstration (lot BE) : un backlog à tirer, des limites d'en-cours
    postes = session.scalar(
        select(Project).where(Project.tenant_id == t, Project.name == "Renouvellement des postes")
    )
    if postes is not None:
        postes.board_columns = [
            {"key": "todo", "label": "À tirer", "stage": "todo"},
            {"key": "doing", "label": "En cours", "stage": "doing", "limit": 3},
            {"key": "recette", "label": "En recette", "stage": "doing", "limit": 2},
            {"key": "done", "label": "Terminé", "stage": "done"},
        ]
    users = _users_by_name(session, tenant)
    julie, sophie = users.get("Julie Bernard"), users.get("Sophie Garnier")
    s3 = sprints[2]
    for column, text, who, votes in (
        ("keep", "La démo aux services en fin de sprint", julie, [julie, sophie]),
        ("keep", "Les maquettes validées avant le sprint", sophie, [julie]),
        ("stop", "Les demandes ajoutées en cours de sprint", julie, [julie, sophie]),
        ("start", "Un test d'accessibilité à chaque story", sophie, [sophie]),
    ):
        session.add(
            RetroItem(
                sprint_id=s3.id,
                column=column,
                text=text,
                author_id=who.id if who else None,
                author=who.name if who else None,
                voters=[str(v.id) for v in votes if v],
            )
        )
    # Avancement d'un projet Scrum : points finis sur points (lot CD)
    session.flush()
    total = sum(
        x.points or 0 for x in session.scalars(select(Story).where(Story.project_id == project.id))
    )
    done = sum(
        x.points or 0
        for x in session.scalars(
            select(Story).where(Story.project_id == project.id, Story.status == StoryStatus.done)
        )
    )
    if total:
        project.progress = round(100 * done / total)
    session.commit()


# --- Second projet Scrum (lot DD, 31 octobre) : l'intranet, sans date de fin contractuelle ---
# Un sprint clos (sa vélocité), un sprint en cours et deux sprints à venir, pas encore démarrés :
# de quoi modifier ou ajouter un sprint pendant une démonstration sans toucher au Portail citoyen.

INTRANET = "Création de l'intranet"
INTRANET_OBJECTIVE = (
    "Donner aux agents un intranet unique : actualités de la commune, annuaire, espace RH et "
    "documents de référence, chacun ne voyant que ce qui le concerne."
)
INTRANET_EPICS = {
    # clé : (nom, jalon de livraison visé)
    "socle": ("Socle et droits d'accès", "v1"),
    "news": ("Actualités et vie interne", "v1"),
    "people": ("Annuaire et organisation", "v1"),
    "hr": ("Espace RH", "open"),
    "docs": ("Recherche et gouvernance documentaire", "open"),
}
INTRANET_BACKLOG = [
    # (titre, points, sprint (1 à 4, 0 = backlog), statut, épic, porteur)
    ("Créer le site de communication et sa navigation", 5, 1, "done", "socle", None),
    ("Définir les groupes et les droits d'accès par direction", 5, 1, "done", "socle", None),
    ("Publier une actualité depuis le service communication", 3, 1, "done", "news", None),
    ("Afficher les actualités à la une sur l'accueil", 3, 1, "done", "news", None),
    # Pas finie au sprint 1 : revenue au backlog à la clôture, reprise et finie au sprint 2
    ("Rédiger la charte de gouvernance documentaire", 3, 2, "done", "docs", None),
    ("Annuaire des agents alimenté par l'annuaire de la commune", 8, 2, "doing", "people", "lea"),
    ("Espace RH : notes de service et formulaires", 5, 2, "doing", "hr", "yanis"),
    ("Fiche agent : service, téléphone et photo", 3, 2, "todo", "people", None),
    ("Organigramme des directions et des services", 5, 3, "todo", "people", None),
    ("Recherche unifiée : pages, documents et agents", 8, 3, "todo", "docs", None),
    ("Commenter une actualité", 2, 3, "todo", "news", None),
    ("Plan de classement des documents par direction", 5, 4, "todo", "docs", None),
    ("Agenda des événements internes", 3, 4, "todo", "news", None),
    ("Accessibilité RGAA des pages principales", 5, 4, "todo", "socle", None),
    ("Lien vers les demandes de congés du logiciel RH", 3, 4, "todo", "hr", None),
    ("Archivage et durée de conservation des documents", 5, 0, "todo", "docs", None),
    ("Page d'accueil propre à chaque direction", 5, 0, "todo", "people", None),
    ("Consultation depuis un téléphone pour les agents de terrain", 8, 0, "todo", "socle", None),
    ("Reprise des documents du partage réseau RH", 8, 0, "todo", "hr", None),
    ("Revue annuelle des droits d'accès par les directions", 3, 0, "todo", "socle", None),
    ("Sondages internes", 2, 0, "todo", "news", None),
    ("Statistiques de consultation des pages", None, 0, "todo", "news", None),
]
INTRANET_TASKS = {
    "Annuaire des agents alimenté par l'annuaire de la commune": [
        ("Synchroniser les comptes depuis l'annuaire", "done", "lea"),
        ("Masquer les comptes de service", "doing", "lea"),
        ("Recette avec le service RH", "todo", None),
    ],
    "Espace RH : notes de service et formulaires": [
        ("Bibliothèque des notes de service", "done", "yanis"),
        ("Formulaires en ligne", "doing", "yanis"),
        ("Droits de dépôt réservés aux RH", "todo", None),
    ],
}
INTRANET_SPRINTS = [
    # (nom, objectif, début, fin (jours depuis aujourd'hui), statut)
    ("Sprint 1", "Socle du site, droits d'accès et premières actualités", -21, -8, "closed"),
    ("Sprint 2", "Annuaire des agents et espace RH", -7, 6, "active"),
    ("Sprint 3", "Organigramme et recherche unifiée", 7, 20, "planned"),
    ("Sprint 4", "Classement des documents et accessibilité", 21, 34, "planned"),
]
# Rôles par défaut : la cheffe de projet SI le mène, ses deux développeurs le réalisent ; la
# direction le voit par son rôle d'administratrice. Projet restreint (son équipe et les pilotes
# au-dessus) : un intranet en construction ne regarde pas encore tous les agents. Nadia Haddad,
# qui l'a demandé, reste la lectrice de la démonstration : elle ne le voit pas avant l'ouverture.
INTRANET_ROLES = [
    ("Julie Bernard", Role.manager),
    ("Léa Fabre", Role.contributor),
    ("Yanis Belkacem", Role.contributor),
]
INTRANET_LOAD = ("Applications", 8)  # charge déclarée pour Peak : équipe, j/h par mois


def seed_intranet(session: Session, tenant: Tenant) -> Project | None:
    """Crée le second projet Scrum s'il n'existe pas (garde propre : une démonstration déjà en
    place le reçoit au redémarrage, sans toucher au reste)."""
    from app.agile.agile import default_definitions
    from app.arbitrage.arbitrage import add_months, month_start

    t = tenant.id
    if session.scalar(select(Project).where(Project.tenant_id == t, Project.name == INTRANET)):
        return None
    unit = session.scalar(
        select(OrgUnit).where(OrgUnit.tenant_id == t, OrgUnit.name == "Systèmes d'information")
    )
    portfolio = (
        session.scalars(
            select(Portfolio).where(Portfolio.tenant_id == t, Portfolio.org_unit_id == unit.id)
        ).first()
        if unit
        else None
    )
    kind = session.scalar(
        select(ProjectType).where(ProjectType.tenant_id == t, ProjectType.name == "Application")
    )
    theme = session.scalar(select(Theme).where(Theme.tenant_id == t, Theme.name == "Numérique"))
    if portfolio is None:
        return None
    today = date.today()
    d = lambda n: today + timedelta(days=n)  # noqa: E731
    ranks = select(Project.rank).where(Project.tenant_id == t, Project.rank.is_not(None))
    rank = max(session.scalars(ranks), default=0)
    defs = default_definitions()
    dor = [c["id"] for c in defs["dor"]]
    dod = [c["id"] for c in defs["dod"]]
    project = Project(
        tenant_id=t,
        portfolio_id=portfolio.id,
        type_id=kind.id if kind else None,
        kind=ProjectKind.project,
        method=Method.scrum,
        rank=rank + 1,
        name=INTRANET,
        icon=PROJECT_ICONS[INTRANET],
        objective=INTRANET_OBJECTIVE,
        manager="Julie Bernard",
        weather=Weather.calm,
        budget_planned=48_000,
        budget_committed=18_000,
        # Date de fin indicative : aucun jalon protégé, aucune échéance contractuelle
        start_date=d(-28),
        end_date=d(120),
        visibility=Visibility.restricted,
        agile=defs,
    )
    if theme:
        project.themes = [ProjectTheme(theme_id=theme.id, is_primary=True)]
    session.add(project)
    session.flush()
    users = _users_by_name(session, tenant)
    for name, role in INTRANET_ROLES:
        if name in users:
            session.add(
                RoleAssignment(
                    tenant_id=t,
                    user_id=users[name].id,
                    scope=Scope.project,
                    scope_id=project.id,
                    role=role,
                )
            )
    people = {"lea": users.get("Léa Fabre"), "yanis": users.get("Yanis Belkacem")}
    session.add(
        WeatherReport(
            tenant_id=t,
            project_id=project.id,
            weather=Weather.calm,
            comment="Sprint 1 livré : le socle et les premières actualités sont en ligne pour "
            "les directions pilotes.",
            author="Julie Bernard",
        )
    )

    kickoff = Sprint(
        tenant_id=t,
        project_id=project.id,
        kind=SprintKind.kickoff,
        name="Amorçage",
        notes="Ateliers avec la communication et les RH, choix de l'arborescence, maquettes.",
        start_date=d(-28),
        end_date=d(-22),
        status=SprintStatus.closed,
    )
    sprints = [
        Sprint(
            tenant_id=t,
            project_id=project.id,
            kind=SprintKind.sprint,
            name=name,
            goal=goal,
            start_date=d(a),
            end_date=d(b),
            status=SprintStatus(state),
        )
        for name, goal, a, b, state in INTRANET_SPRINTS
    ]
    session.add_all([kickoff, *sprints])
    session.flush()

    # Jalons de livraison internes : la fin reste indicative
    releases = {}
    for key, name, day in (
        ("v1", "Première version aux directions pilotes", sprints[3].end_date),
        ("open", "Ouverture à tous les agents", project.end_date),
    ):
        releases[key] = Task(
            tenant_id=t,
            project_id=project.id,
            kind=TaskKind.milestone,
            name=name,
            start_date=day,
            end_date=day,
            milestone_kind=MilestoneKind.internal,
            sort_order=len(releases) * 10,
        )
        session.add(releases[key])
    session.flush()
    epics = {}
    for i, (key, (name, release)) in enumerate(INTRANET_EPICS.items()):
        epics[key] = Epic(
            tenant_id=t,
            project_id=project.id,
            name=name,
            rank=(i + 1) * 10,
            release_id=releases[release].id,
        )
        session.add(epics[key])
    session.flush()

    for rank_, (title, points, number, state, epic, owner) in enumerate(INTRANET_BACKLOG, 1):
        sprint = sprints[number - 1] if number else None
        who = people.get(owner) if owner else None
        story = Story(
            tenant_id=t,
            project_id=project.id,
            sprint_id=sprint.id if sprint else None,
            epic_id=epics[epic].id,
            title=title,
            points=points,
            rank=rank_,
            status=StoryStatus(state),
            owner_id=who.id if who else None,
            owner_name=who.name if who else None,
            dor_checked=dor if points else dor[:2],
            dod_checked=dod if state == "done" else dod[:2] if state == "doing" else [],
            created_at=datetime.combine(
                (sprint.start_date if sprint else today) - timedelta(days=7),
                datetime.min.time(),
                UTC,
            ),
        )
        events = []
        if sprint and state in ("doing", "done"):
            started = datetime.combine(
                sprint.start_date + timedelta(days=rank_ % 3), datetime.min.time(), UTC
            )
            story.started_at = started
            events.append(StoryEvent(at=started, status=StoryStatus.doing))
        if sprint and state == "done":
            last = min(sprint.end_date, today - timedelta(days=1))
            done_day = min(sprint.start_date + timedelta(days=4 + rank_ % 6), last)
            story.done_at = datetime.combine(done_day, datetime.min.time(), UTC) + timedelta(
                hours=16
            )
            events.append(StoryEvent(at=story.done_at, status=StoryStatus.done))
        story.events = events
        session.add(story)
        session.flush()
        for i, (item_title, item_state, assignee) in enumerate(INTRANET_TASKS.get(title, [])):
            person = people.get(assignee) if assignee else None
            session.add(
                WorkItem(
                    tenant_id=t,
                    project_id=project.id,
                    story_id=story.id,
                    title=item_title,
                    status=StoryStatus(item_state),
                    rank=(i + 1) * 10,
                    estimate_hours=(6, 4, 8)[i % 3],
                    assignee_id=person.id if person else None,
                    assignee_name=person.name if person else None,
                )
            )
    session.flush()

    # Engagement et vélocité : le sprint 1 avait aussi engagé la charte (3 points), rendue au
    # backlog à sa clôture
    stories = session.scalars(select(Story).where(Story.project_id == project.id)).all()
    for sp in sprints:
        mine = [x for x in stories if x.sprint_id == sp.id]
        if sp.status == SprintStatus.planned:
            continue
        sp.committed_points = sum(x.points or 0 for x in mine) + (3 if sp.name == "Sprint 1" else 0)
        if sp.status == SprintStatus.closed:
            sp.done_points = sum(x.points or 0 for x in mine if x.status == StoryStatus.done)
            sp.closed_at = datetime.combine(sp.end_date, datetime.min.time(), UTC)
        else:
            sp.committed_hours = sum(
                w.estimate_hours or 0
                for w in session.scalars(
                    select(WorkItem).where(WorkItem.story_id.in_([x.id for x in mine]))
                )
            )
    julie, lea = users.get("Julie Bernard"), people["lea"]
    for column, text, author in (
        ("keep", "Les ateliers courts avec la communication", julie),
        ("start", "Valider les droits d'accès avec chaque direction avant le sprint", lea),
    ):
        session.add(
            RetroItem(
                sprint_id=sprints[0].id,
                column=column,
                text=text,
                author_id=author.id if author else None,
                author=author.name if author else None,
                voters=[str(author.id)] if author else [],
            )
        )

    # Charge déclarée pour Arbitrage : un profil mensuel de l'équipe Applications
    team = session.scalar(select(Team).where(Team.tenant_id == t, Team.name == INTRANET_LOAD[0]))
    if team is not None:
        month = month_start(project.start_date)
        while month <= project.end_date:
            session.add(
                LoadProfile(
                    tenant_id=t,
                    project_id=project.id,
                    team_id=team.id,
                    month=month,
                    days=INTRANET_LOAD[1],
                )
            )
            month = add_months(month, 1)
    total = sum(x.points or 0 for x in stories)
    done = sum(x.points or 0 for x in stories if x.status == StoryStatus.done)
    project.progress = round(100 * done / total) if total else 0
    session.commit()
    return project


def seed_history(session: Session, tenant: Tenant) -> None:
    """Historique plausible des tâches de démonstration (lot CG) : création, démarrage, paliers
    d'avancement, fin ; dates prévues des jalons qui ont glissé au fil des semaines."""
    from app.agile.board import stage_of

    today = date.today()
    t = tenant.id
    session.execute(delete(TaskEvent).where(TaskEvent.tenant_id == t))
    tasks = session.scalars(select(Task).where(Task.tenant_id == t)).all()

    def at(d: date) -> datetime:
        # Jamais dans le futur : un relevé « d'aujourd'hui » précède ce que l'on fera ensuite
        moment = datetime.combine(min(d, today), datetime.min.time(), UTC) + timedelta(hours=9)
        return min(moment, datetime.now(UTC) - timedelta(minutes=5))

    for x in tasks:
        if x.kind == TaskKind.task:
            created = x.start_date - timedelta(days=10)
            events = [(created, 0)]
            if x.start_date <= today and (x.progress or 0) > 0:
                end = min(x.end_date, today)
                span = max(1, (end - x.start_date).days)
                steps = max(1, span // 7)
                for k in range(1, steps + 1):
                    value = round((x.progress or 0) * k / steps)
                    events.append((x.start_date + timedelta(days=k * span // steps), max(1, value)))
            for d, value in events:
                session.add(
                    TaskEvent(
                        tenant_id=t,
                        project_id=x.project_id,
                        task_id=x.id,
                        at=at(d),
                        stage=stage_of(value),
                        progress=value,
                    )
                )
        elif x.kind == TaskKind.milestone:
            # Toutes les trois semaines, la date prévue d'alors : un jalon en retard a glissé
            slip = 21 if x.protected and x.start_date > (x.due_date or x.start_date) else 7
            for k in range(4, -1, -1):
                d = today - timedelta(days=21 * k)
                if d < x.start_date - timedelta(days=120):
                    continue
                session.add(
                    TaskEvent(
                        tenant_id=t,
                        project_id=x.project_id,
                        task_id=x.id,
                        at=at(d),
                        planned=x.start_date - timedelta(days=slip * k // 2),
                    )
                )
    session.commit()


#: Responsables d'équipe de la démonstration (0.1.8)
TEAM_LEADS = {
    "Infrastructure": "Aurélie Martin",
    "Applications": "Julie Bernard",
    "Bâtiments": "Marc Lefèvre",
    "Vie scolaire": "Sandrine Leroy",
}
#: Absences : (personne, mois à venir, jour du mois, durée en jours ouvrés, demi-journée). Au-delà
#: du troisième mois : les mois proches d'Arbitrage gardent leurs valeurs habituelles
ABSENCES = [
    ("Aurélie Martin", 3, 10, 5, False),
    ("Thomas Roux", 3, 3, 1, True),
    ("Léa Fabre", 4, 12, 3, False),
]
#: Quotités (0.1.9) : un temps partiel, visible dans le plan de charge par personne
ALLOCATIONS = {("Infrastructure", "Thomas Roux"): 80}
#: Taux journaliers chargés (0.1.8) : le coût interne des équipes, par direction qui les sollicite
DAILY_RATES = {"Infrastructure": 480, "Applications": 520, "Bâtiments": 380, "Vie scolaire": 320}


def _readers(session: Session, tenant_id, members: list[User], today: date):
    """Qui, parmi ces personnes, lit tel projet (mêmes règles que l'API)."""
    from app.core.access import access
    from app.core.auth import Directory, load_actor

    directory = Directory(session, tenant_id)
    actors = {}
    for user in members:
        membership = session.scalar(
            select(Membership).where(
                Membership.tenant_id == tenant_id, Membership.user_id == user.id
            )
        )
        if membership is not None:
            actors[user.id] = load_actor(session, membership)

    def reads(user: User, project_id) -> bool:
        actor = actors.get(user.id)
        return actor is not None and access(actor, directory.place(project_id), today).can_read

    return reads


def seed_teams(session: Session, tenant: Tenant) -> None:
    """Équipes (0.1.8) : un responsable par équipe, une partie des tâches de l'équipe portée par
    un de ses membres (le reste reste « confié à l'équipe »), quelques absences à venir."""
    t = tenant.id
    today = date.today()
    users = {u.name: u for u in session.scalars(select(User))}
    teams = {x.name: x for x in session.scalars(select(Team).where(Team.tenant_id == t))}
    followed = set(FOLLOWED_BY)
    for team_name, lead in TEAM_LEADS.items():
        team, user = teams.get(team_name), users.get(lead)
        if team is None or user is None:
            continue
        link = session.get(TeamMember, (team.id, user.id))
        if link is None:
            link = TeamMember(team_id=team.id, user_id=user.id)
            session.add(link)
        link.lead = True
    session.flush()
    for (team_name, name), pct in ALLOCATIONS.items():
        team, user = teams.get(team_name), users.get(name)
        link = session.get(TeamMember, (team.id, user.id)) if team and user else None
        if link is not None:
            link.allocation_pct = pct
    for team in teams.values():
        members = sorted(
            session.scalars(
                select(User)
                .join(TeamMember, TeamMember.user_id == User.id)
                .where(TeamMember.team_id == team.id)
            ),
            key=lambda u: u.name,
        )
        if not members:
            continue
        tasks = sorted(
            session.scalars(
                select(Task)
                .join(Project, Project.id == Task.project_id)
                .where(
                    Task.tenant_id == t,
                    Task.team_id == team.id,
                    Task.kind == TaskKind.task,
                    Task.vendor.is_(False),
                    Task.assignee_id.is_(None),
                    Task.owner.is_(None),
                    Project.name.not_in(followed),
                )
            ),
            key=lambda x: (x.start_date, x.name),
        )
        # Deux tâches sur trois portées par une personne, à tour de rôle (chaque membre en a),
        # parmi les membres qui lisent le projet : sinon la tâche reste confiée à l'équipe
        readers = _readers(session, t, members, today)
        turn = 0
        for k, task in enumerate(tasks):
            if k % 3 == 2:
                continue
            able = [u for u in members if readers(u, task.project_id)]
            if able:
                task.assignee_id = able[turn % len(able)].id
                turn += 1
    from app.arbitrage.arbitrage import add_months, month_start

    for name, months, mday, days, half in ABSENCES:
        user = users.get(name)
        if user is None:
            continue
        start = add_months(month_start(today), months).replace(day=mday)
        while start.weekday() >= 5:
            start += timedelta(days=1)
        end, left = start, days - 1
        while left > 0:
            end += timedelta(days=1)
            if end.weekday() < 5:
                left -= 1
        session.add(
            Absence(tenant_id=t, user_id=user.id, start_date=start, end_date=end, half_day=half)
        )
    if not session.scalar(select(DailyRate.id).where(DailyRate.tenant_id == t).limit(1)):
        for name, amount in DAILY_RATES.items():
            if name in teams:
                session.add(
                    DailyRate(
                        tenant_id=t,
                        team_id=teams[name].id,
                        amount=amount,
                        valid_from=date(today.year - 1, 1, 1),
                        updated_by="Sophie Garnier",
                    )
                )
    session.commit()


def seed_budget(session: Session, tenant: Tenant) -> None:
    """Budget et achats : lignes d'investissement et de fonctionnement, marchés, commandes."""
    from app.budget.budget import recompute

    t = tenant.id
    today = date.today()
    year = today.year

    def project(name: str) -> Project:
        return session.scalar(select(Project).where(Project.tenant_id == t, Project.name == name))

    def supplier(name: str, **extra) -> Company:
        c = session.scalar(select(Company).where(Company.tenant_id == t, Company.name == name))
        if c is None:
            c = Company(tenant_id=t, kind=CompanyKind.supplier, name=name)
            session.add(c)
        for k, v in extra.items():
            setattr(c, k, v)
        session.flush()
        return c

    hexa = supplier(
        "Hexa Réseaux",
        siret="81234567800021",
        contact_name="Karim Benali",
        contact_email="karim.benali@hexa-reseaux.fr",
    )
    ugap = supplier("UGAP", siret="18000000000011", contact_name="Service clients")
    btp = supplier("BTP Littoral", siret="53412345600017", contact_name="Mme Ferrand")

    def contract(company, reference, title, months, amount_max):
        c = Contract(
            tenant_id=t,
            company_id=company.id,
            reference=reference,
            title=title,
            start_date=today - timedelta(days=200),
            end_date=today + timedelta(days=30 * months),
            amount_max=amount_max,
        )
        session.add(c)
        session.flush()
        return c

    reseaux = contract(
        hexa, f"{year - 1}-014", "Accord-cadre services réseaux et migration", 30, 200_000
    )
    travaux = contract(
        btp, f"{year - 1}-022", "Travaux d'isolation des bâtiments scolaires", 18, 600_000
    )

    def lines(p: Project, rows, by: str = "Sophie Garnier"):
        # Le prévu du jeu de démonstration ne change pas : la première ligne absorbe l'écart
        target = float(p.budget_planned or 0)
        gap = target - sum(r[4] for r in rows) if target else 0
        rows = [(*rows[0][:4], rows[0][4] + gap), *rows[1:]]
        out = {}
        for key, section, fy, label, amount in rows:
            x = BudgetLine(
                tenant_id=t,
                project_id=p.id,
                section=section,
                fiscal_year=fy,
                label=label,
                amount=amount,
                created_by=by,
            )
            session.add(x)
            out[key] = x
        session.flush()
        return out

    def order(
        p,
        line,
        company,
        contract_,
        number,
        label,
        amount,
        days_ago,
        invoices=(),
        status=None,
        by="Julie Bernard",
    ):
        o = PurchaseOrder(
            tenant_id=t,
            project_id=p.id,
            budget_line_id=line.id,
            company_id=company.id,
            contract_id=contract_.id if contract_ else None,
            number=number,
            label=label,
            amount=amount,
            ordered_on=today - timedelta(days=days_ago),
            created_by=by,
        )
        if status:
            o.status = status
        session.add(o)
        session.flush()
        for n, (inv_number, inv_amount, inv_days, paid) in enumerate(invoices):
            session.add(
                Invoice(
                    tenant_id=t,
                    order_id=o.id,
                    number=inv_number,
                    amount=inv_amount,
                    invoice_date=today - timedelta(days=inv_days),
                    paid_on=today - timedelta(days=inv_days - 20) if paid else None,
                    created_by=by,
                )
            )
            del n
        session.flush()

    m365 = project("Messagerie et agendas")
    if m365 is not None:
        b = lines(
            m365,
            [
                ("mig", BudgetSection.investment, year, "Prestation de migration", 120_000),
                (
                    "gen",
                    BudgetSection.investment,
                    year + 1,
                    "Généralisation et reprise des données",
                    40_000,
                ),
                ("abo", BudgetSection.operating, year, "Abonnements BlueMind", 60_000),
                ("abo2", BudgetSection.operating, year + 1, "Abonnements BlueMind", 40_000),
            ],
        )
        order(
            m365,
            b["mig"],
            hexa,
            reseaux,
            f"BC-{year}-031",
            "Migration : pilote et vague 1",
            80_000,
            150,
            [(f"FA-{year}-1187", 40_000, 110, True), (f"FA-{year}-1342", 25_000, 40, False)],
        )
        order(
            m365, b["mig"], hexa, reseaux, f"BC-{year}-058", "Généralisation, tranche 1", 30_000, 20
        )
        order(
            m365,
            b["abo"],
            ugap,
            None,
            f"BC-{year}-012",
            "Abonnements BlueMind (UGAP)",
            60_000,
            240,
            [(f"UG-{year}-0457", 60_000, 230, True)],
        )
        recompute(session, m365)

    nord = project("Groupe scolaire Nord")
    if nord is not None:
        b = lines(
            nord,
            [
                ("iso", BudgetSection.investment, year, "Isolation par l'extérieur", 450_000),
                (
                    "chauf",
                    BudgetSection.investment,
                    year + 1,
                    "Remplacement de la chaufferie",
                    180_000,
                ),
                ("etude", BudgetSection.operating, year, "Études et diagnostics", 30_000),
            ],
            by="Romain Garcia",
        )
        order(
            nord,
            b["iso"],
            btp,
            travaux,
            f"BC-{year}-044",
            "Isolation, lot 1 : façades nord et est",
            330_000,
            120,
            [(f"BTP-{year}-201", 120_000, 60, True), (f"BTP-{year}-233", 95_000, 15, False)],
            by="Romain Garcia",
        )
        order(
            nord,
            b["iso"],
            btp,
            travaux,
            f"BC-{year}-061",
            "Isolation, lot 2 : préau",
            160_000,
            10,
            by="Romain Garcia",
        )
        recompute(session, nord)

    # 0.1.2 : d'autres projets ont leur budget, chacun saisi par son chef de projet
    roof = project("Toiture du gymnase")
    if roof is not None:
        couvreur = supplier("Couvertures du Midi", siret="44123456700028", contact_name="M. Roques")
        lot = contract(
            couvreur, f"{year}-007", "Réfection de la couverture du gymnase", 10, 240_000
        )
        b = lines(
            roof,
            [
                ("couv", BudgetSection.investment, year, "Couverture et étanchéité", 230_000),
                ("moe", BudgetSection.investment, year, "Maîtrise d'œuvre", 30_000),
            ],
            by="Romain Garcia",
        )
        order(
            roof,
            b["couv"],
            couvreur,
            lot,
            f"BC-{year}-072",
            "Dépose et réfection de l'étanchéité, tranche 1",
            96_000,
            25,
            by="Romain Garcia",
        )
        recompute(session, roof)

    kitchen = project("Cuisine centrale")
    if kitchen is not None:
        b = lines(
            kitchen,
            [
                ("trav", BudgetSection.investment, year, "Travaux de la cuisine", 900_000),
                ("equip", BudgetSection.investment, year + 1, "Équipements de cuisson", 220_000),
                ("amo", BudgetSection.operating, year, "Assistance à maîtrise d'ouvrage", 80_000),
            ],
            by="Sandrine Leroy",
        )
        conseil = supplier("Azur Conseil", siret="79012345600014", contact_name="Paul Mercier")
        conseil.kind = CompanyKind.partner
        order(
            kitchen,
            b["amo"],
            conseil,
            None,
            f"BC-{year}-031",
            "AMO restauration collective, phase études",
            42_000,
            150,
            [(f"AZC-{year}-018", 21_000, 90, True)],
            by="Sandrine Leroy",
        )
        recompute(session, kitchen)

    portal = project("Portail citoyen")
    if portal is not None:
        lines(
            portal,
            [
                ("dev", BudgetSection.investment, year, "Développements et hébergement", 170_000),
                ("lic", BudgetSection.operating, year, "Signature et paiement en ligne", 60_000),
            ],
            by="Julie Bernard",
        )
        recompute(session, portal)
    session.commit()


def seed_discussion(session: Session, tenant: Tenant) -> None:
    """Quelques échanges : sur la fiche de Messagerie et agendas et sur la tâche « Pilote »."""
    t = tenant.id
    m365 = session.scalar(
        select(Project).where(Project.tenant_id == t, Project.name == "Messagerie et agendas")
    )
    if m365 is None:
        return
    users = _users_by_name(session, tenant)
    now = datetime.now(UTC)

    def say(target_type, target_id, who, body, hours_ago, mentions=()):
        u = users.get(who)
        session.add(
            Comment(
                tenant_id=t,
                project_id=m365.id,
                target_type=target_type,
                target_id=target_id,
                user_id=u.id if u else None,
                author=who,
                body=body,
                mentions=[{"id": str(users[m].id), "name": m} for m in mentions if m in users],
                created_at=now - timedelta(hours=hours_ago),
            )
        )

    first = "La vague 1 est terminée. @Thomas Roux peux-tu préparer les postes de la vague 2 ?"
    say("project", m365.id, "Julie Bernard", first, 50, ["Thomas Roux"])
    say("project", m365.id, "Thomas Roux", "C'est fait, la liste est dans le partage DSI.", 26)
    pilote = next((x for x in m365.tasks if x.name == "Pilote"), None)
    if pilote is not None:
        note = "Deux incidents d'authentification corrigés ; reste la synchro des agendas."
        say("task", pilote.id, "Karim Benali", note, 30)
        say("task", pilote.id, "Julie Bernard", "Merci. On en parle au Coproj de jeudi.", 20)
    # Dossiers du projet (lot CL) : de quoi ranger et partager dès la démonstration
    from app.models import Folder

    def folder(name, parent=None):
        f = Folder(
            tenant_id=t, project_id=m365.id, parent_id=parent.id if parent else None, name=name
        )
        session.add(f)
        session.flush()
        return f

    folder("Cahier des charges")
    recette = folder("Recette")
    folder("Procès-verbaux", recette)
    shared = folder("Échanges prestataire")
    # Ouvert aux prestataires du projet (1.0.4) : Karim Benali n'y voit et n'y dépose que là
    from app.models import VendorFolder

    session.add(
        VendorFolder(tenant_id=t, project_id=m365.id, folder_id=shared.id, name=shared.name)
    )
    session.commit()


def seed_mentions(session: Session, tenant: Tenant) -> None:
    """Une mention à traiter pour Julie, Sophie et Thomas : « Répondre » se voit dès l'arrivée."""
    t = tenant.id
    seeded = select(Notification).where(
        Notification.tenant_id == t, Notification.key.like("demo-mention:%")
    )
    if session.scalars(seeded).first() is not None:
        return
    m365 = session.scalar(
        select(Project).where(Project.tenant_id == t, Project.name == "Messagerie et agendas")
    )
    if m365 is None:
        return
    users = _users_by_name(session, tenant)
    now = datetime.now(UTC)
    pilote = next((x for x in m365.tasks if x.name == "Pilote"), None)
    project_link = f"#/projets/{m365.id}"
    mentions = [
        (
            "Sophie Garnier",
            "Julie Bernard",
            ("project", m365.id, m365.name, project_link),
            "@Sophie Garnier peux-tu confirmer ta présence au prochain comité de pilotage ?",
        ),
        # Le technicien aussi : son centre de notifications n'est pas vide (audit technicien, C12)
        (
            "Thomas Roux",
            "Julie Bernard",
            ("project", m365.id, m365.name, project_link),
            "@Thomas Roux la vague 2 démarre lundi : les postes de l'état civil sont-ils prêts ?",
        ),
    ]
    if pilote is not None:
        task_link = f"{project_link}/planning?tache={pilote.id}"
        label = f"{pilote.name} ({m365.name})"
        body = "@Julie Bernard le bilan du pilote est prêt, je te le présente avant le Coproj ?"
        mentions.append(
            ("Julie Bernard", "Thomas Roux", ("task", pilote.id, label, task_link), body)
        )
    for hours_ago, (to, who, (kind, target_id, label, link), body) in enumerate(mentions, start=2):
        reader, author = users.get(to), users.get(who)
        if reader is None or author is None:
            continue
        comment = Comment(
            tenant_id=t,
            project_id=m365.id,
            target_type=kind,
            target_id=target_id,
            user_id=author.id,
            author=who,
            body=body,
            mentions=[{"id": str(reader.id), "name": to}],
            created_at=now - timedelta(hours=hours_ago),
        )
        session.add(comment)
        session.flush()
        session.add(
            Notification(
                tenant_id=t,
                user_id=reader.id,
                key=f"demo-mention:{comment.id}",
                kind="mention",
                title=f"{who} vous mentionne",
                body=f"{label} : {body}",
                # Le message lui-même, dans son fil (lot SJ, rc.19)
                link=links.message(kind, link, comment.id),
                project_id=m365.id,
                thread_type=kind,
                thread_id=target_id,
                created_at=comment.created_at,
                # Rien à envoyer : la démonstration n'a pas de courriel
                emailed_at=now,
            )
        )
    session.commit()


def seed_arbitrations(session: Session, tenant: Tenant) -> None:
    """Deux arbitrages demandés par Julie à Sophie sur la messagerie et les agendas (l'un à rendre
    dans la semaine, l'autre déjà en retard), un demandé par Sophie à Marc (rc.12, lot ED)."""
    from app.models import ArbitrationRequest, ArbitrationStatus

    t = tenant.id
    if session.scalars(select(ArbitrationRequest).where(ArbitrationRequest.tenant_id == t)).first():
        return
    project = session.scalar(
        select(Project).where(Project.tenant_id == t, Project.name.like("%Messagerie et agendas%"))
    )
    users = _users_by_name(session, tenant)
    julie, sophie = users.get("Julie Bernard"), users.get("Sophie Garnier")
    if project is None or julie is None or sophie is None:
        return
    today = date.today()
    for question, options, recommended, due in (
        (
            "Basculer les boîtes des élus avant ou après les congés de fin d'année ?",
            [
                {"label": "Avant les congés", "delay": "aucun", "cost": None, "load": "+6 j/h"},
                {"label": "Après les congés", "delay": "+3 semaines", "cost": None, "load": None},
            ],
            1,
            today + timedelta(days=5),
        ),
        (
            "Prolonger le prestataire de migration de deux semaines ?",
            [
                {"label": "Prolonger", "delay": "aucun", "cost": "8 400 €", "load": None},
                {
                    "label": "Reprendre en interne",
                    "delay": "+4 semaines",
                    "cost": None,
                    "load": "+15 j/h",
                },
                {"label": "Réduire le périmètre", "delay": "aucun", "cost": None, "load": None},
            ],
            0,
            today - timedelta(days=3),
        ),
    ):
        session.add(
            ArbitrationRequest(
                tenant_id=t,
                project_id=project.id,
                requester_id=julie.id,
                requester_name=julie.name,
                recipient_id=sophie.id,
                recipient_name=sophie.name,
                question=question,
                options=options,
                recommended=recommended,
                rationale="Proposition de la cheffe de projet après le point d'avancement.",
                due_date=due,
                status=ArbitrationStatus.pending,
            )
        )
    # Et un arbitrage demandé par le chef de projet patrimoine à Marc : la direction le suit dans
    # « Arbitrages en attente », Marc le rend
    roof = session.scalar(
        select(Project).where(Project.tenant_id == t, Project.name == "Toiture du gymnase")
    )
    marc = users.get("Marc Lefèvre")
    romain = users.get("Romain Garcia", sophie)
    if roof is not None and marc is not None:
        session.add(
            ArbitrationRequest(
                tenant_id=t,
                project_id=roof.id,
                requester_id=romain.id,
                requester_name=romain.name,
                recipient_id=marc.id,
                recipient_name=marc.name,
                question="Reprendre l'étanchéité avant l'hiver, quitte à décaler l'éclairage ?",
                options=[
                    {
                        "label": "Avant l'hiver",
                        "delay": "+5 semaines sur l'éclairage",
                        "cost": None,
                        "load": None,
                    },
                    {
                        "label": "Au printemps",
                        "delay": "aucun",
                        "cost": "risque d'infiltration",
                        "load": None,
                    },
                ],
                recommended=0,
                rationale=None,
                due_date=today + timedelta(days=2),
                status=ArbitrationStatus.pending,
            )
        )
    session.flush()


def seed_cross_risks(session: Session, tenant: Tenant) -> None:
    """Risques transverses : une direction et un portefeuille, dans la matrice du portefeuille."""
    t = tenant.id
    if session.scalars(select(CrossRisk).where(CrossRisk.tenant_id == t)).first() is not None:
        return
    unit = session.scalar(
        select(OrgUnit).where(OrgUnit.tenant_id == t, OrgUnit.name == "Services techniques")
    )
    portfolio = session.scalar(
        select(Portfolio).where(Portfolio.tenant_id == t, Portfolio.name.like("Numérique%"))
    )
    users = _users_by_name(session, tenant)
    if unit is not None:
        marc = users.get("Marc Lefèvre")
        session.add(
            CrossRisk(
                tenant_id=t,
                scope=CrossRiskScope.direction,
                org_unit_id=unit.id,
                label="Prestataire unique pour la maintenance des bâtiments",
                severity=RiskSeverity.high,
                probability=3,
                impact=3,
                owner_id=marc.id if marc else None,
                category=RiskCategory.vendor,
                action="Consulter un second prestataire avant le renouvellement du marché",
            )
        )
    if portfolio is not None:
        sophie = users.get("Sophie Garnier")
        session.add(
            CrossRisk(
                tenant_id=t,
                scope=CrossRiskScope.portfolio,
                portfolio_id=portfolio.id,
                label="Compétences en cybersécurité rares sur les projets numériques",
                severity=RiskSeverity.medium,
                probability=2,
                impact=3,
                owner_id=sophie.id if sophie else None,
                category=RiskCategory.organisation,
                action="Mutualiser un référent sécurité entre les projets",
            )
        )
    session.commit()


def seed_marks(session: Session, tenant: Tenant) -> None:
    """Icônes et étiquettes (lot CH) : de quoi les voir dès la démonstration."""
    from app.models import Label, Story

    t = tenant.id
    # Les icônes ont leur propre garde (seed_icons, lot DD), appelée à chaque démarrage
    labels = {}
    for name, tone in (
        ("Sécurité", "rough"),
        ("Accessibilité", "accent"),
        ("Bloquant", "swell"),
        ("Recette", "calm"),
        ("Réseau", "neutral"),
    ):
        label = Label(tenant_id=t, name=name, tone=tone)
        session.add(label)
        session.flush()
        labels[name] = str(label.id)
    for task in session.scalars(select(Task).where(Task.tenant_id == t)):
        if task.kind != TaskKind.task:
            continue
        n = task.name.lower()
        tags = [
            k
            for k, words in (
                ("Recette", ("recette", "pilote")),
                ("Réseau", ("réseau", "wi-fi", "bornes")),
                ("Sécurité", ("sécurité", "authentification", "sauvegarde")),
            )
            if any(w in n for w in words)
        ]
        if tags:
            task.labels = [labels[k] for k in tags]
    for story in session.scalars(select(Story).where(Story.tenant_id == t)):
        if "accessibilité" in story.title.lower():
            story.labels = [labels["Accessibilité"]]
        elif "payer" in story.title.lower():
            story.labels = [labels["Sécurité"]]
    session.commit()


# --- Icônes de la démonstration (lot DD, 31 octobre) : tout objet qui en porte une ---
# Noms Tabler pris dans frontend/src/lib/icons.ts (seuls ceux-là s'affichent)
PROJECT_ICONS = {
    "Messagerie et agendas": "mail",
    # Programme « Autonomie numérique » (#389)
    "Autonomie numérique": "flag",
    "Connexion unique et annuaire": "id-badge-2",
    "Visioconférence": "headset",
    "Fichiers partagés et messagerie instantanée": "message",
    "Suite bureautique": "file-text",
    "Espaces SharePoint et extranets": "books",
    "Hébergement hors cloud Microsoft": "server",
    "Poste de travail Linux": "device-desktop",
    "Renouvellement des postes": "device-desktop",
    "Wi-Fi des bâtiments communaux": "wifi",
    "Portail citoyen": "world-www",
    "Vidéoprotection, phase 2": "camera",
    "Caméras du centre-ville": "camera",
    "Centre de supervision": "shield",
    "Raccordement fibre des caméras": "network",
    "Programme NIS2": "shield-lock",
    "Mise en conformité NIS 2": "shield-lock",
    "Gouvernance et analyse des risques": "checklist",
    "Sauvegardes et plan de reprise": "database",
    "Authentification multifacteur": "lock",
    "Sensibilisation des agents": "users",
    "Rénovation énergétique des écoles": "leaf",
    "Groupe scolaire Nord": "school",
    "Groupe scolaire Centre": "school",
    "Groupe scolaire Sud": "school",
    "Mise en accessibilité des bâtiments": "accessible",
    "Toiture du gymnase": "hammer",
    "Requalification de l'avenue": "road",
    "Pistes cyclables": "bike",
    "Éclairage public LED": "bulb",
    "Cuisine centrale": "building",
    "Réservation des repas en ligne": "calendar",
    "Écrans numériques en classe": "school",
    "Plan mercredi": "baby-carriage",
    "Sécurisation des écoles": "shield",
    "Création de l'intranet": "message",
    "Guichet unique des demandes d'urbanisme": "file-text",
    "Dématérialisation des actes d'état civil": "certificate",
    "Wi-Fi public des parcs et jardins": "wifi",
    "Archivage électronique des marchés": "database",
}
THEME_ICONS = {
    "Bâtiments": "building",
    "Éducation": "school",
    "Restauration": "building-community",
    "Sécurité": "shield",
    "Numérique": "device-desktop",
    "Mobilité": "bus",
}
UNIT_ICONS = {
    "Systèmes d'information": "server",
    "Services techniques": "tool",
    "Éducation, jeunesse, restauration": "school",
}


def fill_icons(session: Session, tenant_id, model, icons: dict[str, str]) -> int:
    """Donne leur icône aux objets de la graine qui n'en ont pas : une icône déjà choisie (dans
    la graine ou par un visiteur) n'est jamais remplacée. Rend le nombre d'objets complétés."""
    filled = 0
    for row in session.scalars(
        select(model).where(model.tenant_id == tenant_id, model.icon.is_(None))
    ):
        if row.name in icons:
            row.icon = icons[row.name]
            filled += 1
    return filled


def seed_icons(session: Session, tenant: Tenant) -> None:
    """Icônes des projets, sous-projets, thèmes, directions et sites de la démonstration. Gardée
    à part et sans condition : une démonstration déjà en place les reçoit au redémarrage."""
    from app.models import Location

    sites = {name: icon for name, _, _, _, icon, _ in SITES}
    filled = sum(
        fill_icons(session, tenant.id, model, icons)
        for model, icons in (
            (Project, PROJECT_ICONS),
            (Theme, THEME_ICONS),
            (OrgUnit, UNIT_ICONS),
            (Location, sites),
        )
    )
    if filled:
        session.commit()


def seed_snapshots(session: Session, tenant: Tenant, today: date | None = None) -> None:
    """Seize semaines de photos du portefeuille (lot CM), pour que le curseur temporel de Spot
    et le bilan de mi-mandat montrent une évolution plausible dès la démonstration."""
    from app.models import Weather
    from app.portfolio.snapshots import monday, snapshot_of, take

    week0 = monday(today or date.today())
    projects = list(session.scalars(select(Project).where(Project.tenant_id == tenant.id)))
    for w in range(16, 0, -1):
        week = week0 - timedelta(weeks=w)
        share = max(0.0, 1 - w * 0.045)
        for p in projects:
            weather = p.weather
            if p.weather == Weather.rough:
                weather = Weather.calm if w > 11 else Weather.swell if w > 5 else Weather.rough
            elif p.weather == Weather.swell and w > 8:
                weather = Weather.calm
            end = p.end_date
            if end and p.weather != Weather.calm:
                # La fin a glissé au fil des semaines : elle était plus tôt
                end = max(p.start_date or end, end - timedelta(weeks=w // 4))
            session.add(
                snapshot_of(
                    p,
                    week,
                    weather=weather.value,
                    progress=round((p.progress or 0) * share),
                    budget_committed=round(float(p.budget_committed or 0) * share, 2),
                    budget_spent=round(float(p.budget_spent or 0) * share * share, 2),
                    end_date=end,
                )
            )
    take(session, tenant.id, today)
    session.commit()


SITES = [
    # nom, adresse, latitude, longitude, icône, projets
    (
        "Hôtel de ville",
        "1 place de la Mairie",
        46.5802,
        0.3404,
        "building-community",
        ["Messagerie et agendas", "Wi-Fi des bâtiments communaux", "Portail citoyen"],
    ),
    (
        "Groupe scolaire Centre",
        "12 rue des Écoles",
        46.5841,
        0.3362,
        "school",
        [
            "Groupe scolaire Centre",
            "Wi-Fi des bâtiments communaux",
            "Réservation des repas en ligne",
        ],
    ),
    (
        "Groupe scolaire Sud",
        "5 allée des Tilleuls",
        46.5712,
        0.3455,
        "school",
        ["Groupe scolaire Sud", "Réservation des repas en ligne"],
    ),
    (
        "Gymnase Jean-Moulin",
        "Rue du Stade",
        46.5768,
        0.3302,
        "ball-football",
        ["Toiture du gymnase", "Wi-Fi des bâtiments communaux"],
    ),
    (
        "Avenue de la République",
        "Avenue de la République",
        46.5825,
        0.3478,
        "road",
        ["Requalification de l'avenue", "Pistes cyclables", "Vidéoprotection, phase 2"],
    ),
    ("Cuisine centrale", "ZA des Prés", 46.5690, 0.3561, "building", ["Cuisine centrale"]),
]


def seed_sites(session: Session, tenant: Tenant) -> None:
    """Sites de la commune et projets qui les touchent (lot CO), pour la carte des sites."""
    from app.models import Location, ProjectLocation

    t = tenant.id
    by_name = {p.name: p for p in session.scalars(select(Project).where(Project.tenant_id == t))}
    for name, address, lat, lng, icon, names in SITES:
        loc = Location(
            tenant_id=t, name=name, address=address, latitude=lat, longitude=lng, icon=icon
        )
        session.add(loc)
        session.flush()
        for n in names:
            if n in by_name:
                session.add(
                    ProjectLocation(tenant_id=t, project_id=by_name[n].id, location_id=loc.id)
                )
    # La feuille de route du produit vient du dépôt depuis la rc.21.1 (app/publie/, lot SB)
    session.commit()


# --- Scénarios préparés pour l'atelier de décision (audit du 30 octobre, A07) ---

SCENARIO_PROJECT = "Renouvellement des postes"
SCENARIO_A = "A · Renouvellement des postes en tête"
SCENARIO_B = "B · Même priorité, avec un renfort"
FRENCH_MONTHS = [
    "janvier", "février", "mars", "avril", "mai", "juin",
    "juillet", "août", "septembre", "octobre", "novembre", "décembre",
]  # fmt: skip


def seed_scenarios(session: Session, tenant: Tenant, today: date | None = None) -> None:
    """Deux scénarios Peak enregistrés et comparables, pour ouvrir l'atelier dès la démo.

    A : « Renouvellement des postes » passe au premier rang. B : même ordre, plus un renfort de
    l'équipe la plus en surcharge sous A, sur les seuls mois où elle l'est. Les mois et le
    volume viennent du moteur Peak au moment de la graine : rien n'est codé en dur.
    """
    import math

    from app.arbitrage.arbitrage import add_months, month_start, simulate
    from app.models import SavedScenario
    from app.schemas import PeakBoost, PeakScenario

    t = tenant.id
    today = today or date.today()
    postes = session.scalar(
        select(Project).where(Project.tenant_id == t, Project.name == SCENARIO_PROJECT)
    )
    if postes is None:
        return
    tops = session.scalars(
        select(Project)
        .where(Project.tenant_id == t, Project.parent_id.is_(None))
        .order_by(Project.rank.nulls_last(), Project.name)
    ).all()
    a = PeakScenario(order=[postes.id] + [p.id for p in tops if p.id != postes.id])
    result, *_ = simulate(session, t, today, a)
    teams = {str(x.id): x for x in session.scalars(select(Team).where(Team.tenant_id == t))}
    author = session.scalar(select(User).where(User.email == demo_email("sophie.garnier")))
    who = {"author": author.name if author else None, "user_id": author.id if author else None}
    now = datetime.now(UTC)
    left = len(result.conflicts)
    rows = [
        SavedScenario(
            tenant_id=t,
            created_at=now - timedelta(minutes=1),
            name=SCENARIO_A,
            note="Le renouvellement des postes passe au premier rang ; les autres projets "
            "gardent leur ordre. Aucun renfort"
            + (
                f" : à sa préparation, {left} conflit{'s' if left > 1 else ''} équipe-mois "
                f"demeur{'ent' if left > 1 else 'e'}."
                if left
                else "."
            ),
            content=a.model_dump(mode="json"),
            **who,
        )
    ]
    over: dict[str, float] = {}
    for c in result.conflicts:
        if c.team in teams:
            over[c.team] = over.get(c.team, 0.0) + c.overflow
    if over:
        # L'équipe la plus en surcharge sous A, renforcée mois par mois de ce qui manque
        # (arrondi aux 5 j/h), seulement les mois en conflit ; deux mois contigus de même
        # renfort n'en font qu'un.
        team = max(over, key=lambda k: over[k])
        name = teams[team].name
        need = sorted(
            (c.month, float(5 * math.ceil(c.overflow / 5)))
            for c in result.conflicts
            if c.team == team
        )
        runs: list[list] = []
        for month, days in need:
            if runs and runs[-1][0] + runs[-1][1] == month and runs[-1][2] == days:
                runs[-1][1] += 1
            else:
                runs.append([month, 1, days])
        runs = sorted(sorted(runs, key=lambda r: -r[1] * r[2])[:10])  # 10 renforts au plus
        base = month_start(today)
        boosts = [
            PeakBoost(
                key=f"renfort-{i + 1}",
                team_id=teams[team].id,
                start=add_months(base, first),
                months=count,
                days_per_month=days,
                label=f"Renfort {name}",
            )
            for i, (first, count, days) in enumerate(runs)
        ]

        def when(b: PeakBoost) -> str:
            month = f"{FRENCH_MONTHS[b.start.month - 1]} {b.start.year}"
            span = f" ({b.months} mois)" if b.months > 1 else ""
            return f"{month}{span} +{b.days_per_month:g} j/h"

        rows.append(
            SavedScenario(
                tenant_id=t,
                created_at=now,
                name=SCENARIO_B,
                note=f"Même ordre que A, plus un renfort de l'équipe {name} sur les seuls mois "
                f"où A la laisse en surcharge : {', '.join(when(b) for b in boosts)}.",
                content=a.model_copy(update={"boosts": boosts}).model_dump(mode="json"),
                **who,
            )
        )
    session.add_all(rows)
    session.commit()


# --- Cycle de vie (rc.27) : un projet en préparation, un écart motivé à la référence ---

PREPARING = "Guichet unique des demandes d'urbanisme"
PREPARING_OBJECTIVE = (
    "Offrir aux habitants et aux professionnels un seul point d'entrée en ligne pour déposer "
    "et suivre leurs demandes d'urbanisme."
)
#: Formation (E36, F11) : un projet en préparation par binôme, à monter puis lancer, pour
#: pratiquer la référence et le motif d'écart sans toucher aux projets de la démonstration
PRACTICE = (
    (
        "Dématérialisation des actes d'état civil",
        "Délivrer en ligne les copies et extraits d'actes, sans déplacement en mairie.",
        "Antoine Pagès",
        "Yanis Belkacem",
        60_000,
    ),
    (
        "Wi-Fi public des parcs et jardins",
        "Offrir un accès Wi-Fi gratuit et sobre dans les cinq principaux parcs de la ville.",
        "Romain Garcia",
        "Camille Dubois",
        45_000,
    ),
    (
        "Archivage électronique des marchés",
        "Conserver les pièces des marchés publics avec valeur probante, sur dix ans.",
        "Sandrine Leroy",
        "Thomas Roux",
        70_000,
    ),
)
#: Les six stagiaires et le projet de leur binôme (audit formateur 0.1.10, N39) : l'écran de
#: choix du profil les réunit sous « Formation »
TRAINEES = {name: project for project, _, first, second, _ in PRACTICE for name in (first, second)}
#: Le profil « Contributeur » de la démonstration (Thomas Roux) garde ce rôle partout : son menu,
#: son tableau de bord et ses premiers pas en dépendent. Dans son binôme, c'est Sandrine Leroy
#: qui lance le projet
KEEP_CONTRIBUTOR = {"Thomas Roux"}
TRAINING_PHRASE = "Binôme : monter et lancer un projet"
GAP_PROJECT = "Éclairage public LED"
GAP_DAYS = 21
GAP_REASON = "Livraison des luminaires décalée par le fabricant"
#: Second écart (audit 0.1.10, DGS et chef de projet) : un projet de Julie Bernard lancé, avec sa
#: référence, dont l'accord attend la DGS, commanditaire (l'éclairage attend une élue)
GAPS = (
    (GAP_PROJECT, GAP_DAYS, GAP_REASON),
    ("Portail citoyen", 18, "Raccordement à FranceConnect validé plus tard que prévu"),
)


def seed_lifecycle(session: Session, tenant: Tenant) -> None:
    """Un projet encore « en préparation » (visible de son équipe et des pilotes seulement) et,
    sur deux projets lancés, un écart de fin à la référence inscrit au journal avec son motif et
    soumis au commanditaire. Garde propre à chacun : une démonstration en place les reçoit au
    redémarrage."""
    _seed_preparing(session, tenant)
    for name, objective, manager, contributor, budget in PRACTICE:
        _seed_preparing(session, tenant, name, objective, manager, contributor, budget)
    _promote_second_trainees(session, tenant)
    _seed_dependency(session, tenant)
    _restore_sponsors(session, tenant)
    for name, days, reason in GAPS:
        _seed_gap(session, tenant, name, days, reason)
        _seed_sponsor_request(session, tenant, name, reason)
        _seed_task_reference(session, tenant, name, days)


def _restore_sponsors(session: Session, tenant: Tenant) -> None:
    """Les commanditaires de la graine (0.2.1, D1) : une démonstration en place qui les a perdus
    les retrouve au redémarrage, sinon l'accord que le scénario demande à l'élue ne se crée pas.
    Un commanditaire changé depuis n'est pas touché."""
    users = _users_by_name(session, tenant)
    for project in session.scalars(
        select(Project).where(Project.tenant_id == tenant.id, Project.name.in_(SPONSORS))
    ):
        user = users.get(SPONSORS[project.name])
        if project.sponsor_id is None and user is not None:
            project.sponsor_id = user.id
    session.flush()


def _promote_second_trainees(session: Session, tenant: Tenant) -> None:
    """Le second stagiaire de chaque binôme est co-responsable de son projet (audit formateur,
    B1) : il lance et déplace un jalon comme le premier. Une démonstration en place le reçoit ;
    un rôle que quelqu'un a changé depuis (lecteur, responsable) n'est pas touché."""
    t = tenant.id
    users = _users_by_name(session, tenant)
    for project_name, _, _, second, _ in PRACTICE:
        project = session.scalar(
            select(Project).where(Project.tenant_id == t, Project.name == project_name)
        )
        user = users.get(second)
        # Thomas Roux est le profil « Contributeur » de la démonstration : il le reste
        if project is None or user is None or second in KEEP_CONTRIBUTOR:
            continue
        row = session.scalar(
            select(RoleAssignment).where(
                RoleAssignment.tenant_id == t,
                RoleAssignment.user_id == user.id,
                RoleAssignment.scope == Scope.project,
                RoleAssignment.scope_id == project.id,
                RoleAssignment.role == Role.contributor,
            )
        )
        if row is not None:
            row.role = Role.manager
    session.commit()


def _seed_dependency(session: Session, tenant: Tenant) -> None:
    """Une dépendance entre projets (audit DSI, C9) : le guichet unique d'urbanisme, encore en
    préparation, attend le Portail citoyen sur lequel il s'appuie ; dans le Programme NIS2, la
    sensibilisation attend l'analyse des risques (0.4.2)."""
    from app.models import ProjectDependency

    t = tenant.id
    if session.scalars(select(ProjectDependency).where(ProjectDependency.tenant_id == t)).first():
        return
    by_name = {
        p.name: p
        for p in session.scalars(
            select(Project).where(
                Project.tenant_id == t, Project.name.in_([PREPARING, "Portail citoyen"])
            )
        )
    }
    if len(by_name) == 2:
        session.add(
            ProjectDependency(
                tenant_id=t,
                predecessor_id=by_name["Portail citoyen"].id,
                successor_id=by_name[PREPARING].id,
                note="Les demandes d'urbanisme passent par les comptes du Portail citoyen",
                created_by="Sophie Garnier",
            )
        )
        session.flush()
    # 0.4.2 (lot 7) : un lien entre deux projets lancés du même programme, pour que le Gantt
    # multi-projets montre ses flèches (le Guichet, en préparation, n'y figure pas)
    nis2 = {
        p.name: p
        for p in session.scalars(
            select(Project).where(
                Project.tenant_id == t,
                Project.name.in_(
                    ["Gouvernance et analyse des risques", "Sensibilisation des agents"]
                ),
            )
        )
    }
    if len(nis2) == 2:
        session.add(
            ProjectDependency(
                tenant_id=t,
                predecessor_id=nis2["Gouvernance et analyse des risques"].id,
                successor_id=nis2["Sensibilisation des agents"].id,
                note="La sensibilisation part des risques retenus par l'analyse",
                created_by="Sophie Garnier",
            )
        )
        session.flush()


def _seed_sponsor_request(
    session: Session, tenant: Tenant, name: str = GAP_PROJECT, reason: str = GAP_REASON
) -> None:
    """L'écart d'un projet lancé (21 jours pour l'éclairage public, seuil de 15) attend l'accord de
    son commanditaire, comme si l'application l'avait demandé au moment du recul (0.1.2, #164)."""
    from app.arbitrage.escalation import _link
    from app.collaboration.notify import notify
    from app.core.config import get_settings
    from app.models import ArbitrationRequest, ArbitrationStatus
    from app.projects.sponsor import ACCEPT, ANSWER_DAYS, REVERT, gap_now, question_of

    t = tenant.id
    project = session.scalar(select(Project).where(Project.tenant_id == t, Project.name == name))
    if project is None or not project.reference or project.sponsor_gap:
        return
    if not tenant.sponsor_check or project.sponsor_id is None:
        return
    users = _users_by_name(session, tenant)
    sponsor = session.get(User, project.sponsor_id)
    manager = users.get(project.manager or "")
    if sponsor is None or manager is None:
        return
    days, pct = gap_now(project)
    asked = date.today() - timedelta(days=2)
    r = ArbitrationRequest(
        id=uuid.uuid4(),
        tenant_id=t,
        project_id=project.id,
        requester_id=manager.id,
        requester_name=manager.name,
        recipient_id=sponsor.id,
        recipient_name=sponsor.name,
        question=question_of(days, pct, tenant.sponsor_days, tenant.sponsor_budget_pct),
        options=[
            {"label": ACCEPT, "delay": None, "cost": None, "load": None},
            {"label": REVERT, "delay": None, "cost": None, "load": None},
        ],
        recommended=None,
        rationale=f"Motif donné : {reason}",
        due_date=asked + timedelta(days=ANSWER_DAYS),
        status=ArbitrationStatus.pending,
    )
    session.add(r)
    project.sponsor_gap = {"days": days, "pct": pct, "request": str(r.id)}
    session.flush()
    notify(
        session,
        get_settings(),
        t,
        sponsor.id,
        key=f"arbitration:{r.id}",
        kind="arbitration",
        title=f"Accord demandé : {project.name}",
        body=f"Écart à la référence au-delà du seuil · motif : {reason}",
        link=_link(project.id, r.id),
        urgent=True,
        project_id=project.id,
    )
    session.commit()


def _seed_preparing(
    session: Session,
    tenant: Tenant,
    name: str = PREPARING,
    objective: str = PREPARING_OBJECTIVE,
    manager: str = "Julie Bernard",
    contributor: str = "Léa Fabre",
    budget: int = 85_000,
) -> None:
    from app.models import ProjectStatus

    t = tenant.id
    if session.scalar(select(Project).where(Project.tenant_id == t, Project.name == name)):
        return
    portfolio = session.scalar(
        select(Portfolio)
        .join(OrgUnit, OrgUnit.id == Portfolio.org_unit_id)
        .where(Portfolio.tenant_id == t, OrgUnit.name == "Systèmes d'information")
    )
    kind = session.scalar(
        select(ProjectType).where(ProjectType.tenant_id == t, ProjectType.name == "Application")
    )
    theme = session.scalar(select(Theme).where(Theme.tenant_id == t, Theme.name == "Numérique"))
    if portfolio is None:
        return
    ranks = select(Project.rank).where(Project.tenant_id == t, Project.rank.is_not(None))
    rank = max(session.scalars(ranks), default=0) + 1
    today = date.today()
    project = Project(
        tenant_id=t,
        portfolio_id=portfolio.id,
        type_id=kind.id if kind else None,
        kind=ProjectKind.project,
        method=Method.waterfall,
        rank=rank,
        name=name,
        icon=PROJECT_ICONS.get(name, "file-text"),
        objective=objective,
        manager=manager,
        status=ProjectStatus.draft,
        weather=Weather.calm,
        progress=0,
        budget_planned=budget,
        budget_committed=0,
        start_date=today + timedelta(days=45),
        end_date=today + timedelta(days=45 + 240),
        visibility=Visibility.restricted,
    )
    if theme:
        project.themes = [ProjectTheme(theme_id=theme.id, is_primary=True)]
    session.add(project)
    session.flush()
    _milestones_only(project, "Application", *FINAL_MILESTONE["Application"], project.end_date)
    users = _users_by_name(session, tenant)
    # Un binôme de formation : les deux montent le projet ; sinon le second contribue
    second = Role.contributor
    if name in {p[0] for p in PRACTICE} and contributor not in KEEP_CONTRIBUTOR:
        second = Role.manager
    for person, role in ((manager, Role.manager), (contributor, second)):
        if person in users:
            session.add(
                RoleAssignment(
                    tenant_id=t,
                    user_id=users[person].id,
                    scope=Scope.project,
                    scope_id=project.id,
                    role=role,
                )
            )
    session.commit()


def _seed_gap(
    session: Session,
    tenant: Tenant,
    name: str = GAP_PROJECT,
    days: int = GAP_DAYS,
    reason: str = GAP_REASON,
) -> None:
    from app.models import ActivityLog, ProjectStatus
    from app.projects.lifecycle import gap_summary, milestone_gap, reference_of

    t = tenant.id
    project = session.scalar(select(Project).where(Project.tenant_id == t, Project.name == name))
    if project is None or project.reference or project.status != ProjectStatus.active:
        return
    if project.end_date is None or not project.milestones:
        return
    manager = _users_by_name(session, tenant).get(project.manager or "")
    launched = datetime.now(UTC) - timedelta(days=75)
    # La référence est celle du lancement : la fin prévue était alors `days` jours plus tôt
    ref = reference_of(project)
    ref.pop("tasks", None)  # posées par `_seed_task_reference`, avec le même écart
    final = max(project.milestones, key=lambda m: m.due_date or m.start_date)
    ref["end_date"] = (project.end_date - timedelta(days=days)).isoformat()
    ref["milestones"][str(final.id)]["date"] = (
        (final.due_date or final.start_date) - timedelta(days=days)
    ).isoformat()
    project.reference = ref
    project.launched_at = launched

    def entry(action, summary, before, after, at):
        session.add(
            ActivityLog(
                tenant_id=t,
                project_id=project.id,
                action=action,
                summary=summary,
                before=before,
                after=after,
                author=project.manager,
                user_id=manager.id if manager else None,
                account_type="member",
                created_at=at,
            )
        )

    entry(
        "launch",
        "Projet lancé par son responsable : référence figée",
        {"status": "draft"},
        {"status": "active"},
        launched,
    )
    at = datetime.now(UTC) - timedelta(days=20)
    motive = {"reason": reason}
    entry("gap", gap_summary(project, ["end_date"], reason), None, motive, at)
    entry("gap", milestone_gap(project, final, reason), None, motive, at)
    session.commit()


def _seed_task_reference(session: Session, tenant: Tenant, name: str, days: int) -> None:
    """Dates de référence des tâches d'un projet lancé de la démonstration (N17) : la barre
    fantôme du Gantt. Les tâches pas encore commencées étaient prévues `days` jours plus tôt, comme
    la fin ; les autres n'ont pas bougé. Garde : une référence qui a déjà ses tâches (une
    démonstration en place les reçoit au redémarrage, une seule fois)."""
    from app.models import TaskKind
    from app.projects.lifecycle import task_dates

    project = session.scalar(
        select(Project).where(Project.tenant_id == tenant.id, Project.name == name)
    )
    if project is None or not project.reference or "tasks" in project.reference:
        return
    today = date.today()
    dates = task_dates(project)
    for task in project.tasks:
        entry = dates.get(str(task.id))
        if entry is None or task.kind != TaskKind.task or task.start_date <= today:
            continue
        entry["start"] = (task.start_date - timedelta(days=days)).isoformat()
        entry["end"] = (task.end_date - timedelta(days=days)).isoformat()
    project.reference = {**project.reference, "tasks": dates}
    session.commit()


#: Commanditaires des projets créés après les autres (audit 0.1.10) : l'intranet (la DGS) et un
#: projet en préparation (l'élue aux travaux, qui reçoit aussi l'urbanisme)
LATE_SPONSORS = {INTRANET: "Hélène Vidal", PREPARING: "Isabelle Moreau"}
#: Liens entre objets (E32), sur la Migration et l'intranet que lisent la DSI et Julie Bernard :
#: (type, titre, type, titre), cherchés par leur titre dans le projet qui les porte
OBJECT_LINKS = (
    (
        "decision",
        "La généralisation se fait en trois vagues",
        "risk",
        "Compatibilité des applications métier",
    ),
    (
        "action",
        "Préparer la communication aux agents avant la bascule",
        "decision",
        "La messagerie bascule le week-end",
    ),
    ("task", "Généralisation", "request", "Remplacer la messagerie historique"),
    ("story", "Créer le site de communication et sa navigation", "task", "Choix de la solution"),
)


def seed_showcase_0110(session: Session, tenant: Tenant) -> None:
    """De quoi montrer les fonctions de la 0.1.10 (audit des jeux de démonstration du 12
    novembre). Chaque partie a sa garde : une démonstration en place les reçoit au redémarrage, et
    aucun chiffre du scénario ne bouge (ni charge, ni budget, ni date)."""
    from app.models import Story

    t = tenant.id
    users = _users_by_name(session, tenant)
    projects = {p.name: p for p in session.scalars(select(Project).where(Project.tenant_id == t))}
    # Commanditaires (D9) : l'intranet et un projet en préparation en reçoivent un
    for name, who in LATE_SPONSORS.items():
        project, user = projects.get(name), users.get(who)
        if project is not None and user is not None and project.sponsor_id is None:
            project.sponsor_id = user.id
    # Objectifs des trois groupes scolaires (0.1.12, N37) : une phrase à dire en conseil
    for name in ("Groupe scolaire Nord", "Groupe scolaire Centre", "Groupe scolaire Sud"):
        project = projects.get(name)
        if project is not None and not (project.objective or "").strip():
            project.objective = OBJECTIVES[name]
    # Demande suivie (E20, D10) : Nadia Haddad, qui a demandé l'intranet, le lit, comme le
    # demandeur d'un projet créé depuis sa demande ; elle reste le profil lecteur de la démo
    intranet, nadia = projects.get(INTRANET), users.get("Nadia Haddad")
    if intranet is not None and nadia is not None:
        granted = session.scalar(
            select(RoleAssignment).where(
                RoleAssignment.tenant_id == t,
                RoleAssignment.user_id == nadia.id,
                RoleAssignment.scope == Scope.project,
                RoleAssignment.scope_id == intranet.id,
            )
        )
        if granted is None:
            session.add(
                RoleAssignment(
                    tenant_id=t,
                    user_id=nadia.id,
                    scope=Scope.project,
                    scope_id=intranet.id,
                    role=Role.reader,
                )
            )
    # Porteurs de stories : l'identifiant avec le nom, pour que la story compte chez son porteur
    for story in session.scalars(
        select(Story).where(
            Story.tenant_id == t, Story.owner_id.is_(None), Story.owner_name.is_not(None)
        )
    ):
        owner = users.get(story.owner_name)
        if owner is not None:
            story.owner_id = owner.id
    session.flush()
    _seed_object_links(session, tenant, projects, users)
    session.commit()


#: Congés de fin d'année (audit 0.1.10, N28) : (personne, premier jour, dernier jour). Dates
#: fixes : Noël ne bouge pas avec la date du jour
YEAR_END_ABSENCES = (
    ("Léa Fabre", date(2026, 12, 28), date(2026, 12, 31)),
    ("Sandrine Leroy", date(2026, 12, 28), date(2026, 12, 31)),
)
#: Tâches déjà au planning (sans équipe, donc sans charge) confiées à une personne pour que son
#: « Mon travail » ne soit pas vide : (projet, tâche, personne)
OWNED_TASKS = (
    ("Sécurisation des écoles", "Gros œuvre", "Sandrine Leroy"),
    ("Requalification de l'avenue", "Terrassement et réseaux", "Antoine Pagès"),
)
LATE_TASK = ("Création de l'intranet", "Collecter les fiches des directions pilotes")
LATE_TASK_OWNER = "Léa Fabre"


def seed_showcase_0111(session: Session, tenant: Tenant) -> None:
    """De quoi montrer la 0.1.11 (audit 0.1.10, N28) : congés de fin d'année, une tâche en
    retard confiée à un collègue sur un projet de Julie Bernard, une tâche pour Sandrine Leroy et
    pour Antoine Pagès. Chaque partie a sa garde ; aucune charge, aucun budget, aucune date d'un
    projet existant ne bouge (la tâche ajoutée n'a pas d'équipe, donc pas de charge)."""
    t = tenant.id
    users = _users_by_name(session, tenant)
    today = date.today()
    for who, first, last in YEAR_END_ABSENCES:
        user = users.get(who)
        if user is None or last < today:
            continue
        taken = session.scalar(
            select(Absence.id).where(
                Absence.tenant_id == t,
                Absence.user_id == user.id,
                Absence.start_date <= last,
                Absence.end_date >= first,
            )
        )
        if taken is None:
            session.add(Absence(tenant_id=t, user_id=user.id, start_date=first, end_date=last))
    projects = {p.name: p for p in session.scalars(select(Project).where(Project.tenant_id == t))}
    for project_name, task_name, who in OWNED_TASKS:
        project = projects.get(project_name)
        if project is None or who not in users:
            continue
        task = session.scalar(
            select(Task).where(
                Task.project_id == project.id, Task.name == task_name, Task.kind == TaskKind.task
            )
        )
        if task and task.team_id is None and not task.owner and task.assignee_id is None:
            task.owner = who
    project = projects.get(LATE_TASK[0])
    if project is not None and LATE_TASK_OWNER in users:
        known = session.scalar(
            select(Task.id).where(Task.project_id == project.id, Task.name == LATE_TASK[1])
        )
        if known is None:
            session.add(
                Task(
                    tenant_id=t,
                    project_id=project.id,
                    kind=TaskKind.task,
                    name=LATE_TASK[1],
                    start_date=today - timedelta(days=18),
                    end_date=today - timedelta(days=5),
                    progress=40,
                    owner=LATE_TASK_OWNER,
                    sort_order=900,
                )
            )
    session.commit()


def _seed_object_links(session: Session, tenant: Tenant, projects, users) -> None:
    """Liens entre objets (E32) : une décision et un risque, une action et une décision, une
    tâche et la demande d'origine, une story de l'intranet et la Migration, sur laquelle il
    s'appuie. Lisibles des deux côtés par qui lit les deux objets."""
    from app.models import Action, Decision, ObjectLink, Request, Risk, Story

    t = tenant.id
    if session.scalars(select(ObjectLink).where(ObjectLink.tenant_id == t)).first() is not None:
        return
    ids = [p.id for name, p in projects.items() if name in ("Messagerie et agendas", INTRANET)]
    found: dict[tuple[str, str], uuid.UUID] = {}
    sources = (
        ("task", Task, Task.name, Task.project_id),
        ("risk", Risk, Risk.label, Risk.project_id),
        ("decision", Decision, Decision.text, Decision.project_id),
        ("action", Action, Action.text, Action.project_id),
        ("request", Request, Request.title, Request.project_id),
        ("story", Story, Story.title, Story.project_id),
    )
    for kind, model, title, project_id in sources:
        rows = session.execute(
            select(model.id, title).where(model.tenant_id == t, project_id.in_(ids))
        )
        for oid, text in rows:
            found.setdefault((kind, text), oid)

    def lookup(kind: str, start: str) -> uuid.UUID | None:
        return next(
            (oid for (k, text), oid in found.items() if k == kind and text.startswith(start)), None
        )

    author = users.get("Julie Bernard")
    for a_kind, a_title, b_kind, b_title in OBJECT_LINKS:
        a, b = lookup(a_kind, a_title), lookup(b_kind, b_title)
        if a is None or b is None:
            continue
        session.add(
            ObjectLink(
                tenant_id=t,
                a_kind=a_kind,
                a_id=a,
                b_kind=b_kind,
                b_id=b,
                user_id=author.id if author else None,
                author=author.name if author else None,
            )
        )
    session.flush()


def seed_documents(session: Session, tenant: Tenant) -> None:
    """Pièces jointes de démonstration (retour du 12 novembre) : cahier des charges, photo de
    chantier, ordre de mission, maquette, cahier de recette, PV de réception, expression de
    besoin. Quelques kilo-octets chacune, à part pour qu'une démonstration en place les reçoive."""
    import hashlib
    from pathlib import Path

    from app.collaboration.discussion import TYPES
    from app.core.config import get_settings
    from app.models import Attachment, Request
    from demo.files import documents

    tenant_id = tenant.id
    names = {n for _, _, n, _, _ in documents()}
    exists = select(Attachment.id).where(
        Attachment.tenant_id == tenant_id, Attachment.filename.in_(names)
    )
    if session.scalars(exists).first() is not None:
        return
    projects = {
        p.name: p for p in session.scalars(select(Project).where(Project.tenant_id == tenant_id))
    }
    people = _users_by_name(session, tenant)
    request = session.scalars(
        select(Request)
        .where(Request.tenant_id == tenant_id, Request.requester_id.is_not(None))
        .order_by(Request.number)
    ).first()
    root = Path(get_settings().storage_dir)
    for n, (kind, title, filename, author, data) in enumerate(documents()):
        if kind == "project":
            project = projects.get(title)
            if project is None:
                continue
            target_id, project_id = project.id, project.id
        else:
            if request is None:
                continue
            target_id, project_id = request.id, request.project_id
            author = request.requester_name
        ext = Path(filename).suffix.lower()
        key = f"attachments/{tenant_id}/demo-{n}{ext}"
        path = root / key
        path.parent.mkdir(parents=True, exist_ok=True)
        path.write_bytes(data)
        who = people.get(author)
        session.add(
            Attachment(
                tenant_id=tenant_id,
                project_id=project_id,
                target_type=kind,
                target_id=target_id,
                filename=filename,
                content_type=TYPES.get(ext, "application/octet-stream"),
                size=len(data),
                sha256=hashlib.sha256(data).hexdigest(),
                storage_key=key,
                user_id=who.id if who else None,
                author=author,
                created_at=datetime.now(UTC) - timedelta(days=3 + n),
            )
        )
    session.flush()


def seed_committee(session: Session, tenant: Tenant) -> None:
    """Comités de la démo (E4) : le comité du numérique dans dix jours, les projets qui
    demandent attention et le projet confidentiel (montants seulement pour qui les voit), et le
    comité des élus. À part, pour qu'une démonstration en place les reçoive."""
    from datetime import timedelta

    from app.models import Committee

    existing = set(session.scalars(select(Committee.title).where(Committee.tenant_id == tenant.id)))
    projects = {
        p.name: p.id for p in session.scalars(select(Project).where(Project.tenant_id == tenant.id))
    }
    # Comité des élus (audit visuel 0.1.11) : les écoles de Bernard Lacroix et les travaux
    # d'Isabelle Moreau, pour qu'un élu lise un comité qui porte sur sa délégation
    elus = [
        "Rénovation énergétique des écoles",
        "Groupe scolaire Sud",
        "Cuisine centrale",
        "Sécurisation des écoles",
        "Toiture du gymnase",
        "Éclairage public LED",
        "Pistes cyclables",
    ]
    elus_ids = [str(projects[n]) for n in elus if n in projects]
    if "Comité des bâtiments et des travaux" not in existing and elus_ids:
        session.add(
            Committee(
                tenant_id=tenant.id,
                title="Comité des bâtiments et des travaux",
                held_on=next_working_day(date.today() + timedelta(days=17)),
                location="Hôtel de ville, salle des commissions",
                project_ids=elus_ids,
                author="Sophie Garnier",
            )
        )
        session.flush()
    if "Comité du numérique" in existing:
        return
    names = [
        "Programme NIS2",
        "Vidéoprotection, phase 2",
        "Renouvellement des postes",
        "Messagerie et agendas",
        "Portail citoyen",
        "Éclairage public LED",
        "Requalification de l'avenue",
    ]
    ids = [str(projects[n]) for n in names if n in projects]
    if not ids:
        return
    session.add(
        Committee(
            tenant_id=tenant.id,
            title="Comité du numérique",
            held_on=next_working_day(date.today() + timedelta(days=10)),
            location="Hôtel de ville, salle du conseil",
            project_ids=ids,
            author="Sophie Garnier",
        )
    )
    session.flush()


def _demo_notify(session: Session, tenant: Tenant, user: User, hours_ago: int, **fields) -> None:
    """Une notification de démonstration : la même ligne que l'application créerait (même clé,
    donc une seule fois), déjà « envoyée » puisque la démonstration n'a pas de courriel."""
    from app.collaboration.notify import notify
    from app.core.config import get_settings

    made = notify(session, get_settings(), tenant.id, user.id, urgent=False, **fields)
    if made is not None:
        now = datetime.now(UTC)
        made.created_at = now - timedelta(hours=hours_ago)
        made.emailed_at = now


def seed_notifications_0112(session: Session, tenant: Tenant) -> None:
    """Une cloche qui n'est pas vide à l'arrivée (audit 0.1.10, N34) : l'arbitre voit ses
    arbitrages à rendre, l'élu commanditaire les projets en grosse mer et les dates protégées
    qui glissent. Chaque ligne a la clé de la notification réelle (une seule fois, démonstration
    en place comprise) et n'est créée que pour une personne qui peut lire le projet."""
    from app.arbitrage.escalation import _link, _reader
    from app.core.auth import Directory
    from app.models import ArbitrationRequest, ArbitrationStatus, Weather
    from app.planning.schedule import milestone_late

    t = tenant.id
    today = date.today()
    directory = Directory(session, t)

    def readable(user_id, project: Project) -> bool:
        return _reader(session, t, user_id, directory.place(project.id), today)

    pending = session.scalars(
        select(ArbitrationRequest).where(
            ArbitrationRequest.tenant_id == t,
            ArbitrationRequest.status == ArbitrationStatus.pending,
        )
    ).all()
    for hours, r in enumerate(pending, start=1):
        project = session.get(Project, r.project_id)
        user = session.get(User, r.recipient_id) if r.recipient_id else None
        if project is None or user is None or not readable(user.id, project):
            continue
        _demo_notify(
            session,
            tenant,
            user,
            hours + 1,
            key=f"arbitration:{r.id}",
            kind="arbitration",
            title=f"Arbitrage à rendre : {r.question[:150]}",
            body=f"{project.name} · demandé par {r.requester_name} · pour le {r.due_date:%d/%m/%Y}",
            link=_link(project.id, r.id),
            project_id=project.id,
        )
    for project in session.scalars(select(Project).where(Project.tenant_id == t)):
        sponsor = session.get(User, project.sponsor_id) if project.sponsor_id else None
        if sponsor is None or not readable(sponsor.id, project):
            continue
        if project.weather == Weather.rough:
            _demo_notify(
                session,
                tenant,
                sponsor,
                5,
                key=f"sponsor-rough:{project.id}:demo",
                kind="sponsor-alert",
                title=f"Grosse mer : {project.name}",
                body="La météo du projet est en « grosse mer ».",
                link=f"#/projets/{project.id}",
                project_id=project.id,
            )
        for m in project.milestones:
            if m.protected and milestone_late(m, project):
                _demo_notify(
                    session,
                    tenant,
                    sponsor,
                    8,
                    key=f"milestone-risk:{m.id}:{m.start_date}",
                    kind="sponsor-alert",
                    title=f"Date protégée menacée : {m.name}",
                    body=f"{project.name} · prévue le {m.start_date:%d/%m/%Y}, due le "
                    f"{(m.due_date or m.start_date):%d/%m/%Y}",
                    link=f"#/projets/{project.id}",
                    project_id=project.id,
                )
    session.commit()


def load_dataset(session: Session, tenant: Tenant, domain: str) -> None:
    """Jeu d'exemple « Commune » d'un essai (app/organisation/sample_data.py)."""
    seed_commune(session, tenant, domain)
    from demo.seed_governance import add_governance

    add_governance(session, tenant)  # séances, décisions, actions et risques (0.3.4)
