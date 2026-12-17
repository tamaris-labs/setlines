"""Démonstration anglaise de l'ETI (lot PE, rc.20) : même graine qu'Orvane, textes traduits.

`seed_company_demo(..., en=True)` crée l'organisation puis `translate_tenant` remplace chaque
valeur texte connue de ses lignes par son anglais. Une valeur absente du dictionnaire reste en
français ; `tests/test_company_demo.py` vérifie qu'il n'en reste pas.
"""

from __future__ import annotations

import re
import uuid
from typing import TYPE_CHECKING

from sqlalchemy import JSON, String, Text, select, update
from sqlalchemy.orm import Session

if TYPE_CHECKING:
    from app.models import Tenant

NAME = "Orvane Engineering (demo)"
DOMAIN = "en.entreprise.demo.setline.fr"

EN: dict[str, str] = {
    "Projet client": "Client project",
    "R&D": "R&D",
    "Transformation": "Transformation",
    "Orvane Ingénierie (démonstration)": NAME,
    "Plan stratégique": "Strategic plan",
    "Projets clients — Énergie et procédés 2026": "Client projects — Energy and processes 2026",
    "Projets clients — Transformation numérique 2026": (
        "Client projects — Digital transformation 2026"
    ),
    "R&D et innovation 2026": "R&D and innovation 2026",
    "Transformation interne 2026": "Internal transformation 2026",
    "Ingénierie procédés": "Process engineering",
    "Bureau d'études": "Design office",
    "Conseil numérique": "Digital consulting",
    "Développement": "Development",
    "Hydris Énergie": "Hydris Energy",
    "Unité de méthanisation": "Biogas plant",
    "Audit énergétique d'un site industriel": "Energy audit of an industrial site",
    "Laiterie des Combes": "Combes Dairy",
    "Refonte du SI logistique": "Logistics IT overhaul",
    "Transports Valmont": "Valmont Transport",
    "Portail client B2B": "B2B customer portal",
    "Groupe Céleste Distribution": "Celeste Distribution Group",
    "Jumeau numérique des procédés": "Process digital twin",
    "Offre de maintenance prédictive": "Predictive maintenance offering",
    "Déploiement de l'ERP groupe": "Group ERP roll-out",
    "Certification ISO 9001 des filiales": "ISO 9001 certification of the subsidiaries",
    "Direction générale": "Executive management",
    "Orvane Industrie": "Orvane Industry",
    "Orvane Conseil & Numérique": "Orvane Consulting & Digital",
    "BU Énergie et procédés": "Energy and processes BU",
    "BU Transformation numérique": "Digital transformation BU",
    "Avant-projet": "Preliminary design",
    "Études d'exécution": "Detailed design",
    "Suivi de fabrication": "Manufacturing follow-up",
    "Mise en service": "Commissioning",
    "Procès-verbal de recette": "Acceptance certificate",
    "Campagne de mesures": "Measurement campaign",
    "Analyse et scénarios": "Analysis and scenarios",
    "Restitution au client": "Client debrief",
    "Remise du rapport": "Report delivery",
    "Cadrage et ateliers": "Scoping and workshops",
    "Recette client": "Client acceptance",
    "Mise en production": "Go-live",
    "Parcours de commande": "Ordering journey",
    "Espace documentaire": "Document area",
    "Accompagnement des utilisateurs": "User support",
    "État de l'art": "State of the art",
    "Prototype": "Prototype",
    "Essais sur site pilote": "Pilot site trials",
    "Décision : industrialiser": "Decision: industrialise",
    "Étude de marché": "Market study",
    "Démonstrateur": "Demonstrator",
    "Lancement commercial": "Commercial launch",
    "Choix de l'éditeur": "Vendor selection",
    "Paramétrage finance et achats": "Finance and purchasing configuration",
    "Bascule des deux filiales": "Cut-over of both subsidiaries",
    "Formation des équipes": "Team training",
    "Bascule de l'ERP": "ERP cut-over",
    "Cartographie des processus": "Process mapping",
    "Audit à blanc": "Mock audit",
    "Audit de certification": "Certification audit",
    # Retour sur investissement (lot SH, rc.21.1)
    "Ancien ERP et ressaisies supprimés": "Legacy ERP and re-keying removed",
    "Marge de l'offre de maintenance": "Margin of the maintenance offering",
    "€/an": "€/year",
    # Fonctions des personnes (lot SC, rc.21.1) : `app_user.title`, hors tables d'organisation
    "Directrice générale": "Chief executive officer",
    "Directeur du PMO": "PMO director",
    "Directeur administratif et financier": "Chief financial officer",
    "Directrice de la BU Énergie et procédés": "Head of the Energy and processes BU",
    "Chef de projet": "Project manager",
    "Consultante": "Consultant",
    "Responsable des achats, Hydris Énergie": "Purchasing manager, Hydris Energy",
    # Compléments de la démonstration (audit rc.24, B-05) : objectifs
    "Livrer à Hydris Énergie une unité de méthanisation clé en main, conforme au contrat de "
    "performance, et tenir la marge de l'affaire.": (
        "Deliver a turnkey biogas plant to Hydris Energy that meets the performance contract, "
        "and hold the margin on the job."
    ),
    "Identifier les gisements d'économie d'énergie de la laiterie et chiffrer trois scénarios "
    "de réduction.": (
        "Identify the dairy's energy-saving potential and cost three reduction scenarios."
    ),
    "Remplacer le système de gestion des transports de Valmont par une solution unique, sans "
    "interruption des tournées.": (
        "Replace Valmont's transport management system with a single solution, without "
        "interrupting deliveries."
    ),
    "Donner aux clients de Céleste Distribution un espace de commande et de suivi en ligne, "
    "pour réduire les appels au service client.": (
        "Give Celeste Distribution's customers an online ordering and tracking area, to reduce "
        "calls to customer service."
    ),
    "Valider sur un site pilote un jumeau numérique des procédés et décider de son "
    "industrialisation.": (
        "Validate a process digital twin on a pilot site and decide whether to industrialise it."
    ),
    "Lancer une offre de maintenance prédictive vendue en abonnement aux clients industriels "
    "du groupe.": (
        "Launch a predictive maintenance offering, sold by subscription to the group's "
        "industrial customers."
    ),
    "Unifier la finance et les achats des deux filiales sur un seul ERP et supprimer les "
    "ressaisies.": (
        "Bring the finance and purchasing of both subsidiaries onto a single ERP and remove "
        "re-keying."
    ),
    "Obtenir la certification ISO 9001 des deux filiales pour répondre aux exigences des "
    "grands donneurs d'ordre.": (
        "Obtain ISO 9001 certification for both subsidiaries to meet the requirements of major "
        "clients."
    ),
    # Plan pluriannuel
    "Revue de direction du plan stratégique": "Management review of the strategic plan",
    "Décision d'industrialisation du jumeau numérique": "Digital twin industrialisation decision",
    # Risques
    "Retard de livraison du digesteur par le fabricant": "Late delivery of the digester by the "
    "manufacturer",
    "Pénalités de retard au contrat et point hebdomadaire avec l'usine": (
        "Late-delivery penalties in the contract and a weekly check-in with the factory"
    ),
    "Dépassement du budget des études d'exécution": "Detailed design budget overrun",
    "Gel du périmètre technique avant la fin de l'été": "Freeze the technical scope before "
    "the end of summer",
    "Données de mesure incomplètes sur une ligne de production": (
        "Incomplete measurement data on a production line"
    ),
    "Campagne de mesures complémentaire de trois jours": "Three-day supplementary measurement "
    "campaign",
    "Perte de données lors de la reprise de l'historique des tournées": (
        "Data loss when migrating the delivery round history"
    ),
    "Reprise à blanc deux fois avant la bascule, avec contrôle par le client": (
        "Two dry-run migrations before cut-over, checked by the client"
    ),
    "Désaccord avec le client sur le périmètre de la recette": (
        "Disagreement with the client over the acceptance scope"
    ),
    "Cahier de recette signé avant le début du développement": (
        "Acceptance test plan signed before development starts"
    ),
    "Départ d'un développeur clé avant la mise en production": (
        "A key developer leaving before go-live"
    ),
    "Documentation et binômage sur les modules critiques": (
        "Documentation and pairing on the critical modules"
    ),
    "Charge d'accompagnement des utilisateurs sous-estimée": "User support workload underestimated",
    "Webinaires et guide de prise en main par client": "Webinars and a getting-started guide "
    "for each client",
    "Données du site pilote difficilement exploitables": "Pilot site data hard to use",
    "Nettoyage des historiques avec les équipes du site, avant les essais": (
        "Clean up the histories with the site teams before the trials"
    ),
    "Financement de l'industrialisation non confirmé": "Industrialisation funding not confirmed",
    "Présenter le dossier à la direction générale avant la décision": (
        "Present the case to executive management before the decision"
    ),
    "Marché plus étroit que prévu pour l'offre en abonnement": (
        "Market narrower than expected for the subscription offering"
    ),
    "Étude de marché auprès de dix clients avant tout développement": (
        "Market study with ten clients before any development"
    ),
    "Résistance au changement des équipes finance des deux filiales": (
        "Resistance to change in the finance teams of both subsidiaries"
    ),
    "Référents dans chaque filiale et formation avant la bascule": (
        "Champions in each subsidiary and training before cut-over"
    ),
    "Retard de paramétrage de la finance sur la date de bascule": (
        "Finance configuration running late against the cut-over date"
    ),
    "Renfort de l'éditeur sur le plan comptable commun": (
        "Extra vendor resources on the common chart of accounts"
    ),
    "Dépendance à l'éditeur pour les évolutions futures": "Dependence on the vendor for future "
    "changes",
    "Clauses de réversibilité et d'évolution négociées au contrat": (
        "Reversibility and change clauses negotiated in the contract"
    ),
    "Documentation des processus incomplète à l'audit de certification": (
        "Process documentation incomplete at the certification audit"
    ),
    "Audit à blanc trois mois avant l'audit réel": "Mock audit three months before the real one",
    # Météos récentes
    "Livraison du digesteur annoncée avec deux semaines de retard.": (
        "Digester delivery announced two weeks late."
    ),
    "Retard absorbé sur le suivi de fabrication ; marge à surveiller.": (
        "Delay absorbed during manufacturing follow-up; margin to watch."
    ),
    "Campagne de mesures terminée dans les délais.": "Measurement campaign finished on time.",
    "Analyse en cours, restitution au client confirmée pour la date prévue.": (
        "Analysis under way, client debrief confirmed for the planned date."
    ),
    "Ateliers de cadrage terminés, périmètre de recette encore discuté.": (
        "Scoping workshops finished, acceptance scope still under discussion."
    ),
    "Développement en retard et marge négative : plan de rattrapage présenté au client.": (
        "Development behind schedule and margin negative: recovery plan presented to the client."
    ),
    "Parcours de commande validé par le client.": "Ordering journey approved by the client.",
    "Espace documentaire en cours, aucun point bloquant.": (
        "Document area in progress, nothing blocking."
    ),
    "Prototype opérationnel, données du site pilote à fiabiliser.": (
        "Prototype working, pilot site data still to be made reliable."
    ),
    "Nettoyage des données plus long que prévu ; essais décalés de deux semaines.": (
        "Data clean-up taking longer than planned; trials pushed back two weeks."
    ),
    "Projet lancé, étude de marché en préparation.": "Project started, market study being "
    "prepared.",
    "Dix entretiens clients planifiés ; rien à signaler.": "Ten client interviews scheduled; "
    "nothing to report.",
    "Paramétrage de la finance entamé sur les deux filiales.": (
        "Finance configuration started on both subsidiaries."
    ),
    "Plan comptable commun en retard : renfort de l'éditeur demandé.": (
        "Common chart of accounts running late: extra vendor resources requested."
    ),
    "Cartographie des processus lancée dans les deux filiales.": (
        "Process mapping started in both subsidiaries."
    ),
    "Cartographie à moitié faite, audit à blanc prévu à l'automne.": (
        "Mapping half done, mock audit planned for the autumn."
    ),
    # Fournisseurs, marchés, budget, commandes
    "Service commercial": "Sales department",
    "Service clients": "Customer service",
    "Équipements et fabrication": "Equipment and manufacturing",
    "Ingénierie et suivi de chantier": "Engineering and site supervision",
    "Instrumentation de mesure": "Measurement instrumentation",
    "Mission d'analyse": "Analysis assignment",
    "Développement de la solution": "Solution development",
    "Recette et hébergement": "Acceptance testing and hosting",
    "Développement du portail": "Portal development",
    "Prototype et capteurs du site pilote": "Prototype and pilot site sensors",
    "Essais et exploitation du pilote": "Pilot trials and operation",
    "Étude de marché et lancement": "Market study and launch",
    "Licences et intégration": "Licences and integration",
    "Bascule et reprise des données": "Cut-over and data migration",
    "Support et maintenance de la première année": "First-year support and maintenance",
    "Cabinet d'accompagnement et audits": "Consultancy and audits",
    "Outil de gestion documentaire": "Document management tool",
    "Fabrication d'équipements de procédé": "Manufacture of process equipment",
    "Licences et intégration de l'ERP groupe": "Group ERP licences and integration",
    "Prestations de développement et de recette": "Development and acceptance testing services",
    "Digesteur et équipements de procédé": "Digester and process equipment",
    "Développement des modules de tournées": "Development of the delivery round modules",
    "Parcours de commande du portail": "Portal ordering journey",
    "Licences et intégration, tranche 1": "Licences and integration, tranche 1",
    "Formation des équipes finance": "Finance team training",
    # Demandes
    "Performance industrielle": "Industrial performance",
    "Digital": "Digital",
    "Qualité et conformité": "Quality and compliance",
    "Suivi en ligne des interventions pour les clients de maintenance": (
        "Online tracking of interventions for maintenance clients"
    ),
    "Les clients appellent le service pour connaître l'état d'une intervention ; aucun suivi "
    "n'est visible de leur côté.": (
        "Clients call the service to find out the status of an intervention; they have no "
        "tracking of their own."
    ),
    "Moins d'appels au service client et une meilleure image de l'offre de maintenance.": (
        "Fewer calls to customer service and a better image for the maintenance offering."
    ),
    "Capteurs de vibration sur les pompes du site pilote": "Vibration sensors on the pilot "
    "site pumps",
    "Le jumeau numérique manque de mesures sur les pompes pour détecter les dérives avant la "
    "panne.": ("The digital twin lacks pump measurements to detect drift before failure."),
    "Des données réelles pour l'offre de maintenance prédictive.": (
        "Real data for the predictive maintenance offering."
    ),
    "Outil de chiffrage des affaires partagé entre les deux filiales": (
        "Job costing tool shared by both subsidiaries"
    ),
    "Chaque filiale chiffre ses offres dans ses propres tableurs ; les marges ne sont pas "
    "comparables.": (
        "Each subsidiary prices its bids in its own spreadsheets; margins are not comparable."
    ),
    "Offres plus rapides à produire et marges comparables d'une affaire à l'autre.": (
        "Bids produced faster and margins comparable from one job to the next."
    ),
    "Les essais de procédé immobilisent le site pilote ; un jumeau numérique les réduirait.": (
        "Process trials tie up the pilot site; a digital twin would reduce them."
    ),
    "Moins d'essais physiques, des réglages optimisés avant l'installation chez le client.": (
        "Fewer physical trials, settings optimised before installation at the client."
    ),
    "Acceptée au comité de direction : devient le projet « Jumeau numérique des procédés ».": (
        "Accepted by the management committee: becomes the “Process digital twin” project."
    ),
    "Nouvel outil de gestion de la relation client": "New customer relationship management tool",
    "Les contacts clients sont répartis entre trois bases ; un outil commun serait plus fiable.": (
        "Client contacts are spread across three databases; a common tool would be more reliable."
    ),
    "Vision unique du portefeuille clients.": "A single view of the client portfolio.",
    "Refusée : le besoin sera couvert par le module commercial de l'ERP groupe.": (
        "Rejected: the need will be covered by the group ERP's sales module."
    ),
    "Certification ISO 14001 des sites industriels": "ISO 14001 certification of the "
    "industrial sites",
    "Plusieurs appels d'offres demandent désormais un management environnemental certifié.": (
        "Several calls for tender now require certified environmental management."
    ),
    "Accès à des appels d'offres aujourd'hui fermés, meilleure image auprès des clients.": (
        "Access to calls for tender that are closed today, and a better image with clients."
    ),
    "En attente : à reprendre quand la certification ISO 9001 sera obtenue.": (
        "On hold: to be taken up again once ISO 9001 certification is obtained."
    ),
    # Bénéfices
    "Production de biogaz conforme au contrat": "Biogas output meeting the contract",
    "Biogaz produit": "Biogas produced",
    "Économies d'énergie identifiées pour le client": "Energy savings identified for the client",
    "Consommation évitée": "Consumption avoided",
    "Tournées planifiées sans ressaisie": "Delivery rounds planned without re-keying",
    "Part des tournées planifiées automatiquement": "Share of rounds planned automatically",
    "Moins d'appels au service client": "Fewer calls to customer service",
    "Appels hebdomadaires de suivi de commande": "Weekly order-tracking calls",
    "appels": "calls",
    "Réduction des essais physiques sur le site pilote": "Fewer physical trials on the pilot site",
    "Essais physiques par an": "Physical trials per year",
    "essais": "trials",
    "Accès aux appels d'offres exigeant la certification": (
        "Access to calls for tender requiring certification"
    ),
    "Filiales certifiées": "Certified subsidiaries",
    "filiales": "subsidiaries",
    # Séances
    "Copil · Déploiement de l'ERP groupe": "Steering committee · Group ERP roll-out",
    "Siège, salle du comité": "Head office, committee room",
    "Météo et avancement": "Weather and progress",
    "Budget : prévu et engagé": "Budget: planned and committed",
    "Date de bascule des deux filiales": "Cut-over date for both subsidiaries",
    "Le paramétrage de la finance avance mais le plan comptable commun a pris du retard. Le "
    "comité demande un renfort de l'éditeur et maintient la bascule.": (
        "Finance configuration is progressing but the common chart of accounts has fallen "
        "behind. The committee asks for extra vendor resources and keeps the cut-over date."
    ),
    "Paramétrage finance et achats : 75 % réalisé, plan comptable commun à finir.": (
        "Finance and purchasing configuration: 75% done, common chart of accounts to finish."
    ),
    "Formation des équipes finance à planifier avant la bascule.": (
        "Finance team training to be scheduled before cut-over."
    ),
    "La bascule des deux filiales est maintenue à la date prévue, avec un renfort de "
    "l'éditeur sur le plan comptable.": (
        "The cut-over of both subsidiaries is kept to the planned date, with extra vendor "
        "resources on the chart of accounts."
    ),
    "Obtenir le renfort de l'éditeur sur le plan comptable": (
        "Obtain extra vendor resources on the chart of accounts"
    ),
    "Planifier la formation des équipes finance": "Schedule the finance team training",
    "Comité de projet · Unité de méthanisation": "Project committee · Biogas plant",
    "Visio": "Video call",
    "Retard du digesteur et marge de l'affaire": "Digester delay and margin on the job",
    "Plan de rattrapage du suivi de fabrication": "Recovery plan for manufacturing follow-up",
    # Portail client B2B en Scrum (0.1.3)
    "Amorçage": "Kick-off",
    "Ateliers avec les acheteurs de Céleste Distribution, maquettes du parcours de commande, "
    "socle technique et intégration à l'ERP du client.": (
        "Workshops with the client's buyers, ordering journey mock-ups, technical "
        "foundation and integration with the client's ERP."
    ),
    "Catalogue et première commande": "Catalogue and first order",
    "Commande récurrente et validation par l'acheteur": "Recurring orders and buyer approval",
    "Suivi des livraisons": "Delivery tracking",
    "Espace documentaire et ouverture aux premiers clients": (
        "Document area and opening to the first customers"
    ),
    "Comptes et droits des clients": "Customer accounts and permissions",
    "Démonstration au client": "Client demo",
    "Ouverture aux premiers clients": "Opening to the first customers",
    "Mise en service du portail": "Portal go-live",
    "Commande en ligne": "Online ordering",
    "Comptes et droits": "Accounts and permissions",
    "Consulter le catalogue avec les prix du contrat": "Browse the catalogue at contract prices",
    "Rechercher un article par référence": "Search for an item by reference",
    "Passer une première commande depuis le panier": "Place a first order from the basket",
    "Recevoir la confirmation de commande par courriel": "Receive the order confirmation by email",
    "Enregistrer une commande récurrente": "Save a recurring order",
    "Valider une commande au-delà du plafond de l'acheteur": (
        "Approve an order above the buyer's limit"
    ),
    "Importer une commande depuis un fichier": "Import an order from a file",
    "Suivre l'état de ma livraison": "Track my delivery",
    "Être prévenu d'un retard d'expédition": "Be warned of a shipping delay",
    "Lien de suivi du transporteur": "Carrier tracking link",
    "Signaler un écart à la livraison": "Report a delivery discrepancy",
    "Télécharger mes factures": "Download my invoices",
    "Consulter les fiches techniques des produits": "View product data sheets",
    "Retrouver les certificats de conformité d'un lot": (
        "Find the certificates of conformity for a batch"
    ),
    "Recommander depuis une commande passée": "Reorder from a past order",
    "Gérer les acheteurs de mon entreprise": "Manage my company's buyers",
    "Fixer un plafond de commande par acheteur": "Set an order limit per buyer",
    "Connexion unique avec l'annuaire du client": "Single sign-on with the client's directory",
    "Exporter mes achats de l'année": "Export my purchases for the year",
    "Version mobile du suivi des livraisons": "Mobile version of delivery tracking",
    "Lire les certificats dans la GED du client": (
        "Read the certificates from the client's document management system"
    ),
    "Rattacher chaque certificat à son numéro de lot": "Link each certificate to its batch number",
    "Cas d'un lot sans certificat": "Case of a batch without a certificate",
    "Recette avec un acheteur de Céleste Distribution": (
        "Acceptance test with one of the client's buyers"
    ),
    "La démonstration au client en fin de sprint": "The client demo at the end of each sprint",
    "Les acheteurs présents à l'affinage du backlog": "Buyers attending backlog refinement",
    "Les demandes du client ajoutées en cours de sprint": "Client requests added mid-sprint",
    "Tester l'intégration à l'ERP du client à chaque story": (
        "Test the client ERP integration with every story"
    ),
}


# 0.1.12 (N30) : restes de français relevés à l'audit du 12 novembre
EN.update(
    {
        "Plan de référence initial": "Initial baseline",
        "La valeur pour l'usager est écrite (en tant que…, je veux…, afin de…)": (
            "The user value is written down (as a…, I want…, so that…)"
        ),
        "Les critères d'acceptation sont connus": "The acceptance criteria are known",
        "La story est estimée en points": "The story is estimated in points",
        "Ses dépendances sont levées ou connues": "Its dependencies are cleared or known",
        "Développée et relue": "Developed and reviewed",
        "Tests écrits et passés": "Tests written and passed",
        "Recette faite par le responsable du besoin": "Acceptance done by the business owner",
        "Documentation et aide à jour": "Documentation and help up to date",
    }
)

# 1.2.0 (vérification de la 0.8.3, tri du 16/12) : critères de priorisation des demandes, nom et
# description, repris aussi dans chaque notation (`criterion_name`)
EN.update(
    {
        "Valeur pour les clients": "Value for customers",
        "Bénéfice pour les clients, les équipes ou la direction": (
            "Benefit for customers, teams or management"
        ),
        "Obligation ou urgence": "Obligation or urgency",
        "Échéance légale, sécurité, continuité de service": (
            "Legal deadline, safety, continuity of service"
        ),
        "Alignement stratégique": "Strategic alignment",
        "Cohérence avec le plan stratégique et les schémas directeurs": (
            "Consistency with the strategic plan and master plans"
        ),
        "Risque à ne rien faire": "Risk of doing nothing",
        "Conséquences si le besoin n'est pas traité": "Consequences if the need is not addressed",
        "Facilité de mise en œuvre": "Ease of implementation",
        "5 : simple et peu coûteux ; 0 : lourd et incertain": (
            "5: simple and cheap; 0: heavy and uncertain"
        ),
    }
)

# 0.3.1 (E28, E26, N29) : rétrospective du Sprint 3 et dépôt de code du portail. Les titres du
# dépôt portent la référence de la tâche entre parenthèses : seule la tête est traduite
EN.update(
    {
        "Ajouter le contrôle de l’ERP à la définition du fini": (
            "Add the ERP check to the definition of done"
        ),
        "Réserver une demi-journée d’affinage avec les acheteurs avant chaque sprint": (
            "Set aside half a day of refinement with the buyers before each sprint"
        ),
        "Sprint utile : la démonstration au client en fin de sprint reste notre meilleur ancrage. "
        "À corriger : les demandes ajoutées en cours de sprint, et l'intégration à l'ERP à tester "
        "à chaque story. Deux actions décidées, reprises au prochain affinage.": (
            "A useful sprint: the client demo at the end of each sprint remains our best anchor. "
            "To fix: requests added mid-sprint, and the ERP integration to test with every story. "
            "Two actions decided, picked up at the next refinement."
        ),
        "Parcours de commande récurrente": "Recurring order flow",
        "Plafond d'achat affiché en TTC": "Purchase ceiling shown including VAT",
        "Téléchargement des factures PDF": "PDF invoice download",
        "Fiches techniques : lecture dans la GED": "Technical sheets: reading from the DMS",
        "Certificat introuvable pour un lot ancien": "Certificate not found for an old batch",
    }
)

# Programme « Autonomie numérique » (#389) : ses textes sont écrits avec leur anglais
from demo.seed_company_autonomy import EN as _AUTONOMY  # noqa: E402

for _fr, _en in _AUTONOMY.items():
    EN.setdefault(_fr, _en)

# Programme « Services en ligne » (0.6.6)
from demo.seed_company_scale import EN as _SCALE  # noqa: E402

for _fr, _en in _SCALE.items():
    EN.setdefault(_fr, _en)


def retranslate_demo(session: Session) -> None:
    """Démo anglaise déjà en place : reporte les traductions ajoutées depuis sa création (N30).
    Idempotente : ne s'applique que si une valeur connue est encore en français."""
    from app.models import Baseline, Tenant

    tenant = session.scalar(select(Tenant).where(Tenant.name == NAME))
    if tenant is None:
        return
    if session.scalar(
        select(Baseline.id).where(
            Baseline.tenant_id == tenant.id, Baseline.reason == "Plan de référence initial"
        )
    ):
        translate_tenant(session, tenant.id)


def _translate(value):
    if isinstance(value, str):
        return EN.get(value, value)
    if isinstance(value, list):
        return [_translate(v) for v in value]
    if isinstance(value, dict):
        return {k: _translate(v) for k, v in value.items()}
    return value


def translate_tenant(session: Session, tenant_id: uuid.UUID) -> None:
    """Traduit les textes de toutes les lignes de l'organisation (tables à `tenant_id`)."""
    from app.core.db import Base
    from app.models import (
        Meeting,
        MeetingNote,
        Request,
        RequestEvent,
        RetroItem,
        Sprint,
        Tenant,
    )

    session.flush()
    for mapper in Base.registry.mappers:
        table = mapper.local_table
        key = table.c.get("tenant_id")
        if mapper.class_ is Tenant:
            key = table.c.id
        if key is None:
            continue
        cols = [
            c for c in table.c if isinstance(c.type, (String, Text, JSON)) and not c.primary_key
        ]
        if not cols:
            continue
        pk = list(table.primary_key.columns)
        for row in session.execute(select(table).where(key == tenant_id)).mappings():
            changes = {c.name: _translate(row[c.name]) for c in cols if row[c.name] is not None}
            changes = {k: v for k, v in changes.items() if v != row[k]}
            if changes:
                session.execute(
                    update(table).where(*(c == row[c.name] for c in pk)).values(**changes)
                )
    # Notes de séance : sans tenant_id, rattachées à une séance de l'organisation
    for note in session.scalars(
        select(MeetingNote).where(
            MeetingNote.meeting_id.in_(select(Meeting.id).where(Meeting.tenant_id == tenant_id))
        )
    ):
        note.text = _translate(note.text)
    # Rétrospectives : sans tenant_id, rattachées à un sprint de l'organisation
    for item in session.scalars(
        select(RetroItem).where(
            RetroItem.sprint_id.in_(select(Sprint.id).where(Sprint.tenant_id == tenant_id))
        )
    ):
        item.text = _translate(item.text)
    # Dépôt de code (0.3.1) : « titre (T-45) », la référence reste telle quelle
    from app.models import CodeRef

    for ref in session.scalars(select(CodeRef).where(CodeRef.tenant_id == tenant_id)):
        cited = re.search(r" \((T-\d+|SL-[0-9A-F]{8})\)$", ref.title)
        head = ref.title[: cited.start()] if cited else ref.title
        ref.title = _translate(head) + (cited.group(0) if cited else "")
    # Fil des demandes : sans tenant_id, le motif de décision y est repris (0.2.1, L3)
    for event in session.scalars(
        select(RequestEvent).where(
            RequestEvent.request_id.in_(select(Request.id).where(Request.tenant_id == tenant_id))
        )
    ):
        event.comment = _translate(event.comment)
    session.flush()
    translate_people(session, tenant_id)
    session.expire_all()


def translate_people(session: Session, tenant_id: uuid.UUID) -> None:
    """Fonctions des personnes (lot SC, rc.21.1). `app_user` n'a pas de `tenant_id` : on ne
    traduit que les comptes qui n'appartiennent qu'à cette organisation (ceux de sa graine, à
    domaine propre), jamais une personne partagée avec une organisation française."""
    from app.models import Membership, User

    members = select(Membership.user_id).where(Membership.tenant_id == tenant_id)
    elsewhere = select(Membership.user_id).where(Membership.tenant_id != tenant_id)
    for user in session.scalars(
        select(User).where(User.id.in_(members), User.id.not_in(elsewhere))
    ):
        if user.title and EN.get(user.title, user.title) != user.title:
            user.title = EN[user.title]
    session.flush()


def load_dataset(session: Session, tenant: Tenant, domain: str) -> None:
    """Jeu d'exemple « Entreprise (anglais) » d'un essai (app/organisation/sample_data.py) : l'ETI
    en anglais."""
    from demo.seed_company import seed_company_demo

    seed_company_demo(session, domain=domain, tenant=tenant, en=True)
