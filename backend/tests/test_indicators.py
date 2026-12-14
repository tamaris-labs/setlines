"""Carte et tableau de bord (lot L6) : valeurs par projet et droits de chaque profil."""


def carte(client):
    response = client.get("/api/map")
    assert response.status_code == 200, response.text
    return response.json()


def by_name(data):
    return {p["name"]: p for p in data["projects"]}


def test_map_for_the_admin(client):
    data = carte(client)
    rows = by_name(data)
    assert data["org_units"] and data["portfolios"] and data["themes"] and data["types"]
    assert (
        "Requalification de l'avenue" not in rows
        or not rows["Requalification de l'avenue"]["masked"]
    )
    m365 = rows["Messagerie et agendas"]
    assert m365["budget_planned"] > 0 and m365["effort_total"] > 0
    assert m365["effort_left"] <= m365["effort_total"]
    # Le plan courant est la référence : aucun écart de date
    assert m365["delta_weeks"] == 0
    assert m365["org_unit_id"] and m365["portfolio_id"] and m365["top_id"]
    assert any(r["stale_days"] is not None for r in data["projects"])


def test_map_hides_what_the_reader_cannot_see(client, as_user):
    as_user("Nadia Haddad")
    rows = by_name(carte(client))
    assert "Portail citoyen" not in rows  # restreint
    assert "Requalification de l'avenue" not in rows  # confidentiel, pas de pilote
    assert all(r["budget_planned"] is None for r in rows.values())  # lecteur : pas de montants


def test_map_masks_confidential_for_upper_pilots(client, as_user):
    as_user("Marc Lefèvre")
    data = carte(client)
    masked = [r for r in data["projects"] if r["masked"]]
    assert masked, "le pilote voit la ligne masquée du projet confidentiel"
    row = masked[0]
    assert row["name"] == "Projet confidentiel"
    assert row["type_id"] is None and row["theme_ids"] == [] and not row["protected_risk"]
    assert not row["has_plan"]
    assert all(r["name"] != "Requalification de l'avenue" for r in data["projects"])


def test_map_needs_a_session(anonymous):
    assert anonymous.get("/api/map").status_code == 401


def test_map_is_for_members_only(client, as_user):
    as_user("Karim Benali")
    assert client.get("/api/map").status_code == 403
    as_user("Paul Mercier")
    assert client.get("/api/map").status_code == 403


def dashboard(client):
    response = client.get("/api/dashboard")
    assert response.status_code == 200, response.text
    return response.json()


def test_dashboard_for_the_direction(client):
    data = dashboard(client)
    assert data["profile"] == "direction"
    assert data["teams"] and data["teams"][0]["months"]
    assert data["counts"]["scope"] > 5
    assert all(d["date"] >= data["deadlines"][0]["date"] for d in data["deadlines"])


def test_dashboard_for_a_manager(client, as_user):
    as_user("Julie Bernard")
    data = dashboard(client)
    assert data["profile"] == "manager"
    mine = {
        "Messagerie et agendas",
        "Portail citoyen",
        "Création de l'intranet",
        "Guichet unique des demandes d'urbanisme",
    }
    assert {p["name"] for p in data["my_projects"]} == mine
    # Julie Bernard dirige l équipe Applications (N18) : elle voit la sienne, pas les autres
    assert [t["name"] for t in data["teams"]] == ["Applications"]
    assert all(d["project"] in mine for d in data["deadlines"])


def test_dashboard_for_a_contributor_and_a_reader(client, as_user):
    as_user("Thomas Roux")
    data = dashboard(client)
    assert data["profile"] == "contributor" and data["watch"] == []
    assert "Messagerie et agendas" in {p["name"] for p in data["my_projects"]}
    as_user("Nadia Haddad")
    data = dashboard(client)
    # Seul l'intranet, né de sa demande, qu'elle suit en lecture (audit 0.1.10)
    assert data["profile"] == "reader"
    assert [p["name"] for p in data["my_projects"]] == ["Création de l'intranet"]
    names = {w["name"] for w in data["watch"]} | {d["project"] for d in data["deadlines"]}
    assert "Portail citoyen" not in names and "Requalification de l'avenue" not in names


def test_dashboard_for_externals(client, as_user):
    as_user("Karim Benali")
    data = dashboard(client)
    assert data["profile"] == "vendor" and data["teams"] is None
    assert {p["name"] for p in data["my_projects"]} == {"Messagerie et agendas"}
    assert all(p["open_risks"] is None for p in data["my_projects"])  # pas de risques
    assert all(d["project"] == "Messagerie et agendas" for d in data["deadlines"])
    as_user("Paul Mercier")
    data = dashboard(client)
    assert data["profile"] == "guest"
    assert {p["name"] for p in data["my_projects"]} == {"Cuisine centrale"}


def test_map_carries_the_lenses(client):
    """Lentilles de Spot : méthode, équipe principale, exercice du portefeuille."""
    data = client.get("/api/map").json()
    teams = {t["id"]: t["name"] for t in data["teams"]}
    assert "Infrastructure" in teams.values()
    m365 = next(p for p in data["projects"] if p["name"] == "Messagerie et agendas")
    assert m365["method"] == "waterfall" and m365["fiscal_year"]
    assert teams[m365["team_id"]] == "Infrastructure"
