"""Saisie par fenêtre (0.4.1, plan § 4, lot 2) : mêmes résultats que l'ancien calcul.

Une saisie du Gantt (`?partial=true`) ne lit plus que les éléments qu'elle peut changer : les
éléments modifiés, les successeurs de ceux qui bougent, leurs prédécesseurs directs et leurs
phases. Deux plannings identiques reçoivent les mêmes saisies, l'un par fenêtre, l'autre par le
calcul complet (`partial=false`) : chaque élément et le projet doivent finir aux mêmes dates et au
même avancement. Le nombre de requêtes ne croît pas avec la taille du planning.
"""

import random
from datetime import date, timedelta

from charge_data import add_linked_plan
from sqlalchemy import event, select

from app.core.holidays import work_calendar
from app.models import Method, Project, ProjectKind, ProjectStatus, Task, Visibility, Weather
from app.planning.schedule import propagate, sync_project
from demo.seed import demo_tenant


def twin_plans(db, tasks: int = 120, chains: int = 6) -> tuple[str, str]:
    ids = []
    with db() as s:
        tenant = demo_tenant(s)
        for label in ("A", "B"):
            p = Project(
                tenant_id=tenant.id,
                kind=ProjectKind.project,
                method=Method.waterfall,
                status=ProjectStatus.active,
                name=f"Jumeau {label}",
                manager="Sophie Garnier",
                weather=Weather.calm,
                progress=0,
                start_date=date(2026, 9, 1),
                end_date=date(2027, 9, 1),
                visibility=Visibility.open,
            )
            s.add(p)
            s.flush()
            add_linked_plan(s, tenant, p, tasks, chains, random.Random(7))
            s.refresh(p)
            propagate(list(p.tasks), list(p.dependencies), work_calendar(tenant))
            sync_project(p)
            ids.append(str(p.id))
        s.commit()
    return ids[0], ids[1]


def state(client, pid: str):
    plan = client.get(f"/api/projects/{pid}/plan").json()
    rank = {t["id"]: i for i, t in enumerate(plan["tasks"])}
    items = [
        (t["name"], t["start_date"], t["end_date"], t["progress"])
        for t in sorted(plan["tasks"], key=lambda t: rank[t["id"]])
    ]
    project = client.get(f"/api/projects/{pid}").json()
    return items, (project["start_date"], project["end_date"], project["progress"])


def by_name(client, pid: str) -> dict:
    return {t["name"]: t for t in client.get(f"/api/projects/{pid}/plan").json()["tasks"]}


def shift(day: str, n: int) -> str:
    return (date.fromisoformat(day) + timedelta(days=n)).isoformat()


#: Saisies jouées sur les deux plannings : (nom de l'élément, changement)
EDITS = [
    ("Tâche 1.1", {"shift": 5}),  # tête de chaîne : toute la chaîne suit
    ("Tâche 2.7", {"shift": 12}),  # milieu de chaîne
    ("Tâche 3.3", {"shift": -4}),  # avancer ne tire pas la suite
    ("Tâche 4.2", {"progress": 60}),
    ("Tâche 5.5", {"end": 9}),  # allonger repousse la suite
    ("Tâche 1.10", {"shift": 30}),  # repousse la fin du projet
    ("Tâche 6.1", {"progress": 100}),
]


def play(client, pid: str, name: str, edit: dict, partial: bool):
    t = by_name(client, pid)[name]
    update = {"id": t["id"], "version": t["version"]}
    if "shift" in edit:
        update["start_date"] = shift(t["start_date"], edit["shift"])
        update["end_date"] = shift(t["end_date"], edit["shift"])
    if "end" in edit:
        update["end_date"] = shift(t["end_date"], edit["end"])
    if "progress" in edit:
        update["progress"] = edit["progress"]
    r = client.post(
        f"/api/projects/{pid}/plan?partial={'true' if partial else 'false'}",
        json={"updates": [update]},
    )
    assert r.status_code == 200, r.text
    return r


def test_window_gives_the_same_plan_as_the_full_recompute(db, as_user):
    a, b = twin_plans(db)
    sophie = as_user("Sophie Garnier")
    assert state(sophie, a) == state(sophie, b)
    for name, edit in EDITS:
        play(sophie, a, name, edit, partial=True)
        play(sophie, b, name, edit, partial=False)
        assert state(sophie, a) == state(sophie, b), name
    # Le résultat respecte tous ses liens : un calcul complet n'y change plus rien
    with db() as s:
        p = s.scalar(select(Project).where(Project.name == "Jumeau A"))
        before = {t.id: (t.start_date, t.end_date) for t in p.tasks}
        propagate(list(p.tasks), list(p.dependencies), work_calendar(demo_tenant(s)))
        assert {t.id: (t.start_date, t.end_date) for t in p.tasks} == before


def test_window_answers_only_what_changed(db, as_user):
    a, _ = twin_plans(db)
    sophie = as_user("Sophie Garnier")
    r = play(sophie, a, "Tâche 2.1", {"shift": 3}, partial=True)
    names = {t["name"] for t in r.json()["tasks"]}
    assert r.json()["partial"] is True
    # La tâche, ses successeurs de la chaîne 2 et leur phase ; rien des autres chaînes
    assert "Tâche 2.1" in names and "Phase 2" in names
    assert not any(n.startswith(("Tâche 1.", "Tâche 3.")) for n in names)


def test_window_reads_a_bounded_number_of_tasks(db, as_user):
    """Les tâches lues en objets suivent la phase touchée, pas la taille du planning."""
    from sqlalchemy.orm import Session

    pid, _ = twin_plans(db, tasks=60, chains=6)
    sophie = as_user("Sophie Garnier")
    t = by_name(sophie, pid)["Tâche 3.4"]
    loaded = set()

    def seen(_session, instance):
        if isinstance(instance, Task):
            loaded.add(instance.id)

    event.listen(Session, "loaded_as_persistent", seen)
    try:
        r = sophie.post(
            f"/api/projects/{pid}/plan?partial=true",
            json={"updates": [{"id": t["id"], "version": t["version"], "progress": 40}]},
        )
    finally:
        event.remove(Session, "loaded_as_persistent", seen)
    assert r.status_code == 200, r.text
    # La tâche, sa phase et ses voisines de phase : une chaîne sur six
    assert 0 < len(loaded) <= 60 // 6 + 2
