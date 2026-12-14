"""Notation contrôlée par le serveur (0.5.3, lot 4, c), profil par profil : module `scoring`
coupé, la notation d'une demande et d'un projet est refusée (403, « La notation est coupée dans
cette organisation »), les critères ne se règlent plus, scores et notes sont retirés des réponses
(demandes, grille, priorités, outil MCP) ; les notes restent en base et reviennent quand on
remontre le module.

Routes citées : PUT /api/requests/criteria, PUT /api/requests/{request_id}/scores,
GET et POST /api/projects/{project_id}/scores, GET /api/requests, GET /api/portfolio/priorities.
"""

from test_rights import named

from app.models import Tenant

MESSAGERIE = "Messagerie et agendas"
REFUSAL = "La notation est coupée dans cette organisation"


def scoring(db, shown: bool) -> None:
    with db() as s:
        for t in s.query(Tenant).all():
            hidden = [m for m in (t.hidden_modules or []) if m != "scoring"]
            t.hidden_modules = hidden if shown else [*hidden, "scoring"]
        s.commit()


def test_scoring_off_refuses_rating_and_strips_the_scores(db, as_user):
    sophie = as_user("Sophie Garnier")
    scoring(db, True)
    pid = named(sophie, MESSAGERIE)["id"]
    criteria = sophie.get(f"/api/projects/{pid}/scores").json()["criteria"]
    notes = {c["id"]: 4 for c in criteria}
    assert sophie.post(f"/api/projects/{pid}/scores", json={"scores": notes}).status_code == 201
    assert named(sophie, MESSAGERIE)["score"] == 80
    scored = [r for r in sophie.get("/api/requests").json() if r["score"] is not None]
    assert scored

    scoring(db, False)
    for name in ("Sophie Garnier", "Julie Bernard"):
        c = as_user(name)
        out = c.post(f"/api/projects/{pid}/scores", json={"scores": notes})
        assert out.status_code == 403 and out.json()["detail"] == REFUSAL, name
        assert c.get(f"/api/projects/{pid}/scores").status_code == 403, name
        assert named(c, MESSAGERIE)["score"] is None, name
        rows = c.get("/api/requests").json()
        assert all(r["score"] is None for r in rows), name
        detail = c.get(f"/api/requests/{scored[0]['id']}")
        if detail.status_code == 200:
            assert detail.json()["scores"] == {}, name
        values = c.get("/api/portfolio/priorities")
        if values.status_code == 200:
            assert all(i["value"] is None for i in values.json()["items"]), name
    sophie = as_user("Sophie Garnier")
    rate = sophie.put(f"/api/requests/{scored[0]['id']}/scores", json={})
    assert rate.status_code == 403 and rate.json()["detail"] == REFUSAL, (rate.text, scored[0])
    criteria_out = sophie.put("/api/requests/criteria", json=[{"name": "Valeur", "weight": 1}])
    assert criteria_out.status_code == 403

    # Les notes restent en base : le module remontré, elles reviennent
    scoring(db, True)
    assert named(sophie, MESSAGERIE)["score"] == 80
    assert any(r["score"] is not None for r in sophie.get("/api/requests").json())
