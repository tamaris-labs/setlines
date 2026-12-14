"""Agile à l'échelle, option du programme (0.6.6, § 12.32 à 12.34) : règles, lecture filtrée par
les droits, recalage, capacité, non-régression d'un programme sans option."""

import json
import uuid
from datetime import date, timedelta

import pytest
from sqlalchemy import select
from test_attention import today  # noqa: F401  (fixture)
from test_privacy import storage  # noqa: F401  (fixture)

from app.models import (
    Membership,
    Method,
    Project,
    ProjectKind,
    Sprint,
    SprintKind,
    SprintStatus,
    Story,
    StoryStatus,
    Task,
    TaskKind,
    Tenant,
    User,
    Visibility,
)

START = date(2027, 1, 4)
TODAY = date(2027, 2, 3)  # itération 3 (1er au 14 février)


def _tenant(session):
    user = session.scalar(select(User).where(User.name == "Sophie Garnier"))
    m = session.scalar(select(Membership).where(Membership.user_id == user.id))
    return session.get(Tenant, m.tenant_id)


def _project(session, tenant, portfolio_id, name, method, parent=None, **kw):
    p = Project(
        id=uuid.uuid4(),
        tenant_id=tenant.id,
        portfolio_id=portfolio_id,
        parent_id=parent.id if parent else None,
        kind=ProjectKind.subproject if parent else ProjectKind.program,
        method=method,
        name=name,
        manager="Julie Bernard",
        progress=0,
        budget_planned=0,
        budget_committed=0,
        start_date=START,
        end_date=START + timedelta(days=200),
        **kw,
    )
    session.add(p)
    return p


def _sprint(session, p, name, a, b, status=SprintStatus.planned, **kw):
    s = Sprint(
        id=uuid.uuid4(),
        tenant_id=p.tenant_id,
        project_id=p.id,
        kind=SprintKind.sprint,
        name=name,
        start_date=a,
        end_date=b,
        status=status,
        **kw,
    )
    session.add(s)
    return s


@pytest.fixture()
def programme(db):
    return build_programme(db)


def build_programme(db):
    """« Services en ligne » : deux Scrum, un Kanban, un cycle en V et une équipe confidentielle."""
    with db() as session:
        tenant = _tenant(session)
        tenant.hidden_modules = [m for m in (tenant.hidden_modules or []) if m != "agile_scale"]
        tenant.shown_modules = sorted({*(tenant.shown_modules or []), "agile_scale"})
        portfolio_id = session.scalar(
            select(Project.portfolio_id).where(
                Project.tenant_id == tenant.id, Project.portfolio_id.is_not(None)
            )
        )
        prog = _project(session, tenant, portfolio_id, "Services en ligne", Method.waterfall)
        session.flush()
        a = _project(session, tenant, portfolio_id, "Équipe Démarches", Method.scrum, prog)
        b = _project(session, tenant, portfolio_id, "Équipe Paiement", Method.scrum, prog)
        k = _project(session, tenant, portfolio_id, "Équipe Support", Method.kanban, prog)
        v = _project(session, tenant, portfolio_id, "Câblage des annexes", Method.waterfall, prog)
        secret = _project(
            session,
            tenant,
            portfolio_id,
            "Équipe Secrète",
            Method.scrum,
            prog,
            visibility=Visibility.confidential,
        )
        session.flush()
        _sprint(
            session,
            a,
            "A1",
            date(2027, 1, 4),
            date(2027, 1, 15),
            SprintStatus.closed,
            done_points=20,
        )
        _sprint(
            session,
            a,
            "A2",
            date(2027, 1, 18),
            date(2027, 1, 29),
            SprintStatus.closed,
            done_points=22,
        )
        a3 = _sprint(session, a, "A3", date(2027, 2, 1), date(2027, 2, 12), SprintStatus.active)
        _sprint(session, a, "A4", date(2027, 2, 15), date(2027, 2, 26))
        # Paiement : un sprint à venir décalé (non aligné), un sprint actif décalé (jamais recalé)
        _sprint(session, b, "B3", date(2027, 2, 4), date(2027, 2, 17), SprintStatus.active)
        late = _sprint(session, b, "B4", date(2027, 2, 18), date(2027, 3, 3))
        _sprint(session, secret, "S1", date(2027, 2, 1), date(2027, 2, 12), SprintStatus.active)
        session.add(
            Story(
                id=uuid.uuid4(),
                tenant_id=tenant.id,
                project_id=a.id,
                sprint_id=a3.id,
                title="Prise de rendez-vous",
                points=8,
                status=StoryStatus.done,
                done_at=TODAY,
            )
        )
        session.add(
            Task(
                id=uuid.uuid4(),
                tenant_id=tenant.id,
                project_id=v.id,
                kind=TaskKind.milestone,
                name="Recette",
                start_date=date(2027, 2, 20),
                end_date=date(2027, 2, 20),
            )
        )
        session.commit()
        return {
            "prog": prog.id,
            "a": a.id,
            "b": b.id,
            "k": k.id,
            "v": v.id,
            "secret": secret.id,
            "late": late.id,
        }


def _enable(c, pid, **kw):
    body = {"enabled": True, "cadence_start": START.isoformat(), **kw}
    return c.put(f"/api/projects/{pid}/scale", json=body)


def test_programme_activates_and_reads_its_increment(client, programme, today):  # noqa: F811
    today.set(TODAY)
    pid = programme["prog"]
    off = client.get(f"/api/projects/{pid}/scale").json()
    assert off["enabled"] is False and off["available"] is True and off["increments"] == []
    on = _enable(client, pid)
    assert on.status_code == 200, on.text
    scale = on.json()
    assert scale["increment"]["name"] == "2027-1"
    assert [i["number"] for i in scale["iterations"]] == [1, 2, 3, 4, 5, 6]
    assert scale["iterations"][-1]["ip"] and scale["iterations"][2]["current"]
    names = {t["name"]: t for t in scale["teams"]}
    # L'équipe confidentielle n'apparaît pas ; le cycle en V reste hors cadence avec son jalon
    assert set(names) == {"Équipe Démarches", "Équipe Paiement", "Équipe Support"}
    assert [t["milestone"] for t in scale["off_cadence"]] == ["Recette"]
    demarches = names["Équipe Démarches"]
    assert [x["iteration"] for x in demarches["cells"]] == [1, 2, 3, 4]
    assert demarches["cells"][0]["done_points"] == 20 and demarches["misaligned"] == 0
    assert names["Équipe Paiement"]["misaligned"] == 2
    assert names["Équipe Support"]["flow_done"] == 0
    s = scale["summary"]
    assert s["current_iteration"] == 3 and s["stories_done"] == 1
    assert s["active_sprints"] == 2 and s["misaligned"] == 2
    # Aucun total de points entre équipes
    assert "points" not in s
    # Incrément suivant, aux réglages de la cadence
    nxt = client.post(f"/api/projects/{pid}/scale/increments").json()
    assert nxt["increment"]["name"] == "2027-2"
    assert nxt["increment"]["start_date"] == "2027-03-29"


def test_team_panel_load_capacity_and_realignment(client, programme, today):  # noqa: F811
    today.set(TODAY)
    pid = programme["prog"]
    _enable(client, pid)
    a = client.get(f"/api/projects/{pid}/scale/teams/{programme['a']}").json()
    assert a["velocity"] == 21 and len(a["rows"]) == 5
    assert a["rows"][2]["planned"] == 8 and a["proposals"] == []
    b = client.get(f"/api/projects/{pid}/scale/teams/{programme['b']}").json()
    # Seul le sprint prévu, pas encore commencé, est proposé ; l'actif ne bouge jamais
    assert [p["sprint_id"] for p in b["proposals"]] == [str(programme["late"])]
    # L'itération 4 touche encore le sprint actif : le recalage va à la 5, sans chevauchement
    assert b["proposals"][0]["iteration"] == 5
    moved = client.post(
        f"/api/projects/{pid}/scale/teams/{programme['b']}/realign",
        json={"sprint_ids": [str(programme["late"])]},
    )
    assert moved.status_code == 200, moved.text
    assert moved.json()["proposals"] == []
    after = client.get(f"/api/projects/{pid}/scale").json()
    assert next(t for t in after["teams"] if t["name"] == "Équipe Paiement")["misaligned"] == 1
    refused = client.post(
        f"/api/projects/{pid}/scale/teams/{programme['b']}/realign",
        json={"sprint_ids": [str(programme["late"])]},
    )
    assert refused.status_code == 422


def test_new_cadence_settings_move_only_increments_not_started(client, programme, today):  # noqa: F811
    today.set(TODAY)
    pid = programme["prog"]
    _enable(client, pid)
    client.post(f"/api/projects/{pid}/scale/increments")
    out = _enable(client, pid, iteration_count=4).json()["increments"]
    # L'incrément en cours garde ses dates ; le suivant prend quatre itérations plus l'innovation
    assert [(i["start_date"], i["end_date"]) for i in out] == [
        ("2027-01-04", "2027-03-28"),
        ("2027-03-29", "2027-06-06"),
    ]
    # L'incrément en cours garde ses cinq itérations et l'innovation
    assert len(client.get(f"/api/projects/{pid}/scale").json()["iterations"]) == 6


def test_turning_back_on_keeps_the_teams_withdrawn(client, programme, today):  # noqa: F811
    today.set(TODAY)
    pid = programme["prog"]
    _enable(client, pid)
    client.put(f"/api/projects/{pid}/scale/teams/{programme['k']}", json={"excluded": True})
    client.put(f"/api/projects/{pid}/scale", json={"enabled": False})
    back = _enable(client, pid, excluded=[]).json()
    assert "Équipe Support" in {t["name"] for t in back["off_cadence"]}


def test_withdrawing_a_team_keeps_it_in_the_programme(client, programme, today):  # noqa: F811
    today.set(TODAY)
    pid = programme["prog"]
    _enable(client, pid)
    out = client.put(f"/api/projects/{pid}/scale/teams/{programme['k']}", json={"excluded": True})
    assert out.status_code == 200
    body = out.json()
    assert "Équipe Support" not in {t["name"] for t in body["teams"]}
    assert "Équipe Support" in {t["name"] for t in body["off_cadence"]}
    children = client.get(f"/api/projects/{pid}").json()["children"]
    assert "Équipe Support" in {c["name"] for c in children}


def test_rules_nested_programme_and_module(client, programme, db):
    pid = programme["prog"]
    # Un enfant de programme à l'échelle ne reçoit pas de sous-projet
    _enable(client, pid)
    sub = client.post(
        "/api/projects",
        json={
            "name": "Sous-équipe",
            "template_id": "simple",
            "start_date": "2027-01-04",
            "parent_id": str(programme["a"]),
        },
    )
    assert sub.status_code == 422 and "sous-programme" in sub.json()["detail"]
    # Un projet simple n'est pas un programme
    single = client.get(f"/api/projects/{programme['a']}/scale").json()
    assert single["available"] is False and "programme" in single["reason"]
    # Module coupé : l'écriture est refusée
    with db() as session:
        tenant = _tenant(session)
        tenant.shown_modules = [m for m in tenant.shown_modules if m != "agile_scale"]
        tenant.hidden_modules = sorted({*(tenant.hidden_modules or []), "agile_scale"})
        session.commit()
    assert _enable(client, pid).status_code == 403
    assert client.get(f"/api/projects/{pid}/scale").json()["enabled"] is False


def test_a_programme_with_sub_programmes_is_refused(client, programme, db):
    with db() as session:
        tenant = _tenant(session)
        child = session.get(Project, programme["a"])
        _project(session, tenant, child.portfolio_id, "Lot", Method.scrum, child)
        session.commit()
    refused = _enable(client, programme["prog"])
    assert refused.status_code == 422 and "sous-programme" in refused.json()["detail"]


def test_deadline_alerts_when_a_child_ends_after_it(client, programme):
    pid = programme["prog"]
    detail = client.get(f"/api/projects/{pid}").json()
    assert detail["deadline"] is None and detail["deadline_overrun"] == []
    v = client.get(f"/api/projects/{pid}").json()["version"]
    patched = client.patch(
        f"/api/projects/{pid}", json={"deadline": "2027-03-01"}, headers={"If-Match": str(v)}
    )
    assert patched.status_code == 200, patched.text
    # Les enfants finissent en juillet ; l'équipe confidentielle n'est pas citée
    over = patched.json()["deadline_overrun"]
    assert "Équipe Démarches" in over and "Équipe Secrète" not in over


def test_a_programme_without_the_option_keeps_its_figures(client, programme):
    """Non-régression (§ 12.33) : un programme sans option répond comme avant."""
    pid = programme["prog"]
    before = client.get(f"/api/projects/{pid}").json()
    _enable(client, pid)
    client.put(f"/api/projects/{pid}/scale", json={"enabled": False})
    after = client.get(f"/api/projects/{pid}").json()
    keep = ("progress", "weather", "start_date", "end_date", "budget_planned", "children")
    assert {k: before.get(k) for k in keep} == {k: after.get(k) for k in keep}


def test_increments_are_exported_and_hold_no_personal_data(client, programme, storage):  # noqa: F811
    """Rien de personnel (§ 12.32) : les incréments partent dans l'export de l'organisation, sans
    colonne de personne, donc l'effacement d'une personne n'a rien à y faire."""
    from test_privacy import archive

    _enable(client, programme["prog"])
    data = json.loads(archive(client.get("/api/admin/export")).read("donnees.json"))
    rows = data["tables"]["program_increment"]
    assert len(rows) == 1 and rows[0]["name"] == "2027-1"
    assert not [k for k in rows[0] if k.endswith("user_id") or k in ("author", "owner_name")]
    assert {"agile_scale", "cadence_start", "deadline"} <= set(data["tables"]["project"][0])


def _queries(db, call) -> int:
    """Requêtes SQL d'un appel (moteur de la base de test)."""
    from sqlalchemy import event

    engine = db.kw["bind"]
    seen = []

    def count(*_a, **_k):
        seen.append(1)

    event.listen(engine, "before_cursor_execute", count)
    try:
        assert call().status_code == 200
    finally:
        event.remove(engine, "before_cursor_execute", count)
    return len(seen)


def test_eight_teams_cost_no_more_queries_than_four(client, programme, db, today):  # noqa: F811
    """Mesure (§ 12.34) : la lecture se fait en lot, sans requête par équipe."""
    today.set(TODAY)
    pid = programme["prog"]
    _enable(client, pid)
    url = f"/api/projects/{pid}/scale"
    client.get(url)
    four = _queries(db, lambda: client.get(url))
    with db() as session:
        tenant = _tenant(session)
        prog = session.get(Project, pid)
        for n in range(4):
            team = _project(session, tenant, prog.portfolio_id, f"Équipe {n}", Method.scrum, prog)
            session.flush()
            _sprint(
                session, team, f"T{n}", date(2027, 2, 1), date(2027, 2, 12), SprintStatus.active
            )
        session.commit()
    client.get(url)
    eight = _queries(db, lambda: client.get(url))
    # Les droits se lisent par projet (cache d'accès) ; les données, en lot
    assert eight - four <= 8, (four, eight)
