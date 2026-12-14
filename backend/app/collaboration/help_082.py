"""Aide de la 0.8.2 : programme créé directement, demande d'investissement, revue de fin de
cycle."""

from typing import Any

HELP_082: list[dict[str, Any]] = [
    {
        "id": "programme-creer",
        "title": "Créer un programme",
        "tags": "programme créer nouveau transformer ajouter projet existant regrouper agile",
        "body": "Dans **Nouveau projet**, choisissez **Un programme** : il se crée vide, sans "
        "planning ni budget propres, car ses projets font sa synthèse. Le bouton **+** de sa "
        "page propose **Nouveau projet dans ce programme** ou **Ajouter un projet existant…**, "
        "parmi ceux que vous modifiez. Un projet qui n'a encore ni planning, ni budget, ni "
        "avancement devient programme par son menu **…**, **Convertir en programme…** ; s'il "
        "a déjà son travail, rattachez-le plutôt à un programme. Rattacher un projet à un autre "
        "projet en fait aussi un programme (**Rattacher et en faire un programme**, après un "
        "avertissement). Cochez **Agile à l'échelle** à la création pour que ses équipes suivent "
        "une cadence commune. Chaque création et chaque conversion sont inscrites au journal.",
    },
    {
        "id": "demande-investissement",
        "title": "Demander un investissement au comité",
        "tags": "investissement dossier comité d'investissement montant engager différer "
        "refuser entreprise",
        "body": "Sur la fiche d'un projet, **Demander un arbitrage** propose, à qui voit ses "
        "montants, **Une demande d'investissement** : indiquez le **montant demandé**, la "
        "question et votre recommandation. Les options sont fixes : **Engager**, **Différer**, "
        "**Refuser**. Adressée au **comité d'investissement** (une instance de décision : "
        "l'administration active l'option **Instances de décision** en **Paramétrage**, où le "
        "comité de direction et le comité d'investissement sont proposés d'un clic aux "
        "entreprises), elle se rend en séance : le dossier du "
        "comité la présente avec son montant, et la réponse entre au registre des décisions du "
        "projet. Le montant n'est montré qu'aux rôles qui voient les montants.",
        "link": "#/comites",
        "members_only": True,
    },
    {
        "id": "revue-fin-de-cycle",
        "title": "Revue de fin de cycle",
        "tags": "revue fin de cycle bilan mi-mandat plan pluriannuel comparer début photo",
        "body": "Sur le **Plan pluriannuel**, le bouton **Revue de fin de cycle** (en "
        "entreprise ; **Bilan de mi-mandat** dans le public) compare le plan d'aujourd'hui à "
        "celui du début du cycle, c'est-à-dire du début du plan pluriannuel réglé en "
        "**Paramétrage**, d'après la première photo hebdomadaire du portefeuille depuis : "
        "projets suivis et arrivés depuis, avancement gagné, fins repoussées et, pour qui voit "
        "les montants, budget prévu. Le PDF du plan reprend ce bilan en tête.",
        "link": "#/plan",
        "members_only": True,
    },
]
