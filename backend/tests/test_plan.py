"""API du planning (lot L3)."""

from datetime import date, timedelta

import pytest


@pytest.fixture()
def projects(client):
    return {p["name"]: p for p in client.get("/api/projects").json()}


def plan(client, pid):
    return client.get(f"/api/projects/{pid}/plan").json()


def by_name(p):
    return {t["name"]: t for t in p["tasks"]}


def shift(iso, days):
    return (date.fromisoformat(iso) + timedelta(days=days)).isoformat()


def test_demo_plan_structure(client, projects):
    p = plan(client, projects["Cuisine centrale"]["id"])
    kinds = [t["kind"] for t in p["tasks"]]
    assert kinds.count("phase") == 3 and kinds.count("task") == 5 and kinds.count("milestone") == 3
    assert len(p["dependencies"]) == 5
    assert p["has_plan"] is True
    assert p["end_date"] == max(t["end_date"] for t in p["tasks"])
    # projets suivis en global : jalons seuls
    g = plan(client, projects["Plan mercredi"]["id"])
    assert g["has_plan"] is False and {t["kind"] for t in g["tasks"]} == {"milestone"}


def test_demo_phases_span_their_children(client, projects):
    """Le jeu de démonstration respecte déjà la règle : pas de recalage au premier geste."""
    for project in projects.values():
        if project["masked"]:  # confidentiel : l'administratrice n'en voit qu'une ligne masquée
            continue
        p = plan(client, project["id"])
        for phase in (t for t in p["tasks"] if t["kind"] == "phase"):
            children = [t for t in p["tasks"] if t["parent_id"] == phase["id"]]
            assert phase["start_date"] == min(c["start_date"] for c in children), phase["name"]
            # fin exclusive : lendemain de la dernière journée d'une tâche, date même d'un jalon
            finish = max(
                c["start_date"] if c["kind"] == "milestone" else shift(c["end_date"], 1)
                for c in children
            )
            assert phase["end_date"] == max(phase["start_date"], shift(finish, -1)), phase["name"]


def test_moving_a_task_pushes_successors_and_project(client, projects):
    pid = projects["Cuisine centrale"]["id"]
    before = by_name(plan(client, pid))
    first = before["Diagnostic"]
    moved = client.post(
        f"/api/projects/{pid}/plan",
        json={
            "updates": [
                {
                    "id": first["id"],
                    "start_date": shift(first["start_date"], 90),
                    "end_date": shift(first["end_date"], 90),
                }
            ],
            "label": "« Diagnostic » décalé de 90 jours",
        },
    ).json()
    after = by_name(moved)
    assert after["Diagnostic"]["start_date"] == shift(first["start_date"], 90)
    # la tâche liée suivante commence après la fin du diagnostic
    assert after["Gros œuvre"]["start_date"] > after["Diagnostic"]["end_date"]
    assert (
        after["Réception des travaux"]["start_date"] > before["Réception des travaux"]["start_date"]
    )
    assert moved["end_date"] > projects["Cuisine centrale"]["end_date"]
    # la date contractuelle est désormais dépassée : le portefeuille le voit
    detail = client.get(f"/api/projects/{pid}").json()
    assert detail["protected_milestone_at_risk"] is True
    assert client.get("/api/portfolio/summary").json()["protected_milestones_at_risk"] == 5
    assert (
        client.get(f"/api/projects/{pid}/activity")
        .json()[0]["summary"]
        .startswith("« Diagnostic » décalé")
    )


def test_partial_save_returns_only_what_changed(client, projects):
    """0.1.16 : le Gantt demande `?partial=true` ; la réponse ne porte que les éléments changés
    (saisi, successeurs poussés, phases recalculées), et reportée sur le planning d'avant, elle
    redonne exactement le planning entier."""
    pid = projects["Cuisine centrale"]["id"]
    before = plan(client, pid)
    first = by_name(before)["Diagnostic"]
    body = {
        "updates": [
            {
                "id": first["id"],
                "version": first["version"],
                "start_date": shift(first["start_date"], 90),
                "end_date": shift(first["end_date"], 90),
            }
        ],
        "label": "Décalage",
    }
    delta = client.post(f"/api/projects/{pid}/plan?partial=true", json=body).json()
    full = plan(client, pid)
    assert delta["partial"] is True and full["partial"] is False
    changed = {t["name"] for t in delta["tasks"]}
    assert "Diagnostic" in changed and "Gros œuvre" in changed
    assert len(delta["tasks"]) < len(full["tasks"])
    assert delta["dependencies"] == [] and delta["sprints"] == []
    merged = {t["id"]: t for t in before["tasks"]} | {t["id"]: t for t in delta["tasks"]}
    assert sorted(merged.values(), key=lambda t: t["id"]) == sorted(
        full["tasks"], key=lambda t: t["id"]
    )
    for key in ("start_date", "end_date", "progress", "access"):
        assert delta[key] == full[key]
    # Rien de changé : aucune tâche renvoyée
    same = {"updates": [{"id": first["id"], "progress": by_name(full)["Diagnostic"]["progress"]}]}
    assert client.post(f"/api/projects/{pid}/plan?partial=true", json=same).json()["tasks"] == []
    # Un lot qui touche aux liens renvoie le planning entier
    dep = full["dependencies"][0]
    links = {"updates": [], "remove_dependencies": [dep["id"]]}
    whole = client.post(f"/api/projects/{pid}/plan?partial=true", json=links).json()
    assert whole["partial"] is False and len(whole["tasks"]) == len(full["tasks"])


def test_progress_rolls_up_to_project(client, projects):
    pid = projects["Réservation des repas en ligne"]["id"]
    tasks = [t for t in plan(client, pid)["tasks"] if t["kind"] == "task"]
    updated = client.post(
        f"/api/projects/{pid}/plan",
        json={"updates": [{"id": t["id"], "progress": 100} for t in tasks]},
    ).json()
    assert updated["progress"] == 100
    assert client.get(f"/api/projects/{pid}").json()["progress"] == 100


def test_add_and_remove_dependency(client, projects):
    pid = projects["Réservation des repas en ligne"]["id"]
    p = plan(client, pid)
    t = by_name(p)
    added = client.post(
        f"/api/projects/{pid}/plan",
        json={
            "add_dependencies": [
                {
                    "predecessor_id": t["Recueil des besoins"]["id"],
                    "successor_id": t["Paramétrage"]["id"],
                }
            ]
        },
    ).json()
    t2 = by_name(added)
    assert t2["Paramétrage"]["start_date"] > t2["Recueil des besoins"]["end_date"]
    assert len(added["dependencies"]) == len(p["dependencies"]) + 1
    new = next(d for d in added["dependencies"] if d["successor_id"] == t["Paramétrage"]["id"])
    removed = client.post(
        f"/api/projects/{pid}/plan", json={"remove_dependencies": [new["id"]]}
    ).json()
    assert len(removed["dependencies"]) == len(p["dependencies"])


def test_cycle_is_refused_and_nothing_changes(client, projects):
    pid = projects["Réservation des repas en ligne"]["id"]
    p = plan(client, pid)
    t = by_name(p)
    response = client.post(
        f"/api/projects/{pid}/plan",
        json={
            "add_dependencies": [
                # Développements → Recette → Formation existe déjà
                {"predecessor_id": t["Formation"]["id"], "successor_id": t["Développements"]["id"]}
            ]
        },
    )
    assert response.status_code == 422
    assert "circulaire" in response.json()["detail"]
    assert plan(client, pid) == p


def test_phase_dates_cannot_be_set_directly(client, projects):
    pid = projects["Réservation des repas en ligne"]["id"]
    phase = next(t for t in plan(client, pid)["tasks"] if t["kind"] == "phase")
    response = client.post(
        f"/api/projects/{pid}/plan",
        json={"updates": [{"id": phase["id"], "start_date": "2027-01-01"}]},
    )
    assert response.status_code == 422


def test_create_and_delete_items(client, projects):
    pid = projects["Réservation des repas en ligne"]["id"]
    p = plan(client, pid)
    phase = next(t for t in p["tasks"] if t["kind"] == "phase")
    created = client.post(
        f"/api/projects/{pid}/tasks",
        json={
            "name": "Charte graphique",
            "parent_id": phase["id"],
            "start_date": phase["start_date"],
        },
    )
    assert created.status_code == 201
    names = [t["name"] for t in created.json()["tasks"]]
    # la nouvelle tâche se range dans sa phase, avant la phase suivante
    next_phase = [t["name"] for t in created.json()["tasks"] if t["kind"] == "phase"][1]
    assert names.index("Charte graphique") < names.index(next_phase)
    new = by_name(created.json())["Charte graphique"]
    assert new["end_date"] == shift(new["start_date"], 4)  # 5 jours par défaut

    milestone = client.post(
        f"/api/projects/{pid}/tasks",
        json={
            "name": "Comité",
            "kind": "milestone",
            "start_date": "2027-04-01",
            "milestone_kind": "contractual",
        },
    ).json()
    assert by_name(milestone)["Comité"]["protected"] is True
    # Journal accordé (audit PMO 0.1.18, A6)
    summaries = [a["summary"] for a in client.get(f"/api/projects/{pid}/activity").json()]
    assert "Jalon ajouté : Comité" in summaries and "Tâche ajoutée : Charte graphique" in summaries

    # supprimer une phase supprime ses tâches et leurs liens
    deleted = client.delete(f"/api/tasks/{phase['id']}").json()
    remaining = {t["id"] for t in deleted["tasks"]}
    assert phase["id"] not in remaining and new["id"] not in remaining
    assert all(
        d["predecessor_id"] in remaining and d["successor_id"] in remaining
        for d in deleted["dependencies"]
    )


def test_fiche_milestones_are_plan_milestones(client, projects):
    pid = projects["Réservation des repas en ligne"]["id"]
    fiche = {m["name"] for m in client.get(f"/api/projects/{pid}").json()["milestones"]}
    gantt = {t["name"] for t in plan(client, pid)["tasks"] if t["kind"] == "milestone"}
    assert fiche == gantt


def test_unknown_items(client, projects):
    pid = projects["Réservation des repas en ligne"]["id"]
    assert client.delete("/api/tasks/00000000-0000-0000-0000-000000000000").status_code == 404
    response = client.post(
        f"/api/projects/{pid}/plan",
        json={"updates": [{"id": "00000000-0000-0000-0000-000000000000", "progress": 5}]},
    )
    assert response.status_code == 404


def test_moving_milestone_from_fiche_pushes_plan(client, projects):
    pid = projects["Réservation des repas en ligne"]["id"]
    before = by_name(plan(client, pid))
    review = before["Recette"]
    later = shift(review["start_date"], 60)
    client.patch(f"/api/milestones/{review['id']}", json={"due_date": later})
    after = by_name(plan(client, pid))
    assert after["Recette"]["start_date"] == later
    # la tâche qui suit le jalon (s'il en a une) reste après lui ; la fin du projet suit
    assert plan(client, pid)["end_date"] >= later


def test_task_effort_is_set_and_cleared(client, projects):
    """La charge prévue d'une tâche se saisit dans sa fiche ; 0 la retire (D4)."""
    pid = projects["Réservation des repas en ligne"]["id"]
    task = next(t for t in plan(client, pid)["tasks"] if t["kind"] == "task")
    out = client.post(
        f"/api/projects/{pid}/plan", json={"updates": [{"id": task["id"], "effort": 12.5}]}
    ).json()
    assert by_name(out)[task["name"]]["effort"] == 12.5
    out = client.post(
        f"/api/projects/{pid}/plan", json={"updates": [{"id": task["id"], "effort": 0}]}
    ).json()
    assert by_name(out)[task["name"]]["effort"] is None


def test_task_description_is_set_and_cleared(client, projects):
    """0.1.14 : un texte libre sous le titre d'une tâche ; une chaîne vide le retire."""
    pid = projects["Réservation des repas en ligne"]["id"]
    task = next(t for t in plan(client, pid)["tasks"] if t["kind"] == "task")
    assert task["description"] is None
    text = "Relever les cotes.\nPlan : https://exemple.fr/plan.pdf"
    out = client.post(
        f"/api/projects/{pid}/plan",
        json={"updates": [{"id": task["id"], "description": f"  {text}  "}]},
    ).json()
    assert by_name(out)[task["name"]]["description"] == text
    out = client.post(
        f"/api/projects/{pid}/plan", json={"updates": [{"id": task["id"], "description": ""}]}
    ).json()
    assert by_name(out)[task["name"]]["description"] is None
    too_long = client.post(
        f"/api/projects/{pid}/plan",
        json={"updates": [{"id": task["id"], "description": "x" * 10_001}]},
    )
    assert too_long.status_code == 422


def test_a_task_with_a_deadline_only(client, projects):
    """Tâche à échéance seule (1.2.0, mode Petite équipe) : pas de date de début, le planning la
    place sur son échéance ; une date de début donnée la remet à deux dates."""
    pid = projects["Réservation des repas en ligne"]["id"]
    body = {"name": "Relancer le traiteur", "end_date": "2027-03-12"}
    created = client.post(f"/api/projects/{pid}/tasks", json=body)
    assert created.status_code == 201, created.text
    task = by_name(created.json())["Relancer le traiteur"]
    assert task["has_start"] is False
    assert task["start_date"] == task["end_date"] == "2027-03-12"
    # L'échéance bouge : le début la suit
    moved = client.post(
        f"/api/projects/{pid}/plan",
        json={"updates": [{"id": task["id"], "end_date": "2027-03-19"}], "label": "échéance"},
    ).json()
    after = by_name(moved)["Relancer le traiteur"]
    assert (after["start_date"], after["end_date"], after["has_start"]) == (
        "2027-03-19",
        "2027-03-19",
        False,
    )
    # Déplacée (glisser, décalage groupé, assistant : début et fin ensemble, égaux) : elle reste
    # à échéance seule (relecture de la 1.2.0)
    drag = {"id": task["id"], "start_date": "2027-03-22", "end_date": "2027-03-22"}
    dragged = client.post(
        f"/api/projects/{pid}/plan", json={"updates": [drag], "label": "glisser"}
    ).json()
    assert by_name(dragged)["Relancer le traiteur"]["has_start"] is False
    # Case décochée dans la fiche : `has_start` vrai, le début reste posé sur l'échéance
    ticked = {"updates": [{"id": task["id"], "has_start": True}], "label": "deux dates"}
    two = by_name(client.post(f"/api/projects/{pid}/plan", json=ticked).json())
    assert two["Relancer le traiteur"]["has_start"] is True
    assert two["Relancer le traiteur"]["start_date"] == "2027-03-22"
    off = {"updates": [{"id": task["id"], "has_start": False}], "label": "échéance seule"}
    client.post(f"/api/projects/{pid}/plan", json=off)
    # Une date de début : deux dates de nouveau ; puis retour à l'échéance seule
    both = client.post(
        f"/api/projects/{pid}/plan",
        json={"updates": [{"id": task["id"], "start_date": "2027-03-15"}], "label": "début"},
    ).json()
    assert by_name(both)["Relancer le traiteur"]["has_start"] is True
    back = client.post(
        f"/api/projects/{pid}/plan",
        json={"updates": [{"id": task["id"], "has_start": False}], "label": "échéance seule"},
    ).json()
    again = by_name(back)["Relancer le traiteur"]
    assert again["has_start"] is False and again["start_date"] == again["end_date"]
    # Ni date de début ni échéance : refusé ; un jalon garde sa date
    for body in ({"name": "Rien"}, {"name": "J", "kind": "milestone", "end_date": "2027-03-01"}):
        assert client.post(f"/api/projects/{pid}/tasks", json=body).status_code == 422
