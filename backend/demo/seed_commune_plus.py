"""Jeu d'exemple « Commune enrichie » d'un essai (0.2.5) : la commune de la démonstration, plus
les sujets numériques qu'un DSI de collectivité porte aujourd'hui.

Le jeu charge d'abord exactement la commune de la démonstration (`seed.seed_commune`), programme
« Autonomie numérique » compris, puis ajoute au portefeuille du numérique, avec les mêmes
personnes :

- l'inclusion numérique (conseillers numériques, permanences en mairie annexe, ateliers,
  partenariat avec France services) ;
- un programme « Numérique responsable » : schéma prévu par la loi REEN et mesure de l'empreinte,
  allongement de la durée de vie des postes et reconditionnement ;
- une expérimentation encadrée d'un assistant de rédaction des courriers (charte d'usage, analyse
  d'impact, règlement européen sur l'IA) ;
- la cartographie applicative, rattachée au plan de continuité et à NIS2 ;
- l'accessibilité numérique (RGAA) des sites et des démarches.

Chaque ajout a son budget, ses jalons, ses tâches, ses risques, sa météo, ses bénéfices attendus
et une demande en cours d'instruction ou d'arbitrage ; une description qui cite ses sources
(textes officiels, journées du réseau DSI13&+, liens vérifiés le 19 novembre 2026), des échanges
et trois documents joints (PDF d'une page fabriqués ici, comme ceux de la démonstration).
Rien de la démonstration n'est modifié : ni `seed.py`, ni ses projets. Les dates sont
relatives au jour du chargement. Tout est fictif.
"""

from __future__ import annotations

from dataclasses import dataclass
from datetime import UTC, date, datetime, timedelta

from sqlalchemy import func, select
from sqlalchemy.orm import Session

from app.models import (
    ArbitrationRequest,
    ArbitrationStatus,
    Attachment,
    Benefit,
    BudgetLine,
    BudgetSection,
    Comment,
    Company,
    CompanyKind,
    Method,
    MilestoneKind,
    Portfolio,
    Project,
    ProjectDependency,
    ProjectKind,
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
    Role,
    RoleAssignment,
    Scope,
    TaskKind,
    Team,
    Tenant,
    Theme,
    Urgency,
    User,
    Visibility,
    Weather,
    WeatherReport,
)
from app.risks.risk_matrix import criticality, severity_of

INV, RUN = BudgetSection.investment, BudgetSection.operating

#: Personnes de la commune, retrouvées par leur adresse sur le domaine du jeu
LOGINS = (
    "sophie.garnier",
    "aurelie.martin",
    "julie.bernard",
    "nadia.haddad",
    "lea.fabre",
    "helene.vidal",
    "thomas.roux",
)
DIRECTOR = "sophie.garnier"
SPONSOR = "helene.vidal"


def _month(today: date, months: int, day: int = 1) -> date:
    """Le `day` du mois situé `months` mois après celui d'aujourd'hui (négatif : avant)."""
    year, month = divmod(today.month - 1 + months, 12)
    return date(today.year + year, month + 1, min(day, 28))


@dataclass(frozen=True)
class Item:
    """Un projet ajouté. Les dates sont en mois depuis le mois du chargement."""

    name: str
    icon: str
    type_name: str
    method: Method
    start: int
    end: int
    weather: Weather
    progress: int
    manager: str
    objective: str
    tasks: tuple[str, str, str, str, str]
    final: str
    note: str
    visibility: Visibility = Visibility.restricted
    previous: Weather | None = None
    team: str | None = None
    #: charge interne en jours, répartie sur les tâches non sous-traitées
    days: int = 0
    #: (nom, mois depuis aujourd'hui) : jalons internes ajoutés au planning
    milestones: tuple[tuple[str, int], ...] = ()
    #: (libellé, action, catégorie, probabilité, impact, résiduel)
    risks: tuple[tuple[str, str, str, int, int, tuple[int, int]], ...] = ()
    #: (section, exercice depuis l'année en cours, libellé, montant)
    lines: tuple[tuple[BudgetSection, int, str, int], ...] = ()
    #: (ligne visée, numéro, libellé, montant, jours écoulés, fournisseur)
    orders: tuple[tuple[int | None, str, str, int, int, str], ...] = ()
    #: (libellé, indicateur, unité, départ, cible, mois de la cible, nature)
    benefits: tuple[tuple[str, str, str, float, float, int, str], ...] = ()


PROGRAMME = "Numérique responsable"
PROGRAMME_OBJECTIVE = (
    "Réduire l'empreinte environnementale du numérique de la commune : adopter le schéma "
    "numérique responsable prévu par la loi REEN, mesurer l'empreinte chaque année, garder les "
    "postes au moins sept ans et donner une seconde vie à ceux qu'on retire."
)

SUPPLIERS = {
    "Ateliers du Réemploi": CompanyKind.supplier,
    "Mesure Sobre Conseil": CompanyKind.supplier,
    "Accès Pour Tous Audit": CompanyKind.supplier,
    "Rédac Souveraine": CompanyKind.supplier,
}

#: Projets du programme « Numérique responsable »
GREEN: tuple[Item, ...] = (
    Item(
        name="Schéma numérique responsable",
        icon="plant-2",
        type_name="Organisation",
        method=Method.waterfall,
        start=-5,
        end=7,
        weather=Weather.swell,
        previous=Weather.calm,
        progress=35,
        manager="aurelie.martin",
        objective="Adopter en conseil municipal le schéma numérique responsable prévu par la loi "
        "REEN, à partir d'une première mesure de l'empreinte du parc, des serveurs et des "
        "impressions, avec des objectifs chiffrés et un bilan annuel.",
        tasks=(
            "Mesure de l'empreinte du numérique",
            "Concertation des directions",
            "Rédaction du schéma",
            "Délibération du conseil municipal",
            "Indicateurs et bilan annuel",
        ),
        final="Schéma voté en conseil municipal",
        note="La mesure de l'empreinte a pris un mois de plus : l'inventaire des imprimantes et "
        "des écrans des écoles était incomplet. Le vote reste prévu au conseil de printemps.",
        team="Infrastructure",
        days=35,
        milestones=(("Bilan de l'empreinte présenté au comité du numérique", -1),),
        risks=(
            (
                "Inventaire du parc incomplet pour mesurer l'empreinte",
                "Relevé sur site des écoles et des équipements partagés",
                "technical",
                3,
                2,
                (2, 2),
            ),
            (
                "Schéma voté sans moyens pour l'appliquer",
                "Chaque objectif porte un responsable et une ligne au budget",
                "organisation",
                2,
                3,
                (1, 3),
            ),
        ),
        lines=(
            (RUN, 0, "Mesure de l'empreinte et accompagnement du schéma", 18_000),
            (RUN, 1, "Bilan annuel de l'empreinte", 6_000),
        ),
        orders=(
            (0, "211", "Mesure de l'empreinte du numérique", 18_000, 120, "Mesure Sobre Conseil"),
        ),
        benefits=(
            (
                "Empreinte carbone du numérique mesurée et suivie",
                "Émissions du numérique par agent",
                "kg CO2e/agent",
                310,
                250,
                30,
                "risk",
            ),
            (
                "Moins d'impressions",
                "Pages imprimées par an",
                "pages",
                2_400_000,
                1_600_000,
                24,
                "financial",
            ),
        ),
    ),
    Item(
        name="Allongement de la durée de vie des postes",
        icon="recycle",
        type_name="Infrastructure",
        method=Method.kanban,
        start=-3,
        end=12,
        weather=Weather.calm,
        progress=25,
        manager="aurelie.martin",
        objective="Garder les postes au moins sept ans au lieu de cinq : remise à niveau des "
        "postes de cinq ans (disque SSD, mémoire), achat de postes reconditionnés pour les usages "
        "simples, dons des postes retirés aux écoles et aux associations après effacement "
        "certifié.",
        tasks=(
            "Inventaire de l'âge et de l'état des postes",
            "Choix d'une filière de reconditionnement",
            "Remise à niveau des postes de cinq ans",
            "Dons aux écoles et aux associations",
            "Bilan des achats évités",
        ),
        final="Bilan présenté au comité du numérique",
        note="120 postes remis à niveau sur 300 prévus ; aucun retour au support après "
        "l'intervention.",
        team="Infrastructure",
        days=60,
        milestones=(
            ("Convention avec la filière de reconditionnement", -1),
            ("Premier lot de 50 postes donnés", 4),
        ),
        risks=(
            (
                "Données résiduelles sur les disques des postes donnés",
                "Effacement certifié, procès-verbal par lot",
                "security",
                2,
                4,
                (1, 4),
            ),
            (
                "Pièces introuvables pour les modèles les plus anciens",
                "Stock de pièces prélevées sur les postes réformés",
                "vendor",
                2,
                2,
                (1, 2),
            ),
        ),
        lines=(
            (INV, 0, "Disques SSD et barrettes mémoire (300 postes)", 27_000),
            (INV, 1, "Postes reconditionnés pour les usages simples", 30_000),
            (RUN, 0, "Effacement certifié et reconditionnement", 8_000),
        ),
        orders=(
            (0, "214", "Disques SSD et mémoire, premier lot", 12_000, 70, "Ateliers du Réemploi"),
            (2, "215", "Effacement certifié de 80 postes", 3_000, 40, "Ateliers du Réemploi"),
            # Jeux d'essai 0.5.0 : la ligne d'effacement dépassée (9 500 € engagés pour 8 000 €), et
            # une commande sans ligne, que le contrôle des crédits ne regarde pas
            (
                2,
                "216",
                "Effacement certifié de 200 postes de plus",
                6_500,
                12,
                "Ateliers du Réemploi",
            ),
            (None, "217", "Housses et sacoches de transport", 900, 20, "Ateliers du Réemploi"),
        ),
        benefits=(
            (
                "Les postes durent plus longtemps",
                "Durée de vie moyenne des postes",
                "ans",
                5,
                7,
                24,
                "financial",
            ),
            (
                "Postes retirés donnés plutôt que détruits",
                "Part des postes retirés réemployés",
                "%",
                10,
                80,
                12,
                "quality",
            ),
        ),
    ),
)

ITEMS: tuple[Item, ...] = (
    Item(
        name="Inclusion numérique",
        icon="heart-handshake",
        type_name="Organisation",
        method=Method.kanban,
        start=-8,
        end=10,
        weather=Weather.swell,
        previous=Weather.calm,
        progress=45,
        manager="nadia.haddad",
        visibility=Visibility.open,
        objective="Accompagner les habitants éloignés du numérique dans leurs démarches : deux "
        "conseillers numériques, une permanence chaque semaine dans les deux mairies annexes, des "
        "ateliers collectifs et un partenariat avec la maison France services du quartier Est.",
        tasks=(
            "Recrutement des deux conseillers numériques",
            "Convention avec France services",
            "Permanences en mairie annexe",
            "Ateliers collectifs",
            "Évaluation des accompagnements",
        ),
        final="Bilan de la première année",
        note="Les permanences sont pleines, mais l'aide de l'État aux conseillers numériques "
        "baisse l'an prochain : leur financement doit être arbitré au budget.",
        milestones=(
            ("Conseillers numériques en poste", -6),
            ("Convention France services signée", -3),
            ("500 accompagnements réalisés", 3),
        ),
        risks=(
            (
                "Baisse de l'aide de l'État aux conseillers numériques",
                "Inscrire au budget la part communale ; chercher le cofinancement du département",
                "budget",
                3,
                4,
                (2, 3),
            ),
            (
                "Ateliers du soir peu fréquentés",
                "Déplacer les ateliers au samedi matin et à la médiathèque",
                "organisation",
                3,
                2,
                (2, 2),
            ),
        ),
        lines=(
            (RUN, 0, "Deux conseillers numériques (part communale)", 52_000),
            (RUN, 1, "Deux conseillers numériques (part communale)", 64_000),
            (INV, 0, "Postes et tablettes en libre accès dans les mairies annexes", 14_000),
            (RUN, 0, "Supports et petit matériel des ateliers", 4_000),
        ),
        orders=(
            (
                2,
                "202",
                "Six postes et dix tablettes en libre accès",
                14_000,
                200,
                "Ateliers du Réemploi",
            ),
        ),
        benefits=(
            (
                "Habitants accompagnés dans leurs démarches",
                "Accompagnements par an",
                "accompagnements",
                0,
                1_200,
                10,
                "functional",
            ),
            (
                "Moins de démarches abandonnées à l'accueil",
                "Démarches réorientées faute d'aide",
                "par mois",
                90,
                30,
                10,
                "quality",
            ),
        ),
    ),
    Item(
        name="Assistant de rédaction des courriers",
        icon="bulb",
        type_name="Application",
        method=Method.waterfall,
        start=-2,
        end=8,
        weather=Weather.swell,
        progress=20,
        manager="julie.bernard",
        objective="Expérimenter pendant six mois, avec quinze agents de l'accueil et du service "
        "courrier, un assistant d'intelligence artificielle qui propose un premier jet de réponse "
        "aux courriers des usagers, toujours relu et signé par un agent. Hébergé en France, sans "
        "réutilisation des données, encadré par une charte d'usage, une analyse d'impact sur la "
        "protection des données et la qualification au titre du règlement européen sur l'IA.",
        tasks=(
            "Charte d'usage et analyse des risques",
            "Choix de la solution et de l'hébergement",
            "Expérimentation avec quinze agents",
            "Évaluation de la qualité des réponses",
            "Décision de généralisation",
        ),
        final="Bilan de l'expérimentation au comité du numérique",
        note="La charte est validée ; l'expérimentation attend l'avis du délégué à la protection "
        "des données sur l'analyse d'impact. Aucun courrier réel n'est traité d'ici là.",
        team="Applications",
        days=45,
        milestones=(
            ("Charte d'usage validée par le comité de direction", -1),
            ("Analyse d'impact validée par le délégué à la protection des données", 1),
            ("Début de l'expérimentation", 2),
        ),
        risks=(
            (
                "Données personnelles des usagers transmises au service d'IA",
                "Pseudonymisation avant envoi, hébergement en France, aucune réutilisation "
                "contractuelle",
                "legal",
                3,
                4,
                (1, 3),
            ),
            (
                "Réponse erronée envoyée sans relecture",
                "Relecture et signature obligatoires, mention dans la charte, contrôle par "
                "échantillon",
                "organisation",
                2,
                4,
                (1, 3),
            ),
            (
                "Obligations du règlement européen sur l'IA mal qualifiées",
                "Qualification du système avec le service juridique avant l'expérimentation",
                "legal",
                2,
                3,
                (1, 2),
            ),
            (
                "Agents réticents ou usage hors charte",
                "Agents volontaires, formation, outils grand public bloqués sur les postes",
                "organisation",
                2,
                2,
                (1, 2),
            ),
        ),
        lines=(
            (RUN, 0, "Abonnement à l'assistant, six mois d'expérimentation", 9_000),
            (INV, 0, "Paramétrage et modèles de courriers", 15_000),
            (RUN, 0, "Accompagnement juridique : analyse d'impact et règlement sur l'IA", 6_000),
        ),
        orders=((1, "221", "Paramétrage de l'assistant", 15_000, 30, "Rédac Souveraine"),),
        benefits=(
            (
                "Réponses aux usagers plus rapides",
                "Délai moyen de réponse à un courrier",
                "jours",
                18,
                10,
                9,
                "quality",
            ),
            (
                "Temps des agents rendu à l'accueil",
                "Temps de rédaction par courrier",
                "minutes",
                25,
                15,
                9,
                "functional",
            ),
        ),
    ),
    Item(
        name="Cartographie applicative",
        icon="network",
        type_name="Infrastructure",
        method=Method.waterfall,
        start=-4,
        end=6,
        weather=Weather.swell,
        progress=40,
        manager="aurelie.martin",
        objective="Connaître chaque application métier de la commune : éditeur, hébergement, "
        "données, dépendances, fin de support, criticité et durée d'interruption admissible. "
        "La cartographie alimente le plan de continuité et le registre attendu par NIS2.",
        tasks=(
            "Inventaire des applications métier",
            "Entretiens avec les directions",
            "Dépendances et flux entre applications",
            "Criticité et durée d'interruption admissible",
            "Plan de traitement des fins de support",
        ),
        final="Cartographie remise au plan de continuité",
        note="85 applications inventoriées, dont 14 installées par les services sans la DSI ; "
        "le logiciel d'état civil arrive en fin de support sans successeur choisi.",
        team="Infrastructure",
        days=40,
        milestones=(
            ("85 applications inventoriées", -1),
            ("Criticité validée par les directions", 3),
        ),
        risks=(
            (
                "Logiciel d'état civil en fin de support sans successeur",
                "Consultation lancée ; extension de support négociée pour un an",
                "technical",
                3,
                4,
                (2, 3),
            ),
            (
                "Applications installées par les services sans la DSI",
                "Recensement par direction et règle d'achat validée par le comité",
                "security",
                3,
                3,
                (2, 2),
            ),
        ),
        lines=(
            (INV, 0, "Outil de cartographie et reprise de l'inventaire", 12_000),
            (RUN, 1, "Licence de l'outil de cartographie", 3_000),
        ),
        benefits=(
            (
                "Chaque application critique a son plan de reprise",
                "Applications critiques avec plan de reprise",
                "%",
                20,
                100,
                12,
                "risk",
            ),
            (
                "Aucune application en fin de support sans plan",
                "Applications en fin de support sans plan",
                "applications",
                9,
                0,
                12,
                "risk",
            ),
        ),
    ),
    Item(
        name="Accessibilité numérique des sites et démarches",
        icon="accessible",
        type_name="Application",
        method=Method.waterfall,
        start=-1,
        end=11,
        weather=Weather.calm,
        progress=10,
        manager="lea.fabre",
        visibility=Visibility.open,
        objective="Rendre le site de la commune et les démarches en ligne conformes au RGAA : "
        "audit, schéma pluriannuel, corrections, déclaration d'accessibilité publiée, de 38 % à "
        "plus de 75 % de critères respectés.",
        tasks=(
            "Audit RGAA du site et des démarches",
            "Schéma pluriannuel d'accessibilité",
            "Corrections des gabarits et des formulaires",
            "Recette avec des usagers en situation de handicap",
            "Déclaration d'accessibilité publiée",
        ),
        final="Déclaration d'accessibilité publiée",
        note="L'audit est commandé ; le schéma pluriannuel sera présenté au prochain comité du "
        "numérique.",
        team="Applications",
        days=50,
        milestones=(("Audit RGAA remis", 2),),
        risks=(
            (
                "Formulaires de paiement des éditeurs non conformes",
                "Clause d'accessibilité dans les marchés, demande de feuille de route",
                "vendor",
                3,
                2,
                (2, 2),
            ),
        ),
        lines=(
            (RUN, 0, "Audit RGAA du site et de dix démarches", 11_000),
            (INV, 0, "Corrections des gabarits et des formulaires", 24_000),
            (RUN, 1, "Audit de contrôle", 5_000),
        ),
        orders=((0, "231", "Audit RGAA", 11_000, 15, "Accès Pour Tous Audit"),),
        benefits=(
            (
                "Site et démarches accessibles",
                "Taux de conformité au RGAA",
                "%",
                38,
                75,
                11,
                "quality",
            ),
        ),
    ),
)

#: Liens avec les projets de la démonstration, qui ne changent pas : (avant, après, note)
DEPENDENCIES = (
    (
        "Renouvellement des postes",
        "Allongement de la durée de vie des postes",
        "Les postes retirés par le renouvellement partent en reconditionnement.",
    ),
    (
        "Cartographie applicative",
        "Sauvegardes et plan de reprise",
        "Le plan de reprise suit la criticité des applications établie par la cartographie.",
    ),
    (
        "Portail citoyen",
        "Accessibilité numérique des sites et démarches",
        "Les démarches du portail entrent dans l'audit RGAA.",
    ),
    (
        "Schéma numérique responsable",
        "Allongement de la durée de vie des postes",
        "Le schéma fixe l'objectif de sept ans par poste.",
    ),
)

#: Demandes en cours, une par sujet : (demandeur, titre, besoin, bénéfices, urgence, statut,
#: notes, estimation (k€, équipe, j/h par mois, mois))
REQUESTS = (
    (
        "nadia.haddad",
        "Permanence numérique au centre social des Tilleuls",
        "Les habitants du quartier des Tilleuls ne viennent pas jusqu'aux mairies annexes ; le "
        "centre social propose une salle deux demi-journées par semaine.",
        "Habitants accompagnés près de chez eux, moins de démarches abandonnées.",
        Urgency.normal,
        RequestStatus.arbitration,
        [4, 2, 4, 3, 4],
        (18, None, 0, 12),
    ),
    (
        "aurelie.martin",
        "Reconditionnement des postes pour les associations",
        "Une vingtaine d'associations demandent des ordinateurs ; les postes retirés pourraient "
        "leur être donnés après remise à niveau, au lieu d'être revendus en lot.",
        "Réemploi local, lien avec les associations, moins de déchets électroniques.",
        Urgency.low,
        RequestStatus.arbitration,
        [3, 1, 4, 2, 4],
        (12, "Infrastructure", 3, 6),
    ),
    (
        "julie.bernard",
        "Assistant de réponse aux questions des usagers sur le site",
        "Les questions simples (horaires, pièces à fournir) occupent l'accueil téléphonique ; un "
        "assistant sur le site pourrait y répondre à partir des pages de la commune.",
        "Accueil téléphonique déchargé, réponses le soir et le week-end.",
        Urgency.normal,
        RequestStatus.review,
        [3, 1, 3, 2, 2],
        (35, "Applications", 4, 6),
    ),
    (
        "sophie.garnier",
        "Remplacement du logiciel d'état civil",
        "Le logiciel d'état civil arrive en fin de support ; la cartographie applicative le "
        "classe critique, sans successeur choisi.",
        "Continuité du service d'état civil, conformité au plan de continuité.",
        Urgency.critical,
        RequestStatus.arbitration,
        [4, 5, 3, 5, 2],
        (90, "Applications", 6, 8),
    ),
    (
        "lea.fabre",
        "Sous-titrage des vidéos du conseil municipal",
        "Les vidéos du conseil municipal ne sont ni sous-titrées ni transcrites ; elles ne "
        "respectent pas le RGAA.",
        "Séances accessibles aux personnes sourdes et malentendantes.",
        Urgency.normal,
        RequestStatus.review,
        [3, 3, 2, 2, 4],
        (8, "Applications", 2, 3),
    ),
)

ARBITRATION = (
    "Assistant de rédaction des courriers",
    "Ouvrir l'expérimentation au service de l'état civil dès le départ, ou s'en tenir à "
    "l'accueil et au courrier ?",
    [
        {"label": "S'en tenir à l'accueil et au courrier", "delay": "aucun", "cost": None},
        {
            "label": "Ouvrir à l'état civil",
            "delay": "+1 mois",
            "cost": "4 000 €",
            "load": "+10 j/h",
        },
    ],
    0,
    "L'état civil traite des données sensibles : l'analyse d'impact serait à reprendre.",
)


#: Sources citées, toutes vérifiées le 19 novembre 2026
REEN = "https://www.legifrance.gouv.fr/jorf/id/JORFTEXT000044327272"
ECORESPONSABLE = "https://ecoresponsable.numerique.gouv.fr/"
AI_ACT = "https://eur-lex.europa.eu/eli/reg/2024/1689/oj"
RGAA = "https://accessibilite.numerique.gouv.fr/"
FRANCE_SERVICES = "https://www.france-services.gouv.fr/"
CONSEILLER = "https://www.conseiller-numerique.gouv.fr/"
WINDOWS_10 = "https://www.microsoft.com/fr-fr/windows/end-of-support"
SUITE_TERRITORIALE = "https://suiteterritoriale.anct.gouv.fr/"
DSI13_NOV_2025 = (
    "https://dsi13.org/The-camp-THEMES-CYBERSECURITE-NIS2-Accessibilite-et-IA-Novembre-2025"
)
DSI13_JUL_2026 = "https://dsi13.org/Journee-DSI13-a-thecamp-JUILLET-2026"
DSI13_JOURNEES = "https://dsi13.org/Journees-2021-2024"

#: Description de chaque projet ajouté : contexte, enjeux, périmètre, bénéfices, indicateurs
DESCRIPTIONS = {
    PROGRAMME: (
        "Contexte : la loi du 15 novembre 2021 visant à réduire l'empreinte environnementale du "
        f"numérique (REEN, {REEN}) demande aux collectivités une stratégie numérique "
        "responsable ; les terminaux pèsent l'essentiel de l'empreinte.\n"
        "Enjeux : réduire l'empreinte sans dégrader le service, et dépenser moins en "
        "renouvellement de matériel.\n"
        "Périmètre : le schéma numérique responsable et la mesure de l'empreinte, l'allongement "
        "de la durée de vie des postes et leur reconditionnement.\n"
        "Bénéfices attendus : des postes gardés sept ans, des achats évités, des postes donnés "
        "aux écoles et aux associations.\n"
        "Indicateurs : émissions du numérique par agent, durée de vie moyenne des postes, part "
        "des postes réemployés.\n"
        "Le sujet a nourri plusieurs journées du réseau DSI13&+ : un retour d'expérience d'audit "
        f"de numérique responsable y a été présenté en juillet 2026 ({DSI13_JUL_2026})."
    ),
    "Schéma numérique responsable": (
        "Contexte : la loi REEN prévoit une stratégie numérique responsable dans les territoires "
        f"({REEN}). La commune n'a jamais mesuré l'empreinte de son numérique.\n"
        "Enjeux : fixer des objectifs chiffrés, votés en conseil municipal, et s'y tenir.\n"
        "Périmètre : mesure de l'empreinte (postes, écrans, imprimantes, serveurs, impressions), "
        "concertation des directions, rédaction du schéma, délibération, bilan annuel. Les "
        "référentiels et guides de la mission interministérielle numérique écoresponsable "
        f"servent de base ({ECORESPONSABLE}).\n"
        "Bénéfices attendus : une empreinte connue, des achats plus sobres, moins "
        "d'impressions.\n"
        "Indicateurs : kg CO2e par agent, pages imprimées par an, part des achats avec un critère "
        "environnemental."
    ),
    "Allongement de la durée de vie des postes": (
        "Contexte : la fin du support de Windows 10 le 14 octobre 2025 a poussé à renouveler "
        f"des postes encore en bon état ({WINDOWS_10}). La commune veut garder ses postes sept "
        "ans au lieu de cinq.\n"
        "Enjeux : la fabrication des terminaux pèse l'essentiel de l'empreinte du numérique ; "
        "chaque poste gardé deux ans de plus est un achat évité.\n"
        "Périmètre : remise à niveau des postes de cinq ans (disque SSD, mémoire), achat de "
        "postes reconditionnés pour les usages simples, dons des postes retirés après "
        "effacement certifié.\n"
        "Bénéfices attendus : 60 achats de postes évités par an, des postes donnés aux écoles et "
        "aux associations.\n"
        "Indicateurs : durée de vie moyenne des postes, part des postes retirés réemployés, "
        "appels au support après remise à niveau."
    ),
    "Inclusion numérique": (
        "Contexte : un habitant sur six peine à faire ses démarches en ligne ; l'accueil de la "
        "mairie réoriente chaque mois des dizaines de personnes faute d'aide. Le dispositif des "
        f"conseillers numériques évolue en 2026 vers un label porté par les structures "
        f"({CONSEILLER}).\n"
        "Enjeux : qu'aucune démarche ne soit abandonnée faute d'accompagnement, au plus près des "
        "quartiers.\n"
        "Périmètre : deux conseillers numériques, une permanence chaque semaine dans les deux "
        "mairies annexes, des ateliers collectifs, et une convention avec la maison France "
        f"services du quartier Est ({FRANCE_SERVICES}).\n"
        "Bénéfices attendus : 1 200 accompagnements par an, des habitants plus autonomes, un "
        "accueil déchargé.\n"
        "Indicateurs : accompagnements réalisés, démarches réorientées faute d'aide, "
        "fréquentation des ateliers. L'inclusion numérique a fait l'objet d'une journée du "
        f"réseau DSI13&+ en mai 2024 ({DSI13_JOURNEES})."
    ),
    "Assistant de rédaction des courriers": (
        "Contexte : le service courrier reçoit 900 courriers d'usagers par mois et répond en 18 "
        "jours en moyenne. Le règlement européen sur l'intelligence artificielle "
        f"({AI_ACT}) encadre désormais ces usages.\n"
        "Enjeux : gagner du temps sans perdre la maîtrise : chaque réponse reste relue et "
        "signée par un agent, aucune donnée n'est réutilisée par le fournisseur.\n"
        "Périmètre : six mois d'expérimentation avec quinze agents volontaires de l'accueil et "
        "du courrier ; charte d'usage, analyse d'impact sur la protection des données, "
        "qualification au titre du règlement sur l'IA ; hébergement en France.\n"
        "Bénéfices attendus : des réponses plus rapides, du temps rendu à l'accueil.\n"
        "Indicateurs : délai moyen de réponse, temps de rédaction par courrier, part des "
        "propositions reprises sans modification de fond. Les retours d'expérience de "
        f"collectivités ont été discutés au réseau DSI13&+ en novembre 2025 ({DSI13_NOV_2025})."
    ),
    "Cartographie applicative": (
        "Contexte : la directive NIS2 classe les communes importantes parmi les entités à "
        "protéger ; elle suppose de connaître son système d'information. La commune n'a pas "
        "d'inventaire fiable de ses applications métier.\n"
        "Enjeux : savoir quoi protéger et quoi redémarrer d'abord après un incident.\n"
        "Périmètre : 85 applications métier, leur éditeur, leur hébergement, leurs données, "
        "leurs dépendances, leur fin de support, leur criticité et leur durée d'interruption "
        "admissible. La cartographie alimente le plan de continuité et le programme NIS2.\n"
        "Bénéfices attendus : un plan de reprise par application critique, aucune fin de "
        "support découverte trop tard.\n"
        "Indicateurs : part des applications critiques avec plan de reprise, applications en "
        "fin de support sans plan. Cybersécurité et NIS2 étaient au programme de la journée "
        f"DSI13&+ de novembre 2025 ({DSI13_NOV_2025}) ; la cartographie logicielle a eu sa "
        f"propre journée ({DSI13_JOURNEES})."
    ),
    "Accessibilité numérique des sites et démarches": (
        "Contexte : le site de la commune et ses démarches en ligne respectent 38 % des critères "
        f"du référentiel général d'amélioration de l'accessibilité (RGAA, {RGAA}) ; la "
        "déclaration d'accessibilité n'est pas à jour.\n"
        "Enjeux : une obligation légale, et des démarches utilisables par tous les habitants, "
        "y compris avec un lecteur d'écran ou au clavier.\n"
        "Périmètre : audit du site et de dix démarches, schéma pluriannuel, corrections des "
        "gabarits et des formulaires, recette avec des usagers en situation de handicap, "
        "déclaration publiée.\n"
        "Bénéfices attendus : plus de 75 % de critères respectés, moins d'appels pour une "
        "démarche impossible en ligne.\n"
        "Indicateurs : taux de conformité au RGAA, démarches auditées, réclamations reçues. "
        "L'accessibilité figurait au programme de la journée DSI13&+ de novembre 2025 "
        f"({DSI13_NOV_2025})."
    ),
}

#: Échanges sur la fiche de chaque projet : (auteur, texte, heures écoulées)
EXCHANGES = {
    PROGRAMME: (
        (
            "sophie.garnier",
            "Point au comité du numérique : le schéma passera au conseil de printemps. Les "
            f"guides de la mission numérique écoresponsable sont utiles ({ECORESPONSABLE}).",
            70,
        ),
        ("aurelie.martin", "Noté. Je joins la feuille de route du programme.", 50),
    ),
    "Schéma numérique responsable": (
        (
            "aurelie.martin",
            "Le relevé des imprimantes des écoles est fini : 74 au lieu des 52 de "
            "l'inventaire. Le bilan de l'empreinte est à jour.",
            40,
        ),
        (
            "sophie.garnier",
            "Merci. Pour le texte du schéma, reprenons la structure prévue par la loi REEN "
            f"({REEN}).",
            22,
        ),
    ),
    "Allongement de la durée de vie des postes": (
        (
            "thomas.roux",
            "Premier lot de 50 postes remis à niveau : aucun retour au support. Les postes "
            f"passés à Windows 11 n'ont pas eu de souci ({WINDOWS_10}).",
            30,
        ),
        ("aurelie.martin", "Parfait. Le procès-verbal d'effacement du lot est joint.", 12),
    ),
    "Inclusion numérique": (
        (
            "nadia.haddad",
            "La maison France services du quartier Est accepte de partager l'agenda des "
            f"rendez-vous ({FRANCE_SERVICES}). La convention est jointe.",
            60,
        ),
        (
            "helene.vidal",
            "Bien. Préparez la note pour le budget : la part communale des conseillers "
            f"augmente avec la nouvelle formule du dispositif ({CONSEILLER}).",
            28,
        ),
    ),
    "Assistant de rédaction des courriers": (
        (
            "julie.bernard",
            "La charte d'usage est validée. L'analyse d'impact part chez le délégué à la "
            "protection des données ; la qualification au titre du règlement sur l'IA est "
            f"jointe ({AI_ACT}).",
            45,
        ),
        (
            "sophie.garnier",
            "Aucun courrier réel avant l'avis du délégué. Gardons un échantillon de contrôle "
            "chaque semaine pendant l'expérimentation.",
            20,
        ),
    ),
    "Cartographie applicative": (
        (
            "aurelie.martin",
            "85 applications inventoriées, dont 14 installées sans la DSI. Le logiciel d'état "
            "civil arrive en fin de support : une demande est déposée.",
            36,
        ),
        (
            "sophie.garnier",
            "Merci. Regardons aussi les services de la Suite territoriale de l'ANCT pour "
            f"certaines briques ({SUITE_TERRITORIALE}).",
            18,
        ),
    ),
    "Accessibilité numérique des sites et démarches": (
        (
            "lea.fabre",
            f"L'audit suivra la version 4.1.2 du RGAA ({RGAA}) ; une version 5 est en "
            "préparation, on en tiendra compte dans le schéma pluriannuel.",
            26,
        ),
        ("nadia.haddad", "Je relaie l'appel à volontaires pour la recette avec les usagers.", 10),
    ),
}

#: Documents joints à chaque projet : (fichier, auteur, titre, lignes)
DOCUMENTS = {
    PROGRAMME: (
        (
            "Feuille de route - Numérique responsable.pdf",
            "aurelie.martin",
            "Feuille de route du programme Numérique responsable",
            [
                "1. Schéma numérique responsable : mesure, concertation, vote, bilan annuel.",
                "2. Durée de vie des postes : remise à niveau, reconditionné, dons.",
                "3. Gouvernance : comité du numérique chaque trimestre.",
                "4. Budget : 89 k€ sur deux exercices.",
            ],
        ),
        (
            "Note de cadrage - Numérique responsable.pdf",
            "sophie.garnier",
            "Note de cadrage - Numérique responsable",
            [
                "Contexte : loi REEN du 15 novembre 2021.",
                "Objectif : postes gardés sept ans, empreinte mesurée chaque année.",
                "Hors périmètre : centres de données de l'hébergeur.",
            ],
        ),
        (
            "Compte rendu du comité du numérique - programme.pdf",
            "sophie.garnier",
            "Compte rendu du comité du numérique",
            [
                "Point sur le programme : schéma en houle, postes au calme.",
                "Décision : vote du schéma au conseil de printemps.",
                "Action : chiffrer les objectifs avant la concertation des élus.",
            ],
        ),
    ),
    "Schéma numérique responsable": (
        (
            "Bilan de l'empreinte du numérique.pdf",
            "aurelie.martin",
            "Bilan de l'empreinte du numérique",
            [
                "Parc mesuré : 520 postes, 610 écrans, 74 imprimantes, 38 serveurs.",
                "Fabrication des terminaux : 78 % de l'empreinte.",
                "Impressions : 2,4 millions de pages par an.",
                "Émissions estimées : 310 kg CO2e par agent et par an.",
            ],
        ),
        (
            "Projet de schéma numérique responsable.pdf",
            "aurelie.martin",
            "Projet de schéma numérique responsable",
            [
                "Axe 1 : acheter moins et plus durable.",
                "Axe 2 : allonger la durée de vie des équipements.",
                "Axe 3 : sobriété des services en ligne et des impressions.",
                "Axe 4 : sensibiliser les agents et les élus.",
            ],
        ),
        (
            "Compte rendu de concertation des directions.pdf",
            "aurelie.martin",
            "Concertation des directions",
            [
                "Cinq ateliers, 42 participants.",
                "Demande forte : moins d'imprimantes individuelles.",
                "Point d'attention : écrans des écoles, renouvelés par l'Éducation.",
            ],
        ),
    ),
    "Allongement de la durée de vie des postes": (
        (
            "Cahier des charges - reconditionnement.pdf",
            "aurelie.martin",
            "Cahier des charges - reconditionnement des postes",
            [
                "Lot 1 : disques SSD et mémoire pour 300 postes.",
                "Lot 2 : postes reconditionnés, garantie de trois ans.",
                "Lot 3 : effacement certifié et procès-verbal par lot.",
            ],
        ),
        (
            "PV d'effacement certifié - lot 1.pdf",
            "thomas.roux",
            "Procès-verbal d'effacement certifié - lot 1",
            [
                "50 postes, effacement en sept passes, journal joint par numéro de série.",
                "Aucun disque illisible ; deux disques détruits physiquement.",
            ],
        ),
        (
            "Convention de don aux associations.pdf",
            "aurelie.martin",
            "Convention de don de postes aux associations",
            [
                "Postes donnés en l'état, effacés, sans garantie.",
                "L'association s'engage à confier la fin de vie à une filière agréée.",
            ],
        ),
    ),
    "Inclusion numérique": (
        (
            "Convention France services.pdf",
            "nadia.haddad",
            "Convention avec la maison France services du quartier Est",
            [
                "Orientation réciproque des usagers, agenda partagé des rendez-vous.",
                "Permanence commune le jeudi après-midi.",
                "Bilan conjoint chaque semestre.",
            ],
        ),
        (
            "Planning des permanences.pdf",
            "nadia.haddad",
            "Planning des permanences numériques",
            [
                "Mairie annexe Est : mardi matin et jeudi après-midi.",
                "Mairie annexe Ouest : mercredi et samedi matin.",
                "Ateliers collectifs : un samedi sur deux, à la médiathèque.",
            ],
        ),
        (
            "Bilan du premier semestre - inclusion.pdf",
            "nadia.haddad",
            "Bilan du premier semestre",
            [
                "540 accompagnements, dont 60 % pour des démarches sociales.",
                "Ateliers du soir peu suivis : déplacés au samedi matin.",
            ],
        ),
    ),
    "Assistant de rédaction des courriers": (
        (
            "Charte d'usage de l'assistant de rédaction.pdf",
            "julie.bernard",
            "Charte d'usage de l'assistant de rédaction",
            [
                "1. Toute réponse est relue, corrigée si besoin et signée par un agent.",
                "2. Aucune donnée de santé ni pièce d'identité n'est saisie.",
                "3. Les usagers sont informés qu'un outil d'aide à la rédaction est utilisé.",
                "4. Les outils grand public restent interdits sur les postes.",
            ],
        ),
        (
            "Analyse de risques - assistant de rédaction.pdf",
            "julie.bernard",
            "Analyse de risques et analyse d'impact",
            [
                "Données personnelles : pseudonymisation avant envoi, hébergement en France.",
                "Erreurs de contenu : relecture obligatoire, contrôle par échantillon.",
                "Règlement sur l'IA : usage d'aide à la rédaction, obligations de transparence.",
            ],
        ),
        (
            "Protocole d'expérimentation.pdf",
            "julie.bernard",
            "Protocole d'expérimentation",
            [
                "Quinze agents volontaires, six mois, courriers simples seulement.",
                "Mesures : délai de réponse, temps de rédaction, qualité jugée par un relecteur.",
                "Décision de généralisation au comité du numérique.",
            ],
        ),
    ),
    "Cartographie applicative": (
        (
            "Inventaire des applications métier.pdf",
            "aurelie.martin",
            "Inventaire des applications métier",
            [
                "85 applications, 31 éditeurs, 22 hébergées hors de la mairie.",
                "14 installées par les services sans la DSI.",
                "9 en fin de support dans les 18 mois, dont l'état civil.",
            ],
        ),
        (
            "Matrice de criticité et DMIA.pdf",
            "aurelie.martin",
            "Criticité et durée maximale d'interruption admissible",
            [
                "Critiques (moins de 4 h) : état civil, paie, finances, messagerie.",
                "Importantes (moins de 48 h) : urbanisme, restauration, portail citoyen.",
                "Autres : reprise sous une semaine.",
            ],
        ),
        (
            "Note de cadrage - cartographie applicative.pdf",
            "sophie.garnier",
            "Note de cadrage - cartographie applicative",
            [
                "Objectif : alimenter le plan de continuité et le registre NIS2.",
                "Méthode : inventaire, entretiens par direction, validation de la criticité.",
            ],
        ),
    ),
    "Accessibilité numérique des sites et démarches": (
        (
            "Cahier des charges - audit RGAA.pdf",
            "lea.fabre",
            "Cahier des charges - audit RGAA",
            [
                "Périmètre : site de la commune et dix démarches en ligne.",
                "Référentiel : RGAA 4.1.2, échantillon de pages représentatif.",
                "Livrables : rapport d'audit, grille, déclaration d'accessibilité.",
            ],
        ),
        (
            "Schéma pluriannuel d'accessibilité - projet.pdf",
            "lea.fabre",
            "Schéma pluriannuel d'accessibilité numérique",
            [
                "Durée : trois ans, plan d'action annuel.",
                "Priorité : formulaires et démarches à paiement.",
                "Formation des contributeurs du site.",
            ],
        ),
        (
            "Déclaration d'accessibilité - brouillon.pdf",
            "lea.fabre",
            "Déclaration d'accessibilité - brouillon",
            [
                "État de conformité : partiellement conforme (38 % avant corrections).",
                "Contenus non accessibles : paiement en ligne, documents PDF anciens.",
            ],
        ),
    ),
}


def load_dataset(session: Session, tenant: Tenant, domain: str) -> None:
    """Jeu d'exemple « Commune enrichie » d'un essai (app/organisation/sample_data.py)."""
    from demo.seed import seed_commune

    seed_commune(session, tenant, domain)
    enrich(session, tenant, domain)


def enrich(session: Session, tenant: Tenant, domain: str) -> None:
    """Ajoute au numérique de la commune les projets de l'enrichissement, une fois."""
    from app.budget.budget import recompute
    from app.planning.schedule import sync_project
    from demo.seed_autonomy import _refresh_baseline

    t = tenant.id
    if session.scalar(select(Project).where(Project.tenant_id == t, Project.name == PROGRAMME)):
        return
    today = date.today()
    now = datetime.now(UTC)
    people = {
        login: session.scalar(select(User).where(User.email == f"{login}@{domain}"))
        for login in LOGINS
    }
    projects = {p.name: p for p in session.scalars(select(Project).where(Project.tenant_id == t))}
    anchor = projects["Messagerie et agendas"]
    portfolio = session.get(Portfolio, anchor.portfolio_id)
    types = {
        x.name: x for x in session.scalars(select(ProjectType).where(ProjectType.tenant_id == t))
    }
    teams = {x.name: x for x in session.scalars(select(Team).where(Team.tenant_id == t))}
    theme = session.scalar(select(Theme).where(Theme.tenant_id == t, Theme.name == "Numérique"))
    companies = {}
    for name, kind in SUPPLIERS.items():
        companies[name] = Company(tenant_id=t, kind=kind, name=name)
    session.add_all(companies.values())
    session.flush()
    rank = (session.scalar(select(func.max(Project.rank)).where(Project.tenant_id == t)) or 0) + 1
    sponsor = people.get(SPONSOR)

    programme = Project(
        tenant_id=t,
        portfolio_id=portfolio.id,
        type_id=types["Organisation"].id,
        kind=ProjectKind.program,
        method=Method.waterfall,
        rank=rank,
        name=PROGRAMME,
        icon="leaf",
        objective=_describe(PROGRAMME, PROGRAMME_OBJECTIVE),
        manager=_name(people, "aurelie.martin"),
        weather=Weather.calm,
        progress=0,
        budget_planned=0,
        budget_committed=0,
        start_date=_month(today, -5),
        end_date=_month(today, 12, 28),
        sponsor_id=sponsor.id if sponsor else None,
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
            weather=Weather.calm,
            comment="Le schéma prend un mois de retard sur la mesure de l'empreinte ; le "
            "reconditionnement des postes avance comme prévu.",
            author=_name(people, "aurelie.martin"),
        )
    )
    _grant(session, t, people, "aurelie.martin", programme)

    created: dict[str, Project] = {PROGRAMME: programme}
    rows = [(item, programme) for item in GREEN] + [(item, None) for item in ITEMS]
    for item, parent in rows:
        if parent is None:
            rank += 1
        project = Project(
            tenant_id=t,
            portfolio_id=portfolio.id,
            parent_id=parent.id if parent else None,
            type_id=types[item.type_name].id,
            kind=ProjectKind.subproject if parent else ProjectKind.project,
            method=item.method,
            rank=None if parent else rank,
            name=item.name,
            icon=item.icon,
            objective=_describe(item.name, item.objective),
            manager=_name(people, item.manager),
            weather=item.weather,
            progress=item.progress,
            budget_planned=0,
            budget_committed=0,
            budget_spent=0,
            start_date=_month(today, item.start),
            end_date=_month(today, item.end, 28),
            sponsor_id=sponsor.id if sponsor else None,
            visibility=Visibility.open if parent else item.visibility,
        )
        if theme:
            project.themes = [ProjectTheme(theme_id=theme.id, is_primary=True)]
        session.add(project)
        session.flush()
        created[item.name] = project
        _plan(session, project, item, people, today)
        _load(project, item, teams)
        sync_project(project)
        _weather(session, project, item, people, now)
        _risks(session, project, item, people)
        _budget(session, project, item, people, companies, today)
        recompute(session, project)
        _benefits(session, project, item, today)
        _grant(session, t, people, item.manager, project)
        if item.team and item.team in teams:
            session.add(
                RoleAssignment(
                    tenant_id=t,
                    team_id=teams[item.team].id,
                    scope=Scope.project,
                    scope_id=project.id,
                    role=Role.contributor,
                )
            )
    session.flush()
    projects.update(created)
    for before, after, note in DEPENDENCIES:
        if before in projects and after in projects:
            session.add(
                ProjectDependency(
                    tenant_id=t,
                    predecessor_id=projects[before].id,
                    successor_id=projects[after].id,
                    note=note,
                    created_by=_name(people, DIRECTOR),
                )
            )
    _requests(session, tenant, people, portfolio, types, teams, theme)
    _arbitration(session, t, people, created, today)
    _exchanges(session, t, people, created, now)
    _documents(session, t, people, created, now)
    session.flush()
    # Le plan de référence initial compte les nouveaux projets : l'Arbitrage ne les lit pas
    # comme un glissement
    _refresh_baseline(session, t, today)
    session.flush()


def _describe(name: str, objective: str) -> str:
    """Description du projet : l'objectif, puis contexte, enjeux, périmètre et indicateurs."""
    return f"Objectif : {objective}\n{DESCRIPTIONS[name]}"


def _exchanges(session: Session, tenant_id, people: dict, created: dict, now: datetime) -> None:
    """Échanges sur la fiche de chaque projet ajouté."""
    for name, messages in EXCHANGES.items():
        project = created[name]
        for login, body, hours in messages:
            user = people.get(login)
            session.add(
                Comment(
                    tenant_id=tenant_id,
                    project_id=project.id,
                    target_type="project",
                    target_id=project.id,
                    user_id=user.id if user else None,
                    author=_name(people, login),
                    body=body,
                    mentions=[],
                    created_at=now - timedelta(hours=hours),
                )
            )


def _documents(session: Session, tenant_id, people: dict, created: dict, now: datetime) -> None:
    """Pièces jointes des projets ajoutés : des PDF d'une page fabriqués ici, rangés dans le
    stockage de l'organisation comme ceux de la démonstration (`seed.seed_documents`)."""
    import hashlib
    from pathlib import Path

    from app.core.config import get_settings
    from demo.files import pdf

    root = Path(get_settings().storage_dir)
    n = 0
    for name, documents in DOCUMENTS.items():
        project = created[name]
        for filename, login, title, lines in documents:
            data = pdf(title, [f"Commune - {name}", "", *lines])
            key = f"attachments/{tenant_id}/enrichi-{n}.pdf"
            path = root / key
            path.parent.mkdir(parents=True, exist_ok=True)
            path.write_bytes(data)
            user = people.get(login)
            session.add(
                Attachment(
                    tenant_id=tenant_id,
                    project_id=project.id,
                    target_type="project",
                    target_id=project.id,
                    filename=filename,
                    content_type="application/pdf",
                    size=len(data),
                    sha256=hashlib.sha256(data).hexdigest(),
                    storage_key=key,
                    user_id=user.id if user else None,
                    author=_name(people, login),
                    created_at=now - timedelta(days=2 + n),
                )
            )
            n += 1


def _name(people: dict, login: str) -> str:
    user = people.get(login)
    return user.name if user else login


def _grant(session: Session, tenant_id, people: dict, login: str, project: Project) -> None:
    user = people.get(login)
    if user is None:
        return
    session.add(
        RoleAssignment(
            tenant_id=tenant_id,
            user_id=user.id,
            scope=Scope.project,
            scope_id=project.id,
            role=Role.manager,
        )
    )


def _plan(session: Session, project: Project, item: Item, people: dict, today: date) -> None:
    """Planning du gabarit de la démonstration, aux noms du projet, puis ses jalons propres.
    Les noms de tâches ne passent par le gabarit que le temps de le construire."""
    from demo import seed

    added = item.name not in seed.TASKS_OF_PROJECT
    seed.TASKS_OF_PROJECT.setdefault(item.name, item.tasks)
    try:
        seed._plan(project, item.type_name, item.final, MilestoneKind.internal, project.end_date)
    finally:
        if added:
            seed.TASKS_OF_PROJECT.pop(item.name, None)
    manager = people.get(item.manager)
    span = max(1, (project.end_date - project.start_date).days)
    phases = sorted(
        (x for x in project.tasks if x.kind == TaskKind.phase), key=lambda x: x.sort_order
    )
    for task in project.tasks:
        if task.kind == TaskKind.task:
            # Pas de sous-traitance par défaut : le prestataire n'intervient que par ses commandes
            task.vendor = False
            if manager is not None:
                task.assignee_id = manager.id
    top = max((x.sort_order for x in project.tasks), default=0)
    for i, (name, months) in enumerate(item.milestones, start=1):
        when = _month(today, months, 15)
        when = min(max(when, project.start_date), project.end_date)
        share = (when - project.start_date).days / span
        phase = phases[0 if share < 0.3 else 1 if share < 0.8 else 2] if phases else None
        project.tasks.append(
            seed._milestone(project, name, when, done=when <= today, parent=phase, order=top + i)
        )
    session.flush()


def _load(project: Project, item: Item, teams: dict) -> None:
    """Charge interne confiée à l'équipe, répartie sur les tâches selon leur durée."""
    team = teams.get(item.team) if item.team else None
    if team is None or not item.days:
        return
    tasks = [x for x in project.tasks if x.kind == TaskKind.task]
    spans = [max(1, (x.end_date - x.start_date).days + 1) for x in tasks]
    for task, span in zip(tasks, spans, strict=True):
        task.team_id = team.id
        task.effort = max(1, round(item.days * span / sum(spans)))


def _weather(session: Session, project: Project, item: Item, people: dict, now: datetime) -> None:
    author = _name(people, item.manager)
    if item.previous is not None:
        session.add(
            WeatherReport(
                tenant_id=project.tenant_id,
                project_id=project.id,
                weather=item.previous,
                comment="Point d'avancement précédent",
                author=author,
                created_at=now - timedelta(days=14),
            )
        )
    session.add(
        WeatherReport(
            tenant_id=project.tenant_id,
            project_id=project.id,
            weather=item.weather,
            comment=item.note,
            author=author,
        )
    )


def _risks(session: Session, project: Project, item: Item, people: dict) -> None:
    owner = people.get(item.manager)
    span = max(1, (project.end_date - project.start_date).days)
    soonest = date.today() + timedelta(days=21)
    for i, (label, action, category, probability, impact, residual) in enumerate(item.risks):
        severity = RiskSeverity(severity_of(criticality(probability, impact)))
        due = project.start_date + timedelta(days=round(span * (0.4 + 0.1 * i)))
        session.add(
            Risk(
                tenant_id=project.tenant_id,
                project_id=project.id,
                label=label,
                action=action,
                severity=severity,
                probability=probability,
                impact=impact,
                residual_probability=residual[0],
                residual_impact=residual[1],
                category=RiskCategory(category),
                strategy=RiskStrategy.reduce,
                state=RiskState.treating if severity == RiskSeverity.high else RiskState.identified,
                owner_id=owner.id if owner else None,
                due_date=max(due, soonest + timedelta(days=7 * i)),
            )
        )


def _budget(
    session: Session, project: Project, item: Item, people: dict, companies: dict, today: date
) -> None:
    author = _name(people, DIRECTOR)
    lines = []
    for section, offset, label, amount in item.lines:
        line = BudgetLine(
            tenant_id=project.tenant_id,
            project_id=project.id,
            section=section,
            fiscal_year=today.year + offset,
            label=label,
            amount=amount,
            created_by=author,
        )
        session.add(line)
        lines.append(line)
    session.flush()
    for index, number, label, amount, days_ago, supplier in item.orders:
        session.add(
            PurchaseOrder(
                tenant_id=project.tenant_id,
                project_id=project.id,
                budget_line_id=lines[index].id if index is not None else None,
                company_id=companies[supplier].id,
                number=f"BC-{today.year}-{number}",
                label=label,
                amount=amount,
                ordered_on=max(project.start_date, today - timedelta(days=days_ago)),
                created_by=project.manager,
            )
        )
    session.flush()


def _benefits(session: Session, project: Project, item: Item, today: date) -> None:
    for i, (label, indicator, unit, base, target, months, nature) in enumerate(item.benefits):
        session.add(
            Benefit(
                tenant_id=project.tenant_id,
                project_id=project.id,
                label=label,
                indicator=indicator,
                unit=unit,
                baseline=base,
                target=target,
                target_date=_month(today, months, 28),
                nature=nature,
                sort_order=i,
            )
        )


def _requests(
    session: Session,
    tenant: Tenant,
    people: dict,
    portfolio: Portfolio,
    types: dict,
    teams: dict,
    theme: Theme | None,
) -> None:
    """Une demande en cours par sujet, à la suite de celles de la démonstration."""
    t = tenant.id
    criteria = list(
        session.scalars(
            select(RequestCriterion)
            .where(RequestCriterion.tenant_id == t)
            .order_by(RequestCriterion.sort_order)
        )
    )
    number = session.scalar(select(func.max(Request.number)).where(Request.tenant_id == t)) or 0
    instructor = _name(people, DIRECTOR)
    kinds = {
        "nadia.haddad": "Organisation",
        "aurelie.martin": "Infrastructure",
        "julie.bernard": "Application",
        "sophie.garnier": "Application",
        "lea.fabre": "Application",
    }
    for i, row in enumerate(REQUESTS):
        login, title, need, benefits, urgency, state, notes, estimate = row
        number += 1
        user = people.get(login)
        requester = _name(people, login)
        budget, team, per_month, months = estimate
        start = datetime.now(UTC) - timedelta(days=40 - 6 * i)
        desired = date.today() + timedelta(days=120 if urgency == Urgency.critical else 240)
        request = Request(
            tenant_id=t,
            number=number,
            title=title,
            need=need,
            benefits=benefits,
            requester_id=user.id if user else None,
            requester_name=requester,
            org_unit_id=portfolio.org_unit_id,
            portfolio_id=portfolio.id,
            type_id=types[kinds[login]].id,
            theme_id=theme.id if theme else None,
            urgency=urgency,
            status=state,
            estimate_budget=budget * 1000,
            estimate_team_id=teams[team].id if team and team in teams else None,
            estimate_days_per_month=per_month or None,
            estimate_months=months,
            desired_date=date(desired.year, desired.month, 1),
            created_at=start,
        )
        request.scores = [
            RequestScore(criterion_id=c.id, value=v) for c, v in zip(criteria, notes, strict=False)
        ]
        events = [RequestEvent(author=requester, status=RequestStatus.submitted)]
        events.append(RequestEvent(author=instructor, status=RequestStatus.review))
        if state == RequestStatus.arbitration:
            events.append(
                RequestEvent(
                    author=instructor,
                    status=state,
                    comment="Estimation faite : à arbitrer au prochain comité du numérique.",
                )
            )
        for k, event in enumerate(events):
            event.created_at = start + timedelta(days=5 * k, hours=k)
        request.events = events
        request.updated_at = events[-1].created_at
        session.add(request)
    session.flush()


def _arbitration(session: Session, tenant_id, people: dict, created: dict, today: date) -> None:
    name, question, options, recommended, rationale = ARBITRATION
    requester, recipient = people.get("julie.bernard"), people.get(DIRECTOR)
    if requester is None or recipient is None or name not in created:
        return
    session.add(
        ArbitrationRequest(
            tenant_id=tenant_id,
            project_id=created[name].id,
            requester_id=requester.id,
            requester_name=requester.name,
            recipient_id=recipient.id,
            recipient_name=recipient.name,
            question=question,
            options=options,
            recommended=recommended,
            rationale=rationale,
            due_date=today + timedelta(days=12),
            status=ArbitrationStatus.pending,
        )
    )
