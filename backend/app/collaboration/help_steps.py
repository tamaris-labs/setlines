"""Premiers pas (lot L10) : les étapes proposées, sorties de `help.py` (0.3.1, fichier gelé)."""

from __future__ import annotations

from dataclasses import dataclass


@dataclass(frozen=True)
class Step:
    id: str
    title: str
    body: str
    link: str | None
    #: actions du journal qui cochent l'étape d'elles-mêmes
    actions: tuple[str, ...] = ()
    #: Module (lot V) dont dépend l'étape : masquée avec lui, comme le menu (audit A05)
    module: str | None = None


STEPS = {
    # Missions de départ (audit du 30 octobre, A05) : un geste utile avant les réglages
    "project": Step(
        "project",
        "Créer mon premier projet",
        "Nouveau projet : un modèle, un nom, des dates ; vous en devenez responsable.",
        "#/nouveau",
        ("create",),
    ),
    "task": Step(
        "task",
        "Créer ma première tâche",
        "Planning : ajoutez une tâche à l'un de vos projets, avec ses dates.",
        "#/planning",
        ("plan", "board"),
        module="planning",
    ),
    "follow": Step(
        "follow",
        "Suivre une demande",
        "Mes demandes : où en est chaque demande et ce qu'en disent les pilotes.",
        "#/demandes",
    ),
    "deliverable": Step(
        "deliverable",
        "Ma tâche et mon livrable",
        "Mon travail : ouvrez une tâche confiée à votre entreprise, donnez son avancement et "
        "joignez le livrable à ses échanges.",
        "#/tableau-de-bord?carte=my_work",
        ("plan", "board"),
        module="work",
    ),
    "dashboard": Step(
        "dashboard",
        "Ouvrir mon tableau de bord",
        "Vos projets, vos échéances, vos actions.",
        "#/tableau-de-bord",
    ),
    "weather": Step(
        "weather",
        "Donner la météo",
        "Sur la fiche d'un de vos projets.",
        None,
        ("weather",),
    ),
    "plan": Step(
        "plan",
        "Mettre à jour un planning",
        "Faites glisser une tâche ou changez son avancement.",
        "#/planning",
        ("plan", "board", "milestone"),
        module="planning",
    ),
    "meeting": Step(
        "meeting",
        "Préparer une séance",
        "Onglet Gouvernance › Instances d'une fiche projet.",
        None,
        ("meeting",),
        module="instances",
    ),
    "progress": Step(
        "progress",
        "Mettre à jour ma tâche",
        "Dans Mon travail, ouvrez une tâche et donnez son avancement.",
        "#/tableau-de-bord?carte=my_work",
        ("plan", "board"),
        module="work",
    ),
    "request": Step(
        "request",
        "Déposer une demande",
        "Une idée, un besoin : Demandes.",
        "#/demandes",
        ("request",),
    ),
    "peak": Step(
        "peak",
        "Simuler un arbitrage",
        "Changez un rang dans l’arbitrage et regardez l'effet.",
        "#/peak",
        module="peak",
    ),
    "setup": Step(
        "setup",
        "Paramétrer l'organisation",
        "Directions, portefeuilles, équipes et capacités, types, thèmes.",
        "#/parametrage",
        ("setup",),
    ),
    "people": Step(
        "people",
        "Inviter les personnes",
        "Équipe et droits : comptes et rôles.",
        "#/equipage",
        ("people", "crew"),
    ),
    "ai": Step(
        "ai",
        "Choisir l'IA (ou s'en passer)",
        "Fournisseur, modèle hébergé en interne, ou aucune IA.",
        "#/parametrage?onglet=ia",
        ("ai.settings",),
    ),
    "quality": Step(
        "quality",
        "Vérifier les données",
        "Ce qui manque ou se contredit dans vos projets.",
        "#/qualite",
    ),
}
