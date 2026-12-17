"""Arbitrage : le moteur (cahier des charges, section 5). Module pur, sans base de données.

Les projets sont placés mois par mois sur la capacité restante des équipes :

1. passe protégée : un projet portant un jalon contractuel ou réglementaire garde ses dates ;
   s'il dépasse la capacité, le conflit est enregistré sans le déplacer ;
2. passe par rang, dans l'ordre du portefeuille :
   - non démarré → décalage : premier mois où tout son profil tient dans la capacité restante ;
   - en cours ou ralenti → remplissage : chaque mois, min(profil nominal, capacité restante) ;
     le projet s'étire au lieu de s'arrêter ;
   - suspendu → rien jusqu'à la reprise, puis remplissage ; arrêté → retiré ;
   - aucun placement possible dans l'horizon → « non planifiable ».
3. dépendances entre projets (fin → début) : un projet non démarré attend la fin de ceux dont il
   dépend, qu'il soit ralenti, sans charge ou suspendu avec reprise ; il est placé après eux même
   s'il les précède dans le rang. Un projet en cours ou à dates protégées ne bouge pas : une
   dépendance non tenue est signalée, comme un prédécesseur sans fin connue (« indéterminée »).

Les mois sont des index : 0 est le mois en cours, -1 le précédent. Le profil d'un projet est
exprimé en mois depuis son ancre : son mois de début s'il n'a pas démarré, le mois en cours
sinon (seul le reste à faire compte).
"""

from __future__ import annotations

import heapq
from dataclasses import dataclass, field

from app.core.graphs import components

HORIZON = 36
EPSILON = 1e-6


@dataclass
class Item:
    id: str
    anchor: int  # mois d'ancrage du profil
    start: int  # mois de début prévu
    end: int  # mois de fin prévue
    profile: dict[str, list[float]] = field(default_factory=dict)  # équipe → j/h par mois
    started: bool = False
    protected: bool = False
    status: str = "active"  # active, suspended, stopped, done
    resume: int | None = None  # mois de reprise d'un projet suspendu
    slow: float = 1.0  # 0,5 : ralenti de moitié
    after: list[str] = field(default_factory=list)  # projets à terminer avant celui-ci


@dataclass
class Placement:
    id: str
    state: str  # planned, protected, suspended, stopped, done, unplannable
    start: int | None
    end: int | None
    consumed: dict[str, dict[int, float]] = field(default_factory=dict)


@dataclass
class Conflict:
    team: str
    month: int
    overflow: float  # j/h au-delà de la capacité
    projects: list[str]


@dataclass
class Result:
    placements: dict[str, Placement]
    load: dict[str, list[float]]  # équipe → j/h consommés par mois
    capacity: dict[str, list[float]]
    conflicts: list[Conflict]
    #: Dépendances non tenues : (projet, projet dont il dépend, motif)
    broken: list[tuple[str, str, str]] = field(default_factory=list)


def overflow(item: Item, placement: Placement) -> tuple[int | None, float]:
    """Projet non planifiable : dernier mois où il consomme, et j/h restant hors horizon.

    Arbitrage du 29 octobre (A2) : la capacité prise dans l'horizon reste prise (l'équipe y
    travaille) ; l'écran dit jusqu'où le projet est placé et ce qui déborde.
    """
    used = [m for cells in placement.consumed.values() for m in cells]
    need = sum(sum(v) for v in item.profile.values())
    got = sum(sum(cells.values()) for cells in placement.consumed.values())
    return max(used, default=None), max(need - got, 0.0)


def _length(profile: dict[str, list[float]]) -> int:
    return max((len(v) for v in profile.values()), default=0)


def _consume(placement: Placement, remaining, team: str, month: int, amount: float) -> None:
    if amount <= EPSILON:
        return
    remaining[team][month] -= amount
    cell = placement.consumed.setdefault(team, {})
    cell[month] = cell.get(month, 0.0) + amount


def _fits(item: Item, remaining, start: int, horizon: int) -> bool:
    for team, months in item.profile.items():
        if team not in remaining:
            continue
        for k, need in enumerate(months):
            month = start + k
            if need <= EPSILON:
                continue
            if month >= horizon or remaining[team][month] + EPSILON < need:
                return False
    return True


def _fill(item: Item, remaining, placement: Placement, first: int, horizon: int) -> bool:
    """Remplissage à partir du mois `first` ; vrai si tout le reste à faire est placé."""
    peak = {t: max(v, default=0.0) * item.slow for t, v in item.profile.items()}
    pending = dict.fromkeys(item.profile, 0.0)
    length = _length(item.profile)
    last_used = None
    for month in range(max(first, 0), horizon):
        k = month - first
        for team, months in item.profile.items():
            if k < len(months):
                pending[team] += months[k]
            if team not in remaining or pending[team] <= EPSILON:
                continue
            take = min(pending[team], peak[team], max(remaining[team][month], 0.0))
            _consume(placement, remaining, team, month, take)
            pending[team] -= take
            if take > EPSILON:
                last_used = month
        if k >= length - 1 and all(v <= EPSILON for v in pending.values()):
            placement.end = max(last_used if last_used is not None else first, first + length - 1)
            return True
    return False


def run(items: list[Item], capacity: dict[str, list[float]], horizon: int = HORIZON) -> Result:
    """Place les projets, dans l'ordre donné (le rang), sur la capacité des équipes."""
    remaining = {t: list(v[:horizon]) + [0.0] * (horizon - len(v)) for t, v in capacity.items()}
    placements: dict[str, Placement] = {}

    # 1. Passe protégée : dates tenues, conflits enregistrés
    users: dict[tuple[str, int], list[str]] = {}
    for item in items:
        if not (item.protected and item.status == "active"):
            continue
        placement = Placement(item.id, "protected", item.start, item.end)
        for team, months in item.profile.items():
            if team not in remaining:
                continue
            for k, need in enumerate(months):
                month = item.anchor + k
                if 0 <= month < horizon and need > EPSILON:
                    _consume(placement, remaining, team, month, need)
                    users.setdefault((team, month), []).append(item.id)
        placements[item.id] = placement

    # 2. Passe par rang, chaque projet après ceux dont il dépend
    broken: list[tuple[str, str, str]] = []
    for item in _by_dependencies(items, broken):
        if item.id in placements:
            continue
        if item.status == "done":
            placements[item.id] = Placement(item.id, "done", item.start, item.end)
            continue
        if item.status == "stopped":
            placements[item.id] = Placement(item.id, "stopped", None, None)
            continue
        if item.status == "suspended" and item.resume is None:
            placements[item.id] = Placement(item.id, "suspended", None, None)
            continue
        # Non démarré : il attend la fin de ceux dont il dépend, quel que soit son chemin (B01)
        earliest = 0 if item.started else _earliest(item, placements, broken)
        if earliest is None:
            placements[item.id] = Placement(item.id, "unplannable", None, None)
            continue
        if not any(v > EPSILON for months in item.profile.values() for v in months):
            # Sans charge déclarée, rien ne le retient que ses prédécesseurs : ses dates sont
            # gardées, ou décalées jusqu'à la reprise s'il est suspendu, ou après eux
            delta = max((item.resume or 0) - item.anchor, 0) if item.status == "suspended" else 0
            if not item.started:
                delta = max(delta, earliest - item.anchor)
            placements[item.id] = Placement(
                item.id, "planned", item.start + delta, item.end + delta
            )
            continue
        if item.status == "suspended" or item.started or item.slow < 1:
            first = max(item.resume if item.status == "suspended" else item.anchor, earliest, 0)
            start = item.start if item.started and item.status != "suspended" else first
            placement = Placement(item.id, "planned", start, None)
            if not _fill(item, remaining, placement, first, horizon):
                placement.state, placement.end = "unplannable", None
            placements[item.id] = placement
            continue
        # Non démarré : décalage jusqu'au premier mois où tout tient, après ses prédécesseurs
        placement = Placement(item.id, "unplannable", None, None)
        for start in range(max(item.anchor, earliest, 0), horizon):
            if _fits(item, remaining, start, horizon):
                for team, months in item.profile.items():
                    if team in remaining:
                        for k, need in enumerate(months):
                            _consume(placement, remaining, team, start + k, need)
                delta = start - item.anchor
                placement.state = "planned"
                placement.start = item.start + delta
                placement.end = item.end + delta
                break
        placements[item.id] = placement

    load = {
        t: [capacity_month - left for capacity_month, left in zip(cap, remaining[t], strict=False)]
        for t, cap in (
            (t, list(v[:horizon]) + [0.0] * (horizon - len(v))) for t, v in capacity.items()
        )
    }
    conflicts = [
        Conflict(team, month, -remaining[team][month], users.get((team, month), []))
        for team in remaining
        for month in range(horizon)
        if remaining[team][month] < -EPSILON
    ]
    # Projets en cours ou protégés : ils gardent leur cours, une dépendance non tenue se signale ;
    # un prédécesseur sans fin connue (suspendu sans reprise, non planifiable) aussi (B03)
    for item in items:
        mine = placements.get(item.id)
        if mine is None or mine.start is None or not item.after:
            continue
        if not (item.started or item.protected):
            continue
        for pred in item.after:
            other = placements.get(pred)
            if other is None or other.state in ("stopped", "done"):
                continue
            if other.end is None:
                if (item.id, pred, "undetermined") not in broken:
                    broken.append((item.id, pred, "undetermined"))
            elif other.end >= mine.start and (item.id, pred, "overlap") not in broken:
                broken.append((item.id, pred, "overlap"))
    return Result(placements, load, {t: list(v) for t, v in capacity.items()}, conflicts, broken)


def _by_dependencies(items: list[Item], broken: list[tuple[str, str, str]]) -> list[Item]:
    """L'ordre du rang, chaque projet repoussé juste après ceux dont il dépend (tri stable).

    Tri de Kahn : les projets prêts attendent dans une file triée par rang, on sort toujours le
    premier. Sans boucle, l'ordre est celui de l'ancienne recherche linéaire, en temps quasi
    linéaire. Une boucle (A après B, B après A) est rompue au premier projet du rang de la boucle
    « de tête », celle qu'aucun projet restant hors d'elle n'alimente ; seuls ses liens internes à
    la boucle sont signalés (étude moteur-arbitrage-dependances, B02 et B21)."""
    rank: dict = {}
    for i, item in enumerate(items):
        rank.setdefault(item.id, i)
    preds: dict[int, set[int]] = {}
    succs: dict[int, list[int]] = {i: [] for i in range(len(items))}
    for i, item in enumerate(items):
        known = {rank[p] for p in item.after if p in rank}
        preds[i] = known
        for p in known:
            succs[p].append(i)
    missing = {i: len(preds[i]) for i in preds}
    ready = [i for i, n in missing.items() if n == 0]
    heapq.heapify(ready)
    placed: set[int] = set()
    out: list[Item] = []

    def place(i: int) -> None:
        placed.add(i)
        out.append(items[i])
        for s in succs[i]:
            missing[s] -= 1
            if missing[s] == 0 and s not in placed:
                heapq.heappush(ready, s)

    while len(placed) < len(items):
        if ready:
            i = heapq.heappop(ready)
            if i not in placed:
                place(i)
            continue
        loop = _head_loop([i for i in range(len(items)) if i not in placed], preds)
        first = min(loop)
        for p in sorted(preds[first]):
            if p in loop and p not in placed:
                broken.append((items[first].id, items[p].id, "cycle"))
        place(first)
    return out


def _head_loop(remaining: list[int], preds: dict[int, set[int]]) -> set[int]:
    """La boucle de tête des projets restants : aucune de ses dépendances restantes ne vient
    d'ailleurs. Parmi plusieurs, celle dont le premier projet est le plus tôt dans le rang."""
    alive = set(remaining)
    comps = components(remaining, {n: {p for p in preds[n] if p in alive} for n in remaining})
    heads = [c for c in comps if all(p in c for n in c for p in preds[n] if p in alive)]
    return min(heads, key=min)


def _earliest(item: Item, placements: dict[str, Placement], broken) -> int | None:
    """Premier mois possible après la fin des prédécesseurs ; None s'il est bloqué."""
    earliest = 0
    for pred in item.after:
        other = placements.get(pred)
        if other is None or other.state in ("stopped", "done"):
            continue  # inconnu, arrêté (la dépendance tombe) ou terminé
        if other.end is None:  # suspendu sans reprise, ou non planifiable
            broken.append((item.id, pred, "blocked"))
            return None
        earliest = max(earliest, other.end + 1)
    return earliest
