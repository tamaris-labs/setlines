"""Aide de la 0.6.6 : Agile à l'échelle, programme à bénéfices et à échéance.

Le parallèle avec une méthode d'agilité à l'échelle nommée n'y figure qu'après la permission de
son éditeur (décision § 12.30) : l'article décrit la fonction, sans marque."""

from typing import Any

HELP_066: list[dict[str, Any]] = [
    {
        "id": "agile-echelle",
        "title": "Agile à l'échelle : des équipes sur une cadence commune",
        "tags": "agile échelle programme cadence incrément itération équipes scrum kanban "
        "innovation planification capacité aligné recaler",
        "body": "Un programme sans sous-programme peut activer **Agile à l'échelle** depuis son "
        "menu « … » : ses projets Scrum et Kanban avancent alors sur un calendrier commun, des "
        "**incréments** de quelques mois découpés en **itérations** de deux ou trois semaines, "
        "avec en option une itération « innovation et planification » à la fin. L'onglet "
        "**Incréments** montre chaque équipe itération par itération : un Scrum par ses "
        "sprints, un Kanban en flux continu (éléments en cours et terminés), un cycle en V "
        "reste hors cadence avec ses jalons. Les sprints passés ne bougent jamais ; un sprint "
        "qui ne tombe pas sur une itération est signalé « non aligné », et seul un sprint "
        "prévu, pas encore commencé, peut être recalé. Le panneau d'une équipe confronte sa "
        "charge prévue à sa capacité, tirée de ses disponibilités (absences retranchées) ; les "
        "points restent par équipe et ne s'additionnent pas. Sans l'option, rien ne change "
        "pour le programme. L'option est proposée en taille Portefeuille. Qui fait quoi : le "
        "gestionnaire du programme active l'option et règle la cadence ; le responsable de "
        "chaque équipe recale ses propres sprints. L'activation ne change aucune date, et un "
        "incrément commencé garde ses réglages.",
        "module": "agile_scale",
    },
    {
        "id": "programme-benefices-echeance",
        "title": "Bénéfices et date butoir d'un programme",
        "tags": "programme bénéfices consolidés date butoir échéance réglementaire alerte",
        "body": "La synthèse d'un programme rassemble en lecture les bénéfices attendus du "
        "programme et de ses projets que vous voyez. Une **date butoir** (fiche du programme, "
        "« Détailler ») n'apparaît que si elle est remplie : un projet du programme qui finit "
        "après elle est signalé sur la synthèse.",
    },
]
