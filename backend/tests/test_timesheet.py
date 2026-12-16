"""Temps passés (lot U) : demi-journées, reste à faire, saisie obligatoire, valorisation."""

from datetime import date, timedelta

from test_rights import named

from app.core.auth import org_today


def m365_task(c, name):
    m365 = named(c, "Messagerie et agendas")["id"]
    plan = c.get(f"/api/projects/{m365}/plan").json()
    return m365, next(t for t in plan["tasks"] if t["name"] == name)


def last_weekday(n=0):
    # Jour de l'organisation (Europe/Paris), comme le serveur et le jeu de démonstration : la CI
    # tourne en UTC, et entre minuit et 1 h les deux jours diffèrent (constaté le 4 novembre)
    # Un férié aussi est sauté : il se saisit avec un type depuis la 1.1.8
    from app.core.holidays import WorkCalendar

    d = org_today() - timedelta(days=1 + n)
    while not WorkCalendar().is_working(d):
        d -= timedelta(days=1)
    return d


def test_half_days_and_the_two_halves_of_a_day(as_user):
    thomas = as_user("Thomas Roux")
    _, task = m365_task(thomas, "Retour d'expérience")
    day = last_weekday().isoformat()
    out = thomas.put("/api/time", json={"task_id": task["id"], "day": day, "half_days": 1})
    assert out.status_code == 200, out.text
    assert out.json()["my_days"] == 0.5 and out.json()["can_log"]
    # Une journée a deux demi-journées : pas trois
    _, other = m365_task(thomas, "Choix de la solution")
    too_much = thomas.put("/api/time", json={"task_id": other["id"], "day": day, "half_days": 2})
    assert too_much.status_code == 422
    # Corriger, puis effacer avec 0
    assert (
        thomas.put("/api/time", json={"task_id": task["id"], "day": day, "half_days": 2}).json()[
            "my_days"
        ]
        == 1
    )
    assert (
        thomas.put("/api/time", json={"task_id": task["id"], "day": day, "half_days": 0}).json()[
            "my_days"
        ]
        == 0
    )
    # Pas dans le futur
    tomorrow = (org_today() + timedelta(days=1)).isoformat()
    assert (
        thomas.put("/api/time", json={"task_id": task["id"], "day": tomorrow, "half_days": 1})
    ).status_code == 422


def test_remaining_work_updates_progress(as_user):
    thomas = as_user("Thomas Roux")
    _, task = m365_task(thomas, "Retour d'expérience")
    body = {"task_id": task["id"], "day": last_weekday().isoformat(), "half_days": 2}
    out = thomas.put("/api/time", json={**body, "remaining_half_days": 6}).json()
    assert out["progress"] == 25  # 2 passées / (2 + 6)
    # Plus de reste à faire ne fait pas reculer un avancement déjà déclaré
    again = thomas.put("/api/time", json={**body, "remaining_half_days": 40}).json()
    assert again["progress"] == 25


def test_reader_cannot_log_and_vendor_only_on_its_tasks(as_user, client):
    _, internal = m365_task(client, "Retour d'expérience")
    _, theirs = m365_task(client, "Généralisation")
    day = last_weekday().isoformat()
    nadia = as_user("Nadia Haddad")
    refused = nadia.put("/api/time", json={"task_id": internal["id"], "day": day, "half_days": 1})
    assert refused.status_code == 403
    karim = as_user("Karim Benali")
    assert (
        karim.put("/api/time", json={"task_id": internal["id"], "day": day, "half_days": 1})
    ).status_code == 404
    ok = karim.put("/api/time", json={"task_id": theirs["id"], "day": day, "half_days": 2})
    assert ok.status_code == 200, ok.text


def test_week_flags_missing_days_when_the_project_requires_it(as_user):
    julie = as_user("Julie Bernard")
    m365, task = m365_task(julie, "Retour d'expérience")
    assert julie.patch(f"/api/projects/{m365}", json={"time_required": True}).status_code == 200
    thomas = as_user("Thomas Roux")
    week = thomas.get("/api/me/time").json()
    assert any(r["required"] for r in week["rows"])
    # Le « jour » de l'organisation (Europe/Paris), pas celui de la machine : entre minuit et 1 h,
    # heure de Paris, la CI en UTC est encore la veille (constaté le 4 novembre)
    past = [d for d in week["days"] if d < org_today().isoformat()]
    assert set(week["missing"]) == set(past)


def test_cost_at_the_rate_in_force_that_day(as_user, client):
    m365, task = m365_task(client, "Retour d'expérience")
    teams = {t["name"]: t["id"] for t in client.get("/api/admin/rates").json()["teams"]}
    infra = teams["Infrastructure"]
    old, new = last_weekday(7), last_weekday()
    # Taux : 400 € jusqu'à hier, 500 € à partir d'hier (après celui de la démo, au 1er janvier N-1)
    since = f"{date.today().year - 1}-06-01"
    assert (
        client.post(
            "/api/admin/rates", json={"team_id": infra, "amount": 400, "valid_from": since}
        ).status_code
        == 201
    )
    client.post(
        "/api/admin/rates", json={"team_id": infra, "amount": 500, "valid_from": new.isoformat()}
    )
    thomas = as_user("Thomas Roux")
    for d in (old, new):
        assert (
            thomas.put(
                "/api/time", json={"task_id": task["id"], "day": d.isoformat(), "half_days": 2}
            )
        ).status_code == 200
    sophie = as_user("Sophie Garnier")
    summary = sophie.get(f"/api/projects/{m365}/time").json()
    assert summary["spent_days"] == 2 and summary["cost"] == 900  # 400 + 500
    # Qui ne voit pas les montants ne voit pas le coût
    reader = as_user("Thomas Roux").get(f"/api/projects/{m365}/time").json()
    assert reader["cost"] is None and reader["spent_days"] == 2


def test_a_full_day_can_still_be_erased(as_user):
    """Retour du 30 octobre : ½ sur deux tâches, la journée est pleine ; effacer doit rester
    possible (l'écran passe de ½ à vide au lieu de tenter 1 j)."""
    thomas = as_user("Thomas Roux")
    _, a = m365_task(thomas, "Retour d'expérience")
    _, b = m365_task(thomas, "Choix de la solution")
    day = last_weekday(1).isoformat()
    for t in (a, b):
        put = thomas.put("/api/time", json={"task_id": t["id"], "day": day, "half_days": 1})
        assert put.status_code == 200, put.text
    full = thomas.put("/api/time", json={"task_id": a["id"], "day": day, "half_days": 2})
    assert full.status_code == 422
    erased = thomas.put("/api/time", json={"task_id": a["id"], "day": day, "half_days": 0})
    assert erased.status_code == 200 and erased.json()["my_days"] == 0
