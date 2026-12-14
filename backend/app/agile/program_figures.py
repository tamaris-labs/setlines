"""Calculs sans base du pilotage d'un programme (0.6.8, § 12.39) : classe de traitement d'un
risque, priorité d'une feature, état d'une dépendance entre features. Fonctions pures, testées
par table de cas (`tests/test_program_figures.py`). Aucune ne crée de champ ni ne mélange deux
équipes : l'appelant les sert après le filtre de droits.
"""

from __future__ import annotations

from dataclasses import dataclass

# --- Classe de traitement d'un risque (ROAM), déduite de ce qui est déjà saisi ---

#: Classes, dans l'ordre d'affichage de la maquette
OPEN, RESOLVED, OWNED, ACCEPTED, MITIGATED = "open", "resolved", "owned", "accepted", "mitigated"
CLASSES = (OPEN, RESOLVED, OWNED, ACCEPTED, MITIGATED)

CLASS_LABEL = {
    OPEN: "À traiter",
    RESOLVED: "Résolus",
    OWNED: "Pris en charge",
    ACCEPTED: "Acceptés",
    MITIGATED: "Atténués",
}

CLASS_RULE = {
    OPEN: "identifié, sans porteur ni stratégie",
    RESOLVED: "état « maîtrisé »",
    OWNED: "porteur désigné, sans stratégie",
    ACCEPTED: "stratégie « accepter »",
    MITIGATED: "stratégie réduire, éviter ou transférer",
}


def risk_class(state: str | None, strategy: str | None, has_owner: bool) -> str:
    """Classe d'un risque, règles appliquées dans l'ordre du § 12.39 (la première qui s'applique) :
    1. état « maîtrisé » → Résolu ;
    2. stratégie « accepter » → Accepté ;
    3. stratégie réduire, éviter ou transférer → Atténué ;
    4. porteur désigné ou état « en traitement » → Pris en charge ;
    5. sinon → À traiter.
    Un risque survenu garde sa classe : l'appelant affiche la mention à côté."""
    if state == "controlled":
        return RESOLVED
    if strategy == "accept":
        return ACCEPTED
    if strategy in ("reduce", "avoid", "transfer"):
        return MITIGATED
    if has_owner or state == "treating":
        return OWNED
    return OPEN


# --- Priorité d'une feature (WSJF) ---


def priority(
    value: int | None, urgency: int | None, risk_reduction: int | None, size: int | None
) -> float | None:
    """(valeur + urgence + réduction du risque) ÷ taille, arrondie au dixième. Sans l'une des
    quatre notes, pas de priorité : la feature n'est pas classée (rien n'est réordonné)."""
    if value is None or urgency is None or risk_reduction is None or not size:
        return None
    return round((value + urgency + risk_reduction) / size, 1)


# --- État d'une dépendance entre features ---

DELIVERED, DELIVERED_LATE, CONFLICT, ON_TIME, UNPLANNED = (
    "delivered",
    "delivered_late",
    "conflict",
    "on_time",
    "unplanned",
)

DEPENDENCY_LABEL = {
    DELIVERED: "Livrée",
    DELIVERED_LATE: "Livrée en retard",
    CONFLICT: "En conflit",
    ON_TIME: "À l'heure",
    UNPLANNED: "Non planifiée",
}


@dataclass(frozen=True)
class Provider:
    """La feature attendue : terminée ou non, et l'itération où sa livraison est prévue."""

    done: bool
    iteration: int | None


def dependency_state(provider: Provider, needed: int | None) -> str:
    """En conflit quand l'itération de livraison prévue dépasse l'itération attendue ; livrée
    (à l'heure ou en retard) quand la feature attendue est terminée ; non planifiée sans
    itération de livraison ; à l'heure sinon."""
    late = needed is not None and provider.iteration is not None and provider.iteration > needed
    if provider.done:
        return DELIVERED_LATE if late else DELIVERED
    if late:
        return CONFLICT
    if provider.iteration is None:
        return UNPLANNED
    return ON_TIME


# --- Désignation d'un côté d'une dépendance ---

ANOTHER_TEAM = "Une autre équipe"


def side_label(feature: str, teams: list[tuple[str, str]], visible: set[str]) -> str | None:
    """« Feature · équipes visibles » ; « Une autre équipe » quand toutes les équipes de la
    feature sont invisibles (ni son nom ni celui des équipes ne sortent) ; le nom seul quand la
    feature n'a encore aucune story. `teams` : (identifiant, nom) ; renvoie None pour masquer."""
    if not teams:
        return feature
    seen = [name for tid, name in teams if tid in visible]
    if not seen:
        return None
    return f"{feature} · {', '.join(sorted(seen))}"
