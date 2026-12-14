"""Droits de la conformité et du fil d'une demande (0.5.3), profil par profil (plan § 6).

Routes citées : GET et PUT /api/projects/{project_id}/compliance/{item_id},
GET /api/compliance/portfolio, GET /api/admin/compliance, PUT /api/admin/compliance/nis2,
POST /api/admin/compliance/templates, PUT et DELETE /api/admin/compliance/templates/{template_id},
PUT /api/admin/compliance/digital-types, PUT /api/admin/compliance/referents,
GET /api/threads/request/{target_id}.
"""

from test_compliance import add, blank_compliance  # noqa: F401


def flat(projects):
    out = []
    for p in projects:
        out += [p, *flat(p["children"])]
    return out


def pid(client, name):
    return next(p["id"] for p in flat(client.get("/api/projects").json()) if p["name"] == name)


def people(client):
    return {p["user"]["name"]: p["user"]["id"] for p in client.get("/api/auth/personas").json()}


def setup(as_user):
    sophie = as_user("Sophie Garnier")
    # Sur tous les projets : les types sont remis à « non numérique » (blank_compliance)
    template = add(sophie, "aipd")
    return sophie, template, pid(sophie, "Messagerie et agendas")


def test_only_the_administration_sets_checklists_status_and_referents(as_user):
    sophie, template, _ = setup(as_user)
    tid = template["id"]
    types = [t["id"] for t in sophie.get("/api/admin/compliance").json()["types"]][:1]
    for name in ("Julie Bernard", "Marc Lefèvre", "Nadia Haddad", "Karim Benali"):
        c = as_user(name)
        assert c.get("/api/admin/compliance").status_code == 403, name
        calls = [
            c.put("/api/admin/compliance/nis2", json={"status": "essential"}),
            c.post("/api/admin/compliance/templates", json={"standard": "nis2"}),
            c.put(f"/api/admin/compliance/templates/{tid}", json=template),
            c.put(
                f"/api/admin/compliance/templates/{tid}",
                json={**template, "scope": "types", "type_ids": types},
            ),
            c.delete(f"/api/admin/compliance/templates/{tid}"),
            c.put("/api/admin/compliance/digital-types", json={"ids": []}),
            c.put("/api/admin/compliance/referents", json={"ids": []}),
        ]
        assert all(r.status_code == 403 for r in calls), (name, [r.status_code for r in calls])


def test_who_reads_and_who_checks_a_point(as_user):
    sophie, template, m365 = setup(as_user)
    item = template["items"][0]["id"]
    url = f"/api/projects/{m365}/compliance"
    body = {"state": "done"}
    # Responsable du projet : lit et coche
    julie = as_user("Julie Bernard")
    assert julie.get(url).json()["can_check"]
    assert julie.put(f"{url}/{item}", json=body).status_code == 200
    # Lectrice : lit, ne coche pas
    nadia = as_user("Nadia Haddad")
    read = nadia.get(url)
    assert read.status_code == 200 and not read.json()["can_check"]
    assert read.json()["documents"] == []
    assert nadia.put(f"{url}/{item}", json=body).status_code == 403
    # Référente désignée : coche sur un projet qu'elle lit, sans autre droit d'écriture
    sophie = as_user("Sophie Garnier")
    ids = [people(sophie)["Nadia Haddad"]]
    assert sophie.put("/api/admin/compliance/referents", json={"ids": ids}).status_code == 200
    nadia = as_user("Nadia Haddad")
    assert nadia.get(url).json()["can_check"]
    na = {"state": "not_applicable", "reason": "Pas de données personnelles"}
    assert nadia.put(f"{url}/{item}", json=na).status_code == 200
    assert nadia.patch(f"/api/projects/{m365}", json={"name": "Autre"}).status_code == 403
    # Prestataire : introuvable, même sur un projet où il a des tâches
    karim = as_user("Karim Benali")
    assert karim.get(url).status_code == 404
    assert karim.put(f"{url}/{item}", json=body).status_code == 404


def test_an_unreadable_project_is_not_found_nor_counted(as_user):
    sophie, template, _ = setup(as_user)
    portail = pid(sophie, "Portail citoyen")
    marc = as_user("Marc Lefèvre")  # ne lit pas le Portail citoyen
    url = f"/api/projects/{portail}/compliance"
    assert marc.get(url).status_code == 404
    item = template["items"][0]["id"]
    assert marc.put(f"{url}/{item}", json={"state": "done"}).status_code == 404
    names = {r["name"] for r in marc.get("/api/compliance/portfolio").json()["projects"]}
    assert "Portail citoyen" not in names
    assert as_user("Karim Benali").get("/api/compliance/portfolio").json()["projects"] == []


def test_the_thread_of_a_request_by_profile(as_user):
    """Fil d'une demande : le demandeur et l'instruction lisent ; un autre membre et un
    prestataire la trouvent « introuvable »."""
    sandrine = as_user("Sandrine Leroy")
    r = sandrine.post(
        "/api/requests", json={"title": "Portail familles", "need": "Inscriptions en ligne " * 2}
    ).json()
    url = f"/api/threads/request/{r['id']}"
    assert sandrine.get(url).status_code == 200
    assert as_user("Sophie Garnier").get(url).json()["events"]
    for name in ("Nadia Haddad", "Karim Benali"):
        assert as_user(name).get(url).status_code == 404, name


def test_a_committee_is_read_by_the_management_and_the_pilots_only(as_user):
    """Lot 4 (b) : l'écran des comités reste réservé à la direction (rôle sur toute l'organisation
    ou une direction) et aux pilotes ; une responsable de projet ne le lit pas, même quand son
    projet est inscrit (route citée : GET /api/committees et /api/committees/{committee_id})."""
    sophie = as_user("Sophie Garnier")
    m365 = pid(sophie, "Messagerie et agendas")
    body = {"title": "Revue", "held_on": "2026-12-01", "project_ids": [m365]}
    made = sophie.post("/api/committees", json=body).json()
    for name, code in (("Marc Lefèvre", 200), ("Julie Bernard", 403), ("Karim Benali", 403)):
        c = as_user(name)
        assert c.get("/api/committees").status_code == code, name
        assert c.get(f"/api/committees/{made['id']}").status_code in (code, 404), name


def test_only_who_holds_the_committee_records_or_replaces_a_decision(as_user):
    """Décisions du comité (0.5.3) : inscrites dès la saisie par qui tient le comité et fait
    avancer le projet ; une responsable de projet ne les inscrit ni ne les remplace (route citée :
    POST /api/committees/{committee_id}/decisions)."""
    sophie = as_user("Sophie Garnier")
    m365 = pid(sophie, "Messagerie et agendas")
    body = {"title": "Revue", "held_on": "2026-12-01", "project_ids": [m365]}
    made = sophie.post("/api/committees", json=body).json()
    url = f"/api/committees/{made['id']}/decisions"
    out = sophie.post(url, json={"project_id": m365, "text": "Lancer la migration"}).json()
    first = out["decisions"][0]["id"]
    julie = as_user("Julie Bernard")
    replace = {"project_id": m365, "text": "Autre", "replaces_id": first}
    assert julie.post(url, json={"project_id": m365, "text": "Autre"}).status_code == 403
    assert julie.post(url, json=replace).status_code == 403


def test_only_its_recipient_gives_a_ruling_in_session(as_user):
    """Rendre l'arbitrage en séance (0.5.3) : seule sa destinataire le voit à rendre (`mine`),
    qu'elle présente ou suive la séance ; les autres le voient en attente, et la route de réponse
    garde sa règle (routes citées : GET /api/committees/{committee_id},
    POST /api/arbitrations/{arbitration_id}/answer)."""
    sophie = as_user("Sophie Garnier")
    m365 = pid(sophie, "Messagerie et agendas")
    julie = as_user("Julie Bernard")
    recipients = julie.get(f"/api/projects/{m365}/arbitrations/recipients").json()
    marc_id = next(p["id"] for p in recipients if p["name"] == "Marc Lefèvre")
    asked = {
        "recipient_id": marc_id,
        "question": "Décaler la généralisation ?",
        "options": [{"label": "Décaler"}, {"label": "Maintenir"}],
        "due_date": "2026-12-20",
    }
    arbitration = julie.post(f"/api/projects/{m365}/arbitrations", json=asked)
    assert arbitration.status_code == 201, arbitration.text
    aid = arbitration.json()["id"]
    body = {"title": "Revue", "held_on": "2026-12-01", "project_ids": [m365]}
    made = as_user("Sophie Garnier").post("/api/committees", json=body).json()

    def pending(name):
        got = as_user(name).get(f"/api/committees/{made['id']}").json()
        line = next(x for x in got["lines"] if x["id"] == m365)
        return next((p for p in line["pending"] if p["id"] == aid), None)

    assert not pending("Sophie Garnier")["mine"]
    marc = pending("Marc Lefèvre")
    assert marc["mine"] and marc["options"] == ["Décaler", "Maintenir"]
    answer = {"outcome": "decided", "option": 1}
    url = f"/api/arbitrations/{aid}/answer"
    assert as_user("Sophie Garnier").post(url, json=answer).status_code == 403
    assert as_user("Marc Lefèvre").post(url, json=answer).status_code == 200
    assert pending("Marc Lefèvre") is None
