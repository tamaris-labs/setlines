"""Règles du planning côté serveur, sans base de données."""

import uuid
from datetime import date, timedelta

import pytest

from app.models import Dependency, MilestoneKind, Project, Task, TaskKind
from app.planning.schedule import CycleError, check_acyclic, milestone_late, propagate, sync_project


def task(name, start, end=None, kind=TaskKind.task, parent=None, progress=0, **extra):
    return Task(
        id=uuid.uuid4(),
        name=name,
        kind=kind,
        start_date=start,
        end_date=end or start,
        parent_id=parent.id if parent else None,
        progress=progress,
        done=extra.pop("done", False),
        **extra,
    )


def link(a, b, lag=0):
    return Dependency(id=uuid.uuid4(), predecessor_id=a.id, successor_id=b.id, lag_days=lag)


def test_successor_is_pushed_after_predecessor():
    a = task("A", date(2027, 1, 4), date(2027, 1, 8))  # 5 jours
    b = task("B", date(2027, 1, 6), date(2027, 1, 7))  # 2 jours, commence trop tôt
    propagate([a, b], [link(a, b)])
    assert (b.start_date, b.end_date) == (date(2027, 1, 9), date(2027, 1, 10))


def test_lag_and_milestone():
    a = task("A", date(2027, 1, 4), date(2027, 1, 8))
    m = task("Jalon", date(2027, 1, 5), kind=TaskKind.milestone)
    propagate([a, m], [link(a, m, lag=2)])
    assert m.start_date == m.end_date == date(2027, 1, 11)


def test_never_pulls_backwards():
    a = task("A", date(2027, 1, 4), date(2027, 1, 8))
    b = task("B", date(2027, 2, 1), date(2027, 2, 5))
    propagate([a, b], [link(a, b)])
    assert b.start_date == date(2027, 2, 1)


def test_phase_spans_children_and_weights_progress():
    phase = task("Phase", date(2027, 1, 1), kind=TaskKind.phase)
    a = task("A", date(2027, 1, 4), date(2027, 1, 13), parent=phase, progress=100)  # 10 j
    b = task("B", date(2027, 1, 14), date(2027, 1, 23), parent=phase, progress=0)  # 10 j
    propagate([phase, a, b], [])
    assert (phase.start_date, phase.end_date, phase.progress) == (
        date(2027, 1, 4),
        date(2027, 1, 23),
        50,
    )


def test_cycle_is_refused():
    a = task("A", date(2027, 1, 4), date(2027, 1, 8))
    b = task("B", date(2027, 1, 9), date(2027, 1, 10))
    with pytest.raises(CycleError):
        check_acyclic([a, b], [link(a, b), link(b, a)])


def test_project_takes_dates_and_progress_from_plan():
    p = Project(name="P")
    a = task("A", date(2027, 1, 4), date(2027, 1, 13), progress=100)
    b = task("B", date(2027, 1, 14), date(2027, 1, 23), progress=0)
    end = task("Fin", date(2027, 1, 25), kind=TaskKind.milestone)
    p.tasks = [a, b, end]
    sync_project(p)
    assert (p.start_date, p.end_date, p.progress) == (date(2027, 1, 4), date(2027, 1, 25), 50)


def test_protected_milestone_late_only_when_planned_after_due():
    p = Project(name="P")
    work = task("A", date(2027, 1, 4), date(2027, 1, 13))
    m = task(
        "Réception",
        date(2027, 1, 20),
        kind=TaskKind.milestone,
        milestone_kind=MilestoneKind.contractual,
        due_date=date(2027, 1, 20),
    )
    p.tasks = [work, m]
    assert milestone_late(m, p) is False
    m.start_date = m.end_date = date(2027, 1, 27)
    assert milestone_late(m, p) is True
    m.done = True
    assert milestone_late(m, p) is False


# --- Recalcul en indices (0.1.16) : mêmes résultats que l'algorithme d'avant ---


def _reference_propagate(tasks, deps):
    """L'algorithme de la 0.1.15, gardé ici comme témoin."""
    from datetime import timedelta

    from app.planning.schedule import exclusive_end, recompute_phases

    work = [t for t in tasks if t.kind != TaskKind.phase]
    by_id = {t.id: t for t in work}
    preds: dict = {t.id: [] for t in work}
    incoming: dict = {t.id: [] for t in work}
    for d in deps:
        if d.successor_id in incoming and d.predecessor_id in by_id:
            incoming[d.successor_id].append(d)
            preds[d.successor_id].append(d.predecessor_id)
    state: dict = {}
    order: list = []

    def visit(t):
        mark = state.get(t.id)
        if mark == "done":
            return
        if mark == "visiting":
            raise CycleError(t.name)
        state[t.id] = "visiting"
        for pid in preds[t.id]:
            visit(by_id[pid])
        state[t.id] = "done"
        order.append(t)

    for t in work:
        visit(t)
    for t in order:
        bounds = [
            exclusive_end(by_id[d.predecessor_id]) + timedelta(days=d.lag_days)
            for d in incoming[t.id]
        ]
        if bounds and t.start_date < max(bounds):
            shift = max(bounds) - t.start_date
            t.start_date += shift
            t.end_date += shift
    recompute_phases(tasks)


def _random_plan(rng):
    from datetime import timedelta

    count = rng.randint(0, 3)
    phases = [task(f"P{i}", date(2027, 1, 4), kind=TaskKind.phase) for i in range(count)]
    items = []
    for i in range(rng.randint(1, 25)):
        start = date(2027, 1, 4) + timedelta(days=rng.randint(0, 60))
        kind = TaskKind.milestone if rng.random() < 0.2 else TaskKind.task
        end = start if kind == TaskKind.milestone else start + timedelta(days=rng.randint(0, 9))
        parent = rng.choice(phases) if phases and rng.random() < 0.6 else None
        done = rng.randint(0, 100)
        items.append(task(f"T{i}", start, end, kind=kind, parent=parent, progress=done))
    deps = []
    for _ in range(rng.randint(0, 30)):
        a, b = rng.choice(items), rng.choice(items)
        if a is not b:
            deps.append(link(a, b, rng.randint(-2, 5)))
    every = phases + items
    rng.shuffle(every)
    return every, deps


def _state(tasks):
    return [(t.name, t.start_date, t.end_date, t.progress) for t in tasks]


def test_propagate_matches_the_previous_algorithm():
    import copy
    import random

    rng = random.Random(16)
    cycles = 0
    for _ in range(3000):
        tasks, deps = _random_plan(rng)
        mine, ref = copy.deepcopy((tasks, deps)), copy.deepcopy((tasks, deps))
        try:
            propagate(*mine)
            got = ("ok", _state(mine[0]))
        except CycleError as error:
            got = ("cycle", str(error))
        try:
            _reference_propagate(*ref)
            want = ("ok", _state(ref[0]))
        except CycleError as error:
            want = ("cycle", str(error))
            cycles += 1
        assert got == want
    assert cycles > 100  # les cycles sont bien éprouvés


def test_materialize_drops_the_same_links_as_before():
    """0.1.16 : l'import vérifie les boucles par lien sans retrier le planning ; liens retenus et
    refusés identiques à l'ancienne méthode (tri complet après chaque lien)."""
    import random

    from app.planning.builder import PlanItem, materialize

    def reference(items):
        project = Project(name="R", start_date=date(2027, 1, 4), tenant_id=uuid.uuid4())
        tasks = {i.key: task(i.key, i.start, i.end, kind=i.kind) for i in items}
        for t in tasks.values():
            t.id = uuid.uuid4()
        project.tasks = list(tasks.values())
        kept, dropped = [], []
        for item in items:
            for key, _lag in item.deps:
                pred = tasks.get(key)
                if pred is None or key == item.key or TaskKind.phase in (pred.kind, item.kind):
                    continue
                dep = Dependency(predecessor_id=pred.id, successor_id=tasks[item.key].id)
                project.dependencies.append(dep)
                try:
                    check_acyclic(project.tasks, project.dependencies)
                    kept.append((key, item.key))
                except CycleError:
                    project.dependencies.remove(dep)
                    dropped.append((key, item.key))
        return kept, dropped

    rng = random.Random(16)
    for _ in range(1500):
        count = rng.randint(1, 18)
        items = []
        for i in range(count):
            kind = rng.choice([TaskKind.task] * 4 + [TaskKind.milestone, TaskKind.phase])
            start = date(2027, 1, 4) + timedelta(days=rng.randint(0, 30))
            items.append(PlanItem(key=f"K{i}", kind=kind, name=f"K{i}", start=start, end=start))
        for _ in range(rng.randint(0, 30)):
            a, b = rng.choice(items), rng.choice(items)
            b.deps.append((rng.choice([a.key, "absent"]), rng.randint(0, 3)))
        project = Project(name="N", start_date=date(2027, 1, 4), tenant_id=uuid.uuid4())
        project.id = uuid.uuid4()
        built = materialize(project, items)
        names = {t.id: k for k, t in built.tasks.items()}
        kept = [(names[d.predecessor_id], names[d.successor_id]) for d in project.dependencies]
        dropped = [(a.key, b.key) for a, b in built.dropped_links]
        assert (kept, dropped) == reference(items)
