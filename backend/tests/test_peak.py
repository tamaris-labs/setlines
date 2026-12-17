"""Moteur Arbitrage (section 5) : les règles, cas par cas."""

from app.arbitrage.peak import Item, overflow, run

CAP = {"infra": [10.0] * 12}


def item(id, start, months, *, started=False, **kw):
    """Projet de `len(months)` mois à partir de `start`, profil sur l'équipe infra."""
    anchor = 0 if started else start
    return Item(
        id=id,
        anchor=anchor,
        start=start,
        end=start + len(months) - 1,
        profile={"infra": list(months)},
        started=started,
        **kw,
    )


def test_not_started_project_waits_for_room():
    a = item("a", 0, [8, 8, 8])
    b = item("b", 1, [5, 5])  # ne tient pas tant que a occupe 8 sur 10
    r = run([a, b], CAP, horizon=12)
    assert (r.placements["a"].start, r.placements["a"].end) == (0, 2)
    assert (r.placements["b"].start, r.placements["b"].end) == (3, 4)  # décalé de 2 mois


def test_rank_decides_who_waits():
    a = item("a", 0, [8, 8, 8])
    b = item("b", 1, [5, 5])
    r = run([b, a], CAP, horizon=12)  # b passe devant
    assert r.placements["b"].start == 1
    assert r.placements["a"].start == 3  # a ne tient qu'après b


def test_started_project_stretches_instead_of_stopping():
    a = item("a", 0, [6, 6, 6])
    b = item("b", -2, [8, 8], started=True)  # en cours : reste 16 j/h sur 2 mois
    r = run([a, b], CAP, horizon=12)
    # 4 j/h libres par mois pendant a, puis 8 : 4 + 4 + 4 + 4 = 16 → fin au mois 3
    assert r.placements["b"].start == -2
    assert r.placements["b"].end == 3
    assert r.load["infra"][:4] == [10, 10, 10, 4]


def test_protected_project_keeps_its_dates_and_records_conflicts():
    a = item("a", 0, [8, 8])
    p = item("p", 0, [6, 6], protected=True)  # placé d'abord, même s'il est classé après
    r = run([a, p], CAP, horizon=12)
    assert r.placements["p"].state == "protected" and r.placements["p"].start == 0
    assert r.placements["a"].start == 2  # a attend
    assert r.conflicts == []
    q = item("q", 0, [7, 7], protected=True)
    r = run([p, q], CAP, horizon=12)
    assert {(c.month, round(c.overflow)) for c in r.conflicts} == {(0, 3), (1, 3)}
    assert set(r.conflicts[0].projects) == {"p", "q"}


def test_suspended_stopped_and_slowed():
    a = item("a", 0, [8, 8])
    stopped = run([item("s", 0, [9]), a], CAP, horizon=12)
    assert stopped.placements["a"].start == 1  # mois 0 occupé par s
    freed = run([item("s", 0, [9], status="stopped"), a], CAP, horizon=12)
    assert freed.placements["s"].state == "stopped" and freed.placements["a"].start == 0
    paused = run([item("s", 0, [4, 4], status="suspended", resume=5)], CAP, horizon=12)
    assert (paused.placements["s"].start, paused.placements["s"].end) == (5, 6)
    forever = run([item("s", 0, [4], status="suspended")], CAP, horizon=12)
    assert forever.placements["s"].state == "suspended"
    slowed = run([item("s", 0, [8, 8], slow=0.5)], CAP, horizon=12)
    assert slowed.placements["s"].end == 3  # 4 j/h par mois : deux fois plus long


def test_unplannable_within_horizon():
    big = item("big", 0, [11])  # plus que la capacité d'un mois
    r = run([big], CAP, horizon=12)
    assert r.placements["big"].state == "unplannable"


def test_unplannable_keeps_what_it_consumed_and_says_what_overflows():
    """Arbitrage A2 : démarré, il occupe l'équipe jusqu'au bout de l'horizon ; le reste déborde."""
    long = item("long", 0, [10] * 10, started=True, slow=0.5)  # 100 j/h, 5 par mois
    r = run([long], CAP, horizon=12)
    placement = r.placements["long"]
    assert placement.state == "unplannable"
    until, beyond = overflow(long, placement)
    assert until == 11 and beyond == 40  # 12 mois à 5 j/h placés, 40 j/h hors horizon
    assert r.load["infra"][11] == 5  # la capacité reste réellement prise


def test_project_without_declared_load_keeps_its_dates():
    empty = Item("e", anchor=2, start=2, end=6, profile={})
    r = run([item("a", 0, [10] * 12), empty], CAP, horizon=12)
    assert (r.placements["e"].start, r.placements["e"].end) == (2, 6)


def test_vendor_or_unknown_team_does_not_consume_internal_capacity():
    outside = Item("o", anchor=0, start=0, end=1, profile={"prestataire": [50, 50]})
    r = run([outside, item("a", 0, [10])], CAP, horizon=12)
    assert r.placements["a"].start == 0


def test_a_project_waits_for_the_one_it_depends_on():
    """Fin → début : B attend la fin de A, même placé avant lui dans le rang."""
    a = item("a", 0, [2, 2, 2])
    b = item("b", 1, [2, 2], after=["a"])
    r = run([b, a], CAP, horizon=12)
    assert (r.placements["a"].start, r.placements["a"].end) == (0, 2)
    assert (r.placements["b"].start, r.placements["b"].end) == (3, 4)
    assert r.broken == []


def test_a_shifted_predecessor_shifts_its_successor():
    big = item("big", 0, [10, 10])
    a = item("a", 0, [5])  # décalé au mois 2 par big
    b = item("b", 1, [1], after=["a"])
    r = run([big, a, b], CAP, horizon=12)
    assert r.placements["a"].start == 2 and r.placements["b"].start == 3


def test_blocked_stopped_and_cycles():
    # Prédécesseur suspendu sans reprise : le successeur ne peut pas démarrer
    a = item("a", 0, [1], status="suspended")
    b = item("b", 1, [1], after=["a"])
    r = run([a, b], CAP, horizon=12)
    assert r.placements["b"].state == "unplannable" and ("b", "a", "blocked") in r.broken
    # Prédécesseur arrêté : la dépendance tombe
    r = run([item("a", 0, [1], status="stopped"), b], CAP, horizon=12)
    assert r.placements["b"].start == 1 and r.broken == []
    # Boucle : rompue au premier du rang, signalée
    x, y = item("x", 0, [1], after=["y"]), item("y", 0, [1], after=["x"])
    r = run([x, y], CAP, horizon=12)
    assert r.placements["x"].start == 0 and r.placements["y"].start == 1
    assert ("x", "y", "cycle") in r.broken


def test_a_started_project_is_not_moved_but_the_overlap_is_reported():
    a = item("a", 0, [2, 2, 2])
    b = item("b", 0, [2, 2], started=True, after=["a"])
    r = run([a, b], CAP, horizon=12)
    assert r.placements["b"].start == 0 and ("b", "a", "overlap") in r.broken


# --- Ordre des dépendances (1.2.0, étude moteur-arbitrage-dependances, B02 et B21) ---


def _old_order(items):
    """L'ancien tri (jusqu'à la 1.1.9), gardé comme référence de l'ordre métier sans boucle."""
    known = {i.id for i in items}
    waiting, done, out = list(items), set(), []
    while waiting:
        ready = next(i for i in waiting if all(p in done or p not in known for p in i.after))
        waiting.remove(ready)
        done.add(ready.id)
        out.append(ready.id)
    return out


def test_dependency_order_unchanged_without_loops():
    """Sans boucle, la file par rang rend exactement l'ordre de l'ancien tri."""
    import random

    from app.arbitrage.peak import _by_dependencies

    rng = random.Random(12)
    for _ in range(500):
        n = rng.randint(2, 40)
        topo = list(range(n))
        rng.shuffle(topo)  # ordre caché qui garantit l'absence de boucle
        pos = {v: k for k, v in enumerate(topo)}
        after = {v: [] for v in range(n)}
        for _ in range(rng.randint(0, 2 * n)):
            a, b = rng.sample(range(n), 2)
            if pos[a] > pos[b]:
                after[a].append(f"p{b}")
            elif pos[b] > pos[a]:
                after[b].append(f"p{a}")
        ranked = list(range(n))
        rng.shuffle(ranked)
        items = [item(f"p{v}", 0, [1], after=after[v] + ["inconnu"]) for v in ranked]
        broken = []
        assert [i.id for i in _by_dependencies(items, broken)] == _old_order(items)
        assert broken == []


def test_loop_broken_inside_the_loop_only():
    """B02 : rang C, A, B ; A attend B, B attend A, C attend A. C n'est pas dans la boucle : il
    attend la fin de A, et son lien vers A n'est pas signalé en boucle."""
    from app.arbitrage.peak import _by_dependencies

    c = item("c", 0, [1], after=["a"])
    a = item("a", 0, [1], after=["b"])
    b = item("b", 0, [1], after=["a"])
    broken = []
    assert [i.id for i in _by_dependencies([c, a, b], broken)] == ["a", "c", "b"]
    assert broken == [("a", "b", "cycle")]


def test_self_loop_and_two_head_loops():
    from app.arbitrage.peak import _by_dependencies

    s = item("s", 0, [1], after=["s"])
    broken = []
    assert [i.id for i in _by_dependencies([s], broken)] == ["s"]
    assert broken == [("s", "s", "cycle")]
    # Deux boucles de tête : la première du rang est rompue d'abord
    items = [
        item("d", 0, [1], after=["c"]),
        item("a", 0, [1], after=["b"]),
        item("b", 0, [1], after=["a"]),
        item("c", 0, [1], after=["d"]),
    ]
    broken = []
    assert [i.id for i in _by_dependencies(items, broken)] == ["d", "c", "a", "b"]
    assert broken == [("d", "c", "cycle"), ("a", "b", "cycle")]


def test_dependency_order_is_fast_on_reversed_rank():
    """B21 : 2 000 feuilles en chaîne, rang inversé, sous 50 ms (777 ms avec l'ancien tri)."""
    import time

    from app.arbitrage.peak import _by_dependencies

    items = [item(f"p{k}", 0, [1], after=[f"p{k - 1}"] if k else []) for k in range(2000)]
    items.reverse()
    best = min(_timed(_by_dependencies, items, time) for _ in range(3))
    assert best < 0.05


def _timed(fn, items, time):
    t = time.perf_counter()
    order = fn(items, [])
    assert [i.id for i in order][:2] == ["p0", "p1"]
    return time.perf_counter() - t
