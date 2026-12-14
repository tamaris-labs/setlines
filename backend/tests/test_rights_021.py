"""Droits corrigés par la 0.2.1 (vérification par profils du 17 novembre 2026, R1 à R6, Q3, Q6).

Invité client lecteur (Pierre Lemaire, Hydris Énergie, sur l'Unité de méthanisation), pilote d'une
BU (Leïla Mansouri), chef de projet (Julien Faure) : démonstration d'entreprise d'Orvane.
"""

import pytest

from demo.seed_company import seed_company_demo


@pytest.fixture()
def company_demo(db):
    with db() as s:
        assert seed_company_demo(s) is not None
        s.commit()


def _as(anonymous, name):
    personas = anonymous.get("/api/auth/personas").json()
    person = next(p for p in personas if p["user"]["name"] == name and p.get("lang", "fr") == "fr")
    anonymous.cookies.clear()
    assert (
        anonymous.post("/api/auth/demo", json={"user_id": person["user"]["id"]}).status_code == 200
    )
    return anonymous


def _flat(projects):
    out = []
    for p in projects:
        out += [p, *_flat(p.get("children") or [])]
    return out


def _project(c, name):
    return next(p for p in _flat(c.get("/api/projects").json()) if p["name"] == name)


def test_guest_reader_sees_only_the_project_crew_without_emails(anonymous, company_demo):
    """R1 : l'invité client ne lit ni le courriel des membres ni les rôles hérités de
    l'organisation ; l'équipe interne garde les courriels."""
    c = _as(anonymous, "Pierre Lemaire")
    pid = _project(c, "Unité de méthanisation")["id"]
    crew = c.get(f"/api/projects/{pid}/crew")
    assert crew.status_code == 200
    members = crew.json()["members"]
    assert members, "l'équipe du projet reste lisible"
    assert all(m["source"] == "Ce projet" for m in members)
    assert all(m["user"] is None or m["user"]["email"] is None for m in members)

    c = _as(anonymous, "Julien Faure")
    members = c.get(f"/api/projects/{pid}/crew").json()["members"]
    assert any(m["user"] and m["user"]["email"] for m in members)


def test_guest_reader_does_not_read_risks_nor_weather_comments(anonymous, company_demo):
    """Q3 : risques et commentaires de météo retirés à l'invité qui ne mène pas le projet."""
    c = _as(anonymous, "Pierre Lemaire")
    pid = _project(c, "Unité de méthanisation")["id"]
    detail = c.get(f"/api/projects/{pid}").json()
    assert detail["risks"] == []
    assert detail["weather_history"] == []

    c = _as(anonymous, "Julien Faure")
    detail = c.get(f"/api/projects/{pid}").json()
    assert detail["risks"], "le chef de projet lit toujours ses risques"


def test_quality_is_for_members_only(anonymous, company_demo):
    """R2 : la Qualité des données, refusée à l'invité comme son écran."""
    assert _as(anonymous, "Pierre Lemaire").get("/api/quality").status_code == 403
    assert _as(anonymous, "Julien Faure").get("/api/quality").status_code == 200


def test_bu_pilot_does_not_read_other_projects_spend_on_contracts(anonymous, company_demo):
    """R3 : un pilote de BU ne lit, sur un marché, que l'engagé des projets dont il voit les
    montants ; ni « autres projets » ni consommé global."""
    c = _as(anonymous, "Leïla Mansouri")
    procurement = c.get("/api/procurement").json()
    for contract in procurement["contracts"]:
        if "consumed" not in contract:
            continue
        mine = round(sum(p["committed"] for p in contract["projects"]), 2)
        assert contract.get("others", 0) == 0
        assert contract["consumed"] == mine
    # Contre-vérification : un marché engagé surtout par d'autres projets n'est pas dit « 0 € »,
    # il est signalé partiel (l'écran le dit)
    assert any(k.get("partial") for k in procurement["contracts"])

    c = _as(anonymous, "Nathalie Perrin")  # administratrice : tout le marché
    whole = c.get("/api/procurement").json()["contracts"]
    assert any(k.get("others") or k["projects"] for k in whole if "consumed" in k)


def test_client_revenue_tile_for_the_project_manager(anonymous, company_demo):
    """Q6 : le chef de projet lit le chiffre d'affaires de ses projets clients dans la synthèse,
    comme sur leurs fiches."""
    c = _as(anonymous, "Julien Faure")
    summary = c.get("/api/portfolio/summary").json()
    assert summary["client_projects"] > 0
    assert summary["revenue_planned"] is not None


def test_request_estimate_follows_the_amounts_rule(as_user):
    """R4 : le montant estimé d'une demande n'est lu que par qui l'instruit et par la lecture de
    direction, pas par la lectrice ni le contributeur qui l'a déposée."""
    for name in ("Nadia Haddad", "Thomas Roux"):
        rows = as_user(name).get("/api/requests").json()
        assert rows, name
        assert all(r["estimate_budget"] is None for r in rows), name
    rows = as_user("Sophie Garnier").get("/api/requests").json()
    assert any(r["estimate_budget"] is not None for r in rows)
