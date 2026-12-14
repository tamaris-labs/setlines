"""Accord du commanditaire au-delà d'un seuil d'écart (0.1.2, #164, option A).

Le client de test est partagé : `as_user` change l'identité de tous, on la reprend avant chaque
geste."""

from app.projects.sponsor import beyond, question_of


def _launched(as_user):
    """Marc Lefèvre (pilote) monte un projet puis le lance (référence posée)."""
    marc = as_user("Marc Lefèvre")
    pf = marc.get("/api/projects/new/options").json()["portfolios"][0]["id"]
    body = {
        "name": "Halle couverte",
        "template_id": "simple",
        "start_date": "2027-01-04",
        "portfolio_id": pf,
        "budget_planned": 120000,
        "draft": True,
    }
    project = marc.post("/api/projects", json=body).json()
    return marc, marc.post(f"/api/projects/{project['id']}/launch").json()


ON = {"enabled": True, "days": 30, "budget_pct": 10}


def test_threshold_is_crossed_once_then_by_a_whole_threshold_more():
    assert not beyond(30, 0, 30, 10, None)
    assert beyond(31, 0, 30, 10, None)
    assert beyond(0, 10.5, 30, 10, None)
    # Déjà soumis à 40 jours : il faut encore un seuil entier de recul
    assert not beyond(55, 0, 30, 10, {"days": 40, "pct": 0})
    assert beyond(71, 0, 30, 10, {"days": 40, "pct": 0})


def test_question_carries_no_amount():
    text = question_of(45, 23.4, 30, 10)
    assert "45 jours" in text and "plus de 10 %" in text and "23" not in text


def _people(client) -> dict:
    return {p["name"]: p["id"] for p in client.get("/api/directory").json()["people"]}


def test_gap_beyond_threshold_asks_the_sponsor(as_user):
    _, project = _launched(as_user)  # budget prévu de référence : 120 000
    pid = project["id"]
    assert as_user("Sophie Garnier").put("/api/admin/sponsor", json=ON).json() == ON
    marc = as_user("Marc Lefèvre")
    sophie_id = _people(marc)["Sophie Garnier"]
    named = marc.put(f"/api/projects/{pid}/sponsor", json={"user_id": sophie_id})
    assert named.status_code == 200 and named.json()["sponsor_name"] == "Sophie Garnier"
    assert marc.get(f"/api/projects/{pid}").json()["sponsor_name"] == "Sophie Garnier"

    def rise(amount, reason):
        marc = as_user("Marc Lefèvre")
        r = marc.patch(f"/api/projects/{pid}", json={"budget_planned": amount, "reason": reason})
        assert r.status_code == 200, r.text
        return marc.get(f"/api/projects/{pid}/arbitrations").json()

    # Sous le seuil : le motif suffit
    assert rise(126000, "Ajustement du lot couverture") == []
    # Au-delà : la demande part d'elle-même au commanditaire, sans montant
    asked = rise(138000, "Désamiantage découvert")
    assert len(asked) == 1
    request = asked[0]
    assert request["recipient"] == "Sophie Garnier" and request["status"] == "pending"
    assert "138" not in request["question"] and "Désamiantage" in request["rationale"]
    labels = [o["label"] for o in request["options"]]
    assert labels == ["Accepter l'écart", "Revenir à la référence"]
    # Tant qu'elle attend, pas de seconde demande
    assert len(rise(160000, "Charpente à reprendre")) == 1
    # « Revenir à la référence » : le prochain écart au-delà du seuil redemande l'accord
    answered = as_user("Sophie Garnier").post(
        f"/api/arbitrations/{request['id']}/answer", json={"outcome": "decided", "option": 1}
    )
    assert answered.status_code == 200, answered.text
    assert len(rise(161000, "Charpente à reprendre, devis final")) == 2


def test_the_author_of_the_gap_is_never_asked(as_user):
    _, project = _launched(as_user)
    pid = project["id"]
    as_user("Sophie Garnier").put("/api/admin/sponsor", json=ON)
    # Marc (pilote) se désigne lui-même : la demande va quand même à quelqu'un d'autre
    marc = as_user("Marc Lefèvre")
    me = _people(marc)["Marc Lefèvre"]
    assert marc.put(f"/api/projects/{pid}/sponsor", json={"user_id": me}).status_code == 200
    marc.patch(f"/api/projects/{pid}", json={"budget_planned": 150000, "reason": "Désamiantage"})
    asked = marc.get(f"/api/projects/{pid}/arbitrations").json()
    assert len(asked) == 1 and asked[0]["recipient"] != "Marc Lefèvre"


def test_off_by_default(as_user):
    """Désactivé par défaut pour une organisation ; la démonstration l'active (0.1.2), et sans lui
    aucun écart n'ouvre de demande."""
    from app.models import Tenant

    assert Tenant.__table__.c.sponsor_check.default.arg is False
    _, project = _launched(as_user)
    pid = project["id"]
    sophie = as_user("Sophie Garnier")
    assert sophie.get("/api/admin/sponsor").json()["enabled"] is True
    off = {"enabled": False, "days": 15, "budget_pct": 10}
    assert sophie.put("/api/admin/sponsor", json=off).status_code == 200
    marc = as_user("Marc Lefèvre")
    marc.patch(f"/api/projects/{pid}", json={"budget_planned": 200000, "reason": "Désamiantage"})
    assert marc.get(f"/api/projects/{pid}/arbitrations").json() == []
