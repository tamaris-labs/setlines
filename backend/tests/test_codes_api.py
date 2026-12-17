"""Codes dans les réponses de l'API (1.2.1, inventaire des noms cités sans code) : le code sort
là où le nom sort déjà, pris sur l'objet lu sous le contexte de droits ; un projet invisible ou
masqué ne donne jamais le sien. Les codes déjà rendus en 1.2.0 sont dans test_codes_partout.py."""

import re
from datetime import date, timedelta

from test_rights import flat, named

P = re.compile(r"P-\d+")
T = re.compile(r"T-\d+")


def project_code(c, name):
    return named(c, name)["code"]


def has(pattern, value):
    return isinstance(value, str) and pattern.fullmatch(value) is not None


# --- Ma semaine, validations, temps d'un projet ---


def test_time_rows_carry_the_task_and_project_codes(as_user):
    thomas = as_user("Thomas Roux")
    week = thomas.get("/api/me/time").json()
    assert week["rows"]
    for row in week["rows"]:
        assert has(T, row["task_code"]) and has(P, row["project_code"]), row
    for state in week["weeks"]:
        assert has(P, state["project_code"]), state
    julie = as_user("Julie Bernard")
    pid = named(julie, "Messagerie et agendas")["id"]
    rows = julie.get(f"/api/projects/{pid}/time").json()["rows"]
    assert rows and all(has(T, r["task_code"]) for r in rows)
    approvals = julie.get("/api/time/approvals").json()
    for item in approvals["items"]:
        assert has(P, item["project_code"])
        assert all(has(T, line["task_code"]) for line in item["lines"] if line["task"] != "?")
    for missing in approvals["missing"]:
        assert has(P, missing["project_code"])


# --- Accueil : arbitrages, séances, échéances, travail, semaine ---


def test_home_lists_carry_codes(as_user):
    sophie = as_user("Sophie Garnier")
    board = sophie.get("/api/dashboard").json()
    items = board["arbitrations"]["items"]
    assert items
    for i in items:
        assert re.fullmatch(r"DA-\d+", i["code"]) and has(P, i["project_code"]), i
    assert board["deadlines"] and all(has(P, d["project_code"]) for d in board["deadlines"])
    mine = sophie.get("/api/me/arbitrations").json()
    assert mine and all(has(P, a["project_code"]) for a in mine)
    week = sophie.get("/api/portfolio/week", params={"scope": "all"}).json()
    assert week["decisions"]
    for d in week["decisions"]:
        assert re.fullmatch(r"DA-\d+", d["code"]) and has(P, d["project_code"]), d
    julie = as_user("Julie Bernard")
    meetings = julie.get("/api/me/meetings").json()
    assert all(has(P, m["project_code"]) for m in meetings)
    work = as_user("Thomas Roux").get("/api/me/work").json()
    assert work and all(has(P, w["project_code"]) for w in work)


def _milestone_day(client) -> date:
    """Date d'un jalon que la personne lit : la fenêtre du test suit les données, sans dépendre
    du jour où il tourne ni des dates de la démonstration (Pilote 1.2, relecture)."""
    for p in flat(client.get("/api/projects").json()):
        for task in client.get(f"/api/projects/{p['id']}/plan").json().get("tasks", []):
            if task["kind"] == "milestone" and task.get("start_date"):
                return date.fromisoformat(task["start_date"])
    raise AssertionError("aucun jalon lisible")


def test_agenda_events_carry_codes(as_user):
    julie = as_user("Julie Bernard")
    start = _milestone_day(julie) - timedelta(days=1)
    events = julie.get(
        "/api/me/agenda",
        params={
            "start": start.isoformat(),
            "end": (start + timedelta(days=60)).isoformat(),
            "scope": "all",
        },
    ).json()
    with_project = [e for e in events if e["project_id"]]
    assert with_project and all(has(P, e["project_code"]) for e in with_project)
    milestones = [e for e in events if e["kind"] == "milestone"]
    assert milestones and all(has(T, e["code"]) for e in milestones)
    assert all(e["code"] is None for e in events if e["kind"] in ("absence", "plan"))


# --- Portefeuille : risques, bénéfices, conformité, budget, charge ---


def test_portfolio_views_carry_project_codes(client):
    matrix = client.get("/api/risks/matrix").json()
    project_risks = [r for r in matrix["risks"] if r["scope"] == "project"]
    assert project_risks and all(has(P, r["project_code"]) for r in project_risks)
    assert all(r["project_code"] is None for r in matrix["risks"] if r["scope"] != "project")
    roi = client.get("/api/roi/summary").json()
    assert all(has(P, p["code"]) for p in roi["projects"])
    summary = client.get("/api/benefits/summary").json()
    assert all(has(P, p["code"]) for p in summary["to_measure"])
    compliance = client.get("/api/compliance/portfolio").json()
    assert all(has(P, p["code"]) for p in compliance.get("projects", []))
    procurement = client.get("/api/procurement").json()
    for contract in procurement["contracts"]:
        assert all(has(P, p["code"]) for p in contract.get("projects", []))
    demand = client.get("/api/teams/demand").json()
    cells = [p for t in demand["teams"] for c in t["cells"] for p in c["projects"]]
    assert cells and all(has(P, p["code"]) for p in cells)
    portfolios = [p["portfolio"] for p in flat(client.get("/api/projects").json())]
    assert any(p and re.fullmatch(r"PF-\d+", p["code"]) for p in portfolios)


def test_person_load_names_its_projects_with_codes(client):
    rows = []
    for person in client.get("/api/load/people").json()["people"]:
        rows += client.get(f"/api/load/people/{person['user_id']}").json()["projects"]
    named_rows = [p for p in rows if p["project_id"]]
    assert named_rows and all(has(P, p["code"]) for p in named_rows)
    assert all(p["code"] is None for p in rows if not p["project_id"])


# --- Projet : flux, qualité, corbeille ---


def test_flow_quality_and_trash_carry_codes(as_user):
    julie = as_user("Julie Bernard")
    pid = named(julie, "Messagerie et agendas")["id"]
    flow = julie.get(f"/api/projects/{pid}/flow").json()
    assert all(has(T, a["code"]) for a in flow["aging"])
    v = julie.get(f"/api/projects/{pid}/v-metrics").json()
    assert v["milestones"] and all(has(T, m["code"]) for m in v["milestones"])
    quality = julie.get("/api/quality").json()["projects"]
    assert quality and all(has(P, p["code"]) for p in quality)
    for p in quality:
        for f in p["findings"]:
            if f["code"] in ("late_tasks", "milestone_past", "protected_late"):
                assert T.search(f["message"]), f["message"]
    milestone = julie.get(f"/api/projects/{pid}").json()["milestones"][-1]
    assert julie.delete(f"/api/milestones/{milestone['id']}").status_code == 204
    listed = julie.get(f"/api/projects/{pid}/trash").json()
    assert listed[0]["label"] == milestone["name"] and listed[0]["code"] == milestone["code"]


# --- Agile, programme, sites, dépendances, support de séance ---


def test_programme_and_agile_views_carry_codes(client):
    portal = named(client, "Portail citoyen")["id"]
    sprints = client.get(f"/api/projects/{portal}/plan").json()["sprints"]
    assert sprints
    for s in sprints:
        # Inter-sprint compris : son code est celui de la liste des sprints et de la recherche
        assert re.fullmatch(r"SP-\d+", s["code"]), s
    schools = named(client, "Rénovation énergétique des écoles")["id"]
    rows = client.get(f"/api/projects/{schools}/timeline").json()["rows"]
    assert rows and all(has(P, r["code"]) for r in rows)
    benefits = client.get(f"/api/projects/{schools}/benefits/programme").json()["rows"]
    assert all(has(P, r["project"]["code"]) for r in benefits)
    copil = next(
        m for m in client.get(f"/api/projects/{schools}/meetings").json() if m["kind"] == "copil"
    )
    support = client.get(f"/api/meetings/{copil['id']}").json()["support"]
    assert support["milestones"] and all(has(T, m["code"]) for m in support["milestones"])
    sites = client.get("/api/sites").json()["sites"]
    shown = [p for s in sites for p in s["projects"]]
    assert shown and all(has(P, p["code"]) for p in shown)
    links = []
    for p in flat(client.get("/api/projects").json()):
        d = client.get(f"/api/projects/{p['id']}/dependencies")
        if d.status_code == 200:
            links += d.json()["waits_for"] + d.json()["blocks"]
    assert links
    for link in links:
        assert has(P, link["code"]) if link["project_id"] else link["code"] is None


# --- Échanges et recherche ---


def test_search_and_code_lookup_carry_the_project_code(client):
    pid = named(client, "Messagerie et agendas")["id"]
    code = project_code(client, "Messagerie et agendas")
    task = next(
        t for t in client.get(f"/api/projects/{pid}/plan").json()["tasks"] if t["kind"] == "task"
    )
    found = client.get("/api/search", params={"q": task["name"][:12]}).json()
    hit = next(t for t in found["tasks"] if t["id"] == task["id"])
    assert hit["project_code"] == code
    for group in ("messages", "files"):
        assert all(has(P, x["project_code"]) for x in found[group])
    looked = client.get("/api/codes", params={"q": task["code"]}).json()
    assert looked[0]["project"] == "Messagerie et agendas" and looked[0]["project_code"] == code


def test_my_exchanges_carry_codes(as_user):
    julie = as_user("Julie Bernard")
    pid = named(julie, "Messagerie et agendas")["id"]
    task = next(
        t for t in julie.get(f"/api/projects/{pid}/plan").json()["tasks"] if t["kind"] == "task"
    )
    posted = julie.post(f"/api/threads/task/{task['id']}/comments", json={"body": "Point d'étape"})
    assert posted.status_code in (200, 201), posted.text
    mine = julie.get("/api/exchanges").json()
    row = next(e for e in mine if e["target_id"] == task["id"])
    assert row["code"] == task["code"]
    assert row["project_code"] == project_code(julie, "Messagerie et agendas")


# --- Droits : aucun code d'un projet qu'on ne lit pas ---


def _seen(c) -> str:
    """Tout ce que la personne lit dans les réponses touchées par les codes (1.2.1)."""
    # Contrôle d'absence : vrai sur toute fenêtre ; celle-ci a des jalons dans la démonstration
    # actuelle, pour que le contrôle porte sur quelque chose
    start = date(2026, 12, 17)
    urls = [
        "/api/me/time",
        "/api/me/work",
        "/api/me/arbitrations",
        "/api/me/meetings",
        f"/api/me/agenda?start={start}&end={start + timedelta(days=60)}&scope=all",
        "/api/dashboard",
        "/api/portfolio/week?scope=all",
        "/api/risks/matrix",
        "/api/roi/summary",
        "/api/benefits/summary",
        "/api/compliance/portfolio",
        "/api/procurement",
        "/api/teams/demand",
        "/api/quality",
        "/api/exchanges",
        "/api/search?q=avenue",
        "/api/peak",
        "/api/sites",
    ]
    return "\n".join(r.text for r in (c.get(u) for u in urls) if r.status_code == 200)


def test_no_code_of_a_project_one_cannot_read(as_user):
    antoine = as_user("Antoine Pagès")  # équipage du projet confidentiel
    secret = project_code(antoine, "Requalification de l'avenue")
    assert has(P, secret)
    # Pilote (ligne masquée), lectrice (rien), prestataire : jamais son code
    for name in ("Marc Lefèvre", "Nadia Haddad", "Karim Benali"):
        text = _seen(as_user(name))
        assert not re.search(rf"\b{secret}\b", text), name
    marc = as_user("Marc Lefèvre")
    assert marc.get("/api/codes", params={"q": secret}).json() == []


def test_a_vendor_reads_only_the_code_of_its_project(as_user):
    karim = as_user("Karim Benali")
    own = {p["code"] for p in flat(karim.get("/api/projects").json())}
    text = _seen(karim)
    assert set(P.findall(text)) <= own, set(P.findall(text)) - own
