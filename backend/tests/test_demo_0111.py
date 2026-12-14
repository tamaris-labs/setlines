"""Jeu de démonstration et formation de la 0.1.11 (audit 0.1.10 : N28, N39) ; référent métier
(N41) dans test_lineup.py."""

from datetime import date

from sqlalchemy import delete, select

from app.models import Absence, Project, Role, RoleAssignment, Task, User
from demo.seed import (
    KEEP_CONTRIBUTOR,
    LATE_TASK,
    PRACTICE,
    SCENARIO_A,
    SCENARIO_B,
    TRAINEES,
    YEAR_END_ABSENCES,
    demo_tenant,
    seed_showcase_0111,
)


def _simulate(pilot):
    saved = {s["name"]: s["scenario"] for s in pilot.get("/api/peak/scenarios").json()}
    out = {}
    for name in (SCENARIO_A, SCENARIO_B):
        view = pilot.post("/api/peak/simulate", json=saved[name]).json()
        out[name] = {
            "summary": view["summary"],
            "conflicts": view["conflicts"],
            # Sans la charge mois par mois : depuis que le programme Autonomie numérique porte la
            # sienne (#389), l'équipe Applications est pleine en décembre, et quatre jours de
            # congé y déplacent trois jours de charge sans toucher aux chiffres de l'arbitrage
            "teams": [
                {k: v for k, v in t.items() if not k.startswith("months_") and k != "load"}
                for t in view["teams"]
            ],
        }
    return out


def test_year_end_absences_do_not_move_the_scenario_numbers(as_user, db):
    """N28 : les congés de fin d'année et les tâches ajoutées ne changent aucun chiffre de
    l'arbitrage (conflits, renfort B, décalages)."""
    pilot = as_user("Marc Lefèvre")
    with_extras = _simulate(pilot)
    with db() as s:
        assert s.scalars(
            select(Absence).where(
                Absence.start_date >= date(2026, 12, 1), Absence.end_date <= date(2026, 12, 31)
            )
        ).all()
        s.execute(
            delete(Absence).where(
                Absence.start_date >= date(2026, 12, 1), Absence.end_date <= date(2026, 12, 31)
            )
        )
        s.execute(delete(Task).where(Task.name == LATE_TASK[1]))
        s.commit()
    assert _simulate(pilot) == with_extras


def test_year_end_seed_is_idempotent(db):
    with db() as s:
        tenant = demo_tenant(s)
        count = lambda: len(s.scalars(select(Absence)).all())  # noqa: E731
        tasks = lambda: len(s.scalars(select(Task)).all())  # noqa: E731
        before = (count(), tasks())
        seed_showcase_0111(s, tenant)
        assert (count(), tasks()) == before
        december = {
            a.user_id for a in s.scalars(select(Absence).where(Absence.start_date.is_not(None)))
        }
        names = {u.name for u in s.scalars(select(User)) if u.id in december}
        assert {who for who, _, _ in YEAR_END_ABSENCES} <= names


def test_julie_sees_a_late_task_of_her_projects_and_others_have_work(as_user):
    julie = as_user("Julie Bernard").get("/api/me/work").json()
    late = [w for w in julie if w["via"] == "votre projet"]
    assert any(w["title"] == LATE_TASK[1] and w["owner"] for w in late)
    for name in ("Sandrine Leroy", "Antoine Pagès"):
        work = as_user(name).get("/api/me/work").json()
        assert any(w["kind"] == "task" and w["via"] == "vous" for w in work), name


def test_second_trainee_of_each_pair_co_leads_the_project(db, as_user):
    """N39 : le second stagiaire lance et déplace un jalon comme le premier."""
    with db() as s:
        for project_name, _, first, second, _ in PRACTICE:
            project = s.scalar(select(Project).where(Project.name == project_name))
            roles = {
                u.name: r.role
                for r in s.scalars(
                    select(RoleAssignment).where(RoleAssignment.scope_id == project.id)
                )
                for u in [s.get(User, r.user_id)]
            }
            want = Role.contributor if second in KEEP_CONTRIBUTOR else Role.manager
            assert roles[first] == Role.manager and roles[second] == want, project_name
    yanis = as_user("Yanis Belkacem")
    project = next(
        p
        for p in yanis.get("/api/projects").json()
        if p["name"] == "Dématérialisation des actes d'état civil"
    )
    assert project["access"]["can_edit"] is True


def test_login_screen_groups_the_six_trainees(anonymous):
    personas = anonymous.get("/api/auth/personas").json()
    group = [p for p in personas if p["group"] == "formation"]
    assert {p["user"]["name"] for p in group} == set(TRAINEES) and len(group) == 6
    one = next(p for p in group if p["user"]["name"] == "Yanis Belkacem")
    assert one["practice"] == "Dématérialisation des actes d'état civil"
    assert all(p["group"] is None for p in personas if p["user"]["name"] == "Sophie Garnier")
