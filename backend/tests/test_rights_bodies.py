"""Arbitrages adressés à une instance (0.5.3), profil par profil.

Routes citées : GET /api/bodies, GET et PUT /api/admin/bodies,
POST /api/projects/{project_id}/arbitrations (avec `body_id`),
POST /api/committees/{committee_id}/arbitrations/{request_id}/answer,
POST /api/arbitrations/{request_id}/answer (refusé pour une instance).
"""

from test_rights_compliance import pid

NUM = "Comité du numérique"


def ask(client, project, **target):
    body = {
        "question": "Décaler la généralisation au printemps ?",
        "options": [{"label": "Décaler"}, {"label": "Maintenir"}],
        "due_date": "2026-12-20",
        **target,
    }
    return client.post(f"/api/projects/{project}/arbitrations", json=body)


def enable(sophie, enabled=True):
    out = sophie.put("/api/admin/bodies", json={"enabled": enabled, "bodies": [{"name": NUM}]})
    assert out.status_code == 200, out.text
    return out.json()["bodies"][0]["id"]


def test_the_option_is_off_by_default_and_set_by_the_administration_only(as_user):
    sophie = as_user("Sophie Garnier")
    assert sophie.get("/api/admin/bodies").json() == {
        "enabled": False,
        "bodies": [],
        "suggestions": ["Bureau municipal", "Conseil municipal"],
    }
    for name in ("Marc Lefèvre", "Julie Bernard", "Nadia Haddad", "Karim Benali"):
        c = as_user(name)
        assert c.get("/api/admin/bodies").status_code == 403, name
        assert c.put("/api/admin/bodies", json={"enabled": True}).status_code == 403, name
    assert as_user("Karim Benali").get("/api/bodies").status_code == 403  # prestataire
    # Une instance déclarée, l'option coupée : rien ne se propose, rien ne s'adresse
    body_id = enable(as_user("Sophie Garnier"), enabled=False)
    julie = as_user("Julie Bernard")
    assert julie.get("/api/bodies").json() == []
    m365 = pid(julie, "Messagerie et agendas")
    assert ask(julie, m365, body_id=body_id).status_code == 403
    # L'aide n'en parle pas tant que l'option est coupée
    article = "arbitrage-a-une-instance"
    assert article not in {a["id"] for a in julie.get("/api/help?q=instance").json()}
    enable(as_user("Sophie Garnier"))
    assert article in {a["id"] for a in as_user("Julie Bernard").get("/api/help?q=instance").json()}


def test_an_arbitration_to_a_body_is_given_in_session_in_its_name(as_user):
    sophie = as_user("Sophie Garnier")
    body_id = enable(sophie)
    m365 = pid(sophie, "Messagerie et agendas")
    julie = as_user("Julie Bernard")
    assert [b["name"] for b in julie.get("/api/bodies").json()] == [NUM]
    assert ask(julie, m365).status_code == 422  # ni personne ni instance
    made = ask(julie, m365, body_id=body_id)
    assert made.status_code == 201, made.text
    r = made.json()
    assert r["recipient"] == NUM and r["body_id"] == body_id and not r["can_answer"]
    # Hors séance, personne ne le rend, pas même l'administration
    answer = {"outcome": "decided", "option": 0}
    for name in ("Sophie Garnier", "Marc Lefèvre"):
        out = as_user(name).post(f"/api/arbitrations/{r['id']}/answer", json=answer)
        assert out.status_code == 403, name

    sophie = as_user("Sophie Garnier")
    plain = sophie.post(
        "/api/committees", json={"title": "Revue", "held_on": "2026-12-01", "project_ids": [m365]}
    ).json()
    url = f"/api/committees/{plain['id']}/arbitrations/{r['id']}/answer"
    assert sophie.post(url, json={"option": 0}).status_code == 403  # comité d'aucune instance
    body = {"title": "Séance", "held_on": "2026-12-02", "project_ids": [m365], "body_id": body_id}
    held = sophie.post("/api/committees", json=body).json()
    assert held["body"] == NUM
    line = next(x for x in held["lines"] if x["id"] == m365)
    assert next(p for p in line["pending"] if p["id"] == r["id"])["mine"]
    url = f"/api/committees/{held['id']}/arbitrations/{r['id']}/answer"
    # Une responsable de projet ne lit pas les comités : elle ne le rend pas
    assert as_user("Julie Bernard").post(url, json={"option": 1}).status_code == 403
    done = as_user("Sophie Garnier").post(url, json={"option": 1, "answer": "Au printemps."})
    assert done.status_code == 200, done.text
    register = as_user("Sophie Garnier").get(f"/api/projects/{m365}/decisions").json()
    entry = next(d for d in register if d["text"].startswith(f"Décision du {NUM} du "))
    assert "Maintenir" in entry["text"] and entry["author"] == NUM
    assert as_user("Sophie Garnier").post(url, json={"option": 0}).status_code == 409


def test_a_body_with_a_waiting_arbitration_stays_active(as_user):
    """Revue de code 0.5.3 : retirer l'instance, ou couper l'option, laisserait l'arbitrage sans
    issue ; refusé tant qu'il attend. Deux instances du même nom : refusé."""
    sophie = as_user("Sophie Garnier")
    body_id = enable(sophie)
    m365 = pid(sophie, "Messagerie et agendas")
    assert ask(as_user("Julie Bernard"), m365, body_id=body_id).status_code == 201
    sophie = as_user("Sophie Garnier")
    for payload in (
        {"enabled": True, "bodies": []},
        {"enabled": True, "bodies": [{"id": body_id, "name": NUM, "active": False}]},
        {"enabled": False, "bodies": [{"id": body_id, "name": NUM}]},
    ):
        assert sophie.put("/api/admin/bodies", json=payload).status_code == 409, payload
    twice = {"enabled": True, "bodies": [{"id": body_id, "name": NUM}, {"name": NUM.upper()}]}
    assert sophie.put("/api/admin/bodies", json=twice).status_code == 422
    blank = {"enabled": True, "bodies": [{"id": body_id, "name": "  "}]}
    assert sophie.put("/api/admin/bodies", json=blank).status_code == 422


def test_bodies_are_suggested_by_sector(as_user):
    """Gouvernance d'entreprise (0.8.2) : comité de direction et d'investissement dans le privé ;
    une instance déjà déclarée n'est plus proposée."""
    sophie = as_user("Sophie Garnier")
    assert sophie.put("/api/admin/sector", json={"sector": "private"}).status_code == 200
    out = sophie.get("/api/admin/bodies").json()
    assert out["suggestions"] == ["Comité de direction", "Comité d'investissement"]
    body = {"enabled": True, "bodies": [{"name": "comité de direction"}]}
    out = sophie.put("/api/admin/bodies", json=body).json()
    assert out["suggestions"] == ["Comité d'investissement"]
