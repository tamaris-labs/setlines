"""Règles du planning côté serveur, jumelles de `frontend/src/gantt/schedule.ts`.

Le serveur fait autorité : après chaque modification, il recale les successeurs, recalcule les
phases, puis les dates et l'avancement du projet. L'import (lot L4) réutilisera ces règles.
"""

from datetime import date, timedelta

from app.core.holidays import WorkCalendar
from app.models import Dependency, Project, Task, TaskKind


class CycleError(ValueError):
    def __init__(self, task_name: str) -> None:
        super().__init__(f"Dépendance circulaire autour de « {task_name} »")


def exclusive_end(task: Task) -> date:
    """Premier jour libre après la tâche (le jour même pour un jalon)."""
    return task.start_date + timedelta(days=task.duration)


Link = tuple[int, int, str]


def _links(tasks: list[Task], deps) -> list[list[Link]]:
    """Prédécesseurs de chaque élément, par position dans `tasks` : (position, décalage, type).
    Un lien sans type (ligne lue d'avant la 0.4.0) est fin-début."""
    index = {t.id: i for i, t in enumerate(tasks)}
    preds: list[list[Link]] = [[] for _ in tasks]
    for d in deps:
        succ, pred = index.get(d.successor_id), index.get(d.predecessor_id)
        if succ is not None and pred is not None:
            kind = getattr(d, "link_type", None) or "FS"
            preds[succ].append((pred, d.lag_days or 0, kind))
    return preds


def shift_working(calendar: WorkCalendar, boundary: date, days: int) -> date:
    """Avance (ou recule, `days` négatif) une limite entre deux jours d'autant de jours ouvrés.

    Une limite est le début d'un jour : la fin exclusive d'une tâche, ou son début. Avancer d'un
    jour ouvré franchit le prochain jour ouvré ; reculer d'un jour ouvré se place au début du
    dernier jour ouvré qui précède. Jumeau de `shiftWorking` (`gantt/workCalendar.ts`).
    """
    one = timedelta(days=1)
    for _ in range(max(days, 0)):
        boundary = calendar.next_working(boundary) + one
    for _ in range(max(-days, 0)):
        boundary = calendar.previous_working(boundary - one)
    return boundary


def earliest_start(
    task: Task,
    links: list[tuple[Task, int, str]],
    calendar: WorkCalendar | None,
    length: int | None = None,
) -> date:
    """Premier début permis par les liens, pour les quatre types (0.4.0).

    Sans calendrier, en jours calendaires : fin-début `début ≥ fin(préd.) + décalage`, début-début
    `début ≥ début(préd.) + décalage`, fin-fin `fin ≥ fin(préd.) + décalage`, début-fin
    `fin ≥ début(préd.) + décalage` (fins exclusives). Avec le calendrier (tâche seulement), le
    décalage se compte en jours ouvrés et la tâche garde `length` jours ouvrés. Une intervention
    exceptionnelle (1.1.8) garde ses jours calendaires : elle peut tomber un week-end.
    """
    worked = calendar is not None and task.kind == TaskKind.task and not task.exceptional
    best: date | None = None
    for pred, lag, kind in links:
        anchor = pred.start_date if kind[0] == "S" else exclusive_end(pred)
        if calendar is not None:
            bound = shift_working(calendar, anchor, lag)
        else:
            bound = anchor + timedelta(days=lag)
        if kind[1] == "S":  # le lien contraint le début du successeur
            start = calendar.next_working(bound) if worked and calendar else bound
        elif worked and calendar:  # sa fin : il démarre `length` jours ouvrés plus tôt
            start = shift_working(calendar, bound, -(length or 1))
        else:
            start = bound - timedelta(days=task.duration)
        best = start if best is None or start > best else best
    return best if best is not None else task.start_date


def _order(tasks: list[Task], preds: list[list[Link]]) -> list[int]:
    """Parcours en profondeur, prédécesseurs d'abord, dans l'ordre des éléments puis des liens.
    Sans récursion ni identifiants hachés (0.1.16) : 1 000 tâches liées en quelques ms."""
    state = [0] * len(tasks)  # 0 à voir, 1 en cours, 2 placé
    out: list[int] = []
    for root in range(len(tasks)):
        if state[root]:
            continue
        state[root] = 1
        stack = [(root, 0)]
        while stack:
            node, k = stack[-1]
            if k < len(preds[node]):
                stack[-1] = (node, k + 1)
                pred = preds[node][k][0]
                if state[pred] == 2:
                    continue
                if state[pred] == 1:
                    raise CycleError(tasks[pred].name)
                state[pred] = 1
                stack.append((pred, 0))
            else:
                stack.pop()
                state[node] = 2
                out.append(node)
    return out


def topo_order(tasks: list[Task], deps: list[Dependency]) -> list[Task]:
    return [tasks[i] for i in _order(tasks, _links(tasks, deps))]


def check_acyclic(tasks: list[Task], deps: list[Dependency]) -> None:
    topo_order([t for t in tasks if t.kind != TaskKind.phase], deps)


def propagate(
    tasks: list[Task], deps: list[Dependency], calendar: WorkCalendar | None = None
) -> None:
    """Pousse les successeurs pour respecter les liens ; n'avance jamais une tâche.

    Avec le calendrier de l'organisation (P15), une tâche poussée démarre un jour ouvré et garde
    sa durée en jours ouvrés : elle ne tombe plus un week-end ou un jour férié, et sa fin se
    recompte. Sans calendrier, les durées restent en jours calendaires (comportement d'avant).
    Une intervention exceptionnelle (1.1.8) se décale en jours calendaires, sans rejoindre le
    premier jour ouvré.
    """
    work = [t for t in tasks if t.kind != TaskKind.phase]
    preds = _links(work, deps)
    # Prédécesseurs placés avant chaque élément (ordre topologique) : leurs dates sont définitives
    for i in _order(work, preds):
        task = work[i]
        if not preds[i]:
            continue
        worked = calendar is not None and task.kind == TaskKind.task and not task.exceptional
        length = (
            calendar.working_length(task.start_date, task.end_date) if calendar and worked else None
        )
        links = [(work[p], lag, kind) for p, lag, kind in preds[i]]
        bound = earliest_start(task, links, calendar, length)
        if task.start_date < bound:
            if worked and calendar is not None and length is not None:
                task.start_date = bound
                task.end_date = calendar.last_day(bound, length)
            else:
                shift = bound - task.start_date
                task.start_date += shift
                task.end_date += shift
    recompute_phases(tasks)


def recompute_phases(tasks: list[Task]) -> None:
    """Une phase couvre exactement ses éléments ; son avancement est pondéré par la durée."""
    # Enfants regroupés en un passage (0.1.16) : 1 000 tâches ne font plus 1 000 parcours
    by_parent: dict = {}
    for t in tasks:
        if t.parent_id is not None:
            by_parent.setdefault(t.parent_id, []).append(t)
    for phase in (t for t in tasks if t.kind == TaskKind.phase):
        children = by_parent.get(phase.id)
        if not children:
            continue
        phase.start_date = min(c.start_date for c in children)
        finish = max(exclusive_end(c) for c in children)
        phase.end_date = max(phase.start_date, finish - timedelta(days=1))
        weighted = [(c.duration, c.progress or 0) for c in children if c.kind == TaskKind.task]
        total = sum(d for d, _ in weighted)
        if total:
            phase.progress = round(sum(d * p for d, p in weighted) / total)


def sync_project(project: Project) -> None:
    """Un projet suivi en détail tire ses dates et son avancement de son planning.

    Les phases sont recalées au passage : elles couvrent toujours leurs éléments.
    """
    if not project.has_plan:
        return
    recompute_phases(list(project.tasks))
    if getattr(project.method, "value", project.method) == "scrum":
        # Lot CD : un projet Scrum tient ses dates de ses sprints et avance de ses points ;
        # son planning ne porte que des jalons de livraison
        return
    items = [t for t in project.tasks if t.kind != TaskKind.phase]
    project.start_date = min(t.start_date for t in items)
    project.end_date = max(t.end_date for t in items)
    tasks = [t for t in items if t.kind == TaskKind.task]
    total = sum(t.duration for t in tasks)
    if total:
        project.progress = round(sum(t.duration * (t.progress or 0) for t in tasks) / total)


def follow_milestones(project: Project) -> None:
    """Projet sans tâche (jalons seuls) : un jalon reculé au-delà de la fin prévue emporte la
    fin avec lui (N14). La fin ne raccourcit pas d'elle-même : elle reste la date déclarée."""
    if project.has_plan or getattr(project.method, "value", project.method) == "scrum":
        return
    dates = [t.start_date for t in project.milestones if t.start_date]
    if dates and project.end_date and max(dates) > project.end_date:
        project.end_date = max(dates)


def milestone_late(milestone: Task, project: Project) -> bool:
    """Un jalon protégé non atteint est à risque si sa date prévue dépasse sa date due.

    Sans planning détaillé, on compare la date due à la fin prévue du projet.
    """
    if not milestone.protected or milestone.done or milestone.due_date is None:
        return False
    if project.has_plan:
        return milestone.start_date > milestone.due_date
    return project.end_date is not None and project.end_date > milestone.due_date


def remove_task(project: Project, task: Task) -> None:
    """Supprime un élément, ses enfants et tous les liens qui les touchent.

    Les liens sont retirés explicitement : on ne compte pas sur la cascade de la base.
    """
    gone = {task.id}
    grew = True
    while grew:
        grew = False
        for t in project.tasks:
            if t.parent_id in gone and t.id not in gone:
                gone.add(t.id)
                grew = True
    for dep in [d for d in project.dependencies if gone & {d.predecessor_id, d.successor_id}]:
        project.dependencies.remove(dep)
    for item in [t for t in project.tasks if t.id in gone]:
        project.tasks.remove(item)


# --- Saisie par fenêtre (0.4.1, plan § 4, lot 2) ---


def successors_of(start: set, links) -> set:
    """`start` et tout ce qui en dépend, de proche en proche, d'après les liens (lignes ou objets
    qui portent `predecessor_id` et `successor_id`)."""
    after: dict = {}
    for d in links:
        after.setdefault(d.predecessor_id, []).append(d.successor_id)
    out, stack = set(start), list(start)
    while stack:
        for nxt in after.get(stack.pop(), ()):
            if nxt not in out:
                out.add(nxt)
                stack.append(nxt)
    return out


def window_of(moved: set, touched: set, rows, links) -> set:
    """Tâches à lire pour enregistrer une saisie sans charger tout le planning.

    `moved` : éléments dont les dates changent ; `touched` : tous les éléments modifiés. On lit
    les éléments modifiés, tout ce qui suit un élément déplacé (ses successeurs, de proche en
    proche), les prédécesseurs directs de ceux-ci (leurs dates bornent le recalcul), puis leurs
    phases avec tous les éléments de ces phases (une phase couvre ses éléments). Le reste du
    planning ne bouge pas : `propagate` ne déplace que des successeurs, et un planning enregistré
    respecte déjà ses liens. `rows` : (id, parent_id) de chaque élément.
    """
    affected = successors_of(moved, links) | touched
    need = set(affected)
    for d in links:
        if d.successor_id in affected:
            need.add(d.predecessor_id)
    parent = {r.id: r.parent_id for r in rows}
    phases = {parent.get(i) for i in need} - {None}
    need |= phases
    need |= {r.id for r in rows if r.parent_id in phases}
    return need


def sync_project_from(project: Project, loaded: list[Task], rows) -> None:
    """`sync_project` quand seule une partie des éléments est lue : les autres comptent par leurs
    lignes (`rows` : id, parent_id, kind, start_date, end_date, progress), inchangées."""
    if getattr(project.method, "value", project.method) == "scrum":
        return
    here = {t.id for t in loaded}
    items = [t for t in loaded if t.kind != TaskKind.phase] + [
        r for r in rows if r.id not in here and r.kind != TaskKind.phase
    ]
    tasks = [t for t in items if t.kind == TaskKind.task]
    if not tasks:
        return
    project.start_date = min(t.start_date for t in items)
    project.end_date = max(t.end_date for t in items)
    durations = [((t.end_date - t.start_date).days + 1, t.progress or 0) for t in tasks]
    total = sum(d for d, _ in durations)
    if total:
        project.progress = round(sum(d * p for d, p in durations) / total)
