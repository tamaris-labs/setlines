"""Programme « Autonomie numérique » de l'ETI de démonstration (#389), et son anglais.

Même programme que dans la commune (`demo.seed_autonomy`), transposé à Orvane Ingénierie : 580
comptes, 540 postes dont 150 stations de calcul et de dessin, des extranets ouverts aux clients,
des machines virtuelles chez Azure. Huit projets dans « Transformation interne », 820 k€
d'investissement, 148 k€ d'économie par an à terme (étude
`docs/etudes/programme-sortie-microsoft.md`).

Tout est fictif, sauf les produits cités, qui existent. La charge interne (1 230 jours, § 3 de
l'étude) est confiée à une équipe « Systèmes d'information » : les équipes qui travaillent pour les
clients gardent leur capacité.

Chaque texte est écrit avec son anglais (`_`) : la démonstration anglaise le traduit comme le
reste (`seed_company_en.EN`).
"""

from __future__ import annotations

from datetime import UTC, date, datetime, timedelta

from sqlalchemy import select
from sqlalchemy.orm import Session

from app.models import (
    ActivityLog,
    Benefit,
    BudgetLine,
    BudgetSection,
    Company,
    CompanyKind,
    DailyRate,
    Invoice,
    LoadProfile,
    Method,
    MilestoneKind,
    PlanTier,
    Portfolio,
    Project,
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
    Task,
    TaskKind,
    Team,
    TeamMember,
    Theme,
    User,
    Weather,
    WeatherReport,
)
from app.risks.risk_matrix import criticality, severity_of

#: Anglais de chaque texte du programme, repris par `seed_company_en.EN`
EN: dict[str, str] = {}


def _(fr: str, en: str) -> str:
    EN[fr] = en
    return fr


PROGRAMME = _("Autonomie numérique", "Digital autonomy")
DIRECTOR = "Olivier Marchand"
LEAD = "Julien Faure"
SPONSOR = "Nathalie Perrin"
SUPPLIER = _("Sextant Intégration", "Sextant Integration")
OBJECTIVE = _(
    "Sortir en quatre ans des produits et du cloud Microsoft, pour répondre aux clauses de "
    "souveraineté des clients de l'énergie et réduire un risque de concentration : identités, "
    "messagerie, fichiers, visioconférence, bureautique, extranets, hébergement et postes. "
    "1 114 k€ sur quatre ans, dont 820 k€ d'investissement ; 148 k€ d'économie par an à terme.",
    "Leave Microsoft products and cloud within four years, to meet the sovereignty clauses of "
    "energy clients and reduce a concentration risk: identities, email, files, video "
    "conferencing, office suite, extranets, hosting and workstations. €1,114k over four years, "
    "of which €820k is investment; €148k saved per year once complete.",
)
NOTE_OLD = _(
    "Programme lancé : identités, messagerie et visioconférence avancent comme prévu.",
    "Programme under way: identities, email and video conferencing are on track.",
)
#: Historique du programme : (jours écoulés, action, résumé)
HISTORY = (
    (
        320,
        "create",
        _(
            "Programme créé après la décision du comité de direction",
            "Programme created after the executive committee's decision",
        ),
    ),
    (
        25,
        "update",
        _(
            "Connexion unique en service sur les applications principales",
            "Single sign-on live on the main applications",
        ),
    ),
    (
        4,
        "weather",
        _(
            "Météo : Calme → Houle (bureautique en grosse mer, décision attendue sur les licences)",
            "Weather: Calm → Swell (office suite in rough seas, decision awaited on licences)",
        ),
    ),
)
NOTE = _(
    "La bureautique est en grosse mer : les échanges de documents avec les clients posent "
    "problème. Trois projets sont en houle, une décision sur les licences Office est attendue.",
    "The office suite is in rough seas: exchanging documents with clients is a problem. Three "
    "projects are in swell, and a decision on Office licences is awaited.",
)

#: L'équipe qui porte la charge interne du programme, sa capacité mensuelle brute (j/h), son taux
#: journalier, et les jours de chaque projet, dans l'ordre de `SUBS` (étude, § 3 : 1 230 jours)
TEAM = _("Systèmes d'information", "Information systems")
TEAM_CAPACITY, TEAM_RATE = 90, 560
DAYS = (110, 190, 40, 100, 130, 180, 230, 250)

CAPEX, OPEX = BudgetSection.investment, BudgetSection.operating
TECH, ORGA, BUDGET, LEGAL = (
    RiskCategory.technical,
    RiskCategory.organisation,
    RiskCategory.budget,
    RiskCategory.legal,
)
SUPPORT_CALLS = _("Appels au support par mois", "Support calls per month")
SWITCH_OFFICE = _("Support de LibreOffice et d'Euro-Office", "LibreOffice and Euro-Office support")

#: Un projet : nom, icône, méthode, météo, début, fin (jours), responsable, état, objectif,
#: tâches (nom, début, fin, avancement), jalons (nom, jour), météo d'avant (texte, météo, jours)
#: ou None, météo du jour (texte, jours), risques (libellé, action, catégorie, probabilité,
#: impact, résiduel), lignes (section, année, libellé, k€), commande (libellé, k€, facturé k€) ou
#: None, bénéfices (libellé, indicateur, unité, départ, cible, échéance en jours, nature)
SUBS = [
    dict(
        name=_("Connexion unique et annuaire", "Single sign-on and directory"),
        icon="id-badge-2",
        method=Method.kanban,
        weather=Weather.swell,
        span=(-244, 103),
        manager=DIRECTOR,
        objective=_(
            "Un seul compte par personne, une double authentification et un annuaire qui ne "
            "dépend plus de Microsoft, avec Keycloak : le socle des autres projets du programme.",
            "One account per person, two-factor authentication and a directory that no longer "
            "depends on Microsoft, with Keycloak: the foundation of the programme's other "
            "projects.",
        ),
        tasks=[
            (
                _(
                    "Fusion des annuaires des deux filiales",
                    "Merging the two subsidiaries' directories",
                ),
                -244,
                -30,
                85,
            ),
            (_("Mise en service de Keycloak", "Keycloak go-live"), -150, -60, 100),
            (_("Raccordement des 18 applications", "Connecting the 18 applications"), -60, 45, 45),
            (
                _("Clés de sécurité des comptes sensibles", "Security keys for sensitive accounts"),
                30,
                103,
                0,
            ),
        ],
        milestones=[
            (
                _("Annuaires des deux filiales fusionnés", "Both subsidiaries' directories merged"),
                -46,
            ),
            (_("18 applications raccordées", "18 applications connected"), 33),
            (_("Clés de sécurité pour 60 comptes", "Security keys for 60 accounts"), 103),
        ],
        old=(
            _(
                "Fusion des annuaires plus longue que prévu : des comptes en double dans la "
                "filiale Industrie.",
                "Merging the directories is taking longer than planned: duplicate accounts in "
                "the Industry subsidiary.",
            ),
            Weather.swell,
            24,
        ),
        note=(
            _(
                "Cinq semaines de retard sur la fusion des annuaires ; trois éditeurs facturent "
                "la connexion unique en option.",
                "Five weeks late on merging the directories; three vendors charge extra for "
                "single sign-on.",
            ),
            4,
        ),
        risks=[
            (
                _(
                    "Comptes en double entre les deux filiales",
                    "Duplicate accounts across the two subsidiaries",
                ),
                _(
                    "Rapprochement des comptes avec les ressources humaines avant la bascule",
                    "Reconcile accounts with human resources before the switch",
                ),
                TECH,
                3,
                3,
                (2, 2),
            ),
            (
                _(
                    "Connexion unique facturée en option par trois éditeurs",
                    "Single sign-on charged as an option by three vendors",
                ),
                _(
                    "Négocier au renouvellement ; garder un mot de passe séparé sinon",
                    "Negotiate at renewal; otherwise keep a separate password",
                ),
                BUDGET,
                3,
                2,
                (2, 2),
            ),
        ],
        lines=[
            (CAPEX, 0, _("Intégration de Keycloak", "Keycloak integration"), 40),
            (CAPEX, 1, _("Clés de sécurité", "Security keys"), 15),
            (OPEX, 0, _("Support de Keycloak", "Keycloak support"), 6),
            (OPEX, 1, _("Support de Keycloak", "Keycloak support"), 12),
        ],
        order=(
            _(
                "Intégration de Keycloak et fusion des annuaires",
                "Keycloak integration and directory merge",
            ),
            40,
            30,
        ),
        benefits=[
            (
                _(
                    "Moins d'appels au support pour un mot de passe oublié",
                    "Fewer support calls for a forgotten password",
                ),
                SUPPORT_CALLS,
                _("appels/mois", "calls/month"),
                55,
                18,
                120,
                "quality",
            ),
            (
                _(
                    "Tous les comptes protégés par une double authentification",
                    "Every account protected by two-factor authentication",
                ),
                _("Comptes protégés", "Protected accounts"),
                "%",
                40,
                100,
                103,
                "risk",
            ),
        ],
    ),
    dict(
        name=_("Messagerie et agendas", "Email and calendars"),
        icon="mail",
        method=Method.waterfall,
        weather=Weather.calm,
        span=(-167, 136),
        manager=LEAD,
        objective=_(
            "Remplacer la messagerie et les agendas Microsoft par Open-Xchange, hébergé en "
            "Europe, pour les 580 comptes, sans interruption de service.",
            "Replace Microsoft email and calendars with Open-Xchange, hosted in Europe, for all "
            "580 accounts, with no service interruption.",
        ),
        tasks=[
            (_("Choix de la solution", "Choosing the solution"), -167, -120, 100),
            (_("Pilote de 50 personnes", "Pilot with 50 people"), -115, -60, 100),
            (_("Bascule du siège", "Head office switch"), -55, -29, 100),
            (_("Bascule des agences", "Branch offices switch"), -20, 61, 30),
            (_("Bascule de la filiale Industrie", "Industry subsidiary switch"), 62, 104, 0),
            (_("Bilan de la messagerie", "Email review"), 105, 136, 0),
        ],
        milestones=[
            (_("Siège basculé sur Open-Xchange", "Head office switched to Open-Xchange"), -29),
            (_("Agences basculées", "Branch offices switched"), 61),
            (_("Filiale Industrie basculée", "Industry subsidiary switched"), 104),
        ],
        old=(
            _(
                "Pilote concluant : 50 personnes sur Open-Xchange sans incident.",
                "Successful pilot: 50 people on Open-Xchange without incident.",
            ),
            Weather.calm,
            30,
        ),
        note=(
            _(
                "Le siège a basculé sans incident ; les agences suivent dans deux mois.",
                "Head office switched without incident; branch offices follow in two months.",
            ),
            3,
        ),
        risks=[
            (
                _(
                    "Agendas partagés et délégations mal repris",
                    "Shared calendars and delegations poorly migrated",
                ),
                _(
                    "Recette des délégations avec les assistantes avant chaque bascule",
                    "Test delegations with the assistants before each switch",
                ),
                TECH,
                2,
                3,
                (1, 2),
            ),
        ],
        lines=[
            (
                CAPEX,
                0,
                _("Migration des boîtes et des agendas", "Mailbox and calendar migration"),
                95,
            ),
            (
                CAPEX,
                1,
                _("Bascule des agences et de la filiale", "Branch and subsidiary switch"),
                40,
            ),
            (OPEX, 0, _("Abonnements Open-Xchange", "Open-Xchange subscriptions"), 35),
            (OPEX, 1, _("Abonnements Open-Xchange", "Open-Xchange subscriptions"), 70),
        ],
        order=(_("Migration vers Open-Xchange", "Migration to Open-Xchange"), 95, 60),
        benefits=[
            (
                _("Les boîtes sont hébergées en Europe", "Mailboxes are hosted in Europe"),
                _("Boîtes hébergées en Europe", "Mailboxes hosted in Europe"),
                _("boîtes", "mailboxes"),
                0,
                580,
                136,
                "risk",
            ),
            (
                _("Une messagerie moins chère par boîte", "Cheaper email per mailbox"),
                _("Coût par boîte et par an", "Cost per mailbox per year"),
                _("€/an", "€/year"),
                190,
                120,
                200,
                "financial",
            ),
        ],
    ),
    dict(
        name=_("Visioconférence et téléphonie", "Video conferencing and telephony"),
        icon="headset",
        method=Method.kanban,
        weather=Weather.calm,
        span=(-228, 15),
        manager=DIRECTOR,
        objective=_(
            "Tenir les réunions à distance sur Tixeo, outil français, et reprendre les numéros "
            "de téléphone chez un opérateur français.",
            "Hold remote meetings on Tixeo, a French tool, and move phone numbers to a French "
            "carrier.",
        ),
        tasks=[
            (_("Choix de Tixeo", "Choosing Tixeo"), -228, -180, 100),
            (_("Ouverture de Tixeo à tous", "Opening Tixeo to everyone"), -175, -167, 100),
            (_("Équipement de 14 salles", "Equipping 14 rooms"), -160, -46, 100),
            (_("Reprise des numéros de téléphone", "Porting the phone numbers"), -40, 15, 70),
        ],
        milestones=[
            (_("Tixeo ouvert à tous", "Tixeo open to everyone"), -167),
            (_("14 salles équipées", "14 rooms equipped"), -46),
            (
                _(
                    "Numéros repris chez un opérateur français",
                    "Numbers ported to a French carrier",
                ),
                15,
            ),
        ],
        old=(
            _("Les 14 salles sont équipées dans les délais.", "All 14 rooms equipped on time."),
            Weather.calm,
            28,
        ),
        note=(
            _(
                "Reste la reprise des numéros de deux agences.",
                "Only the phone numbers of two branch offices remain to be ported.",
            ),
            2,
        ),
        risks=[
            (
                _(
                    "Invités externes habitués à un autre outil",
                    "External guests used to another tool",
                ),
                _(
                    "Lien d'invitation ouvert dans le navigateur, sans installation",
                    "Invitation link opens in the browser, nothing to install",
                ),
                ORGA,
                2,
                2,
                (1, 2),
            ),
        ],
        lines=[
            (CAPEX, 0, _("Équipement de 14 salles", "Equipping 14 rooms"), 28),
            (CAPEX, 0, _("Reprise des numéros de téléphone", "Porting the phone numbers"), 7),
            (OPEX, 0, _("Téléphonie et visioconférence", "Telephony and video conferencing"), 9),
            (OPEX, 1, _("Téléphonie et visioconférence", "Telephony and video conferencing"), 17),
        ],
        order=(
            _(
                "Écrans, caméras et micros de 14 salles",
                "Screens, cameras and microphones for 14 rooms",
            ),
            28,
            28,
        ),
        benefits=[
            (
                _(
                    "Les réunions internes se tiennent sur Tixeo",
                    "Internal meetings are held on Tixeo",
                ),
                _("Part des réunions internes sur Tixeo", "Share of internal meetings on Tixeo"),
                "%",
                0,
                90,
                30,
                "functional",
            ),
            (
                _(
                    "Téléphonie et visioconférence moins chères",
                    "Cheaper telephony and video conferencing",
                ),
                _(
                    "Coût annuel de la téléphonie et de la visioconférence",
                    "Yearly cost of telephony and video conferencing",
                ),
                _("k€/an", "k€/year"),
                32,
                22,
                60,
                "financial",
            ),
        ],
    ),
    dict(
        name=_("Fichiers partagés et messagerie instantanée", "Shared files and instant messaging"),
        icon="message",
        method=Method.waterfall,
        weather=Weather.calm,
        span=(-45, 319),
        manager=LEAD,
        objective=_(
            "Remplacer les dossiers partagés, l'espace personnel en ligne et les conversations "
            "d'équipe par Nextcloud, avec l'édition à plusieurs dans le navigateur.",
            "Replace shared folders, personal online storage and team chats with Nextcloud, with "
            "co-editing in the browser.",
        ),
        tasks=[
            (_("Règles de classement des affaires", "Filing rules for client work"), -45, 33, 55),
            (_("Pilote d'une unité", "Pilot in one business unit"), 34, 103, 0),
            (_("Reprise de 6 To de dossiers", "Migrating 6 TB of folders"), 104, 227, 0),
            (_("Fermeture des anciens partages", "Closing the old shares"), 228, 319, 0),
        ],
        milestones=[
            (_("Règles de classement validées", "Filing rules approved"), 33),
            (_("Pilote d'une unité concluant", "Successful pilot in one business unit"), 103),
            (_("6 To de dossiers repris", "6 TB of folders migrated"), 227),
        ],
        old=(
            _(
                "Ateliers de classement lancés avec les deux filiales.",
                "Filing workshops started with both subsidiaries.",
            ),
            Weather.calm,
            21,
        ),
        note=(
            _(
                "Règles de classement des affaires presque validées ; le pilote suit.",
                "Filing rules for client work almost approved; the pilot follows.",
            ),
            5,
        ),
        risks=[
            (
                _(
                    "Droits d'accès recopiés avec leurs erreurs",
                    "Access rights copied along with their mistakes",
                ),
                _(
                    "Revue des droits par chaque responsable d'affaire avant la reprise",
                    "Rights reviewed by each account manager before migration",
                ),
                ORGA,
                2,
                3,
                (1, 3),
            ),
        ],
        lines=[
            (CAPEX, 0, _("Mise en service de Nextcloud", "Nextcloud go-live"), 20),
            (CAPEX, 1, _("Reprise des dossiers et formation", "Folder migration and training"), 40),
        ],
        order=(_("Mise en service de Nextcloud", "Nextcloud go-live"), 20, 5),
        benefits=[
            (
                _(
                    "Les fichiers des affaires sont hébergés en Europe",
                    "Client work files are hosted in Europe",
                ),
                _("Volume hébergé en Europe", "Volume hosted in Europe"),
                _("To", "TB"),
                0,
                6,
                319,
                "risk",
            ),
        ],
    ),
    dict(
        name=_("Suite bureautique", "Office suite"),
        icon="file-text",
        method=Method.waterfall,
        weather=Weather.rough,
        span=(-75, 502),
        manager=LEAD,
        objective=_(
            "Passer à LibreOffice sur les postes et à Euro-Office pour l'édition en ligne, avec "
            "les formats ouverts par défaut ; Office reste là où les clients l'imposent.",
            "Move to LibreOffice on workstations and Euro-Office for online editing, with open "
            "formats by default; Office stays where clients require it.",
        ),
        tasks=[
            (
                _("Inventaire des gabarits et des macros", "Inventory of templates and macros"),
                -75,
                -16,
                100,
            ),
            (_("Essai dans une unité", "Trial in one business unit"), -45, 20, 60),
            (_("Conversion des 1 400 gabarits", "Converting the 1,400 templates"), 21, 200, 0),
            (_("Déploiement au siège", "Head office roll-out"), 201, 290, 0),
            (_("Déploiement dans les bureaux d'études", "Design offices roll-out"), 291, 502, 0),
        ],
        milestones=[
            (
                _("Inventaire : 1 400 gabarits de rapports", "Inventory: 1,400 report templates"),
                -16,
            ),
            (
                _(
                    "Décision sur les licences Office gardées",
                    "Decision on the Office licences to keep",
                ),
                25,
            ),
            (_("Siège sous LibreOffice", "Head office on LibreOffice"), 290),
        ],
        old=(
            _(
                "Inventaire terminé : 1 400 gabarits de rapports, plus que prévu.",
                "Inventory complete: 1,400 report templates, more than expected.",
            ),
            Weather.swell,
            20,
        ),
        note=(
            _(
                "Pendant l'essai, 22 % des documents échangés avec les clients sont revenus "
                "déformés ; deux clients imposent leurs classeurs à macros.",
                "During the trial, 22% of the documents exchanged with clients came back with "
                "broken layout; two clients require their macro workbooks.",
            ),
            3,
        ),
        risks=[
            (
                _(
                    "Documents déformés dans les échanges avec les clients",
                    "Broken layout in documents exchanged with clients",
                ),
                _(
                    "Garder 90 licences Office sur les postes en relation avec les clients",
                    "Keep 90 Office licences on client-facing workstations",
                ),
                TECH,
                4,
                3,
                (2, 3),
            ),
            (
                _("Macros des bureaux d'études à réécrire", "Design office macros to rewrite"),
                _(
                    "Réécrire les macros critiques ; garder Excel sur les postes concernés",
                    "Rewrite the critical macros; keep Excel on the workstations concerned",
                ),
                TECH,
                3,
                3,
                (2, 2),
            ),
        ],
        lines=[
            (CAPEX, 0, _("Inventaire et essai", "Inventory and trial"), 15),
            (
                CAPEX,
                1,
                _("Conversion des gabarits et formation", "Template conversion and training"),
                100,
            ),
            (OPEX, 1, SWITCH_OFFICE, 9),
        ],
        order=(_("Inventaire des gabarits et essai", "Template inventory and trial"), 15, 10),
        benefits=[
            (
                _("Postes sans Microsoft Office", "Workstations without Microsoft Office"),
                _("Postes sans Office", "Workstations without Office"),
                _("postes", "workstations"),
                0,
                450,
                502,
                "financial",
            ),
            (
                _(
                    "Les documents sont produits en format ouvert",
                    "Documents are produced in an open format",
                ),
                _("Documents produits en format ouvert", "Documents produced in an open format"),
                "%",
                5,
                80,
                502,
                "quality",
            ),
        ],
    ),
    dict(
        name=_("Espaces SharePoint et extranets clients", "SharePoint sites and client extranets"),
        icon="books",
        method=Method.waterfall,
        weather=Weather.swell,
        span=(-75, 593),
        manager=LEAD,
        objective=_(
            "Recenser, trier, puis reprendre dans Nextcloud et XWiki, ou fermer, les espaces "
            "SharePoint du groupe et les extranets ouverts aux clients.",
            "List, sort, then migrate to Nextcloud and XWiki, or close, the group's SharePoint "
            "sites and the extranets open to clients.",
        ),
        tasks=[
            (
                _("Inventaire des espaces et des extranets", "Inventory of sites and extranets"),
                -75,
                -16,
                100,
            ),
            (_("Accord des clients", "Client approval"), -10, 136, 10),
            (_("Reprise des espaces internes", "Migrating internal sites"), 60, 400, 0),
            (_("Reprise des extranets clients", "Migrating client extranets"), 137, 500, 0),
            (_("Fermeture de SharePoint", "Closing SharePoint"), 501, 593, 0),
        ],
        milestones=[
            (
                _(
                    "Inventaire : 96 espaces, 11 extranets clients",
                    "Inventory: 96 sites, 11 client extranets",
                ),
                -16,
            ),
            (_("Accord des 11 clients", "Approval from all 11 clients"), 136),
            (_("SharePoint fermé", "SharePoint closed"), 593),
        ],
        old=(
            _(
                "Inventaire terminé : 96 espaces et 11 extranets clients.",
                "Inventory complete: 96 sites and 11 client extranets.",
            ),
            Weather.calm,
            18,
        ),
        note=(
            _(
                "Les extranets ont une valeur contractuelle : chaque client doit donner son "
                "accord, deux n'ont pas répondu.",
                "The extranets are contractual: each client must agree, and two have not answered.",
            ),
            4,
        ),
        risks=[
            (
                _("Refus d'un client de changer d'extranet", "A client refuses to change extranet"),
                _(
                    "Proposer l'ancien extranet en lecture jusqu'à la fin du contrat",
                    "Offer the old extranet read-only until the contract ends",
                ),
                LEGAL,
                3,
                3,
                (2, 2),
            ),
            (
                _(
                    "Durées de conservation des documents d'affaires",
                    "Retention periods for client work documents",
                ),
                _(
                    "Plan de conservation validé par la direction juridique",
                    "Retention plan approved by the legal department",
                ),
                LEGAL,
                2,
                3,
                (1, 3),
            ),
        ],
        lines=[
            (
                CAPEX,
                0,
                _("Inventaire et outillage de reprise", "Inventory and migration tooling"),
                25,
            ),
            (
                CAPEX,
                1,
                _("Reprise des espaces et des extranets", "Site and extranet migration"),
                95,
            ),
        ],
        order=(_("Inventaire des espaces SharePoint", "SharePoint site inventory"), 25, 15),
        benefits=[
            (
                _(
                    "Les extranets clients sont hébergés en Europe",
                    "Client extranets are hosted in Europe",
                ),
                _("Extranets repris", "Extranets migrated"),
                _("extranets", "extranets"),
                0,
                11,
                500,
                "risk",
            ),
            (
                _("Moins d'espaces à administrer", "Fewer sites to administer"),
                _("Espaces actifs", "Active sites"),
                _("espaces", "sites"),
                96,
                40,
                593,
                "quality",
            ),
        ],
    ),
    dict(
        name=_("Hébergement hors cloud Microsoft", "Hosting outside the Microsoft cloud"),
        icon="server",
        method=Method.waterfall,
        weather=Weather.swell,
        span=(-13, 768),
        manager=DIRECTOR,
        objective=_(
            "Sortir d'Azure les 31 machines virtuelles, les bases de données et les sauvegardes, "
            "vers une offre qualifiée d'OVHcloud et des bases PostgreSQL.",
            "Move the 31 virtual machines, databases and backups out of Azure, to a qualified "
            "OVHcloud offer and PostgreSQL databases.",
        ),
        tasks=[
            (_("Étude de sortie d'Azure", "Azure exit study"), -13, 75, 15),
            (
                _("Mise en service de la cible chez OVHcloud", "Target go-live at OVHcloud"),
                76,
                227,
                0,
            ),
            (
                _("Migration des 31 machines virtuelles", "Migrating the 31 virtual machines"),
                228,
                640,
                0,
            ),
            (
                _("Fin du contrat Azure et bilan", "End of the Azure contract and review"),
                641,
                768,
                0,
            ),
        ],
        milestones=[
            (_("Étude de sortie remise", "Exit study delivered"), 75),
            (_("Fin de l'engagement Azure", "End of the Azure commitment"), 502),
            (_("Dernière machine migrée", "Last machine migrated"), 640),
        ],
        old=(
            _("Lancement de l'étude de sortie d'Azure.", "Azure exit study started."),
            Weather.calm,
            12,
        ),
        note=(
            _(
                "L'engagement de volume chez Azure court encore seize mois : la sortie ne peut "
                "pas être avancée sans pénalité.",
                "The Azure volume commitment runs for another sixteen months: the exit cannot be "
                "brought forward without a penalty.",
            ),
            3,
        ),
        risks=[
            (
                _(
                    "Engagement de volume chez Azure pendant seize mois encore",
                    "Azure volume commitment for another sixteen months",
                ),
                _(
                    "Caler la migration sur la fin de l'engagement ; négocier une sortie anticipée",
                    "Align the migration with the end of the commitment; negotiate an early exit",
                ),
                BUDGET,
                3,
                3,
                (2, 2),
            ),
            (
                _(
                    "Bases de données à convertir vers PostgreSQL",
                    "Databases to convert to PostgreSQL",
                ),
                _(
                    "Essai de conversion sur deux applications avant la migration",
                    "Trial conversion on two applications before the migration",
                ),
                TECH,
                2,
                3,
                (1, 3),
            ),
        ],
        lines=[
            (CAPEX, 0, _("Étude de sortie d'Azure", "Azure exit study"), 20),
            (
                CAPEX,
                1,
                _(
                    "Cible OVHcloud et début de la migration",
                    "OVHcloud target and start of migration",
                ),
                95,
            ),
            (CAPEX, 2, _("Fin de la migration", "End of migration"), 40),
            (
                OPEX,
                1,
                _("Hébergement OVHcloud, double exploitation", "OVHcloud hosting, parallel run"),
                40,
            ),
            (OPEX, 2, _("Hébergement OVHcloud", "OVHcloud hosting"), 78),
        ],
        order=(_("Étude de sortie d'Azure", "Azure exit study"), 20, 0),
        benefits=[
            (
                _(
                    "Les machines virtuelles sont sorties d'Azure",
                    "Virtual machines are out of Azure",
                ),
                _("Machines migrées", "Machines migrated"),
                _("machines", "machines"),
                0,
                31,
                640,
                "risk",
            ),
            (
                _("Un hébergement moins cher", "Cheaper hosting"),
                _("Coût annuel de l'hébergement", "Yearly cost of hosting"),
                _("k€/an", "k€/year"),
                115,
                78,
                768,
                "financial",
            ),
        ],
    ),
    dict(
        name=_("Poste de travail Linux", "Linux workstation"),
        icon="device-desktop",
        method=Method.waterfall,
        weather=Weather.calm,
        span=(50, 1048),
        manager=DIRECTOR,
        status=ProjectStatus.draft,
        objective=_(
            "Passer les postes de bureau à Ubuntu là où les logiciels le permettent ; les 150 "
            "stations de calcul et de dessin restent sous Windows.",
            "Move office workstations to Ubuntu where the software allows; the 150 computing "
            "and drafting workstations stay on Windows.",
        ),
        tasks=[],
        milestones=[
            (
                _(
                    "Pilote de 60 développeurs et consultants",
                    "Pilot with 60 developers and consultants",
                ),
                227,
            ),
            (_("Décision de généraliser", "Decision to roll out"), 319),
            (_("390 postes sous Ubuntu", "390 workstations on Ubuntu"), 1048),
        ],
        old=None,
        note=(
            _(
                "En préparation : un pilote est prévu avec 60 développeurs et consultants.",
                "In preparation: a pilot is planned with 60 developers and consultants.",
            ),
            6,
        ),
        risks=[
            (
                _(
                    "Logiciels de calcul et de dessin disponibles seulement sous Windows",
                    "Computing and drafting software available on Windows only",
                ),
                _("Garder les 150 stations sous Windows", "Keep the 150 workstations on Windows"),
                TECH,
                3,
                2,
                (2, 2),
            ),
        ],
        lines=[
            (
                CAPEX,
                1,
                _("Pilote et poste de référence Ubuntu", "Pilot and Ubuntu reference workstation"),
                35,
            ),
            (CAPEX, 2, _("Déploiement des postes Ubuntu", "Ubuntu workstation roll-out"), 110),
            (OPEX, 2, _("Support des postes Ubuntu", "Ubuntu workstation support"), 18),
        ],
        order=None,
        benefits=[
            (
                _("Postes de travail sous Linux", "Workstations on Linux"),
                _("Postes sous Ubuntu", "Workstations on Ubuntu"),
                _("postes", "workstations"),
                0,
                390,
                1048,
                "functional",
            ),
            (
                _(
                    "Des postes gardés et des licences Windows qui ne sont plus payées",
                    "Workstations kept and Windows licences no longer paid",
                ),
                _(
                    "Renouvellement de postes et licences Windows",
                    "Workstation renewal and Windows licences",
                ),
                _("€/an", "€/year"),
                31_000,
                0,
                1048,
                "financial",
            ),
        ],
    ),
]

#: Gain par an des bénéfices financiers : (prévu, années). Leur somme est l'économie du programme,
#: 148 k€ par an ; le retour sur investissement se calcule projet par projet
GAINS = {
    "Une messagerie moins chère par boîte": (40_000.0, 8),
    "Téléphonie et visioconférence moins chères": (10_000.0, 8),
    "Postes sans Microsoft Office": (30_000.0, 8),
    "Un hébergement moins cher": (37_000.0, 10),
    "Des postes gardés et des licences Windows qui ne sont plus payées": (31_000.0, 8),
}

#: Bénéfices du programme : libellé, indicateur, unité, départ, cible, échéance (jours), nature.
#: Le premier est un indicateur, pas un gain : un programme n'a pas de budget propre
PROGRAMME_BENEFITS = [
    (
        _(
            "Un coût annuel des outils numériques réduit de 38 %",
            "Yearly cost of digital tools cut by 38%",
        ),
        _(
            "Coût annuel des licences, des abonnements et de l'hébergement, base 100 en 2026",
            "Yearly cost of licences, subscriptions and hosting, 2026 = 100",
        ),
        "%",
        100,
        62,
        1300,
        "quality",
    ),
    (
        _(
            "Les clauses de souveraineté des clients sont tenues",
            "Client sovereignty clauses are met",
        ),
        _(
            "Données d'affaires hébergées en Europe par un éditeur européen ou libre",
            "Client work data hosted in Europe by a European or open-source vendor",
        ),
        "%",
        15,
        100,
        1048,
        "risk",
    ),
]


def _load(session: Session, project: Project, team: Team, days: int) -> None:
    """Charge interne du projet, confiée à l'équipe : répartie sur ses tâches selon leur durée ;
    sans tâche (projet en préparation), un profil de charge mensuel."""
    tasks = [x for x in project.tasks if x.kind == TaskKind.task]
    if tasks:
        spans = [max(1, (x.end_date - x.start_date).days + 1) for x in tasks]
        for item, span in zip(tasks, spans, strict=True):
            item.team_id = team.id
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


def seed_company_autonomy(session: Session, tenant_id, today: date, users: dict[str, User]) -> None:
    """Crée le programme et ses huit projets dans « Transformation interne », une fois."""
    from app.budget.budget import recompute
    from app.planning.schedule import sync_project

    t = tenant_id
    if session.scalar(select(Project).where(Project.tenant_id == t, Project.name == PROGRAMME)):
        return
    portfolio = session.scalar(
        select(Portfolio).where(
            Portfolio.tenant_id == t, Portfolio.name.like("Transformation interne%")
        )
    )
    kind = session.scalar(
        select(ProjectType).where(ProjectType.tenant_id == t, ProjectType.name == "Transformation")
    )
    if portfolio is None:
        return
    d = lambda n: today + timedelta(days=n)  # noqa: E731
    year = today.year
    ranks = select(Project.rank).where(Project.tenant_id == t, Project.rank.is_not(None))
    sponsor = users.get(SPONSOR)
    programme = Project(
        tenant_id=t,
        portfolio_id=portfolio.id,
        type_id=kind.id if kind else None,
        kind=ProjectKind.program,
        method=Method.waterfall,
        rank=max(session.scalars(ranks), default=0) + 1,
        name=PROGRAMME,
        icon="flag",
        objective=OBJECTIVE,
        manager=DIRECTOR,
        weather=Weather.swell,
        progress=0,
        budget_planned=0,
        budget_committed=0,
        start_date=d(-320),
        end_date=d(1048),
        plan_tier=PlanTier.structural,
        sponsor_id=sponsor.id if sponsor else None,
    )
    theme = session.scalar(select(Theme).where(Theme.tenant_id == t, Theme.name == "Digital"))
    if theme:
        programme.themes = [ProjectTheme(theme_id=theme.id, is_primary=True)]
    session.add(programme)
    session.flush()
    for text, days in ((NOTE_OLD, 25), (NOTE, 4)):
        session.add(
            WeatherReport(
                tenant_id=t,
                project_id=programme.id,
                weather=Weather.calm if days == 25 else Weather.swell,
                comment=text,
                author=DIRECTOR,
                created_at=_ago(days),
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
                created_at=_ago(days),
            )
        )
    supplier = Company(
        tenant_id=t,
        kind=CompanyKind.supplier,
        name=SUPPLIER,
        siret="52345678900019",
        contact_name="Mme Colin",
    )
    session.add(supplier)
    session.flush()

    team = Team(
        tenant_id=t,
        org_unit_id=portfolio.org_unit_id,
        name=TEAM,
        monthly_capacity_days=TEAM_CAPACITY,
        reserve_pct=20,
    )
    session.add(team)
    session.flush()
    session.add(
        DailyRate(
            tenant_id=t,
            team_id=team.id,
            amount=TEAM_RATE,
            valid_from=date(today.year, 1, 1),
            updated_by=DIRECTOR,
        )
    )
    # Sans nouveau profil sur la page de connexion : le chef de projet mène l'équipe
    for name, lead in ((LEAD, True), ("Emma Girard", False)):
        if name in users:
            session.add(TeamMember(team_id=team.id, user_id=users[name].id, lead=lead))

    for number, sub in enumerate(SUBS, start=1):
        start, end = sub["span"]
        planned = sum(amount for _s, _y, _l, amount in sub["lines"]) * 1000
        project = Project(
            tenant_id=t,
            portfolio_id=portfolio.id,
            parent_id=programme.id,
            type_id=programme.type_id,
            kind=ProjectKind.subproject,
            method=sub["method"],
            status=sub.get("status", ProjectStatus.active),
            name=sub["name"],
            icon=sub["icon"],
            objective=sub["objective"],
            manager=sub["manager"],
            weather=sub["weather"],
            progress=0,
            budget_planned=planned,
            budget_committed=0,
            start_date=d(start),
            end_date=d(end),
            sponsor_id=sponsor.id if sponsor else None,
        )
        if theme:
            project.themes = [ProjectTheme(theme_id=theme.id, is_primary=True)]
        session.add(project)
        session.flush()
        items = [
            Task(
                tenant_id=t,
                project_id=project.id,
                kind=TaskKind.task,
                name=name,
                start_date=d(s),
                end_date=d(e),
                progress=progress,
                sort_order=order,
            )
            for order, (name, s, e, progress) in enumerate(sub["tasks"])
        ]
        items += [
            Task(
                tenant_id=t,
                project_id=project.id,
                kind=TaskKind.milestone,
                name=name,
                start_date=d(day),
                end_date=d(day),
                milestone_kind=MilestoneKind.internal,
                # Un jalon passé est tenu, sauf le premier de la connexion unique : son retard
                # est ce que raconte la météo du projet
                done=day < 0 and not (number == 1 and order == 0),
                sort_order=len(sub["tasks"]) + order,
            )
            for order, (name, day) in enumerate(sub["milestones"])
        ]
        project.tasks = items
        session.flush()
        _load(session, project, team, DAYS[number - 1])
        sync_project(project)
        if sub["old"]:
            text, weather, days = sub["old"]
            session.add(
                WeatherReport(
                    tenant_id=t,
                    project_id=project.id,
                    weather=weather,
                    comment=text,
                    author=sub["manager"],
                    created_at=_ago(days),
                )
            )
        text, days = sub["note"]
        session.add(
            WeatherReport(
                tenant_id=t,
                project_id=project.id,
                weather=sub["weather"],
                comment=text,
                author=sub["manager"],
                created_at=_ago(days),
            )
        )
        owner = users.get(sub["manager"])
        for i, (label, action, category, prob, impact, residual) in enumerate(sub["risks"]):
            level = severity_of(criticality(prob, impact))
            session.add(
                Risk(
                    tenant_id=t,
                    project_id=project.id,
                    label=label,
                    action=action,
                    category=category,
                    probability=prob,
                    impact=impact,
                    residual_probability=residual[0],
                    residual_impact=residual[1],
                    severity=RiskSeverity(level),
                    strategy=RiskStrategy.reduce,
                    state=RiskState.treating if level == "high" else RiskState.identified,
                    owner_id=owner.id if owner else None,
                    due_date=d(30 + 25 * i),
                )
            )
        lines = []
        for section, offset, label, amount in sub["lines"]:
            line = BudgetLine(
                tenant_id=t,
                project_id=project.id,
                section=section,
                fiscal_year=year + offset,
                label=label,
                amount=amount * 1000,
                created_by=DIRECTOR,
            )
            session.add(line)
            lines.append(line)
        session.flush()
        if sub["order"]:
            label, amount, invoiced = sub["order"]
            order = PurchaseOrder(
                tenant_id=t,
                project_id=project.id,
                budget_line_id=lines[0].id,
                company_id=supplier.id,
                number=f"BC-{year}-{200 + number}",
                label=label,
                amount=amount * 1000,
                ordered_on=d(min(-5, start + 20)),
                created_by=sub["manager"],
            )
            session.add(order)
            session.flush()
            if invoiced:
                session.add(
                    Invoice(
                        tenant_id=t,
                        order_id=order.id,
                        number=f"FA-{year}-{2000 + number}",
                        amount=invoiced * 1000,
                        invoice_date=d(-25),
                        paid_on=d(-5),
                        created_by=sub["manager"],
                    )
                )
            session.flush()
        recompute(session, project)
        for i, row in enumerate(sub["benefits"]):
            label, indicator, unit, base, target, due, nature = row
            gain, years = GAINS.get(label, (None, None))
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
                    annual_value=gain,
                    value_years=years,
                    sort_order=i,
                )
            )
        if sub["manager"] == LEAD and LEAD in users:
            session.add(
                RoleAssignment(
                    tenant_id=t,
                    user_id=users[LEAD].id,
                    scope=Scope.project,
                    scope_id=project.id,
                    role=Role.manager,
                )
            )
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
                target_date=d(due),
                nature=nature,
                sort_order=i,
            )
        )
    session.flush()


def _ago(days: int) -> datetime:
    return (datetime.now(UTC) - timedelta(days=days)).replace(hour=10, minute=0, second=0)
