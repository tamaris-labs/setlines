"""Boucles de dépendances qui passent par un programme (1.2.0, option C de l'étude
`moteur-arbitrage-dependances.md`, propriétaire 16/12 : « Oui, refus à la saisie »).

L'arbitrage travaille sur les feuilles : une dépendance posée sur un programme vaut pour tous ses
sous-projets, des deux côtés (`arbitrage.link_dependencies`). Si X attend le programme P et qu'un
projet A de P attend X, aucun lien direct ne boucle, mais A attend X qui attend A. Ce module
reconstruit ce graphe des feuilles et dit si un changement (un lien ajouté, un rattachement) y
crée une boucle nouvelle. Une boucle déjà saisie n'empêche rien : elle reste signalée à
l'arbitrage. Logique pure sur des identifiants ; la lecture en base est dans `would_loop`.
"""

from __future__ import annotations

import uuid
from collections.abc import Iterable

from sqlalchemy import select
from sqlalchemy.orm import Session

from app.core.graphs import components
from app.models import Project, ProjectDependency, ProjectKind

Node = uuid.UUID


def leaf_graph(
    parent: dict[Node, Node | None],
    programmes: set[Node],
    deps: Iterable[tuple[Node, Node]],
) -> dict[Node, set[Node]]:
    """Feuille → feuilles dont elle attend la fin. `parent` : projet → son parent ; `deps` :
    (projet qui attend, projet attendu). Même règle que `arbitrage.link_dependencies`."""
    children: dict[Node, list[Node]] = {}
    for node, up in parent.items():
        if up is not None:
            children.setdefault(up, []).append(node)
    leaves_of: dict[Node, set[Node]] = {}

    def leaves(node: Node) -> set[Node]:
        if node not in leaves_of:
            out: set[Node] = set()
            stack = [node]
            while stack:
                n = stack.pop()
                kids = children.get(n)
                if kids:
                    stack.extend(kids)
                elif n not in programmes:
                    out.add(n)
            leaves_of[node] = out
        return leaves_of[node]

    after: dict[Node, set[Node]] = {}
    for successor, predecessor in deps:
        after.setdefault(successor, set()).add(predecessor)
    graph: dict[Node, set[Node]] = {}
    for node in parent:
        if children.get(node) or node in programmes:
            continue
        preds: set[Node] = set()
        level: Node | None = node
        seen: set[Node] = set()
        while level is not None and level not in seen:
            seen.add(level)
            for q in after.get(level, ()):
                preds |= leaves(q)
            level = parent.get(level)
        preds.discard(node)
        graph[node] = preds
    return graph


def loops(graph: dict[Node, set[Node]]) -> list[set[Node]]:
    """Les boucles du graphe des feuilles (composantes de plus d'une feuille)."""
    return [c for c in components(list(graph), graph) if len(c) > 1]


def new_loop(before: dict[Node, set[Node]], after: dict[Node, set[Node]]) -> bool:
    """Vrai si `after` contient une boucle qui n'était pas déjà dans une boucle de `before`."""
    old = loops(before)
    return any(not any(c <= o for o in old) for c in loops(after))


def _read(session: Session, tenant_id) -> tuple[dict, set, list]:
    rows = session.execute(
        select(Project.id, Project.parent_id, Project.kind).where(Project.tenant_id == tenant_id)
    ).all()
    parent = {r.id: r.parent_id for r in rows}
    programmes = {r.id for r in rows if r.kind == ProjectKind.program}
    deps = [
        (r.successor_id, r.predecessor_id)
        for r in session.execute(
            select(ProjectDependency.successor_id, ProjectDependency.predecessor_id).where(
                ProjectDependency.tenant_id == tenant_id
            )
        )
    ]
    return parent, programmes, deps


def would_loop(
    session: Session,
    tenant_id,
    *,
    link: tuple[Node, Node] | None = None,
    attach: tuple[Node, Node] | None = None,
) -> bool:
    """Le lien (projet qui attend, projet attendu) ou le rattachement (projet, programme)
    créerait-il une boucle nouvelle entre feuilles ? Lit l'organisation entière, colonnes seules."""
    parent, programmes, deps = _read(session, tenant_id)
    before = leaf_graph(parent, programmes, deps)
    if link is not None:
        deps = [*deps, link]
    if attach is not None:
        project, programme = attach
        parent = {**parent, project: programme}
        programmes = programmes | {programme}
    return new_loop(before, leaf_graph(parent, programmes, deps))
