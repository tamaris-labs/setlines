"""Ligne « Projet confidentiel » : une seule représentation masquée dans toutes les vues.

Cahier des charges, 8 bis : les pilotes au-dessus voient une ligne masquée ; son budget reste
compté dans les totaux. Rien d'autre d'individuel : ni météo, ni avancement, ni dates.
"""

from test_rights import flat, named

INDIVIDUAL = ("weather", "progress", "start_date", "end_date")


def masked_rows(rows):
    return [r for r in rows if r["masked"]]


def test_portfolio_row_carries_amounts_only(as_user):
    for name in ("Marc Lefèvre", "Sophie Garnier"):
        person = as_user(name)
        [row] = masked_rows(flat(person.get("/api/projects").json()))
        assert row["name"] == "Projet confidentiel"
        assert all(row[k] is None for k in INDIVIDUAL), (name, row)
        assert row["budget_planned"] == 950_000  # compté dans les totaux
        assert row["objective"] is None and row["manager"] is None and row["themes"] == []
        assert person.get(f"/api/projects/{row['id']}").status_code == 404


def test_team_member_keeps_the_full_project(as_user):
    antoine = as_user("Antoine Pagès")
    avenue = named(antoine, "Requalification de l'avenue")
    assert not avenue["masked"] and avenue["weather"] and avenue["start_date"]
    assert avenue["progress"] is not None


def test_map_and_summary_count_amounts_not_details(as_user):
    marc = as_user("Marc Lefèvre")
    rows = marc.get("/api/map").json()["projects"]
    hidden = masked_rows(rows)
    assert hidden and all(
        r["weather"] is None
        and r["progress"] is None
        and r["delta_weeks"] is None
        and r["stale_days"] is None
        and r["start_date"] is None
        and r["method"] is None
        and r["team_id"] is None
        and r["fiscal_year"] is None
        for r in hidden
    )
    summary = marc.get("/api/portfolio/summary").json()
    # La météo ne compte que les projets lisibles ; le nombre de projets et les montants, tous
    assert sum(summary["weather"].values()) == summary["projects"] - len(hidden)


def test_peak_keeps_the_rank_not_the_dates(as_user):
    marc = as_user("Marc Lefèvre")
    view = marc.get("/api/peak")
    assert view.status_code == 200, view.text
    hidden = [p for p in view.json()["projects"] if p["masked"]]
    assert hidden and all(
        p["name"] in ("Projet non visible", "Projet confidentiel") for p in hidden
    )
    # Le pilote voit le poids d'un projet confidentiel : le libellé le dit (1.0.6, constat 0.9.3)
    assert any(p["name"] == "Projet confidentiel" for p in hidden)
    for p in hidden:
        assert p["start"] is None and p["end"] is None and p["delta_weeks"] is None
        assert p["baseline_end"] is None and p["planned_end"] is None
        assert p["rank"] is not None


def test_plan_shows_a_total_never_a_row(as_user):
    marc = as_user("Marc Lefèvre")
    plan = marc.get("/api/plan").json()
    assert not masked_rows(flat(plan["projects"]))
    assert plan["confidential"]["count"] == 1
    antoine = as_user("Antoine Pagès")
    assert antoine.get("/api/plan").json()["confidential"] is None
