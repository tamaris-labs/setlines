"""Jeu d'exemple « Métropole » d'un essai (0.2.5) : une grande métropole fictive et sa DSI.

Métropole Rives-et-Collines : 92 communes, 1,9 million d'habitants, une direction du numérique
mutualisée en cinq pôles. Cinq portefeuilles par politique publique, cinq programmes et leurs
sous-projets, une douzaine de projets, des demandes des communes membres à arbitrer, des risques
cotés et des jalons protégés. Noms de personnes, de communes et d'entreprises inventés.

Les dates partent du jour du chargement : le jeu reste vraisemblable quel que soit ce jour.
Réservé aux essais (app/organisation/sample_data.py) : la démonstration publique n'en dépend pas.
"""

from __future__ import annotations

from datetime import UTC, date, datetime, timedelta

from sqlalchemy import select
from sqlalchemy.orm import Session

from app.models import (
    AccountType,
    Attachment,
    BudgetLine,
    BudgetSection,
    Comment,
    Company,
    CompanyKind,
    DailyRate,
    Membership,
    Method,
    MilestoneKind,
    OrgUnit,
    Portfolio,
    Project,
    ProjectKind,
    ProjectType,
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
    Role,
    RoleAssignment,
    Scope,
    Task,
    TaskKind,
    Team,
    TeamMember,
    Tenant,
    Urgency,
    User,
    Weather,
    WeatherReport,
)
from app.planning.schedule import sync_project
from app.risks.risk_matrix import severity_of
from demo.seed_skills import seed_skills

C, S, R = Weather.calm, Weather.swell, Weather.rough

#: Sources réelles citées par le jeu (liens vérifiés le 19 novembre 2026), paraphrasées
NEWS = {
    "nis2_an": "https://www.journaldunet.com/cybersecurite/1557881-nis2-l-assemblee-adopte-"
    "enfin-la-transposition-et-la-reecrit-contre-l-avis-du-gouvernement/",
    "nis2_retard": "https://www.banquedesterritoires.fr/retard-de-nis2-lanssi-en-attente-de-"
    "ses-pouvoirs-de-gendarme",
    "reen": "https://www.legifrance.gouv.fr/jorf/id/JORFTEXT000044327272",
    "ai_act": "https://eur-lex.europa.eu/eli/reg/2024/1689/oj",
    "suite": "https://www.banquedesterritoires.fr/outils-numeriques-lancement-officiel-de-la-"
    "suite-territoriale-pour-les-petites-communes",
    "rgaa": "https://accessibilite.numerique.gouv.fr/",
    "windows10": "https://www.microsoft.com/fr-fr/windows/end-of-support",
    "inclusion": "https://www.banquedesterritoires.fr/inclusion-numerique-les-collectivites-"
    "demandent-letat-de-ne-pas-decrocher",
}
#: Journées du réseau DSI13&+ (DSI des collectivités des Bouches-du-Rhône et alentours) dont
#: les thèmes ont inspiré des projets du jeu : citées par leur lien, sans en reprendre le texte
DSI13 = {
    "cyber_ia": "https://www.dsi13.org/The-camp-THEMES-CYBERSECURITE-NIS2-Accessibilite-et-IA-"
    "Novembre-2025",
    "ia": "https://www.dsi13.org/Journee-sur-les-retours-d-experience-de-projets-IA-en-DSI13",
    "archivage": "https://www.dsi13.org/Berre-le-role-de-la-DSI-dans-la-preparation-de-l-"
    "archivage-electronique-en-vue",
    "inclusion": "https://www.dsi13.org/Martigues-L-inclusion-numerique",
    "carto": "https://www.dsi13.org/La-carto-des-DSI13-theme-principal-Janvier-2024",
    "ville": "https://www.dsi13.org/Istres-Echange-d-experience-autour-de-la-ville-Connectee-"
    "Durable-et-Inclusive",
}

# --- Structure ---

ROOT = "Direction générale adjointe Ressources et transformation"
DSI = "Direction du numérique et des systèmes d'information"
POLES = [
    "Infrastructures et sécurité",
    "Applications métier",
    "Données et SIG",
    "Usages et proximité",
    "Pilotage et achats",
]
# Équipe : pôle, taux journalier (€), capacité mensuelle (jours)
TEAMS = {
    "Infrastructures et réseaux": ("Infrastructures et sécurité", 520, 140),
    "Cybersécurité": ("Infrastructures et sécurité", 620, 60),
    "Applications métier": ("Applications métier", 560, 180),
    "Données et SIG": ("Données et SIG", 580, 90),
    "Usages et proximité": ("Usages et proximité", 430, 110),
    "Pilotage et achats": ("Pilotage et achats", 500, 50),
}
# Portefeuille : clé, nom, pôle de rattachement
PORTFOLIOS = [
    ("num", "Transformation numérique", "Applications métier"),
    ("mob", "Mobilités et transports", "Applications métier"),
    ("eau", "Eau et environnement", "Données et SIG"),
    ("cyb", "Cybersécurité et résilience", "Infrastructures et sécurité"),
    ("com", "Services aux communes membres", "Usages et proximité"),
]
TYPES = ["Application", "Infrastructure", "Données", "Sécurité", "Accompagnement"]
COMPANIES = ["Opale Réseaux", "Sémaphore Mobilité", "Aiguade Télérelève"]

# --- Personnes ---
# courriel, nom, fonction, type de compte, rôle sur l'organisation, équipe
PEOPLE = [
    (
        "nathalie.ferrand",
        "Nathalie Ferrand",
        "Directrice générale adjointe Ressources et transformation",
        AccountType.member,
        Role.pilot,
        None,
    ),
    (
        "olivier.rameau",
        "Olivier Rameau",
        "Directeur du numérique et des systèmes d'information",
        AccountType.member,
        Role.admin,
        None,
    ),
    (
        "sandrine.ollier",
        "Sandrine Ollier",
        "Directrice adjointe du numérique, cheffe du pôle Pilotage et achats",
        AccountType.member,
        Role.pilot,
        "Pilotage et achats",
    ),
    (
        "thierry.valade",
        "Thierry Valade",
        "Chef du pôle Infrastructures et sécurité",
        AccountType.member,
        None,
        "Infrastructures et réseaux",
    ),
    (
        "karima.benali",
        "Karima Benali",
        "Responsable de la sécurité des systèmes d'information",
        AccountType.member,
        Role.reader,
        "Cybersécurité",
    ),
    (
        "laurent.pujade",
        "Laurent Pujade",
        "Chef du pôle Applications métier",
        AccountType.member,
        None,
        "Applications métier",
    ),
    (
        "emilie.courtade",
        "Émilie Courtade",
        "Cheffe du pôle Données et SIG",
        AccountType.member,
        None,
        "Données et SIG",
    ),
    (
        "mathieu.arnal",
        "Mathieu Arnal",
        "Chef du pôle Usages et proximité",
        AccountType.member,
        None,
        "Usages et proximité",
    ),
    (
        "celine.marquet",
        "Céline Marquet",
        "Cheffe de projet SIRH",
        AccountType.member,
        None,
        "Applications métier",
    ),
    (
        "bastien.roumegoux",
        "Bastien Roumégoux",
        "Chef de projet mobilités",
        AccountType.member,
        None,
        "Applications métier",
    ),
    (
        "aurelie.tessier",
        "Aurélie Tessier",
        "Cheffe de projet eau et assainissement",
        AccountType.member,
        None,
        "Données et SIG",
    ),
    (
        "rachid.haddad",
        "Rachid Haddad",
        "Chef de projet réseaux et télécommunications",
        AccountType.member,
        None,
        "Infrastructures et réseaux",
    ),
    (
        "pauline.gimenez",
        "Pauline Gimenez",
        "Cheffe de projet relation usagers",
        AccountType.member,
        None,
        "Usages et proximité",
    ),
    (
        "vincent.lacroix",
        "Vincent Lacroix",
        "Chef de projet données",
        AccountType.member,
        None,
        "Données et SIG",
    ),
    (
        "damien.esteve",
        "Damien Estève",
        "Administrateur systèmes",
        AccountType.member,
        None,
        "Infrastructures et réseaux",
    ),
    ("lea.fabre", "Léa Fabre", "Géomaticienne", AccountType.member, None, "Données et SIG"),
    (
        "yanis.cherki",
        "Yanis Cherki",
        "Développeur intégrateur",
        AccountType.member,
        None,
        "Applications métier",
    ),
    (
        "marion.delpech",
        "Marion Delpech",
        "Coordinatrice des conseillers numériques",
        AccountType.member,
        None,
        "Usages et proximité",
    ),
    (
        "florent.agostini",
        "Florent Agostini",
        "Acheteur public",
        AccountType.member,
        None,
        "Pilotage et achats",
    ),
    (
        "helene.vasseur",
        "Hélène Vasseur",
        "Vice-présidente déléguée au numérique",
        AccountType.guest,
        Role.reader,
        None,
    ),
    (
        "agnes.morvan",
        "Agnès Morvan",
        "Directrice générale des services, commune de Vaugrenade",
        AccountType.guest,
        None,
        None,
    ),
    (
        "gregory.pellet",
        "Grégory Pellet",
        "Conducteur de travaux, Opale Réseaux",
        AccountType.vendor,
        None,
        None,
    ),
]
#: Les chefs de pôle pilotent les portefeuilles rattachés à leur pôle
POLE_PILOTS = {
    "Thierry Valade": "Infrastructures et sécurité",
    "Laurent Pujade": "Applications métier",
    "Émilie Courtade": "Données et SIG",
    "Mathieu Arnal": "Usages et proximité",
}

# --- Plannings types : phase, poids, équipe (None : celle du projet), confiée au titulaire ---
PHASES = {
    "Application": [
        ("Cadrage et expression de besoin", 1.0, None, False),
        ("Consultation et choix du titulaire", 1.4, "Pilotage et achats", False),
        ("Paramétrage et reprise des données", 2.5, None, True),
        ("Recette", 1.0, None, False),
        ("Déploiement et formation", 1.5, None, False),
    ],
    "Infrastructure": [
        ("Études et cadrage", 1.0, None, False),
        ("Consultation des entreprises", 1.2, "Pilotage et achats", False),
        ("Travaux et installation", 3.0, None, True),
        ("Recette et mise en service", 1.0, None, False),
    ],
    "Données": [
        ("Cadrage et inventaire des données", 1.0, None, False),
        ("Construction du socle", 2.5, None, True),
        ("Premiers usages avec les directions", 1.5, None, False),
        ("Ouverture et documentation", 1.0, None, False),
    ],
    "Sécurité": [
        ("Diagnostic et analyse de risques", 1.0, None, False),
        ("Plan d'actions validé", 0.8, None, False),
        ("Mise en œuvre des mesures", 3.0, None, True),
        ("Exercice et contrôle", 1.0, None, False),
    ],
    "Accompagnement": [
        ("Cadrage avec les communes partenaires", 1.0, None, False),
        ("Recrutement et formation", 1.5, None, False),
        ("Permanences et ateliers", 3.5, None, False),
        ("Bilan et suites", 0.7, None, False),
    ],
}
#: Avancement réel rapporté au temps écoulé, selon la météo : un projet en difficulté traîne
LAG = {C: 1.0, S: 0.8, R: 0.6}


def P(
    name: str,
    kind: str,
    weather: Weather,
    invest: int,
    run: int,
    start: int,
    end: int,
    manager: str,
    team: str,
    objective: str,
    *,
    final: tuple[str, MilestoneKind] | None = None,
    slip: int = 0,
    vendor: str | None = None,
    risks: list | None = None,
    note: str = "",
    before: Weather | None = None,
    upkeep: int | None = None,
    method: Method = Method.waterfall,
) -> dict:
    """Un projet ou sous-projet du jeu : budgets en k€ TTC (investissement, fonctionnement de
    l'exercice), dates en jours depuis aujourd'hui, `slip` : jours de retard d'un jalon protégé."""
    return locals()


def risk(label, category, p, i, strategy, state, action, owner=None):
    return (label, category, p, i, strategy, state, action, owner)


RC, RS = RiskCategory, RiskStrategy
ID, TR, CT, OC = (
    RiskState.identified,
    RiskState.treating,
    RiskState.controlled,
    RiskState.occurred,
)

# --- Programmes : portefeuille, nom, responsable, objectif, sous-projets ---
PROGRAMS = [
    (
        "num",
        "Programme SIRH et paie mutualisés",
        "Laurent Pujade",
        "Un seul système de ressources humaines pour la métropole et les communes volontaires, "
        "de la carrière à la paie, avec un portail pour les 9 000 agents.",
        [
            P(
                "SIRH : socle et gestion administrative",
                "Application",
                S,
                1450,
                320,
                -300,
                160,
                "Céline Marquet",
                "Applications métier",
                "Remplacer les trois logiciels de gestion du personnel hérités de la fusion.",
                final=("Bascule du socle RH", MilestoneKind.contractual),
                risks=[
                    risk(
                        "Qualité des données de carrière reprises",
                        RC.technical,
                        3,
                        3,
                        RS.reduce,
                        TR,
                        "Campagne de fiabilisation par les gestionnaires, trois lots de reprise",
                        "Céline Marquet",
                    ),
                    risk(
                        "Disponibilité des gestionnaires RH pendant la recette",
                        RC.organisation,
                        2,
                        3,
                        RS.reduce,
                        ID,
                        "Calendrier de recette arrêté avec la direction des ressources humaines",
                    ),
                ],
                note="Reprise des données plus longue que prévu ; recette décalée de trois "
                "semaines.",
                before=C,
                upkeep=180,
            ),
            P(
                "Paie mutualisée avec les communes volontaires",
                "Application",
                R,
                680,
                210,
                -120,
                240,
                "Céline Marquet",
                "Applications métier",
                "Produire la paie de 14 communes membres sur la plateforme métropolitaine.",
                final=("Première paie en double commande", MilestoneKind.contractual),
                slip=35,
                risks=[
                    risk(
                        "Paie de janvier sans double commande si le paramétrage glisse",
                        RC.planning,
                        3,
                        4,
                        RS.reduce,
                        TR,
                        "Paie parallèle sur deux mois, ancien logiciel maintenu jusqu'en mars",
                        "Céline Marquet",
                    ),
                    risk(
                        "Conventions de mutualisation non votées par deux communes",
                        RC.legal,
                        2,
                        3,
                        RS.accept,
                        ID,
                        "Délibérations inscrites aux conseils municipaux du prochain trimestre",
                    ),
                    risk(
                        "Départ de l'experte paie du titulaire",
                        RC.vendor,
                        3,
                        3,
                        RS.transfer,
                        OC,
                        "Pénalités prévues au marché ; remplaçante demandée sous quinze jours",
                    ),
                ],
                note="Le titulaire a perdu son experte paie ; le jalon de double commande est "
                "menacé.",
                before=S,
            ),
            P(
                "Portail agent et entretiens annuels",
                "Application",
                C,
                240,
                60,
                60,
                330,
                "Céline Marquet",
                "Applications métier",
                "Bulletins, congés et entretiens annuels en ligne pour tous les agents.",
                final=("Ouverture du portail agent", MilestoneKind.internal),
            ),
        ],
    ),
    (
        "mob",
        "Programme Information voyageurs et billettique",
        "Bastien Roumégoux",
        "Une information voyageurs fiable en temps réel et un titre de transport unique, payable "
        "sans contact, sur les 140 lignes du réseau métropolitain.",
        [
            P(
                "Information voyageurs en temps réel",
                "Application",
                S,
                2100,
                380,
                -240,
                200,
                "Bastien Roumégoux",
                "Applications métier",
                "Horaires en temps réel aux arrêts, dans l'application et en données ouvertes.",
                final=("Mise en service sur les lignes structurantes", MilestoneKind.contractual),
                risks=[
                    risk(
                        "Équipement embarqué incomplet sur les bus anciens",
                        RC.technical,
                        3,
                        2,
                        RS.reduce,
                        TR,
                        "Rétrofit de 80 véhicules programmé avec l'exploitant",
                        "Bastien Roumégoux",
                    ),
                ],
                note="Écart de géolocalisation sur deux dépôts, en cours d'analyse.",
            ),
            P(
                "Billettique sans contact et paiement par carte bancaire",
                "Application",
                R,
                3400,
                520,
                -330,
                150,
                "Bastien Roumégoux",
                "Applications métier",
                "Remplacer les valideurs et permettre de payer son trajet par carte bancaire.",
                final=("Validation par carte bancaire sur le tramway", MilestoneKind.contractual),
                slip=45,
                vendor="Sémaphore Mobilité",
                risks=[
                    risk(
                        "Certification bancaire des valideurs non obtenue à temps",
                        RC.vendor,
                        4,
                        4,
                        RS.reduce,
                        TR,
                        "Point hebdomadaire avec le titulaire et l'organisme certificateur",
                        "Bastien Roumégoux",
                    ),
                    risk(
                        "Dépassement du marché par avenants successifs",
                        RC.budget,
                        3,
                        3,
                        RS.reduce,
                        TR,
                        "Revue des avenants en comité de programme avant tout engagement",
                        "Sandrine Ollier",
                    ),
                    risk(
                        "Conformité de la monétique (norme de sécurité des cartes)",
                        RC.security,
                        2,
                        4,
                        RS.transfer,
                        ID,
                        "Audit de conformité à la charge du titulaire avant mise en service",
                        "Karima Benali",
                    ),
                ],
                note="Certification bancaire des valideurs repoussée par le titulaire ; "
                "avenant n° 3 en discussion.",
                before=S,
                upkeep=310,
            ),
            P(
                "Application mobile des mobilités",
                "Application",
                C,
                650,
                140,
                -60,
                280,
                "Bastien Roumégoux",
                "Applications métier",
                "Itinéraires, achat de titres et alertes trafic dans une seule application.",
                final=("Publication dans les magasins d'applications", MilestoneKind.internal),
                method=Method.kanban,
            ),
        ],
    ),
    (
        "eau",
        "Programme Eau et assainissement connectés",
        "Aurélie Tessier",
        "Mieux connaître les consommations, détecter les fuites et superviser les ouvrages "
        "d'assainissement depuis la régie métropolitaine de l'eau.",
        [
            P(
                "Télérelève des compteurs d'eau (première tranche)",
                "Infrastructure",
                S,
                2800,
                240,
                -200,
                300,
                "Aurélie Tessier",
                "Données et SIG",
                "Équiper 120 000 compteurs d'un module radio et facturer sur index réels.",
                final=("Fin de pose de la première tranche", MilestoneKind.contractual),
                vendor="Aiguade Télérelève",
                risks=[
                    risk(
                        "Couverture radio insuffisante dans les centres anciens",
                        RC.technical,
                        3,
                        2,
                        RS.reduce,
                        TR,
                        "Antennes complémentaires sur les châteaux d'eau, campagne de mesure",
                        "Aurélie Tessier",
                    ),
                    risk(
                        "Opposition d'abonnés à la pose du module radio",
                        RC.organisation,
                        2,
                        2,
                        RS.accept,
                        ID,
                        "Information préalable par courrier, relève manuelle maintenue au cas "
                        "par cas",
                    ),
                ],
                note="Rythme de pose en deçà du prévu dans deux secteurs.",
            ),
            P(
                "Supervision des stations d'épuration",
                "Infrastructure",
                C,
                900,
                150,
                -150,
                210,
                "Aurélie Tessier",
                "Infrastructures et réseaux",
                "Superviser les 38 stations depuis un poste central, isolé du réseau bureautique.",
                final=("Raccordement de la dernière station", MilestoneKind.internal),
                risks=[
                    risk(
                        "Exposition des automates industriels aux attaques",
                        RC.security,
                        2,
                        4,
                        RS.reduce,
                        TR,
                        "Réseau industriel cloisonné, accès distants par bastion",
                        "Karima Benali",
                    ),
                ],
            ),
            P(
                "Gestion patrimoniale des réseaux d'eau",
                "Données",
                C,
                420,
                90,
                30,
                390,
                "Aurélie Tessier",
                "Données et SIG",
                "Prioriser le renouvellement des 6 000 km de canalisations selon leur état.",
                final=("Premier plan pluriannuel de renouvellement", MilestoneKind.internal),
            ),
        ],
    ),
    (
        "num",
        "Programme Plateforme de données et SIG métropolitain",
        "Émilie Courtade",
        "Un socle de données commun aux directions et aux communes : référentiels partagés, "
        "système d'information géographique unifié, données ouvertes.",
        [
            P(
                "Socle de données et catalogue ouvert",
                "Données",
                C,
                780,
                260,
                -210,
                180,
                "Vincent Lacroix",
                "Données et SIG",
                "Entrepôt de données, catalogue et publication en données ouvertes.",
                final=("Ouverture du catalogue", MilestoneKind.internal),
                risks=[
                    risk(
                        "Données personnelles publiées par erreur",
                        RC.legal,
                        1,
                        4,
                        RS.avoid,
                        CT,
                        "Revue par le délégué à la protection des données avant chaque publication",
                        "Vincent Lacroix",
                    ),
                ],
            ),
            P(
                "SIG métropolitain unifié",
                "Données",
                S,
                540,
                180,
                -160,
                220,
                "Vincent Lacroix",
                "Données et SIG",
                "Remplacer les SIG des anciens territoires par un outil unique, ouvert aux "
                "communes.",
                final=("Bascule des services urbanisme", MilestoneKind.internal),
                risks=[
                    risk(
                        "Hétérogénéité des couches héritées des anciens territoires",
                        RC.technical,
                        3,
                        2,
                        RS.reduce,
                        TR,
                        "Modèle de données commun, reprise par thème",
                        "Léa Fabre",
                    ),
                ],
                note="Reprise du cadastre plus lourde qu'estimée.",
            ),
            P(
                "Référentiel des adresses et des bâtiments",
                "Données",
                C,
                180,
                60,
                -90,
                120,
                "Léa Fabre",
                "Données et SIG",
                "Une adresse unique et certifiée par bâtiment, partagée avec les communes.",
                final=("Référentiel certifié", MilestoneKind.internal),
            ),
        ],
    ),
    (
        "cyb",
        "Programme NIS2 et centre opérationnel de sécurité",
        "Karima Benali",
        "Mettre la métropole, entité essentielle, en conformité avec la directive NIS2 et "
        "surveiller ses systèmes jour et nuit.",
        [
            P(
                "Mise en conformité NIS2 (entité essentielle)",
                "Sécurité",
                S,
                450,
                180,
                -180,
                200,
                "Karima Benali",
                "Cybersécurité",
                "Enregistrement auprès de l'autorité, analyse de risques, mesures et preuves.",
                final=("Déclaration de conformité à l'autorité", MilestoneKind.regulatory),
                risks=[
                    risk(
                        "Périmètre des systèmes essentiels mal délimité",
                        RC.legal,
                        2,
                        3,
                        RS.reduce,
                        TR,
                        "Cartographie validée par la direction générale",
                        "Karima Benali",
                    ),
                    risk(
                        "Mesures non financées au budget de l'an prochain",
                        RC.budget,
                        3,
                        3,
                        RS.reduce,
                        ID,
                        "Inscription au débat d'orientation budgétaire",
                        "Nathalie Ferrand",
                    ),
                ],
                note="Cartographie terminée ; financement des mesures à confirmer. La loi de "
                "transposition avance au Parlement, qui renforce les obligations des "
                "collectivités (" + NEWS["nis2_an"] + ") : on garde notre calendrier.",
            ),
            P(
                "Centre opérationnel de sécurité (SOC)",
                "Sécurité",
                R,
                600,
                900,
                -150,
                120,
                "Karima Benali",
                "Cybersécurité",
                "Surveillance des journaux et réponse aux incidents, 24 heures sur 24.",
                final=("Surveillance continue opérationnelle", MilestoneKind.contractual),
                slip=30,
                risks=[
                    risk(
                        "Faux positifs en nombre : alertes ignorées",
                        RC.security,
                        3,
                        4,
                        RS.reduce,
                        TR,
                        "Règles de détection revues chaque semaine avec le prestataire",
                        "Karima Benali",
                    ),
                    risk(
                        "Deux postes d'analyste non pourvus",
                        RC.organisation,
                        4,
                        3,
                        RS.transfer,
                        OC,
                        "Astreinte confiée au prestataire en attendant les recrutements",
                        "Thierry Valade",
                    ),
                ],
                note="Recrutements infructueux ; le prestataire assure les nuits.",
                before=S,
                upkeep=420,
            ),
            P(
                "Gestion des identités et double authentification",
                "Sécurité",
                C,
                520,
                140,
                -100,
                160,
                "Damien Estève",
                "Infrastructures et réseaux",
                "Un compte unique par agent, double authentification sur les accès sensibles.",
                final=("Double authentification généralisée", MilestoneKind.internal),
            ),
        ],
    ),
]

PROJECTS = [
    (
        "cyb",
        P(
            "Plan de continuité et de reprise informatique",
            "Sécurité",
            S,
            750,
            120,
            -120,
            240,
            "Thierry Valade",
            "Infrastructures et réseaux",
            "Reprendre les services vitaux en moins de 48 heures après un sinistre majeur.",
            final=("Exercice de reprise grandeur nature", MilestoneKind.internal),
            risks=[
                risk(
                    "Dépendances entre applications mal connues",
                    RC.technical,
                    3,
                    3,
                    RS.reduce,
                    TR,
                    "Cartographie des flux avec chaque pôle",
                    "Thierry Valade",
                ),
            ],
            note="Bilan d'impact terminé ; la cartographie des dépendances prend du retard.",
        ),
    ),
    (
        "cyb",
        P(
            "Sauvegardes immuables et salle de secours",
            "Infrastructure",
            C,
            380,
            60,
            -200,
            40,
            "Damien Estève",
            "Infrastructures et réseaux",
            "Des sauvegardes non modifiables, hors ligne, dans une seconde salle distante.",
            final=("Test de restauration complet", MilestoneKind.internal),
        ),
    ),
    (
        "num",
        P(
            "Archivage électronique à valeur probatoire",
            "Application",
            C,
            420,
            110,
            -90,
            270,
            "Pauline Gimenez",
            "Applications métier",
            "Verser délibérations, marchés et dossiers RH dans un système d'archivage conforme.",
            final=("Premier versement des délibérations", MilestoneKind.internal),
        ),
    ),
    (
        "num",
        P(
            "Gestion de la relation usagers (GRU)",
            "Application",
            S,
            690,
            230,
            -180,
            210,
            "Pauline Gimenez",
            "Usages et proximité",
            "Un compte usager unique, un suivi des demandes de bout en bout, accessible à tous.",
            final=("Audit d'accessibilité du portail usagers", MilestoneKind.regulatory),
            risks=[
                risk(
                    "Accessibilité du portail non conforme au référentiel",
                    RC.legal,
                    2,
                    3,
                    RS.reduce,
                    TR,
                    "Audit intermédiaire et corrections avant l'audit final",
                    "Pauline Gimenez",
                ),
                risk(
                    "Directions métier peu disponibles pour décrire leurs démarches",
                    RC.organisation,
                    3,
                    2,
                    RS.reduce,
                    ID,
                    "Ateliers par direction, une démarche pilote chacune",
                ),
            ],
            note="Trois directions sur huit ont décrit leurs démarches.",
            before=C,
        ),
    ),
    (
        "num",
        P(
            "Aide à l'instruction des autorisations d'urbanisme",
            "Application",
            S,
            160,
            90,
            -45,
            240,
            "Vincent Lacroix",
            "Applications métier",
            "Un outil d'intelligence artificielle propose aux instructeurs les pièces manquantes "
            "et les règles du plan local d'urbanisme applicables. L'instructeur décide toujours ; "
            "expérimentation encadrée par une analyse d'impact et inscrite au registre des "
            "algorithmes publics.",
            final=("Décision de généralisation en comité", MilestoneKind.internal),
            risks=[
                risk(
                    "Erreur de l'outil reprise sans contrôle dans une décision",
                    RC.legal,
                    2,
                    4,
                    RS.reduce,
                    TR,
                    "Validation humaine systématique, échantillon contrôlé chaque mois",
                    "Vincent Lacroix",
                ),
                risk(
                    "Données personnelles des pétitionnaires hébergées hors de l'Union européenne",
                    RC.legal,
                    2,
                    4,
                    RS.avoid,
                    CT,
                    "Hébergement en France exigé au marché ; analyse d'impact validée par le "
                    "délégué à la protection des données",
                    "Karima Benali",
                ),
                risk(
                    "Adhésion des instructeurs",
                    RC.organisation,
                    3,
                    2,
                    RS.reduce,
                    ID,
                    "Instructeurs volontaires associés au choix des cas d'usage",
                ),
            ],
            note="Expérimentation sur deux communes pilotes ; analyse d'impact validée.",
        ),
    ),
    (
        "com",
        P(
            "Fibre et réseau métropolitain",
            "Infrastructure",
            R,
            4200,
            350,
            -400,
            260,
            "Rachid Haddad",
            "Infrastructures et réseaux",
            "Raccorder en fibre les 92 mairies et 310 sites publics au réseau haut débit "
            "métropolitain.",
            final=("Raccordement des 92 mairies", MilestoneKind.contractual),
            slip=60,
            vendor="Opale Réseaux",
            risks=[
                risk(
                    "Retards de génie civil sur les communes de collines",
                    RC.vendor,
                    4,
                    3,
                    RS.reduce,
                    OC,
                    "Équipe de pose supplémentaire demandée au titulaire",
                    "Rachid Haddad",
                ),
                risk(
                    "Permissions de voirie délivrées tardivement",
                    RC.planning,
                    3,
                    3,
                    RS.reduce,
                    TR,
                    "Dossiers groupés par commune, référent voirie désigné",
                ),
                risk(
                    "Hausse du prix des fourreaux et du cuivre",
                    RC.budget,
                    2,
                    3,
                    RS.accept,
                    ID,
                    "Révision des prix plafonnée au marché",
                    "Florent Agostini",
                ),
            ],
            note="Génie civil en retard sur 17 communes ; le raccordement des mairies glisse "
            "de deux mois.",
            before=S,
        ),
    ),
    (
        "com",
        P(
            "Guichet numérique des communes membres",
            "Application",
            C,
            310,
            120,
            -150,
            90,
            "Mathieu Arnal",
            "Usages et proximité",
            "Un portail où chaque commune demande un service, suit ses dossiers et ses "
            "conventions.",
            final=("Ouverture aux 92 communes", MilestoneKind.internal),
        ),
    ),
    (
        "com",
        P(
            "Inclusion numérique : conseillers numériques",
            "Accompagnement",
            S,
            40,
            610,
            -270,
            90,
            "Marion Delpech",
            "Usages et proximité",
            "Vingt-quatre conseillers numériques dans les mairies et les maisons de services.",
            final=("Bilan annuel aux financeurs", MilestoneKind.contractual),
            risks=[
                risk(
                    "Fin du cofinancement de l'État sur une partie des postes",
                    RC.budget,
                    3,
                    3,
                    RS.accept,
                    ID,
                    "Scénarios de reprise par les communes présentés en conférence des maires",
                    "Mathieu Arnal",
                ),
            ],
            note="Cofinancement incertain pour l'an prochain : les associations d'élus "
            "alertent sur la baisse des crédits de l'État (" + NEWS["inclusion"] + ").",
            method=Method.kanban,
        ),
    ),
    (
        "com",
        P(
            "Postes de travail des petites communes",
            "Infrastructure",
            C,
            520,
            80,
            -60,
            200,
            "Rachid Haddad",
            "Infrastructures et réseaux",
            "Fournir et maintenir les postes des 41 communes de moins de 3 500 habitants.",
            final=("Dernière commune équipée", MilestoneKind.internal),
            method=Method.kanban,
        ),
    ),
    (
        "com",
        P(
            "Parapheur et télétransmission des actes mutualisés",
            "Application",
            C,
            120,
            45,
            20,
            200,
            "Yanis Cherki",
            "Applications métier",
            "Signature électronique et envoi des actes au contrôle de légalité pour les "
            "communes adhérentes.",
            final=("Premières communes raccordées", MilestoneKind.internal),
        ),
    ),
    (
        "eau",
        P(
            "Numérique responsable : plan de sobriété",
            "Accompagnement",
            C,
            90,
            70,
            -100,
            260,
            "Sandrine Ollier",
            "Pilotage et achats",
            "Allonger la durée de vie du matériel, mesurer et réduire l'empreinte des services "
            "numériques.",
            final=("Rapport annuel de sobriété numérique", MilestoneKind.regulatory),
            method=Method.kanban,
        ),
    ),
    (
        "mob",
        P(
            "Supervision du trafic et des carrefours à feux",
            "Infrastructure",
            C,
            1300,
            200,
            -60,
            420,
            "Bastien Roumégoux",
            "Infrastructures et réseaux",
            "Piloter 650 carrefours à feux depuis le poste central et prioriser bus et tramways.",
            final=("Priorité aux feux sur la ligne de tramway 2", MilestoneKind.internal),
        ),
    ),
]

PROGRAM_ICONS = {
    "Programme SIRH et paie mutualisés": "users",
    "Programme Information voyageurs et billettique": "bus",
    "Programme Eau et assainissement connectés": "droplet",
    "Programme Plateforme de données et SIG métropolitain": "database",
    "Programme NIS2 et centre opérationnel de sécurité": "shield-lock",
    "Plan de continuité et de reprise informatique": "server",
    "Sauvegardes immuables et salle de secours": "cloud",
    "Archivage électronique à valeur probatoire": "file-text",
    "Gestion de la relation usagers (GRU)": "headset",
    "Aide à l'instruction des autorisations d'urbanisme": "bulb",
    "Fibre et réseau métropolitain": "network",
    "Guichet numérique des communes membres": "building-community",
    "Inclusion numérique : conseillers numériques": "heart-handshake",
    "Postes de travail des petites communes": "device-desktop",
    "Parapheur et télétransmission des actes mutualisés": "certificate",
    "Numérique responsable : plan de sobriété": "leaf",
    "Supervision du trafic et des carrefours à feux": "traffic-lights",
}
UNIT_ICONS = {
    ROOT: "building-bank",
    DSI: "device-desktop",
    "Infrastructures et sécurité": "shield-lock",
    "Applications métier": "code",
    "Données et SIG": "map-pin",
    "Usages et proximité": "users",
    "Pilotage et achats": "coin-euro",
}

# --- Demandes des communes et des directions (Arbitrage) ---
# titre, demandeur, personne du jeu (ou None), urgence, statut, portefeuille, besoin,
# notes (critères par défaut), estimation (k€, équipe, jours/mois, mois), décision
REQUESTS = [
    (
        "Raccordement de la mairie annexe de Vaugrenade à la fibre",
        "Agnès Morvan",
        "Agnès Morvan",
        Urgency.high,
        RequestStatus.arbitration,
        "com",
        "La mairie annexe accueille l'état civil et l'agence postale sur une liaison ADSL "
        "saturée ; les rendez-vous sont annulés plusieurs fois par mois.",
        [4, 3, 4, 4, 3],
        (85, "Infrastructures et réseaux", 3, 4),
        None,
    ),
    (
        "Prise de rendez-vous en ligne pour l'état civil",
        "Mairie de Rochebelle-sur-Rive (secrétariat général)",
        None,
        Urgency.normal,
        RequestStatus.arbitration,
        "com",
        "Les demandes de titres d'identité saturent l'accueil téléphonique ; la commune "
        "souhaite l'outil déjà utilisé par la métropole.",
        [4, 2, 3, 3, 4],
        (40, "Usages et proximité", 2, 3),
        None,
    ),
    (
        "Stockage mutualisé des images de vidéoprotection",
        "Mairie de Port-Ondine (police municipale)",
        None,
        Urgency.normal,
        RequestStatus.arbitration,
        "cyb",
        "Les enregistreurs de six communes arrivent en fin de vie ; un stockage commun, "
        "sécurisé et à durée de conservation maîtrisée, éviterait six achats séparés.",
        [3, 3, 3, 3, 2],
        (210, "Infrastructures et réseaux", 4, 6),
        None,
    ),
    (
        "Diagnostic et accompagnement cyber des petites communes",
        "Mairie de Mont-Aiguier (direction générale)",
        None,
        Urgency.critical,
        RequestStatus.arbitration,
        "cyb",
        "Deux communes membres ont subi un rançongiciel cette année. Les plus petites n'ont "
        "ni sauvegarde testée ni double authentification.",
        [4, 5, 4, 5, 3],
        (120, "Cybersécurité", 4, 8),
        None,
    ),
    (
        "Paie des agents communaux par la métropole",
        "Mairie de Fontcalme-les-Pins (ressources humaines)",
        None,
        Urgency.normal,
        RequestStatus.review,
        "num",
        "Le logiciel de paie de la commune n'est plus maintenu au 31 décembre de l'an prochain.",
        [3, 4, 4, 3, 3],
        None,
        None,
    ),
    (
        "Écrans d'information voyageurs dans les pôles d'échanges",
        "Direction des mobilités",
        None,
        Urgency.normal,
        RequestStatus.submitted,
        "mob",
        "Afficher les départs bus, tramway et train sur un même écran dans les six pôles "
        "d'échanges.",
        [],
        None,
        None,
    ),
    (
        "Logiciel de gestion des cimetières",
        "Mairie de Sainte-Brune-des-Rives (état civil)",
        None,
        Urgency.low,
        RequestStatus.on_hold,
        "com",
        "Registres papier et plans des concessions à numériser.",
        [2, 1, 2, 2, 4],
        None,
        "En attente : un outil commun sera proposé aux communes intéressées après le "
        "recensement des besoins de l'an prochain.",
    ),
    (
        "Application de signalement des incidents de voirie",
        "Mairie de Rochebelle-sur-Rive (services techniques)",
        None,
        Urgency.normal,
        RequestStatus.rejected,
        "num",
        "Permettre aux habitants de signaler nids-de-poule et éclairage en panne.",
        [3, 1, 2, 1, 3],
        None,
        "Non retenue : le portail de relation usagers couvre déjà ces signalements ; la "
        "commune y sera raccordée.",
    ),
    (
        "Accès au SIG métropolitain pour les services urbanisme communaux",
        "Agnès Morvan",
        "Agnès Morvan",
        Urgency.normal,
        RequestStatus.accepted,
        "num",
        "Consulter le cadastre et les réseaux sans redemander les extraits à la métropole.",
        [4, 2, 4, 3, 4],
        None,
        "Acceptée : intégrée au SIG métropolitain unifié, ouverture aux communes à sa bascule.",
    ),
]


def load_dataset(session: Session, tenant: Tenant, domain: str) -> None:
    """Jeu d'exemple « Métropole » d'un essai (app/organisation/sample_data.py)."""
    seed_metropole(session, tenant, domain)
    from demo.seed_governance import add_governance

    add_governance(session, tenant)  # séances, décisions, actions et risques (0.3.4)
    from demo.seed_planning import add_links_and_actuals

    add_links_and_actuals(session, tenant, freeze=True)  # liens DD et FF, dates réelles (0.4.0)


def seed_metropole(
    session: Session, tenant: Tenant, domain: str, today: date | None = None
) -> Tenant:
    today = today or date.today()
    t = tenant.id
    year = today.year
    tenant.sector = "public"
    tenant.plan_name = "Schéma directeur du numérique métropolitain"
    tenant.plan_start = date(year - 1, 1, 1)
    tenant.plan_end = date(year + 3, 12, 31)
    tenant.plan_milestones = [
        {"date": f"{year}-12-11", "label": f"Vote du budget primitif {year + 1}"},
        {"date": f"{year + 1}-06-30", "label": "Bilan à mi-parcours du schéma directeur"},
    ]

    # Structure : direction générale, direction du numérique, pôles
    root = OrgUnit(tenant_id=t, name=ROOT)
    session.add(root)
    session.flush()
    dsi = OrgUnit(tenant_id=t, name=DSI, parent_id=root.id)
    session.add(dsi)
    session.flush()
    poles = {name: OrgUnit(tenant_id=t, name=name, parent_id=dsi.id) for name in POLES}
    session.add_all(poles.values())
    session.flush()
    teams = {
        name: Team(
            tenant_id=t, org_unit_id=poles[pole].id, name=name, monthly_capacity_days=capacity
        )
        for name, (pole, _, capacity) in TEAMS.items()
    }
    session.add_all(teams.values())
    types = {name: ProjectType(tenant_id=t, name=name) for name in TYPES}
    session.add_all(types.values())
    companies = {
        name: Company(tenant_id=t, kind=CompanyKind.supplier, name=name) for name in COMPANIES
    }
    session.add_all(companies.values())
    portfolios = {
        key: Portfolio(tenant_id=t, org_unit_id=poles[pole].id, name=name, fiscal_year=year)
        for key, name, pole in PORTFOLIOS
    }
    session.add_all(portfolios.values())
    session.flush()
    for name, (_, rate, _) in TEAMS.items():
        session.add(
            DailyRate(
                tenant_id=t,
                team_id=teams[name].id,
                amount=rate,
                valid_from=date(year, 1, 1),
                updated_by="Sandrine Ollier",
            )
        )

    # Personnes
    users: dict[str, User] = {}
    for login, name, title, account, role, team in PEOPLE:
        email = f"{login}@{domain}"
        user = session.scalar(select(User).where(User.email == email))
        if user is None:
            user = User(email=email, name=name, title=title)
            session.add(user)
            session.flush()
        users[name] = user
        session.add(
            Membership(
                tenant_id=t,
                user_id=user.id,
                account_type=account,
                company_id=companies["Opale Réseaux"].id if account == AccountType.vendor else None,
                expires_on=today + timedelta(days=365) if account != AccountType.member else None,
            )
        )
        if role:
            session.add(RoleAssignment(tenant_id=t, user_id=user.id, scope=Scope.tenant, role=role))
        if team:
            session.add(TeamMember(team_id=teams[team].id, user_id=user.id))
    for name, pole in POLE_PILOTS.items():
        session.add(
            RoleAssignment(
                tenant_id=t,
                user_id=users[name].id,
                scope=Scope.org_unit,
                scope_id=poles[pole].id,
                role=Role.pilot,
            )
        )
    session.flush()

    d = lambda n: today + timedelta(days=n)  # noqa: E731
    rank = 0

    def grant(project: Project, who: str | None, role: Role) -> None:
        if who in users:
            session.add(
                RoleAssignment(
                    tenant_id=t,
                    user_id=users[who].id,
                    scope=Scope.project,
                    scope_id=project.id,
                    role=role,
                )
            )

    def build(spec: dict, portfolio: Portfolio, parent: Project | None) -> Project:
        nonlocal rank
        rank += 1
        budget = (spec["invest"] + spec["run"]) * 1000
        project = Project(
            tenant_id=t,
            portfolio_id=portfolio.id,
            parent_id=parent.id if parent else None,
            type_id=types[spec["kind"]].id,
            kind=ProjectKind.subproject if parent else ProjectKind.project,
            method=spec["method"],
            rank=None if parent else rank,
            name=spec["name"],
            objective=DESCRIPTIONS.get(spec["name"], spec["objective"]),
            manager=spec["manager"],
            weather=spec["weather"],
            progress=0,
            budget_planned=budget,
            running_maintenance=spec["upkeep"] * 1000 if spec["upkeep"] else None,
            start_date=d(spec["start"]),
            end_date=d(spec["end"]),
        )
        session.add(project)
        session.flush()
        if parent is None:
            grant(project, spec["manager"], Role.manager)
        elif spec["manager"] != parent.manager:
            grant(project, spec["manager"], Role.manager)
        session.add(
            RoleAssignment(
                tenant_id=t,
                team_id=teams[spec["team"]].id,
                scope=Scope.project,
                scope_id=project.id,
                role=Role.contributor,
            )
        )
        if spec["vendor"] == "Opale Réseaux":
            grant(project, "Grégory Pellet", Role.contributor)
        _plan(session, project, spec, teams, companies, users, today)
        session.flush()
        session.refresh(project)
        sync_project(project)
        _money(session, project, spec, today)
        _risks(session, project, spec, users, today)
        _weather(session, project, spec)
        return project

    for key, name, manager, objective, subs in PROGRAMS:
        rank += 1
        program = Project(
            tenant_id=t,
            portfolio_id=portfolios[key].id,
            type_id=types[subs[0]["kind"]].id,
            kind=ProjectKind.program,
            method=Method.waterfall,
            rank=rank,
            name=name,
            objective=DESCRIPTIONS.get(name, objective),
            manager=manager,
            weather=max((s["weather"] for s in subs), key=[C, S, R].index),
            progress=0,
            budget_planned=0,
            sponsor_id=users["Nathalie Ferrand"].id,
            start_date=d(min(s["start"] for s in subs)),
            end_date=d(max(s["end"] for s in subs)),
        )
        session.add(program)
        session.flush()
        grant(program, manager, Role.manager)
        children = [build(spec, portfolios[key], program) for spec in subs]
        program.start_date = min(c.start_date for c in children)
        program.end_date = max(c.end_date for c in children)
        program.progress = round(sum(c.progress for c in children) / len(children))
        session.add(
            WeatherReport(
                tenant_id=t,
                project_id=program.id,
                weather=program.weather,
                author=manager,
                comment="Synthèse du comité de programme",
            )
        )
    for key, spec in PROJECTS:
        build(spec, portfolios[key], None)
    session.flush()

    _requests(session, tenant, users, portfolios, teams, today)
    _icons(session, tenant)
    _exchanges(session, tenant, users, today)
    _documents(session, tenant, users)
    session.flush()
    _load(session, tenant, users, today)
    seed_skills(session, tenant, today, [users["Aurélie Tessier"], users["Pauline Gimenez"]])
    from demo.seed_gains import add_gains

    add_gains(session, tenant, today)
    session.flush()
    return tenant


#: Charge par personne (0.4.2) : deux personnes surchargées sur plusieurs projets (part de leur
#: temps sur chaque tâche), une tâche partagée à deux, un temps partiel, une absence
OVERLOADED = {"Céline Marquet": (2, 0.5), "Rachid Haddad": (3, 0.4)}


def _load(session: Session, tenant: Tenant, users: dict[str, User], today: date) -> None:
    from app.core.holidays import count_working_days
    from app.models import Absence, TaskAssignment

    t = tenant.id
    soon, later = today + timedelta(days=7), today + timedelta(days=42)
    free = list(
        session.scalars(
            select(Task)
            .where(
                Task.tenant_id == t,
                Task.kind == TaskKind.task,
                Task.progress < 100,
                Task.vendor.is_(False),
                Task.start_date <= soon,
                Task.end_date >= later,
            )
            .order_by(Task.end_date, Task.name)
        )
    )

    led: set = set()

    def take(task: Task, who: User, pct: int, share: float) -> None:
        session.add(
            TaskAssignment(tenant_id=t, task_id=task.id, user_id=who.id, allocation_pct=pct)
        )
        # Le jeu donne un responsable à chaque tâche en cours : la première personne affectée le
        # devient, comme la reprise de la migration (une ligne à 100 % par responsable)
        if task.id not in led:
            task.assignee_id = who.id
            led.add(task.id)
        days = count_working_days(max(task.start_date, today), task.end_date)
        task.effort = round(days * share / (1 - task.progress / 100), 1)

    used: set = set()
    for name, (count, share) in OVERLOADED.items():
        projects: set = set()
        for task in free:
            if len(projects) >= count:
                break
            if task.id in used or task.project_id in projects:
                continue
            take(task, users[name], 100, share)
            used.add(task.id)
            projects.add(task.project_id)
    # Une tâche partagée à deux, chacune à 50 % : l'effort est celui d'un plein temps, chacune en
    # porte la moitié (unités de MS Project)
    shared = next((x for x in free if x.id not in used), None)
    if shared is not None:
        for name in ("Aurélie Tessier", "Pauline Gimenez"):
            take(shared, users[name], 50, 1.0)
    # Un temps partiel (80 %, du lundi au jeudi) et une absence de deux semaines
    part = session.scalar(
        select(Membership).where(
            Membership.tenant_id == t, Membership.user_id == users["Pauline Gimenez"].id
        )
    )
    if part is not None:
        part.work_pct, part.work_days = 80, "1234"
    first = today + timedelta(days=14)
    session.add(
        Absence(
            tenant_id=t,
            user_id=users["Aurélie Tessier"].id,
            start_date=first,
            end_date=first + timedelta(days=11),
        )
    )


def _plan(session, project, spec, teams, companies, users, today) -> None:
    """Planning type du projet : phases réparties sur sa durée, avancement selon le temps écoulé
    et la météo, jalon final (protégé et menacé quand `slip` est donné)."""
    t = project.tenant_id
    start, end = project.start_date, project.end_date
    phases = PHASES[spec["kind"]]
    span = (end - start).days
    total = sum(w for _, w, _, _ in phases)
    lag = LAG[spec["weather"]]
    manager = users.get(spec["manager"])
    cursor = start
    for order, (name, weight, team, delegated) in enumerate(phases):
        last = order == len(phases) - 1
        s = cursor
        e = end if last else max(s, start + timedelta(days=round(span * weight / total) - 1))
        cursor = e + timedelta(days=1)
        if s > today:
            progress = 0
        elif e < today:
            # Un projet en difficulté n'a pas tout à fait fini sa phase précédente
            progress = 100 if lag == 1.0 or e < today - timedelta(days=60) else 85
        else:
            elapsed = ((today - s).days + 1) / ((e - s).days + 1)
            progress = max(5, round(100 * elapsed * lag / 5) * 5)
        vendor = companies.get(spec["vendor"]) if delegated else None
        own = team is None
        session.add(
            Task(
                tenant_id=t,
                project_id=project.id,
                kind=TaskKind.task,
                name=name,
                start_date=s,
                end_date=e,
                progress=min(progress, 100),
                team_id=teams[team or spec["team"]].id,
                company_id=vendor.id if vendor else None,
                vendor=vendor is not None,
                owner=spec["manager"] if own and manager else None,
                assignee_id=manager.id if own and manager and not vendor else None,
                sort_order=order,
            )
        )
    # Comité de pilotage à mi-parcours, puis le jalon final
    middle = start + timedelta(days=span // 2)
    session.add(
        Task(
            tenant_id=t,
            project_id=project.id,
            kind=TaskKind.milestone,
            name="Comité de pilotage à mi-parcours",
            start_date=middle,
            end_date=middle,
            milestone_kind=MilestoneKind.internal,
            sort_order=len(phases),
        )
    )
    if spec["final"]:
        label, kind = spec["final"]
        protected = kind != MilestoneKind.internal
        session.add(
            Task(
                tenant_id=t,
                project_id=project.id,
                kind=TaskKind.milestone,
                name=label,
                start_date=end,
                end_date=end,
                milestone_kind=kind,
                # Jalon protégé : dû à sa date, ou plus tôt quand le projet a glissé
                due_date=end - timedelta(days=spec["slip"]) if protected else None,
                sort_order=len(phases) + 1,
            )
        )


def _money(session, project, spec, today) -> None:
    """Lignes budgétaires (investissement, fonctionnement) et engagé, mandaté selon
    l'avancement ; un projet en grosse mer a engagé plus que son avancement."""
    t, year = project.tenant_id, today.year
    for section, amount, label in (
        (BudgetSection.investment, spec["invest"], "Acquisition, travaux et prestations"),
        (BudgetSection.operating, spec["run"], "Abonnements, maintenance et accompagnement"),
    ):
        if not amount:
            continue
        # Un projet qui déborde sur l'exercice suivant y reporte une part de ses crédits
        later = project.end_date.year > year and section == BudgetSection.investment
        shares = [(year, 0.6), (year + 1, 0.4)] if later else [(year, 1.0)]
        for fiscal_year, share in shares:
            session.add(
                BudgetLine(
                    tenant_id=t,
                    project_id=project.id,
                    section=section,
                    fiscal_year=fiscal_year,
                    label=label,
                    amount=round(amount * share) * 1000,
                    chapter="20" if section == BudgetSection.investment else "011",
                    created_by="Sandrine Ollier",
                )
            )
    budget = float(project.budget_planned)
    over = 1.08 if spec["weather"] == R else 1.0
    committed_share = min(1.0, project.progress / 100 + 0.25) if project.progress else 0.1
    project.budget_committed = float(round(budget * committed_share * over / 1000) * 1000)
    spent_share = 0.0 if project.progress < 15 else 0.4 if project.progress < 50 else 0.65
    project.budget_spent = float(round(float(project.budget_committed) * spent_share / 1000) * 1000)


def _risks(session, project, spec, users, today) -> None:
    for i, (label, category, p, impact, strategy, state, action, owner) in enumerate(
        spec["risks"] or []
    ):
        who = users.get(owner or spec["manager"])
        session.add(
            Risk(
                tenant_id=project.tenant_id,
                project_id=project.id,
                label=label,
                probability=p,
                impact=impact,
                severity=RiskSeverity(severity_of(p * impact)),
                residual_probability=max(1, p - 1) if state != RiskState.occurred else None,
                residual_impact=impact if state != RiskState.occurred else None,
                category=category,
                strategy=strategy,
                state=state,
                action=action,
                owner_id=who.id if who else None,
                due_date=today + timedelta(days=21 + 28 * i),
            )
        )


def _weather(session, project, spec) -> None:
    t = project.tenant_id
    if spec["before"] is not None:
        session.add(
            WeatherReport(
                tenant_id=t,
                project_id=project.id,
                weather=spec["before"],
                author=spec["manager"],
                comment="Point d'avancement précédent",
                created_at=datetime.now(UTC) - timedelta(days=14),
            )
        )
    session.add(
        WeatherReport(
            tenant_id=t,
            project_id=project.id,
            weather=spec["weather"],
            author=spec["manager"],
            comment=spec["note"] or "Avancement conforme au planning.",
        )
    )


def _requests(session, tenant, users, portfolios, teams, today) -> None:
    from app.requests.lineup import seed_criteria

    t = tenant.id
    # Critères par défaut si l'organisation n'en a plus (retirer un jeu les emporte)
    if not session.scalars(select(RequestCriterion).where(RequestCriterion.tenant_id == t)).first():
        seed_criteria(session, t)
        session.flush()
    criteria = list(
        session.scalars(
            select(RequestCriterion)
            .where(RequestCriterion.tenant_id == t)
            .order_by(RequestCriterion.sort_order)
        )
    )
    unit_of = {key: portfolios[key].org_unit_id for key in portfolios}
    sig = session.scalar(
        select(Project).where(Project.tenant_id == t, Project.name == "SIG métropolitain unifié")
    )
    for number, row in enumerate(REQUESTS, start=1):
        title, who, person, urgency, state, pf, need, notes, estimate, note = row
        user = users.get(person) if person else None
        r = Request(
            tenant_id=t,
            number=number,
            title=title,
            need=need,
            requester_id=user.id if user else None,
            requester_name=who,
            org_unit_id=unit_of[pf],
            portfolio_id=portfolios[pf].id,
            urgency=urgency,
            status=state,
            decision_note=note,
            project_id=sig.id if state == RequestStatus.accepted and sig else None,
        )
        if estimate:
            amount, team, days, months = estimate
            r.estimate_budget = amount * 1000
            r.estimate_team_id = teams[team].id
            r.estimate_days_per_month, r.estimate_months = days, months
            soon = today + timedelta(days=150 if urgency != Urgency.critical else 90)
            r.desired_date = date(soon.year, soon.month, 1)
        if notes and criteria:
            r.scores = [
                RequestScore(criterion_id=c.id, value=v)
                for c, v in zip(criteria, notes, strict=False)
            ]
        by = "Sandrine Ollier"
        events = [RequestEvent(author=who, status=RequestStatus.submitted)]
        if state != RequestStatus.submitted:
            events.append(RequestEvent(author=by, status=RequestStatus.review))
        if state not in (RequestStatus.submitted, RequestStatus.review):
            events.append(RequestEvent(author=by, status=state, comment=note))
        start = datetime.now(UTC) - timedelta(days=70 - 7 * number)
        r.created_at = start
        for i, event in enumerate(events):
            event.created_at = start + timedelta(days=5 * i, hours=i)
        r.updated_at = events[-1].created_at
        r.events = events
        session.add(r)
    session.flush()


def _icons(session: Session, tenant: Tenant) -> None:
    from demo.seed import fill_icons

    fill_icons(session, tenant.id, Project, PROGRAM_ICONS)
    fill_icons(session, tenant.id, OrgUnit, UNIT_ICONS)


# --- Descriptions des projets : contexte, enjeux, périmètre, bénéfices, indicateurs ---

DESCRIPTIONS = {
    "Programme SIRH et paie mutualisés": (
        "Contexte : la métropole gère encore ses 9 000 agents avec trois logiciels hérités de la "
        "fusion des anciennes intercommunalités, et quatorze communes membres ont demandé à "
        "mutualiser leur paie. Enjeu : fiabiliser la paie, simplifier la carrière et offrir un "
        "service partagé aux communes. Périmètre : socle RH, paie mutualisée, portail agent. "
        "Bénéfices attendus : une seule base de données RH, moins de ressaisies, des délais de "
        "paie tenus. Indicateurs : taux d'anomalies de paie, délai de traitement d'un arrêté, "
        "nombre de communes raccordées."
    ),
    "SIRH : socle et gestion administrative": (
        "Contexte : trois logiciels de gestion du personnel coexistent depuis la fusion. Enjeu : "
        "une gestion administrative unique (carrière, positions, absences) sur laquelle "
        "s'appuient la paie et le portail agent. Périmètre : reprise de 9 000 dossiers, "
        "paramétrage des règles statutaires, formation de 60 gestionnaires. Bénéfices : fin des "
        "doubles saisies, tableaux de bord sociaux fiables, rapport social unique produit en "
        "quelques jours. Indicateurs : taux de dossiers repris sans anomalie, délai de "
        "production d'un arrêté, satisfaction des gestionnaires."
    ),
    "Paie mutualisée avec les communes volontaires": (
        "Contexte : plusieurs communes membres utilisent un logiciel de paie dont la maintenance "
        "s'arrête. Enjeu : produire leur paie sur la plateforme métropolitaine, par convention "
        "de service commun, sans rupture pour les agents. Périmètre : 14 communes, environ 2 300 "
        "bulletins par mois, paie en double commande pendant deux mois. Bénéfices : coût par "
        "bulletin réduit, expertise statutaire partagée. Indicateurs : bulletins sans "
        "régularisation, respect du calendrier de paie, coût par bulletin."
    ),
    "Portail agent et entretiens annuels": (
        "Contexte : les bulletins de paie et les demandes de congés circulent encore sur papier "
        "dans une partie des services. Enjeu : un accès en ligne pour tous les agents, y compris "
        "ceux sans poste de travail (accès mobile). Périmètre : bulletins dématérialisés, congés, "
        "entretiens professionnels. Bénéfices : moins de papier et de saisies, entretiens suivis. "
        "Indicateurs : part des agents connectés, taux d'entretiens saisis dans les délais."
    ),
    "Programme Information voyageurs et billettique": (
        "Contexte : le réseau métropolitain compte 140 lignes de bus, trois lignes de tramway et "
        "des pôles d'échanges avec le train régional. Enjeu : une information fiable en temps "
        "réel et un achat de titre simplifié, conditions du report vers les transports "
        "collectifs. Périmètre : information voyageurs, billettique sans contact et paiement "
        "par carte bancaire, application mobile. Bénéfices : hausse de la fréquentation, moins "
        "de fraude, données de déplacement pour adapter l'offre. Indicateurs : fiabilité des "
        "horaires annoncés, part des validations sans contact, fréquentation."
    ),
    "Information voyageurs en temps réel": (
        "Contexte : les horaires affichés aux arrêts sont théoriques et les voyageurs ne savent "
        "pas quand passe le prochain bus. Enjeu : diffuser des horaires calculés à partir de la "
        "position des véhicules, aux arrêts, dans l'application et en données ouvertes. "
        "Périmètre : système d'aide à l'exploitation, 1 100 véhicules, 320 bornes d'affichage. "
        "Bénéfices : attente perçue réduite, réutilisation des données par les calculateurs "
        "d'itinéraire. Indicateurs : écart moyen entre horaire annoncé et passage réel, taux de "
        "disponibilité des bornes."
    ),
    "Billettique sans contact et paiement par carte bancaire": (
        "Contexte : les valideurs arrivent en fin de vie et ne lisent que la carte du réseau. "
        "Enjeu : permettre de payer son trajet directement par carte bancaire ou téléphone, "
        "avec un plafonnement journalier. Périmètre : 1 800 valideurs, système central, "
        "monétique, service après-vente. Bénéfices : achat simplifié pour les visiteurs, moins "
        "de ventes à bord. Indicateurs : part des validations par carte bancaire, taux de "
        "disponibilité des valideurs, coût de distribution par titre."
    ),
    "Application mobile des mobilités": (
        "Contexte : trois applications coexistent (réseau, vélo, stationnement). Enjeu : une "
        "application unique pour se renseigner, acheter et être alerté. Périmètre : calcul "
        "d'itinéraire multimodal, achat de titres, alertes trafic, accessibilité conforme au "
        "RGAA (" + NEWS["rgaa"] + "). Bénéfices : un seul point d'entrée, moins de coûts de "
        "maintenance. Indicateurs : utilisateurs actifs mensuels, note dans les magasins "
        "d'applications, part des ventes sur mobile."
    ),
    "Programme Eau et assainissement connectés": (
        "Contexte : la régie métropolitaine de l'eau dessert 1,9 million d'habitants avec 6 000 "
        "km de canalisations et 38 stations d'épuration. Enjeu : réduire les pertes en réseau "
        "et superviser les ouvrages face aux sécheresses répétées. Périmètre : télérelève des "
        "compteurs, supervision des stations, gestion patrimoniale. Bénéfices : détection "
        "précoce des fuites, facturation sur index réels, renouvellement priorisé. "
        "Indicateurs : rendement de réseau, volume de fuites détectées, délai d'alerte sur un "
        "ouvrage."
    ),
    "Télérelève des compteurs d'eau (première tranche)": (
        "Contexte : la relève manuelle mobilise vingt agents et produit des estimations "
        "contestées. Enjeu : connaître les consommations au jour le jour et alerter les abonnés "
        "en cas de fuite. Périmètre : 120 000 compteurs équipés d'un module radio, réseau de "
        "collecte, intégration à la facturation. Bénéfices : moins de réclamations, alertes de "
        "surconsommation. Indicateurs : taux de remontée quotidienne, réclamations sur "
        "factures, volumes de fuites signalés aux abonnés."
    ),
    "Supervision des stations d'épuration": (
        "Contexte : chaque station est surveillée localement, avec des automates hétérogènes. "
        "Enjeu : un poste central de supervision, isolé du réseau bureautique, conforme aux "
        "exigences de sécurité des systèmes industriels. Périmètre : 38 stations, astreinte, "
        "historisation des mesures. Bénéfices : interventions plus rapides, rapports "
        "réglementaires automatisés. Indicateurs : délai de prise en compte d'une alarme, "
        "disponibilité des liaisons."
    ),
    "Gestion patrimoniale des réseaux d'eau": (
        "Contexte : l'âge et l'état des canalisations sont mal connus sur une partie du "
        "territoire. Enjeu : prioriser les renouvellements selon le risque de casse et "
        "l'impact. Périmètre : inventaire SIG des réseaux, historique des casses, modèle de "
        "priorisation. Bénéfices : investissements mieux ciblés, rendement de réseau amélioré. "
        "Indicateurs : taux de renouvellement annuel, casses pour 100 km."
    ),
    "Programme Plateforme de données et SIG métropolitain": (
        "Contexte : chaque direction et chaque ancien territoire gère ses données et ses cartes "
        "à part. Enjeu : un socle commun pour décider sur des données partagées et les ouvrir "
        "aux communes et aux habitants. Périmètre : entrepôt et catalogue de données, SIG "
        "unifié, référentiel des adresses. Bénéfices : moins de doublons, des indicateurs "
        "comparables, des données ouvertes réutilisables. Indicateurs : jeux de données "
        "publiés, communes utilisatrices du SIG, demandes d'extraction évitées."
    ),
    "Socle de données et catalogue ouvert": (
        "Contexte : les données des directions sont dispersées dans des tableurs et des bases "
        "métier. Enjeu : un entrepôt commun, un catalogue documenté et une publication en "
        "données ouvertes. Périmètre : vingt premiers jeux de données (mobilités, eau, déchets, "
        "budget). Bénéfices : tableaux de bord fiables, obligations d'ouverture respectées. "
        "Indicateurs : jeux publiés, taux de mise à jour, réutilisations recensées."
    ),
    "SIG métropolitain unifié": (
        "Contexte : quatre outils cartographiques hérités des anciens territoires. Enjeu : un "
        "SIG unique, partagé avec les services urbanisme des communes. Périmètre : migration "
        "des couches, cadastre, réseaux, documents d'urbanisme, portail de consultation. "
        "Bénéfices : une seule version des données, des licences en moins. Indicateurs : "
        "couches migrées, communes connectées, temps de réponse du portail."
    ),
    "Référentiel des adresses et des bâtiments": (
        "Contexte : une même adresse s'écrit différemment selon les fichiers (eau, déchets, "
        "état civil). Enjeu : une adresse certifiée par bâtiment, partagée avec les communes et "
        "la base adresse nationale. Périmètre : 410 000 adresses, circuit de certification "
        "par les communes. Bénéfices : moins d'erreurs de facturation et de livraison, "
        "secours mieux guidés. Indicateurs : taux d'adresses certifiées, délai de création."
    ),
    "Programme NIS2 et centre opérationnel de sécurité": (
        "Contexte : la métropole sera entité essentielle au titre de la directive NIS2, dont la "
        "transposition a pris du retard en France (" + NEWS["nis2_retard"] + "). Enjeu : "
        "prouver la maîtrise de ses risques et réagir vite à une attaque. Périmètre : mise en "
        "conformité, centre opérationnel de sécurité, gestion des identités. Sujet partagé "
        "avec d'autres DSI de collectivités lors d'une journée DSI13&+ consacrée à la "
        "cybersécurité et à NIS2 (" + DSI13["cyber_ia"] + "). Indicateurs : mesures en place, "
        "délai de détection et de réponse, part des comptes en double authentification."
    ),
    "Mise en conformité NIS2 (entité essentielle)": (
        "Contexte : le projet de loi de transposition renvoie l'essentiel des exigences à des "
        "décrets et à un référentiel de l'autorité nationale ; le Parlement a renforcé les "
        "obligations des collectivités (" + NEWS["nis2_an"] + "). Enjeu : être prêts à "
        "l'enregistrement et au contrôle. Périmètre : cartographie des systèmes essentiels, "
        "analyse de risques, plan de mesures, gouvernance. Bénéfices : sécurité pilotée et "
        "financée. Indicateurs : mesures réalisées, écarts ouverts, exercices de crise."
    ),
    "Centre opérationnel de sécurité (SOC)": (
        "Contexte : la métropole n'a aucune surveillance des journaux la nuit ni le week-end. "
        "Enjeu : détecter et contenir une attaque en quelques heures, comme l'exigera NIS2. "
        "Périmètre : collecte des journaux, règles de détection, réponse à incident, service "
        "mixte (équipe interne le jour, prestataire la nuit). Bénéfices : incidents détectés "
        "plus tôt, preuves pour l'autorité. Indicateurs : délai moyen de détection, alertes "
        "traitées, faux positifs."
    ),
    "Gestion des identités et double authentification": (
        "Contexte : 11 000 comptes, dont des comptes orphelins après des départs. Enjeu : un "
        "compte unique par agent, créé et fermé avec le SIRH, et la double authentification "
        "sur les accès sensibles et distants. Périmètre : annuaire, cycle de vie des comptes, "
        "authentification forte. Bénéfices : moins de comptes à risque, accès simplifiés. "
        "Indicateurs : comptes orphelins, part des accès protégés."
    ),
    "Plan de continuité et de reprise informatique": (
        "Contexte : plusieurs collectivités voisines ont mis des semaines à se relever d'un "
        "rançongiciel. Enjeu : reprendre en moins de 48 heures la paie, l'eau, les transports "
        "et l'état civil. Périmètre : bilan d'impact, cartographie des dépendances, procédures "
        "de reprise, exercice grandeur nature. Bénéfices : continuité du service public, "
        "obligations NIS2 couvertes. Indicateurs : services couverts par un plan testé, durée "
        "de reprise mesurée en exercice."
    ),
    "Sauvegardes immuables et salle de secours": (
        "Contexte : les sauvegardes sont dans la même salle que les serveurs et restent "
        "modifiables depuis le réseau. Enjeu : des copies que personne ne peut effacer, "
        "conservées dans une seconde salle distante. Périmètre : stockage immuable, copie hors "
        "ligne, tests de restauration trimestriels. Bénéfices : reprise possible après une "
        "attaque. Indicateurs : taux de restaurations réussies, durée de restauration."
    ),
    "Archivage électronique à valeur probatoire": (
        "Contexte : délibérations, marchés et dossiers RH sont produits sous forme électronique "
        "mais conservés sans garantie d'intégrité. Enjeu : un système d'archivage conforme, "
        "piloté avec les archives métropolitaines ; le rôle de la DSI dans sa préparation a "
        "fait l'objet d'une journée DSI13&+ (" + DSI13["archivage"] + "). Périmètre : trois "
        "flux prioritaires, plan de classement, versements automatisés. Bénéfices : valeur "
        "probatoire, éliminations réglementaires tracées. Indicateurs : volumes versés, délais "
        "de communication."
    ),
    "Gestion de la relation usagers (GRU)": (
        "Contexte : les habitants contactent la métropole par téléphone, courriel, guichet et "
        "réseaux sociaux, sans suivi commun. Enjeu : un compte usager unique et un suivi de bout "
        "en bout des demandes (déchets, eau, voirie). Périmètre : portail, centre de contacts, "
        "connecteurs métier, accessibilité conforme au RGAA (" + NEWS["rgaa"] + "). "
        "Bénéfices : réponses plus rapides, moins de relances. Indicateurs : délai de réponse, "
        "demandes traitées au premier contact, taux de conformité RGAA."
    ),
    "Aide à l'instruction des autorisations d'urbanisme": (
        "Contexte : les services instructeurs reçoivent 18 000 dossiers par an pour le compte "
        "des communes. Enjeu : expérimenter un outil d'IA qui repère les pièces manquantes et "
        "les règles applicables, l'instructeur gardant toujours la décision. Cadre : analyse "
        "d'impact, registre des algorithmes et exigences du règlement européen sur l'IA "
        "(" + NEWS["ai_act"] + ") ; démarche nourrie des retours d'expérience partagés lors "
        "d'une journée DSI13&+ sur les projets d'IA (" + DSI13["ia"] + "). Indicateurs : "
        "délai d'instruction, dossiers incomplets détectés, avis des instructeurs."
    ),
    "Fibre et réseau métropolitain": (
        "Contexte : de nombreuses mairies et écoles dépendent encore de liaisons cuivre "
        "lentes et coûteuses. Enjeu : un réseau haut débit public reliant les 92 mairies et 310 "
        "sites. Périmètre : génie civil, fibre noire, équipements actifs, supervision. "
        "Bénéfices : débits garantis, abonnements opérateurs supprimés, socle pour la "
        "vidéoprotection et la télérelève. Indicateurs : sites raccordés, économies "
        "d'abonnements, disponibilité du réseau."
    ),
    "Guichet numérique des communes membres": (
        "Contexte : les communes sollicitent la métropole par courriel ou téléphone, sans "
        "suivi. Enjeu : un portail unique pour demander un service mutualisé, suivre ses "
        "dossiers et ses conventions. Périmètre : catalogue de services, demandes, suivi, "
        "facturation des services communs. Bénéfices : transparence et délais tenus. "
        "Indicateurs : communes utilisatrices, délai moyen de traitement, satisfaction."
    ),
    "Inclusion numérique : conseillers numériques": (
        "Contexte : une part importante des habitants reste éloignée des démarches en ligne. "
        "Enjeu : maintenir vingt-quatre conseillers numériques dans les mairies et les maisons "
        "France services alors que les crédits de l'État baissent (" + NEWS["inclusion"] + "). "
        "Inspiré d'une visite de lieu d'inclusion lors d'une journée DSI13&+ "
        "(" + DSI13["inclusion"] + "). Périmètre : permanences, ateliers, aidants. "
        "Indicateurs : personnes accompagnées, ateliers tenus, autonomie gagnée."
    ),
    "Postes de travail des petites communes": (
        "Contexte : la fin du support de Windows 10 (" + NEWS["windows10"] + ") laisse de "
        "nombreux postes de petites mairies sans correctifs de sécurité. Enjeu : fournir et "
        "maintenir des postes à jour aux 41 communes de moins de 3 500 habitants, en cohérence "
        "avec la Suite territoriale de l'État pour la messagerie et l'identité "
        "(" + NEWS["suite"] + "). Indicateurs : postes remplacés, postes à jour, incidents."
    ),
    "Parapheur et télétransmission des actes mutualisés": (
        "Contexte : beaucoup de communes signent encore leurs actes sur papier avant de les "
        "numériser. Enjeu : un parapheur électronique et la télétransmission au contrôle de "
        "légalité, proposés en service commun. Périmètre : signature, circuits de validation, "
        "envoi en préfecture, versement à l'archivage. Bénéfices : délais raccourcis, moins "
        "de papier. Indicateurs : communes raccordées, actes télétransmis."
    ),
    "Numérique responsable : plan de sobriété": (
        "Contexte : la loi visant à réduire l'empreinte environnementale du numérique "
        "(" + NEWS["reen"] + ") impose aux grandes collectivités une stratégie numérique "
        "responsable. Enjeu : allonger la durée de vie du matériel, réemployer, mesurer "
        "l'empreinte des services. Sujet travaillé entre DSI lors d'une journée DSI13&+ sur la "
        "ville connectée, durable et inclusive (" + DSI13["ville"] + "). Indicateurs : durée "
        "de vie des postes, part réemployée, consommation des salles."
    ),
    "Supervision du trafic et des carrefours à feux": (
        "Contexte : 650 carrefours à feux pilotés par des systèmes d'âges différents. Enjeu : "
        "un poste central unique et la priorité aux bus et tramways. Périmètre : contrôleurs, "
        "réseau de communication, logiciel central, données de trafic ouvertes. Bénéfices : "
        "vitesse commerciale des transports en hausse, gestion d'événements facilitée. "
        "Indicateurs : carrefours raccordés, temps de parcours des lignes prioritaires. "
        "Cartographie applicative préalable, sur le modèle d'une journée DSI13&+ "
        "(" + DSI13["carto"] + ")."
    ),
}

# --- Échanges des projets : projet, auteur, il y a (jours), texte ---
EXCHANGES = [
    (
        "Mise en conformité NIS2 (entité essentielle)",
        "Karima Benali",
        6,
        "L'Assemblée a adopté la transposition de NIS2 en durcissant certaines obligations "
        "pour les collectivités (" + NEWS["nis2_an"] + "). Rien ne change pour notre "
        "calendrier, mais je propose de présenter les écarts au prochain comité.",
    ),
    (
        "Mise en conformité NIS2 (entité essentielle)",
        "Nathalie Ferrand",
        5,
        "D'accord. Merci de chiffrer les mesures non financées pour le débat d'orientation "
        "budgétaire.",
    ),
    (
        "Centre opérationnel de sécurité (SOC)",
        "Thierry Valade",
        3,
        "Le second jury de recrutement n'a rien donné. On prolonge l'astreinte du prestataire "
        "de trois mois ; avenant à préparer avec Florent.",
    ),
    (
        "Aide à l'instruction des autorisations d'urbanisme",
        "Vincent Lacroix",
        9,
        "Analyse d'impact validée. Pour mémoire, l'outil reste une aide : le règlement "
        "européen sur l'IA (" + NEWS["ai_act"] + ") classe les usages selon leur risque, "
        "nous documentons le nôtre dans le registre des algorithmes.",
    ),
    (
        "Aide à l'instruction des autorisations d'urbanisme",
        "Laurent Pujade",
        8,
        "Les retours présentés lors de la journée DSI13&+ sur les projets d'IA "
        "(" + DSI13["ia"] + ") confirment l'intérêt d'associer les instructeurs dès le choix "
        "des cas d'usage.",
    ),
    (
        "Postes de travail des petites communes",
        "Rachid Haddad",
        12,
        "Inventaire terminé : 46 postes encore sous Windows 10 dans les petites mairies, sans "
        "correctifs depuis la fin du support (" + NEWS["windows10"] + "). Priorité aux "
        "secrétariats de mairie.",
    ),
    (
        "Postes de travail des petites communes",
        "Mathieu Arnal",
        11,
        "Plusieurs communes éligibles ont adhéré à la Suite territoriale de l'État "
        "(" + NEWS["suite"] + ") : on s'appuie sur sa messagerie au lieu d'en déployer une.",
    ),
    (
        "Inclusion numérique : conseillers numériques",
        "Marion Delpech",
        4,
        "Bilan du trimestre : 3 100 personnes accompagnées. Les associations d'élus demandent "
        "un financement pérenne (" + NEWS["inclusion"] + ") ; scénarios de reprise à présenter "
        "en conférence des maires.",
    ),
    (
        "Billettique sans contact et paiement par carte bancaire",
        "Bastien Roumégoux",
        2,
        "Le titulaire annonce six semaines de plus pour la certification bancaire. J'ai "
        "demandé un plan de rattrapage écrit avant le comité de programme.",
    ),
    (
        "Fibre et réseau métropolitain",
        "Grégory Pellet",
        7,
        "Deuxième équipe de génie civil sur place lundi pour les communes de collines.",
    ),
    (
        "Fibre et réseau métropolitain",
        "Rachid Haddad",
        6,
        "Merci. Je prépare le point avec les mairies concernées pour les permissions de voirie.",
    ),
    (
        "Numérique responsable : plan de sobriété",
        "Sandrine Ollier",
        15,
        "Le rapport annuel prévu par la loi REEN (" + NEWS["reen"] + ") sera présenté avec le "
        "budget. Durée de vie moyenne des postes portée à six ans.",
    ),
]

# --- Documents joints (PDF d'une page) : projet, fichier, auteur, titre, lignes ---
DOCUMENTS = [
    (
        "Programme SIRH et paie mutualisés",
        "Note de cadrage - programme SIRH et paie.pdf",
        "Laurent Pujade",
        "Note de cadrage - SIRH et paie mutualisés",
        [
            "Objet : remplacer trois logiciels RH hérités et mutualiser la paie.",
            "Périmètre : 9 000 agents métropolitains, 14 communes volontaires.",
            "Gouvernance : comité de programme mensuel, présidé par la DGA.",
            "Budget : 2 370 k€ en investissement, 590 k€ en fonctionnement.",
            "Jalons : bascule du socle, paie en double commande, portail agent.",
        ],
    ),
    (
        "Billettique sans contact et paiement par carte bancaire",
        "Compte rendu - comité de programme billettique.pdf",
        "Bastien Roumégoux",
        "Compte rendu du comité de programme billettique",
        [
            "Constat : certification bancaire des valideurs repoussée par le titulaire.",
            "Décision : plan de rattrapage écrit exigé sous quinze jours.",
            "Décision : aucun avenant engagé sans revue par le pôle Pilotage et achats.",
            "Risque : jalon contractuel menacé, pénalités applicables.",
            "Prochain comité : dans quatre semaines.",
        ],
    ),
    (
        "Mise en conformité NIS2 (entité essentielle)",
        "Analyse de risques - systèmes essentiels.pdf",
        "Karima Benali",
        "Analyse de risques - systèmes essentiels",
        [
            "Systèmes essentiels retenus : eau, transports, paie, état civil, SIG.",
            "Scénario 1 : rançongiciel sur l'annuaire - criticité 16.",
            "Scénario 2 : compromission d'un accès distant prestataire - criticité 12.",
            "Scénario 3 : indisponibilité de la salle principale - criticité 9.",
            "Mesures : double authentification, sauvegardes immuables, SOC.",
        ],
    ),
    (
        "Aide à l'instruction des autorisations d'urbanisme",
        "Analyse d'impact - aide à l'instruction.pdf",
        "Vincent Lacroix",
        "Analyse d'impact - aide à l'instruction (IA)",
        [
            "Finalité : repérer pièces manquantes et règles applicables. Décision humaine.",
            "Données : dossiers de demande, plan local d'urbanisme. Hébergement en France.",
            "Risques : erreur reprise sans contrôle, biais, réutilisation des données.",
            "Mesures : validation systématique, contrôle mensuel, journal des suggestions.",
            "Avis du délégué à la protection des données : favorable avec réserves.",
        ],
    ),
    (
        "Fibre et réseau métropolitain",
        "Ordre de service - tranche 3 génie civil.pdf",
        "Florent Agostini",
        "Ordre de service n° 7 - Opale Réseaux",
        [
            "Objet : génie civil de la tranche 3 (communes de collines).",
            "Délai d'exécution : douze semaines à compter de la notification.",
            "Équipe supplémentaire mobilisée par le titulaire.",
            "Pénalités de retard : selon l'article 14 du cahier des clauses administratives.",
        ],
    ),
    (
        "Sauvegardes immuables et salle de secours",
        "PV de recette - sauvegardes immuables.pdf",
        "Damien Estève",
        "Procès-verbal de recette - sauvegardes immuables",
        [
            "Test 1 : restauration complète de la paie - conforme (3 h 40).",
            "Test 2 : tentative d'effacement depuis le réseau - refusée, conforme.",
            "Test 3 : copie hors ligne à J-1 - conforme.",
            "Réserve : documenter la procédure d'astreinte.",
            "Prononcé : recette avec une réserve mineure.",
        ],
    ),
    (
        "Gestion de la relation usagers (GRU)",
        "Cahier des charges - relation usagers.pdf",
        "Pauline Gimenez",
        "Cahier des charges - gestion de la relation usagers",
        [
            "1. Compte usager unique, connexion par les fournisseurs d'identité de l'État.",
            "2. Suivi des demandes de bout en bout, connecteurs vers les outils métier.",
            "3. Accessibilité : conformité totale au RGAA exigée à la livraison.",
            "4. Hébergement en France, réversibilité des données.",
            "5. Critères : valeur technique 60 %, prix 40 %.",
        ],
    ),
    (
        "Plan de continuité et de reprise informatique",
        "Bilan d'impact - services vitaux.pdf",
        "Thierry Valade",
        "Bilan d'impact sur l'activité - services vitaux",
        [
            "Paie : interruption tolérable 5 jours, reprise visée 48 h.",
            "Eau potable (supervision) : interruption tolérable 4 h.",
            "Information voyageurs : interruption tolérable 24 h.",
            "État civil des communes : interruption tolérable 72 h.",
        ],
    ),
    (
        "Inclusion numérique : conseillers numériques",
        "Bilan trimestriel - conseillers numériques.pdf",
        "Marion Delpech",
        "Bilan trimestriel - conseillers numériques",
        [
            "24 conseillers, 31 lieux de permanence, dont 9 maisons France services.",
            "3 100 personnes accompagnées, 420 ateliers collectifs.",
            "Démarches les plus fréquentes : santé, retraite, titres d'identité.",
            "Point d'attention : cofinancement de l'État incertain l'an prochain.",
        ],
    ),
]
#: Pièce jointe à une demande de commune (Arbitrage)
REQUEST_DOCUMENT = (
    "Diagnostic et accompagnement cyber des petites communes",
    "Diagnostic flash - mairie de Mont-Aiguier.pdf",
    "Diagnostic flash de cybersécurité - mairie de Mont-Aiguier",
    [
        "Sauvegardes : sur disque USB branché en permanence, jamais testées.",
        "Messagerie : adresses personnelles utilisées par deux élus.",
        "Postes : 5 sur 7 sans mises à jour de sécurité.",
        "Recommandation : accompagnement par le service commun de la métropole.",
    ],
)


def _exchanges(session, tenant, users, today) -> None:
    """Fils d'échanges de quelques projets, datés des derniers jours."""
    t = tenant.id
    projects = {p.name: p for p in session.scalars(select(Project).where(Project.tenant_id == t))}
    now = datetime.now(UTC)
    for name, who, days, body in EXCHANGES:
        project = projects[name]
        user = users.get(who)
        session.add(
            Comment(
                tenant_id=t,
                project_id=project.id,
                target_type="project",
                target_id=project.id,
                user_id=user.id if user else None,
                author=who,
                body=body,
                mentions=[],
                created_at=now - timedelta(days=days, hours=days % 5),
            )
        )
    session.flush()


def _storage_root():
    from pathlib import Path

    from app.core.config import get_settings

    return Path(get_settings().storage_dir)


def _documents(session, tenant, users) -> None:
    """Pièces jointes du jeu, fabriquées ici (quelques kilo-octets) et rangées dans le dossier
    de stockage de l'organisation, comme celles de la démonstration."""
    import hashlib

    from demo.files import pdf

    t = tenant.id
    projects = {p.name: p for p in session.scalars(select(Project).where(Project.tenant_id == t))}
    root = _storage_root()
    request = session.scalar(
        select(Request).where(Request.tenant_id == t, Request.title == REQUEST_DOCUMENT[0])
    )
    rows = [
        ("project", projects[name].id, projects[name].id, filename, who, pdf(title, lines))
        for name, filename, who, title, lines in DOCUMENTS
    ]
    if request is not None:
        _, filename, title, lines = REQUEST_DOCUMENT
        rows.append(
            ("request", request.id, None, filename, request.requester_name, pdf(title, lines))
        )
    now = datetime.now(UTC)
    for n, (kind, target_id, project_id, filename, who, data) in enumerate(rows):
        key = f"attachments/{t}/metropole-{n}.pdf"
        path = root / key
        path.parent.mkdir(parents=True, exist_ok=True)
        path.write_bytes(data)
        user = users.get(who)
        session.add(
            Attachment(
                tenant_id=t,
                project_id=project_id,
                target_type=kind,
                target_id=target_id,
                filename=filename,
                content_type="application/pdf",
                size=len(data),
                sha256=hashlib.sha256(data).hexdigest(),
                storage_key=key,
                user_id=user.id if user else None,
                author=who,
                created_at=now - timedelta(days=2 + 3 * n),
            )
        )
    session.flush()
