"""Articles d'aide de la 0.5.3 (fil des demandes et conformité) : fil d'une demande, check-lists
de conformité et portes du cycle de vie, statut NIS 2 et modèle de projet.

Rangés à part pour garder `help.py` sous sa taille ; `help_more.py` les ajoute à sa liste.
"""

from __future__ import annotations

from typing import Any

HELP_053: list[dict[str, Any]] = [
    {
        "id": "fil-d-une-demande",
        "title": "Suivre une demande dans son fil",
        "tags": "demande fil échanges historique message statut décision pièce jointe "
        "demandeur instruction écrire",
        "body": "Sur la fiche d'une demande, le **Fil de la demande** réunit dans l'ordre tout "
        "ce qui s'y est passé : dépôt, prise en instruction, passage en arbitrage, décision "
        "avec son explication, et les messages échangés, avec leurs pièces jointes. Le plus "
        "récent est en bas ; au-delà de vingt entrées, les plus anciennes se déplient. "
        "**Écrire** ajoute un message : le demandeur et les personnes qui instruisent la "
        "demande sont prévenus. Le fil se lit avec les mêmes droits que la demande.",
        "link": "#/demandes",
        "members_only": True,
    },
    {
        "id": "conformite-des-projets",
        "title": "Suivre la conformité d'un projet",
        "tags": "conformité check-list aipd rgpd homologation iso 27001 nis 2 point fait sans "
        "objet pièce lancement clôture porte avertir bloquer référent",
        "body": "L'administration règle les check-lists en **Paramétrage › Conformité** : "
        "partir d'un modèle proposé (AIPD, homologation, RGPD, ISO 27001, NIS 2) ou en créer "
        "une, avec ses points, sa porte (lancement ou clôture), son mode (avertir ou bloquer) "
        "et sa portée (tous les projets, les projets numériques ou des types de projet "
        "choisis, par exemple « Travaux » ; l'AIPD et l'homologation visent par défaut les "
        "projets numériques). Sur la fiche d'un projet, "
        "le bloc **Conformité** liste les points : chacun est **À faire**, **Fait** ou **Sans "
        "objet** (avec son motif), avec au besoin une pièce choisie parmi les documents du "
        "projet. Le responsable du projet et les référents conformité les cochent. Au "
        "lancement et à la clôture, les points obligatoires manquants sont rappelés ; en mode "
        "bloquer, le passage est refusé tant qu'ils manquent. Le Panorama et le dossier de "
        "comité comptent les projets en manque, sans jamais nommer un projet que vous ne "
        "lisez pas ; sous chaque projet du dossier, une ligne par check-list dit le nombre de "
        "points à faire, le détail s'ouvre à la demande et un point qui bloque le passage reste "
        "affiché.",
        "link": "#/parametrage",
        "members_only": True,
        "module": "compliance",
    },
    {
        "id": "statut-nis-2",
        "title": "Dire si l'organisation est concernée par NIS 2",
        "tags": "nis 2 nis2 entité essentielle importante anssi cybersécurité statut recyf "
        "modèle de projet mise en conformité",
        "body": "En **Paramétrage › Conformité**, l'administration indique le statut NIS 2 de "
        "l'organisation : entité essentielle, entité importante, non concernée, ou à "
        "déterminer. L'aide rappelle qui serait visé d'après le projet de loi et renvoie au "
        "simulateur de l'ANSSI. Essentielle ou importante, l'écran propose d'ajouter la "
        "check-list NIS 2 des projets numériques, et la création d'un projet propose le "
        "modèle **Mise en conformité NIS 2** : six lots tirés du référentiel de l'ANSSI, de "
        "l'enregistrement au plan de réponse aux incidents. La déclaration des incidents se "
        "fait sur le service de l'ANSSI, pas dans l'outil.",
        "link": "#/parametrage",
        "members_only": True,
        "module": "compliance",
    },
    {
        "id": "arbitrage-a-une-instance",
        "title": "Faire trancher une instance en séance",
        "tags": "instance bureau comité de direction séance registre au nom de trancher "
        "décision collégiale",
        "body": "Pour une organisation qui tient des instances permanentes (bureau municipal, "
        "comité de direction), l'administration active en **Paramétrage › Fonctions** "
        "l'option **Instances de décision** et nomme ses instances ; l'option est coupée par "
        "défaut, et sans elle rien ne change. Une demande d'arbitrage peut alors être adressée "
        "à **une instance** au lieu "
        "d'une personne. Un comité préparé pour cette instance en est une séance : qui le tient "
        "et fait avancer le projet y rend l'arbitrage, **au nom de l'instance**. Le registre du "
        "projet porte « Décision du … du … », sans nom de personne ; le journal garde qui l'a "
        "saisi.",
        "link": "#/comites",
        "members_only": True,
        # Option `tenant.bodies_enabled` (0.5.3) : masqué tant qu'elle est coupée
        "module": "bodies",
    },
]
