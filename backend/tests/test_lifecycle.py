"""Cycle de vie d'un projet (rc.27, options B et C) : en préparation, lancé, écarts motivés."""

from app.models import Project, ProjectStatus
from app.projects.lifecycle import reference_of


def _draft(as_user):
    """Marc Lefèvre (pilote des services techniques) monte un projet en préparation."""
    marc = as_user("Marc Lefèvre")
    pf = marc.get("/api/projects/new/options").json()["portfolios"][0]["id"]
    body = {
        "name": "Halle couverte",
        "template_id": "simple",
        "start_date": "2027-01-04",
        "portfolio_id": pf,
        "budget_planned": 120000,
        "draft": True,
    }
    r = marc.post("/api/projects", json=body)
    assert r.status_code == 201, r.text
    return r.json()


def test_a_project_created_active_is_launched_at_creation(as_user):
    """Retour du 15 novembre 2026 : sans date de lancement ni météo déclarée, un projet tout juste
    créé affichait « Sans nouvelles, aucune météo déclarée » sous sa météo « Calme »."""
    marc = as_user("Marc Lefèvre")
    pf = marc.get("/api/projects/new/options").json()["portfolios"][0]["id"]
    body = {
        "name": "Préau",
        "template_id": "simple",
        "start_date": "2027-01-04",
        "portfolio_id": pf,
    }
    r = marc.post("/api/projects", json=body)
    assert r.status_code == 201, r.text
    assert r.json()["status"] == "active" and r.json()["launched_at"]


def test_a_draft_is_seen_by_its_team_pilots_and_admin_only(as_user, client):
    project = _draft(as_user)
    assert project["status"] == "draft" and project["launched_at"] is None
    assert project["reference"] is None
    # Lectrice des projets ouverts : un projet en préparation lui reste introuvable
    nadia = as_user("Nadia Haddad")
    assert nadia.get(f"/api/projects/{project['id']}").status_code == 404
    assert project["id"] not in {p["id"] for p in nadia.get("/api/projects").json()}
    assert nadia.post(f"/api/projects/{project['id']}/launch").status_code == 404
    # Administration : elle le voit
    admin = as_user("Sophie Garnier")
    assert admin.get(f"/api/projects/{project['id']}").status_code == 200


def test_launch_freezes_the_reference_once(as_user):
    project = _draft(as_user)
    marc = as_user("Marc Lefèvre")
    pid = project["id"]
    # Le statut ne quitte pas « En préparation » par la fiche : le geste fige la référence
    blocked = marc.patch(f"/api/projects/{pid}", json={"status": "active"})
    assert blocked.status_code == 409
    launched = marc.post(f"/api/projects/{pid}/launch")
    assert launched.status_code == 200, launched.text
    out = launched.json()
    assert out["status"] == "active" and out["launched_at"]
    assert out["reference"]["budget_planned"] == 120000
    assert out["reference"]["start_date"] == "2027-01-04"
    assert marc.post(f"/api/projects/{pid}/launch").status_code == 409
    # Un projet lancé ne revient pas en préparation
    back = marc.patch(f"/api/projects/{pid}", json={"status": "draft"})
    assert back.status_code == 422
    # Lancé et ouvert : la lectrice le voit, sans le budget de la référence
    nadia = as_user("Nadia Haddad")
    seen = nadia.get(f"/api/projects/{pid}")
    assert seen.status_code == 200
    assert "budget_planned" not in (seen.json()["reference"] or {})
    log = as_user("Marc Lefèvre").get(f"/api/projects/{pid}/activity").json()
    assert any("lancé" in e["summary"] for e in log)


def test_a_draft_can_be_abandoned(as_user):
    project = _draft(as_user)
    marc = as_user("Marc Lefèvre")
    r = marc.patch(f"/api/projects/{project['id']}", json={"status": "stopped"})
    assert r.status_code == 200 and r.json()["status"] == "stopped"


def test_reference_lists_milestones():
    project = Project(name="Essai", status=ProjectStatus.draft, budget_planned=10, tasks=[])
    ref = reference_of(project)
    assert ref == {
        "start_date": None,
        "end_date": None,
        "budget_planned": 10.0,
        "milestones": {},
        "tasks": {},
    }


def _launched(as_user):
    project = _draft(as_user)
    marc = as_user("Marc Lefèvre")
    out = marc.post(f"/api/projects/{project['id']}/launch").json()
    return marc, out


def test_a_change_to_the_reference_asks_why(as_user):
    marc, project = _launched(as_user)
    pid = project["id"]
    # Budget prévu changé après le lancement : sans motif, refusé
    bare = marc.patch(f"/api/projects/{pid}", json={"budget_planned": 135000})
    assert bare.status_code == 422 and "motif" in bare.json()["detail"]
    short = marc.patch(f"/api/projects/{pid}", json={"budget_planned": 135000, "reason": " a "})
    assert short.status_code == 422
    done = marc.patch(
        f"/api/projects/{pid}",
        json={"budget_planned": 135000, "reason": "Désamiantage découvert"},
    )
    assert done.status_code == 200, done.text
    out = done.json()
    # La référence ne bouge pas ; le journal garde l'écart et le motif, sans montant
    assert out["budget_planned"] == 135000 and out["reference"]["budget_planned"] == 120000
    log = marc.get(f"/api/projects/{pid}/activity").json()
    gap = next(e["summary"] for e in log if e["summary"].startswith("Écart à la référence"))
    assert "Désamiantage découvert" in gap and "135" not in gap
    # Ce qui ne touche pas la référence ne demande rien
    kept = marc.patch(f"/api/projects/{pid}", json={"objective": "Abriter le marché"})
    assert kept.status_code == 200
    # Même valeur : rien ne change, rien à motiver
    assert marc.patch(f"/api/projects/{pid}", json={"budget_planned": 135000}).status_code == 200


def test_a_reference_milestone_moves_with_a_reason(as_user):
    marc, project = _launched(as_user)
    pid = project["id"]
    milestone = project["milestones"][0]
    assert milestone["id"] in project["reference"]["milestones"]
    url = f"/api/milestones/{milestone['id']}"
    assert marc.patch(url, json={"due_date": "2027-04-30"}).status_code == 422
    # Renommer ou cocher un jalon ne demande pas de motif
    assert marc.patch(url, json={"name": "Échéance finale"}).status_code == 200
    body = {"due_date": "2027-04-30", "reason": "Livraison du lot charpente"}
    moved = marc.patch(url, json=body)
    assert moved.status_code == 200, moved.text
    log = marc.get(f"/api/projects/{pid}/activity").json()
    gap = next(e["summary"] for e in log if "jalon Échéance finale" in e["summary"])
    assert "par rapport à la référence" in gap and "Livraison du lot charpente" in gap
    # Un jalon ajouté après le lancement n'est pas dans la référence : pas de motif
    extra = marc.post(
        f"/api/projects/{pid}/milestones", json={"name": "Visite", "due_date": "2027-05-10"}
    ).json()
    free = marc.patch(f"/api/milestones/{extra['id']}", json={"due_date": "2027-05-17"})
    assert free.status_code == 200
    # … sauf s'il emporte la fin du projet (N14)
    late = marc.patch(f"/api/milestones/{extra['id']}", json={"due_date": "2027-09-01"})
    assert late.status_code == 422


def test_a_draft_changes_freely(as_user):
    project = _draft(as_user)
    marc = as_user("Marc Lefèvre")
    r = marc.patch(f"/api/projects/{project['id']}", json={"budget_planned": 90000})
    assert r.status_code == 200


# Valeurs recalculées : le motif est demandé une fois par enregistrement (planning, budget)


def _gaps(marc, pid) -> list[str]:
    log = marc.get(f"/api/projects/{pid}/activity").json()
    return [e["summary"] for e in log if e["summary"].startswith("Écart à la référence")]


def _plan(marc, pid) -> dict:
    return marc.get(f"/api/projects/{pid}/plan").json()


def _later(day: str, days: int) -> str:
    from datetime import date, timedelta

    return (date.fromisoformat(day) + timedelta(days=days)).isoformat()


def _milestone_task(plan: dict) -> dict:
    return next(t for t in plan["tasks"] if t["kind"] == "milestone")


def _push(marc, pid, task, days=14, **extra):
    """Repousse le jalon du planning, comme un glissement de barre dans le Gantt."""
    start = _later(task["start_date"], days)
    update = {"id": task["id"], "version": task["version"], "start_date": start}
    return marc.post(f"/api/projects/{pid}/plan", json={"updates": [update], **extra})


def test_launch_sends_the_version(as_user):
    project = _draft(as_user)
    marc = as_user("Marc Lefèvre")
    pid = project["id"]
    old = marc.get(f"/api/projects/{pid}").json()["version"]
    marc.patch(f"/api/projects/{pid}", json={"objective": "Abriter le marché"})
    late = marc.post(f"/api/projects/{pid}/launch", headers={"If-Match": str(old)})
    assert late.status_code == 409 and late.headers["X-Setline-Stale"] == "1"
    assert marc.get(f"/api/projects/{pid}").json()["status"] == "draft"
    now = marc.get(f"/api/projects/{pid}").json()["version"]
    ok = marc.post(f"/api/projects/{pid}/launch", headers={"If-Match": str(now)})
    assert ok.status_code == 200


def test_a_plan_that_moves_the_reference_asks_why(as_user):
    marc, project = _launched(as_user)
    pid = project["id"]
    ref = project["reference"]
    task = _milestone_task(_plan(marc, pid))
    # Sans motif : 422 qui le demande, et rien n'est écrit
    bare = _push(marc, pid, task)
    assert bare.status_code == 422 and bare.headers.get("X-Setline-Reason") == "1"
    assert "motif" in bare.json()["detail"]
    assert _milestone_task(_plan(marc, pid))["start_date"] == task["start_date"]
    assert _gaps(marc, pid) == []
    assert _push(marc, pid, task, reason=" a ").status_code == 422
    # Avec motif : enregistré, la référence ne bouge pas, le journal garde l'écart sans montant
    done = _push(marc, pid, task, reason="Livraison du lot charpente")
    assert done.status_code == 200, done.text
    assert _milestone_task(done.json())["start_date"] == _later(task["start_date"], 14)
    assert marc.get(f"/api/projects/{pid}").json()["reference"] == ref
    gaps = _gaps(marc, pid)
    assert any(g.startswith("Écart à la référence — jalon") for g in gaps)
    assert all("Livraison du lot charpente" in g for g in gaps)
    assert not any("120" in g or "€" in g for g in gaps)


def test_a_plan_change_that_keeps_the_reference_asks_nothing(as_user):
    marc, project = _launched(as_user)
    pid = project["id"]
    task = next(t for t in _plan(marc, pid)["tasks"] if t["kind"] == "task")
    update = {"id": task["id"], "version": task["version"], "progress": 40}
    done = marc.post(f"/api/projects/{pid}/plan", json={"updates": [update]})
    assert done.status_code == 200, done.text
    assert _gaps(marc, pid) == []


def test_a_draft_plan_moves_freely(as_user):
    project = _draft(as_user)
    marc = as_user("Marc Lefèvre")
    pid = project["id"]
    done = _push(marc, pid, _milestone_task(_plan(marc, pid)))
    assert done.status_code == 200, done.text
    assert _gaps(marc, pid) == []


def _far_task(marc, pid, **extra):
    """Une tâche posée bien après la fin prévue : elle repousse la fin du projet."""
    body = {"name": "Recette finale", "kind": "task", "start_date": "2027-09-06", **extra}
    return marc.post(f"/api/projects/{pid}/tasks", json=body)


def _by_name(plan: dict, name: str) -> dict:
    return next(t for t in plan["tasks"] if t["name"] == name)


def test_adding_and_deleting_plan_items_ask_why(as_user):
    marc, project = _launched(as_user)
    pid = project["id"]
    # Ajout : la fin du projet bouge
    bare = _far_task(marc, pid)
    assert bare.status_code == 422 and bare.headers.get("X-Setline-Reason") == "1"
    assert all(t["name"] != "Recette finale" for t in _plan(marc, pid)["tasks"])
    added = _far_task(marc, pid, reason="Recette ajoutée par le client")
    assert added.status_code == 201, added.text
    # Une tâche posée dans la période du projet ne touche pas la référence
    inside = marc.post(
        f"/api/projects/{pid}/tasks",
        json={"name": "Visite", "kind": "task", "start_date": "2027-01-05"},
    )
    assert inside.status_code == 201, inside.text
    task = _by_name(added.json(), "Recette finale")
    # Suppression : la fin revient en arrière, motif exigé (corps facultatif de la suppression)
    gone = marc.delete(f"/api/tasks/{task['id']}")
    assert gone.status_code == 422 and gone.headers.get("X-Setline-Reason") == "1"
    assert any(t["name"] == "Recette finale" for t in _plan(marc, pid)["tasks"])
    done = marc.request("DELETE", f"/api/tasks/{task['id']}", json={"reason": "Recette annulée"})
    assert done.status_code == 200, done.text
    gaps = _gaps(marc, pid)
    assert len(gaps) >= 2 and not any("€" in g for g in gaps)
    assert any("Recette annulée" in g for g in gaps)


def test_reordering_and_converting_plan_items_ask_why(as_user):
    marc, project = _launched(as_user)
    pid = project["id"]
    far = _by_name(_far_task(marc, pid, reason="Recette ajoutée").json(), "Recette finale")
    first = next(
        t for t in _plan(marc, pid)["tasks"] if t["kind"] == "task" and t["id"] != far["id"]
    )
    # Ranger sans changer les dates : rien à motiver
    moved = marc.post(f"/api/tasks/{first['id']}/move", json={"parent_id": None})
    assert moved.status_code == 200, moved.text
    # Une tâche devient sous-tâche : elle quitte le planning, la fin recule
    url = f"/api/tasks/{far['id']}/to-subtask"
    bare = marc.post(url, json={"target_id": first["id"]})
    assert bare.status_code == 422 and bare.headers.get("X-Setline-Reason") == "1"
    ok = marc.post(
        url, json={"target_id": first["id"], "reason": "Recette confiée à la première tâche"}
    )
    assert ok.status_code == 200, ok.text


def test_deleting_the_milestone_that_ends_the_plan_asks_why(as_user):
    marc, project = _launched(as_user)
    pid = project["id"]
    task = next(t for t in _plan(marc, pid)["tasks"] if t["name"] == "Échéance")
    assert _push(marc, pid, task, reason="Livraison décalée").status_code == 200
    gone = marc.delete(f"/api/milestones/{task['id']}")
    assert gone.status_code == 422 and gone.headers.get("X-Setline-Reason") == "1"
    done = marc.request("DELETE", f"/api/milestones/{task['id']}", json={"reason": "Jalon retiré"})
    assert done.status_code in (200, 204), done.text


def test_a_draft_plan_items_change_freely(as_user):
    project = _draft(as_user)
    marc = as_user("Marc Lefèvre")
    pid = project["id"]
    added = _far_task(marc, pid)
    assert added.status_code == 201, added.text
    task = _by_name(added.json(), "Recette finale")
    assert marc.delete(f"/api/tasks/{task['id']}").status_code == 200
    assert _gaps(marc, pid) == []


def _line(marc, pid, amount, **extra):
    body = {"section": "investment", "fiscal_year": 2027, "label": "Charpente", "amount": amount}
    return marc.post(f"/api/projects/{pid}/budget/lines", json={**body, **extra})


def test_budget_lines_that_change_the_planned_budget_ask_why(as_user):
    marc, project = _launched(as_user)
    pid = project["id"]
    # Première ligne au montant du prévu : la somme ne change pas, pas de motif
    first = _line(marc, pid, 120000)
    assert first.status_code == 201, first.text
    assert _gaps(marc, pid) == []
    # Une deuxième ligne fait bouger le prévu : motif exigé, rien n'est écrit sans lui
    bare = _line(marc, pid, 5000, label="Imprévus")
    assert bare.status_code == 422 and bare.headers.get("X-Setline-Reason") == "1"
    assert len(marc.get(f"/api/projects/{pid}/budget").json()["lines"]) == 1
    added = _line(marc, pid, 5000, label="Imprévus", reason="Désamiantage découvert")
    assert added.status_code == 201, added.text
    detail = marc.get(f"/api/projects/{pid}").json()
    assert detail["budget_planned"] == 125000 and detail["reference"]["budget_planned"] == 120000
    gaps = _gaps(marc, pid)
    assert len(gaps) == 1 and "Désamiantage découvert" in gaps[0]
    assert "budget prévu modifié" in gaps[0]
    assert not any(c in gaps[0] for c in ("5000", "125", "€"))
    # Modifier le montant d'une ligne, puis la retirer : même règle
    extra = next(x for x in added.json()["lines"] if x["label"] == "Imprévus")
    url = f"/api/budget-lines/{extra['id']}"
    assert marc.patch(url, json={"amount": 8000}).status_code == 422
    assert marc.patch(url, json={"label": "Aléas"}).status_code == 200
    assert marc.patch(url, json={"amount": 8000, "reason": "Devis révisé"}).status_code == 200
    assert marc.delete(url).status_code == 422
    gone = marc.request("DELETE", url, json={"reason": "Lot repris par le titulaire"})
    assert gone.status_code == 200, gone.text
    assert marc.get(f"/api/projects/{pid}").json()["budget_planned"] == 120000
    gaps = _gaps(marc, pid)
    assert len(gaps) == 3 and not any("8000" in g or "8 000" in g for g in gaps)


def test_a_draft_budget_lines_change_freely(as_user):
    project = _draft(as_user)
    marc = as_user("Marc Lefèvre")
    assert _line(marc, project["id"], 5000).status_code == 201
    assert _gaps(marc, project["id"]) == []


def test_reference_gaps_by_profile(as_user):
    """Les droits passent avant le motif : sans droit d'écriture, 403 ou 404, jamais 422."""
    marc, project = _launched(as_user)
    pid = project["id"]
    task = _milestone_task(_plan(marc, pid))
    update = {"id": task["id"], "version": task["version"], "start_date": "2027-06-01"}
    for name in ("Nadia Haddad", "Thomas Roux"):
        other = as_user(name)
        body = {"updates": [update], "reason": "Essai"}
        plan = other.post(f"/api/projects/{pid}/plan", json=body)
        assert plan.status_code in (403, 404), (name, plan.status_code)
        line = _line(other, pid, 5000, reason="Essai")
        assert line.status_code in (403, 404), (name, line.status_code)
    marc = as_user("Marc Lefèvre")  # la session est partagée : on reprend le profil du responsable
    assert _milestone_task(_plan(marc, pid))["start_date"] == task["start_date"]
    assert marc.get(f"/api/projects/{pid}").json()["budget_planned"] == 120000
    assert _gaps(marc, pid) == []


def test_the_demo_has_a_project_in_preparation_and_a_motivated_gap(as_user):
    """La démonstration montre le cycle de vie : un projet en préparation, restreint à son équipe,
    et un écart de fin à la référence inscrit au journal avec son motif, sans montant."""
    marc = as_user("Marc Lefèvre")  # pilote : voit le restreint ; la session est partagée
    projects = marc.get("/api/projects").json()
    flat = [p for top in projects for p in [top, *top["children"]]]
    lit = next(p for p in flat if p["name"] == "Éclairage public LED")
    detail = marc.get(f"/api/projects/{lit['id']}").json()
    assert detail["reference"] and detail["launched_at"]
    admin = as_user("Sophie Garnier")
    every = admin.get("/api/projects").json()
    draft = next(p for p in every if p["name"] == "Guichet unique des demandes d'urbanisme")
    shown = admin.get(f"/api/projects/{draft['id']}").json()
    assert shown["status"] == "draft" and shown["reference"] is None
    assert as_user("Nadia Haddad").get(f"/api/projects/{draft['id']}").status_code == 404
    marc = as_user("Marc Lefèvre")
    journal = marc.get(f"/api/projects/{lit['id']}/activity").json()
    gaps = [e for e in journal if e["action"] == "gap"]
    assert gaps and all("motif" in e["summary"] and "€" not in e["summary"] for e in gaps)
    assert any("+21 j par rapport à la référence" in e["summary"] for e in gaps)


def test_a_draft_stays_out_of_the_portfolio_summary_until_launched(as_user):
    """Un projet en préparation, même visible, n'entre pas dans les totaux avant son lancement."""
    project = _draft(as_user)
    admin = as_user("Sophie Garnier")  # la session est partagée
    assert project["id"] in {p["id"] for p in admin.get("/api/projects").json()}
    before = admin.get("/api/portfolio/summary").json()
    marc = as_user("Marc Lefèvre")
    assert marc.post(f"/api/projects/{project['id']}/launch").status_code == 200
    after = as_user("Sophie Garnier").get("/api/portfolio/summary").json()
    assert after["projects"] == before["projects"] + 1
    assert after["budget_planned"] == before["budget_planned"] + 120000


def test_a_later_end_alerts_managers_and_sponsor(as_user):
    """E2 : la fin qui recule au-delà de la référence prévient le commanditaire (et les autres
    responsables), pas l'auteur ; l'échéance du projet simple est une date protégée."""
    marc, project = _launched(as_user)
    pid = project["id"]
    echeance = next(t for t in _plan(marc, pid)["tasks"] if t["name"] == "Échéance")
    assert echeance["milestone_kind"] == "contractual"
    people = {p["name"]: p["id"] for p in marc.get("/api/directory").json()["people"]}
    named = marc.put(f"/api/projects/{pid}/sponsor", json={"user_id": people["Sophie Garnier"]})
    assert named.status_code == 200, named.text
    last = next(t for t in _plan(marc, pid)["tasks"] if t["name"] == "Clôturer")
    update = {
        "id": last["id"],
        "version": last["version"],
        "start_date": _later(last["start_date"], 21),
        "end_date": _later(last["end_date"], 21),
    }
    body = {"updates": [update], "reason": "Livraison tardive"}
    moved = marc.post(f"/api/projects/{pid}/plan", json=body)
    assert moved.status_code == 200, moved.text

    def alerts(name):
        items = as_user(name).get("/api/notifications").json()["items"]
        return [i for i in items if i["title"] == "Fin reculée : Halle couverte"]

    assert len(alerts("Sophie Garnier")) == 1
    assert alerts("Marc Lefèvre") == []


def test_a_milestone_pushed_past_the_end_of_a_plan_without_tasks_moves_the_end(as_user):
    """N14 : projet sans tâche (jalons seuls), lancé ; un jalon reculé au-delà de la fin prévue
    emporte la fin, demande le motif et prévient le commanditaire comme toute fin qui recule."""
    marc = as_user("Marc Lefèvre")
    pf = marc.get("/api/projects/new/options").json()["portfolios"][0]["id"]
    body = {
        "name": "Halle couverte",
        "template_id": "kanban",
        "start_date": "2027-01-04",
        "portfolio_id": pf,
        "draft": True,
    }
    created = marc.post("/api/projects", json=body)
    assert created.status_code == 201, created.text
    pid = created.json()["id"]
    project = marc.post(f"/api/projects/{pid}/launch").json()
    assert not any(t["kind"] == "task" for t in _plan(marc, pid)["tasks"])
    people = {p["name"]: p["id"] for p in marc.get("/api/directory").json()["people"]}
    named = marc.put(f"/api/projects/{pid}/sponsor", json={"user_id": people["Sophie Garnier"]})
    assert named.status_code == 200, named.text
    end = project["end_date"]
    review = next(m for m in project["milestones"] if m["name"] == "Revue à mi-parcours")
    later = _later(end, 30)
    url = f"/api/milestones/{review['id']}"
    bare = marc.patch(url, json={"due_date": later})
    assert bare.status_code == 422 and "motif" in bare.json()["detail"]
    moved = marc.patch(url, json={"due_date": later, "reason": "Fournisseur en retard"})
    assert moved.status_code == 200, moved.text
    after = marc.get(f"/api/projects/{pid}").json()
    assert after["end_date"] == later and after["reference"]["end_date"] == end
    items = as_user("Sophie Garnier").get("/api/notifications").json()["items"]
    assert [i for i in items if i["title"] == "Fin reculée : Halle couverte"]
    log = marc.get(f"/api/projects/{pid}/activity").json()
    assert any("Fournisseur en retard" in e["summary"] for e in log if e["action"] == "gap")
    # Ramené avant la fin : la fin ne raccourcit pas d'elle-même
    back = marc.patch(url, json={"due_date": _later(end, -10), "reason": "Fournisseur à l'heure"})
    assert back.status_code == 200, back.text
    assert marc.get(f"/api/projects/{pid}").json()["end_date"] == later
    # Même règle depuis le Gantt : la barre du jalon glissée au-delà de la fin
    task = next(t for t in _plan(marc, pid)["tasks"] if t["id"] == review["id"])
    pushed = _push(marc, pid, task, days=60, reason="Report du comité")
    assert pushed.status_code == 200, pushed.text
    assert marc.get(f"/api/projects/{pid}").json()["end_date"] == _later(task["start_date"], 60)


def test_the_plan_carries_the_reference_dates_of_each_item(as_user):
    """N17 : le lancement fige les dates de chaque tâche ; le planning les renvoie (barre
    fantôme du Gantt), et une tâche déplacée garde sa référence. Rien avant le lancement."""
    project = _draft(as_user)
    marc = as_user("Marc Lefèvre")
    pid = project["id"]
    assert all(t["ref_start"] is None for t in _plan(marc, pid)["tasks"])
    marc.post(f"/api/projects/{pid}/launch")
    plan = _plan(marc, pid)
    for t in plan["tasks"]:
        if t["kind"] == "phase":
            assert t["ref_start"] is None
        elif t["kind"] == "milestone":
            assert t["ref_start"] == (t["due_date"] or t["start_date"])
        else:
            assert (t["ref_start"], t["ref_end"]) == (t["start_date"], t["end_date"])
    first = _by_name(plan, "Préparer")
    update = {
        "id": first["id"],
        "version": first["version"],
        "start_date": _later(first["start_date"], 7),
        "end_date": _later(first["end_date"], 7),
    }
    body = {"updates": [update], "reason": "Retard de la commande"}
    moved = marc.post(f"/api/projects/{pid}/plan", json=body)
    assert moved.status_code == 200, moved.text
    after = _by_name(moved.json(), "Préparer")
    assert after["ref_start"] == first["start_date"] and after["start_date"] != first["start_date"]


def test_the_demo_shows_the_reference_under_the_bars(as_user):
    """N17 : sur le projet lancé de la démonstration, les tâches à venir ont glissé comme la fin."""
    marc = as_user("Marc Lefèvre")
    flat = [p for top in marc.get("/api/projects").json() for p in [top, *top["children"]]]
    lit = next(p for p in flat if p["name"] == "Éclairage public LED")
    tasks = [t for t in _plan(marc, lit["id"])["tasks"] if t["kind"] == "task"]
    assert tasks and all(t["ref_start"] for t in tasks)
    assert any(t["ref_start"] < t["start_date"] for t in tasks)


def test_closing_a_project_answers_read_only_at_once(as_user):
    """0.2.1, F1 : après « Clore le projet », la fiche restait modifiable jusqu'au rechargement,
    la réponse portant les droits lus avant la clôture."""
    marc = as_user("Marc Lefèvre")
    pf = marc.get("/api/projects/new/options").json()["portfolios"][0]["id"]
    created = marc.post(
        "/api/projects",
        json={
            "name": "Kiosque",
            "template_id": "simple",
            "start_date": "2027-01-04",
            "portfolio_id": pf,
        },
    ).json()
    done = marc.patch(
        f"/api/projects/{created['id']}",
        json={"status": "done"},
        headers={"If-Match": str(created["version"])},
    )
    assert done.status_code == 200, done.text
    assert done.json()["access"]["closed"] and not done.json()["access"]["can_edit"]
