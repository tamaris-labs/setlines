"""Risques, rc.10 (lots DG et DH : lots R2 et R4 de l'étude docs/etudes/risques.md).

R2 : jalon ou tâche menacé, survenu → problème suivi comme une action. R4 : risques
transverses, Lineup → premier risque, support de séance enrichi. Les droits par profil sont
dans `test_rights.py`."""

from sqlalchemy import select

from app.requests.lineup import risk_place


def flat(projects):
    out = []
    for p in projects:
        out += [p, *flat(p["children"])]
    return out


def named(client, name):
    return next(p for p in flat(client.get("/api/projects").json()) if p["name"] == name)


def milestone_of(client, pid):
    return client.get(f"/api/projects/{pid}").json()["milestones"][0]


def summaries(client, pid):
    return [a["summary"] for a in client.get(f"/api/projects/{pid}/activity").json()]


# --- R2 : jalon ou tâche menacé ---


def test_risk_threatens_a_milestone_of_its_project(client):
    pid = named(client, "Messagerie et agendas")["id"]
    milestone = milestone_of(client, pid)
    made = client.post(
        f"/api/projects/{pid}/risks",
        json={
            "label": "Retard des licences",
            "probability": 3,
            "impact": 3,
            "task_id": milestone["id"],
        },
    )
    assert made.status_code == 201, made.text
    risk = made.json()
    assert risk["task"] == {
        "id": milestone["id"],
        "code": milestone["code"],
        "name": milestone["name"],
        "kind": "milestone",
    }
    # Le jalon dit combien de risques ouverts le menacent, la fiche et le planning en liste aussi
    again = next(
        m
        for m in client.get(f"/api/projects/{pid}").json()["milestones"]
        if m["id"] == milestone["id"]
    )
    assert again["open_risks"] >= 1
    plan = client.get(f"/api/projects/{pid}/plan").json()
    row = next(t for t in plan["tasks"] if t["id"] == milestone["id"])
    assert row["open_risks"] == again["open_risks"]
    # Clore le risque : il ne menace plus
    client.patch(f"/api/risks/{risk['id']}", json={"closed": True})
    plan = client.get(f"/api/projects/{pid}/plan").json()
    assert (
        next(t for t in plan["tasks"] if t["id"] == milestone["id"])["open_risks"]
        == again["open_risks"] - 1
    )
    # Retirer le lien
    cleared = client.patch(f"/api/risks/{risk['id']}", json={"task_id": None}).json()
    assert cleared["task"] is None


def test_risk_refuses_a_task_of_another_project_or_a_phase(client):
    m365 = named(client, "Messagerie et agendas")["id"]
    other = named(client, "Groupe scolaire Sud")["id"]
    foreign = client.get(f"/api/projects/{other}/plan").json()["tasks"][0]["id"]
    refused = client.post(
        f"/api/projects/{m365}/risks", json={"label": "Hors projet", "task_id": foreign}
    )
    assert refused.status_code == 422
    risk = client.post(f"/api/projects/{m365}/risks", json={"label": "Dans le projet"}).json()
    assert client.patch(f"/api/risks/{risk['id']}", json={"task_id": foreign}).status_code == 422
    phases = [
        t for t in client.get(f"/api/projects/{m365}/plan").json()["tasks"] if t["kind"] == "phase"
    ]
    if phases:
        assert (
            client.patch(f"/api/risks/{risk['id']}", json={"task_id": phases[0]["id"]}).status_code
            == 422
        )
    # Une tâche supprimée laisse le risque, sans lien (SET NULL)
    tasks = [
        t for t in client.get(f"/api/projects/{m365}/plan").json()["tasks"] if t["kind"] == "task"
    ]
    assert (
        client.patch(f"/api/risks/{risk['id']}", json={"task_id": tasks[-1]["id"]}).status_code
        == 200
    )
    assert client.delete(f"/api/tasks/{tasks[-1]['id']}").status_code == 200
    kept = next(
        r for r in client.get(f"/api/projects/{m365}").json()["risks"] if r["id"] == risk["id"]
    )
    assert kept["task"] is None


# --- R2 : survenu → problème ---


def test_occurred_risk_becomes_a_single_problem_action(client):
    pid = named(client, "Messagerie et agendas")["id"]
    owners = {o["name"]: o["id"] for o in client.get(f"/api/projects/{pid}/risk-owners").json()}
    risk = client.post(
        f"/api/projects/{pid}/risks",
        json={"label": "Panne de la passerelle", "owner_id": owners["Thomas Roux"]},
    ).json()
    assert risk["problem"] is None
    occurred = client.patch(f"/api/risks/{risk['id']}", json={"state": "occurred"}).json()
    assert occurred["problem"] and occurred["problem"]["done"] is False
    actions = [
        a for a in client.get(f"/api/projects/{pid}/actions").json() if a["risk_id"] == risk["id"]
    ]
    assert len(actions) == 1
    action = actions[0]
    assert action["text"] == "Problème : Panne de la passerelle"
    assert action["owner"] == "Thomas Roux" and action["due_date"] is None
    assert action["id"] == occurred["problem"]["id"]
    log = summaries(client, pid)
    assert "Risque survenu : Panne de la passerelle" in log
    assert "Problème suivi en action : Panne de la passerelle" in log
    # Idempotent : renvoyer « survenu » ne crée pas de deuxième action
    client.patch(f"/api/risks/{risk['id']}", json={"state": "occurred"})
    client.patch(f"/api/risks/{risk['id']}", json={"label": "Panne de la passerelle mail"})
    assert (
        len(
            [
                a
                for a in client.get(f"/api/projects/{pid}/actions").json()
                if a["risk_id"] == risk["id"]
            ]
        )
        == 1
    )
    # Repasser à un autre état ne supprime pas l'action
    client.patch(f"/api/risks/{risk['id']}", json={"state": "treating"})
    assert (
        len(
            [
                a
                for a in client.get(f"/api/projects/{pid}/actions").json()
                if a["risk_id"] == risk["id"]
            ]
        )
        == 1
    )
    # Problème traité : l'action est faite ; si le risque survient de nouveau, une nouvelle s'ouvre
    assert client.patch(f"/api/actions/{action['id']}", json={"done": True}).status_code == 200
    done = next(
        r for r in client.get(f"/api/projects/{pid}").json()["risks"] if r["id"] == risk["id"]
    )
    assert done["problem"]["done"] is True
    again = client.patch(f"/api/risks/{risk['id']}", json={"state": "occurred"}).json()
    assert again["problem"]["done"] is False and again["problem"]["id"] != action["id"]


def test_risk_created_as_occurred_opens_its_problem(client):
    pid = named(client, "Messagerie et agendas")["id"]
    risk = client.post(
        f"/api/projects/{pid}/risks", json={"label": "Fuite constatée", "state": "occurred"}
    ).json()
    assert risk["problem"] is not None
    action = next(
        a for a in client.get(f"/api/projects/{pid}/actions").json() if a["risk_id"] == risk["id"]
    )
    assert action["owner"] is None and action["due_date"] is None


# --- R4 : Lineup → premier risque ---


def test_take_off_turns_the_risk_criterion_into_the_first_risk(client):
    assert risk_place(5) == (2, 4) and risk_place(1) == (2, 1) and risk_place(3) == (2, 2)
    rooms = next(
        r
        for r in client.get("/api/requests").json()
        if r["title"] == "Gestion des salles municipales"
    )
    made = client.post(
        f"/api/requests/{rooms['id']}/project",
        json={"template_id": "simple", "start_date": "2027-01-04"},
    ).json()
    risks = made["risks"]
    assert len(risks) == 1
    first = risks[0]
    # Notes de la démo : « Risque à ne rien faire » noté 3
    assert first["label"].startswith("Risque à ne rien faire (demande D-")
    assert "note 3/5" in first["label"]
    assert (first["probability"], first["impact"]) == (2, 2) and first["state"] == "identified"
    assert first["owner"] is None and first["due_date"] is None
    assert any(
        s.startswith("Risque repris de la demande D-") for s in summaries(client, made["id"])
    )


def test_take_off_without_risk_note_adds_no_risk(client, db):
    from app.models import Request, RequestCriterion, RequestScore

    with db() as s:
        r = s.scalars(
            select(Request).where(Request.title == "Gestion des salles municipales")
        ).one()
        crit = s.scalars(
            select(RequestCriterion).where(RequestCriterion.name == "Risque à ne rien faire")
        ).one()
        score = s.get(RequestScore, (r.id, crit.id))
        score.value = 0
        s.commit()
        rid = str(r.id)
    made = client.post(
        f"/api/requests/{rid}/project", json={"template_id": "simple", "start_date": "2027-01-04"}
    ).json()
    assert made["risks"] == []


# --- R4 : risques transverses ---


def test_cross_risk_in_the_portfolio_matrix(client):
    matrix = client.get("/api/risks/matrix").json()
    before = matrix["total"]
    targets = {t["name"]: t for t in matrix["cross_targets"]}
    unit = targets["Systèmes d'information"]
    assert unit["scope"] == "direction"
    owners = client.get(
        "/api/cross-risks/owners", params={"scope": "direction", "target_id": unit["id"]}
    )
    assert owners.status_code == 200
    names = {o["name"]: o["id"] for o in owners.json()}
    assert "Karim Benali" not in names and "Paul Mercier" not in names
    made = client.post(
        "/api/cross-risks",
        json={
            "scope": "direction",
            "target_id": unit["id"],
            "label": "Fournisseur unique de messagerie",
            "probability": 3,
            "impact": 4,
            "category": "vendor",
            "owner_id": names["Sophie Garnier"],
        },
    )
    assert made.status_code == 201, made.text
    risk = made.json()
    assert (
        risk["criticality"] == 12
        and risk["severity"] == "high"
        and risk["target"] == "Systèmes d'information"
    )
    assert risk["can_edit"] is True
    matrix = client.get("/api/risks/matrix").json()
    assert matrix["total"] == before + 1 and matrix["cross"] >= 1
    row = next(r for r in matrix["risks"] if r["id"] == risk["id"])
    assert (
        row["scope"] == "direction"
        and row["project_id"] is None
        and row["target"] == "Systèmes d'information"
    )
    # Déplacer, clore : la matrice suit
    moved = client.patch(f"/api/cross-risks/{risk['id']}", json={"probability": 1}).json()
    assert moved["criticality"] == 4
    client.patch(f"/api/cross-risks/{risk['id']}", json={"closed": True})
    assert client.get("/api/risks/matrix").json()["total"] == before
    assert any(r["id"] == risk["id"] for r in client.get("/api/cross-risks?closed=true").json())
    # Un porteur qui ne voit pas le risque transverse (rôle projet seulement) est refusé
    assert "Julie Bernard" not in names
    julie = next(
        p["user"]["id"]
        for p in client.get("/api/auth/personas").json()
        if p["user"]["name"] == "Julie Bernard"
    )
    assert (
        client.patch(f"/api/cross-risks/{risk['id']}", json={"owner_id": julie}).status_code == 422
    )
    # Portefeuille
    pf = next(t for t in matrix["cross_targets"] if t["scope"] == "portfolio")
    made = client.post(
        "/api/cross-risks",
        json={"scope": "portfolio", "target_id": pf["id"], "label": "Compétences rares"},
    )
    assert made.status_code == 201 and made.json()["scope"] == "portfolio"


def test_cross_risk_is_logged_exported_and_owner_erased(client, db, settings, tmp_path):
    """Journal de l'organisation, export complet et personnel, effacement du porteur."""
    import io
    import json
    import uuid
    import zipfile

    from app.models import ActivityLog, CrossRisk

    settings.storage_dir = str(tmp_path)
    tech = next(
        t
        for t in client.get("/api/cross-risks/targets").json()
        if t["name"] == "Services techniques"
    )
    params = {"scope": "direction", "target_id": tech["id"]}
    owners = {
        o["name"]: o["id"] for o in client.get("/api/cross-risks/owners", params=params).json()
    }
    risk = client.post(
        "/api/cross-risks",
        json={**params, "label": "Réglementation amiante", "owner_id": owners["Marc Lefèvre"]},
    ).json()
    with db() as s:
        logged = s.scalars(select(ActivityLog).where(ActivityLog.action == "cross_risk")).all()
        assert any("Réglementation amiante" in a.summary and a.project_id is None for a in logged)
    full = zipfile.ZipFile(io.BytesIO(client.get("/api/admin/export").content))
    rows = json.loads(full.read("donnees.json"))["tables"]["cross_risk"]
    assert next(r for r in rows if r["id"] == risk["id"])["owner_id"] == owners["Marc Lefèvre"]
    people = {p["user"]["name"]: p for p in client.get("/api/admin/people").json()}
    url = f"/api/admin/people/{people['Marc Lefèvre']['membership_id']}"
    mine = client.get(f"{url}/export").json()["data"]
    assert any(r["id"] == risk["id"] for r in mine.get("cross_risk", []))
    assert client.post(f"{url}/erase", json={"confirm_name": "Marc Lefèvre"}).status_code == 200
    with db() as s:
        kept = s.get(CrossRisk, uuid.UUID(risk["id"]))
        assert kept is not None and kept.owner_id is None


# --- R4 : support de séance enrichi ---


def test_support_lists_risks_by_criticality(client):
    pid = named(client, "Groupe scolaire Sud")["id"]
    made = client.post(
        f"/api/projects/{pid}/meetings",
        json={"kind": "copil", "scheduled_at": "2027-03-01T10:00:00"},
    )
    assert made.status_code == 201, made.text
    risks = client.get(f"/api/meetings/{made.json()['id']}").json()["support"]["risks"]
    assert risks and all("criticality" in r and "zone" in r for r in risks)
    crits = [r["criticality"] for r in risks]
    assert crits == sorted(crits, reverse=True)
