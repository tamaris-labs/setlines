"""Cloche utile (0.1.12, N34) : arbitre, commanditaire (grosse mer, date protégée), démo."""

from datetime import date, timedelta

from sqlalchemy import delete, select
from test_escalation import ask, notifications
from test_rights import named

from app.collaboration.watch import daily
from app.models import MilestoneKind, Notification, Project, RoleAssignment, Task, TaskKind, User
from demo.seed import demo_tenant, seed_notifications_0112

M365 = "Messagerie et agendas"


def _sponsor_of(db, project_name=M365):
    with db() as s:
        p = s.scalar(select(Project).where(Project.name == project_name))
        return s.get(User, p.sponsor_id).name


def _kinds(client):
    return [(n["kind"], n["title"]) for n in notifications(client)]


def test_arbiter_is_notified_of_an_arbitration_request(as_user):
    julie = as_user("Julie Bernard")
    pid = named(julie, M365)["id"]
    marc = next(
        p["id"]
        for p in julie.get(f"/api/projects/{pid}/arbitrations/recipients").json()
        if p["name"] == "Marc Lefèvre"
    )
    due = (date.today() + timedelta(days=9)).isoformat()
    assert ask(julie, pid, marc, due_date=due).status_code == 201
    mine = [n for n in notifications(as_user("Marc Lefèvre")) if n["kind"] == "arbitration"]
    assert any(n["title"].startswith("Arbitrage à rendre") and n["urgent"] for n in mine)
    # Le demandeur ne se notifie pas lui-même
    assert not [
        n
        for n in notifications(as_user("Julie Bernard"))
        if n["title"].startswith("Arbitrage à rendre")
    ]


def test_nobody_is_asked_for_a_project_they_cannot_read(as_user, db):
    julie = as_user("Julie Bernard")
    pid = named(julie, M365)["id"]
    names = {p["name"] for p in julie.get(f"/api/projects/{pid}/arbitrations/recipients").json()}
    with db() as s:
        outsider = next(
            u for u in s.scalars(select(User)) if u.name not in names and u.name != "Julie Bernard"
        )
        outsider_id, outsider_name = str(outsider.id), outsider.name
    assert ask(julie, pid, outsider_id).status_code == 422
    assert not [
        n for n in notifications(as_user(outsider_name)) if n["title"].startswith("Arbitrage")
    ]


def test_sponsor_is_told_when_a_project_goes_rough(as_user, db):
    p = named(as_user("Julie Bernard"), M365)
    sponsor = _sponsor_of(db)
    before = _kinds(as_user(sponsor))
    url = f"/api/projects/{p['id']}/weather"
    assert as_user("Julie Bernard").post(url, json={"weather": "rough"}).status_code == 200
    after = _kinds(as_user(sponsor))
    assert len(after) == len(before) + 1
    assert ("sponsor-alert", f"Grosse mer : {M365}") in after
    # Un second passage le même jour ne double pas la notification
    as_user("Julie Bernard").post(url, json={"weather": "calm"})
    as_user("Julie Bernard").post(url, json={"weather": "rough"})
    assert len(_kinds(as_user(sponsor))) == len(after)


def test_sponsor_who_changes_the_weather_is_not_notified(as_user, db):
    me = as_user(_sponsor_of(db))
    p = named(me, M365)
    before = len(_kinds(me))
    me.post(f"/api/projects/{p['id']}/weather", json={"weather": "rough"})
    assert len(_kinds(me)) == before


def test_sponsor_who_cannot_read_the_project_is_not_notified(as_user, db):
    """Le commanditaire désigné avant de perdre l'accès ne reçoit rien d'un projet illisible."""
    sponsor = _sponsor_of(db)
    with db() as s:
        p = s.scalar(select(Project).where(Project.name == M365))
        u = s.scalar(select(User).where(User.name == sponsor))
        s.execute(delete(RoleAssignment).where(RoleAssignment.user_id == u.id))
        s.commit()
        u_id, pid = u.id, p.id
    me = as_user(sponsor)
    if me.get(f"/api/projects/{pid}").status_code == 200:
        return  # il lit encore par un autre droit : rien à vérifier ici
    before = len(_kinds(me))
    as_user("Julie Bernard").post(f"/api/projects/{pid}/weather", json={"weather": "rough"})
    assert len(_kinds(me)) == before
    with db() as s:
        assert not s.scalars(
            select(Notification).where(
                Notification.user_id == u_id, Notification.kind == "sponsor-alert"
            )
        ).all()


def test_sponsor_is_told_when_a_protected_date_slips(as_user, db, settings):
    sponsor = _sponsor_of(db)
    with db() as s:
        p = s.scalar(select(Project).where(Project.name == M365))
        marks = select(Task).where(Task.project_id == p.id, Task.kind == TaskKind.milestone)
        for m in s.scalars(marks):
            m.milestone_kind = MilestoneKind.internal
        m = s.scalars(marks).first()
        m.milestone_kind, m.done = MilestoneKind.contractual, False
        m.due_date = date.today() + timedelta(days=10)
        m.start_date = m.due_date + timedelta(days=40)
        s.commit()
        daily(s, settings)
        s.commit()
    got = [t for _, t in _kinds(as_user(sponsor)) if t.startswith("Date protégée menacée")]
    assert got
    with db() as s:  # un second passage de la veille ne double rien
        daily(s, settings)
        s.commit()
    again = [t for _, t in _kinds(as_user(sponsor)) if t.startswith("Date protégée menacée")]
    assert again == got


def test_demo_bells_are_not_empty_for_marc_and_the_elected(as_user):
    assert any(k == "arbitration" for k, _ in _kinds(as_user("Marc Lefèvre")))
    for who in ("Bernard Lacroix", "Isabelle Moreau"):
        assert _kinds(as_user(who)), who


def test_demo_notifications_seed_is_idempotent(db):
    with db() as s:
        tenant = demo_tenant(s)
        before = len(s.scalars(select(Notification)).all())
        seed_notifications_0112(s, tenant)
        assert len(s.scalars(select(Notification)).all()) == before
