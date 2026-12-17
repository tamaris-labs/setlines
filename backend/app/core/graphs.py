"""Graphes : composantes fortement connexes, partagées par le moteur d'arbitrage et la saisie
des dépendances entre projets (1.2.0)."""

from __future__ import annotations


def components(nodes, preds: dict) -> list[set]:
    """Composantes fortement connexes (Tarjan, itératif, sans récursion) du graphe `preds`
    (nœud → ses prédécesseurs), parcouru dans l'ordre de `nodes`."""
    index: dict = {}
    low: dict = {}
    on_stack: set = set()
    stack: list = []
    comps: list[set] = []
    counter = 0

    def enter(node):
        nonlocal counter
        index[node] = low[node] = counter
        counter += 1
        stack.append(node)
        on_stack.add(node)
        return node, iter(sorted(preds.get(node, ()), key=str))

    for root in nodes:
        if root in index:
            continue
        work = [enter(root)]
        while work:
            node, it = work[-1]
            for nxt in it:
                if nxt not in index:
                    work.append(enter(nxt))
                    break
                if nxt in on_stack:
                    low[node] = min(low[node], index[nxt])
            else:
                work.pop()
                if work:
                    parent = work[-1][0]
                    low[parent] = min(low[parent], low[node])
                if low[node] == index[node]:
                    comp = set()
                    while True:
                        w = stack.pop()
                        on_stack.discard(w)
                        comp.add(w)
                        if w == node:
                            break
                    comps.append(comp)
    return comps
