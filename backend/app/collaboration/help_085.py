"""Aide de la 0.8.5 : fiche projet sans redite, documents dans l'application installée."""

from typing import Any

HELP_085: list[dict[str, Any]] = [
    {
        "id": "fiche-en-tete",
        "title": "Lire et mettre à jour la synthèse d'un projet",
        "tags": "synthèse fiche description objectif responsable statut méthode relevé avancement "
        "budget dates modifier référence fiche complète sous-projets conformité",
        "body": "En tête de la **Synthèse** : la description et l'objectif, repliés sur deux "
        "lignes (**Voir** les déplie), puis le responsable, le statut et la méthode. Viennent "
        "ensuite l'état du projet, sa ligne de vie et ses prochains jalons. Chaque information "
        "n'y paraît qu'une fois. Pour changer l'avancement, le budget, les dates ou la "
        "référence, dépliez **Fiche complète** puis **Modifier l’avancement, le budget et "
        "les dates** ; **Réduire** le replie, et Setlines garde votre choix. Un projet en "
        "préparation l'ouvre d'office à qui le monte. Les sous-projets d'un programme sont "
        "au-dessus du pli, près des bénéfices. Le bloc **Conformité** vient après la fiche.",
    },
    {
        "id": "documents-telephone",
        "title": "Ouvrir un document depuis l'application installée",
        "tags": "document fichier image pdf ouvrir télécharger téléphone application installée "
        "retour fermer",
        "body": "Dans l'application installée sur un téléphone ou une tablette, une **image** "
        "s'ouvre par-dessus l'écran et se ferme par la croix ou par **Retour**, sans quitter "
        "l'application. Un **PDF** ou un autre document se télécharge et s'ouvre dans la "
        "visionneuse de l'appareil. Dans le navigateur, un document s'ouvre dans un nouvel "
        "onglet.",
    },
]
