"""Aide de la 0.8.6 : style d'affichage Registre, plus lisible à l'ordinateur."""

from typing import Any

HELP_086: list[dict[str, Any]] = [
    {
        "id": "style-affichage",
        "title": "Choisir le style d'affichage",
        "tags": "style affichage registre pilotage éditorial tech thème clair sombre densité "
        "confortable compacte lisibilité taille du texte blocs",
        "body": "En bas du menu, **Style d’affichage** propose quatre styles : **Registre**, "
        "celui de l'application, **Pilotage**, **Éditorial** et **Tech**, puis le thème "
        "(clair ou sombre) et la densité (confortable ou compacte). À l'ordinateur, Registre "
        "écrit le texte à 15 px et pose chaque module (liste, tableau, graphique) dans un bloc "
        "blanc sur un fond gris ; la phrase qui dit l'état de l'écran ouvre la page, en grand. "
        "Au téléphone et sur une tablette en portrait, le texte reste à 16 px et les sections "
        "restent à plat sur fond blanc. **Reprendre le style de l’organisation** revient au "
        "style que l'administration propose à tous dans les Réglages.",
    },
]
