"""Aide, premiers pas, vérification des données et paramétrage (lot L10)."""

from datetime import date, timedelta

from app.ai.providers import Reply
from app.ai.routes import get_provider
from app.collaboration.help import ARTICLES, search
from app.main import app
from app.projects.quality import ProjectFacts, TaskFact, check, score

TODAY = date(2027, 3, 15)


def facts(**over):
    base = dict(
        name="P",
        status="active",
        objective="Objectif",
        manager="Julie",
        start=date(2027, 1, 4),
        end=date(2027, 6, 30),
        progress=30,
        weather_set=True,
        has_children=False,
        has_plan=True,
        budget_planned=100_000.0,
        budget_committed=50_000.0,
        stale_days=3,
        tasks=[],
    )
    return ProjectFacts(**{**base, **over})


def codes(found):
    return {f.code for f in found}


# --- Vérification des données (module pur) ---


def test_a_clean_project_has_no_finding():
    assert check(facts(), TODAY) == []
    assert score([]) == 100


def test_findings_cover_missing_and_contradictory_data():
    found = check(
        facts(
            objective=" ",
            manager=None,
            end=date(2027, 3, 1),
            budget_committed=120_000.0,
            stale_days=45,
            tasks=[
                TaskFact("Audit", "task", date(2027, 1, 4), date(2027, 2, 1), 50, False),
                TaskFact("Go", "milestone", date(2027, 3, 1), date(2027, 3, 1), 0, False),
                TaskFact(
                    "Recette",
                    "milestone",
                    date(2027, 5, 1),
                    date(2027, 5, 1),
                    0,
                    False,
                    protected=True,
                    due=date(2027, 4, 15),
                ),
            ],
        ),
        TODAY,
    )
    assert codes(found) == {
        "no_objective",
        "no_manager",
        "past_end",
        "over_budget",
        "stale",
        "late_tasks",
        "milestone_past",
        "protected_late",
    }
    assert found[0].level == "error"  # les erreurs d'abord
    over = next(f for f in found if f.code == "over_budget")
    assert "+20 %" in over.message
    assert score(found) == 0


def test_amounts_are_not_checked_when_hidden():
    found = check(facts(budget_planned=None, budget_committed=None), TODAY)
    assert "over_budget" not in codes(found) and "no_budget" not in codes(found)


def test_stalled_and_finished_projects():
    stalled = check(facts(progress=0, start=TODAY - timedelta(days=60)), TODAY)
    assert "no_progress" in codes(stalled)
    finished = check(facts(progress=100), TODAY)
    assert codes(finished) == {"done_not_closed"}
    reversed_ = check(facts(start=date(2027, 7, 1)), TODAY)
    assert "dates_reversed" in codes(reversed_)


def test_quality_route_follows_rights(as_user):
    sophie = as_user("Sophie Garnier").get("/api/quality").json()
    names = {p["name"] for p in sophie["projects"]}
    assert "Portail citoyen" in names and sophie["total"] >= 0
    nadia = as_user("Nadia Haddad").get("/api/quality").json()
    hidden = {p["name"] for p in nadia["projects"]}
    assert "Portail citoyen" not in hidden and "Requalification de l'avenue" not in hidden
    every = [f["code"] for p in nadia["projects"] for f in p["findings"]]
    assert "over_budget" not in every and "no_budget" not in every
    assert as_user("Karim Benali").get("/api/quality").status_code == 403  # R2 (0.2.1)
    julie = as_user("Julie Bernard").get("/api/quality?mine=true").json()
    assert julie["projects"] and all(p["can_edit"] for p in julie["projects"])


# --- Aide ---


def test_help_search_tolerates_accents_and_ranks_titles():
    assert search("meteo", ARTICLES)[0].id == "meteo"
    assert search("Copil compte rendu", ARTICLES)[0].id == "instances"
    assert search("gantt", ARTICLES)[0].id == "planning"
    # Mots vides seuls : rien (N40, 0.1.17)
    assert search("de", ARTICLES) == [] and search("", ARTICLES)
    assert search("appliquer modèle", ARTICLES)[0].id == "modele-planning"
    assert search("xyzzy", ARTICLES) == []


def test_help_route_hides_member_articles_from_externals(as_user):
    karim = as_user("Karim Benali")
    ids = {a["id"] for a in karim.get("/api/help").json()}
    assert "peak" not in ids and "planning" in ids
    sophie = as_user("Sophie Garnier")
    assert sophie.get("/api/help?q=arbitrage").json()[0]["id"] == "peak"
    assert sophie.get("/api/help?q=supérieur").json()[0]["id"] == "arbitrages"
    assert "arbitrages" not in ids


# --- Premiers pas ---


def test_onboarding_depends_on_profile_and_is_personal(as_user):
    admin = as_user("Sophie Garnier").get("/api/onboarding").json()
    # Une mission utile d'abord, puis les réglages (audit du 30 octobre, A05)
    assert [s["id"] for s in admin["steps"]][:4] == ["project", "setup", "people", "ai"]
    karim = as_user("Karim Benali").get("/api/onboarding").json()
    # Prestataire : sa tâche et son livrable ; il met à jour l'avancement (UX-003)
    assert [s["id"] for s in karim["steps"]] == ["deliverable"]

    julie = as_user("Julie Bernard")
    first = julie.get("/api/onboarding").json()
    assert not next(s for s in first["steps"] if s["id"] == "meeting")["done"]
    julie.post("/api/onboarding", json={"step": "meeting"})
    after = julie.post("/api/onboarding", json={"tour_seen": True}).json()
    assert next(s for s in after["steps"] if s["id"] == "meeting")["done"]
    assert after["tour_seen"]
    assert julie.post("/api/onboarding", json={"step": "setup"}).status_code == 404
    # L'état de Julie ne déteint pas sur Thomas
    thomas = as_user("Thomas Roux").get("/api/onboarding").json()
    assert "dashboard" not in [s["id"] for s in thomas["steps"]]  # il y est déjà (F6)
    assert not thomas["tour_seen"]


def test_onboarding_steps_tick_themselves_from_the_journal(as_user):
    julie = as_user("Julie Bernard")
    project = next(p for p in julie.get("/api/projects").json() if p["access"]["can_edit"])
    julie.post(f"/api/projects/{project['id']}/weather", json={"weather": "swell", "comment": "x"})
    steps = julie.get("/api/onboarding").json()["steps"]
    assert next(s for s in steps if s["id"] == "weather")["done"]


# --- Paramétrage ---


def test_setup_is_admin_only(as_user):
    for name in ("Julie Bernard", "Marc Lefèvre", "Karim Benali", "Paul Mercier"):
        person = as_user(name)
        assert person.get("/api/admin/setup").status_code == 403
        assert person.post("/api/admin/setup/types", json={"name": "X"}).status_code == 403
        assert person.post("/api/admin/setup/apply", json={"items": []}).status_code == 403


def test_create_rename_and_protect_used_items(client):
    setup = client.get("/api/admin/setup").json()
    used_team = next(t for t in setup["teams"] if t["used"])
    refused = client.delete(f"/api/admin/setup/teams/{used_team['id']}")
    assert refused.status_code == 409 and "renommez" in refused.json()["detail"]

    unit = setup["org_units"][0]
    out = client.post(
        "/api/admin/setup/teams",
        json={"name": "Cellule SIG", "org_unit_id": unit["id"], "monthly_capacity_days": 36},
    ).json()
    team = next(t for t in out["teams"] if t["name"] == "Cellule SIG")
    assert team["monthly_capacity_days"] == 36 and team["reserve_pct"] == 30
    assert client.post("/api/admin/setup/teams", json={"name": "cellule sig"}).status_code == 409
    renamed = client.patch(
        f"/api/admin/setup/teams/{team['id']}", json={"name": "Cellule SIG et données"}
    ).json()
    assert any(t["name"] == "Cellule SIG et données" for t in renamed["teams"])
    gone = client.delete(f"/api/admin/setup/teams/{team['id']}").json()
    assert all(t["id"] != team["id"] for t in gone["teams"])
    # La capacité sert immédiatement à Peak
    assert client.get("/api/peak").status_code == 200


def test_apply_a_validated_proposal(client):
    body = {
        "items": [
            {"kind": "portfolios", "name": "Mobilités 2027", "parent": "Direction des mobilités"},
            {"kind": "org_units", "name": "Direction des mobilités"},
            {
                "kind": "teams",
                "name": "Voirie",
                "parent": "Direction des mobilités",
                "monthly_capacity_days": 54,
            },
            {"kind": "themes", "name": "Sobriété", "parent": "Thème inconnu"},
        ]
    }
    out = client.post("/api/admin/setup/apply", json=body).json()
    assert out["created"] == 3
    assert out["skipped"] == ["Sobriété (« Thème inconnu » introuvable)"]
    units = {u["name"]: u["id"] for u in out["setup"]["org_units"]}
    portfolio = next(p for p in out["setup"]["portfolios"] if p["name"] == "Mobilités 2027")
    assert portfolio["org_unit_id"] == units["Direction des mobilités"]
    again = client.post("/api/admin/setup/apply", json=body).json()
    assert again["created"] == 0


def test_ai_proposes_setup_but_writes_nothing(client):
    class Proposer:
        name = "fake"

        def __init__(self):
            self.seen = None

        def complete(self, system, messages, tools):
            self.seen = messages[0]["content"][0]["text"]
            return Reply(
                [
                    {
                        "type": "text",
                        "text": '```json\n{"items": [{"kind": "teams", "name": "Bâtiments", '
                        '"monthly_capacity_days": 72}, {"kind": "planètes", "name": "X"}], '
                        '"notes": "Base de départ."}\n```',
                    }
                ]
            )

    proposer = Proposer()
    app.dependency_overrides[get_provider] = lambda: proposer
    try:
        before = client.get("/api/admin/setup").json()
        out = client.post(
            "/api/ai/setup", json={"description": "Commune de 20 000 habitants, trois services."}
        ).json()
        assert out["items"][0]["name"] == "Bâtiments" and out["rejected"] == 1
        assert out["notes"] == "Base de départ."
        assert proposer.seen.startswith('<donnees source="description">')
        assert client.get("/api/admin/setup").json() == before  # rien n'est créé sans validation
    finally:
        app.dependency_overrides.pop(get_provider, None)


def test_help_speaks_to_the_trainee(as_user):
    """Audit formateur (F2, F3, F10) : « de » ne trouve pas tout, l'arbitrage n'est expliqué
    qu'à qui peut simuler, et la connexion, Mon travail et les équipes ont leur article."""
    thomas = as_user("Thomas Roux")
    ids = {a["id"] for a in thomas.get("/api/help").json()}
    assert "peak" not in ids
    assert {"connexion", "mon-travail"} <= ids
    everything = len(thomas.get("/api/help").json())
    assert len(thomas.get("/api/help", params={"q": "de"}).json()) < everything
    found = [a["id"] for a in thomas.get("/api/help", params={"q": "mot de passe"}).json()]
    assert found[0] == "connexion"
    assert "peak" in {a["id"] for a in as_user("Sophie Garnier").get("/api/help").json()}


def test_help_puts_the_reader_articles_first_for_a_reader(as_user):
    """0.1.12 (N37) : l'aide d'un élu s'ouvre sur qui voit quoi, les mots et le comité."""
    bernard = as_user("Bernard Lacroix")
    ids = [a["id"] for a in bernard.get("/api/help").json()]
    assert ids[:3] == ["droits", "glossaire", "comites"]
    sophie = as_user("Sophie Garnier")
    assert [a["id"] for a in sophie.get("/api/help").json()][:3] != [
        "droits",
        "glossaire",
        "comites",
    ]


def test_help_describes_the_031_and_032_functions():
    """Reste de la 0.3.1 (formation, calendrier ouvré, modèles de l'organisation) et API (0.3.2)."""
    assert search("stagiaire formation", ARTICLES)[0].id == "formation"
    assert search("jours fériés alsace", ARTICLES)[0].id == "calendrier-ouvre"
    assert search("enregistrer comme modèle", ARTICLES)[0].id == "modeles-organisation"
    assert search("jeton api", ARTICLES)[0].id == "api-assistants"
