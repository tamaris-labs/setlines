"""Audit PC du 30 octobre : entrée de la démonstration (A07, A08) et premiers pas (A05)."""

from datetime import date, timedelta

from sqlalchemy import select
from test_rights import named

from app.arbitrage.arbitrage import add_months, month_start
from app.models import SavedScenario
from demo.seed import (
    RECOMMENDED,
    SCENARIO_A,
    SCENARIO_B,
    demo_email,
    demo_tenant,
    reference_emails,
    seed_demo,
)
from demo.seed_team import NAME as TEAM
from demo.seed_team import seed_team_demo

# --- A07 : seuls les profils de la graine sont proposés ---


def test_visitor_accounts_are_not_offered_as_demo_profiles(as_user, anonymous):
    julie = as_user("Julie Bernard")
    pid = named(julie, "Messagerie et agendas")["id"]
    body = {
        "email": "paul.essai.10301213@hexa-reseaux.fr",
        "name": "Paul Essai 10301213",
        "account_type": "vendor",
        "company_name": "Hexa Réseaux",
        "role": "contributor",
        "expires_on": (date.today() + timedelta(days=30)).isoformat(),
        "task_ids": [],
    }
    assert julie.post(f"/api/projects/{pid}/invite", json=body).status_code == 201
    names = [p["user"]["name"] for p in anonymous.get("/api/auth/personas").json()]
    assert "Paul Essai 10301213" not in names
    # Les personnes de la graine sont toutes là, invités et prestataires compris
    for name in ("Sophie Garnier", "Marc Lefèvre", "Nadia Haddad", "Paul Mercier", "Karim Benali"):
        assert name in names, name


def test_recommended_profiles_say_what_they_show(anonymous, db):
    with db() as s:
        seed_team_demo(s)
        s.commit()
    personas = anonymous.get("/api/auth/personas").json()
    picked = [(p["user"]["name"], p["organisation"]) for p in personas if p["recommended"]]
    assert picked == [
        ("Sophie Garnier", "Commune de démonstration"),
        ("Marc Lefèvre", "Commune de démonstration"),
        ("Julie Bernard", "Commune de démonstration"),
        ("Thomas Roux", "Commune de démonstration"),
        # Élu et direction générale : un public de la présentation (audit élu, C20)
        ("Bernard Lacroix", "Commune de démonstration"),
        ("Hélène Vidal", "Commune de démonstration"),
        ("Isabelle Moreau", "Commune de démonstration"),  # élue aux travaux (0.1.12, N37)
        ("Claire Morel", TEAM),  # l'organisation « petite équipe »
    ]  # la démonstration d'entreprise (Olivier Marchand) a son propre test
    assert set(RECOMMENDED) <= reference_emails()


def test_school_groups_have_an_objective_and_isabelle_a_role_phrase(db):
    """0.1.12 (N37) : de quoi dire un projet scolaire en conseil ; l'élue aux travaux est mise en
    avant à l'écran de choix, comme Bernard Lacroix."""
    from app.models import Project

    names = ("Groupe scolaire Nord", "Groupe scolaire Centre", "Groupe scolaire Sud")
    with db() as s:
        rows = {p.name: p for p in s.scalars(select(Project)) if p.name in names}
    assert set(rows) == set(names)
    assert all((p.objective or "").strip() for p in rows.values())
    assert RECOMMENDED[demo_email("isabelle.moreau")]


def test_personas_read_rights_in_bulk(anonymous, db):
    """1.1.9, profilage sous charge : chaque connexion à la démonstration lit cette liste ; les
    droits des profils, lus personne par personne, prenaient 45 % du processeur de l'API à
    l'arrivée de 100 personnes. Lus par organisation : moins de requêtes que de profils."""
    from sqlalchemy import event

    with db() as s:
        seed_team_demo(s)
        s.commit()
    engine = db.kw["bind"]
    seen = []

    def count(*_a, **_k):
        seen.append(1)

    event.listen(engine, "before_cursor_execute", count)
    try:
        r = anonymous.get("/api/auth/personas")
    finally:
        event.remove(engine, "before_cursor_execute", count)
    assert r.status_code == 200
    assert len(seen) < len(r.json()) // 2, (len(seen), len(r.json()))


def test_personas_stay_closed_outside_the_demo(anonymous, settings):
    settings.demo_login = False
    assert anonymous.get("/api/auth/personas").status_code == 404


# --- Scénarios préparés pour Peak et l'atelier ---


def _scenarios(client):
    listed = client.get("/api/peak/scenarios").json()
    return {s["name"]: s for s in listed}


def test_two_comparable_scenarios_are_ready_for_the_workshop(client):
    saved = _scenarios(client)
    assert set(saved) == {SCENARIO_A, SCENARIO_B}
    a, b = saved[SCENARIO_A]["scenario"], saved[SCENARIO_B]["scenario"]
    assert a["order"] == b["order"]  # même priorité
    first = next(p for p in client.get("/api/peak").json()["projects"] if p["id"] == a["order"][0])
    assert first["name"] == "Renouvellement des postes"
    assert not a["boosts"] and b["boosts"]
    # L'atelier compare en simulant chaque scénario : les deux passent
    sim_a = client.post("/api/peak/simulate", json=a)
    sim_b = client.post("/api/peak/simulate", json=b)
    assert sim_a.status_code == 200 and sim_b.status_code == 200
    view_a, view_b = sim_a.json(), sim_b.json()
    # Le renfort porte exactement sur les mois où A laisse l'équipe en surcharge
    team = b["boosts"][0]["team_id"]
    name = next(t["name"] for t in view_a["teams"] if t["id"] == team)
    in_conflict = {c["month"] for c in view_a["conflicts"] if c["team"] == name}
    base = month_start(date.today())
    boosted = {
        add_months(date.fromisoformat(x["start"]), k).isoformat()
        for x in b["boosts"]
        for k in range(x["months"])
    }
    assert boosted == in_conflict and all(x["team_id"] == team for x in b["boosts"])
    assert all(date.fromisoformat(m) >= base for m in boosted)
    assert view_b["summary"]["conflicts"] < view_a["summary"]["conflicts"]
    assert view_b["summary"]["boost_days"] > 0


def test_demo_seed_is_idempotent_for_scenarios(db):
    with db() as s:
        tenant = demo_tenant(s)
        count = lambda: len(  # noqa: E731
            s.scalars(select(SavedScenario).where(SavedScenario.tenant_id == tenant.id)).all()
        )
        assert count() == 2
        seed_demo(s)
        assert count() == 2


def test_prepared_scenarios_follow_peak_rights(as_user):
    """Les scénarios préparés ne s'ouvrent qu'aux pilotes, comme les autres."""
    assert as_user("Thomas Roux").get("/api/peak/scenarios").status_code == 403
    assert set(_scenarios(as_user("Marc Lefèvre"))) == {SCENARIO_A, SCENARIO_B}


# --- A05 : premiers pas, une mission utile d'abord, réalisable avec ses droits ---


def _steps(person):
    return person.get("/api/onboarding").json()["steps"]


def test_first_steps_start_with_a_useful_mission(as_user):
    ids = lambda name: [s["id"] for s in _steps(as_user(name))]  # noqa: E731
    assert ids("Sophie Garnier")[0] == "project"  # avant les réglages
    assert ids("Sophie Garnier").index("project") < ids("Sophie Garnier").index("setup")
    assert ids("Marc Lefèvre")[0] == "project"
    assert ids("Julie Bernard")[0] == "task"
    assert ids("Thomas Roux")[0] == "progress"
    # Lectrice : suivre et déposer des demandes, rien qui modifie un projet
    nadia = ids("Nadia Haddad")
    assert nadia[0] == "follow"
    assert not {"progress", "task", "plan", "weather", "project"} & set(nadia)
    # Prestataire : sa tâche et son livrable, rien d'autre
    assert ids("Karim Benali") == ["deliverable"]
    # Invité responsable : il tient le planning de son projet, sans pages des membres
    paul = ids("Paul Mercier")
    assert paul[0] == "task" and not {"request", "quality", "peak", "project"} & set(paul)


def test_steps_and_articles_name_their_module(as_user):
    sophie = as_user("Sophie Garnier")
    modules = {s["id"]: s["module"] for s in _steps(sophie)}
    assert modules["peak"] == "peak" and modules["project"] is None
    articles = {a["id"]: a["module"] for a in sophie.get("/api/help").json()}
    assert articles["peak"] == "peak" and articles["carte"] == "map"
    assert articles["agile"] == "sprints" and articles["fiche"] is None
    # Gestion de projets (lot EA) : le planning détaillé et le Kanban se masquent avec elle
    assert articles["planning"] == "planning" and articles["kanban"] == "work"
    julie = {s["id"]: s["module"] for s in _steps(as_user("Julie Bernard"))}
    assert julie["meeting"] == "instances"
