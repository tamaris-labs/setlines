"""Chiffres cohérents d'un écran à l'autre (0.2.1, lot 3 : C1 à C7)."""

from datetime import date

from app.portfolio.api import fiscal_year


def test_c2_the_fiscal_year_is_the_same_for_every_profile(as_user):
    """C2 : Sophie (toute l'organisation) et Marc (sa direction) affichent le même exercice."""
    years = {
        as_user(n).get("/api/meta").json()["fiscal_year"]
        for n in ("Sophie Garnier", "Marc Lefèvre", "Isabelle Moreau", "Hélène Vidal")
    }
    assert len(years) == 1 and None not in years


def test_c2_fiscal_year_rule():
    today = date(2026, 10, 25)
    spans = [
        (date(2027, 1, 1), date(2027, 6, 30)),
        (date(2027, 3, 1), date(2028, 2, 29)),
        (date(2026, 9, 1), date(2026, 12, 31)),
    ]
    assert fiscal_year(spans, today) == 2026  # l'année en cours, couverte (rejeu du 18/11)
    assert fiscal_year(spans[:2], today) == 2027
    assert fiscal_year([], today) == 2026
    assert fiscal_year([(None, None)], today) == 2026


def _orvane(anonymous, db, name):
    from demo.seed_company import NAME, seed_company_demo

    with db() as s:
        seed_company_demo(s)
        s.commit()
    personas = anonymous.get("/api/auth/personas").json()
    person = next(p for p in personas if p["user"]["name"] == name and p["organisation"] == NAME)
    assert (
        anonymous.post("/api/auth/demo", json={"user_id": person["user"]["id"]}).status_code == 200
    )
    return anonymous


def test_c1_a_preparing_project_is_out_of_the_roi_list(anonymous, db):
    """C1 (Orvane 8) : « Poste de travail Linux », en préparation, n'entre pas dans la liste du
    retour sur investissement, comme il n'entre dans aucun total."""
    c = _orvane(anonymous, db, "Olivier Marchand")
    names = [r["name"] for r in c.get("/api/roi/summary").json()["projects"]]
    assert names and "Poste de travail Linux" not in names


def test_c1_dashboard_counts_only_projects_in_progress_for_every_profile(as_user, db):
    """C1 (Orvane 14) : la phrase d'une responsable ne compte que ses projets en cours, comme la
    liste ; un projet en préparation reste dans « Mes projets », hors du chiffre."""
    import uuid

    from app.models import Project, ProjectStatus

    julie = as_user("Julie Bernard")
    before = julie.get("/api/dashboard").json()
    assert before["profile"] == "manager"
    target = before["my_projects"][0]
    with db() as s:
        s.get(Project, uuid.UUID(target["id"])).status = ProjectStatus.draft
        s.commit()
    after = as_user("Julie Bernard").get("/api/dashboard").json()
    assert after["counts"]["scope"] == before["counts"]["scope"] - 1
    assert target["id"] in [p["id"] for p in after["my_projects"]]


def test_c6_the_new_projects_count_matches_the_names():
    """C6 : « 5 projet(s) depuis » suivi de quatre noms seulement."""
    from app.arbitrage.replay import new_projects_text

    assert new_projects_text(["A", "B"]) == "2 projet(s) depuis : A, B."
    assert new_projects_text(list("ABCDE")) == "5 projet(s) depuis : A, B, C, D et 1 autre(s)."
