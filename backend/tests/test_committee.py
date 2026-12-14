"""Comité de portefeuille : un programme porte le cumul de ses sous-projets (audit 0.1.10, B2)."""

import uuid

from app.governance.committee import consolidated
from app.models import ProjectStatus


def row(name, parent=None, **values):
    base = {
        "id": uuid.uuid4(),
        "name": name,
        "kind": "project",
        "masked": False,
        "parent_id": parent,
        "status": ProjectStatus.active,
        "weather": None,
        "progress": 0,
        "budget_planned": 0.0,
        "budget_committed": 0.0,
        "budget_spent": 0.0,
        "delta_weeks": None,
        "protected_risk": False,
        "risk_max": None,
    }
    return {**base, **values}


def test_programme_carries_its_children():
    prog = row("Vidéoprotection", weather="calm")
    north = row(
        "Nord",
        prog["id"],
        weather="rough",
        progress=20,
        budget_planned=300.0,
        budget_committed=100.0,
        delta_weeks=3,
        protected_risk=True,
        risk_max=12,
    )
    south = row("Sud", prog["id"], weather="calm", progress=60, budget_planned=100.0)
    draft = row("Est", prog["id"], status=ProjectStatus.draft, budget_planned=999.0)
    out = consolidated([prog, north, south, draft])
    p = out[prog["id"]]
    assert p["budget_planned"] == 400.0 and p["budget_committed"] == 100.0
    assert p["progress"] == 30  # (300 × 20 + 100 × 60) / 400
    assert p["weather"] == "rough"  # 75 % du budget en grosse mer
    assert p["delta_weeks"] == 3 and p["protected_risk"] and p["risk_max"] == 12
    assert out[north["id"]] is north


def test_an_empty_subprogramme_is_not_a_leaf():
    """Panel de la 0.8.2 (architecte) : un sous-programme créé vide n'entre pas dans le cumul de
    son programme comme une feuille à zéro."""
    prog = row("Programme")
    a = row("A", prog["id"], weather="calm", progress=60, budget_planned=100.0)
    empty = row("Sous-programme vide", prog["id"], kind="program", weather="rough")
    p = consolidated([prog, a, empty])[prog["id"]]
    assert p["budget_planned"] == 100.0 and p["progress"] == 60 and p["weather"] == "calm"


def test_a_hidden_amount_hides_the_total():
    prog = row("Programme")
    a = row("A", prog["id"], weather="swell", budget_planned=None)
    b = row("B", prog["id"], weather="calm", budget_planned=50.0)
    p = consolidated([prog, a, b])[prog["id"]]
    assert p["budget_planned"] is None
    assert p["weather"] == "calm"  # chacun compte pour un : 0 % en grosse mer


def test_demo_committee_shows_what_needs_attention(as_user):
    """Le comité de la démo : programmes cumulés, projets en difficulté, confidentiel masqué."""
    sophie = as_user("Sophie Garnier")
    rows = sophie.get("/api/committees").json()
    demo = next(c for c in rows if c["title"] == "Comité du numérique")
    lines = sophie.get(f"/api/committees/{demo['id']}").json()["lines"]
    by_name = {line["name"]: line for line in lines}
    video = by_name["Vidéoprotection, phase 2"]
    assert video["budget_planned"] and video["weather"] == "rough"
    assert by_name["Renouvellement des postes"]["weather"] == "rough"
    assert any(line["masked"] for line in lines)


def test_prepared_committee_lists_programmes_in_difficulty(as_user):
    """Inscription d'office : un programme dont un sous-projet est en grosse mer y entre."""
    sophie = as_user("Sophie Garnier")
    made = sophie.post("/api/committees", json={"title": "Revue", "held_on": "2026-12-01"})
    names = {line["name"] for line in made.json()["lines"]}
    assert "Vidéoprotection, phase 2" in names
    assert "Rénovation énergétique des écoles" in names


def test_dossier_workbook_prints_on_a4_landscape(as_user):
    from io import BytesIO

    from openpyxl import load_workbook

    sophie = as_user("Sophie Garnier")
    made = sophie.post("/api/committees", json={"title": "Revue", "held_on": "2026-12-01"}).json()
    got = sophie.get(f"/api/committees/{made['id']}/dossier.xlsx")
    assert got.status_code == 200
    sheet = load_workbook(BytesIO(got.content))["Dossier"]
    assert sheet.page_setup.orientation == "landscape"
    assert sheet.sheet_properties.pageSetUpPr.fitToPage
    assert sheet.print_title_rows
    # Code lisible en première colonne (0.8.4)
    header = next(r for r in range(1, 10) if sheet.cell(r, 2).value == "Projet")
    assert sheet.cell(header, 1).value == "Code"
    # Le filtre s'arrête avant la ligne Total (audit 0.1.18, contrôleur A10)
    last = int(sheet.auto_filter.ref.split(":")[1].lstrip("ABCDEFGHIJKLMNOPQRSTUVWXYZ"))
    total = next(
        r for r in range(1, sheet.max_row + 1) if str(sheet.cell(r, 2).value).startswith("Total")
    )
    assert last < total


def test_dossier_says_why_a_slipped_project_is_listed(db, as_user):
    """Une fin reculée depuis le lancement se lit sur la ligne du dossier (audit pilote, M2)."""
    from datetime import timedelta

    from sqlalchemy import select

    from app.models import Project

    with db() as session:
        p = session.scalars(select(Project).where(Project.name == "Éclairage public LED")).one()
        p.reference = {**(p.reference or {}), "end_date": str(p.end_date - timedelta(days=15))}
        session.commit()
        pid = str(p.id)
    sophie = as_user("Sophie Garnier")
    made = sophie.post(
        "/api/committees",
        json={"title": "Revue", "held_on": "2026-12-01", "project_ids": [pid]},
    ).json()
    line = next(x for x in made["lines"] if x["id"] == pid)
    assert line["slip_weeks"] == 3


def test_a_draft_project_has_no_overdue_milestone(db, as_user):
    """Un projet en préparation n'est pas en retard (audit demandeur 0.1.11, M1)."""
    from datetime import date, timedelta

    from sqlalchemy import select

    from app.models import Project, Task, TaskKind

    with db() as session:
        p = session.scalars(select(Project).where(Project.status == ProjectStatus.draft)).first()
        m = next(t for t in p.tasks if t.kind == TaskKind.milestone) if p.tasks else None
        if m is None:
            m = Task(tenant_id=p.tenant_id, project_id=p.id, kind=TaskKind.milestone, name="J")
            session.add(m)
        m.start_date = m.end_date = date.today() - timedelta(days=5)
        m.done = False
        session.commit()
        pid = p.id
    sophie = as_user("Sophie Garnier")
    got = sophie.get(f"/api/projects/{pid}").json()
    assert got["milestones"] and not any(x["overdue"] for x in got["milestones"])


def test_dossier_lines_say_why_they_are_listed(as_user):
    """Chaque ligne lisible dit pourquoi elle est inscrite, même choisie à la main (N38)."""
    sophie = as_user("Sophie Garnier")
    made = sophie.post("/api/committees", json={"title": "Revue", "held_on": "2026-12-01"}).json()
    readable = [x for x in made["lines"] if not x["masked"]]
    assert readable and all(x["reasons"] for x in readable)
    video = next(x for x in readable if x["name"] == "Vidéoprotection, phase 2")
    assert "rough" in video["reasons"]
    assert all(x["reasons"] == [] for x in made["lines"] if x["masked"])
    calm = next(
        c
        for p in sophie.get("/api/projects").json()
        for c in p["children"]
        if c["name"] == "Authentification multifacteur"
    )
    chosen = sophie.post(
        "/api/committees",
        json={"title": "À la main", "held_on": "2026-12-01", "project_ids": [calm["id"]]},
    ).json()
    assert chosen["lines"][0]["reasons"]


def test_committee_can_be_limited_to_one_department(as_user):
    """Comité limité à une direction (N38) : seuls ses projets sont inscrits d'office."""
    sophie = as_user("Sophie Garnier")
    units = sophie.get("/api/meta").json()["org_units"]
    whole = sophie.post("/api/committees", json={"title": "Tout", "held_on": "2026-12-01"}).json()
    seen = set()
    for unit in units:
        part = sophie.post(
            "/api/committees",
            json={"title": unit["name"], "held_on": "2026-12-01", "org_unit_id": unit["id"]},
        ).json()
        assert len(part["lines"]) <= len(whole["lines"]) or not whole["lines"]
        seen |= {x["id"] for x in part["lines"]}
        assert {x["org_unit"] for x in part["lines"] if not x["masked"]} <= {unit["name"]}
    assert seen
    missing = sophie.post(
        "/api/committees",
        json={"title": "X", "held_on": "2026-12-01", "org_unit_id": str(uuid.uuid4())},
    )
    assert missing.status_code == 404


def test_programme_carries_its_children_in_the_api(as_user):
    """Un programme porte le cumul de ses sous-projets lus dans l'API (N31)."""
    sophie = as_user("Sophie Garnier")
    tree = sophie.get("/api/projects").json()

    def programmes(nodes):
        for n in nodes:
            if n["children"]:
                yield n
                yield from programmes(n["children"])

    found = [p for p in programmes(tree) if not p["masked"]]
    assert found
    for p in found:
        leaves = [c for c in p["children"] if not c["children"] and c["status"] != "draft"]
        if (
            leaves
            and all(c["budget_planned"] is not None for c in leaves)
            and len(leaves) == len(p["children"])
        ):
            assert p["budget_planned"] == sum(c["budget_planned"] for c in leaves)
    video = next(p for p in found if p["name"] == "Vidéoprotection, phase 2")
    assert video["budget_planned"] == 465000.0 and video["progress"] > 0
    assert video["weather"] == "rough"


def test_dossier_gives_the_forecast_end_and_the_worst_open_risk(db, as_user):
    """Le comité lit la fin au rythme constaté et le pire risque ouvert de chaque projet (N12),
    les mêmes que la fiche du projet ; rien pour une ligne confidentielle."""

    from app.models import Project

    sophie = as_user("Sophie Garnier")
    made = sophie.post("/api/committees", json={"title": "Revue", "held_on": "2026-12-01"}).json()
    readable = [x for x in made["lines"] if not x["masked"]]
    with db() as session:
        for line in readable:
            p = session.get(Project, uuid.UUID(line["id"]))
            opened = [r for r in p.risks if not r.closed]
            if p.children:
                assert line["worst_risk"] is None and line["forecast_end"] is None
                continue
            worst = max(opened, key=lambda r: r.criticality).label if opened else None
            assert line["worst_risk"] == worst
            proj = sophie.get(f"/api/projects/{line['id']}/projection").json()
            late = proj["slip_days"] is not None and proj["slip_days"] > 0
            assert line["forecast_slip_days"] == (proj["slip_days"] if late else None)
            assert line["forecast_end"] == (proj["forecast_end"] if late else None)
    assert any(x["worst_risk"] for x in readable)
    assert all(
        x["worst_risk"] is None and x["forecast_end"] is None for x in made["lines"] if x["masked"]
    )


def test_dashboard_watch_says_the_end_slipped(db, as_user):
    """Une fin reculée au-delà de la référence remonte dans « À surveiller » (N9), comme au
    comité, même pour un projet calme."""
    from datetime import timedelta

    from sqlalchemy import select

    from app.models import Project

    with db() as session:
        p = session.scalars(select(Project).where(Project.name == "Éclairage public LED")).one()
        p.reference = {**(p.reference or {}), "end_date": str(p.end_date - timedelta(days=15))}
        session.commit()
        pid = str(p.id)
    # Sous le directeur des services techniques : la liste de la DSI, bornée à douze lignes, est
    # prise par les projets en houle et en grosse mer avant les projets calmes
    watch = as_user("Marc Lefèvre").get("/api/dashboard").json()["watch"]
    line = next((w for w in watch if w["id"] == pid), None)
    assert line is not None, [w["name"] for w in watch]
    assert "fin reculée de 3 sem. depuis le lancement" in line["reasons"]


def test_a_held_committee_freezes_its_dossier_and_records_its_decisions(db, as_user):
    """N5 : tenu, le comité garde son dossier tel qu'à la séance, et chaque décision prise
    rejoint le registre du projet ; rouvert, le dossier se recalcule. Une décision ne vise qu'un
    projet du comité."""
    from app.models import Project, Weather

    sophie = as_user("Sophie Garnier")
    made = sophie.post("/api/committees", json={"title": "Revue", "held_on": "2026-12-01"}).json()
    # Un projet, pas un programme : la météo d'un programme se lit sur ses sous-projets
    line = next(
        x
        for x in made["lines"]
        if not x["masked"] and x["link"] and x["weather"] and x["name"] != "Autonomie numérique"
    )
    pid = line["id"]
    other = next(
        p["id"]
        for p in sophie.get("/api/projects").json()
        if p["id"] not in {x["id"] for x in made["lines"]} and not p.get("masked")
    )
    refused = sophie.patch(
        f"/api/committees/{made['id']}",
        json={"closed": True, "decisions": [{"project_id": other, "text": "Hors comité"}]},
    )
    assert refused.status_code == 403
    # Règle unique (0.5.3) : une décision saisie est au registre aussitôt, sans attendre la clôture
    url = f"/api/committees/{made['id']}/decisions"
    first = sophie.post(url, json={"project_id": pid, "text": "Renfort d'un mois"}).json()
    old = next(d for d in first["decisions"] if d["text"] == "Renfort d'un mois")
    # Le registre ne s'efface pas : la correction remplace la décision
    fixed = {"project_id": pid, "text": "Renfort de deux mois", "replaces_id": old["id"]}
    after = sophie.post(url, json=fixed).json()
    assert [d["text"] for d in after["decisions"]] == ["Renfort de deux mois"]
    assert sophie.post(url, json=fixed).status_code == 409

    held = sophie.patch(f"/api/committees/{made['id']}", json={"closed": True}).json()
    assert held["closed"] and held["frozen_on"]
    assert [d["text"] for d in held["decisions"]] == ["Renfort de deux mois"]
    late = sophie.post(url, json={"project_id": pid, "text": "Après la séance"})
    assert late.status_code == 422
    register = sophie.get(f"/api/projects/{pid}/decisions").json()
    mine = next(d for d in register if d["text"] == "Renfort de deux mois")
    assert mine["meeting"].startswith("Revue du ") and mine["locked"]

    then = line["weather"]
    changed = next(w for w in ("calm", "swell", "rough") if w != then)
    with db() as session:
        session.get(Project, uuid.UUID(pid)).weather = Weather(changed)
        session.commit()
    frozen = sophie.get(f"/api/committees/{made['id']}").json()
    assert next(x for x in frozen["lines"] if x["id"] == pid)["weather"] == then

    reopened = sophie.patch(f"/api/committees/{made['id']}", json={"closed": False}).json()
    assert reopened["frozen_on"] is None
    assert next(x for x in reopened["lines"] if x["id"] == pid)["weather"] == changed
    # Le registre ne se modifie pas : la décision reste inscrite
    assert any(d["text"] == "Renfort de deux mois" for d in reopened["decisions"])
