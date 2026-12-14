"""Aide de la 0.6.7 : Agile à l'échelle, contenu d'un incrément (features, objectifs,
prévisibilité, clôture, démonstration) et, en version Pro, la répartition de la capacité.

Sans marque de méthode, comme l'aide de la 0.6.6 (décision § 12.30)."""

from typing import Any

HELP_067: list[dict[str, Any]] = [
    {
        "id": "agile-echelle-features",
        "title": "Features et objectifs d'un incrément",
        "tags": "agile échelle programme incrément feature catalyseur objectif engagé "
        "prévisibilité clôture démonstration jalon",
        "body": "Dans l'onglet **Incréments** d'un programme Agile à l'échelle, la vue "
        "**Features et objectifs** rassemble ce que les équipes livrent ensemble. Une "
        "**feature** regroupe des stories de plusieurs équipes : on la crée ici (« Nouvelle "
        "feature »), puis chaque équipe la choisit depuis la fiche de ses stories, champ "
        "« Feature ». Un **catalyseur** est un travail technique sans valeur directe pour "
        "l'usager (architecture, sécurité, exploitation, dette). L'état d'une feature se lit "
        "sur ses stories : à venir, en cours, terminée, ou **en retard** quand son itération "
        "visée est passée. Chaque équipe écrit ses **objectifs** de l'incrément, engagés ou "
        "non ; le responsable du programme leur donne une valeur de 1 à 10, puis la valeur "
        "obtenue, inscrite au journal. « Clôturer l'incrément… » fige les objectifs et calcule "
        "la **prévisibilité** de chaque équipe : valeur obtenue ÷ valeur prévue des objectifs "
        "engagés, les non engagés comptant seulement au numérateur. La **démonstration** de fin "
        "d'incrément est un jalon du planning du programme. Les comptes ne portent que sur les "
        "équipes que vous voyez, et rien n'est additionné ni moyenné entre équipes.",
        "module": "agile_scale",
    },
    {
        "id": "agile-echelle-capacite",
        "title": "Répartition de la capacité d'un incrément (offre Pro)",
        "tags": "agile échelle capacité répartition features catalyseurs maintenance pro",
        "body": "Avec l'offre Pro, la vue **Features et objectifs** montre la part de capacité "
        "prévue pour les features, les catalyseurs et la maintenance (100 % en tout, réglée "
        "par le responsable du programme), face au réalisé de chaque équipe : les points des "
        "stories terminées pour une équipe Scrum, les éléments terminés pour une équipe "
        "Kanban, rangés selon leur feature ; sans feature, ils comptent en maintenance. La "
        "part se calcule équipe par équipe ; elle s'affiche sur ordinateur et tablette. Une "
        "licence « toute la Pro » l'ouvre, essai et démonstration compris ; une licence partielle "
        "l'ouvre quand elle la comprend.",
        "module": "agile_scale",
    },
]
