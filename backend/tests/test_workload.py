"""Plan de charge par personne (0.1.9) : calcul pur."""

from datetime import date, timedelta

from sqlalchemy import select

from app.models import Project, Sprint, SprintStatus, Story, User, WorkItem
from app.resources.workload import Away, Work, capacity_months, load_months, month_items, remaining


def test_remaining_uses_effort_or_business_days():
    assert remaining(Work(date(2026, 11, 2), date(2026, 11, 6), 50, 4.0)) == 2.0
    # Sans effort : un tiers du temps sur les 5 jours ouvrés
    assert abs(remaining(Work(date(2026, 11, 2), date(2026, 11, 6), 0, None)) - 5 / 3) < 1e-9


def test_load_spread_from_today_and_late_work_weighs_now():
    today = date(2026, 11, 30)  # lundi
    base = date(2026, 11, 1)
    # 10 j/h du 23 novembre au 4 décembre : il reste 1 jour en novembre, 4 en décembre
    load = load_months([Work(date(2026, 11, 23), date(2026, 12, 4), 0, 10.0)], base, today, 3)
    assert load == [2.0, 8.0, 0.0]
    late = load_months([Work(date(2026, 10, 1), date(2026, 10, 9), 50, 6.0)], base, today, 3)
    # En retard : le reste (3 j) s'étale sur les 10 jours ouvrés qui viennent, 1 en novembre
    assert late == [0.3, 2.7, 0.0]


def test_capacity_part_time_absence_and_reserve():
    base = date(2026, 12, 1)
    full = capacity_months([], base, base, 1, 100, 0)
    assert full == [22.0]  # jours ouvrés de décembre 2026, Noël retiré (E7)
    away = [
        Away(date(2026, 12, 7), date(2026, 12, 11)),
        Away(date(2026, 12, 14), date(2026, 12, 14), True),
    ]
    assert capacity_months(away, base, base, 1, 80, 25) == [round((22 - 5.5) * 0.8 * 0.75, 1)]
    # Le mois en cours ne compte que les jours qui restent
    assert capacity_months([], base, date(2026, 12, 28), 1, 100, 0) == [4.0]


def test_work_without_effort_takes_a_third_of_each_day_left():
    today = date(2026, 11, 30)
    base = date(2026, 11, 1)
    # Commencée, à 0 % et sans effort : pas de rattrapage, un tiers des 5 jours qui restent
    load = load_months([Work(date(2026, 11, 2), date(2026, 12, 4), 0, None)], base, today, 2)
    assert load == [0.3, 1.3]


def test_sprint_tasks_count_in_personal_load(as_user):
    """Audit Scrum du 12 novembre : une développeuse sans tâche de planning, mais avec des tâches
    de sprint, n'a plus un plan de charge vide."""
    lea = as_user("Léa Fabre")
    load = lea.get("/api/me/load").json()
    assert load["tasks"] > 0
    assert any(m["load"] > 0 for m in load["months"])


def test_month_detail_lists_what_weighs_on_it():
    """E10 : le détail d'un mois donne les travaux qui le composent, le plus lourd d'abord, et
    leur somme fait la charge du mois."""
    today = date(2026, 11, 30)
    base = date(2026, 11, 1)
    works = [
        Work(date(2026, 11, 23), date(2026, 12, 4), 0, 10.0, "Câblage · Écoles"),
        Work(date(2026, 12, 1), date(2026, 12, 31), 0, 3.0, "Recette · Portail"),
    ]
    items = month_items(works, base, today, 3)
    assert items[0] == [("Câblage · Écoles", 2.0)]
    assert [label for label, _ in items[1]] == ["Câblage · Écoles", "Recette · Portail"]
    assert round(sum(d for _, d in items[1]), 1) == load_months(works, base, today, 3)[1]
    assert items[2] == []


def test_my_load_months_carry_their_detail(as_user):
    lea = as_user("Léa Fabre")
    months = lea.get("/api/me/load").json()["months"]
    busy = next(m for m in months if m["load"] > 0)
    assert busy["items"] and all(" · " in i["label"] for i in busy["items"])


def test_sophie_garnier_has_a_load_of_her_own(as_user):
    """Retour du 12 novembre : « Mon plan de charge » de la personne de démonstration était vide."""
    sophie = as_user("Sophie Garnier")
    months = sophie.get("/api/me/load").json()["months"]
    assert any(m["load"] > 0 for m in months)


def _days(months, title):
    """Jours d'un travail sur les six mois, d'après le détail de chaque mois."""
    return round(
        sum(i["days"] for m in months for i in m["items"] if i["label"].startswith(title)), 1
    )


def test_split_and_unowned_stories_count_once(db, as_user):
    """N19 : une story découpée pèse chez son porteur pour la part que ses tâches ne confient à
    personne, sans double compte ; une story sans porteur, du sprint en cours ou d'un sprint
    prévu, va dans « À répartir dans l'équipe » de son responsable."""
    with db() as s:
        portal = s.scalar(select(Project).where(Project.name == "Portail citoyen"))
        t = portal.tenant_id
        active = Sprint.status == SprintStatus.active
        sprint = s.scalar(select(Sprint).where(Sprint.project_id == portal.id, active))
        julie = s.scalar(select(User).where(User.name == "Julie Bernard"))
        lea = s.scalar(select(User).where(User.name == "Léa Fabre"))
        later = Sprint(
            tenant_id=t,
            project_id=portal.id,
            name="Sprint 6",
            start_date=sprint.end_date + timedelta(days=21),
            end_date=sprint.end_date + timedelta(days=34),
            status=SprintStatus.planned,
        )
        s.add(later)
        s.flush()

        def story(title, where, **kw):
            return Story(tenant_id=t, project_id=portal.id, sprint_id=where.id, title=title, **kw)

        split = story("N19 découpée", sprint, owner_id=julie.id)
        loose = story("N19 libre", sprint)
        planned = story("N19 prévue", later)
        # Portée par son nom seul (import, jeu de démonstration) : comptée chez la personne
        named = story("N19 nommée", sprint, owner_name=" julie bernard")
        s.add_all([split, loose, planned, named])
        s.flush()
        for title, hours, who in (("N19 tâche de Léa", 7, lea), ("N19 tâche libre", 14, None)):
            s.add(
                WorkItem(
                    tenant_id=t,
                    project_id=portal.id,
                    story_id=split.id,
                    title=title,
                    estimate_hours=hours,
                    assignee_id=who.id if who else None,
                    assignee_name=who.name if who else None,
                )
            )
        s.commit()
    mine = as_user("Julie Bernard").get("/api/me/load").json()["months"]
    # Julie : la seule tâche sans personne (14 h = 2 j/h), pas celle de Léa
    assert _days(mine, "N19 découpée") == 2.0
    assert _days(mine, "N19 tâche") == 0
    assert _days(mine, "N19 nommée") > 0
    assert _days(mine, "N19 libre") == 0
    lea_months = as_user("Léa Fabre").get("/api/me/load").json()["months"]
    assert _days(lea_months, "N19 tâche de Léa") == 1.0
    assert _days(lea_months, "N19 découpée") == 0
    julie = as_user("Julie Bernard")
    apps = next(x for x in julie.get("/api/teams").json() if x["name"] == "Applications")
    team = julie.get(f"/api/teams/{apps['id']}").json()
    assert team["is_lead"]
    pool = team["pool_stories"]
    assert _days(pool, "N19 libre") > 0 and _days(pool, "N19 prévue") > 0
    assert _days(pool, "N19 découpée") == 0 and _days(pool, "N19 nommée") == 0
