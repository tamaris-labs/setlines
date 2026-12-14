"""Mêmes chiffres sur tous les écrans (#302, décision D-22).

Pour chaque profil du jeu de démonstration, la liste des projets, la Vue d'ensemble (carte), le
tableau de bord et l'outil de synthèse de l'assistant donnent le même nombre de projets et le même
budget prévu.
"""

import pytest
from conftest import login

IN_PROGRESS = {"active", "suspended"}


def map_figures(client):
    """Ce que la Vue d'ensemble compte : feuilles de la carte en cours (frontend/src/lib)."""
    rows = client.get("/api/map").json()["projects"]
    parents = {r["parent_id"] for r in rows if r["parent_id"]}
    leaves = [r for r in rows if r["id"] not in parents and r["status"] in IN_PROGRESS]
    budgets = [r["budget_planned"] for r in leaves]
    budget = None if any(b is None for b in budgets) else sum(budgets)
    return len(leaves), budget


def members(anonymous):
    return [
        p["user"]["name"]
        for p in anonymous.get("/api/auth/personas").json()
        if p["user"].get("account_type", "member") == "member"
    ]


def test_count_rule_is_the_same_everywhere(anonymous):
    seen = 0
    for name in members(anonymous):
        c = login(anonymous, name)
        summary = c.get("/api/portfolio/summary")
        if summary.status_code != 200:
            continue
        s = summary.json()
        count, budget = map_figures(c)
        assert s["projects"] == count, name
        if s["budget_planned"] is not None and budget is not None:
            assert s["budget_planned"] == pytest.approx(budget), name
        board = c.get("/api/dashboard").json()
        if "portfolio" in board["counts"]:
            assert board["counts"]["portfolio"] == s["projects"], name
            assert board["counts"]["masked"] == s["masked"], name
        seen += 1
    assert seen >= 3


def test_what_is_left_aside_is_said(client):
    """L'administratrice : le brouillon et le projet terminé ne comptent pas, mais sont dits."""
    s = client.get("/api/portfolio/summary").json()
    assert s["preparing"] >= 1
    assert s["closed"] >= 1
    board = client.get("/api/dashboard").json()["counts"]
    assert (board["preparing"], board["closed"]) == (s["preparing"], s["closed"])
    # Le tableau de bord ne lit pas la ligne confidentielle, mais la compte
    assert board["portfolio"] == board["scope"] + board["masked"]
