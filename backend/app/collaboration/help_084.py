"""Aide de la 0.8.4 : codes lisibles des objets."""

from typing import Any

HELP_084: list[dict[str, Any]] = [
    {
        "id": "codes-lisibles",
        "title": "Retrouver un objet par son code",
        "tags": "code référence numéro P-12 identifiant citer copier palette rechercher tâche "
        "risque décision action story épic feature demande",
        "body": "Chaque objet porte un **code** court, numéroté pour toute l'organisation et "
        "jamais réutilisé : **P-12** pour un projet, **T-** pour une tâche, une phase ou un "
        "jalon, **S-** une story, **R-** un risque, **DC-** une décision, **A-** une action, "
        "**E-** une épic, **F-** une feature, **D-** une demande. Il paraît devant le titre dans "
        "les listes, les fiches et les exports ; **Copier** sur une fiche le met dans le "
        "presse-papiers pour le citer dans un message ou un compte rendu. Tapez-le dans la "
        "palette **Ctrl+K** (« P-12 », « dc 3 ») pour ouvrir l'objet, ou demandez-le à "
        "l'assistant. Un objet que vous ne pouvez pas lire répond comme un code qui n'existe "
        "pas, et un projet confidentiel n'affiche pas de code.",
    },
]
