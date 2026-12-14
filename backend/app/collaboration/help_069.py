"""Aide de la 0.6.9 : rattacher un projet existant à un programme (decoupage-0.6.md § 12.44)."""

from typing import Any

HELP_069: list[dict[str, Any]] = [
    {
        "id": "programme-rattacher",
        "title": "Rattacher un projet existant à un programme",
        "tags": "programme rattacher sous-projet déplacer regrouper portefeuille classement",
        "body": "Sur la page d'un projet que vous modifiez, le menu **…** propose **Rattacher à "
        "un programme…**. La liste montre d'abord les programmes que vous consultez et qui "
        "peuvent l'accueillir, puis les projets que vous modifiez et qui peuvent devenir son "
        "programme : un avertissement le rappelle avant de confirmer. Le projet devient un "
        "sous-projet du programme : il prend son portefeuille, quitte le classement des projets "
        "de premier niveau, et garde son planning, son budget et son équipe. Un programme qui "
        "perd son dernier sous-projet reste un programme. Un programme à l'Agile à l'échelle "
        "n'a qu'un niveau d'équipes : un projet qui a lui-même des sous-projets ne s'y "
        "rattache pas. Le rattachement est inscrit au journal du projet et des programmes "
        "concernés.",
    },
]
