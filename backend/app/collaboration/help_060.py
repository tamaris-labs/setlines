"""Articles d'aide de la 0.6.0 (frontière et licence) : la version Pro, sa licence et son
échéance. Rangés à part pour garder `help.py` sous sa taille ; `help_more.py` les ajoute.
"""

from __future__ import annotations

from typing import Any

HELP_060: list[dict[str, Any]] = [
    {
        "id": "version-pro",
        "title": "Version Pro : licence et échéance",
        "tags": "version pro licence échéance renouveler arrêt liaisons api écriture absences "
        "dépôt de code compétences powerpoint assistant propositions",
        "body": "Quelques fonctions relèvent de la **version Pro** : écrire dans Setlines "
        "depuis d'autres logiciels (API), synchroniser les absences avec le logiciel RH, lier "
        "le dépôt de code, les compétences, les propositions de l'assistant et l'export "
        "PowerPoint. L'administration dépose la licence dans **Réglages › Fonctions**, carte "
        "**Version Pro** ; le fichier est vérifié sur place, sans connexion à Internet. Chaque "
        "fonction s'active ensuite dans « Module par module ».\n\n"
        "À l'échéance, rien ne change pendant 30 jours. L'administration est ensuite prévenue "
        "par un bandeau, puis tout le monde les quinze derniers jours. Au 90e jour, les "
        "**liaisons avec d'autres logiciels s'arrêtent** : vos projets, et ce que ces "
        "fonctions ont apporté, restent lisibles et exportables. Une licence renouvelée les "
        "reprend là où elles étaient. Les autres personnes n'ont rien à faire.",
        "link": None,
        "members_only": True,
    },
]
