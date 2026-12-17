"""Performances désignées par le profilage de la 1.1.9 (`docs/audits/2026-12-16-profilage-api.md`),
traitées en 1.2.0 : contexte de droits, liste des projets et tableau de bord lus avec moins de
requêtes, pour le même résultat."""

from sqlalchemy import event, select

from app.models import Project
from app.planning.schedule import milestone_late


def _statements(db, call) -> list[str]:
    engine = db.kw["bind"]
    seen: list[str] = []

    def spy(_conn, _cursor, statement, *_a, **_k):
        seen.append(" ".join(statement.split()))

    event.listen(engine, "before_cursor_execute", spy)
    try:
        assert call().status_code == 200
    finally:
        event.remove(engine, "before_cursor_execute", spy)
    return seen


def test_rights_context_reads_session_and_memberships_in_one_query(db, client):
    client.get("/api/projects")
    seen = _statements(db, lambda: client.get("/api/projects"))
    sessions = [s for s in seen if " FROM user_session" in s]
    assert len(sessions) == 1 and "JOIN membership" in sessions[0] and "JOIN tenant" in sessions[0]
    assert not [s for s in seen if s.split(" FROM ", 1)[-1].startswith("membership")]


def test_project_list_costs_fewer_queries_and_no_task_objects(db, client, as_user):
    for c in (client, as_user("Julie Bernard"), as_user("Hélène Vidal")):
        c.get("/api/projects")
        seen = _statements(db, lambda c=c: c.get("/api/projects"))
        # 23 avant la 1.2.0 (profilage) ; les tâches ne sont plus lues en objets complets
        assert len(seen) <= 20, (c, len(seen))  # mesuré sur les trois profils
        assert not [s for s in seen if s.startswith("SELECT task.project_id, task.id,")]


def test_project_list_keeps_plan_and_milestone_flags(db, client):
    """Planning et jalons protégés en retard, lus par colonnes : la même règle que la fiche."""
    rows = {}

    def walk(items):
        for o in items:
            rows[o["id"]] = o
            walk(o.get("children") or [])

    walk(client.get("/api/projects").json())
    with db() as s:
        projects = s.scalars(select(Project)).all()
        expected = {
            str(p.id): (p.has_plan, any(milestone_late(m, p) for m in p.milestones))
            for p in projects
        }
    compared = [pid for pid, o in rows.items() if not o["masked"]]
    assert compared
    assert any(expected[pid][1] for pid in compared) or any(expected[pid][0] for pid in compared)
    for pid in compared:
        o = rows[pid]
        assert (o["has_plan"], o["protected_milestone_at_risk"]) == expected[pid], o["name"]


def test_dashboard_costs_fewer_queries(db, client):
    client.get("/api/dashboard")
    seen = _statements(db, lambda: client.get("/api/dashboard"))
    assert len(seen) <= 26, len(seen)  # 28 avant la 1.2.0
