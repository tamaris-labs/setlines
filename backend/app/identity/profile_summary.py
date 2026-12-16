"""Résumé d'un profil de démonstration (« Pilote · Direction des systèmes d'information ») et noms
des périmètres lus en lot (1.1.9), sortis de `account.py`."""

from __future__ import annotations

from sqlalchemy import select

from app.core.access import Actor, highest
from app.core.i18n import t
from app.models import Membership, OrgUnit, Portfolio, Project, Role, Scope

ROLE_LABEL = {
    Role.admin: "Administrateur",
    Role.pilot: "Pilote",
    Role.manager: "Responsable",
    Role.contributor: "Contributeur",
    Role.reader: "Lecteur",
}


def scope_names(session, actors) -> dict:
    """Noms des services, portefeuilles et projets où ces personnes ont un rôle, en une requête
    par sorte (1.1.9) : un projet lu en entier coûtait cinq requêtes pour son seul nom."""
    ids: dict[Scope, set] = {}
    for actor in actors:
        for g in actor.grants:
            ids.setdefault(g.scope, set()).add(g.scope_id)
    # Clé (organisation, identifiant) : un nom ne sert qu'aux profils de sa propre organisation
    names: dict = {}
    for kind, model in (
        (Scope.org_unit, OrgUnit),
        (Scope.portfolio, Portfolio),
        (Scope.project, Project),
    ):
        if ids.get(kind):
            query = select(model.tenant_id, model.id, model.name).where(model.id.in_(ids[kind]))
            names.update(((t, i), name) for t, i, name in session.execute(query))
    return names


def describe(actor: Actor, membership: Membership, names: dict, lang: str = "fr") -> str:
    """Résumé d'un profil : « Pilote · Direction des systèmes d'information ». En anglais pour la
    démonstration anglaise (lot SC, rc.21.1) : les noms viennent déjà traduits de la base.
    `names` : noms des périmètres par (organisation, identifiant) (`scope_names`) ; un périmètre
    disparu ou d'une autre organisation n'est pas nommé."""
    if not actor.grants:
        base = "Lecteur · tous les projets ouverts" if actor.is_member else "Aucun projet"
        return t(lang, base)
    # Au moins un rôle ici : `highest` ne rend pas None
    top = highest(g.role for g in actor.grants) or Role.reader
    grant = next(g for g in actor.grants if g.role == top)

    def name(i) -> str:
        return names.get((membership.tenant_id, i), "—")

    where = {
        Scope.tenant: lambda _: t(lang, "toute l'organisation"),
        Scope.org_unit: lambda i: name(i),
        Scope.portfolio: lambda i: t(lang, "portefeuille {name}", name=name(i)),
        Scope.project: lambda i: name(i),
    }[grant.scope](grant.scope_id)
    # Un périmètre par projet, même tenu à titre personnel et par une équipe, sans les accès en
    # lecture : le résumé suit « Équipe et droits » (0.2.1, F6 : « +13 » pour dix projets)
    count = len(
        {(g.scope, g.scope_id) for g in actor.grants if g.role != Role.reader or top == Role.reader}
    )
    more = f" (+{count - 1})" if count > 1 else ""
    label = t(lang, ROLE_LABEL[top])
    if membership.company:
        return f"{label} · {where}{more} · {membership.company.name}"
    return f"{label} · {where}{more}"
