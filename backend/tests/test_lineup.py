"""Demandes (lot L6b) : dépôt, instruction, notation, décision, projet, droits."""

import uuid

from sqlalchemy import select

from app.models import Project, Request, RequestCriterion
from app.requests.lineup import score_of
from demo.seed import ORIGINS, seed_demo


def titles(client):
    response = client.get("/api/requests")
    assert response.status_code == 200, response.text
    return {r["title"]: r for r in response.json()}


def options(client):
    return client.get("/api/requests/options").json()


def pick(items, name):
    return next(x["id"] for x in items if x["name"] == name)


def test_score_is_a_weighted_mean_on_rated_criteria():
    a = RequestCriterion(id=uuid.uuid4(), name="a", weight=3, active=True)
    b = RequestCriterion(id=uuid.uuid4(), name="b", weight=1, active=True)
    off = RequestCriterion(id=uuid.uuid4(), name="c", weight=5, active=False)
    assert score_of({}, [a, b]) == (None, 0)
    assert score_of({a.id: 5, b.id: 1}, [a, b]) == (80, 2)  # (15 + 1) / 20
    assert score_of({a.id: 4}, [a, b]) == (80, 1)  # seuls les critères notés comptent
    assert score_of({a.id: 5, off.id: 0}, [a, b, off]) == (100, 1)  # critère désactivé ignoré


def test_direction_sees_every_request(client):
    rows = titles(client)
    assert len(rows) == 9  # six demandes en cours, trois devenues projets (dont l'intranet, lot DD)
    servers = rows["Climatisation de la salle serveurs"]
    # Poids 3, 3, 2, 2, 1 ; notes 3, 5, 3, 5, 4 : 44 / 55
    assert servers["score"] == 80 and servers["scored"] == 5 and servers["can_instruct"]
    assert rows["Végétalisation des cours d'école"]["score"] is None
    assert options(client)["can_configure"] and options(client)["instructs"]


def test_a_reader_submits_and_sees_only_her_requests(client, as_user):
    as_user("Nadia Haddad")
    opts = options(client)
    assert not opts["instructs"] and not opts["can_configure"]
    assert set(titles(client)) == {
        "Application de signalement sur la voirie",
        "Gestion des salles municipales",
        "Un intranet pour informer les agents",  # devenue projet (lot DD)
    }
    created = client.post(
        "/api/requests",
        json={
            "title": "Affichage dynamique en mairie",
            "need": "Remplacer les panneaux papier de l'accueil par des écrans tenus à jour.",
            "portfolio_id": pick(opts["portfolios"], "Numérique 2027"),
            "urgency": "low",
        },
    )
    assert created.status_code == 201, created.text
    body = created.json()
    assert body["number"] == 10 and body["status"] == "submitted" and body["mine"]
    assert body["can_edit"] and body["can_withdraw"] and not body["can_instruct"]
    # Le demandeur corrige tant que la demande est déposée, mais n'estime pas
    rid = body["id"]
    assert (
        client.patch(f"/api/requests/{rid}", json={"title": "Écrans d'accueil"}).status_code == 200
    )
    assert client.patch(f"/api/requests/{rid}", json={"estimate_budget": 10}).status_code == 403
    assert client.put(f"/api/requests/{rid}/scores", json={}).status_code == 403
    others = client.get("/api/requests").json()
    assert all(r["mine"] for r in others)


def test_a_request_of_someone_else_is_not_found(client, as_user):
    servers = titles(client)["Climatisation de la salle serveurs"]["id"]
    as_user("Nadia Haddad")
    assert client.get(f"/api/requests/{servers}").status_code == 404
    assert (
        client.post(f"/api/requests/{servers}/comments", json={"comment": "?"}).status_code == 404
    )


def test_a_pilot_instructs_his_direction_only(client, as_user):
    as_user("Marc Lefèvre")
    rows = titles(client)
    assert set(rows) == {
        "Application de signalement sur la voirie",
        "Végétalisation des cours d'école",
        "Bornes de recharge pour véhicules électriques",
    }
    assert options(client)["instructs"]
    yard = rows["Végétalisation des cours d'école"]["id"]
    crit = options(client)["criteria"]
    rated = client.put(f"/api/requests/{yard}/scores", json={crit[0]["id"]: 5, crit[1]["id"]: 4})
    assert rated.status_code == 200, rated.text
    # Sans échéance, la demande reste à compléter : la noter ne l'instruit pas (P2, 0.6.5)
    assert rated.json()["status"] == "submitted" and rated.json()["missing"] == ["Échéance"]
    review = client.post(f"/api/requests/{yard}/status", json={"status": "review"})
    assert review.status_code == 422 and "échéance" in review.json()["detail"]
    client.patch(f"/api/requests/{yard}", json={"desired_date": "2028-06-01"})
    rated = client.put(f"/api/requests/{yard}/scores", json={crit[0]["id"]: 5, crit[1]["id"]: 4})
    assert rated.json()["status"] == "review"  # noter commence l'instruction
    assert rated.json()["missing"] == []
    assert rated.json()["score"] == round(100 * (3 * 5 + 3 * 4) / (5 * 6))
    assert client.put(f"/api/requests/{yard}/scores", json={crit[0]["id"]: 6}).status_code == 422
    estimate = client.patch(
        f"/api/requests/{yard}",
        json={"estimate_budget": 240000, "estimate_days_per_month": 12, "estimate_months": 6},
    )
    assert estimate.status_code == 200
    assert estimate.json()["estimate_months"] == 6


def test_a_project_manager_does_not_instruct(client, as_user):
    as_user("Julie Bernard")
    rows = titles(client)
    # les siennes, dont celle devenue son projet
    assert set(rows) == {
        "Billetterie en ligne du centre culturel",
        "Remplacer la messagerie historique",
    }
    assert not rows["Billetterie en ligne du centre culturel"]["can_instruct"]
    assert not options(client)["instructs"]


def test_externals_have_no_access(client, as_user, anonymous):
    as_user("Karim Benali")
    assert client.get("/api/requests").status_code == 403
    assert client.post("/api/requests", json={"title": "abc", "need": "x" * 20}).status_code == 403
    as_user("Paul Mercier")
    assert client.get("/api/requests/options").status_code == 403


def test_requests_need_a_session(anonymous):
    assert anonymous.get("/api/requests").status_code == 401


def test_decisions_are_explained_and_withdrawal_is_for_the_requester(client, as_user):
    rows = titles(client)
    voirie = rows["Application de signalement sur la voirie"]["id"]
    # Refuser ou mettre en attente demande une explication
    assert (
        client.post(f"/api/requests/{voirie}/status", json={"status": "rejected"}).status_code
        == 422
    )
    held = client.post(
        f"/api/requests/{voirie}/status",
        json={"status": "on_hold", "comment": "Attendre le budget 2028"},
    )
    assert held.status_code == 200
    assert held.json()["decision_note"] == "Attendre le budget 2028"
    assert held.json()["events"][-1]["comment"] == "Attendre le budget 2028"
    # L'instructeur ne retire pas une demande ; le demandeur ne décide pas
    assert (
        client.post(f"/api/requests/{voirie}/status", json={"status": "withdrawn"}).status_code
        == 403
    )
    as_user("Nadia Haddad")
    assert (
        client.post(f"/api/requests/{voirie}/status", json={"status": "accepted"}).status_code
        == 403
    )
    out = client.post(f"/api/requests/{voirie}/status", json={"status": "withdrawn"})
    assert out.status_code == 200 and out.json()["status"] == "withdrawn"
    assert not out.json()["can_edit"] and not out.json()["can_withdraw"]


def test_accepting_needs_a_portfolio(client):
    ticket = titles(client)["Billetterie en ligne du centre culturel"]["id"]
    response = client.post(f"/api/requests/{ticket}/status", json={"status": "accepted"})
    assert response.status_code == 422


def test_an_accepted_request_becomes_a_project_followed_by_its_requester(client, as_user):
    rooms = titles(client)["Gestion des salles municipales"]
    assert rooms["status"] == "accepted" and rooms["project_id"] is None
    detail = client.get(f"/api/requests/{rooms['id']}").json()
    assert detail["can_create_project"]
    made = client.post(
        f"/api/requests/{rooms['id']}/project",
        json={"template_id": "simple", "start_date": "2027-01-04"},
    )
    assert made.status_code == 201, made.text
    project = made.json()
    assert project["name"] == "Gestion des salles municipales"
    assert project["budget_planned"] == 60000
    again = client.get(f"/api/requests/{rooms['id']}").json()
    assert again["project_id"] == project["id"] and not again["can_create_project"]
    assert again["events"][-1]["comment"].startswith("Projet créé")
    assert (
        client.post(
            f"/api/requests/{rooms['id']}/project",
            json={"template_id": "simple", "start_date": "2027-01-04"},
        ).status_code
        == 409
    )
    # D10 : la demandeuse en est le référent métier et la commanditaire : elle écrit dans les
    # échanges et garde la vue du budget qu'elle voyait sur sa demande
    as_user("Nadia Haddad")
    seen = client.get(f"/api/projects/{project['id']}")
    assert seen.status_code == 200 and seen.json()["access"]["role"] == "contributor"
    assert seen.json()["budget_planned"] == 60000
    assert seen.json()["sponsor_name"] == "Nadia Haddad"
    said = client.post(f"/api/threads/project/{project['id']}/comments", json={"body": "Merci"})
    assert said.status_code == 201, said.text
    # N41 : le serveur la désigne référente métier (fiche et équipage), la notification le dit
    assert seen.json()["access"]["business_referent"] is True
    crew = client.get(f"/api/projects/{project['id']}/crew")
    if crew.status_code == 200:
        flagged = [m for m in crew.json()["members"] if m["business_referent"]]
        assert [m["user"]["name"] for m in flagged] == ["Nadia Haddad"]
    told = [
        i["body"]
        for i in client.get("/api/notifications").json()["items"]
        if "le projet est créé" in i["title"]
    ]
    assert told and "référent métier" in told[0] and "lisez son budget" in told[0]
    # Ni le responsable ni le pilote ne sont « référents métier »
    as_user("Sophie Garnier")
    assert (
        client.get(f"/api/projects/{project['id']}").json()["access"]["business_referent"] is False
    )


def test_the_instructor_picks_the_manager_of_a_request_project(client, as_user):
    """D10 : l'instructeur choisit le responsable ; le demandeur peut rester simple lecteur."""
    rooms = titles(client)["Gestion des salles municipales"]
    people = {p["name"]: p["id"] for p in client.get("/api/directory").json()["people"]}
    url = f"/api/requests/{rooms['id']}/project"
    base = {"template_id": "simple", "start_date": "2027-01-04"}
    if "Karim Benali" in people:  # prestataire
        refused = client.post(url, json={**base, "manager_id": people["Karim Benali"]})
        assert refused.status_code == 422
    body = {
        **base,
        "manager_id": people["Julie Bernard"],
        "requester_role": "reader",
        "requester_sponsor": False,
    }
    made = client.post(url, json=body)
    assert made.status_code == 201, made.text
    pid = made.json()["id"]
    assert made.json()["manager"] == "Julie Bernard"
    as_user("Julie Bernard")
    assert client.get(f"/api/projects/{pid}").json()["access"]["can_edit"]
    as_user("Nadia Haddad")
    seen = client.get(f"/api/projects/{pid}").json()
    assert seen["access"]["role"] == "reader" and seen["budget_planned"] is None
    assert seen["access"]["business_referent"] is False


def test_only_a_submitted_request_becomes_a_project(client):
    servers = titles(client)["Climatisation de la salle serveurs"]["id"]
    response = client.post(
        f"/api/requests/{servers}/project",
        json={"template_id": "simple", "start_date": "2027-01-04"},
    )
    assert response.status_code == 409


def test_criteria_are_set_by_the_admin_and_keep_scores(client, as_user):
    crit = options(client)["criteria"]
    body = [{**c, "weight": 1} for c in crit[:3]] + [
        {"name": "Mutualisation", "weight": 2, "description": "Plusieurs services concernés"}
    ]
    saved = client.put("/api/requests/criteria", json=body)
    assert saved.status_code == 200, saved.text
    assert [c["name"] for c in saved.json()][-1] == "Mutualisation" and len(saved.json()) == 4
    servers = titles(client)["Climatisation de la salle serveurs"]
    # Notes conservées sur les trois critères gardés (3, 5, 3), poids 1 : 11 / 15
    assert servers["scored"] == 3 and servers["score"] == round(100 * 11 / 15)
    as_user("Marc Lefèvre")
    assert client.put("/api/requests/criteria", json=body).status_code == 403


def test_origins_reach_a_demo_that_already_has_a_linked_request(db):
    # Retour de la rc.5 (#93) : une demande rattachée à un projet par ailleurs privait une
    # démonstration déjà en place de ses demandes d'origine
    origins = {origin[2] for origin in ORIGINS}
    with db() as session:
        for request in session.scalars(select(Request)):
            if request.title in origins:
                session.delete(request)
        project = session.scalar(select(Project).where(Project.name == "Portail citoyen"))
        session.add(
            Request(
                tenant_id=project.tenant_id,
                number=999,
                title="AUDIT 30-10 accès simplifié aux services",
                need="Rattachée à un projet avant le redémarrage.",
                requester_name="Sophie Garnier",
                project_id=project.id,
            )
        )
        session.commit()

    def seeded():
        with db() as session:
            rows = session.execute(
                select(Request.title, Project.name)
                .join(Project, Request.project_id == Project.id)
                .where(Request.title.in_(origins))
            )
            return sorted(tuple(row) for row in rows)

    expected = sorted((origin[2], origin[0]) for origin in ORIGINS)
    with db() as session:
        seed_demo(session)
    assert seeded() == expected
    # Un redémarrage de plus ne les recrée pas
    with db() as session:
        seed_demo(session)
    assert seeded() == expected


def test_an_invalid_estimate_keeps_the_saved_one(client):
    """Audit rc.17, U03 et U04 : une valeur non finie est refusée, l'estimation reste intacte."""
    yard = titles(client)["Végétalisation des cours d'école"]
    url = f"/api/requests/{yard['id']}"
    saved = client.patch(url, json={"estimate_budget": 12500, "estimate_days_per_month": 2.5})
    assert saved.status_code == 200, saved.text
    for bad in ('{"estimate_days_per_month": NaN}', '{"estimate_budget": Infinity}'):
        sent = client.patch(url, content=bad, headers={"content-type": "application/json"})
        assert sent.status_code == 422, bad
    wrong = ({"estimate_days_per_month": "abc"}, {"estimate_months": 2.5}, {"estimate_budget": -1})
    for bad in wrong:
        assert client.patch(url, json=bad).status_code == 422, bad
    again = client.get(url).json()
    assert again["estimate_budget"] == 12500  # pas arrondi à 13 000
    assert again["estimate_days_per_month"] == 2.5
    # Modifier la durée seule ne touche ni le budget ni la charge
    assert client.patch(url, json={"estimate_months": 3}).status_code == 200
    again = client.get(url).json()
    assert (again["estimate_budget"], again["estimate_days_per_month"]) == (12500, 2.5)


def test_the_requester_sees_who_instructs_her_request(client, as_user):
    """E20 : « Où en est ma demande » : le demandeur voit qui instruit, tant que rien n'est
    décidé ; sans portefeuille, c'est la direction."""
    as_user("Nadia Haddad")
    opts = options(client)
    created = client.post(
        "/api/requests",
        json={
            "title": "Bornes de prêt à la médiathèque",
            "need": "Que les usagers empruntent seuls.",
            "portfolio_id": pick(opts["portfolios"], "Numérique 2027"),
            "urgency": "normal",
        },
    ).json()
    mine = client.get(f"/api/requests/{created['id']}").json()
    assert mine["instructed_by"]
    assert "Nadia Haddad" not in mine["instructed_by"]
    loose = client.post(
        "/api/requests",
        json={"title": "Sans portefeuille", "need": "À orienter.", "urgency": "normal"},
    ).json()
    assert client.get(f"/api/requests/{loose['id']}").json()["instructed_by_direction"]


def test_the_project_made_from_a_request_takes_its_documents_and_decision(
    client, as_user, settings, tmp_path
):
    """0.1.12 (N42) : le projet créé n'est pas « vide » pour qui a déposé ses devis."""
    settings.storage_dir = str(tmp_path)
    rooms = titles(client)["Gestion des salles municipales"]
    up = client.post(
        f"/api/threads/request/{rooms['id']}/attachments",
        files={"file": ("devis.pdf", b"%PDF-1.4 devis", "application/pdf")},
    )
    assert up.status_code == 201, up.text
    made = client.post(
        f"/api/requests/{rooms['id']}/project",
        json={"template_id": "simple", "start_date": "2027-01-04"},
    )
    assert made.status_code == 201, made.text
    thread = client.get(f"/api/threads/project/{made.json()['id']}").json()
    mine = next(a for a in thread["attachments"] if a["filename"] == "devis.pdf")
    assert client.get(mine["url"]).content == b"%PDF-1.4 devis"
    # La demande garde son propre exemplaire
    origin = client.get(f"/api/threads/request/{rooms['id']}").json()
    assert "devis.pdf" in [a["filename"] for a in origin["attachments"]]


def test_a_requester_reads_the_usual_delay_and_nobody_else(client, as_user):
    """0.1.12 (N42) : un nombre de jours, jamais le contenu des demandes des autres."""
    as_user("Nadia Haddad")
    opts = options(client)
    created = client.post(
        "/api/requests",
        json={
            "title": "Un écran de plus",
            "need": "Afficher les horaires à l'accueil du public.",
            "portfolio_id": pick(opts["portfolios"], "Numérique 2027"),
            "urgency": "normal",
        },
    ).json()
    delay = client.get(f"/api/requests/{created['id']}").json()["typical_delay_days"]
    assert delay is None or (isinstance(delay, int) and delay >= 0)
    as_user("Sophie Garnier")
    assert client.get(f"/api/requests/{created['id']}").json()["typical_delay_days"] is None


def test_an_incomplete_request_on_hold_stays_blocked(client):
    """P2 (0.6.5) : remise en instruction ou acceptée depuis « en attente », une demande
    incomplète reste refusée."""
    yard = titles(client)["Végétalisation des cours d'école"]["id"]
    held = client.post(
        f"/api/requests/{yard}/status", json={"status": "on_hold", "comment": "Budget 2028"}
    )
    assert held.status_code == 200 and held.json()["missing"] == []
    for target in ("review", "arbitration", "accepted"):
        out = client.post(f"/api/requests/{yard}/status", json={"status": target})
        assert out.status_code == 422, target
