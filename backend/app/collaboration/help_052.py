"""Articles d'aide de la 0.5.2 (comités et décision) : comité en séance, saisie d'une décision,
suivre au téléphone, couverture des chiffres, export du scénario, remplacer, notation des projets.

Rangés à part pour garder `help.py` sous sa taille ; `help_more.py` les ajoute à sa liste.
"""

from __future__ import annotations

from typing import Any

HELP_052: list[dict[str, Any]] = [
    {
        "id": "comite-en-seance",
        "title": "Tenir un comité en séance et y noter les décisions",
        "tags": "comité séance présenter présentation diapositive ouverture décision noter "
        "registre téléphone suivre écran projeté",
        "body": "Sur un comité, **Présenter** ouvre la séance : une diapositive d'ouverture "
        "(météo des projets, arbitrages en attente, ordre du jour), puis un projet par écran, "
        "aux flèches du clavier. **Noter une décision** l'écrit sur le projet affiché : elle "
        "entre aussitôt au registre du projet, datée du jour de la saisie ; Échap annule la "
        "saisie. Seul qui tient le comité et fait avancer le projet le peut ; un comité tenu "
        "ne prend plus de décision en séance. Hors présentation, le bloc **Décisions "
        "prises** du comité suit la même règle : chaque décision saisie entre aussitôt au "
        "registre, se corrige en la remplaçant, et **Insérer les décisions prises** les "
        "reprend dans le compte rendu ; **Marquer comme tenu** ne fait que clore le comité. "
        "Les arbitrages en attente sont listés et comptés ; leur destinataire les rend en "
        "séance (**Rendre l'arbitrage**), les autres les voient en attente. **Suivre au "
        "téléphone** donne l'adresse de la séance : chacun la suit sur son téléphone, avec "
        "ses propres droits.",
        "link": "#/comites",
        "members_only": True,
        "module": "governance",
    },
    {
        "id": "couverture-des-chiffres",
        "title": "Sur quoi reposent les chiffres d'un scénario",
        "tags": "couverture chiffres partiels scénario atelier arbitrage charge budget dates "
        "projets non visibles demande simulée export excel",
        "body": "En Arbitrage et dans l'Atelier de décision, chaque option dit sur quoi "
        "reposent ses chiffres : la part des projets actifs qui ont une charge placée, un "
        "budget et des dates, les projets que vous ne voyez pas (comptés à part) et les "
        "demandes simulées sans budget estimé. Sous 80 % de charge ou de budget, l'option "
        "porte « chiffres partiels ». **Exporter ce scénario (Excel)** emporte le scénario "
        "en cours, même non enregistré, à côté du plan validé, avec une feuille "
        "« Couverture » ; rien n'est gardé.",
        "link": "#/peak",
        "members_only": True,
        "module": "peak",
    },
    {
        "id": "remplacer-par",
        "title": "Remplacer un projet par une demande dans un scénario",
        "tags": "remplacer par demande projet scénario arrêter rang capacité libérée défaire "
        "arbitrage",
        "body": "En Arbitrage, le menu d'un projet propose **Remplacer par…** : choisissez une "
        "demande ouverte, ou saisissez un projet à la main. Le projet est arrêté dans ce "
        "scénario seulement ; la demande prend sa place, à son rang, sur la capacité libérée. "
        "La ligne dit « Remplace « … » » et se défait d'un geste ; rien ne change hors du "
        "scénario tant qu'il n'est pas validé.",
        "link": "#/peak",
        "members_only": True,
        "module": "peak",
    },
    {
        "id": "notation-des-projets",
        "title": "Noter un projet en cours",
        "tags": "notation note noter score critères projet en cours évolution baisse hausse "
        "panorama colonne grille",
        "body": "Un projet en cours se note sur les mêmes critères que les demandes (Réglages, "
        "Notation), de 0 à 5, pour un score sur 100. Sur sa fiche, le bloc **Notation** donne "
        "le score, son évolution depuis la notation précédente, la date et l'auteur ; "
        "**Noter** est réservé à qui pilote le projet et à l'administration. Une note est "
        "datée et figée : elle garde le nom et le poids des critères du jour. La grille des "
        "projets propose une colonne **Score**, triable, et le Panorama compare les notes à "
        "partir de trois projets notés.",
        "link": "#/",
        "members_only": True,
        "module": "scoring",
    },
]
