"""Cadence d'un programme à l'échelle (0.6.6, § 12.32 et 12.34) : calcul pur, sans base.

Un incrément commence à une date et se découpe en `count` itérations de `weeks` semaines ; une
itération « innovation et planification » (`ip`) peut le clore, de la même durée. Les incréments
suivants s'enchaînent sans trou.

Un sprint est « aligné » quand ses bornes tombent sur celles d'une itération, à un week-end
près. Cet état se calcule à la lecture et n'est jamais écrit. Le recalage ne propose que des
sprints `planned`, pas encore commencés et de type `sprint` : un sprint actif, clos ou commencé,
un inter-sprint ou un amorçage ne bougent jamais.
"""

from __future__ import annotations

from dataclasses import dataclass
from datetime import date, timedelta

#: Écart toléré entre une borne de sprint et celle d'une itération (un sprint qui finit le
#: vendredi d'une itération qui finit le dimanche reste aligné)
SLACK_DAYS = 2


@dataclass(frozen=True)
class Iteration:
    number: int  # 1 à count ; l'itération « innovation et planification » porte count + 1
    start: date
    end: date
    ip: bool = False


def iteration_days(weeks: int) -> int:
    return 7 * weeks


def increment_end(start: date, count: int, weeks: int, ip: bool) -> date:
    """Dernier jour d'un incrément."""
    return start + timedelta(days=iteration_days(weeks) * (count + (1 if ip else 0)) - 1)


def iterations(start: date, count: int, weeks: int, ip: bool) -> list[Iteration]:
    """Les itérations d'un incrément qui commence le `start`, dans l'ordre."""
    span = iteration_days(weeks)
    out = [
        Iteration(
            n + 1, start + timedelta(days=span * n), start + timedelta(days=span * (n + 1) - 1)
        )
        for n in range(count)
    ]
    if ip:
        a = start + timedelta(days=span * count)
        out.append(Iteration(count + 1, a, a + timedelta(days=span - 1), ip=True))
    return out


def next_start(previous_end: date) -> date:
    """Début de l'incrément qui suit celui qui finit le `previous_end`."""
    return previous_end + timedelta(days=1)


def increment_name(start: date, rank_in_year: int) -> str:
    """Nom par défaut : l'année de début et le rang dans l'année (« 2027-1 »)."""
    return f"{start.year}-{rank_in_year}"


def current(its: list[Iteration], today: date) -> Iteration | None:
    return next((i for i in its if i.start <= today <= i.end), None)


def _close(a: date, b: date) -> bool:
    return abs((a - b).days) <= SLACK_DAYS


def match(start: date, end: date, its: list[Iteration]) -> Iteration | None:
    """L'itération dont le sprint épouse les bornes, à `SLACK_DAYS` près."""
    return next((i for i in its if _close(start, i.start) and _close(end, i.end)), None)


def overlap(start: date, end: date, it: Iteration) -> int:
    return max(0, (min(end, it.end) - max(start, it.start)).days + 1)


def placed(start: date, end: date, its: list[Iteration]) -> Iteration | None:
    """L'itération où le sprint passe le plus de jours (aucune s'il tombe hors de l'incrément)."""
    best = max(its, key=lambda i: overlap(start, end, i), default=None)
    return best if best is not None and overlap(start, end, best) > 0 else None


def aligned(start: date, end: date, its: list[Iteration]) -> bool:
    """Un sprint est aligné s'il épouse une itération hors « innovation et planification »."""
    it = match(start, end, its)
    return it is not None and not it.ip


@dataclass(frozen=True)
class SprintSpan:
    """Ce que le recalage lit d'un sprint."""

    id: object
    kind: str  # sprint, lull, kickoff
    status: str  # planned, active, closed
    start: date
    end: date


def movable(s: SprintSpan, today: date) -> bool:
    """Seul un sprint prévu, pas encore commencé, peut être proposé au recalage."""
    return s.kind == "sprint" and s.status == "planned" and s.start > today


def proposals(
    sprints: list[SprintSpan], its: list[Iteration], today: date
) -> list[tuple[object, Iteration]]:
    """Recalage proposé : chaque sprint déplaçable et non aligné va à l'itération libre, à venir,
    où il passe le plus de jours (sinon la plus proche après son début). Une itération déjà
    tenue par un autre sprint de l'équipe n'est pas proposée."""
    work = [i for i in its if not i.ip and i.start > today]

    def fixed(s: SprintSpan) -> bool:
        return not movable(s, today) or aligned(s.start, s.end, its)

    taken: set[int] = set()
    # Une itération qui touche un sprint qui ne bouge pas (actif, clos, temps calme…) n'est pas
    # libre : le recalage ne fait jamais se chevaucher deux sprints de l'équipe
    for s in sprints:
        if fixed(s):
            taken |= {i.number for i in work if overlap(s.start, s.end, i) > 0}
    for s in sprints:
        if (
            s.kind == "sprint"
            and fixed(s)
            and (m := match(s.start, s.end, its) or placed(s.start, s.end, its))
        ):
            taken.add(m.number)
    out: list[tuple[object, Iteration]] = []
    for s in sorted(sprints, key=lambda x: x.start):
        if fixed(s):
            continue
        free = [i for i in work if i.number not in taken]
        if not free:
            break
        best = max(free, key=lambda i: (overlap(s.start, s.end, i), -abs((i.start - s.start).days)))
        taken.add(best.number)
        out.append((s.id, best))
    return out
