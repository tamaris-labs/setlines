# ruff: noqa: E501
"""Textes développés des deux démonstrations de l'ETI Orvane (0.2.6) : française et anglaise.

Entreprise fictive. Le texte d'origine reste en tête ; on ajoute contexte, enjeux, bénéfices et
sources publiques. Aucun chiffre, aucune date ni aucun montant nouveau."""

from demo.seed_enrich import (
    ANSSI,
    CYBERMAL,
    DATA_ACT,
    DINUM,
    EED,
    GDPR,
    NIS2_EU,
    OPERAT,
    SAUVEGARDES,
    SUITE_TERR,
    Entry,
)

# Mêmes adresses, libellés anglais
E_NIS2_TEXT = ("NIS 2 Directive (EU) 2022/2555", NIS2_EU[1])
E_GDPR = ("General Data Protection Regulation", GDPR[1])
E_DATA = ("EU Data Act", DATA_ACT[1])
E_EED = ("EU Energy Efficiency Directive", EED[1])
E_ANSSI = ("ANSSI, French national cybersecurity agency", ANSSI[1])
E_BACKUP = ("Cybermalveillance.gouv.fr: managing backups", SAUVEGARDES[1])
E_CYBER = ("Cybermalveillance.gouv.fr", CYBERMAL[1])
E_DINUM = ("French State digital directorate (DINUM)", DINUM[1])
E_SUITE = ("La Suite territoriale (ANCT)", SUITE_TERR[1])
E_OPERAT = ("OPERAT, ADEME platform for energy monitoring of buildings", OPERAT[1])

FR_PROJECTS: dict[str, Entry] = {
    "Audit énergétique d'un site industriel": (
        None,
        "Un client laitier veut connaître ses consommations réelles par atelier avant d'investir ; le site n'a que des relevés globaux de compteurs.",
        "Mesurer sans arrêter la production, distinguer ce qui relève du procédé et ce qui relève du bâtiment, et chiffrer chaque scénario avec des hypothèses partagées.",
        "Un plan d'actions classé par retour sur investissement, utilisable par le client pour ses décisions et pour ses obligations de suivi énergétique.",
        [OPERAT, EED],
    ),
    "Autonomie numérique": (
        None,
        "Plusieurs clients du secteur de l'énergie ajoutent des clauses de souveraineté à leurs marchés ; le groupe dépend d'un seul fournisseur pour presque tout son poste de travail.",
        "Réduire cette dépendance sans compromettre la production ni les engagements de service, en commençant par les identités et en finissant par les postes.",
        "Des réponses crédibles aux appels d'offres sensibles, un risque de concentration réduit et des coûts mieux maîtrisés sur la durée.",
        [E_SUITE, DATA_ACT],
    ),
    "Certification ISO 9001 des filiales": (
        None,
        "Plusieurs grands donneurs d'ordre demandent un système qualité certifié pour référencer un fournisseur ; chaque filiale a ses propres pratiques.",
        "Harmoniser les processus sans les alourdir, former les équipes et passer l'audit de certification dans le calendrier.",
        "L'accès à des appels d'offres, des processus partagés entre filiales et moins de non-conformités récurrentes.",
        [],
    ),
    "Connexion unique et annuaire": (
        None,
        "Chaque personne a plusieurs comptes et l'annuaire dépend d'un service du fournisseur principal ; les départs sont traités à la main.",
        "Faire de l'annuaire la référence des arrivées, des départs et des droits, avant que les autres projets du programme ne s'y raccordent.",
        "Un accès simple, un second facteur généralisé et un contrôle des droits qui tient en une page.",
        [NIS2_EU, ANSSI],
    ),
    "Déploiement de l'ERP groupe": (
        None,
        "Les deux filiales tiennent leur comptabilité et leurs achats dans des outils distincts ; les écritures sont ressaisies à chaque clôture.",
        "Reprendre l'historique sans perte, former les utilisateurs et tenir la clôture comptable pendant la bascule.",
        "Une clôture plus rapide, des achats suivis de la commande au paiement et des comptes consolidés sans ressaisie.",
        [GDPR],
    ),
    "Espaces SharePoint et extranets clients": (
        None,
        "Des espaces ont été ouverts au fil des projets, avec des accès pour des clients et des sous-traitants, sans règle de fermeture.",
        "Savoir ce qui est stocké, qui y accède et ce qui doit rester accessible aux clients, avant de migrer ou de fermer.",
        "Un périmètre réduit, des accès externes maîtrisés et des échanges avec les clients qui restent simples.",
        [ANSSI, SUITE_TERR],
    ),
    "Fichiers partagés et messagerie instantanée": (
        None,
        "Les fichiers sont répartis entre des lecteurs réseau, des espaces personnels en ligne et des pièces jointes ; les équipes de projet cherchent la bonne version.",
        "Offrir un outil simple, hébergé en Europe, avec des droits compréhensibles, un accès pour les clients invités et une sauvegarde qui fonctionne.",
        "Un seul endroit par document, l'édition à plusieurs et moins de courriels volumineux.",
        [SAUVEGARDES, SUITE_TERR],
    ),
    "Hébergement hors cloud Microsoft": (
        None,
        "Les machines virtuelles, les bases de données et les sauvegardes sont hébergées chez un fournisseur extra-européen, ce qui pèse dans les réponses aux clients sensibles.",
        "Migrer sans interrompre les applications de production, garder un niveau de sécurité au moins équivalent et former l'équipe.",
        "Des données hébergées sous droit européen, des sauvegardes testées et des coûts plus prévisibles.",
        [ANSSI, DATA_ACT],
    ),
    "Jumeau numérique des procédés": (
        None,
        "Les essais de procédé immobilisent le site pilote, parfois pour des variations de réglage mineures.",
        "Disposer de mesures fiables, valider le modèle contre la réalité et décider avec des critères écrits s'il vaut la peine d'être industrialisé.",
        "Moins d'essais physiques, des réglages optimisés avant installation chez le client et un nouvel argument commercial.",
        [DINUM],
    ),
    "Messagerie et agendas": (
        None,
        "La messagerie est hébergée dans le cloud du fournisseur principal ; le contrat et les conditions changent, et les clients sensibles interrogent le groupe.",
        "Basculer par vagues sans perdre de courriels ni de rendez-vous, et reprendre les agendas partagés et les boîtes de service.",
        "Une messagerie hébergée en Europe, un coût maîtrisé et moins de dépendance.",
        [CYBERMAL, SUITE_TERR],
    ),
    "Offre de maintenance prédictive": (
        None,
        "Les clients industriels demandent de prévenir les pannes plutôt que de les réparer ; le groupe a l'expertise mais aucune offre packagée.",
        "Définir ce qui est promis et mesuré, fixer un prix d'abonnement et organiser l'astreinte.",
        "Un revenu récurrent, des interventions programmées et une relation durable avec les clients.",
        [DATA_ACT],
    ),
    "Portail client B2B": (
        None,
        "Les clients de distribution passent leurs commandes et demandent leur suivi par téléphone et courriel auprès du service client.",
        "Offrir un parcours simple, garder les droits par client, protéger les données et suivre ce qui est réellement utilisé, par sprints.",
        "Des commandes en ligne, un suivi visible et des appels en moins.",
        [GDPR],
    ),
    "Poste de travail Linux": (
        None,
        "Une part des postes bureautiques n'exécute que des outils courants ; les stations de calcul et de dessin ont des contraintes logicielles fortes.",
        "Choisir le périmètre sans toucher aux stations spécialisées et accompagner les utilisateurs.",
        "Des postes gardés plus longtemps et moins de licences.",
        [SUITE_TERR],
    ),
    "Refonte du SI logistique": (
        None,
        "Le système de gestion des transports de Valmont est ancien et connaît des pannes en période de pointe ; il faut le remplacer sans arrêter les tournées.",
        "Faire cohabiter l'ancien et le nouveau pendant la bascule, former les exploitants et reprendre les interfaces avec les clients.",
        "Des tournées mieux planifiées, des informations de livraison fiables et un outil évolutif.",
        [GDPR, NIS2_EU],
    ),
    "Suite bureautique": (
        None,
        "La suite bureautique actuelle est liée au contrat de messagerie ; les solutions libres couvrent la majorité des usages.",
        "Garder la compatibilité avec les clients qui imposent Office et former les équipes.",
        "Des formats ouverts, des licences en baisse et un changement progressif.",
        [SUITE_TERR, DINUM],
    ),
    "Unité de méthanisation": (
        None,
        "Hydris Énergie a commandé une unité clé en main, avec un contrat de performance : la production et la disponibilité sont engagées.",
        "Tenir les délais de chantier et la marge de l'affaire, qualifier les sous-traitants et documenter la mise en service.",
        "Une unité conforme à ce qui a été promis et un dossier de référence pour les affaires suivantes.",
        [EED],
    ),
    "Visioconférence et téléphonie": (
        None,
        "Les réunions à distance et la téléphonie s'appuient sur des services qui ne sont pas maîtrisés par le groupe.",
        "Choisir des outils français, porter les numéros sans coupure et former les équipes.",
        "Des échanges avec les clients sans dépendre d'un service extra-européen.",
        [SUITE_TERR, ANSSI],
    ),
    # Programme Agile à l'échelle (0.6.6) : « Services en ligne » et ses équipes
    "Services en ligne": (
        None,
        "Les clients du groupe passent encore par le courriel et le téléphone pour leurs demandes, leurs paiements et leurs contrats ; cinq projets avancent en parallèle pour ouvrir un espace client unique.",
        "Faire avancer trois équipes Scrum, une équipe Kanban et un chantier d'infrastructure au même rythme, sans additionner des points qui ne se comparent pas.",
        "Un espace client ouvert par étapes, des équipes qui livrent ensemble à chaque incrément et un comité qui voit l'avancement sur une seule page.",
        [DINUM, GDPR],
    ),
    "Équipe Démarches": (
        None,
        "Les demandes de service arrivent par courriel avec des pièces manquantes une fois sur trois.",
        "Des formulaires guidés, des pièces vérifiées à la saisie et un suivi visible du client.",
        "Moins de relances, des demandes complètes dès le dépôt et un délai de traitement raccourci.",
        [DINUM],
    ),
    "Équipe Paiement": (
        None,
        "Les factures se règlent par virement, avec des rapprochements faits à la main.",
        "Un paiement en ligne sûr, des reçus automatiques et un rapprochement comptable sans ressaisie.",
        "Des encaissements plus rapides et moins d'écarts en fin de mois.",
        [ANSSI, GDPR],
    ),
    "Équipe Portail": (
        None,
        "Chaque service a son propre accès client, avec des identifiants différents.",
        "Un portail unique, une connexion unique et une navigation accessible.",
        "Un point d'entrée unique pour les clients et moins de demandes d'assistance à la connexion.",
        [DINUM],
    ),
    "Équipe Support": (
        None,
        "Les demandes d'assistance arrivent en continu et ne se planifient pas par sprint.",
        "Un flux tiré, des limites d'en-cours et des réponses dans les délais promis.",
        "Un support qui suit le programme sans bloquer les équipes de développement.",
        [CYBERMAL],
    ),
    "Câblage des sites": (
        None,
        "Trois agences doivent être recâblées pour accueillir les nouveaux postes du portail.",
        "Un chantier à jalons, coordonné avec les livraisons des équipes sans suivre leur cadence.",
        "Des sites prêts à la date de recette, sans interruption de service.",
        [ANSSI],
    ),
}

FR_REQUESTS: dict[str, Entry] = {
    "Suivi en ligne des interventions pour les clients de maintenance": (
        None,
        "Les clients appellent le service pour connaître l'avancement d'une intervention ; le service dispose de l'information mais ne la partage pas.",
        "Exposer un statut fiable sans ouvrir plus de données qu'il ne faut, client par client.",
        "Moins d'appels et une image plus professionnelle de l'offre de maintenance.",
        [GDPR],
    ),
    "Capteurs de vibration sur les pompes du site pilote": (
        None,
        "Le jumeau numérique ne dispose pas de mesures sur les pompes ; les dérives ne sont vues qu'à la panne.",
        "Choisir des capteurs adaptés, les raccorder au réseau industriel et protéger ce réseau.",
        "Des données réelles pour l'offre de maintenance prédictive.",
        [ANSSI],
    ),
    "Outil de chiffrage des affaires partagé entre les deux filiales": (
        None,
        "Chaque filiale chiffre ses offres dans ses propres tableurs, avec des méthodes différentes.",
        "Se mettre d'accord sur une méthode commune sans perdre la connaissance de chaque métier.",
        "Des offres plus rapides et des marges comparables d'une affaire à l'autre.",
        [],
    ),
    "Jumeau numérique des procédés": (
        None,
        "La demande a été acceptée et a donné le projet du même nom : un modèle du procédé qui évite d'immobiliser le site pilote.",
        "Valider le modèle avant d'en tirer des décisions de réglage.",
        "Moins d'essais physiques et des réglages optimisés avant installation.",
        [],
    ),
    "Nouvel outil de gestion de la relation client": (
        None,
        "Les contacts sont répartis entre trois bases ; la demande propose un outil commun. Elle a été refusée dans le cadre actuel du portefeuille.",
        "Peser le gain attendu contre le coût d'intégration et de reprise des données.",
        "La question pourra être reposée avec un périmètre réduit.",
        [GDPR],
    ),
    "Certification ISO 14001 des sites industriels": (
        None,
        "Plusieurs appels d'offres demandent désormais un management environnemental certifié ; la demande est en attente.",
        "Choisir le moment de la démarche selon la charge des équipes et les appels d'offres visés.",
        "Accès à des appels d'offres aujourd'hui fermés et meilleure image auprès des clients.",
        [EED],
    ),
}

EN_PROJECTS: dict[str, Entry] = {
    "Energy audit of an industrial site": (
        None,
        "A dairy client wants to know its real consumption by workshop before investing; the site only has overall meter readings.",
        "Measure without stopping production, tell process from building, and cost each scenario on shared assumptions.",
        "An action plan ranked by return on investment that the client can use for its decisions and its energy-reporting duties.",
        [("OPERAT, ADEME platform for energy monitoring of buildings", OPERAT[1]), E_EED],
    ),
    "Digital autonomy": (
        None,
        "Several energy clients now add sovereignty clauses to their contracts; the group relies on a single supplier for almost its whole workstation.",
        "Reduce that dependence without hurting production or service commitments, starting with identities and ending with workstations.",
        "Credible answers to sensitive tenders, a lower concentration risk and better-controlled costs over time.",
        [E_SUITE, E_DATA],
    ),
    "ISO 9001 certification of the subsidiaries": (
        None,
        "Several major clients ask for a certified quality system before listing a supplier; each subsidiary has its own practices.",
        "Align processes without making them heavier, train the teams and pass the certification audit on schedule.",
        "Access to tenders, processes shared between subsidiaries and fewer recurring non-conformities.",
        [],
    ),
    "Single sign-on and directory": (
        None,
        "Each person has several accounts and the directory depends on a service of the main supplier; departures are handled by hand.",
        "Make the directory the reference for arrivals, departures and rights before the programme's other projects connect to it.",
        "Simple access, two-factor authentication everywhere and rights review that fits on one page.",
        [E_NIS2_TEXT, E_ANSSI],
    ),
    "Group ERP roll-out": (
        None,
        "The two subsidiaries keep their accounting and purchasing in separate tools; entries are re-keyed at every closing.",
        "Carry over history without loss, train users and hold the accounting close during the switch.",
        "A faster close, purchasing followed from order to payment and consolidated accounts without re-keying.",
        [E_GDPR],
    ),
    "SharePoint sites and client extranets": (
        None,
        "Sites were opened project after project, with access for clients and subcontractors, and no closing rule.",
        "Know what is stored, who can reach it and what must stay available to clients, before migrating or closing.",
        "A smaller footprint, controlled external access and client exchanges that stay simple.",
        [E_ANSSI, E_SUITE],
    ),
    "Shared files and instant messaging": (
        None,
        "Files are spread across network drives, personal online storage and attachments; project teams look for the right version.",
        "Offer a simple tool hosted in Europe, with understandable rights, guest access for clients and a backup that works.",
        "One place per document, co-editing and fewer heavy emails.",
        [E_BACKUP, E_SUITE],
    ),
    "Hosting outside the Microsoft cloud": (
        None,
        "Virtual machines, databases and backups sit with a non-European provider, which weighs on answers to sensitive clients.",
        "Migrate without interrupting production applications, keep security at least equivalent and train the team.",
        "Data hosted under European law, tested backups and more predictable costs.",
        [E_ANSSI, E_DATA],
    ),
    "Process digital twin": (
        None,
        "Process trials tie up the pilot site, sometimes for minor setting changes.",
        "Get reliable measurements, validate the model against reality and decide on written criteria whether it is worth industrialising.",
        "Fewer physical trials, settings optimised before installation at the client and a new sales argument.",
        [E_DINUM],
    ),
    "Email and calendars": (
        None,
        "Email is hosted in the main supplier's cloud; the contract and terms change, and sensitive clients ask questions.",
        "Switch in waves without losing emails or appointments, and carry over shared calendars and service mailboxes.",
        "Email hosted in Europe, a controlled cost and less dependence.",
        [E_CYBER, E_SUITE],
    ),
    "Predictive maintenance offering": (
        None,
        "Industrial clients want failures prevented rather than repaired; the group has the expertise but no packaged offer.",
        "Define what is promised and measured, set a subscription price and organise on-call cover.",
        "Recurring revenue, planned interventions and a lasting relationship with clients.",
        [E_DATA],
    ),
    "B2B customer portal": (
        None,
        "Distribution customers place orders and ask for status by phone and email with customer service.",
        "Offer a simple journey, keep rights by customer, protect data and track what is actually used, sprint by sprint.",
        "Online ordering, visible tracking and fewer calls.",
        [E_GDPR],
    ),
    "Linux workstation": (
        None,
        "A share of office workstations only run common tools; computing and drafting workstations have strong software constraints.",
        "Choose the scope without touching the specialist workstations and support users.",
        "Workstations kept longer and fewer licences.",
        [E_SUITE],
    ),
    "Logistics IT overhaul": (
        None,
        "Valmont's transport management system is old and fails at peak times; it must be replaced without stopping deliveries.",
        "Run old and new side by side during the switch, train dispatchers and rebuild the client interfaces.",
        "Better-planned rounds, reliable delivery information and a system that can evolve.",
        [E_GDPR, E_NIS2_TEXT],
    ),
    "Office suite": (
        None,
        "The current office suite is tied to the email contract; open solutions cover most uses.",
        "Stay compatible with clients that require Office and train the teams.",
        "Open formats, lower licence costs and a gradual change.",
        [E_SUITE, E_DINUM],
    ),
    "Biogas plant": (
        None,
        "Hydris Energy ordered a turnkey plant under a performance contract: output and availability are committed.",
        "Hold the site schedule and the margin, qualify subcontractors and document commissioning.",
        "A plant that matches what was promised and a reference file for later jobs.",
        [E_EED],
    ),
    "Video conferencing and telephony": (
        None,
        "Remote meetings and telephony rely on services the group does not control.",
        "Choose French tools, port numbers without a break and train the teams.",
        "Exchanges with clients without depending on a non-European service.",
        [E_SUITE, E_ANSSI],
    ),
    # Agile at scale programme (0.6.6): "Online services" and its teams
    "Online services": (
        None,
        "The group's customers still use email and phone for their requests, payments and contracts; five projects move in parallel to open a single customer area.",
        "Keep three Scrum teams, a Kanban team and an infrastructure project on the same rhythm, without adding up points that cannot be compared.",
        "A customer area opened in stages, teams that deliver together at each increment and a committee that sees progress on a single page.",
        [E_DINUM, E_GDPR],
    ),
    "Procedures team": (
        None,
        "Service requests arrive by email with missing documents one time in three.",
        "Guided forms, documents checked on entry and tracking visible to the customer.",
        "Fewer reminders, complete requests from the start and a shorter processing time.",
        [E_DINUM],
    ),
    "Payment team": (
        None,
        "Invoices are paid by bank transfer, with reconciliations done by hand.",
        "Secure online payment, automatic receipts and accounting reconciliation without re-entry.",
        "Faster collection and fewer discrepancies at month end.",
        [E_ANSSI, E_GDPR],
    ),
    "Portal team": (
        None,
        "Each department has its own customer access, with different logins.",
        "A single portal, a single sign-in and accessible navigation.",
        "A single entry point for customers and fewer sign-in support requests.",
        [E_DINUM],
    ),
    "Support team": (
        None,
        "Support requests arrive continuously and cannot be planned by sprint.",
        "A pull flow, work-in-progress limits and answers within the promised times.",
        "Support that follows the programme without blocking the development teams.",
        [E_CYBER],
    ),
    "Site cabling": (
        None,
        "Three branches must be recabled to host the new portal workstations.",
        "A milestone-driven project, coordinated with the teams' deliveries without following their cadence.",
        "Sites ready on the acceptance date, without service interruption.",
        [E_ANSSI],
    ),
}

EN_REQUESTS: dict[str, Entry] = {
    "Online tracking of interventions for maintenance clients": (
        None,
        "Clients call the service to learn how an intervention is going; the service has the information but does not share it.",
        "Expose a reliable status without opening more data than needed, client by client.",
        "Fewer calls and a more professional image for the maintenance offering.",
        [E_GDPR],
    ),
    "Vibration sensors on the pilot site pumps": (
        None,
        "The digital twin has no pump measurements; drift is only seen at failure.",
        "Choose suitable sensors, connect them to the industrial network and protect that network.",
        "Real data for the predictive maintenance offering.",
        [E_ANSSI],
    ),
    "Job costing tool shared by both subsidiaries": (
        None,
        "Each subsidiary prices its bids in its own spreadsheets, with different methods.",
        "Agree a common method without losing each trade's know-how.",
        "Faster bids and margins comparable from one job to the next.",
        [],
    ),
    "Process digital twin": (
        None,
        "The request was accepted and became the project of the same name: a process model that avoids tying up the pilot site.",
        "Validate the model before taking setting decisions from it.",
        "Fewer physical trials and settings optimised before installation.",
        [],
    ),
    "New customer relationship management tool": (
        None,
        "Contacts are spread across three databases; the request proposed a common tool. It was declined in the portfolio's current framework.",
        "Weigh the expected gain against the cost of integration and data migration.",
        "The question can be raised again with a smaller scope.",
        [E_GDPR],
    ),
    "ISO 14001 certification of the industrial sites": (
        None,
        "Several calls for tender now require certified environmental management; the request is on hold.",
        "Pick the timing according to the teams' workload and the tenders targeted.",
        "Access to calls for tender that are closed today and a better image with clients.",
        [E_EED],
    ),
}
