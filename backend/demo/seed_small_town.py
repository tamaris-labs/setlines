"""Jeu d'exemple « Petite commune » d'un essai (0.2.5) : une commune rurale de 3 200 habitants.

Une secrétaire générale de mairie qui pilote, un adjoint au numérique, le maire en lecture, un
agent technique, une agente d'accueil, le prestataire informatique, le syndicat mixte
informatique (l'opérateur public de services numériques) et le conseiller numérique de la
communauté de communes. Dix projets à la mesure d'une mairie, en deux portefeuilles, avec des
budgets de quelques milliers d'euros, leurs échanges et leurs documents.

Les services de la Suite territoriale cités ici sont ceux que confirme le site de l'ANCT
(`docs/etudes/suite-territoriale.md`) : nom de domaine, Messages, Fichiers, ProConnect, Annuaire
des collectivités, Mes Adresses, Rendez-vous Service Public. Chaque lien des textes a été vérifié
le 19 novembre 2026. Les dates partent du jour du chargement. Ce jeu ne sert qu'aux essais
(app/organisation/sample_data.py).
"""

from __future__ import annotations

import hashlib
from datetime import UTC, date, datetime, timedelta
from pathlib import Path

from sqlalchemy import select
from sqlalchemy.orm import Session

from app.models import (
    AccountType,
    Attachment,
    Comment,
    Company,
    CompanyKind,
    Dependency,
    Membership,
    Method,
    MilestoneKind,
    OrgUnit,
    Portfolio,
    Project,
    ProjectKind,
    ProjectType,
    Request,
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
    Tenant,
    Urgency,
    User,
    Weather,
    WeatherReport,
)
from app.planning.schedule import sync_project
from app.risks.risk_matrix import criticality, severity_of
from demo.files import pdf

TOWN = "Vallonne-sur-Tarde"
VENDOR = "Lizière Informatique"
SYNDICATE = "Syndicat mixte informatique de la Tarde"
COMMUNITY = "Communauté de communes du Val de Tarde"

SG = "Nathalie Ferrand"
DEPUTY = "Olivier Ribes"
MAYOR = "Bernard Castagné"
TECH = "Julien Marty"
DESK = "Sandrine Pujol"
PROVIDER = "Karim Belkacem"
OPSN = "Élodie Vergnes"
ADVISOR = "Thomas Roux"

# Sources officielles ou de presse spécialisée, vérifiées le 19 novembre 2026
SUITE = "https://suiteterritoriale.anct.gouv.fr/services"
SUITE_MESSAGES = "https://suiteterritoriale.anct.gouv.fr/services/messages"
SUITE_RDV = "https://suiteterritoriale.anct.gouv.fr/services/rendez-vous"
SUITE_LAUNCH = (
    "https://www.banquedesterritoires.fr/"
    "outils-numeriques-lancement-officiel-de-la-suite-territoriale-pour-les-petites-communes"
)
WINDOWS10 = (
    "https://support.microsoft.com/fr-fr/windows/"
    "fin-de-la-prise-en-charge-de-windows-10-le-14-octobre-2025-"
    "2ca8b313-1946-43d3-b55c-2b95b107f281"
)
CYBERMALVEILLANCE = "https://www.cybermalveillance.gouv.fr/"
PHISHING = (
    "https://www.cybermalveillance.gouv.fr/tous-nos-contenus/fiches-reflexes/hameconnage-phishing"
)
CSIRT = (
    "https://www.banquedesterritoires.fr/"
    "toutes-les-regions-desormais-dotees-dun-centre-de-reponse-aux-incidents-cyber"
)
RGAA = "https://accessibilite.numerique.gouv.fr/"
URBANISM = (
    "https://www.amf.asso.fr/documents-dematerialisation-autorisations-durbanisme-au-1er-janvier"
    "-2022-quelles-obligations-pour-les-communes-/40927"
)
BAN = "https://adresse.data.gouv.fr/commune"
MES_ADRESSES = "https://mes-adresses.data.gouv.fr/"
FRANCE_SERVICES = "https://www.france-services.gouv.fr/"
ADVISORS = "https://conseiller-numerique.gouv.fr/"

# courriel, nom, fonction, type de compte, rôle sur l'organisation, entreprise
PEOPLE = [
    ("nathalie.ferrand", SG, "Secrétaire générale de mairie", AccountType.member, Role.admin, None),
    (
        "olivier.ribes",
        DEPUTY,
        "Adjoint au maire chargé du numérique",
        AccountType.member,
        Role.pilot,
        None,
    ),
    ("bernard.castagne", MAYOR, "Maire", AccountType.member, Role.reader, None),
    ("julien.marty", TECH, "Agent technique polyvalent", AccountType.member, None, None),
    ("sandrine.pujol", DESK, "Agente d'accueil et d'état civil", AccountType.member, None, None),
    (
        "karim.belkacem",
        PROVIDER,
        f"Technicien, {VENDOR}",
        AccountType.vendor,
        None,
        VENDOR,
    ),
    (
        "elodie.vergnes",
        OPSN,
        f"Chargée d'accompagnement, {SYNDICATE}",
        AccountType.guest,
        None,
        SYNDICATE,
    ),
    (
        "thomas.roux",
        ADVISOR,
        f"Conseiller numérique, {COMMUNITY}",
        AccountType.guest,
        None,
        COMMUNITY,
    ),
]

MAIRIE, HABITANTS = "mairie", "habitants"

# Description de chaque projet : contexte, enjeux, périmètre, bénéfices, indicateurs
DESCRIPTIONS = {
    "Passage à la Suite territoriale": (
        "Contexte : la moitié des agents et la plupart des élus échangent encore avec des "
        "adresses de messagerie personnelles, sans nom de domaine de la commune. La Suite "
        "territoriale, lancée officiellement par l'ANCT le 28 avril 2026 pour les communes de "
        f"moins de 3 500 habitants ({SUITE_LAUNCH}), répond exactement à ce besoin.\n"
        "Périmètre : nom de domaine conforme, adresses nominatives et partagées dans Messages "
        "avec son calendrier partagé, dossiers communs dans Fichiers, comptes ProConnect et "
        f"mise à jour de l'Annuaire des collectivités ({SUITE}). Le syndicat mixte "
        "informatique, opérateur partenaire de l'ANCT, accompagne la commune.\n"
        "Enjeux : sécurité des échanges, continuité quand un élu ou un agent change, image de "
        "la mairie auprès des habitants.\n"
        "Indicateurs : 100 % des agents et des élus sur une adresse de la commune ; plus "
        "aucune adresse personnelle dans les courriers officiels ; dossiers partagés repris."
    ),
    "Renouvellement des postes et sauvegarde": (
        "Contexte : les six postes de la mairie et celui de l'agence postale ont sept ans et "
        "tournent encore sous Windows 10, dont le support a pris fin le 14 octobre 2025 "
        f"({WINDOWS10}).\n"
        "Périmètre : remplacement des sept postes par une commande groupée du syndicat mixte, "
        "installation par le prestataire, sauvegarde automatique des postes et du serveur de "
        "fichiers, recyclage des anciens matériels.\n"
        "Enjeux : sécurité (plus de correctifs sur l'ancien système), temps perdu par des "
        "postes lents, coût maîtrisé par l'achat groupé.\n"
        "Bénéfices attendus : postes à jour pour cinq ans, sauvegarde vérifiée chaque mois.\n"
        "Indicateurs : postes remplacés, test de restauration réussi, budget tenu."
    ),
    "Cybersécurité de base": (
        "Contexte : deux agents ont reçu un courriel d'hameçonnage le mois dernier ; une "
        "commune voisine a perdu trois semaines de travail après un rançongiciel. Tous les "
        "territoires disposent désormais d'un centre régional de réponse aux incidents cyber, "
        f"gratuit pour les collectivités ({CSIRT}).\n"
        "Périmètre : autodiagnostic avec le CSIRT régional, sauvegarde hors ligne, mots de "
        "passe et double authentification, sensibilisation des agents et des élus avec les "
        f"ressources de Cybermalveillance.gouv.fr ({CYBERMALVEILLANCE}), fiche réflexe.\n"
        "Enjeux : continuité de l'état civil, de la paie et de la comptabilité.\n"
        "Indicateurs : sauvegarde hors ligne de moins de sept jours, 100 % des agents "
        "sensibilisés, double authentification sur les comptes sensibles."
    ),
    "Site internet de la commune": (
        "Contexte : le site actuel date de 2014, n'est pas lisible sur téléphone et seul un "
        "ancien élu savait le mettre à jour.\n"
        "Périmètre : nouvelle arborescence construite avec les élus, réalisation par le "
        "prestataire sur le nom de domaine de la commune, pages des services, des "
        "associations et des démarches, formation de deux agents à la mise à jour.\n"
        "Enjeux : informer les habitants sans passer par le guichet ni le téléphone, et "
        "respecter l'accessibilité numérique (référentiel RGAA, "
        f"{RGAA}).\n"
        "Bénéfices attendus : moins d'appels pour les horaires et les démarches, actualités "
        "publiées par la mairie elle-même.\n"
        "Indicateurs : déclaration d'accessibilité publiée, pages à jour, fréquentation."
    ),
    "Démarches en ligne et état civil": (
        "Contexte : l'accueil reçoit chaque semaine une trentaine de demandes d'actes d'état "
        "civil par téléphone ou par courrier, et les rendez-vous pour les cartes d'identité "
        "et les passeports se prennent sur un cahier.\n"
        "Périmètre : formulaire en ligne pour les demandes d'actes, prise de rendez-vous pour "
        "les titres d'identité avec Rendez-vous Service Public, proposé aux petites communes "
        f"dans la Suite territoriale ({SUITE_RDV}), information des habitants.\n"
        "Enjeux : moins d'interruptions à l'accueil, rappels automatiques qui limitent les "
        "rendez-vous manqués.\n"
        "Indicateurs : part des demandes reçues en ligne, rendez-vous non honorés, délai de "
        "délivrance d'un acte."
    ),
    "Autorisations d'urbanisme dématérialisées": (
        "Contexte : depuis le 1er janvier 2022, toute commune doit pouvoir recevoir par voie "
        "électronique les demandes d'autorisation d'urbanisme ; l'instruction dématérialisée "
        f"n'est obligatoire qu'au-delà de 3 500 habitants ({URBANISM}).\n"
        "Périmètre : raccordement au guichet numérique du service instructeur de la "
        "communauté de communes, consultation du cadastre en ligne à l'accueil, formation au "
        "suivi des dossiers, information des habitants et des professionnels.\n"
        "Enjeux : sécurité juridique de la commune, délais d'instruction, fin des "
        "ressaisies et des envois papier.\n"
        "Indicateurs : part des dossiers déposés en ligne, dossiers transmis sans ressaisie."
    ),
    "Adressage : Base adresse locale": (
        "Contexte : une quarantaine de maisons des hameaux n'ont ni nom de voie ni numéro ; "
        "les secours, les livreurs et l'opérateur de la fibre peinent à les trouver. La "
        f"commune est responsable de ses adresses ({BAN}).\n"
        "Périmètre : relevé des voies sans nom, délibération du conseil municipal, saisie "
        f"dans Mes Adresses ({MES_ADRESSES}), publication de la Base adresse locale, pose des "
        "plaques et des numéros.\n"
        "Enjeux : accès des secours, raccordement à la fibre, distribution du courrier.\n"
        "Indicateurs : adresses certifiées dans la Base adresse nationale, plaques posées, "
        "réclamations des habitants."
    ),
    "École numérique": (
        "Contexte : l'école de quatre classes n'a qu'un vidéoprojecteur mobile, partagé et "
        "souvent en panne ; l'équipe enseignante a présenté un projet pédagogique au conseil "
        "d'école.\n"
        "Périmètre : un écran interactif par classe, une classe mobile de tablettes, câblage "
        "réseau des classes, prise en main avec les enseignants ; dossier de subvention "
        "monté par la mairie.\n"
        "Enjeux : égalité des élèves avec ceux des écoles de la ville voisine, maintien de "
        "l'école dans la commune.\n"
        "Indicateurs : classes équipées, usage hebdomadaire déclaré par les enseignants, "
        "part du coût couverte par la subvention."
    ),
    "Cantine et périscolaire : inscriptions en ligne": (
        "Contexte : cent quarante enfants mangent à la cantine ; les familles remplissent "
        "chaque année des fiches papier, les réservations se font à la semaine et l'accueil "
        "ressaisit tout pour la facturation.\n"
        "Périmètre : portail des familles pour l'inscription à la cantine et à la garderie, "
        "réservation des repas, tarifs selon le quotient familial, factures en ligne ; "
        "inscription assistée pour les familles sans internet.\n"
        "Enjeux : moins de ressaisies, moins de repas jetés, des familles mieux informées.\n"
        "Indicateurs : part des familles inscrites en ligne, écart entre repas commandés et "
        "servis, délai de facturation."
    ),
    "Permanence du conseiller numérique": (
        "Contexte : la maison France services la plus proche est à vingt minutes de route "
        f"({FRANCE_SERVICES}) et beaucoup d'habitants âgés viennent en mairie pour des "
        "démarches qui ne relèvent pas d'elle.\n"
        "Périmètre : permanence hebdomadaire à la mairie du conseiller numérique de la "
        f"communauté de communes, dans le cadre du dispositif national ({ADVISORS}), poste en "
        "libre accès, ateliers collectifs pour les seniors.\n"
        "Enjeux : inclusion numérique, autonomie des habitants, moins de demandes hors "
        "compétence à l'accueil.\n"
        "Indicateurs : personnes reçues par mois, ateliers tenus, démarches réalisées seul "
        "après accompagnement."
    ),
}

# Projet : portefeuille, responsable, méthode, météo, budget (k€), part engagée,
# tâches, jalon, icône, dernière météo (il y a n jours, commentaire)
# Tâche : nom, personne, début (jours), fin (jours), avancement, prestataire
# Jalon : nom, jour, nature
PROJECTS = [
    (
        "Passage à la Suite territoriale",
        MAIRIE,
        SG,
        Method.waterfall,
        Weather.swell,
        4,
        0.5,
        [
            ("Vérifier l'éligibilité et adhérer par le syndicat", SG, -75, -60, 100, False),
            ("Nom de domaine conforme de la commune", OPSN, -58, -40, 100, False),
            ("Comptes ProConnect des agents et des élus", OPSN, -38, -20, 100, False),
            ("Messages : adresses nominatives et partagées", OPSN, -18, 6, 60, False),
            ("Messages : calendrier partagé de la mairie", SG, -5, 12, 30, False),
            ("Reprise des anciennes boîtes et des contacts", PROVIDER, 0, 25, 10, True),
            ("Fichiers : reprise des dossiers partagés", SG, 20, 45, 0, False),
            ("Mise à jour de l'Annuaire des collectivités", DESK, 46, 52, 0, False),
        ],
        ("Bascule de la messagerie de la mairie", 28, MilestoneKind.internal),
        "cloud",
        (
            3,
            "Adresses créées pour les agents ; trois élus n'ont pas encore activé leur compte. "
            f"Le calendrier partagé de Messages remplace l'agenda papier ({SUITE_MESSAGES}).",
        ),
    ),
    (
        "Renouvellement des postes et sauvegarde",
        MAIRIE,
        SG,
        Method.waterfall,
        Weather.calm,
        16,
        0.8,
        [
            ("Inventaire et devis", PROVIDER, -50, -35, 100, True),
            ("Commande groupée par le syndicat", OPSN, -34, -20, 100, False),
            ("Installation des postes", PROVIDER, -10, 15, 50, True),
            ("Sauvegarde automatique et premier test de restauration", PROVIDER, 16, 30, 0, True),
        ],
        ("Postes en service", 32, MilestoneKind.internal),
        "device-desktop",
        (5, "Quatre postes installés sur sept, le reste avant la fin du mois."),
    ),
    (
        "Cybersécurité de base",
        MAIRIE,
        DEPUTY,
        Method.kanban,
        Weather.rough,
        6,
        0.3,
        [
            ("Autodiagnostic avec le CSIRT régional", DEPUTY, -40, -25, 100, False),
            ("Sauvegarde hors ligne hebdomadaire (disque en rotation)", TECH, -20, 10, 40, False),
            ("Mots de passe et double authentification", PROVIDER, -5, 20, 20, True),
            ("Sensibilisation des agents et des élus", OPSN, 15, 40, 0, False),
            ("Fiche réflexe en cas d'incident", SG, 30, 50, 0, False),
        ],
        None,
        "shield-lock",
        (
            2,
            "Hameçonnage reçu par deux agents ; sauvegarde hors ligne en retard. Consigne "
            f"rappelée à tous : la fiche réflexe de Cybermalveillance.gouv.fr ({PHISHING}).",
        ),
    ),
    (
        "Site internet de la commune",
        MAIRIE,
        DEPUTY,
        Method.waterfall,
        Weather.swell,
        8,
        0.6,
        [
            ("Arborescence et contenus avec les élus", DEPUTY, -45, -15, 100, False),
            ("Réalisation par le prestataire", PROVIDER, -14, 30, 35, True),
            ("Rédaction des pages des services", DESK, 0, 35, 15, False),
            ("Formation des agents à la mise à jour", PROVIDER, 36, 42, 0, True),
        ],
        ("Mise en ligne du nouveau site", 45, MilestoneKind.contractual),
        "world-www",
        (6, "Maquette validée, contenus en retard : les associations n'ont pas tout envoyé."),
    ),
    (
        "Démarches en ligne et état civil",
        HABITANTS,
        SG,
        Method.waterfall,
        Weather.calm,
        3,
        0.4,
        [
            ("Recensement des démarches les plus demandées", DESK, -30, -20, 100, False),
            ("Demandes d'actes d'état civil en ligne", DESK, -15, 20, 50, False),
            ("Prise de rendez-vous avec Rendez-vous Service Public", SG, 10, 35, 0, False),
            ("Information des habitants (bulletin, site)", DEPUTY, 36, 50, 0, False),
        ],
        ("Démarches ouvertes aux habitants", 40, MilestoneKind.internal),
        "file-text",
        (4, "Formulaire des actes en essai à l'accueil ; retours positifs."),
    ),
    (
        "Autorisations d'urbanisme dématérialisées",
        HABITANTS,
        SG,
        Method.waterfall,
        Weather.swell,
        2,
        0.2,
        [
            ("Raccordement au guichet du service instructeur", OPSN, -35, -10, 100, False),
            ("Consultation du cadastre en ligne pour l'accueil", DESK, -10, 10, 60, False),
            ("Formation de l'accueil au suivi des dossiers", OPSN, 5, 20, 0, False),
            ("Information des habitants et des professionnels", DEPUTY, 15, 30, 0, False),
        ],
        ("Dossiers reçus en ligne sans papier", 30, MilestoneKind.internal),
        "home",
        (8, "Raccordement fait ; les dossiers papier arrivent encore, l'accueil les numérise."),
    ),
    (
        "Adressage : Base adresse locale",
        HABITANTS,
        TECH,
        Method.waterfall,
        Weather.calm,
        5,
        0.7,
        [
            ("Relevé des voies sans nom dans les hameaux", TECH, -90, -60, 100, False),
            ("Délibération sur la dénomination des voies", SG, -55, -40, 100, False),
            ("Saisie des adresses dans Mes Adresses", TECH, -35, 5, 80, False),
            ("Pose des plaques et des numéros", TECH, 6, 50, 0, False),
        ],
        ("Base adresse locale publiée", 8, MilestoneKind.internal),
        "map-pin",
        (5, "Cent douze adresses saisies, les deux derniers hameaux cette semaine."),
    ),
    (
        "École numérique",
        HABITANTS,
        DEPUTY,
        Method.waterfall,
        Weather.swell,
        12,
        0.5,
        [
            ("Besoins avec la directrice de l'école", DEPUTY, -60, -45, 100, False),
            ("Dossier de subvention", SG, -44, -20, 100, False),
            ("Commande et livraison", PROVIDER, -10, 25, 20, True),
            ("Câblage et pose des écrans", TECH, 26, 45, 0, False),
            ("Prise en main avec les enseignants", PROVIDER, 46, 55, 0, True),
        ],
        ("Classes équipées pour la rentrée de janvier", 50, MilestoneKind.contractual),
        "school",
        (7, "Subvention accordée ; un écran en rupture chez le fournisseur."),
    ),
    (
        "Cantine et périscolaire : inscriptions en ligne",
        HABITANTS,
        SG,
        Method.waterfall,
        Weather.rough,
        7,
        0.6,
        [
            ("Choix du portail des familles", SG, -70, -45, 100, False),
            ("Paramétrage des tarifs et des quotients", PROVIDER, -40, 0, 55, True),
            ("Reprise des familles inscrites", DESK, -5, 15, 10, False),
            ("Information des familles et ouverture", DEPUTY, 16, 30, 0, False),
        ],
        ("Ouverture des inscriptions en ligne", 20, MilestoneKind.contractual),
        "users",
        (1, "Paramétrage des quotients en retard chez l'éditeur ; ouverture menacée."),
    ),
    (
        "Permanence du conseiller numérique",
        HABITANTS,
        DEPUTY,
        Method.kanban,
        Weather.calm,
        1,
        0.5,
        [
            ("Salle et poste en libre accès à la mairie", TECH, -40, -30, 100, False),
            ("Permanence du mardi matin", ADVISOR, -28, 60, 40, False),
            ("Atelier « démarches en ligne » pour les seniors", ADVISOR, 10, 40, 0, False),
            ("Affiches et annonce dans le bulletin", DESK, -30, -25, 100, False),
        ],
        None,
        "heart-handshake",
        (6, "Neuf personnes reçues ce mois-ci, surtout pour l'impôt et la retraite."),
    ),
]

# Échanges sur les projets : projet, auteur, il y a n heures, message
COMMENTS = [
    (
        "Passage à la Suite territoriale",
        OPSN,
        52,
        "Le nom de domaine est validé et les comptes ProConnect sont ouverts. Je propose une "
        "demi-journée d'accompagnement des élus avant le prochain conseil municipal.",
    ),
    (
        "Passage à la Suite territoriale",
        SG,
        30,
        "D'accord pour la demi-journée. Je mets la note de cadrage dans les documents ; "
        f"la liste des services est sur le site de l'ANCT : {SUITE}",
    ),
    (
        "Cybersécurité de base",
        DEPUTY,
        40,
        "Le CSIRT régional nous a rappelé qu'il est joignable gratuitement en cas d'incident "
        f"({CSIRT}). Je l'ajoute à la fiche réflexe.",
    ),
    (
        "Cybersécurité de base",
        TECH,
        20,
        "Le disque de sauvegarde n'a pas tourné la semaine dernière : j'étais en congé. Il "
        "faudrait une deuxième personne formée.",
    ),
    (
        "Site internet de la commune",
        PROVIDER,
        26,
        "Maquette en ligne sur l'adresse de recette. Contraste des boutons revu pour le RGAA "
        f"({RGAA}).",
    ),
    (
        "Adressage : Base adresse locale",
        TECH,
        18,
        "Saisie des hameaux du Pradel et de la Combe terminée dans Mes Adresses. Publication "
        "prévue dès la fin de la relecture.",
    ),
    (
        "Cantine et périscolaire : inscriptions en ligne",
        SG,
        12,
        "L'éditeur annonce encore dix jours pour les quotients. Si l'ouverture glisse, on "
        "ouvre au tarif plein et on régularise sur la première facture.",
    ),
]


def _documents() -> list[tuple[str, str, str, str, bytes]]:
    """Pièces jointes : (cible, projet ou demande, fichier, auteur, contenu). Contenu fictif."""
    return [
        (
            "project",
            "Passage à la Suite territoriale",
            "note-de-cadrage-suite-territoriale.pdf",
            SG,
            pdf(
                "Note de cadrage : passage à la Suite territoriale",
                [
                    f"Commune de {TOWN} (3 200 habitants)",
                    "Objectif : une adresse de la commune pour chaque agent et chaque élu.",
                    "Périmètre : nom de domaine, Messages, Fichiers, ProConnect, Annuaire.",
                    f"Accompagnement : {SYNDICATE}.",
                    "Calendrier : bascule de la messagerie dans un mois.",
                    "Budget : 4 k€ (reprise des anciennes boîtes par le prestataire).",
                    f"Référence : {SUITE}",
                ],
            ),
        ),
        (
            "project",
            "Passage à la Suite territoriale",
            "compte-rendu-reunion-syndicat.pdf",
            OPSN,
            pdf(
                "Compte rendu : réunion de lancement avec le syndicat",
                [
                    "Présents : secrétaire générale, adjoint au numérique, syndicat mixte.",
                    "Éligibilité confirmée (commune de moins de 3 500 habitants).",
                    "Décisions : adresses nominatives pour tous, une adresse partagée accueil.",
                    "À faire : liste des élus et des agents, export des anciennes boîtes.",
                    "Prochaine réunion : avant la bascule.",
                ],
            ),
        ),
        (
            "project",
            "Renouvellement des postes et sauvegarde",
            "pv-de-recette-postes.pdf",
            PROVIDER,
            pdf(
                "Procès-verbal de recette : postes de la mairie (lot 1)",
                [
                    "Postes installés : 4 sur 7 (accueil, secrétariat, urbanisme, maire).",
                    "Contrôles : mises à jour, antivirus, imprimantes, sauvegarde.",
                    "Réserve : scanner de l'accueil à réinstaller.",
                    "Recette prononcée avec une réserve.",
                ],
            ),
        ),
        (
            "project",
            "Cybersécurité de base",
            "analyse-de-risques-cyber.pdf",
            DEPUTY,
            pdf(
                "Analyse de risques : cybersécurité de la mairie",
                [
                    "1. Rançongiciel sans sauvegarde hors ligne : critique.",
                    "2. Hameçonnage d'un compte d'agent : élevé.",
                    "3. Mots de passe partagés entre agents : élevé.",
                    "4. Postes sans mises à jour : traité par le renouvellement.",
                    "Mesures : sauvegarde hors ligne, double authentification, sensibilisation.",
                    f"Ressources : {CYBERMALVEILLANCE}",
                ],
            ),
        ),
        (
            "project",
            "Site internet de la commune",
            "cahier-des-charges-site-internet.pdf",
            DEPUTY,
            pdf(
                "Cahier des charges : site internet de la commune",
                [
                    "Rubriques : mairie, démarches, école, associations, actualités.",
                    "Exigences : lisible sur téléphone, accessible (RGAA), mise à jour simple.",
                    "Hébergement en France, sur le nom de domaine de la commune.",
                    "Formation de deux agents comprise.",
                    "Budget : 8 k€ toutes taxes comprises.",
                ],
            ),
        ),
        (
            "project",
            "Adressage : Base adresse locale",
            "deliberation-denomination-des-voies.pdf",
            SG,
            pdf(
                "Extrait de délibération : dénomination des voies",
                [
                    "Le conseil municipal, après en avoir délibéré,",
                    "décide de nommer quatorze voies des hameaux du Pradel et de la Combe,",
                    "adopte le principe d'une numérotation métrique,",
                    "charge le maire de publier la Base adresse locale.",
                    "Adopté à l'unanimité.",
                ],
            ),
        ),
        (
            "project",
            "Cantine et périscolaire : inscriptions en ligne",
            "compte-rendu-comite-portail-familles.pdf",
            SG,
            pdf(
                "Compte rendu de comité : portail des familles",
                [
                    "Point d'avancement : tarifs saisis, quotients en attente de l'éditeur.",
                    "Risque : ouverture des inscriptions menacée.",
                    "Décision : ouverture au tarif plein si retard, régularisation ensuite.",
                    "Inscription assistée pendant la permanence du conseiller numérique.",
                ],
            ),
        ),
        (
            "request",
            "Visioconférence pour les commissions",
            "expression-de-besoin-visioconference.pdf",
            DEPUTY,
            pdf(
                "Expression de besoin : visioconférence des commissions",
                [
                    "Besoin : réunir les commissions sans déplacement des élus des hameaux.",
                    "Participants : jusqu'à douze personnes.",
                    "Contraintes : simple pour les élus, sans compte personnel à créer.",
                    "Question à instruire : solution proposée par le syndicat mixte ?",
                ],
            ),
        ),
    ]


# Risque : projet, libellé, probabilité, impact, catégorie, porteur, action, échéance, état
RISKS = [
    (
        "Passage à la Suite territoriale",
        "Des élus continuent d'utiliser leur messagerie personnelle pour la mairie",
        3,
        2,
        RiskCategory.organisation,
        DEPUTY,
        "Accompagner chaque élu à l'activation de son compte lors du prochain conseil.",
        20,
        RiskState.treating,
    ),
    (
        "Passage à la Suite territoriale",
        "Perte de messages anciens lors de la reprise des boîtes",
        2,
        3,
        RiskCategory.technical,
        PROVIDER,
        "Exporter chaque ancienne boîte avant la bascule et la garder six mois.",
        25,
        RiskState.identified,
    ),
    (
        "Cybersécurité de base",
        "Rançongiciel sans sauvegarde hors ligne à jour",
        3,
        4,
        RiskCategory.security,
        TECH,
        "Rotation hebdomadaire du disque de sauvegarde, rangé hors de la mairie.",
        10,
        RiskState.treating,
    ),
    (
        "Cybersécurité de base",
        "Hameçonnage d'un compte d'agent",
        3,
        3,
        RiskCategory.security,
        OPSN,
        "Avancer la sensibilisation des agents ; double authentification d'abord pour l'accueil.",
        30,
        RiskState.identified,
    ),
    (
        "Site internet de la commune",
        "Contenus non fournis à temps pour la mise en ligne",
        3,
        2,
        RiskCategory.planning,
        DESK,
        "Mettre en ligne les pages prêtes et compléter ensuite.",
        35,
        RiskState.identified,
    ),
    (
        "École numérique",
        "Écran interactif en rupture chez le fournisseur",
        2,
        2,
        RiskCategory.vendor,
        PROVIDER,
        "Accepter un modèle équivalent proposé par le prestataire.",
        20,
        RiskState.treating,
    ),
    (
        "Cantine et périscolaire : inscriptions en ligne",
        "Retard de l'éditeur sur le calcul des quotients familiaux",
        4,
        3,
        RiskCategory.vendor,
        SG,
        "Ouvrir les inscriptions au tarif plein et régulariser à la première facture.",
        12,
        RiskState.treating,
    ),
    (
        "Cantine et périscolaire : inscriptions en ligne",
        "Familles sans accès à internet",
        2,
        2,
        RiskCategory.organisation,
        ADVISOR,
        "Inscription assistée pendant la permanence du conseiller numérique.",
        25,
        RiskState.identified,
    ),
]

# Demande : titre, demandeur, urgence, état, besoin, estimation (k€)
REQUESTS = [
    (
        "Visioconférence pour les commissions",
        DEPUTY,
        Urgency.normal,
        RequestStatus.review,
        "Réunir les commissions sans déplacement des élus des hameaux ; aujourd'hui chacun "
        "utilise un outil gratuit différent.",
        1,
    ),
    (
        "Wi-Fi à la salle des fêtes",
        TECH,
        Urgency.low,
        RequestStatus.submitted,
        "Les associations demandent une connexion pour leurs assemblées générales.",
        2,
    ),
    (
        "Caméra au parking de l'école",
        MAYOR,
        Urgency.normal,
        RequestStatus.arbitration,
        "Dégradations répétées des véhicules le soir ; demande des parents d'élèves.",
        9,
    ),
    (
        "Remplacement du copieur de la mairie",
        SG,
        Urgency.high,
        RequestStatus.submitted,
        "Le copieur tombe en panne chaque semaine et son contrat se termine dans trois mois.",
        4,
    ),
]


def load_dataset(session: Session, tenant: Tenant, domain: str) -> None:
    """Jeu d'exemple « Petite commune » d'un essai (app/organisation/sample_data.py)."""
    today = date.today()
    d = lambda n: today + timedelta(days=n)  # noqa: E731
    tenant.sector = "public"
    t = tenant.id

    unit = OrgUnit(tenant_id=t, name=f"Mairie de {TOWN}", icon="building-community")
    kind = ProjectType(tenant_id=t, name="Numérique")
    session.add_all([unit, kind])
    session.flush()
    portfolios = {
        MAIRIE: Portfolio(
            tenant_id=t,
            org_unit_id=unit.id,
            name=f"Mairie numérique {today.year}",
            fiscal_year=today.year,
        ),
        HABITANTS: Portfolio(
            tenant_id=t,
            org_unit_id=unit.id,
            name=f"Services aux habitants {today.year}",
            fiscal_year=today.year,
        ),
    }
    companies = {
        VENDOR: Company(tenant_id=t, kind=CompanyKind.supplier, name=VENDOR),
        SYNDICATE: Company(tenant_id=t, kind=CompanyKind.partner, name=SYNDICATE),
        COMMUNITY: Company(tenant_id=t, kind=CompanyKind.partner, name=COMMUNITY),
    }
    session.add_all([*portfolios.values(), *companies.values()])
    session.flush()

    users: dict[str, User] = {}
    for login, name, title, account, role, company in PEOPLE:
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
                company_id=companies[company].id if company else None,
                expires_on=d(365) if account != AccountType.member else None,
            )
        )
        if role:
            session.add(RoleAssignment(tenant_id=t, user_id=user.id, scope=Scope.tenant, role=role))
    session.flush()

    projects: dict[str, Project] = {}
    for rank, row in enumerate(PROJECTS, start=1):
        name, folder, manager, method, weather, budget, share = row[:7]
        tasks, milestone, icon, (ago, comment) = row[7:]
        ends = [e for _, _, _, e, _, _ in tasks] + ([milestone[1]] if milestone else [])
        project = Project(
            tenant_id=t,
            portfolio_id=portfolios[folder].id,
            type_id=kind.id,
            kind=ProjectKind.project,
            method=method,
            rank=rank,
            name=name,
            icon=icon,
            objective=DESCRIPTIONS[name],
            manager=manager,
            sponsor_id=users[DEPUTY].id,
            weather=weather,
            progress=0,
            budget_planned=budget * 1000,
            budget_committed=round(budget * 1000 * share, 2),
            start_date=d(min(s for _, _, s, _, _, _ in tasks)),
            end_date=d(max(ends)),
            launched_at=datetime.now(UTC) - timedelta(days=30),
        )
        session.add(project)
        session.flush()
        projects[name] = project
        session.add(
            WeatherReport(
                tenant_id=t,
                project_id=project.id,
                weather=weather,
                comment=comment,
                author=manager,
                created_at=datetime.now(UTC) - timedelta(days=ago),
            )
        )
        session.add(
            RoleAssignment(
                tenant_id=t,
                user_id=users[manager].id,
                scope=Scope.project,
                scope_id=project.id,
                role=Role.manager,
            )
        )
        for person in sorted({who for _, who, *_ in tasks} - {manager, SG, DEPUTY}):
            session.add(
                RoleAssignment(
                    tenant_id=t,
                    user_id=users[person].id,
                    scope=Scope.project,
                    scope_id=project.id,
                    role=Role.contributor,
                )
            )
        steps = []
        for order, (task_name, who, s, e, progress, vendor) in enumerate(tasks):
            task = Task(
                tenant_id=t,
                project_id=project.id,
                kind=TaskKind.task,
                name=task_name,
                start_date=d(s),
                end_date=d(e),
                progress=progress,
                done=progress == 100,
                owner=who,
                assignee_id=users[who].id,
                company_id=companies[VENDOR].id if vendor else None,
                vendor=vendor,
                sort_order=order,
            )
            session.add(task)
            steps.append(task)
        if milestone:
            m_name, m_day, m_kind = milestone
            steps.append(
                Task(
                    tenant_id=t,
                    project_id=project.id,
                    kind=TaskKind.milestone,
                    name=m_name,
                    start_date=d(m_day),
                    end_date=d(m_day),
                    milestone_kind=m_kind,
                    due_date=d(m_day) if m_kind != MilestoneKind.internal else None,
                    sort_order=len(tasks),
                )
            )
            session.add(steps[-1])
        session.flush()
        # Un jalon attend la dernière étape qui finit avant lui
        if milestone:
            before = [s for s in steps[:-1] if s.end_date < steps[-1].start_date]
            if before:
                session.add(
                    Dependency(
                        tenant_id=t,
                        project_id=project.id,
                        predecessor_id=max(before, key=lambda s: s.end_date).id,
                        successor_id=steps[-1].id,
                    )
                )
        session.flush()
        session.refresh(project)
        sync_project(project)

    for name, label, probability, impact, category, owner, action, due, state in RISKS:
        session.add(
            Risk(
                tenant_id=t,
                project_id=projects[name].id,
                label=label,
                probability=probability,
                impact=impact,
                severity=RiskSeverity(severity_of(criticality(probability, impact))),
                category=category,
                strategy=RiskStrategy.reduce,
                state=state,
                owner_id=users[owner].id,
                action=action,
                due_date=d(due),
            )
        )

    requests: dict[str, Request] = {}
    for number, (title, who, urgency, state, need, estimate) in enumerate(REQUESTS, start=1):
        requests[title] = Request(
            tenant_id=t,
            number=number,
            title=title,
            need=need,
            requester_id=users[who].id,
            requester_name=who,
            org_unit_id=unit.id,
            portfolio_id=portfolios[MAIRIE].id,
            type_id=kind.id,
            urgency=urgency,
            status=state,
            estimate_budget=estimate * 1000,
        )
        session.add(requests[title])
    session.flush()

    now = datetime.now(UTC)
    for name, author, hours, body in COMMENTS:
        project = projects[name]
        session.add(
            Comment(
                tenant_id=t,
                project_id=project.id,
                target_type="project",
                target_id=project.id,
                user_id=users[author].id,
                author=author,
                body=body,
                mentions=[],
                created_at=now - timedelta(hours=hours),
            )
        )
    _attach(session, tenant, projects, requests, users)
    session.flush()


def _attach(
    session: Session,
    tenant: Tenant,
    projects: dict[str, Project],
    requests: dict[str, Request],
    users: dict[str, User],
) -> None:
    """Dépose les documents dans le stockage de l'organisation, comme la démonstration
    (`seed_documents`) : la plateforme efface ce dossier quand on retire le jeu."""
    from app.collaboration.discussion import TYPES
    from app.core.config import get_settings

    root = Path(get_settings().storage_dir)
    for n, (target, title, filename, author, data) in enumerate(_documents()):
        if target == "project":
            target_id = project_id = projects[title].id
        else:
            target_id, project_id = requests[title].id, None
        key = f"attachments/{tenant.id}/petite-commune-{n}.pdf"
        path = root / key
        path.parent.mkdir(parents=True, exist_ok=True)
        path.write_bytes(data)
        session.add(
            Attachment(
                tenant_id=tenant.id,
                project_id=project_id,
                target_type=target,
                target_id=target_id,
                filename=filename,
                content_type=TYPES[".pdf"],
                size=len(data),
                sha256=hashlib.sha256(data).hexdigest(),
                storage_key=key,
                user_id=users[author].id,
                author=author,
                created_at=datetime.now(UTC) - timedelta(days=2 + n),
            )
        )
