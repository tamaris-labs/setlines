"""Quatrième démonstration « Atelier Morel » : petite équipe du secteur privé (0.1.14)."""

import pytest

from demo.seed import RECOMMENDED, reference_emails
from demo.seed_workshop import NAME, PEOPLE, emails, seed_workshop_demo


@pytest.fixture()
def workshop_demo(db):
    with db() as s:
        assert seed_workshop_demo(s) is not None
        assert seed_workshop_demo(s) is None  # une seule fois
        s.commit()


def _as(anonymous, name):
    personas = anonymous.get("/api/auth/personas").json()
    person = next(p for p in personas if p["user"]["name"] == name and p["organisation"] == NAME)
    assert (
        anonymous.post("/api/auth/demo", json={"user_id": person["user"]["id"]}).status_code == 200
    )
    return anonymous


def test_three_profiles_in_team_size_on_the_login_page(anonymous, workshop_demo):
    personas = [p for p in anonymous.get("/api/auth/personas").json() if p["organisation"] == NAME]
    assert len(personas) == len(PEOPLE) == 3
    assert {p["preset"] for p in personas} == {"equipe"}
    assert sum(1 for p in personas if p["recommended"]) == 1
    assert emails() <= reference_emails() and emails() & set(RECOMMENDED)


def test_the_owner_runs_a_private_team_sized_organisation(anonymous, workshop_demo):
    c = _as(anonymous, "Camille Morel")
    me = c.get("/api/auth/me").json()
    assert me["tenant"] == NAME and me["sector"] == "private"
    # Taille Équipe : ni arbitrage, ni comités, ni budget détaillé
    assert {"peak", "governance", "budget_detail", "instances"} <= set(me["hidden_modules"])
    projects = c.get("/api/projects").json()
    assert [p["name"] for p in projects] == [
        "Rénovation de la boutique Lemaire",
        "Cuisine Durand",
        "Salle de bains Leroux",
        "Interventions chez les clients",
    ]
    assert {p["method"] for p in projects} == {"waterfall", "kanban"}
    # L'avancement vient des tâches
    assert all(0 < p["progress"] < 100 for p in projects)
    # Chaque projet a une météo déclarée récente, la même que celle qu'il affiche
    for p in projects:
        history = c.get(f"/api/projects/{p['id']}").json()["weather_history"]
        assert history and history[0]["weather"] == p["weather"]


def test_a_worker_sees_the_sites_and_their_own_tasks(anonymous, workshop_demo):
    c = _as(anonymous, "Nadia Benali")
    assert len(c.get("/api/projects").json()) == 4
    titles = {item["title"] for item in c.get("/api/me/work").json()}
    assert "Plomberie et électricité" in titles


def test_a_restart_keeps_the_main_demo(db, workshop_demo):
    """« Atelier » passe avant « Commune » dans l'ordre alphabétique : au redémarrage, la
    démonstration principale reste la commune, et le démarrage ne plante pas (0.1.14)."""
    from demo.seed import DEMO_NAME, demo_tenant, seed_demo

    with db() as s:
        assert demo_tenant(s).name == DEMO_NAME
        seed_demo(s)  # second démarrage
        s.commit()
        assert demo_tenant(s).name == DEMO_NAME
