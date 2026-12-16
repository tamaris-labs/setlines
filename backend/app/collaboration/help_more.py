"""Articles d'aide de la 0.4.3 (temps validés, compétences, import des absences, vues).

Rangés à part pour garder `help.py` sous sa taille ; `help.py` les ajoute à sa liste.
"""

from __future__ import annotations

from typing import Any

MORE: list[dict[str, Any]] = [
    {
        "id": "temps-valides",
        "title": "Envoyer et valider ses semaines de temps",
        "tags": "temps validés valider envoyer semaine feuille de temps renvoyer verrou "
        "préremplir affectations rappel lundi",
        "body": "Sur un projet où la case **Temps validés par le responsable** est cochée "
        "(fiche du projet, une fois la saisie des temps obligatoire), chacun envoie sa "
        "semaine : **Envoyer ma semaine**, sous « Ma semaine » ou dans le bouton rond de "
        "l'accueil au téléphone. Envoyée ou validée, la semaine ne change plus, à l'écran "
        "comme par l'assistant. Le responsable du projet la valide ou la renvoie avec un "
        "motif depuis **Temps à valider** ; renvoyée, elle redevient modifiable. "
        "**Préremplir depuis mes affectations** remplit les cases vides selon votre part "
        "sur chaque tâche. Le lundi, un rappel groupé dit les semaines à envoyer ou à "
        "valider ; il se coupe dans vos notifications.",
        "link": "#/temps/valider",
        "members_only": True,
        "module": "time",
    },
    {
        "id": "competences",
        "title": "Compétences : liste, personnes et besoin",
        "tags": "compétences compétence domaine niveau capacité besoin liste de départ "
        "savoir-faire profil",
        "body": "L'écran **Compétences** tient la liste de l'organisation, rangée par "
        "domaine si vous le voulez ; le PMO et l'administration la tiennent, et peuvent "
        "**partir d'une liste** publique ou d'entreprise, domaine par domaine. Chacun "
        "indique ses compétences, avec un niveau facultatif ; son responsable d'équipe, le "
        "PMO et l'administration aussi. Une tâche peut demander une compétence, depuis sa "
        "fiche. Le tableau **Capacité et besoin** compare, mois par mois, la charge des "
        "tâches qui demandent une compétence au temps des personnes qui l'ont. Rien n'est "
        "affecté automatiquement : le tableau éclaire, vous décidez.",
        "link": "#/competences",
        "members_only": True,
        "module": "skills",
    },
    {
        "id": "import-absences",
        "title": "Importer les absences du SIRH",
        "tags": "absences import sirh csv ical agenda congés calendrier",
        "body": "Dans **Équipes**, **Importer des absences** lit un fichier CSV (courriel, "
        "début, fin, et au choix demi-journée et identifiant) ou un agenda iCal. Un aperçu "
        "dit, ligne par ligne, ce qui sera ajouté, mis à jour ou écarté. Seules les dates "
        "sont reprises, jamais le motif. Une absence saisie à la main n'est jamais "
        "touchée, et réimporter le même fichier ne crée pas de doublon. L'adresse d'un flux "
        "iCal du SIRH peut aussi s'enregistrer : il est relu chaque nuit, ou à la demande.",
        "link": "#/equipes",
        "admin_only": True,
        "module": "absence_import",
    },
    {
        "id": "vues",
        "title": "Vues de la liste des projets",
        "tags": "vue vues enregistrer colonnes partager copier export excel grille filtre",
        "body": "Dans **Projets**, le menu **Colonnes** choisit ce que montre la liste ; "
        "**Enregistrer la vue** garde colonnes, filtres et tri sous un nom. Le PMO et "
        "l'administration peuvent la partager avec tous ; chacun peut copier une vue "
        "partagée pour l'adapter. **Exporter (Excel)** donne le tableau affiché, sans les "
        "projets que vous ne voyez pas.",
        "link": "#/",
        "members_only": True,
    },
    # 0.5.0 : exercice, mandaté, export, budget de programme, règle de programme, temps
    {
        "id": "budget-exercice",
        "title": "Exercice d'une commande, mandaté et export Excel",
        "tags": "exercice commande engagement mandaté mandat payé paiement export excel "
        "tableur budget daté après aujourd'hui",
        "body": "Une commande porte son **exercice** : celui de sa date par défaut, à changer "
        "depuis la commande quand elle s'impute sur un autre. Le tableau par exercice ajoute la "
        "colonne **Mandaté** (le payé, dans le privé) à côté du facturé ; une commande datée "
        "après aujourd'hui est signalée. **Exporter le budget (Excel)** donne lignes, "
        "commandes et factures du projet, avec ce que vous avez le droit de voir.",
        "link": "#/",
        "members_only": True,
        "module": "budget_detail",
    },
    {
        "id": "programme-regle",
        "title": "Avancement et budget d'un programme",
        "tags": "programme sous-projet consolidation avancement pondéré effort budget "
        "moyenne terminé brouillon",
        "body": "Un programme consolide **tous** ses sous-projets, terminés compris (comptés "
        "à 100 %) ; les brouillons n'y entrent plus une fois le programme lancé. "
        "L'avancement est pondéré par l'effort si chaque sous-projet en a un, sinon par le "
        "budget, sinon c'est la moyenne ; la phrase qui le dit figure sous le programme, au "
        "Panorama et dans l'assistant. L'onglet **Budget** d'un programme additionne ses "
        "sous-projets ; ceux dont vous ne voyez pas les montants sont comptés à part.",
        "link": "#/carte",
        "members_only": True,
    },
    {
        "id": "temps-affectation",
        "title": "Saisir son temps sur une tâche d'un autre projet",
        "tags": "temps affectation affecté tâche autre équipe hors équipe semaine "
        "incomplète jours non saisis valider sa propre semaine",
        "body": "Affecté à une tâche d'un projet dont vous n'êtes pas l'équipe, vous y "
        "**saisissez votre temps**, sur cette tâche seulement : elle apparaît dans « Ma "
        "semaine », le reste du projet reste fermé. **Envoyer ma semaine** prévient des "
        "jours ouvrés sans saisie, sans bloquer. Un responsable peut valider sa propre "
        "semaine : c'est permis, mais signalé dans **Temps à valider** et dans les temps du "
        "projet.",
        "link": "#/tableau-de-bord",
        "members_only": True,
        "module": "time",
    },
    # 0.5.1 : budget importé et pluriannuel, temps du week-end
    {
        "id": "budget-import",
        "title": "Importer le budget, les commandes et les factures",
        "tags": "import importer excel xlsx fichier modèle budget ligne commande facture "
        "référence essai à blanc rapport refusé doublon reprise logiciel financier",
        "body": "Dans l'onglet **Budget**, le menu « … » propose **Télécharger le modèle "
        "d'import (Excel)** : une feuille par sorte d'élément (lignes, commandes, factures), "
        "reliées par leur référence. **Importer un fichier** le lit d'abord **à blanc** : le "
        "rapport dit, ligne par ligne, ce qui serait créé, mis à jour, laissé tel quel ou "
        "refusé, et pourquoi ; rien n'est écrit avant votre confirmation et le fichier n'est "
        "pas gardé. Réimporter le même fichier ne double rien ; un élément saisi à la main "
        "n'est jamais touché. Les contrôles sont ceux de la saisie, contrôle des crédits "
        "compris. Sur un programme, la colonne **Projet** dit le sous-projet visé ; un projet "
        "que vous ne pouvez pas modifier est refusé.",
        "link": "#/",
        "members_only": True,
        "module": "budget_detail",
    },
    {
        "id": "ap-reports",
        "title": "AP d'un programme, enveloppe pluriannuelle et reports de crédits",
        "tags": "ap autorisation de programme cp crédits de paiement enveloppe "
        "pluriannuelle tranche capex report reporter non consommé mandaté programme "
        "opération exercice",
        "body": "Dans le public, l'AP se porte sur une opération ou sur un **programme** : "
        "celle d'un programme couvre ses opérations, sauf celles qui ont leur AP propre, "
        "suivies à part. Dans le privé, le même écran s'appelle **enveloppe "
        "pluriannuelle** (CAPEX) et ses CP des **tranches**. Le tableau met en face de chaque "
        "exercice l'engagé et le mandaté (le payé, dans le privé), et signale un engagé "
        "au-delà du CP ou de l'AP. **Reporter** passe ce qui n'est pas consommé (CP moins "
        "mandaté) à l'exercice suivant, avec un motif : l'AP ne change pas, le report est "
        "inscrit au journal et s'annule. Les pilotes et l'administration tiennent l'AP ; "
        "les autres la lisent.",
        "link": "#/",
        "members_only": True,
        "module": "budget_detail",
    },
    {
        "id": "arbitrage-budget-simule",
        "title": "Budget d'une demande simulée dans un scénario",
        "tags": "scénario demande simulée budget estimé besoin par exercice "
        "insérer projet hypothétique",
        "body": "Une demande ajoutée au scénario reprend son **budget estimé** ; un projet "
        "inséré à la main peut en recevoir un. Il est réparti par exercice au prorata de sa "
        "charge, comme le reste à engager des projets, et le tableau **Besoin par "
        "exercice** l'isole dans la colonne « dont demandes simulées ». Sans montant, la "
        "demande pèse sur la charge seule. Qui ne voit pas les montants ne voit ni le champ "
        "ni la colonne.",
        "link": "#/peak",
        "members_only": True,
        "module": "peak",
    },
    {
        "id": "temps-week-end",
        "title": "Intervention un week-end ou un jour de fermeture",
        "tags": "temps week-end samedi dimanche férié fermeture jour non travaillé astreinte "
        "heures supplémentaires intervention exceptionnelle prestataire type calendrier",
        "body": "Un samedi, un dimanche, un férié ou un jour de fermeture de l'organisation se "
        "saisit avec un **type** : astreinte, heures supplémentaires, ou intervention "
        "pour un prestataire, qui n'a que ce choix. Dans « Ma semaine », le samedi et "
        "le dimanche sont repliés sous **Week-end** ; dépliés, la liste **Type pour un "
        "jour non travaillé** dit le type des cases que vous remplissez. Ce temps est "
        "coûté au taux normal de l'équipe, sans majoration ; Setlines ne fait pas la "
        "paie, l'export CSV des temps du projet porte le type de chaque ligne. Au "
        "planning, qui modifie le projet coche **Intervention exceptionnelle (jour non "
        "travaillé)** dans la fiche d'une tâche ou d'un jalon : ses dates restent "
        "telles quelles, même un week-end, la barre est rayée et sa charge est comptée "
        "hors capacité, sur la ligne « dont exceptionnel ». Ces jours ne comptent "
        "jamais comme incomplets.",
        "link": "#/tableau-de-bord",
        "members_only": True,
        "module": "time",
    },
]

# 0.5.2 : comité en séance, couverture des chiffres, remplacer, notation des projets
from app.collaboration.help_052 import HELP_052  # noqa: E402

MORE += HELP_052

# 0.5.3 : fil d'une demande, conformité des projets, statut NIS 2
from app.collaboration.help_053 import HELP_053  # noqa: E402

MORE += HELP_053

# 0.6.0 : version Pro, licence et échéance
from app.collaboration.help_060 import HELP_060  # noqa: E402

MORE += HELP_060

# 0.6.6 : Agile à l'échelle, programme à bénéfices et à échéance
from app.collaboration.help_066 import HELP_066  # noqa: E402

MORE += HELP_066

# 0.6.7 : Agile à l'échelle, contenu d'un incrément
from app.collaboration.help_067 import HELP_067  # noqa: E402

MORE += HELP_067

# 0.6.8 : pilotage du programme (dépendances, priorité, risques classés, bilan)
from app.collaboration.help_068 import HELP_068  # noqa: E402

MORE += HELP_068

# 0.6.9 : rattacher un projet existant à un programme
from app.collaboration.help_069 import HELP_069  # noqa: E402

MORE += HELP_069

# 0.8.0 : actions groupées
from app.collaboration.help_080 import HELP_080  # noqa: E402

MORE += HELP_080

# 0.8.2 : programme créé directement
from app.collaboration.help_082 import HELP_082  # noqa: E402

MORE += HELP_082

# 0.8.4 : codes lisibles des objets
from app.collaboration.help_084 import HELP_084  # noqa: E402

MORE += HELP_084

# 0.8.5 : fiche projet sans redite, documents dans l'application installée
from app.collaboration.help_085 import HELP_085  # noqa: E402

MORE += HELP_085

# 0.8.6 : style d'affichage Registre, plus lisible à l'ordinateur
from app.collaboration.help_086 import HELP_086  # noqa: E402

MORE += HELP_086

# 1.0.2 : fichiers des projets dans le stockage de l'organisation
from app.collaboration.help_102 import HELP_102  # noqa: E402

MORE += HELP_102

# 1.0.8 : partage réseau Windows ouvert au nom de chaque personne
from app.collaboration.help_108 import HELP_108  # noqa: E402

MORE += HELP_108
