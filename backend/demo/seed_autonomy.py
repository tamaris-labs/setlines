"""Programme « Autonomie numérique » de la commune de démonstration (#389).

Le fil rouge de la démonstration, « Messagerie et agendas », devient le premier projet d'un
programme de quatre ans pour sortir des produits et du cloud Microsoft : huit projets, chacun avec
son planning, ses jalons, ses risques, son budget, ses bénéfices attendus et sa météo motivée.
Le contenu vient de l'étude `docs/etudes/programme-sortie-microsoft.md`.

Tout est fictif : la commune, les montants, les dates, les mesures. Les produits cités existent ;
le jeu ne porte aucun jugement sur un éditeur.

Les sept nouveaux projets portent la charge interne de l'étude (650 jours, plus les 150 du fil
rouge), confiée aux équipes Infrastructure et Applications (`LOAD`) : le programme, en tête du
classement, passe d'abord dans l'Arbitrage et les autres projets numériques finissent plus tard. Le
plan de référence est recalculé avec lui. Les conflits (équipe Bâtiments) et les dates protégées
menacées de la démonstration ne changent pas. Ils sont restreints (leur équipe et la direction
les voient) ; le programme est ouvert, comme
le fil rouge qu'il contient.

Les dates sont écrites dans le calendrier de référence du jeu (`seed.REFERENCE`, mai 2027) puis
replacées par `shifted` : vues en novembre 2026, elles vont de janvier 2026 à décembre 2029.
"""

from __future__ import annotations

from dataclasses import dataclass, field
from datetime import UTC, date, datetime, timedelta

from sqlalchemy import select
from sqlalchemy.orm import Session

from app.models import (
    ActivityLog,
    Adoption,
    ArbitrationRequest,
    ArbitrationStatus,
    Benefit,
    BudgetLine,
    BudgetSection,
    Company,
    CompanyKind,
    Contract,
    Delivery,
    Invoice,
    LoadProfile,
    Method,
    MilestoneKind,
    Project,
    ProjectDependency,
    ProjectKind,
    ProjectStatus,
    ProjectTheme,
    ProjectType,
    PurchaseOrder,
    Risk,
    RiskCategory,
    RiskSeverity,
    RiskState,
    RiskStrategy,
    Role,
    RoleAssignment,
    Scope,
    TaskKind,
    Team,
    Tenant,
    Theme,
    Visibility,
    Weather,
    WeatherReport,
)
from app.risks.risk_matrix import criticality, severity_of

PROGRAMME = "Autonomie numérique"
#: Fil rouge de la démonstration : il existe déjà, le programme l'adopte sans rien y changer
LEAD = "Messagerie et agendas"
MANAGER = "Aurélie Martin"
DIRECTOR = "Sophie Garnier"
SPONSOR = "Hélène Vidal"
VENDOR = "Hexa Réseaux"
CONTRACT = "Accord-cadre Autonomie numérique : intégration et migration"

OBJECTIVE = (
    "Sortir en quatre ans des produits et du cloud Microsoft : identités, messagerie, fichiers, "
    "visioconférence, bureautique, espaces SharePoint, hébergement et postes de travail, avec des "
    "outils libres ou européens. Voté en conseil municipal pour quatre ans (montants au budget du "
    "programme), avec une économie durable à terme et aucune donnée de la commune sous un droit "
    "extra-européen."
)
#: Historique du programme : (jours écoulés, action, résumé)
HISTORY = (
    (300, "create", "Programme créé après la délibération du conseil municipal"),
    (47, "update", "Visioconférence terminée : le bilan est enregistré, premier projet clos"),
    (
        14,
        "weather",
        "Météo : Calme → Houle (espaces SharePoint en grosse mer, bureautique en houle)",
    ),
)
WEATHER_NOTE = (
    "Trois projets sur huit au calme et un terminé ; les espaces SharePoint sont en grosse mer "
    "(périmètre multiplié par 2,6) et la bureautique en houle : un arbitrage attend la direction."
)


@dataclass(frozen=True)
class Sub:
    """Un projet du programme, dans le calendrier de référence du jeu."""

    name: str
    icon: str
    type_name: str
    method: Method
    start: date
    end: date
    weather: Weather
    progress: int
    objective: str
    tasks: tuple[str, str, str, str, str]
    final: str
    note: str
    status: ProjectStatus = ProjectStatus.active
    previous: Weather | None = None
    #: (nom, jour) : jalons internes ajoutés au planning
    milestones: tuple[tuple[str, date], ...] = ()
    #: (libellé, action, catégorie, probabilité, impact, résiduel)
    risks: tuple[tuple[str, str, str, int, int, tuple[int, int]], ...] = ()
    #: (section, année depuis aujourd'hui, libellé, montant)
    lines: tuple[tuple[BudgetSection, int, str, int], ...] = ()
    #: (ligne visée, numéro, libellé, montant, jours écoulés, factures (montant, jours, payée))
    orders: tuple[tuple[int, str, str, int, int, tuple[tuple[int, int, bool], ...]], ...] = ()
    #: (libellé, indicateur, unité, départ, cible, date cible, mesuré, date de mesure, nature)
    benefits: tuple[tuple, ...] = ()
    outcome: str | None = None
    extra: dict = field(default_factory=dict)


INV, RUN = BudgetSection.investment, BudgetSection.operating

SUBS: tuple[Sub, ...] = (
    Sub(
        name="Connexion unique et annuaire",
        icon="id-badge-2",
        type_name="Infrastructure",
        method=Method.kanban,
        start=date(2026, 8, 3),
        end=date(2027, 6, 18),
        weather=Weather.calm,
        progress=85,
        objective="Un seul compte par agent, une double authentification et un annuaire qui ne "
        "dépend plus de Microsoft, avec LemonLDAP::NG : le socle des autres projets du programme.",
        tasks=(
            "Nettoyage de l'annuaire",
            "Choix de la solution",
            "Mise en service de LemonLDAP::NG",
            "Raccordement des applications",
            "Double authentification pour tous",
        ),
        final="Double authentification pour les 420 comptes",
        note="Dix applications sur douze sont raccordées ; aucun incident de connexion depuis "
        "deux mois.",
        milestones=(
            ("Annuaire nettoyé", date(2026, 10, 30)),
            ("Fournisseur d'identité en service", date(2026, 12, 18)),
            ("12 applications raccordées", date(2027, 5, 28)),
        ),
        risks=(
            (
                "Comptes de service oubliés lors de la bascule",
                "Inventaire des comptes de service avec chaque éditeur",
                "technical",
                2,
                3,
                (1, 3),
            ),
        ),
        lines=(
            (INV, 0, "Intégration de LemonLDAP::NG et raccordement des applications", 20_000),
            (INV, 0, "Clés de sécurité des comptes sensibles", 8_000),
            (RUN, 0, "Support de LemonLDAP::NG", 3_000),
            (RUN, 1, "Support de LemonLDAP::NG", 5_000),
        ),
        orders=(
            (
                0,
                "071",
                "Intégration de LemonLDAP::NG",
                20_000,
                200,
                ((12_000, 150, True), (6_000, 40, False)),
            ),
            (1, "074", "Clés de sécurité FIDO2 (60)", 8_000, 120, ((8_000, 90, True),)),
            (
                2,
                "079",
                "Support de LemonLDAP::NG, première année",
                3_000,
                110,
                ((3_000, 100, True),),
            ),
        ),
        benefits=(
            (
                "Moins d'appels au support pour un mot de passe oublié",
                "Appels au support par mois",
                "appels/mois",
                38,
                12,
                date(2027, 9, 30),
                17,
                date(2027, 4, 20),
                "quality",
            ),
            (
                "Tous les comptes protégés par une double authentification",
                "Comptes protégés",
                "%",
                35,
                100,
                date(2027, 6, 18),
                71,
                date(2027, 4, 20),
                "risk",
            ),
            (
                "Accès retirés plus vite au départ d'un agent",
                "Délai de retrait des accès",
                "jours",
                9,
                1,
                date(2027, 9, 30),
                None,
                None,
                "risk",
            ),
        ),
    ),
    Sub(
        name="Visioconférence",
        icon="headset",
        type_name="Infrastructure",
        method=Method.kanban,
        start=date(2026, 9, 1),
        end=date(2027, 3, 31),
        weather=Weather.calm,
        progress=100,
        status=ProjectStatus.done,
        objective="Tenir les réunions à distance sur Visio, l'outil libre de La Suite numérique "
        "de l'État, installé chez l'hébergeur de la commune.",
        tasks=(
            "Recueil des usages",
            "Choix de la solution",
            "Ouverture de Visio aux agents",
            "Équipement des salles",
            "Bilan et mesures",
        ),
        final="Conseil municipal diffusé avec Visio",
        note="Projet terminé : six salles équipées, les réunions internes se tiennent sur Visio.",
        milestones=(
            ("Visio ouvert à tous les agents", date(2026, 11, 13)),
            ("Six salles équipées", date(2026, 12, 30)),
        ),
        lines=(
            (INV, 0, "Équipement de six salles de réunion", 9_000),
            (INV, 0, "Mise en service de Visio", 3_000),
        ),
        orders=(
            (
                0,
                "066",
                "Écrans, caméras et micros de six salles",
                9_000,
                230,
                ((9_000, 180, True),),
            ),
            (1, "068", "Mise en service de Visio", 3_000, 220, ((3_000, 170, True),)),
        ),
        benefits=(
            (
                "Les réunions internes se tiennent sur Visio",
                "Part des réunions internes sur Visio",
                "%",
                0,
                90,
                date(2027, 3, 31),
                96,
                date(2027, 4, 20),
                "functional",
            ),
            (
                "Aucune licence de visioconférence à renouveler",
                "Licences de visioconférence payées",
                "licences",
                60,
                0,
                date(2027, 3, 31),
                0,
                date(2027, 4, 20),
                "financial",
            ),
        ),
        outcome="Six salles équipées, 310 réunions par mois sur Visio, le conseil municipal est "
        "diffusé avec le nouvel outil. Les invitations Teams reçues de l'extérieur s'ouvrent "
        "encore dans le navigateur.",
    ),
    Sub(
        name="Fichiers partagés et messagerie instantanée",
        icon="message",
        type_name="Application",
        method=Method.waterfall,
        start=date(2027, 3, 1),
        end=date(2027, 12, 31),
        weather=Weather.calm,
        progress=30,
        objective="Remplacer les dossiers partagés, l'espace personnel en ligne et les "
        "conversations d'équipe par Nextcloud, avec l'édition à plusieurs dans le navigateur.",
        tasks=(
            "Arborescence et droits",
            "Choix de la solution",
            "Pilote aux ressources humaines",
            "Reprise des dossiers partagés",
            "Fermeture des anciens partages",
        ),
        final="Anciens partages en lecture seule",
        note="L'arborescence est présentée aux directions ; le pilote des ressources humaines "
        "est prêt à démarrer.",
        milestones=(
            ("Arborescence validée par les directions", date(2027, 5, 27)),
            ("Pilote aux ressources humaines concluant", date(2027, 7, 29)),
            ("1,8 To de dossiers repris", date(2027, 10, 29)),
        ),
        risks=(
            (
                "Droits d'accès recopiés avec leurs erreurs",
                "Revue des droits par chaque direction avant la reprise",
                "organisation",
                2,
                3,
                (1, 3),
            ),
        ),
        lines=(
            (INV, 0, "Mise en service de Nextcloud", 10_000),
            (INV, 1, "Reprise des dossiers partagés et formation", 22_000),
        ),
        orders=((0, "083", "Mise en service de Nextcloud", 10_000, 60, ((4_000, 25, True),)),),
        benefits=(
            (
                "Les fichiers de la commune sont hébergés en France",
                "Volume hébergé en France",
                "To",
                0,
                1.8,
                date(2027, 12, 31),
                None,
                None,
                "risk",
            ),
            (
                "Chaque dossier partagé a un responsable",
                "Dossiers ayant un responsable nommé",
                "%",
                40,
                100,
                date(2027, 12, 31),
                None,
                None,
                "quality",
            ),
            (
                "Le stockage en ligne Microsoft n'est plus payé",
                "Abonnements de stockage en ligne",
                "€/an",
                6_000,
                0,
                date(2027, 12, 31),
                None,
                None,
                "financial",
            ),
        ),
    ),
    Sub(
        name="Suite bureautique",
        icon="file-text",
        type_name="Organisation",
        method=Method.waterfall,
        start=date(2027, 4, 1),
        end=date(2028, 3, 31),
        weather=Weather.swell,
        previous=Weather.calm,
        progress=15,
        objective="Passer à LibreOffice sur les postes et à Euro-Office pour l'édition en ligne, "
        "avec les formats ouverts par défaut ; Office reste sur les postes qui en ont besoin.",
        tasks=(
            "Inventaire des modèles et des macros",
            "Conversion des modèles",
            "Pilote de LibreOffice",
            "Formation et installation",
            "Retrait d'Office",
        ),
        final="Office retiré, sauf exceptions validées",
        note="L'inventaire compte 310 modèles et 37 classeurs à macros aux finances et aux "
        "ressources humaines, dont 9 sans équivalent simple ; la formation est décalée d'un mois.",
        milestones=(
            ("Inventaire des modèles et des macros", date(2027, 4, 30)),
            ("Modèles de délibérations et d'arrêtés convertis", date(2027, 8, 27)),
            ("LibreOffice installé sur tous les postes", date(2027, 12, 30)),
        ),
        risks=(
            (
                "Macros des finances et des ressources humaines à réécrire",
                "Réécrire les 9 classeurs critiques avant le retrait d'Office",
                "technical",
                3,
                3,
                (2, 2),
            ),
            (
                "Mise en page des documents reçus de l'extérieur",
                "Échanges en PDF par défaut ; Office gardé sur 25 postes",
                "organisation",
                3,
                2,
                (2, 2),
            ),
        ),
        lines=(
            (INV, 0, "Conversion des modèles et des macros", 14_000),
            (INV, 1, "Formation de 420 agents", 24_000),
            (RUN, 1, "Support de LibreOffice et d'Euro-Office", 4_000),
        ),
        orders=((0, "088", "Inventaire et conversion des modèles", 6_000, 20, ()),),
        benefits=(
            (
                "Postes sans Microsoft Office",
                "Postes sans Office",
                "postes",
                0,
                355,
                date(2028, 3, 31),
                None,
                None,
                "functional",
            ),
            (
                "Les licences Office ne sont plus payées",
                "Licences Office",
                "€/an",
                12_000,
                0,
                date(2028, 3, 31),
                None,
                None,
                "financial",
            ),
            (
                "Les documents sont produits en format ouvert",
                "Documents produits en format ouvert",
                "%",
                5,
                90,
                date(2028, 3, 31),
                None,
                None,
                "quality",
            ),
            (
                "Tous les agents sont formés",
                "Agents formés",
                "agents",
                0,
                420,
                date(2027, 12, 30),
                None,
                None,
                "functional",
            ),
        ),
    ),
    Sub(
        name="Espaces SharePoint et extranets",
        icon="books",
        type_name="Application",
        method=Method.waterfall,
        start=date(2026, 12, 1),
        end=date(2028, 6, 16),
        weather=Weather.rough,
        previous=Weather.swell,
        progress=25,
        objective="Recenser, trier, puis reprendre dans Nextcloud et XWiki, ou fermer, les "
        "espaces SharePoint de la commune et les extranets ouverts aux écoles et aux associations.",
        tasks=(
            "Inventaire des espaces",
            "Tri avec les directions",
            "Reprise des espaces par lots",
            "Reprise des extranets",
            "Fermeture de SharePoint",
        ),
        final="Fermeture de SharePoint",
        note="L'inventaire compte 212 espaces au lieu des 80 estimés, 46 automatisations et 140 "
        "comptes externes : une rallonge de 18 k€ est demandée et la fermeture est menacée de "
        "trois mois.",
        milestones=(
            ("Inventaire : 212 espaces recensés", date(2027, 3, 30)),
            ("Gel des créations d'espaces", date(2027, 4, 15)),
            ("Tri validé par les directions", date(2027, 7, 29)),
            ("Extranets des écoles et des associations repris", date(2027, 12, 30)),
        ),
        risks=(
            (
                "Périmètre multiplié par 2,6 après l'inventaire",
                "Archiver sans reprise les 90 espaces inactifs depuis deux ans",
                "planning",
                4,
                3,
                (2, 3),
            ),
            (
                "Automatisations et formulaires à réécrire",
                "Recenser les 46 automatisations et ne garder que l'utile",
                "technical",
                3,
                3,
                (2, 2),
            ),
            (
                "Comptes externes des extranets à recréer",
                "Revue des 140 comptes avec les écoles et les associations",
                "security",
                2,
                3,
                (1, 3),
            ),
        ),
        lines=(
            (INV, 0, "Inventaire et outillage de reprise", 20_000),
            (INV, 1, "Reprise des espaces et des extranets", 60_000),
        ),
        orders=(
            (
                0,
                "076",
                "Inventaire des espaces SharePoint",
                20_000,
                140,
                ((12_000, 80, True), (8_000, 20, False)),
            ),
        ),
        benefits=(
            (
                "Moins d'espaces à administrer",
                "Espaces actifs",
                "espaces",
                212,
                60,
                date(2028, 6, 16),
                None,
                None,
                "quality",
            ),
            (
                "Chaque espace a un responsable",
                "Espaces ayant un responsable nommé",
                "%",
                31,
                100,
                date(2027, 7, 29),
                None,
                None,
                "quality",
            ),
            (
                "Les comptes externes sont revus",
                "Comptes externes revus",
                "comptes",
                0,
                140,
                date(2027, 12, 30),
                None,
                None,
                "risk",
            ),
            (
                "Les licences SharePoint et leur sauvegarde ne sont plus payées",
                "Licences SharePoint et sauvegarde",
                "€/an",
                9_000,
                0,
                date(2028, 6, 16),
                None,
                None,
                "financial",
            ),
        ),
    ),
    Sub(
        name="Hébergement hors cloud Microsoft",
        icon="server",
        type_name="Infrastructure",
        method=Method.waterfall,
        start=date(2027, 7, 5),
        end=date(2028, 12, 29),
        weather=Weather.calm,
        progress=0,
        status=ProjectStatus.draft,
        objective="Sortir les serveurs, l'annuaire, les bases de données et les sauvegardes des "
        "produits Microsoft : virtualisation Proxmox VE sur site, bases PostgreSQL, sauvegarde "
        "externalisée chez OVHcloud.",
        tasks=(
            "Étude des scénarios",
            "Consultation",
            "Mise en service du socle",
            "Migration des serveurs",
            "Test du plan de reprise",
        ),
        final="Plan de reprise testé",
        note="En préparation : le choix entre le site de la commune, un hébergeur qualifié ou "
        "les deux reste à arbitrer avant la consultation.",
        milestones=(
            ("Choix du scénario d'hébergement", date(2027, 9, 24)),
            ("Marché notifié", date(2027, 12, 17)),
        ),
        risks=(
            (
                "Surcoût d'un hébergement qualifié, de 25 à 40 %",
                "Comparer trois scénarios chiffrés avant la consultation",
                "budget",
                3,
                3,
                (2, 2),
            ),
        ),
        lines=(
            (INV, 1, "Étude et consultation", 15_000),
            (INV, 2, "Socle Proxmox VE et migration de 14 serveurs", 60_000),
            (RUN, 1, "Sauvegarde externalisée chez OVHcloud", 4_000),
            (RUN, 2, "Hébergement et maintenance", 20_000),
        ),
        benefits=(
            (
                "Moins de serveurs sous licence Microsoft",
                "Serveurs sous licence Microsoft",
                "serveurs",
                14,
                2,
                date(2028, 12, 29),
                None,
                None,
                "quality",
            ),
            (
                "Les licences de serveurs ne sont plus payées",
                "Licences de serveurs et d'accès",
                "€/an",
                27_000,
                9_000,
                date(2028, 12, 29),
                None,
                None,
                "financial",
            ),
            (
                "La restauration est testée chaque trimestre",
                "Tests de restauration réussis par an",
                "tests/an",
                0,
                4,
                date(2028, 12, 29),
                None,
                None,
                "risk",
            ),
        ),
    ),
    Sub(
        name="Poste de travail Linux",
        icon="device-desktop",
        type_name="Infrastructure",
        method=Method.waterfall,
        start=date(2027, 3, 1),
        end=date(2029, 12, 28),
        weather=Weather.swell,
        progress=10,
        objective="Passer les postes de bureau à Ubuntu là où les applications le permettent, et "
        "garder sous Linux 150 postes que Windows 11 obligerait à remplacer.",
        tasks=(
            "Inventaire des applications",
            "Préparation du poste Ubuntu",
            "Pilote de 30 postes",
            "Déploiement par vagues",
            "Bilan",
        ),
        final="345 postes sous Ubuntu",
        note="14 applications sur 61 n'existent que sous Windows ; le client du logiciel de "
        "finances et deux modèles d'imprimantes ne fonctionnent pas sous Ubuntu.",
        milestones=(
            ("Inventaire des 61 applications", date(2027, 4, 30)),
            ("Pilote de 30 postes lancé", date(2027, 9, 30)),
            ("Décision de généraliser", date(2027, 10, 15)),
            ("Fin de la première vague", date(2028, 12, 18)),
        ),
        risks=(
            (
                "Applications métier disponibles seulement sous Windows",
                "Garder 35 postes Windows ou passer ces applications en accès distant",
                "technical",
                3,
                3,
                (2, 2),
            ),
            (
                "Imprimantes et périphériques sans pilote Linux",
                "Tester chaque modèle pendant le pilote",
                "technical",
                2,
                2,
                (1, 2),
            ),
        ),
        lines=(
            (INV, 0, "Étude et poste de référence Ubuntu", 10_000),
            (INV, 2, "Déploiement des deux premières vagues", 30_000),
            (INV, 3, "Troisième vague et bilan", 35_000),
            (RUN, 2, "Support des postes Ubuntu", 6_000),
            (RUN, 3, "Support des postes Ubuntu", 10_000),
        ),
        orders=(
            (0, "085", "Étude et poste de référence Ubuntu", 10_000, 50, ((4_000, 15, True),)),
        ),
        benefits=(
            (
                "Postes de travail sous Linux",
                "Postes sous Ubuntu",
                "postes",
                0,
                345,
                date(2029, 12, 28),
                None,
                None,
                "functional",
            ),
            (
                "Des postes gardés au lieu d'être remplacés",
                "Postes non remplacés",
                "postes",
                0,
                150,
                date(2028, 12, 18),
                None,
                None,
                "quality",
            ),
            (
                "Un poste dure plus longtemps",
                "Durée de vie d'un poste",
                "ans",
                6,
                8,
                date(2029, 12, 28),
                None,
                None,
                "quality",
            ),
            (
                "Des postes gardés et des licences Windows qui ne sont plus payées",
                "Renouvellement de postes et licences Windows",
                "€/an",
                20_000,
                0,
                date(2029, 12, 28),
                None,
                None,
                "financial",
            ),
        ),
    ),
)

#: Gain par an des bénéfices financiers : (prévu, mesuré, années). Leur somme est l'économie du
#: programme, 69 k€ par an ; le retour sur investissement se calcule projet par projet
GAINS = {
    "Aucune licence de visioconférence à renouveler": (4_000.0, 4_000.0, 5),
    "Le stockage en ligne Microsoft n'est plus payé": (6_000.0, None, 8),
    "Les licences Office ne sont plus payées": (12_000.0, None, 8),
    "Les licences SharePoint et leur sauvegarde ne sont plus payées": (9_000.0, None, 8),
    "Les licences de serveurs ne sont plus payées": (18_000.0, None, 10),
    "Des postes gardés et des licences Windows qui ne sont plus payées": (20_000.0, None, 8),
}

#: Bénéfices du programme entier : (libellé, indicateur, unité, départ, cible, date, nature).
#: Le premier est un indicateur, pas un gain : un programme n'a pas de budget propre
PROGRAMME_BENEFITS = (
    (
        "Un coût annuel des outils numériques réduit de 41 %",
        "Coût annuel des licences, des abonnements et de l'hébergement, base 100 en 2026",
        "%",
        100,
        59,
        date(2030, 6, 30),
        "quality",
    ),
    (
        "Aucune donnée de la commune sous un droit extra-européen",
        "Données hébergées en Europe par un éditeur européen ou libre",
        "%",
        20,
        100,
        date(2029, 12, 28),
        "risk",
    ),
    (
        "Le travail continue pendant une panne d'un fournisseur",
        "Délai de rétablissement de la messagerie et des fichiers",
        "heures",
        29,
        4,
        date(2028, 12, 29),
        "risk",
    ),
)

#: Charge interne de chaque projet : (équipe, jours), les chiffres de l'étude (§ 3). Elle pèse dans
#: l'Arbitrage comme celle de tout autre projet : le programme, en tête du classement, passe
#: d'abord, et les projets qui suivent se décalent. Un projet terminé ne pèse plus
LOAD = {
    "Connexion unique et annuaire": ("Infrastructure", 60),
    "Visioconférence": ("Infrastructure", 20),
    "Fichiers partagés et messagerie instantanée": ("Applications", 70),
    "Suite bureautique": ("Applications", 90),
    "Espaces SharePoint et extranets": ("Applications", 110),
    "Hébergement hors cloud Microsoft": ("Infrastructure", 120),
    "Poste de travail Linux": ("Infrastructure", 180),
}

#: (prédécesseur, successeur, note) : seules les suites strictes, « attend la fin de »
DEPENDENCIES = (
    (
        "Connexion unique et annuaire",
        "Hébergement hors cloud Microsoft",
        "L'hébergement reprend l'annuaire nettoyé par la connexion unique",
    ),
)

ARBITRATION = (
    "Espaces SharePoint et extranets",
    "Espaces SharePoint : accorder la rallonge, reporter la fermeture ou archiver sans reprise ?",
    [
        {"label": "Accorder la rallonge", "delay": "aucun", "cost": "18 000 €", "load": None},
        {"label": "Reporter la fermeture", "delay": "+3 mois", "cost": None, "load": "+20 j/h"},
        {
            "label": "Archiver les 90 espaces inactifs",
            "delay": "aucun",
            "cost": None,
            "load": None,
        },
    ],
    2,
    "L'inventaire compte 212 espaces au lieu de 80 ; 90 n'ont pas servi depuis deux ans.",
)


def _planned(sub: Sub) -> int:
    return sum(amount for _, _, _, amount in sub.lines)


def seed_autonomy(session: Session, tenant: Tenant) -> None:
    """Crée le programme et ses sept nouveaux projets, une fois, autour du fil rouge existant."""
    from app.budget.budget import recompute
    from app.planning.schedule import sync_project
    from demo import seed

    t = tenant.id
    if session.scalar(select(Project).where(Project.tenant_id == t, Project.name == PROGRAMME)):
        return
    lead = session.scalar(select(Project).where(Project.tenant_id == t, Project.name == LEAD))
    if lead is None or lead.parent_id is not None:
        return
    users = seed._users_by_name(session, tenant)
    types = {
        x.name: x for x in session.scalars(select(ProjectType).where(ProjectType.tenant_id == t))
    }
    theme = session.scalar(select(Theme).where(Theme.tenant_id == t, Theme.name == "Numérique"))
    today = date.today()
    now = datetime.now(UTC)
    year = today.year
    sponsor = users.get(SPONSOR)

    programme = Project(
        tenant_id=t,
        portfolio_id=lead.portfolio_id,
        type_id=lead.type_id,
        kind=ProjectKind.program,
        method=Method.waterfall,
        rank=lead.rank,
        name=PROGRAMME,
        icon="flag",
        objective=OBJECTIVE,
        manager=DIRECTOR,
        weather=Weather.swell,
        progress=0,
        budget_planned=0,
        budget_committed=0,
        start_date=seed.shifted(date(2026, 7, 1)),
        end_date=seed.shifted(date(2029, 12, 28)),
        plan_tier=lead.plan_tier,
        sponsor_id=sponsor.id if sponsor else lead.sponsor_id,
        visibility=Visibility.open,
    )
    if theme:
        programme.themes = [ProjectTheme(theme_id=theme.id, is_primary=True)]
    session.add(programme)
    session.flush()
    session.add(
        WeatherReport(
            tenant_id=t,
            project_id=programme.id,
            weather=Weather.swell,
            comment=WEATHER_NOTE,
            author=DIRECTOR,
        )
    )
    director = users.get(DIRECTOR)
    for days, action, summary in HISTORY:
        session.add(
            ActivityLog(
                tenant_id=t,
                project_id=programme.id,
                action=action,
                summary=summary,
                before={},
                after={},
                author=DIRECTOR,
                user_id=director.id if director else None,
                account_type="member",
                created_at=now - timedelta(days=days),
            )
        )
    # Le fil rouge entre dans le programme : il garde son planning, son budget, son équipe
    lead.parent_id, lead.kind, lead.rank, lead.plan_tier = (
        programme.id,
        ProjectKind.subproject,
        None,
        None,
    )

    vendor = session.scalar(select(Company).where(Company.tenant_id == t, Company.name == VENDOR))
    if vendor is None:
        vendor = Company(tenant_id=t, kind=CompanyKind.supplier, name=VENDOR)
        session.add(vendor)
        session.flush()
    contract = Contract(
        tenant_id=t,
        company_id=vendor.id,
        reference=f"{year - 1}-031",
        title=CONTRACT,
        start_date=today - timedelta(days=260),
        end_date=today + timedelta(days=30 * 38),
        amount_max=300_000,
    )
    session.add(contract)
    session.flush()

    manager = users.get(MANAGER)
    teams = {x.name: x for x in session.scalars(select(Team).where(Team.tenant_id == t))}
    created: dict[str, Project] = {LEAD: lead}
    for sub in SUBS:
        planned = _planned(sub)
        project = Project(
            tenant_id=t,
            portfolio_id=lead.portfolio_id,
            parent_id=programme.id,
            type_id=types[sub.type_name].id if sub.type_name in types else lead.type_id,
            kind=ProjectKind.subproject,
            method=sub.method,
            status=sub.status,
            name=sub.name,
            icon=sub.icon,
            objective=sub.objective,
            manager=MANAGER,
            weather=sub.weather,
            progress=sub.progress,
            budget_planned=planned,
            budget_committed=0,
            budget_spent=0,
            start_date=seed.shifted(sub.start),
            end_date=seed.shifted(sub.end),
            sponsor_id=sponsor.id if sponsor else None,
            visibility=Visibility.restricted,
        )
        if sub.status == ProjectStatus.done:
            project.outcome_delivered = Delivery.yes
            project.outcome_adopted = Adoption.yes
            project.outcome_note = sub.outcome
            project.outcome_on = project.end_date + timedelta(days=15)
        if theme:
            project.themes = [ProjectTheme(theme_id=theme.id, is_primary=True)]
        session.add(project)
        session.flush()
        created[sub.name] = project
        _plan(session, seed, project, sub, vendor, manager)
        _load(session, project, sub, teams)
        sync_project(project)
        _weather(session, project, sub, now)
        _risks(session, project, sub, manager)
        _budget(session, project, sub, vendor, contract, year, today)
        recompute(session, project)
        if manager is not None:
            session.add(
                RoleAssignment(
                    tenant_id=t,
                    user_id=manager.id,
                    scope=Scope.project,
                    scope_id=project.id,
                    role=Role.manager,
                )
            )
    _refresh_baseline(session, t, today)
    session.commit()


def _refresh_baseline(session: Session, tenant_id, today: date) -> None:
    """Le plan de référence initial est recalculé avec le programme : sans cela, l'Arbitrage
    lirait la fin du programme (dans quatre ans) comme un glissement du fil rouge. Un plan déjà
    validé par quelqu'un n'est jamais touché."""
    from app.arbitrage.arbitrage import decision_context, simulate, snapshot
    from app.models import Baseline

    baselines = session.scalars(select(Baseline).where(Baseline.tenant_id == tenant_id)).all()
    if len(baselines) != 1 or baselines[0].reason != "Plan de référence initial":
        return
    session.flush()
    result, tops, leaves_, teams, base = simulate(session, tenant_id, today, None)
    content = snapshot(result, tops, leaves_, base)
    content["context"] = decision_context(session, tenant_id, result, leaves_, teams, base)
    baselines[0].content = content


def seed_autonomy_follow_up(session: Session, tenant: Tenant) -> None:
    """Bénéfices, dépendance et arbitrage du programme : après ceux de la démonstration, dont la
    création s'arrête dès qu'il en existe un (`seed_benefits`, `_seed_dependency`,
    `seed_arbitrations`)."""
    from demo import seed

    t = tenant.id
    names = [PROGRAMME, *(sub.name for sub in SUBS)]
    created = {
        p.name: p
        for p in session.scalars(
            select(Project).where(Project.tenant_id == t, Project.name.in_(names))
        )
    }
    programme = created.get(PROGRAMME)
    if programme is None or len(created) != len(names):
        return
    if session.scalar(select(Benefit).where(Benefit.project_id == programme.id)):
        return
    users = seed._users_by_name(session, tenant)
    manager = users.get(MANAGER)
    today = date.today()
    for sub in SUBS:
        _benefits(session, seed, created[sub.name], sub)
    for i, row in enumerate(PROGRAMME_BENEFITS):
        label, indicator, unit, base, target, due, nature = row
        session.add(
            Benefit(
                tenant_id=t,
                project_id=programme.id,
                label=label,
                indicator=indicator,
                unit=unit,
                baseline=base,
                target=target,
                target_date=seed.shifted(due),
                nature=nature,
                sort_order=i,
            )
        )
    for before, after, note in DEPENDENCIES:
        session.add(
            ProjectDependency(
                tenant_id=t,
                predecessor_id=created[before].id,
                successor_id=created[after].id,
                note=note,
                created_by=DIRECTOR,
            )
        )
    director = users.get(DIRECTOR)
    if manager is not None and director is not None:
        name, question, options, recommended, rationale = ARBITRATION
        session.add(
            ArbitrationRequest(
                tenant_id=t,
                project_id=created[name].id,
                requester_id=manager.id,
                requester_name=manager.name,
                recipient_id=director.id,
                recipient_name=director.name,
                question=question,
                options=options,
                recommended=recommended,
                rationale=rationale,
                due_date=today + timedelta(days=9),
                status=ArbitrationStatus.pending,
            )
        )
    session.commit()


def _plan(session: Session, seed, project: Project, sub: Sub, vendor: Company, manager) -> None:
    """Planning du gabarit de la démonstration, aux noms du projet, puis ses jalons propres."""
    seed.TASKS_OF_PROJECT.setdefault(sub.name, sub.tasks)
    if sub.status == ProjectStatus.draft:
        # En préparation : des jalons, pas encore de tâches
        seed._milestones_only(
            project, sub.type_name, sub.final, MilestoneKind.internal, project.end_date
        )
    else:
        seed._plan(project, sub.type_name, sub.final, MilestoneKind.internal, project.end_date)
    today = date.today()
    span = max(1, (project.end_date - project.start_date).days)
    phases = sorted(
        (x for x in project.tasks if x.kind == TaskKind.phase), key=lambda x: x.sort_order
    )
    done = sub.status == ProjectStatus.done
    for item in project.tasks:
        if item.kind == TaskKind.task:
            if done:
                item.progress = 100
            if item.vendor:
                item.company_id = vendor.id
            elif manager is not None and not done:
                item.assignee_id = manager.id
        elif item.kind == TaskKind.milestone and done:
            item.done = True
    for name, day in sub.milestones:
        when = seed.shifted(day)
        share = (when - project.start_date).days / span
        phase = phases[0 if share < 0.3 else 1 if share < 0.8 else 2] if phases else None
        siblings = [x.sort_order for x in project.tasks if phase and x.parent_id == phase.id]
        project.tasks.append(
            seed._milestone(
                project,
                name,
                when,
                done=done or when <= today,
                parent=phase,
                order=max(siblings, default=max((x.sort_order for x in project.tasks), default=0))
                + 1,
            )
        )
    session.flush()


def _load(session: Session, project: Project, sub: Sub, teams: dict) -> None:
    """Charge interne du projet, confiée à son équipe : répartie sur ses tâches internes selon
    leur durée ; pour un projet en préparation, sans tâches, un profil de charge mensuel. La
    tâche revient à l'équipe, pas à la responsable du projet : la charge de chaque personne,
    dans la fiche de l'équipe, reste celle de la démonstration."""
    name, days = LOAD.get(sub.name, (None, 0))
    team = teams.get(name)
    if team is None or not days:
        return
    tasks = [x for x in project.tasks if x.kind == TaskKind.task and not x.vendor]
    if tasks:
        spans = [max(1, (x.end_date - x.start_date).days + 1) for x in tasks]
        for item, span in zip(tasks, spans, strict=True):
            item.team_id, item.assignee_id = team.id, None
            item.effort = max(1, round(days * span / sum(spans)))
        return
    months = []
    month = project.start_date.replace(day=1)
    while month <= project.end_date:
        months.append(month)
        month = (month + timedelta(days=32)).replace(day=1)
    for month in months:
        session.add(
            LoadProfile(
                tenant_id=project.tenant_id,
                project_id=project.id,
                team_id=team.id,
                month=month,
                days=round(days / len(months), 1),
            )
        )


def _weather(session: Session, project: Project, sub: Sub, now: datetime) -> None:
    if sub.previous is not None:
        session.add(
            WeatherReport(
                tenant_id=project.tenant_id,
                project_id=project.id,
                weather=sub.previous,
                comment="Point d'avancement précédent",
                author=MANAGER,
                created_at=now - timedelta(days=14),
            )
        )
    session.add(
        WeatherReport(
            tenant_id=project.tenant_id,
            project_id=project.id,
            weather=sub.weather,
            comment=sub.note,
            author=MANAGER,
        )
    )


def _risks(session: Session, project: Project, sub: Sub, manager) -> None:
    from demo import seed

    for i, (label, action, category, probability, impact, residual) in enumerate(sub.risks):
        high = severity_of(criticality(probability, impact)) == RiskSeverity.high.value
        session.add(
            Risk(
                tenant_id=project.tenant_id,
                project_id=project.id,
                label=label,
                action=action,
                severity=RiskSeverity(severity_of(criticality(probability, impact))),
                probability=probability,
                impact=impact,
                residual_probability=residual[0],
                residual_impact=residual[1],
                category=RiskCategory(category),
                strategy=RiskStrategy.reduce,
                state=RiskState.treating if high else RiskState.identified,
                owner_id=manager.id if manager is not None else None,
                due_date=seed.risk_due(project.start_date, project.end_date, 0.4 + 0.1 * i, i),
            )
        )


def _budget(
    session: Session,
    project: Project,
    sub: Sub,
    vendor: Company,
    contract: Contract,
    year: int,
    today: date,
) -> None:
    lines = []
    for section, offset, label, amount in sub.lines:
        line = BudgetLine(
            tenant_id=project.tenant_id,
            project_id=project.id,
            section=section,
            fiscal_year=year + offset,
            label=label,
            amount=amount,
            created_by=DIRECTOR,
        )
        session.add(line)
        lines.append(line)
    session.flush()
    for index, number, label, amount, days_ago, invoices in sub.orders:
        order = PurchaseOrder(
            tenant_id=project.tenant_id,
            project_id=project.id,
            budget_line_id=lines[index].id,
            company_id=vendor.id,
            contract_id=contract.id,
            number=f"BC-{year}-{number}",
            label=label,
            amount=amount,
            ordered_on=today - timedelta(days=days_ago),
            created_by=MANAGER,
        )
        session.add(order)
        session.flush()
        for n, (inv_amount, inv_days, paid) in enumerate(invoices, start=1):
            session.add(
                Invoice(
                    tenant_id=project.tenant_id,
                    order_id=order.id,
                    number=f"FA-{year}-{number}{n}",
                    amount=inv_amount,
                    invoice_date=today - timedelta(days=inv_days),
                    paid_on=today - timedelta(days=max(0, inv_days - 20)) if paid else None,
                    created_by=MANAGER,
                )
            )
    session.flush()


def _benefits(session: Session, seed, project: Project, sub: Sub) -> None:
    for i, row in enumerate(sub.benefits):
        label, indicator, unit, base, target, due, actual, measured, nature = row
        gain, gain_actual, years = GAINS.get(label, (None, None, None))
        session.add(
            Benefit(
                tenant_id=project.tenant_id,
                project_id=project.id,
                label=label,
                indicator=indicator,
                unit=unit,
                baseline=base,
                target=target,
                target_date=seed.shifted(due),
                actual=actual,
                measured_on=seed.shifted(measured) if measured else None,
                nature=nature,
                annual_value=gain,
                annual_value_actual=gain_actual,
                value_years=years,
                sort_order=i,
            )
        )
