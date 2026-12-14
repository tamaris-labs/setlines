"""Droits du calendrier ouvré et des modèles de planning (0.3.1, P15 et A3), profil par profil."""


def _project(client, name):
    def walk(projects):
        for p in projects:
            yield p
            yield from walk(p["children"])

    return next(p for p in walk(client.get("/api/projects").json()) if p["name"] == name)


def test_work_calendar_routes_by_profile(as_user, client):
    """Le calendrier se lit par toute personne connectée, il se règle par l'administration."""
    body = {"region": "alsace-moselle", "days_off": ["2027-05-07"]}
    expected = {
        "Julie Bernard": 403,
        "Thomas Roux": 403,
        "Nadia Haddad": 403,
        "Karim Benali": 403,
        "Paul Mercier": 403,
        "Sophie Garnier": 200,
    }
    for name, put in expected.items():
        person = as_user(name)
        assert person.get("/api/work-calendar").status_code == 200, name
        assert person.put("/api/admin/work-calendar", json=body).status_code == put, name
    assert as_user("Julie Bernard").get("/api/work-calendar").json()["region"] == "alsace-moselle"
    assert client.get("/api/work-calendar").status_code == 200


def test_plan_template_routes_by_profile(as_user, client):
    """Enregistrer un modèle : qui modifie le planning du projet ; le lire : les membres ;
    le supprimer : son auteur ou l'administration."""
    pid = _project(client, "Cuisine centrale")["id"]
    saved = {}
    for name in ("Sophie Garnier", "Julie Bernard", "Thomas Roux", "Nadia Haddad", "Karim Benali"):
        person = as_user(name)
        plan = person.get(f"/api/projects/{pid}/plan")
        if plan.status_code == 404:
            expected = 404
        else:
            expected = 201 if plan.json()["access"]["can_edit"] else 403
        r = person.post(f"/api/projects/{pid}/plan-template", json={"name": f"Modèle {name}"})
        assert r.status_code == expected, (name, r.text)
        if expected == 201:
            saved[name] = r.json()["id"]
    assert saved, "au moins une personne enregistre un modèle"
    author, mine = next(iter(saved.items()))
    # Les membres lisent la liste ; un prestataire n'en voit aucune
    assert len(as_user("Thomas Roux").get("/api/plan-templates").json()) == len(saved)
    assert as_user("Karim Benali").get("/api/plan-templates").json() == []
    # Ni l'auteur ni l'administration : pas de suppression ; un prestataire : introuvable
    for name in ("Thomas Roux", "Nadia Haddad"):
        if name != author:
            assert as_user(name).delete(f"/api/plan-templates/{mine}").status_code == 403, name
    assert as_user("Karim Benali").delete(f"/api/plan-templates/{mine}").status_code == 404
    assert as_user(author).delete(f"/api/plan-templates/{mine}").status_code == 204
    for rest in saved.values():
        if rest != mine:
            gone = as_user("Sophie Garnier").delete(f"/api/plan-templates/{rest}")
            assert gone.status_code == 204
    assert client.get("/api/plan-templates").json() == []
    assert client.delete(f"/api/plan-templates/{mine}").status_code == 404


def test_a_confidential_project_never_becomes_a_template(as_user, client):
    """Vérification 0.3.1 : un modèle se lit par tous les membres ; tiré d'un projet confidentiel,
    il dévoilerait ses tâches à qui ne doit pas le voir. Refusé, même à son responsable."""
    antoine = as_user("Antoine Pagès")  # responsable du projet confidentiel
    pid = _project(antoine, "Requalification de l'avenue")["id"]
    r = antoine.post(f"/api/projects/{pid}/plan-template", json={"name": "Modèle secret"})
    assert r.status_code == 409, r.text
    assert as_user("Thomas Roux").get("/api/plan-templates").json() == []
