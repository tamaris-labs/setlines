"""Aide de la 0.8.0 : actions groupées sur les projets et les tâches."""

from typing import Any

HELP_080: list[dict[str, Any]] = [
    {
        "id": "actions-groupees",
        "title": "Agir sur plusieurs projets ou tâches à la fois",
        "tags": "sélectionner cocher plusieurs groupé lot point export corbeille décaler annuler",
        "body": "Dans **Projets**, la bascule **Sélectionner** remplace le rang de chaque ligne "
        "par une case (Maj et clic pour un intervalle). La barre qui apparaît propose "
        "**Demander un point** à leurs responsables, en un seul message, et **Exporter la "
        "sélection (CSV)**. Dans **Mon travail**, sur le tableau de bord, **Sélectionner** fait "
        "de même pour vos tâches du planning : **Passer à 100 %**, **Décaler d’une semaine**, "
        "**Remettre à 0 %** ou **Mettre à la corbeille**, puis **Annuler** défait tout le lot. "
        "Chaque élément est traité avec vos droits, comme si vous agissiez sur lui seul : le "
        "résultat dit combien sont faits, combien refusés et pourquoi. Échap ou "
        "**Désélectionner** vide la sélection ; 200 éléments au plus à la fois.",
    },
]
