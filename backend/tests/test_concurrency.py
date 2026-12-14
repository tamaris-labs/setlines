"""Concurrence (B-17, rc.26) : une écriture partie d'un état ancien reçoit 409."""

from datetime import UTC, date, datetime, timedelta

import pytest
from conftest import login, needs_pro
from fastapi.testclient import TestClient

from app.main import app


@pytest.fixture()
def two(anonymous):
    """Deux écrans ouverts en même temps, chacun avec sa session (deux navigateurs)."""
    first = login(anonymous, "Sophie Garnier")
    second = login(TestClient(app), "Sophie Garnier")
    return first, second


def flat(projects):
    out = []
    for p in projects:
        out += [p, *flat(p["children"])]
    return out


def named(client, name):
    return next(p for p in flat(client.get("/api/projects").json()) if p["name"] == name)


def plan(client, pid):
    return client.get(f"/api/projects/{pid}/plan").json()


def by_name(p):
    return {t["name"]: t for t in p["tasks"]}


def shift(iso, days):
    return (date.fromisoformat(iso) + timedelta(days=days)).isoformat()


def change(client, pid, *updates, label="Test"):
    return client.post(
        f"/api/projects/{pid}/plan",
        json={
            "updates": list(updates),
            "add_dependencies": [],
            "remove_dependencies": [],
            "label": label,
        },
    )


def assert_plan_invariants(p):
    """Un successeur commence après la fin de son prédécesseur ; une phase couvre ses tâches."""
    tasks = {t["id"]: t for t in p["tasks"]}
    for d in p["dependencies"]:
        pred, succ = tasks[d["predecessor_id"]], tasks[d["successor_id"]]
        end = pred["start_date"] if pred["kind"] == "milestone" else pred["end_date"]
        assert succ["start_date"] >= end, (pred["name"], succ["name"])
    for phase in (t for t in p["tasks"] if t["kind"] == "phase"):
        children = [t for t in p["tasks"] if t["parent_id"] == phase["id"]]
        if children:
            assert phase["start_date"] == min(c["start_date"] for c in children)


def test_second_write_from_an_old_state_gets_409_and_plan_stays_consistent(two):
    sophie, other = two
    pid = named(sophie, "Cuisine centrale")["id"]
    seen_by_sophie = by_name(plan(sophie, pid))
    seen_by_other = by_name(plan(other, pid))
    task = seen_by_sophie["Diagnostic"]
    assert task["version"] == seen_by_other["Diagnostic"]["version"]

    # Sophie décale la tâche depuis l'état qu'elle voit : accepté, la version augmente d'un
    first = change(
        sophie,
        pid,
        {
            "id": task["id"],
            "version": task["version"],
            "start_date": shift(task["start_date"], 30),
            "end_date": shift(task["end_date"], 30),
        },
    )
    assert first.status_code == 200, first.text
    after = by_name(first.json())
    assert after["Diagnostic"]["version"] == task["version"] + 1

    # Le second écran, parti de l'état d'avant, la décale autrement : refusé, rien n'est écrasé
    old = seen_by_other["Diagnostic"]
    second = change(
        other,
        pid,
        {
            "id": old["id"],
            "version": old["version"],
            "start_date": shift(old["start_date"], -10),
            "end_date": shift(old["end_date"], -10),
        },
    )
    assert second.status_code == 409
    assert second.headers["X-Setline-Stale"] == "1"
    assert "votre saisie est gardée" in second.json()["detail"]
    now = plan(other, pid)
    assert by_name(now)["Diagnostic"]["start_date"] == shift(task["start_date"], 30)
    assert_plan_invariants(now)

    # Rechargé, le second écran renvoie sa saisie avec la version à jour : invariants gardés
    fresh = by_name(now)["Diagnostic"]
    retry = change(
        other,
        pid,
        {
            "id": fresh["id"],
            "version": fresh["version"],
            "start_date": shift(old["start_date"], -10),
            "end_date": shift(old["end_date"], -10),
        },
    )
    assert retry.status_code == 200
    assert_plan_invariants(retry.json())


def test_successor_pushed_by_another_is_stale_too(two):
    """Le recalage déplace les successeurs : leur version change, l'écran ancien est refusé."""
    sophie, other = two
    pid = named(sophie, "Cuisine centrale")["id"]
    old = by_name(plan(other, pid))
    first = old["Diagnostic"]
    pushed = change(
        sophie,
        pid,
        {
            "id": first["id"],
            "start_date": shift(first["start_date"], 90),
            "end_date": shift(first["end_date"], 90),
        },
    ).json()
    successor = old["Gros œuvre"]
    assert by_name(pushed)["Gros œuvre"]["version"] > successor["version"]
    stale = change(
        other, pid, {"id": successor["id"], "version": successor["version"], "progress": 40}
    )
    assert stale.status_code == 409


def test_one_bump_per_request_and_none_without_change(client):
    pid = named(client, "Cuisine centrale")["id"]
    task = by_name(plan(client, pid))["Diagnostic"]
    p = change(
        client, pid, {"id": task["id"], "version": task["version"], "progress": 10, "name": "Diag"}
    )
    assert by_name(p.json())["Diag"]["version"] == task["version"] + 1
    # Lecture seule : aucune version ne bouge
    again = plan(client, pid)
    assert by_name(again)["Diag"]["version"] == task["version"] + 1


def test_without_version_nothing_changes(client):
    """Écran ancien, import, assistant : sans version envoyée, l'écriture passe comme avant."""
    pid = named(client, "Cuisine centrale")["id"]
    task = by_name(plan(client, pid))["Diagnostic"]
    assert change(client, pid, {"id": task["id"], "progress": 20}).status_code == 200
    assert change(client, pid, {"id": task["id"], "progress": 30}).status_code == 200


def test_kanban_move_from_an_old_board_gets_409(two):
    sophie, other = two
    pid = named(sophie, "Cuisine centrale")["id"]
    card = next(t for t in plan(other, pid)["tasks"] if t["kind"] == "task")
    columns = [c["key"] for c in plan(sophie, pid)["board_columns"]] or ["todo", "doing", "done"]
    ok = change(
        sophie, pid, {"id": card["id"], "version": card["version"], "board_column": columns[1]}
    )
    assert ok.status_code == 200, ok.text
    late = change(
        other, pid, {"id": card["id"], "version": card["version"], "board_column": columns[-1]}
    )
    assert late.status_code == 409


def test_reorder_with_old_version_gets_409(client):
    pid = named(client, "Cuisine centrale")["id"]
    task = next(t for t in plan(client, pid)["tasks"] if t["kind"] == "task")
    change(client, pid, {"id": task["id"], "progress": 15})
    moved = client.post(
        f"/api/tasks/{task['id']}/move",
        json={"parent_id": task["parent_id"], "before_id": None},
        headers={"If-Match": str(task["version"])},
    )
    assert moved.status_code == 409


def test_project_sheet_if_match(two):
    sophie, other = two
    pid = named(sophie, "Messagerie et agendas")["id"]
    v = sophie.get(f"/api/projects/{pid}").json()["version"]
    seen_by_other = other.get(f"/api/projects/{pid}").json()["version"]
    ok = sophie.patch(
        f"/api/projects/{pid}", json={"objective": "Un"}, headers={"If-Match": f'"{v}"'}
    )
    assert ok.status_code == 200 and ok.json()["version"] == v + 1
    late = other.patch(
        f"/api/projects/{pid}", json={"objective": "Deux"}, headers={"If-Match": str(seen_by_other)}
    )
    assert late.status_code == 409
    assert sophie.get(f"/api/projects/{pid}").json()["objective"] == "Un"
    bad = other.patch(f"/api/projects/{pid}", json={"objective": "X"}, headers={"If-Match": "abc"})
    assert bad.status_code == 400


def test_plan_move_does_not_make_the_project_sheet_stale(client):
    """Les dates tirées du planning ne rendent pas la fiche « ancienne »."""
    pid = named(client, "Cuisine centrale")["id"]
    v = client.get(f"/api/projects/{pid}").json()["version"]
    task = by_name(plan(client, pid))["Diagnostic"]
    change(
        client,
        pid,
        {
            "id": task["id"],
            "start_date": shift(task["start_date"], 7),
            "end_date": shift(task["end_date"], 7),
        },
    )
    assert client.get(f"/api/projects/{pid}").json()["version"] == v


def test_budget_line_from_an_old_state_gets_409(two):
    sophie, other = two
    pid = named(sophie, "Messagerie et agendas")["id"]
    line = sophie.get(f"/api/projects/{pid}/budget").json()["lines"][0]
    old = other.get(f"/api/projects/{pid}/budget").json()["lines"][0]
    assert line["version"] == old["version"]
    ok = sophie.patch(
        f"/api/budget-lines/{line['id']}",
        json={"label": "Licences"},
        headers={"If-Match": str(line["version"])},
    )
    assert ok.status_code == 200
    late = other.patch(
        f"/api/budget-lines/{old['id']}",
        json={"label": "Autre"},
        headers={"If-Match": str(old["version"])},
    )
    assert late.status_code == 409
    gone = other.delete(f"/api/budget-lines/{old['id']}", headers={"If-Match": str(old["version"])})
    assert gone.status_code == 409
    labels = [x["label"] for x in other.get(f"/api/projects/{pid}/budget").json()["lines"]]
    assert "Licences" in labels


def test_rights_come_before_versions(as_user):
    """Sans droit d'écriture : 403 (ou 404), jamais 409 ; la version ne révèle rien."""
    thomas = as_user("Thomas Roux")  # contributeur : avancement seulement
    m365 = named(thomas, "Messagerie et agendas")["id"]
    task = next(t for t in plan(thomas, m365)["tasks"] if t["kind"] == "task")
    moved = change(thomas, m365, {"id": task["id"], "version": 999, "start_date": "2027-02-01"})
    assert moved.status_code == 403
    assert (
        thomas.patch(
            f"/api/projects/{m365}", json={"name": "Autre"}, headers={"If-Match": "999"}
        ).status_code
        == 403
    )
    hidden = named(as_user("Sophie Garnier"), "Portail citoyen")["id"]
    nadia = as_user("Nadia Haddad")  # lectrice, ne voit pas « Portail citoyen »
    late = nadia.patch(f"/api/projects/{hidden}", json={"name": "Autre"}, headers={"If-Match": "1"})
    assert late.status_code == 404


@needs_pro
def test_assistant_proposal_expires_and_follows_versions(client, db):
    """La proposition porte les versions qu'elle modifie et une échéance (B-17)."""
    import uuid

    from app.models import Task
    from app.pro.ai.actions import outdated

    pid = named(client, "Cuisine centrale")["id"]
    task = by_name(plan(client, pid))["Diagnostic"]

    class Ctx:
        def __init__(self, session, tenant_id):
            self.session = session
            self.tenant = type("T", (), {"id": tenant_id})

    with db() as session:
        t = session.get(Task, uuid.UUID(task["id"]))
        ctx = Ctx(session, t.tenant_id)
        ref = f"Task:{task['id']}"
        later = (datetime.now(UTC) + timedelta(minutes=5)).isoformat()
        past = (datetime.now(UTC) - timedelta(minutes=1)).isoformat()
        assert outdated(ctx, {"versions": {ref: t.version}, "expires_at": later}) is None
        assert "expirée" in outdated(ctx, {"versions": {}, "expires_at": past})
        assert "périmée" in outdated(ctx, {"versions": {ref: t.version + 1}})
        assert "illisible" in outdated(ctx, {"versions": {"Autre:1": 1}})


def test_assistant_question_is_counted_before_the_call_and_given_back_on_failure(anonymous):
    """Quota (B-17) : la question est comptée sous verrou avant l'appel au fournisseur ; si
    l'appel échoue, elle est rendue."""
    from app.ai.providers import ProviderError, Reply
    from app.ai.routes import get_provider
    from app.core.config import Settings, get_settings

    on = Settings(
        database_url="sqlite+pysqlite:///:memory:",
        seed_demo=False,
        demo_login=True,
        ai_provider="openai",
        ai_base_url="http://localhost:11434/v1",
        ai_daily_questions=1,
    )
    app.dependency_overrides[get_settings] = lambda: on
    seen: list[int] = []
    c = login(anonymous, "Julie Bernard")

    class Counting:
        name = "fake"

        def complete(self, system, messages, tools):
            # Pendant l'appel, la question est déjà comptée : une seconde question simultanée
            # verrait la limite atteinte
            seen.append(c.get("/api/ai/status").json()["questions_left"])
            return Reply([{"type": "text", "text": "Réponse"}])

    class Broken:
        name = "fake"

        def complete(self, system, messages, tools):
            raise ProviderError("Fournisseur indisponible")

    try:
        app.dependency_overrides[get_provider] = lambda: Broken()
        assert c.post("/api/ai/ask", json={"question": "un"}).status_code == 502
        assert c.get("/api/ai/status").json()["questions_left"] == 1  # rendue
        app.dependency_overrides[get_provider] = lambda: Counting()
        assert c.post("/api/ai/ask", json={"question": "deux"}).status_code == 200
        assert seen == [0]
        assert c.post("/api/ai/ask", json={"question": "trois"}).status_code == 429
    finally:
        app.dependency_overrides.pop(get_provider, None)
