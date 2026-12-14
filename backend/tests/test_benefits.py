"""Bénéfices attendus et bilan de clôture (lot EC, rc.12)."""

from types import SimpleNamespace

from app.portfolio.benefits import monetary, reached, summarize


def flat(projects):
    out = []
    for p in projects:
        out += [p, *flat(p["children"])]
    return out


def named(client, name):
    return next(p for p in flat(client.get("/api/projects").json()) if p["name"] == name)


def test_reached_reads_the_direction_from_the_baseline():
    assert reached(92, 98, 99.4) is True  # hausse attendue, dépassée
    assert reached(18000, 6000, 7200) is False  # baisse attendue, pas encore obtenue
    assert reached(30, 5, 4) is True
    assert reached(None, 80, 80) is True  # sans départ : une hausse
    assert reached(0, 80, None) is None  # pas encore mesuré
    assert reached(0, None, 12) is None  # sans cible : on ne sait pas


def test_only_euro_units_are_amounts():
    assert monetary("€/an") and monetary("k€") and monetary("euros par an") and monetary("EUR")
    assert not monetary("%") and not monetary("tickets/mois") and not monetary(None)
    assert not monetary("heures")


def test_summary_counts_closed_projects_and_measures():
    b = lambda base, target, actual: SimpleNamespace(baseline=base, target=target, actual=actual)  # noqa: E731
    rows = [
        ("a", "Mesuré", [b(92, 98, 99), b(10, 5, 7)]),
        ("b", "À mesurer", [b(0, 60, None)]),
        ("c", "Sans bénéfice", []),
    ]
    s = summarize(rows)
    assert s["closed"] == 3 and s["with_benefits"] == 2 and s["measured_projects"] == 1
    assert s["benefits"] == 3 and s["benefits_measured"] == 2 and s["benefits_reached"] == 1
    assert [p["name"] for p in s["to_measure"]] == ["À mesurer"]


def test_benefits_follow_the_request_into_the_project(client, as_user):
    as_user("Nadia Haddad")
    opts = client.get("/api/requests/options").json()
    numerique = next(p["id"] for p in opts["portfolios"] if p["name"].startswith("Numérique"))
    rid = client.post(
        "/api/requests",
        json={
            "title": "Affichage dynamique en mairie",
            "need": "Remplacer les panneaux papier de l'accueil par des écrans tenus à jour.",
            "portfolio_id": numerique,
            "org_unit_id": opts["org_units"][0]["id"],
            "desired_date": "2027-09-01",
        },
    ).json()["id"]
    made = client.post(
        f"/api/requests/{rid}/benefits",
        json={
            "label": "Moins de questions à l'accueil",
            "indicator": "Questions d'orientation par jour",
            "unit": "questions/jour",
            "baseline": 40,
            "target": 20,
            "target_date": "2027-12-31",
        },
    )
    assert made.status_code == 201, made.text
    bid = made.json()["id"]
    # Le résultat ne se saisit pas sur la demande
    assert client.patch(f"/api/benefits/{bid}", json={"actual": 18}).status_code == 422
    assert client.patch(f"/api/benefits/{bid}", json={"target": 15}).json()["target"] == 15

    as_user("Sophie Garnier")
    # Le bénéfice chiffré vaut bénéfice attendu (P2, 0.6.5) : la demande est complète
    assert client.get(f"/api/requests/{rid}").json()["missing"] == []
    accepted = client.post(f"/api/requests/{rid}/status", json={"status": "accepted"})
    assert accepted.status_code == 200
    # Décidée : la demande ne se modifie plus, ses bénéfices non plus
    assert client.get(f"/api/requests/{rid}/benefits").json()["can_edit"] is False
    assert client.post(f"/api/requests/{rid}/benefits", json={"label": "Autre"}).status_code == 403
    project = client.post(
        f"/api/requests/{rid}/project",
        json={"template_id": "simple", "start_date": "2027-01-04"},
    ).json()
    listed = client.get(f"/api/projects/{project['id']}/benefits").json()
    assert [b["label"] for b in listed["benefits"]] == ["Moins de questions à l'accueil"]
    assert listed["benefits"][0]["request_id"] == rid and listed["can_edit"]
    assert not listed["closed"] and listed["outcome"]["delivered"] is None
    side = client.get(f"/api/requests/{rid}/benefits").json()
    assert side["project_id"] == project["id"] and side["benefits"][0]["target"] == 15
    activity = client.get(f"/api/projects/{project['id']}/activity").json()
    assert any("repris de la demande" in a["summary"] for a in activity)

    # Le bilan s'écrit à la clôture ; une mesure peut venir après
    pid = project["id"]
    outcome = {"delivered": "partial", "adopted": "too_early", "note": "Écrans posés"}
    assert client.put(f"/api/projects/{pid}/outcome", json=outcome).status_code == 409
    # Une demande acceptée crée un projet en préparation (rc.27) : il se lance avant de se clore
    assert project["status"] == "draft"
    assert client.post(f"/api/projects/{pid}/launch").status_code == 200
    assert client.patch(f"/api/projects/{pid}", json={"status": "done"}).status_code == 200
    saved = client.put(f"/api/projects/{pid}/outcome", json=outcome)
    assert saved.status_code == 200 and saved.json()["adopted"] == "too_early"
    assert saved.json()["on"]  # date du bilan : aujourd'hui par défaut
    bid = listed["benefits"][0]["id"]
    measured = client.patch(f"/api/benefits/{bid}", json={"actual": 14, "comment": "Relevé"})
    assert measured.status_code == 200
    assert measured.json()["reached"] is True and measured.json()["measured_on"]
    summary = client.get("/api/benefits/summary").json()
    assert summary["measured_projects"] >= 1


def test_the_demo_shows_a_closed_project_with_measured_results(client, as_user):
    closed = named(client, "Raccordement fibre des caméras")
    assert closed["status"] == "done" and closed["kind"] == "subproject"
    data = client.get(f"/api/projects/{closed['id']}/benefits").json()
    assert data["closed"] and data["outcome"]["delivered"] == "yes"
    assert data["outcome"]["adopted"] == "yes"
    by = {b["label"]: b for b in data["benefits"]}
    assert by["Images des caméras toujours disponibles"]["reached"] is True
    assert by["Coût des liaisons louées"]["reached"] is False
    assert by["Coût des liaisons louées"]["actual"] == 7200
    summary = client.get("/api/benefits/summary").json()
    # Deux projets clos : le raccordement fibre et la visioconférence du programme (#389)
    assert summary["closed"] == 2 and summary["measured_projects"] == 2
    assert summary["benefits_measured"] == 4 and summary["benefits_reached"] == 3
    assert [p["name"] for p in summary["to_measure"]] == ["Raccordement fibre des caméras"]
    # Projets suivis depuis leur demande d'origine
    m365 = named(client, "Messagerie et agendas")
    rows = client.get(f"/api/projects/{m365['id']}/benefits").json()["benefits"]
    assert len(rows) == 2 and all(b["request_id"] for b in rows)

    # Une lectrice voit les bénéfices, mais pas ceux exprimés en euros
    as_user("Julie Bernard")
    euros = {"label": "Licences de l'ancienne messagerie", "unit": "€/an", "baseline": 40000}
    made = client.post(f"/api/projects/{m365['id']}/benefits", json={**euros, "target": 0})
    assert made.status_code == 201 and made.json()["target"] == 0
    as_user("Nadia Haddad")
    seen = client.get(f"/api/projects/{m365['id']}/benefits").json()
    by = {b["label"]: b for b in seen["benefits"]}
    cost = by["Licences de l'ancienne messagerie"]
    assert cost["amounts_hidden"] and cost["baseline"] is None and cost["target"] is None
    assert by["Moins d'incidents de messagerie au support"]["baseline"] == 45
    assert not seen["can_edit"]
    # Le sous-projet clos de la vidéoprotection (restreint) reste hors de sa vue
    assert client.get(f"/api/projects/{closed['id']}/benefits").status_code == 404
    assert client.get("/api/benefits/summary").json()["closed"] == 0


def test_benefits_are_exported_with_the_organisation(db):
    from app.core.privacy import collect, tables

    assert "benefit" in {t.name for t in tables()}
    with db() as s:
        from demo.seed import demo_tenant

        data = collect(s, demo_tenant(s).id)
    # dont celui de la demande D-2 (C9) et les 26 du programme « Autonomie numérique » (#389)
    assert len(data["benefit"]) == 34


def test_seed_benefits_reach_a_demo_already_in_place(db):
    from sqlalchemy import delete, func, select

    from app.models import Benefit, Project
    from demo.seed import demo_tenant, seed_benefits

    with db() as s:
        tenant = demo_tenant(s)
        s.execute(delete(Benefit))
        s.commit()
        projects = s.scalar(select(func.count()).select_from(Project))
        seed_benefits(s, tenant)
        seed_benefits(s, tenant)  # une seule fois
        assert s.scalar(select(func.count()).select_from(Benefit)) == 8  # D-2 compris (C9)
        assert s.scalar(select(func.count()).select_from(Project)) == projects
