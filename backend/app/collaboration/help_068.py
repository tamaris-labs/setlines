"""Aide de la 0.6.8 : pilotage d'un programme à l'échelle (dépendances entre features, priorité,
risques classés par traitement, bilan d'incrément).

Sans marque de méthode, comme l'aide de la 0.6.6 (décision § 12.30)."""

from typing import Any

HELP_068: list[dict[str, Any]] = [
    {
        "id": "agile-echelle-risques",
        "title": "Dépendances et risques d'un incrément",
        "tags": "agile échelle programme incrément risques traitement résolu accepté atténué "
        "pris en charge dépendance conflit",
        "body": "Dans l'onglet **Incréments** d'un programme Agile à l'échelle, la vue "
        "**Dépendances et risques** range les risques du programme et des équipes que vous "
        "voyez selon leur traitement, d'après ce qui est déjà saisi dans le registre : "
        "**Résolus** (état « maîtrisé »), **Acceptés** (stratégie « accepter »), **Atténués** "
        "(réduire, éviter ou transférer), **Pris en charge** (un porteur, ou l'état « en "
        "traitement ») et **À traiter** pour le reste, règles appliquées dans cet ordre. Un "
        "risque survenu reste signalé dans sa classe. Aucun champ n'est ajouté : on change la "
        "classe d'un risque en le modifiant dans le registre. Les risques transverses n'y "
        "figurent pas.",
        "module": "agile_scale",
    },
    {
        "id": "agile-echelle-dependances",
        "title": "Dépendances entre features et priorité (offre Pro)",
        "tags": "agile échelle dépendance feature conflit itération priorité valeur urgence "
        "réduction risque taille pro",
        "body": "Avec l'offre Pro, la vue **Dépendances et risques** montre les features par "
        "équipe et par itération, et les dépendances entre elles : « Nouvelle dépendance » dit "
        "qu'une feature en attend une autre du même incrément pour une itération. Quand la "
        "livraison prévue de la feature attendue tombe après, la case affiche **En conflit**. "
        "Une feature dont vous ne voyez aucune équipe s'affiche « Une autre équipe ». Ces "
        "dépendances s'ajoutent aux dépendances entre projets, sans les remplacer. Dans le "
        "panneau d'une feature, quatre notes de 1 à 10 (valeur, urgence, réduction du risque, "
        "taille) donnent sa **priorité** : (valeur + urgence + réduction du risque) ÷ taille. "
        "Sans les quatre notes, la feature n'est pas classée, et rien n'est réordonné tout "
        "seul : la priorité éclaire la décision. Une fois l'incrément clôturé, ses "
        "dépendances sont figées. Une licence « toute la Pro », comme celles de la "
        "démonstration et de l'essai, ouvre les dépendances et la priorité ; une licence "
        "partielle les ouvre chacune par sa clé.",
        "module": "agile_scale",
    },
    {
        "id": "agile-echelle-bilan",
        "title": "Bilan d'un incrément",
        "tags": "agile échelle incrément bilan clôture rétrospective conclusion imprimer "
        "prévisibilité reportées",
        "body": "Une fois l'incrément clôturé, la vue **Bilan** apparaît. La clôture fige le "
        "résultat de chaque équipe (objectifs engagés atteints, valeur prévue et obtenue, "
        "prévisibilité, features terminées), les features reportées, les risques par "
        "traitement et, avec l'offre Pro, l'état des dépendances. Vous n'y voyez que les "
        "équipes que vous lisez, sans moyenne ni total entre équipes. La **rétrospective du "
        "programme** reprend les colonnes d'un sprint (garder, arrêter, commencer) : le "
        "responsable du programme et les équipes y ajoutent leurs points ; le responsable "
        "écrit la **conclusion**. « Imprimer le bilan » en fait une page à diffuser.",
        "module": "agile_scale",
    },
]
