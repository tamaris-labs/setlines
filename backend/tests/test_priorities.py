"""Matrice de priorisation du portefeuille (lot EB, rc.12) : sources, droits, confidentiel."""

from app.portfolio.priorities import best_value, request_effort

SECRET = "Requalification de l'avenue"


def priorities(client):
    response = client.get("/api/portfolio/priorities")
    assert response.status_code == 200, response.text
    return response.json()


def by_name(data):
    return {i["name"]: i for i in data["items"]}


def test_pure_helpers():
    assert best_value([]) is None
    assert best_value([None, None]) is None
    assert best_value([None, 40, 72]) == 72
    assert request_effort(None, 6) is None
    assert request_effort(5, None) is None
    assert request_effort(5, 6) == 30


def test_direction_sees_projects_and_scored_requests(client):
    data = priorities(client)
    items = by_name(data)
    m365 = items["Messagerie et agendas"]
    # Demande d'origine notée 4, 5, 4, 4, 2 (poids 3, 3, 2, 2, 1) : 45 / 55
    assert m365["kind"] == "project" and m365["value"] == 82
    assert m365["effort"] is None or m365["effort"] > 0
    assert m365["budget"] is not None and m365["risk"] is not None
    servers = items["Climatisation de la salle serveurs"]
    assert servers["kind"] == "request" and servers["value"] == 80 and servers["number"]
    assert servers["risk"] is None
    # Une demande non notée reste dans Lineup ; une demande refusée n'est plus à prioriser
    assert "Végétalisation des cours d'école" not in items
    assert "Bornes de recharge pour véhicules électriques" not in items
    # Un projet sans demande notée : listé, valeur vide (jamais placé au hasard)
    assert any(i["kind"] == "project" and i["value"] is None for i in data["items"])
    # Le confidentiel est compté, jamais nommé
    assert SECRET not in items and data["masked"] >= 1
    # Une demande devenue projet n'apparaît qu'une fois : sous le projet
    assert "Remplacer la messagerie historique" not in items


def test_rights_by_profile(as_user):
    marc = priorities(as_user("Marc Lefèvre"))
    assert SECRET not in by_name(marc) and marc["masked"] == 1
    assert "Portail citoyen" not in by_name(marc)

    nadia = priorities(as_user("Nadia Haddad"))
    assert all(i["budget"] is None for i in nadia["items"] if i["kind"] == "project")
    # Une lectrice ne voit que ses propres demandes
    seen = {i["name"] for i in nadia["items"] if i["kind"] == "request"}
    assert seen <= {"Application de signalement sur la voirie", "Gestion des salles municipales"}
    assert "Climatisation de la salle serveurs" not in seen

    antoine = priorities(as_user("Antoine Pagès"))
    assert SECRET in by_name(antoine) and antoine["masked"] == 0

    for name in ("Karim Benali", "Paul Mercier"):
        assert as_user(name).get("/api/portfolio/priorities").status_code == 403, name
