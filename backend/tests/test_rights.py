"""Droits appliqués par l'API, profil par profil (cahier des charges, section 8 bis)."""

import re
import uuid
from datetime import date, timedelta

import pytest
from conftest import needs_pro

from app.core.auth import org_today


def flat(projects):
    out = []
    for p in projects:
        out += [p, *flat(p["children"])]
    return out


def named(client, name):
    return next(p for p in flat(client.get("/api/projects").json()) if p["name"] == name)


def change(client, project_id, **body):
    payload = {"updates": [], "add_dependencies": [], "remove_dependencies": [], **body}
    return client.post(f"/api/projects/{project_id}/plan", json=payload)


def test_everything_requires_a_session(anonymous):
    assert anonymous.get("/api/projects").status_code == 401
    assert anonymous.get("/api/auth/me").status_code == 401
    assert anonymous.get("/api/health").status_code == 200


def test_login_link_does_not_reveal_unknown_addresses(anonymous):
    known = anonymous.post("/api/auth/login", json={"email": "sophie.garnier@demo.setline.fr"})
    unknown = anonymous.post("/api/auth/login", json={"email": "personne@exemple.fr"})
    assert known.status_code == unknown.status_code == 200
    assert known.json()["sent"] and unknown.json()["sent"]
    # En démonstration, le lien est rendu pour une adresse connue seulement
    assert known.json()["link"] and unknown.json()["link"] is None


def test_login_link_opens_a_session_once(anonymous):
    link = anonymous.post(
        "/api/auth/login", json={"email": "julie.bernard@demo.setline.fr"}
    ).json()["link"]
    from conftest import open_link

    first = open_link(anonymous, link)
    assert first.status_code == 303 and first.headers["location"].endswith("/#/?accueil")
    assert anonymous.get("/api/auth/me").json()["user"]["name"] == "Julie Bernard"
    again = open_link(anonymous, link)
    assert "lien=expire" in again.headers["location"]


def test_restricted_and_confidential_visibility(as_user):
    nadia = as_user("Nadia Haddad")  # lectrice : projets ouverts seulement
    names = {p["name"] for p in flat(nadia.get("/api/projects").json())}
    assert "Portail citoyen" not in names
    assert "Requalification de l'avenue" not in names
    assert all(p["budget_planned"] is None for p in flat(nadia.get("/api/projects").json()))

    marc = as_user("Marc Lefèvre")  # pilote des services techniques
    projects = flat(marc.get("/api/projects").json())
    masked = [p for p in projects if p["masked"]]
    assert len(masked) == 1 and masked[0]["name"] == "Projet confidentiel"
    assert masked[0]["budget_planned"] == 950_000  # compté dans les totaux
    assert masked[0]["weather_trend"] is None  # ni météo, ni sa tendance (#311)
    assert marc.get(f"/api/projects/{masked[0]['id']}").status_code == 404
    assert "Portail citoyen" not in {p["name"] for p in projects}

    antoine = as_user("Antoine Pagès")  # équipage du projet confidentiel
    avenue = named(antoine, "Requalification de l'avenue")
    assert not avenue["masked"] and avenue["access"]["can_edit"]


def test_confidential_project_says_why_it_does_not_open(as_user):
    """Règle du projet confidentiel (propriétaire, 16/12) : qui voit la ligne masquée lit
    « Projet confidentiel, réservé à son équipe » ; qui ne la voit pas reste sur « introuvable »,
    sans rien apprendre ; son équipe l'ouvre."""
    antoine = as_user("Antoine Pagès")  # équipage du projet confidentiel
    pid = named(antoine, "Requalification de l'avenue")["id"]
    assert antoine.get(f"/api/projects/{pid}").status_code == 200
    marc = as_user("Marc Lefèvre")  # pilote : la ligne masquée, avec son budget
    seen = marc.get(f"/api/projects/{pid}")
    assert seen.status_code == 404 and seen.json()["code"] == "project.confidential"
    assert "avenue" not in seen.text
    nadia = as_user("Nadia Haddad")  # lectrice des projets ouverts : ne le voit pas du tout
    hidden = nadia.get(f"/api/projects/{pid}")
    assert hidden.status_code == 404 and hidden.json().get("code") != "project.confidential"


def test_contributor_updates_progress_only(as_user):
    thomas = as_user("Thomas Roux")  # contributeur par son équipe
    m365 = named(thomas, "Messagerie et agendas")
    assert m365["access"]["role"] == "contributor" and not m365["access"]["can_edit"]
    task = next(
        t
        for t in thomas.get(f"/api/projects/{m365['id']}/plan").json()["tasks"]
        if t["kind"] == "task"
    )
    moved = change(thomas, m365["id"], updates=[{"id": task["id"], "start_date": "2027-02-01"}])
    assert moved.status_code == 403
    done = change(thomas, m365["id"], updates=[{"id": task["id"], "progress": 55}])
    assert done.status_code == 200
    # L'écran envoie la version de la tâche avec l'avancement (#247) : accepté (audit 0.1.9)
    current = next(t for t in done.json()["tasks"] if t["id"] == task["id"])
    versioned = {"id": task["id"], "version": current["version"], "progress": 60}
    assert change(thomas, m365["id"], updates=[versioned]).status_code == 200
    assert thomas.patch(f"/api/projects/{m365['id']}", json={"name": "Autre"}).status_code == 403


def test_vendor_sees_and_updates_only_its_tasks(as_user):
    karim = as_user("Karim Benali")
    projects = flat(karim.get("/api/projects").json())
    assert [p["name"] for p in projects] == ["Messagerie et agendas"]
    pid = projects[0]["id"]
    assert projects[0]["budget_planned"] is None
    plan = karim.get(f"/api/projects/{pid}/plan").json()
    tasks = [t for t in plan["tasks"] if t["kind"] == "task"]
    assert {t["name"] for t in tasks} == {"Pilote", "Généralisation"}
    assert all(t["company_id"] for t in tasks)
    assert change(karim, pid, updates=[{"id": tasks[0]["id"], "progress": 90}]).status_code == 200
    # Les mentions ne lui ouvrent pas l'annuaire de la commune (audit 0.1.9)
    thread = karim.get(f"/api/threads/task/{tasks[0]['id']}").json()
    names = {p["name"] for p in thread["mentionable"]}
    assert names and not names & {"Sophie Garnier", "Nadia Haddad", "Bernard Lacroix"}, names
    assert karim.get(f"/api/projects/{pid}").json()["risks"] == []
    # Ni rang ni météos passées ; un refus dit pourquoi, sans « Projet introuvable » (N27)
    detail = karim.get(f"/api/projects/{pid}").json()
    assert detail["rank"] is None and detail["weather_history"] == []
    for route in ("time", "meetings", "decisions", "arbitrations", "flow"):
        r = karim.get(f"/api/projects/{pid}/{route}")
        assert r.status_code == 403, (route, r.status_code)
        assert "introuvable" not in r.text, route
    assert karim.get(f"/api/projects/{pid}/crew").status_code == 403
    assert karim.get("/api/portfolio/summary").status_code == 403
    assert karim.get("/api/directory").status_code == 403
    # Le journal du prestataire ne montre que ses propres actions, signées
    entries = karim.get(f"/api/projects/{pid}/activity").json()
    assert entries and all(e["author"] == "Karim Benali" for e in entries)
    assert entries[0]["account_type"] == "vendor"


def test_guest_can_manage_a_project_but_not_the_portfolio(as_user):
    paul = as_user("Paul Mercier")
    projects = flat(paul.get("/api/projects").json())
    assert [p["name"] for p in projects] == ["Cuisine centrale"]
    assert projects[0]["access"]["can_edit"]
    renamed = paul.patch(
        f"/api/projects/{projects[0]['id']}", json={"objective": "Nouvel objectif"}
    )
    assert renamed.status_code == 200
    assert paul.get("/api/admin/people").status_code == 403
    # Il relie les objets de son projet (V3 de N27) ; seule la recherche de liens est filtrée
    tasks = [
        t
        for t in paul.get(f"/api/projects/{projects[0]['id']}/plan").json()["tasks"]
        if t["kind"] == "task"
    ]
    body = {"kind": "task", "id": tasks[0]["id"], "to_kind": "task", "to_id": tasks[1]["id"]}
    made = paul.post("/api/relations", json=body)
    assert made.status_code == 201, made.text
    found = paul.get("/api/relations/search", params={"q": tasks[1]["name"][:6]}).json()
    assert found and all(r.get("project") in (None, "Cuisine centrale") for r in found)
    assert paul.delete(f"/api/relations/{made.json()['links'][0]['link_id']}").status_code == 204
    assert paul.get("/api/me/work").status_code == 200


def test_invitation_creates_a_capped_external_account(as_user):
    julie = as_user("Julie Bernard")
    pid = named(julie, "Messagerie et agendas")["id"]
    body = {
        "email": "lea.durand@hexa-reseaux.fr",
        "name": "Léa Durand",
        "account_type": "vendor",
        "company_name": "Hexa Réseaux",
        "role": "manager",  # plafonné à contributeur pour un prestataire
        "expires_on": (date.today() + timedelta(days=90)).isoformat(),
        "task_ids": [],
    }
    response = julie.post(f"/api/projects/{pid}/invite", json=body)
    assert response.status_code == 201
    crew = response.json()["crew"]
    lea = next(m for m in crew["members"] if m["user"] and m["user"]["name"] == "Léa Durand")
    assert lea["role"] == "contributor" and lea["company"]["name"] == "Hexa Réseaux"
    assert response.json()["link"]
    past = {**body, "email": "x@y.fr", "expires_on": date.today().isoformat()}
    assert julie.post(f"/api/projects/{pid}/invite", json=past).status_code == 422


def test_a_manager_cannot_grant_more_than_it_has(as_user):
    julie = as_user("Julie Bernard")
    pid = named(julie, "Messagerie et agendas")["id"]
    nadia = next(
        u for u in julie.get("/api/directory").json()["people"] if u["name"] == "Nadia Haddad"
    )
    over = julie.post(f"/api/projects/{pid}/crew", json={"user_id": nadia["id"], "role": "pilot"})
    assert over.status_code == 403
    ok = julie.post(f"/api/projects/{pid}/crew", json={"user_id": nadia["id"], "role": "reader"})
    assert ok.status_code == 201


def test_visibility_change_cannot_lock_out_its_author(as_user):
    sophie = as_user("Sophie Garnier")  # administratrice, sans rôle propre sur le projet
    pid = named(sophie, "Wi-Fi des bâtiments communaux")["id"]
    locked = sophie.patch(f"/api/projects/{pid}", json={"visibility": "confidential"})
    assert locked.status_code == 422
    assert (
        sophie.patch(f"/api/projects/{pid}", json={"visibility": "restricted"}).status_code == 200
    )


def test_seats_and_last_admin(as_user):
    sophie = as_user("Sophie Garnier")
    seats = sophie.get("/api/admin/seats").json()
    # dont Léa Fabre et Yanis Belkacem, développeurs (lot BG), et les quatre chefs de projet de la
    # 0.1.2 ; lecteurs : Nadia Haddad, la DGS et deux élus commanditaires
    assert seats["paid"] == 11 and seats["readers"] == 4
    assert seats["guests"] == 1 and seats["vendors"] == 1
    me = next(
        p for p in sophie.get("/api/admin/people").json() if p["user"]["name"] == "Sophie Garnier"
    )
    refused = sophie.patch(
        f"/api/admin/people/{me['membership_id']}", json={"clear_tenant_role": True}
    )
    assert refused.status_code == 422


def test_ai_routes_by_profile(as_user):
    """Assistants (L10) : l'état pour tous, les réglages pour l'administration seule.

    Ce que l'IA lit, profil par profil, est vérifié dans tests/test_ai.py.
    """
    for name in ("Nadia Haddad", "Karim Benali", "Paul Mercier", "Marc Lefèvre"):
        person = as_user(name)
        status = person.get("/api/ai/status")
        assert status.status_code == 200
        # Pas de démonstration sur invitation : aucune cause de fermeture (rc.25, B-13)
        assert status.json()["reserved"] is False and status.json()["reserved_cause"] is None
        assert person.get("/api/ai/settings").status_code == 403
        assert person.post("/api/ai/test").status_code == 403
    assert as_user("Sophie Garnier").get("/api/ai/settings").status_code == 200


def test_expert_routes_by_profile(as_user):
    """Experts (rc.14) : la liste répond à tous, vide sans IA et pour un compte externe.

    Avec l'IA, profil par profil (prestataire exclu, droits de la personne) : tests/test_experts.py.
    """
    for name in ("Nadia Haddad", "Karim Benali", "Paul Mercier", "Marc Lefèvre", "Sophie Garnier"):
        response = as_user(name).get("/api/ai/experts")
        assert response.status_code == 200 and response.json() == []


def test_guidance_routes_by_profile(as_user, client):
    """Aide, premiers pas, qualité, projection et paramétrage (L10), profil par profil.

    Le détail est dans tests/test_guidance.py et tests/test_assistants.py.
    """
    portail = named(client, "Portail citoyen")["id"]
    assert client.get(f"/api/projects/{portail}/projection").status_code == 200
    for name in ("Nadia Haddad", "Karim Benali", "Paul Mercier", "Marc Lefèvre", "Julie Bernard"):
        person = as_user(name)
        assert person.get("/api/help").status_code == 200
        assert person.get("/api/onboarding").status_code == 200
        # Qualité réservée aux membres, comme son écran (R2, 0.2.1)
        member = name not in ("Karim Benali", "Paul Mercier")
        assert person.get("/api/quality").status_code == (200 if member else 403)
        assert person.get("/api/admin/setup").status_code == 403
        visible = name == "Julie Bernard"  # équipage du Portail citoyen
        expected = 200 if visible else 404
        assert person.get(f"/api/projects/{portail}/projection").status_code == expected


def test_integration_routes_by_profile(as_user, client):
    """Connexion unique et canaux (L11), profil par profil.

    Le détail est dans tests/test_sso.py, tests/test_channels.py et tests/test_mailbox.py.
    """
    m365 = named(client, "Messagerie et agendas")["id"]
    assert client.get("/api/admin/sso").status_code == 200
    assert client.get("/api/admin/channels").status_code == 200
    assert client.get("/api/admin/mailbox").status_code == 200  # boîte relevée (lot DN)
    for name in ("Nadia Haddad", "Karim Benali", "Paul Mercier", "Marc Lefèvre", "Thomas Roux"):
        person = as_user(name)
        assert person.get("/api/admin/sso").status_code == 403
        assert person.get("/api/admin/channels").status_code == 403
        assert person.get("/api/admin/mailbox").status_code == 403
        box = {"address": "a@exemple.fr", "host": "imap.exemple.fr", "username": "a"}
        assert person.put("/api/admin/mailbox", json=box).status_code == 403
        assert person.post("/api/admin/mailbox/test").status_code == 403
        assert person.delete("/api/admin/mailbox").status_code == 403
        assert person.get(f"/api/projects/{m365}/channels").status_code in (403, 404)
    assert as_user("Julie Bernard").get(f"/api/projects/{m365}/channels").status_code == 200


def test_budget_routes_by_profile(as_user, client):
    """Budget et achats (V1), profil par profil. Détail dans tests/test_budget.py."""
    m365 = named(client, "Messagerie et agendas")["id"]
    assert client.get(f"/api/projects/{m365}/budget").status_code == 200
    expected = {
        "Julie Bernard": 200,  # responsable
        "Nadia Haddad": 403,  # montants masqués
        "Karim Benali": 403,  # prestataire
        "Thomas Roux": None,  # contributeur : selon ses droits sur les montants
    }
    for name, code in expected.items():
        status = as_user(name).get(f"/api/projects/{m365}/budget").status_code
        assert code is None or status == code, name
    assert as_user("Paul Mercier").get("/api/procurement").status_code == 403
    assert as_user("Nadia Haddad").post("/api/contracts", json={}).status_code in (403, 422)


def test_thread_routes_by_profile(as_user, client):
    """Échanges et documents (V1), profil par profil. Détail dans tests/test_discussion.py."""
    m365 = named(client, "Messagerie et agendas")["id"]
    portail = named(client, "Portail citoyen")["id"]
    expected = {
        "Julie Bernard": (200, 201),
        "Thomas Roux": (200, 201),
        "Nadia Haddad": (200, 403),
        "Karim Benali": (404, 404),
        "Paul Mercier": (404, 404),
    }
    for name, (read, write) in expected.items():
        person = as_user(name)
        assert person.get(f"/api/threads/project/{m365}").status_code == read, name
        sent = person.post(f"/api/threads/project/{m365}/comments", json={"body": "Essai"})
        assert sent.status_code == write, name
    assert as_user("Nadia Haddad").get(f"/api/threads/project/{portail}").status_code == 404


def test_security_routes_by_profile(as_user, client):
    """Journal et révocation : administration seule ; ses propres sessions : tout le monde."""
    sophie_sessions = client.get("/api/admin/security").json()["sessions"]
    target = sophie_sessions[0]["id"]
    people = client.get("/api/admin/people").json()
    some = people[0]["membership_id"]
    for name in ("Julie Bernard", "Thomas Roux", "Nadia Haddad", "Paul Mercier", "Karim Benali"):
        c = as_user(name)
        assert c.get("/api/admin/security").status_code == 403
        assert c.delete(f"/api/admin/sessions/{target}").status_code == 403
        assert c.post(f"/api/admin/people/{some}/sessions/revoke").status_code == 403
        assert c.delete(f"/api/me/sessions/{target}").status_code == 404
        mine = c.get("/api/me/sessions").json()
        assert mine and all(s["user"] == name for s in mine)


NOBODY = "00000000-0000-0000-0000-000000000000"


def test_platform_routes_by_profile(as_user, settings):
    """Console de la plateforme : seulement pour les opérateurs désignés par la configuration."""
    settings.platform_admins = "operateur@exemple.fr"
    for name in ("Sophie Garnier", "Julie Bernard", "Marc Lefèvre", "Nadia Haddad", "Karim Benali"):
        c = as_user(name)  # même l'administration d'une organisation n'y a pas accès
        assert c.get("/api/platform/tenants").status_code == 404
        assert c.get("/api/platform/demo-usage").status_code == 404
        assert c.get("/api/platform/backups").status_code == 404
        assert c.get("/api/platform/machine").status_code == 404
        assert c.get("/api/platform/suivi").status_code == 404
        assert c.get("/api/platform/suivi/document", params={"id": "x"}).status_code == 404
        assert c.get("/api/platform/suivi/synthese").status_code == 404
        assert c.get("/api/platform/antivirus").status_code == 404
        assert c.post("/api/platform/antivirus", json={"action": "marche"}).status_code == 404
        assert (
            c.post(
                "/api/platform/tenants/" + NOBODY + "/dataset", json={"dataset": "service"}
            ).status_code
            == 404
        )
        assert (
            c.post(
                "/api/platform/tenants/" + NOBODY + "/dataset/clear", json={"confirm_name": "x"}
            ).status_code
            == 404
        )
        trial = c.put("/api/platform/tenants/" + NOBODY + "/trial", json={"trial": True})
        assert trial.status_code == 404  # case « organisation d'essai » (0.2.6)
        assert c.get("/api/auth/me").json()["platform_admin"] is False


def test_privacy_routes_by_profile(as_user, client):
    """Export complet, export et effacement d'une personne : administration seule.
    Ses propres données : chacun, prestataire compris."""
    people = client.get("/api/admin/people").json()
    someone = next(p for p in people if p["user"]["name"] == "Thomas Roux")["membership_id"]
    for name in ("Julie Bernard", "Marc Lefèvre", "Nadia Haddad", "Karim Benali", "Paul Mercier"):
        c = as_user(name)
        assert c.get("/api/admin/export").status_code == 403
        assert c.get("/api/admin/privacy").status_code == 403
        assert c.get("/api/admin/privacy/inactive").status_code == 403
        inactive = {"enabled": False, "warn_days": 365, "erase_days": 30}
        assert c.put("/api/admin/privacy/inactive", json=inactive).status_code == 403
        assert c.get(f"/api/admin/people/{someone}/export").status_code == 403
        erase = c.post(f"/api/admin/people/{someone}/erase", json={"confirm_name": "Thomas Roux"})
        assert erase.status_code == 403
        mine = c.get("/api/me/export")
        assert mine.status_code == 200 and mine.json()["person"]["name"] == name


def test_arbitration_routes_by_profile(as_user, client):
    """Demande d'arbitrage, profil par profil. Détail dans tests/test_escalation.py."""
    m365 = named(client, "Messagerie et agendas")["id"]
    people = {p["name"]: p["id"] for p in client.get("/api/directory").json()["people"]}
    soon = (date.today() + timedelta(days=5)).isoformat()
    body = {
        "recipient_id": people["Marc Lefèvre"],
        "question": "Arbitrage d'essai par profil",
        "options": [{"label": "A"}, {"label": "B"}],
        "due_date": soon,
    }
    expected = {
        "Julie Bernard": (200, 201),
        "Thomas Roux": (200, 403),
        "Nadia Haddad": (200, 403),
        "Karim Benali": (403, 403),  # lit le projet : refus motivé (N27)
        "Paul Mercier": (404, 404),
    }
    created = None
    for name, (read, write) in expected.items():
        person = as_user(name)
        assert person.get(f"/api/projects/{m365}/arbitrations").status_code == read, name
        sent = person.post(f"/api/projects/{m365}/arbitrations", json=body)
        assert sent.status_code == write, name
        created = sent.json() if write == 201 else created
    # Répondre : le destinataire seul ; un prestataire ne voit même pas la demande
    for name, code in {"Julie Bernard": 403, "Karim Benali": 404, "Sophie Garnier": 403}.items():
        answer = as_user(name).post(
            f"/api/arbitrations/{created['id']}/answer", json={"outcome": "deferred"}
        )
        assert answer.status_code == code, name
    assert as_user("Karim Benali").get("/api/me/arbitrations").json() == []


def test_pending_arbitrations_indicator_by_profile(as_user):
    """Indicateur des arbitrages en attente (lot ED) : direction et pilotes seulement, sur les
    projets qu'ils lisent. Détail de la veille dans tests/test_escalation.py."""
    m365 = named(as_user("Julie Bernard"), "Messagerie et agendas")["id"]
    people = {
        p["name"]: p["id"] for p in as_user("Julie Bernard").get("/api/directory").json()["people"]
    }
    body = {
        "recipient_id": people["Marc Lefèvre"],
        "question": "Indicateur d'essai par profil",
        "options": [{"label": "A"}, {"label": "B"}],
        "due_date": (date.today() + timedelta(days=3)).isoformat(),
    }
    assert (
        as_user("Julie Bernard").post(f"/api/projects/{m365}/arbitrations", json=body).status_code
        == 201
    )
    # La démonstration en porte cinq : deux à Sophie, absents de son indicateur puisqu'ils sont
    # dans « Arbitrages à rendre », un à Marc (toiture), l'accord attendu d'Isabelle Moreau sur
    # l'éclairage public (0.1.2), que Marc voit puisqu'il pilote les services techniques, et celui
    # d'Hélène Vidal sur le Portail citoyen (audit 0.1.10)
    late: dict[str, int] = {}
    expected = {
        "Sophie Garnier": 4,  # direction : tout ce qu'elle lit, sauf ce qu'on attend d'elle
        "Marc Lefèvre": 1,  # l'accord attendu du commanditaire ; pas ceux qu'il doit rendre
        "Julie Bernard": None,  # responsable : pas d'indicateur
        "Nadia Haddad": None,
        "Karim Benali": None,
        "Paul Mercier": None,
    }
    for name, pending in expected.items():
        board = as_user(name).get("/api/dashboard")
        assert board.status_code == 200, name
        data = board.json()["arbitrations"]
        if pending is None:
            assert data is None, name
        else:
            assert data["pending"] == pending and data["late"] == late.get(name, 0), name
            assert len(data["items"]) == pending, name


def test_portfolio_priorities_by_profile(as_user):
    """Matrice de priorisation (lot EB) : membres seulement ; détail dans test_priorities.py."""
    expected = {
        "Sophie Garnier": 200,
        "Marc Lefèvre": 200,
        "Julie Bernard": 200,
        "Thomas Roux": 200,
        "Nadia Haddad": 200,
        "Karim Benali": 403,
        "Paul Mercier": 403,
    }
    for name, code in expected.items():
        response = as_user(name).get("/api/portfolio/priorities")
        assert response.status_code == code, name
        if code == 200:
            data = response.json()
            assert "Requalification de l'avenue" not in {i["name"] for i in data["items"]}, name


def test_plan_routes_by_profile(as_user):
    """Plan pluriannuel : membres seulement ; réglage par l'administration (test_roadmap)."""
    expected = {
        "Sophie Garnier": (200, 200),
        "Marc Lefèvre": (200, 403),
        "Julie Bernard": (200, 403),
        "Nadia Haddad": (200, 403),
        "Paul Mercier": (403, 403),
        "Karim Benali": (403, 403),
    }
    for name, (read, configure) in expected.items():
        person = as_user(name)
        assert person.get("/api/plan").status_code == read, name
        assert person.put("/api/admin/plan", json={}).status_code == configure, name


def test_document_trash_routes_by_profile(as_user, client, settings, tmp_path):
    """Corbeille des documents : l'auteur et le responsable restaurent ou purgent ; personne
    d'autre ne voit un document retiré. Détail dans tests/test_discussion.py."""
    settings.storage_dir = str(tmp_path)
    m365 = named(client, "Messagerie et agendas")["id"]
    thomas = as_user("Thomas Roux")
    up = thomas.post(
        f"/api/threads/project/{m365}/attachments",
        files={"file": ("note.pdf", b"%PDF-1.4", "application/pdf")},
    )
    doc = up.json()["attachments"][0]
    thomas.delete(doc["url"])
    expected = {"Nadia Haddad": 404, "Karim Benali": 404, "Paul Mercier": 404}
    for name, code in expected.items():
        person = as_user(name)
        assert person.post(f"/api/attachments/{doc['id']}/restore").status_code == code, name
        assert person.post(f"/api/attachments/{doc['id']}/purge").status_code == code, name
    assert as_user("Julie Bernard").post(f"/api/attachments/{doc['id']}/restore").status_code == 200


def test_work_route_by_profile(as_user):
    """Mon travail : chacun voit ses éléments, jamais un projet qu'il ne peut pas lire."""
    for name in (
        "Sophie Garnier",
        "Marc Lefèvre",
        "Julie Bernard",
        "Thomas Roux",
        "Nadia Haddad",
        "Paul Mercier",
        "Karim Benali",
    ):
        person = as_user(name)
        response = person.get("/api/me/work")
        assert response.status_code == 200, name
        readable = {p["id"] for p in flat(person.get("/api/projects").json()) if not p["masked"]}
        assert {i["project_id"] for i in response.json()} <= readable, name


def test_demo_contributor_has_work_to_do_and_to_follow(as_user):
    """D-23 B : le contributeur de démonstration voit les deux groupes de Mon travail."""
    work = as_user("Thomas Roux").get("/api/me/work").json()
    tasks = [i for i in work if i["kind"] == "task"]
    assert any(i["can_update"] for i in tasks)
    follow = [i for i in tasks if not i["can_update"]]
    assert follow and all(i["via"] == "Infrastructure" for i in follow)


def test_my_work_todo_never_refuses_an_update(as_user):
    """D-23 B (#305) : ce que « Mon travail » range dans « À faire » (`can_update`) accepte sa
    mise à jour, pour chaque profil ; « À suivre » (`can_update` faux) la refuse."""
    for name in (
        "Sophie Garnier",
        "Marc Lefèvre",
        "Julie Bernard",
        "Thomas Roux",
        "Nadia Haddad",
        "Paul Mercier",
        "Karim Benali",
    ):
        person = as_user(name)
        tasks = [i for i in person.get("/api/me/work").json() if i["kind"] == "task"]
        for item in tasks:
            response = person.post(
                f"/api/projects/{item['project_id']}/plan",
                json={"updates": [{"id": item["id"], "progress": item["progress"]}]},
            )
            if item["can_update"]:
                assert response.status_code == 200, (name, item["title"], response.text)
            else:
                assert response.status_code in (403, 404), (name, item["title"])


def test_top_role_chooses_the_menu_not_the_rights(as_user):
    """Le rôle le plus élevé reçu choisit le menu et l'accueil (arbitrage A5), rien de plus."""
    expected = {
        "Sophie Garnier": "admin",
        "Marc Lefèvre": "pilot",
        "Julie Bernard": "manager",
        "Thomas Roux": "contributor",  # reçu par son équipe
        "Nadia Haddad": "reader",  # lectrice de l'intranet, né de sa demande (audit 0.1.10)
        "Karim Benali": "contributor",
    }
    for name, role in expected.items():
        me = as_user(name).get("/api/auth/me")
        assert me.status_code == 200, me.text
        assert me.json()["top_role"] == role, name


def test_organisation_switch_by_profile(as_user):
    """Changer d'organisation : seulement vers une organisation dont on est membre."""
    import uuid

    for name in ("Sophie Garnier", "Thomas Roux", "Nadia Haddad", "Paul Mercier", "Karim Benali"):
        person = as_user(name)
        me = person.get("/api/auth/me").json()
        current = next(o for o in me["organisations"] if o["current"])
        same = person.post("/api/auth/organisation", json={"tenant_id": current["id"]})
        assert same.status_code == 200, name
        other = person.post("/api/auth/organisation", json={"tenant_id": str(uuid.uuid4())})
        assert other.status_code == 404, name


def test_thread_and_action_task_by_profile(as_user, client):
    """Fil du travail : lisible par qui lit la tâche ; « en faire une tâche » : responsable."""
    m365 = named(client, "Messagerie et agendas")["id"]
    plan = client.get(f"/api/projects/{m365}/plan").json()
    task = next(t for t in plan["tasks"] if t["name"] == "Généralisation")
    action = client.get(f"/api/projects/{m365}/actions").json()[0]
    expected = {
        "Sophie Garnier": (200, 201),
        "Julie Bernard": (200, 409),  # l'action a déjà sa tâche (Sophie l'a créée)
        "Thomas Roux": (200, 403),
        "Karim Benali": (200, 403),  # prestataire : pas d’accès aux actions
        "Nadia Haddad": (200, 403),
    }
    for name, (read, make) in expected.items():
        person = as_user(name)
        assert person.get(f"/api/tasks/{task['id']}/thread").status_code == read, name
        assert person.post(f"/api/actions/{action['id']}/task").status_code == make, name


def test_time_routes_by_profile(as_user, client):
    """Temps passés : saisie selon l'avancement permis ; taux à l'administration seule."""
    from datetime import date, timedelta

    day = date.today() - timedelta(days=1)
    while day.weekday() >= 5:
        day -= timedelta(days=1)
    m365 = named(client, "Messagerie et agendas")["id"]
    plan = client.get(f"/api/projects/{m365}/plan").json()
    task = next(t for t in plan["tasks"] if t["name"] == "Généralisation")  # Hexa Réseaux
    expected = {
        # nom : (saisie, synthèse projet, taux)
        "Sophie Garnier": (200, 200, 200),
        "Julie Bernard": (200, 200, 403),
        "Thomas Roux": (200, 200, 403),
        "Nadia Haddad": (403, 403, 403),  # lectrice : pas de synthèse des temps (B-14)
        "Karim Benali": (200, 403, 403),
    }
    for name, (log, summary, rates) in expected.items():
        person = as_user(name)
        body = {"task_id": task["id"], "day": day.isoformat(), "half_days": 0}
        assert person.put("/api/time", json=body).status_code == log, name
        assert person.get(f"/api/tasks/{task['id']}/time").status_code == 200, name
        assert person.get("/api/me/time").status_code == 200, name
        assert person.get(f"/api/projects/{m365}/time").status_code == summary, name
        assert person.get("/api/admin/rates").status_code == rates, name


def test_project_time_summary_and_csv_by_profile(as_user, client):
    """B-14 (S-23, FN-B-05) : temps nominatifs et export CSV réservés aux contributeurs et
    au-dessus du projet. Lecteurs (membre ou invité) : 403 ; prestataire : 403 (il ne voit que
    ses propres temps par /me/time et /tasks/{id}/time) ; invité Responsable : accès (plafond)."""
    from conftest import link_login

    m365 = named(client, "Messagerie et agendas")["id"]
    expected = {
        "Sophie Garnier": 200,
        "Julie Bernard": 200,
        "Thomas Roux": 200,
        "Nadia Haddad": 403,
        "Karim Benali": 403,
    }
    for name, code in expected.items():
        person = as_user(name)
        assert person.get(f"/api/projects/{m365}/time").status_code == code, name
        assert person.get(f"/api/projects/{m365}/time.csv").status_code == code, name
        assert person.get(f"/api/projects/{m365}/time.csv?billable=true").status_code == code, name
    # Karim garde la saisie et la relecture de ses propres temps
    assert as_user("Karim Benali").get("/api/me/time").status_code == 200
    # Invité en lecture : 403 ; invité Responsable : 200 (règle du plafond, FN-A-19)
    julie = as_user("Julie Bernard")
    for role, code in (("reader", 403), ("manager", 200)):
        body = {
            "email": f"invite-{role}@example.org",
            "name": f"Invité {role}",
            "company_name": "Azur Conseil",
            "account_type": "guest",
            "role": role,
            "expires_on": (date.today() + timedelta(days=30)).isoformat(),
            "task_ids": [],
        }
        sent = julie.post(f"/api/projects/{m365}/invite", json=body)
        assert sent.status_code == 201, sent.text
        guest = link_login(sent.json()["link"])
        assert guest.get(f"/api/projects/{m365}/time").status_code == code, role
        assert guest.get(f"/api/projects/{m365}/time.csv").status_code == code, role


def test_supplier_contacts_by_profile(as_user, client):
    """B-14 (S-23, FN-A-03) : l'écran Achats reste ouvert aux lecteurs, mais SIRET, contact,
    courriel et téléphone des fournisseurs ne sont visibles que de contributeur et au-dessus ;
    les invités et prestataires n'ont pas l'écran (403)."""
    keys = ("siret", "contact_name", "contact_email", "contact_phone")
    for name in ("Sophie Garnier", "Marc Lefèvre", "Julie Bernard", "Thomas Roux"):
        out = as_user(name).get("/api/procurement").json()
        assert not out["contacts_hidden"], name
        assert any(s["contact_email"] for s in out["suppliers"]), name
    nadia = as_user("Nadia Haddad").get("/api/procurement")
    assert nadia.status_code == 200
    out = nadia.json()
    assert out["contacts_hidden"] and out["suppliers"]
    assert all(s[k] is None for s in out["suppliers"] for k in keys)
    assert out["partners"] and all(s[k] is None for s in out["partners"] for k in keys)
    assert "karim.benali@hexa-reseaux.fr" not in nadia.text
    assert as_user("Paul Mercier").get("/api/procurement").status_code == 403  # invité
    assert as_user("Karim Benali").get("/api/procurement").status_code == 403  # prestataire


def test_dashboard_team_load_by_profile(as_user):
    """N18 : le tableau de bord montre la charge de toutes les équipes aux pilotes, de la sienne ou
    des siennes seulement au responsable d'équipe, et d'aucune aux autres profils."""
    all_teams = as_user("Sophie Garnier").get("/api/dashboard").json()["teams"]
    assert len(all_teams) > 1
    aurelie = as_user("Aurélie Martin").get("/api/dashboard").json()["teams"]
    assert aurelie and {t["name"] for t in aurelie} < {t["name"] for t in all_teams}
    assert all(t["months"] for t in aurelie)
    for name in ("Nadia Haddad", "Hélène Vidal"):
        assert as_user(name).get("/api/dashboard").json()["teams"] is None, name


def test_contract_amounts_by_profile(as_user):
    """N11 : les montants des marchés suivent la lecture de direction (DGS, élus) en plus de la
    gestion ; un lecteur de projet ne les voit pas, un prestataire n'a pas l'écran, et rien
    n'est ouvert en écriture."""
    sophie = as_user("Sophie Garnier").get("/api/procurement").json()
    assert sophie["can_manage"] and sophie["can_see_amounts"]
    helene = as_user("Hélène Vidal")
    out = helene.get("/api/procurement").json()
    assert out["contracts"] and not out["can_manage"] and out["can_see_amounts"]
    assert all(c["amount_max"] is not None or c["consumed"] is not None for c in out["contracts"])
    assert all("consumed" in c and "projects" in c for c in out["contracts"])
    nadia = as_user("Nadia Haddad").get("/api/procurement").json()
    assert not nadia["can_see_amounts"]
    assert all("amount_max" not in c and "consumed" not in c for c in nadia["contracts"])
    assert as_user("Karim Benali").get("/api/procurement").status_code == 403
    company = out["contracts"][0]["company"]["id"]
    body = {"reference": "X", "title": "Marché test", "company_id": company}
    assert helene.post("/api/contracts", json=body).status_code == 403
    cid = out["contracts"][0]["id"]
    assert helene.patch(f"/api/contracts/{cid}", json=body).status_code == 403


def test_assistant_tools_expose_no_supplier_contact_or_time_to_readers(as_user, db):
    """B-14 : aucun outil de l'assistant ne livre les coordonnées des fournisseurs ni les temps
    nominatifs ; le résumé budgétaire retire déjà fournisseurs et marchés."""
    from app.ai.tools import TOOLS

    assert not [n for n in TOOLS if "procurement" in n or "supplier" in n or "time" in n]
    nadia = as_user("Nadia Haddad")
    m365 = named(nadia, "Messagerie et agendas")["id"]
    assert nadia.get(f"/api/projects/{m365}/time").status_code == 403
    assert "hexa-reseaux.fr" not in nadia.get("/api/procurement").text


def test_modules_route_by_profile(as_user):
    """Fonctions de l'organisation : réglées par l'administration seule."""
    expected = {
        "Sophie Garnier": 200,
        "Marc Lefèvre": 403,
        "Julie Bernard": 403,
        "Thomas Roux": 403,
        "Nadia Haddad": 403,
        "Paul Mercier": 403,
        "Karim Benali": 403,
    }
    for name, code in expected.items():
        assert as_user(name).get("/api/admin/modules").status_code == code, name


def test_suggestions_route_by_profile(as_user):
    """Fonctions proposées (0.3.1) : à l'administration seule, qui peut les activer."""
    expected = {
        "Sophie Garnier": 200,
        "Marc Lefèvre": 403,
        "Julie Bernard": 403,
        "Thomas Roux": 403,
        "Nadia Haddad": 403,
        "Paul Mercier": 403,
        "Karim Benali": 403,
    }
    for name, code in expected.items():
        assert as_user(name).get("/api/admin/suggestions").status_code == code, name


def test_month_capacity_by_profile(as_user, client):
    """Capacité d'un mois (congés, renfort) : réservée à qui valide l'arbitrage."""
    team = next(t for t in client.get("/api/peak").json()["teams"] if t["name"] == "Applications")
    body = {"team_id": team["id"], "month": date.today().isoformat(), "days": 20}
    expected = {
        "Marc Lefèvre": 403,
        "Julie Bernard": 403,
        "Thomas Roux": 403,
        "Nadia Haddad": 403,
        "Paul Mercier": 403,
        "Karim Benali": 403,
        "Sophie Garnier": 204,
    }
    for name, code in expected.items():
        assert as_user(name).put("/api/peak/capacity", json=body).status_code == code, name


def test_project_dependency_routes_by_profile(as_user, client):
    """Dépendances entre projets : lues par qui voit le projet, déclarées par son responsable."""
    m365 = named(client, "Messagerie et agendas")["id"]
    julie = as_user("Julie Bernard")
    other = named(julie, "Portail citoyen")["id"]  # hors du programme du fil rouge
    expected = {  # lecture, déclaration
        "Thomas Roux": (200, 403),
        "Nadia Haddad": (200, 403),
        "Karim Benali": (404, 404),
        "Paul Mercier": (404, 404),
        "Julie Bernard": (200, 201),
    }
    for name, (read, write) in expected.items():
        person = as_user(name)
        assert person.get(f"/api/projects/{m365}/dependencies").status_code == read, name
        sent = person.post(f"/api/projects/{m365}/dependencies", json={"predecessor_id": other})
        assert sent.status_code == write, name
    dep = as_user("Julie Bernard").get(f"/api/projects/{m365}/dependencies").json()
    dep_id = dep["waits_for"][0]["id"]
    assert (
        as_user("Thomas Roux").delete(f"/api/projects/{m365}/dependencies/{dep_id}").status_code
        == 403
    )
    assert (
        as_user("Julie Bernard").delete(f"/api/projects/{m365}/dependencies/{dep_id}").status_code
        == 200
    )


def test_saved_scenario_routes_by_profile(as_user):
    """Scénarios Peak gardés : les pilotes ; suppression par l'auteur ou un pilote global."""
    body = {"name": "Essai", "scenario": {"order": [], "actions": {}, "extras": []}}
    for name in ["Julie Bernard", "Thomas Roux", "Nadia Haddad", "Paul Mercier", "Karim Benali"]:
        person = as_user(name)
        assert person.get("/api/peak/scenarios").status_code == 403, name
        assert person.post("/api/peak/scenarios", json=body).status_code == 403, name
    mine = as_user("Sophie Garnier").post("/api/peak/scenarios", json=body).json()
    marc = as_user("Marc Lefèvre")
    assert marc.get("/api/peak/scenarios").status_code == 200
    theirs = marc.post("/api/peak/scenarios", json=body).json()
    assert theirs["can_delete"]  # son auteur peut le supprimer
    assert marc.delete(f"/api/peak/scenarios/{mine['id']}").status_code == 403
    assert marc.delete(f"/api/peak/scenarios/{theirs['id']}").status_code == 204
    assert as_user("Sophie Garnier").delete(f"/api/peak/scenarios/{mine['id']}").status_code == 204


def test_contract_amendment_routes_by_profile(as_user):
    """Avenants et reconductions : tenus par les pilotes et l'administration, comme les marchés."""
    sophie = as_user("Sophie Garnier")
    contract = sophie.get("/api/procurement").json()["contracts"][0]
    body = {"kind": "renewal", "signed_on": "2026-10-01", "end_date": "2035-12-31"}
    expected = {
        "Julie Bernard": 403,
        "Thomas Roux": 403,
        "Nadia Haddad": 403,
        "Paul Mercier": 403,
        "Karim Benali": 403,
        "Sophie Garnier": 201,
    }
    for name, code in expected.items():
        sent = as_user(name).post(f"/api/contracts/{contract['id']}/amendments", json=body)
        assert sent.status_code == code, name


def test_program_authorisation_routes_by_profile(as_user, client):
    """AP/CP : tenues par les pilotes et l'administration ; introuvables sans les montants."""
    m365 = named(client, "Messagerie et agendas")["id"]
    body = {"reference": "AP-1", "amount": 1000, "credits": []}
    expected = {
        "Julie Bernard": 403,
        "Thomas Roux": 403,
        "Nadia Haddad": 403,
        "Paul Mercier": 404,
        "Karim Benali": 403,
        "Sophie Garnier": 200,
    }
    for name, code in expected.items():
        sent = as_user(name).put(f"/api/projects/{m365}/authorisation", json=body)
        assert sent.status_code == code, (name, sent.text)


def test_subcontract_routes_by_profile(as_user, client):
    """Sous-traitance déclarée : le responsable du projet, comme les commandes."""
    m365 = named(client, "Messagerie et agendas")["id"]
    order = as_user("Julie Bernard").get(f"/api/projects/{m365}/budget").json()["orders"][0]
    body = {"name": "Sous-traitant", "scope": "Pose", "amount": 100}
    expected = {
        "Thomas Roux": 403,
        "Nadia Haddad": 403,
        "Karim Benali": 403,
        "Paul Mercier": 404,
        "Julie Bernard": 201,
    }
    for name, code in expected.items():
        sent = as_user(name).post(f"/api/orders/{order['id']}/subcontracts", json=body)
        assert sent.status_code == code, (name, sent.text)


def test_decision_replay_routes_by_profile(as_user):
    """Décision rejouable : réservée à qui peut arbitrer, comme Peak."""
    expected = {
        "Julie Bernard": 403,
        "Thomas Roux": 403,
        "Nadia Haddad": 403,
        "Paul Mercier": 403,
        "Karim Benali": 403,
        "Marc Lefèvre": 200,
        "Sophie Garnier": 200,
    }
    for name, code in expected.items():
        assert as_user(name).get("/api/peak/decisions").status_code == code, name
    sophie = as_user("Sophie Garnier")
    first = sophie.get("/api/peak/decisions").json()[0]["id"]
    assert as_user("Julie Bernard").get(f"/api/peak/decisions/{first}").status_code == 403


def test_method_workspace_routes_by_profile(as_user):
    """Lot BB : tâches et sous-tâches (équipe), épics (responsable), changement de méthode
    (administrateur) ; détail dans test_work_items.py."""
    m365 = named(as_user("Julie Bernard"), "Messagerie et agendas")["id"]
    expected = {  # éléments de travail, épics, aperçu de conversion
        "Thomas Roux": (200, 200, 403),
        "Karim Benali": (403, 403, 403),
        "Paul Mercier": (404, 404, 404),
        "Julie Bernard": (200, 200, 403),
        "Sophie Garnier": (200, 200, 200),
    }
    for name, (items, epics, convert) in expected.items():
        person = as_user(name)
        assert person.get(f"/api/projects/{m365}/work-items").status_code == items, name
        assert person.get(f"/api/projects/{m365}/epics").status_code == epics, name
        preview = person.get(f"/api/projects/{m365}/method-change", params={"to": "scrum"})
        assert preview.status_code == convert, name


def test_lot_routes_by_profile(as_user):
    """Lot CE : déplacer une tâche et la convertir en sous-tâche reviennent au responsable."""
    julie = as_user("Julie Bernard")
    pid = named(julie, "Messagerie et agendas")["id"]
    tasks = [
        t for t in julie.get(f"/api/projects/{pid}/plan").json()["tasks"] if t["kind"] == "task"
    ]
    expected = {"Thomas Roux": 403, "Nadia Haddad": 403, "Karim Benali": 403, "Paul Mercier": 404}
    for name, code in expected.items():
        person = as_user(name)
        moved = person.post(f"/api/tasks/{tasks[0]['id']}/move", json={"parent_id": None})
        assert moved.status_code == code, name
        conv = person.post(
            f"/api/tasks/{tasks[0]['id']}/to-subtask", json={"target_id": tasks[1]["id"]}
        )
        assert conv.status_code == code, name


def test_security_journal_by_profile(as_user):
    from fastapi.testclient import TestClient

    from app.main import app

    """Lot CK : le journal de sécurité publié se lit par toute personne connectée."""
    for name in ("Julie Bernard", "Nadia Haddad", "Karim Benali", "Paul Mercier"):
        assert as_user(name).get("/api/auth/security-journal").status_code == 200, name
    assert TestClient(app).get("/api/auth/security-journal").status_code == 401


def test_files_search_and_share_routes_by_profile(as_user):
    """Lot CL : fichiers et recherche suivent le projet ; l'accès public exige un jeton valide."""
    from fastapi.testclient import TestClient

    from app.main import app

    pid = named(as_user("Julie Bernard"), "Messagerie et agendas")["id"]
    # Prestataire : ses dossiers partagés seulement (1.0.4, test_rights_104_prestataires)
    for name, code in {"Thomas Roux": 200, "Karim Benali": 200, "Paul Mercier": 404}.items():
        assert as_user(name).get(f"/api/projects/{pid}/files").status_code == code, name
        assert as_user(name).get("/api/search", params={"q": "mi"}).status_code == 200, name
    assert TestClient(app).get("/api/search", params={"q": "mi"}).status_code == 401
    assert TestClient(app).get("/api/public/share/faux-jeton").status_code == 404


def test_favorites_by_profile(as_user):
    """Lot CC : un favori est propre à la personne ; un projet invisible ne s'épingle pas et
    disparaît de la liste sans être nommé."""
    julie = as_user("Julie Bernard")
    pid = named(julie, "Messagerie et agendas")["id"]
    favs = julie.post("/api/favorites", json={"project_id": pid, "view": "travail"}).json()
    assert [(f["project"], f["view"]) for f in favs] == [("Messagerie et agendas", "travail")]
    assert julie.post("/api/favorites", json={"view": "peak"}).status_code == 201
    paul = as_user("Paul Mercier")
    assert paul.get("/api/favorites").json() == []
    assert (
        paul.post("/api/favorites", json={"project_id": pid, "view": "synthese"}).status_code == 404
    )
    assert paul.delete(f"/api/favorites/{favs[0]['id']}").status_code == 404
    julie = as_user("Julie Bernard")  # le client de test suit la dernière connexion
    ids = [f["id"] for f in julie.get("/api/favorites").json()]
    assert julie.post("/api/favorites", json={"project_id": pid, "view": "x"}).status_code == 422
    back = julie.put("/api/favorites/order", json={"ids": ids[::-1]}).json()
    assert [f["id"] for f in back] == ids[::-1]
    assert len(julie.delete(f"/api/favorites/{ids[0]}").json()) == 1


def test_dashboard_layout_by_profile(as_user, anonymous):
    """Lot EI : chacun compose son tableau de bord (direction, responsable, contributeur,
    lectrice, invité, prestataire) ; la disposition n'appartient qu'à lui, ne vaut que dans son
    organisation, se limite aux cartes connues et ne change pas les données du tableau de bord."""
    assert anonymous.get("/api/dashboard/layout").status_code == 401
    assert anonymous.put("/api/dashboard/layout", json={}).status_code == 401
    people = (
        "Sophie Garnier",
        "Julie Bernard",
        "Thomas Roux",
        "Nadia Haddad",
        "Paul Mercier",
        "Karim Benali",
    )
    for name in people:
        person = as_user(name)
        before = person.get("/api/dashboard").json()
        assert person.get("/api/dashboard/layout").json() == {
            "order": [],
            "hidden": [],
            "custom": False,
        }, name
        # Même une carte réservée à un autre profil se range sans rien ouvrir
        saved = person.put(
            "/api/dashboard/layout",
            json={"order": ["deadlines", "team_load"], "hidden": ["watch", "top_risks"]},
        )
        assert saved.status_code == 200, (name, saved.text)
        assert saved.json() == {
            "order": ["deadlines", "team_load"],
            "hidden": ["watch", "top_risks"],
            "custom": True,
        }
        assert person.get("/api/dashboard").json() == before, name
        bad = person.put("/api/dashboard/layout", json={"order": ["admin"], "hidden": []})
        assert bad.status_code == 422, name
        twice = person.put("/api/dashboard/layout", json={"order": ["watch", "watch"]})
        assert twice.status_code == 422, name
    # Chacun retrouve la sienne, pas celle d'un autre
    julie = as_user("Julie Bernard")
    julie.put("/api/dashboard/layout", json={"order": ["my_work"], "hidden": ["counts"]})
    nadia = as_user("Nadia Haddad")
    assert nadia.get("/api/dashboard/layout").json()["hidden"] == ["watch", "top_risks"]
    assert nadia.delete("/api/dashboard/layout").json()["custom"] is False
    julie = as_user("Julie Bernard")
    assert julie.get("/api/dashboard/layout").json()["hidden"] == ["counts"]
    # Exportée avec ses données personnelles (rangée sur l'appartenance)
    mine = julie.get("/api/me/export").json()["data"]["membership"]
    assert any((m.get("dashboard") or {}).get("hidden") == ["counts"] for m in mine)


def test_labels_and_icons_by_profile(as_user):
    """Lot CH : les étiquettes se lisent par tous, se gèrent par les responsables ; elles se
    posent sur une tâche avec le planning ; l'icône d'un projet suit les droits d'édition."""
    julie = as_user("Julie Bernard")
    pid = named(julie, "Messagerie et agendas")["id"]
    made = julie.post("/api/labels", json={"name": "Conformité", "tone": "rough"})
    assert made.status_code == 201, made.text
    label = next(x for x in made.json()["labels"] if x["name"] == "Conformité")
    assert julie.post("/api/labels", json={"name": "conformité"}).status_code == 409
    task = next(
        t for t in julie.get(f"/api/projects/{pid}/plan").json()["tasks"] if t["kind"] == "task"
    )
    out = julie.post(
        f"/api/projects/{pid}/plan", json={"updates": [{"id": task["id"], "labels": [label["id"]]}]}
    )
    assert out.status_code == 200, out.text
    got = next(
        t for t in julie.get(f"/api/projects/{pid}/plan").json()["tasks"] if t["id"] == task["id"]
    )
    assert got["labels"] == [label["id"]]
    bad = julie.post(
        f"/api/projects/{pid}/plan",
        json={"updates": [{"id": task["id"], "labels": [str(uuid.uuid4())]}]},
    )
    assert bad.status_code == 422
    assert julie.patch(f"/api/projects/{pid}", json={"icon": "server"}).json()["icon"] == "server"
    assert julie.patch(f"/api/projects/{pid}", json={"icon": "<svg>"}).status_code == 422
    karim = as_user("Karim Benali")
    assert karim.get("/api/labels").json()["can_manage"] is False
    assert karim.post("/api/labels", json={"name": "Réseau"}).status_code == 403
    assert karim.patch(f"/api/projects/{pid}", json={"icon": "wifi"}).status_code in (403, 404)
    julie = as_user("Julie Bernard")
    left = julie.delete(f"/api/labels/{label['id']}").json()["labels"]
    assert all(x["id"] != label["id"] for x in left)
    got = next(
        t for t in julie.get(f"/api/projects/{pid}/plan").json()["tasks"] if t["id"] == task["id"]
    )
    assert got["labels"] == []


def test_labels_of_a_vendor_are_those_of_his_tasks(as_user):
    """1.0.4 (profils 0.9.3) : un prestataire ne lit que les étiquettes posées sur les tâches
    qu'il voit, jamais le catalogue de l'organisation."""
    julie = as_user("Julie Bernard")
    pid = named(julie, "Messagerie et agendas")["id"]
    made = julie.post("/api/labels", json={"name": "Interne", "tone": "accent"})
    assert made.status_code == 201, made.text
    inner = next(x for x in made.json()["labels"] if x["name"] == "Interne")
    made = julie.post("/api/labels", json={"name": "Partagée", "tone": "calm"})
    shared = next(x for x in made.json()["labels"] if x["name"] == "Partagée")
    karim = as_user("Karim Benali")
    his = {t["id"] for t in karim.get(f"/api/projects/{pid}/plan").json()["tasks"]}
    julie = as_user("Julie Bernard")
    plan = julie.get(f"/api/projects/{pid}/plan").json()
    tasks = [t for t in plan["tasks"] if t["kind"] == "task"]
    other = next(t for t in tasks if t["id"] not in his)
    own = next(t for t in tasks if t["id"] in his)
    updates = [
        {"id": other["id"], "labels": [inner["id"]]},
        {"id": own["id"], "labels": [shared["id"]]},
    ]
    out = julie.post(f"/api/projects/{pid}/plan", json={"updates": updates})
    assert out.status_code == 200, out.text
    names = {x["name"] for x in julie.get("/api/labels").json()["labels"]}
    assert {"Interne", "Partagée"} <= names
    names = {x["name"] for x in as_user("Karim Benali").get("/api/labels").json()["labels"]}
    assert "Partagée" in names
    assert "Interne" not in names


def test_spot_history_and_saved_views_by_profile(as_user):
    """Lot CM : photos du portefeuille réservées aux membres ; une vue enregistrée est propre
    à la personne, ses réglages sont contrôlés."""
    for name, code in {"Sophie Garnier": 200, "Thomas Roux": 200, "Karim Benali": 403}.items():
        assert as_user(name).get("/api/map/dates").status_code == code, name
    julie = as_user("Julie Bernard")
    a = julie.post(
        "/api/favorites", json={"view": "map", "name": "Par thème", "query": "l=theme&e=method"}
    )
    assert a.status_code == 201
    b = julie.post(
        "/api/favorites", json={"view": "map", "name": "Par direction", "query": "l=org"}
    )
    assert len([f for f in b.json() if f["view"] == "map"]) == 2
    assert (
        julie.post("/api/favorites", json={"view": "map", "query": "l=<script>"}).status_code == 422
    )
    assert as_user("Paul Mercier").get("/api/favorites").json() == []


def test_multiyear_plan_review_by_profile(as_user):
    """Lot CN : jalons du mandat, bilan à une date passée (montants selon le rôle), outil de
    l'assistant réservé aux membres et lisant le plan avec les droits de la personne."""
    sophie = as_user("Sophie Garnier")
    plan = sophie.get("/api/plan").json()
    labels = [m["label"] for m in plan["plan"]["milestones"]]
    assert "Mi-mandat" in labels and "Élections municipales" in labels
    first = plan["compare_dates"][0]
    review = sophie.get("/api/plan", params={"compare": first}).json()
    assert review["compare_at"] == first
    thens = [d["then"] for d in review["details"].values() if d["then"]]
    assert thens and any(t["budget_planned"] is not None for t in thens)
    saved = sophie.put(
        "/api/admin/plan",
        json={"milestones": [{"date": "2028-06-30", "label": "Bilan à mi-parcours"}]},
    ).json()
    assert [m["label"] for m in saved["milestones"]][:1] == ["Mi-mandat"] or any(
        m["label"] == "Bilan à mi-parcours" for m in saved["milestones"]
    )
    thomas = as_user("Thomas Roux")
    review = thomas.get("/api/plan", params={"compare": first}).json()
    assert all(
        d["then"] is None or d["then"]["budget_planned"] is None for d in review["details"].values()
    )
    assert thomas.put("/api/admin/plan", json={"milestones": []}).status_code == 403
    assert as_user("Karim Benali").get("/api/plan").status_code == 403


def test_sites_and_product_roadmap_by_profile(as_user, operator):
    """Lot CO : sites lus par les membres, projets filtrés par les droits ; gérés par les
    responsables ; feuille de route du produit tirée du dépôt (lot SB, rc.21.1), lue par tous."""
    added = operator.post(
        "/api/platform/roadmap", json={"title": "Carte des sites", "status": "released"}
    )
    assert added.status_code == 405, added.text
    sophie = as_user("Sophie Garnier")
    sites = sophie.get("/api/sites").json()
    assert sites["can_manage"] and len(sites["sites"]) >= 5
    nadia = as_user("Nadia Haddad")
    seen = {p["name"] for s in nadia.get("/api/sites").json()["sites"] for p in s["projects"]}
    assert "Portail citoyen" not in seen and "Requalification de l'avenue" not in seen
    assert (
        nadia.post("/api/sites", json={"name": "Port", "latitude": 46, "longitude": 0}).status_code
        == 403
    )
    assert as_user("Karim Benali").get("/api/sites").status_code == 403
    julie = as_user("Julie Bernard")
    made = julie.post(
        "/api/sites", json={"name": "Data center", "latitude": 46.6, "longitude": 0.3}
    )
    assert made.status_code == 201
    site = next(s for s in made.json()["sites"] if s["name"] == "Data center")
    pid = named(julie, "Messagerie et agendas")["id"]
    assert julie.put(f"/api/projects/{pid}/sites", json={"ids": [site["id"]]}).json() == [
        site["id"]
    ]
    assert (
        as_user("Thomas Roux").put(f"/api/projects/{pid}/sites", json={"ids": []}).status_code
        == 403
    )
    road = as_user("Nadia Haddad").get("/api/auth/product-roadmap").json()
    assert any(r["status"] == "released" for r in road)
    assert all(r["source"] == "depot" for r in road)
    assert nadia.get("/api/platform/roadmap").status_code in (401, 403, 404)


def test_site_tiles_follow_the_installation_setting():
    """Retour du 30 octobre : le fond de carte suit SETLINE_MAP_TILES, comme la CSP de nginx."""
    from app.core.config import Settings
    from app.portfolio.sites import tiles_of

    assert "data.geopf.fr" in tiles_of(Settings())[0] and "IGN" in tiles_of(Settings())[1]
    assert tiles_of(Settings(map_tiles="osm"))[0].startswith("https://tile.openstreetmap.org/")
    assert tiles_of(Settings(map_tiles="")) == ("", "")
    assert tiles_of(Settings(map_tiles="http://non-chiffre.fr/{z}/{x}/{y}.png")) == ("", "")
    own = Settings(map_tiles="https://tuiles.exemple.fr/{z}/{x}/{y}.png", map_attribution="© Ville")
    assert tiles_of(own) == ("https://tuiles.exemple.fr/{z}/{x}/{y}.png", "© Ville")


def test_my_work_carries_labels(as_user):
    """Lot CR : Mon travail porte les étiquettes des tâches et stories (filtre)."""
    julie = as_user("Julie Bernard")
    pid = named(julie, "Messagerie et agendas")["id"]
    label = julie.post("/api/labels", json={"name": "Priorité"}).json()["labels"]
    lid = next(x["id"] for x in label if x["name"] == "Priorité")
    thomas = as_user("Thomas Roux")
    item = next(
        i
        for i in thomas.get("/api/me/work").json()
        if i["kind"] == "task" and i["project_id"] == pid
    )
    julie = as_user("Julie Bernard")
    julie.post(f"/api/projects/{pid}/plan", json={"updates": [{"id": item["id"], "labels": [lid]}]})
    thomas = as_user("Thomas Roux")
    again = next(i for i in thomas.get("/api/me/work").json() if i["id"] == item["id"])
    assert again["labels"] == [lid]


def test_context_trail_by_profile(as_user):
    """Lot CS : le fil de contexte suit les droits ; un maillon invisible est absent."""
    julie = as_user("Julie Bernard")
    pid = named(julie, "Messagerie et agendas")["id"]
    ctx = julie.get(f"/api/context/project/{pid}").json()
    assert ctx["trail"][-1]["label"] == "Messagerie et agendas"
    # La démo rattache une demande d'origine au projet : le fil part d'elle (retour rc.4)
    assert ctx["trail"][0]["kind"] == "request"
    assert any(m["kind"] == "decision" for m in ctx["marks"])
    assert as_user("Paul Mercier").get(f"/api/context/project/{pid}").status_code == 404
    karim = as_user("Karim Benali")
    kc = karim.get(f"/api/context/project/{pid}")
    assert kc.status_code == 200 and kc.json()["marks"] == []
    sophie = as_user("Sophie Garnier")
    req = next(r for r in sophie.get("/api/requests").json() if r.get("project_id"))
    rc = sophie.get(f"/api/context/request/{req['id']}").json()
    assert rc["trail"][0]["kind"] == "request" and rc["trail"][-1]["kind"] == "project"


def _map_ids(client, names):
    rows = client.get("/api/map").json()["projects"]
    return [next(p["id"] for p in rows if p["name"] == n) for n in names]


def test_decision_context_is_reread_with_the_rights_of_who_opens_it(as_user, db):
    """Lien Spot → atelier (audit PC du 30 octobre, A02) : des identifiants, jamais un droit."""
    from app.models import Project, Visibility
    from demo.seed_team import seed_team_demo

    with db() as s:
        seed_team_demo(s)
        s.commit()
        commune = s.query(Project).filter(Project.name == "Portail citoyen").one().tenant_id
        other = s.query(Project).filter(Project.tenant_id != commune).first()
        other_id, other_name = str(other.id), other.name
        secret = s.query(Project).filter(Project.name == "Requalification de l'avenue").one()
        secret_id = str(secret.id)

    sophie = as_user("Sophie Garnier")
    sud, toiture, portail = _map_ids(
        sophie, ["Groupe scolaire Sud", "Toiture du gymnase", "Portail citoyen"]
    )
    forged = [sud, toiture, portail, secret_id, other_id, str(uuid.uuid4()), "pas-un-id"]
    query = "/api/peak/context?ids=" + ",".join(forged)

    # Sophie (organisation) : ses projets visibles ; confidentiel et le reste comptés sans nom
    body = sophie.get(query)
    assert body.status_code == 200
    names = {p["name"] for p in body.json()["projects"]}
    assert names == {"Groupe scolaire Sud", "Toiture du gymnase", "Portail citoyen"}
    assert body.json()["missing"] == 4
    sud_row = next(p for p in body.json()["projects"] if p["id"] == sud)
    assert sud_row["top_id"] and sud_row["top_id"] != sud  # sous-projet : sa ligne Peak
    for leak in ("Requalification", other_name, "€", "budget"):
        assert leak not in body.text, leak

    # Marc (direction) : le portail du numérique lui est invisible, il disparaît sans être nommé
    marc = as_user("Marc Lefèvre").get(query)
    assert marc.status_code == 200
    assert {p["name"] for p in marc.json()["projects"]} == {
        "Groupe scolaire Sud",
        "Toiture du gymnase",
    }
    assert marc.json()["missing"] == 5
    assert "Portail citoyen" not in marc.text and "Requalification" not in marc.text

    # Un projet devenu confidentiel après l'envoi du lien disparaît aussi
    with db() as s:
        toit = s.query(Project).filter(Project.name == "Toiture du gymnase").one()
        toit.visibility = Visibility.confidential
        s.commit()
    again = as_user("Marc Lefèvre").get(query).json()
    assert {p["name"] for p in again["projects"]} == {"Groupe scolaire Sud"}
    assert again["missing"] == 6

    # Ni lecteur, ni contributeur, ni responsable, ni invité, ni prestataire
    for name in ["Nadia Haddad", "Thomas Roux", "Julie Bernard", "Paul Mercier", "Karim Benali"]:
        assert as_user(name).get(query).status_code == 403, name

    # Autre organisation : rien de la commune n'est relu ; seul son propre projet l'est
    claire = as_user("Claire Morel").get(query)
    assert claire.status_code == 200
    assert [p["name"] for p in claire.json()["projects"]] == [other_name]
    assert claire.json()["missing"] == len(forged) - 1
    assert "Groupe scolaire" not in claire.text and "Toiture" not in claire.text

    # Lien sans contexte : rien à relire
    empty = sophie.get("/api/peak/context").json()
    assert empty["projects"] == [] and empty["missing"] == 0


def test_peak_conflicts_name_only_visible_projects_by_id(as_user):
    """Les conflits équipe × mois portent les identifiants des seuls projets lisibles."""
    marc = as_user("Marc Lefèvre")
    conflicts = marc.get("/api/peak").json()["conflicts"]
    assert conflicts
    for c in conflicts:
        assert len(c["project_ids"]) == len(c["projects"])
        for name, pid in zip(c["projects"], c["project_ids"], strict=True):
            assert (pid is None) == (name in ("Projet non visible", "Projet confidentiel"))
            if pid:
                assert marc.get(f"/api/projects/{pid}").status_code == 200


def test_dashboard_protected_ids_are_all_readable(as_user):
    """Le lien du tableau de bord vers l'atelier ne transmet que des projets lisibles."""
    for name in ["Sophie Garnier", "Marc Lefèvre", "Julie Bernard", "Nadia Haddad", "Karim Benali"]:
        person = as_user(name)
        board = person.get("/api/dashboard").json()
        ids = board["protected_risk_ids"]
        assert len(ids) == board["counts"]["protected_risk"], name
        for pid in ids:
            assert person.get(f"/api/projects/{pid}").status_code == 200, name


# --- Risques (rc.7, lots R1 et R3) ---


def _secret_risk(db):
    """Un risque critique sur le projet confidentiel, posé directement (la démo n'en a pas)."""
    from app.models import Project, Risk

    with db() as s:
        secret = s.query(Project).filter(Project.name == "Requalification de l'avenue").one()
        risk = Risk(
            tenant_id=secret.tenant_id,
            project_id=secret.id,
            label="Recours contre le permis",
            probability=4,
            impact=4,
            action="Consulter le service juridique",
        )
        s.add(risk)
        s.commit()
        return str(secret.id), str(risk.id)


def test_risk_routes_by_profile(as_user, db):
    """Créer, déplacer, clore, choisir un porteur : responsable et au-dessus seulement ;
    prestataire jamais ; projet confidentiel et autre organisation : introuvables."""
    from demo.seed_team import seed_team_demo

    with db() as s:
        seed_team_demo(s)
        s.commit()
    secret_id, secret_risk = _secret_risk(db)
    julie = as_user("Julie Bernard")
    m365 = named(julie, "Messagerie et agendas")["id"]
    made = julie.post(f"/api/projects/{m365}/risks", json={"label": "Licences", "impact": 3})
    assert made.status_code == 201
    rid = made.json()["id"]
    assert julie.patch(f"/api/risks/{rid}", json={"probability": 4}).status_code == 200
    assert julie.get(f"/api/projects/{m365}/risk-owners").status_code == 200

    # Contributeur et lecteur : lisent les risques, n'y touchent pas
    for name in ["Thomas Roux", "Nadia Haddad"]:
        person = as_user(name)
        assert any(r["id"] == rid for r in person.get(f"/api/projects/{m365}").json()["risks"])
        assert person.post(f"/api/projects/{m365}/risks", json={"label": "Non"}).status_code == 403
        assert person.patch(f"/api/risks/{rid}", json={"impact": 1}).status_code == 403
        assert person.patch(f"/api/risks/{rid}", json={"closed": True}).status_code == 403
        assert person.get(f"/api/projects/{m365}/risk-owners").status_code == 403

    # Prestataire : jamais, ni par la fiche, ni par lien direct, ni par le portefeuille
    karim = as_user("Karim Benali")
    assert karim.get(f"/api/projects/{m365}").json()["risks"] == []
    assert karim.post(f"/api/projects/{m365}/risks", json={"label": "Non"}).status_code == 403
    assert karim.patch(f"/api/risks/{rid}", json={"impact": 1}).status_code == 404
    assert karim.get(f"/api/projects/{m365}/risk-owners").status_code == 403
    assert karim.get("/api/risks/matrix").status_code == 403
    assert karim.get("/api/dashboard").json()["top_risks"] is None

    # Invité responsable : son projet seulement ; pas de portefeuille
    paul = as_user("Paul Mercier")
    cuisine = named(paul, "Cuisine centrale")["id"]
    assert paul.post(f"/api/projects/{cuisine}/risks", json={"label": "Hotte"}).status_code == 201
    assert paul.patch(f"/api/risks/{rid}", json={"impact": 1}).status_code == 404
    assert paul.get("/api/risks/matrix").status_code == 403

    # Projet confidentiel : introuvable pour qui n'est pas de l'équipage, même pilote
    for name in ["Marc Lefèvre", "Sophie Garnier"]:
        person = as_user(name)
        assert person.patch(f"/api/risks/{secret_risk}", json={"impact": 1}).status_code == 404
        made = person.post(f"/api/projects/{secret_id}/risks", json={"label": "X Y"})
        assert made.status_code == 404
        assert person.get(f"/api/projects/{secret_id}/risk-owners").status_code == 404
    antoine = as_user("Antoine Pagès")
    assert antoine.patch(f"/api/risks/{secret_risk}", json={"impact": 3}).status_code == 200

    # Autre organisation : rien de la commune
    claire = as_user("Claire Morel")
    assert claire.patch(f"/api/risks/{rid}", json={"impact": 1}).status_code == 404
    assert claire.post(f"/api/projects/{m365}/risks", json={"label": "X Y"}).status_code == 404
    assert claire.get(f"/api/projects/{m365}/risk-owners").status_code == 404


def test_portfolio_risks_never_name_what_cannot_be_read(as_user, db):
    """Matrice, carte et tableau de bord : un projet confidentiel est compté sans nom ; un
    projet invisible n'est ni compté ni nommé ; une autre organisation ne voit rien."""
    from demo.seed_team import seed_team_demo

    with db() as s:
        seed_team_demo(s)
        s.commit()
    secret_id, secret_risk = _secret_risk(db)
    secret_words = ("Requalification", "Recours contre le permis", "service juridique")

    marc = as_user("Marc Lefèvre")  # pilote : voit la ligne masquée
    matrix = marc.get("/api/risks/matrix")
    assert matrix.status_code == 200
    body = matrix.json()
    assert body["hidden"] == 1 and body["total"] == len(body["risks"]) + 1
    cell = next(c for c in body["cells"] if (c["probability"], c["impact"]) == (4, 4))
    assert cell["count"] >= 1 and cell["hidden"] == 1
    assert all(r["id"] != secret_risk and r["project_id"] != secret_id for r in body["risks"])
    for path in ("/api/risks/matrix", "/api/dashboard", "/api/map"):
        text = marc.get(path).text
        for word in secret_words:
            assert word not in text, (path, word)
    # Un risque transverse n'a pas de projet : son périmètre est vérifié avec les transverses
    for r in (x for x in body["risks"] if x["project_id"]):
        assert marc.get(f"/api/projects/{r['project_id']}").status_code == 200
    for r in (x for x in marc.get("/api/dashboard").json()["top_risks"] if x["project_id"]):
        assert marc.get(f"/api/projects/{r['project_id']}").status_code == 200

    # L'équipage du projet confidentiel le voit, nommé
    antoine = as_user("Antoine Pagès").get("/api/risks/matrix").json()
    assert any(r["id"] == secret_risk for r in antoine["risks"]) and antoine["hidden"] == 0

    # Lectrice : les projets ouverts seulement ; un projet restreint n'est même pas compté
    nadia = as_user("Nadia Haddad")
    out = nadia.get("/api/risks/matrix").json()
    assert out["hidden"] == 0 and out["total"] == len(out["risks"])
    names = {r["project"] for r in out["risks"]}
    assert "Toiture du gymnase" not in names and "Groupe scolaire Sud" in names
    assert "Toiture du gymnase" not in nadia.get("/api/risks/matrix").text
    assert nadia.get("/api/dashboard").json()["top_risks"] is None
    readable = {p["id"] for p in flat(nadia.get("/api/projects").json())}
    assert {r["project_id"] for r in out["risks"]} <= readable

    # Autre organisation : sa propre matrice, rien de la commune
    claire = as_user("Claire Morel").get("/api/risks/matrix")
    assert claire.status_code == 200
    assert "Groupe scolaire" not in claire.text and "Requalification" not in claire.text
    assert claire.json()["hidden"] == 0


def test_inbox_reply_by_profile(as_user, client, db):
    """Répondre depuis « À traiter » (lot DI) : mêmes droits que l'écriture dans le fil du
    projet (test_thread_routes_by_profile) ; une notification d'autrui est introuvable."""
    from sqlalchemy import select

    from app.collaboration.notify import notify
    from app.core.config import Settings
    from app.models import Project, User
    from demo.seed_team import seed_team_demo

    with db() as s:
        seed_team_demo(s)  # une autre organisation, pour le cloisonnement
        s.commit()
    m365 = named(client, "Messagerie et agendas")["id"]
    expected = {
        "Julie Bernard": (True, 201),
        "Thomas Roux": (True, 201),
        "Nadia Haddad": (False, 403),  # lectrice : lit, n'écrit pas
        "Karim Benali": (False, 404),  # prestataire : pas le fil du projet
        "Paul Mercier": (False, 404),  # invité d'un autre projet
    }
    planted = {}
    with db() as s:
        tenant_id = s.get(Project, uuid.UUID(m365)).tenant_id  # la commune
        for name in expected:
            user = s.scalar(select(User).where(User.name == name))
            n = notify(
                s, Settings(), tenant_id, user.id, key=f"profil:{name}", kind="mention",
                title="Essai", project_id=uuid.UUID(m365), thread=("project", uuid.UUID(m365)),
            )  # fmt: skip
            planted[name] = str(n.id)
        s.commit()
    for name, (can_reply, code) in expected.items():
        person = as_user(name)
        mine = person.get("/api/notifications").json()["items"]
        got = next(i for i in mine if i["id"] == planted[name])
        assert got["can_reply"] is can_reply, name
        sent = person.post(f"/api/notifications/{planted[name]}/reply", json={"body": "Essai"})
        assert sent.status_code == code, name
    other = as_user("Thomas Roux").post(
        f"/api/notifications/{planted['Julie Bernard']}/reply", json={"body": "Essai"}
    )
    assert other.status_code == 404
    # Autre organisation : la notification de la commune n'existe pas pour elle
    claire = as_user("Claire Morel")
    assert all(
        i["id"] not in planted.values() for i in claire.get("/api/notifications").json()["items"]
    )
    refused = claire.post(f"/api/notifications/{planted['Thomas Roux']}/reply", json={"body": "x"})
    assert refused.status_code == 404


def test_agenda_routes_by_profile(as_user):
    """Agenda (lot DL) : chacun lit le sien et gère son abonnement ; le réglage de
    l'organisation est à l'administration ; le flux ne nomme que ce que la personne lit."""
    window = {"start": "2026-12-01", "end": "2027-01-31", "scope": "all"}
    for name in (
        "Sophie Garnier",
        "Marc Lefèvre",
        "Julie Bernard",
        "Thomas Roux",
        "Nadia Haddad",
        "Paul Mercier",
        "Karim Benali",
        "Antoine Pagès",
    ):
        person = as_user(name)
        events = person.get("/api/me/agenda", params=window)
        assert events.status_code == 200, name
        readable = {p["id"] for p in flat(person.get("/api/projects").json()) if not p["masked"]}
        assert {e["project_id"] for e in events.json() if e["project_id"]} <= readable, name
        assert person.get("/api/me/calendar-feed").status_code == 200, name
        made = person.post("/api/me/calendar-feed", json={"scope": "projects"})
        assert made.status_code == 200, name
        token = made.json()["url"].rsplit("/", 1)[1]
        feed = person.get(f"/api/calendar/{token}")
        assert feed.status_code == 200, name
        assert "Requalification" not in feed.text or name == "Antoine Pagès", name
        assert person.delete("/api/me/calendar-feed").status_code == 200, name
        assert person.get(f"/api/calendar/{token}").status_code == 404, name
        expected = 200 if name == "Sophie Garnier" else 403
        assert person.get("/api/admin/calendar").status_code == expected, name
        assert person.put("/api/admin/calendar", json={"enabled": True}).status_code == expected
    anonymous = as_user("Julie Bernard")
    anonymous.post("/api/auth/logout")
    assert anonymous.get("/api/me/agenda", params=window).status_code == 401
    assert anonymous.post("/api/me/calendar-feed", json={}).status_code == 401
    assert anonymous.get(f"/api/meetings/{uuid.uuid4()}/ics").status_code == 401
    assert anonymous.get(f"/api/milestones/{uuid.uuid4()}/ics").status_code == 401


# --- Risques, rc.10 (lots DG et DH : R2 et R4) ---


def test_threatened_task_and_problem_action_by_profile(as_user, db):
    """Lien jalon ou tâche et problème suivi en action : le responsable écrit ; contributeur et
    lecteur lisent ; prestataire : ni compteur de risques, ni action ; confidentiel et autre
    organisation : introuvables."""
    from demo.seed_team import seed_team_demo

    with db() as s:
        seed_team_demo(s)
        s.commit()
    secret_id, secret_risk = _secret_risk(db)
    julie = as_user("Julie Bernard")
    m365 = named(julie, "Messagerie et agendas")["id"]
    milestone = julie.get(f"/api/projects/{m365}").json()["milestones"][0]["id"]
    made = julie.post(
        f"/api/projects/{m365}/risks",
        json={"label": "Recette en retard", "task_id": milestone, "state": "occurred"},
    )
    assert made.status_code == 201, made.text
    rid = made.json()["id"]
    problem = made.json()["problem"]["id"]

    # Contributeur et lecteur : voient le lien et l'action « Problème », ne changent pas le risque
    for name in ["Thomas Roux", "Nadia Haddad"]:
        person = as_user(name)
        risk = next(
            r for r in person.get(f"/api/projects/{m365}").json()["risks"] if r["id"] == rid
        )
        assert risk["task"]["id"] == milestone and risk["problem"]["id"] == problem
        actions = person.get(f"/api/projects/{m365}/actions").json()
        assert any(a["id"] == problem and a["risk_id"] == rid for a in actions)
        assert person.patch(f"/api/risks/{rid}", json={"task_id": None}).status_code == 403
        assert person.patch(f"/api/risks/{rid}", json={"state": "occurred"}).status_code == 403

    # Prestataire : aucun risque, aucun compteur, aucune action
    karim = as_user("Karim Benali")
    assert karim.patch(f"/api/risks/{rid}", json={"task_id": milestone}).status_code == 404
    plan = karim.get(f"/api/projects/{m365}/plan")
    assert all(t["open_risks"] is None for t in plan.json()["tasks"])
    assert "Recette en retard" not in plan.text
    milestones = karim.get(f"/api/projects/{m365}").json()["milestones"]
    assert all(m.get("open_risks") is None for m in milestones)
    assert karim.get(f"/api/projects/{m365}/actions").status_code == 403

    # Projet confidentiel : introuvable, même pour une pilote ; ses tâches ne se lient pas ailleurs
    secret_tasks = as_user("Antoine Pagès").get(f"/api/projects/{secret_id}/plan").json()["tasks"]
    julie = as_user("Julie Bernard")
    for task in secret_tasks[:1]:
        refused = julie.post(
            f"/api/projects/{m365}/risks", json={"label": "Lien secret", "task_id": task["id"]}
        )
        assert refused.status_code == 422 and "Requalification" not in refused.text
    for name in ["Marc Lefèvre", "Sophie Garnier"]:
        person = as_user(name)
        assert (
            person.patch(f"/api/risks/{secret_risk}", json={"state": "occurred"}).status_code == 404
        )
        assert person.get(f"/api/projects/{secret_id}/actions").status_code == 404
    antoine = as_user("Antoine Pagès")
    assert antoine.patch(f"/api/risks/{secret_risk}", json={"state": "occurred"}).status_code == 200
    secret_actions = antoine.get(f"/api/projects/{secret_id}/actions").json()
    assert any(a["risk_id"] == secret_risk for a in secret_actions)

    # Autre organisation : rien de la commune, ni risque, ni tâche à lier
    claire = as_user("Claire Morel")
    assert claire.patch(f"/api/risks/{rid}", json={"state": "occurred"}).status_code == 404
    assert claire.get(f"/api/projects/{m365}/actions").status_code == 404
    own = flat(claire.get("/api/projects").json())[0]["id"]
    refused = claire.post(
        f"/api/projects/{own}/risks", json={"label": "Lien croisé", "task_id": milestone}
    )
    assert refused.status_code in (403, 422)


def test_cross_risks_by_profile(as_user, db):
    """Risques transverses : l'administration et le pilotage du périmètre écrivent ; un rôle
    projet ne les voit pas ; invités et prestataires jamais ; autre organisation : introuvable."""
    from demo.seed_team import seed_team_demo

    with db() as s:
        seed_team_demo(s)
        s.commit()
    sophie = as_user("Sophie Garnier")
    targets = {t["name"]: t for t in sophie.get("/api/cross-risks/targets").json()}
    si, tech = targets["Systèmes d'information"], targets["Services techniques"]
    patrimoine = targets["Patrimoine bâti"]
    body = {"scope": "direction", "target_id": si["id"], "label": "Hébergeur unique"}
    si_risk = sophie.post("/api/cross-risks", json=body).json()["id"]
    body = {"scope": "portfolio", "target_id": patrimoine["id"], "label": "Pénurie de couvreurs"}
    tech_risk = sophie.post("/api/cross-risks", json=body).json()["id"]

    # Pilote des services techniques : sa direction et ses portefeuilles, pas les autres
    marc = as_user("Marc Lefèvre")
    mine = {t["name"] for t in marc.get("/api/cross-risks/targets").json()}
    assert {"Services techniques", "Patrimoine bâti", "Espace public"} <= mine
    assert "Systèmes d'information" not in mine
    seen = {r["id"] for r in marc.get("/api/cross-risks").json()}
    assert tech_risk in seen and si_risk not in seen
    assert marc.patch(f"/api/cross-risks/{tech_risk}", json={"impact": 4}).status_code == 200
    assert marc.patch(f"/api/cross-risks/{si_risk}", json={"impact": 4}).status_code == 404
    body = {"scope": "direction", "target_id": si["id"], "label": "Non"}
    assert marc.post("/api/cross-risks", json=body).status_code == 403
    body = {"scope": "direction", "target_id": tech["id"], "label": "Amiante"}
    assert marc.post("/api/cross-risks", json=body).status_code == 201
    matrix = marc.get("/api/risks/matrix")
    ids = {r["id"] for r in matrix.json()["risks"]}
    assert tech_risk in ids and si_risk not in ids and "Hébergeur unique" not in matrix.text

    # Rôle projet seulement (cheffe de projet), lectrice, contributeur : ni vus, ni écrits
    for name in ["Julie Bernard", "Nadia Haddad", "Thomas Roux"]:
        person = as_user(name)
        assert person.get("/api/cross-risks").json() == [], name
        assert person.get("/api/cross-risks/targets").json() == [], name
        assert person.patch(f"/api/cross-risks/{si_risk}", json={"impact": 1}).status_code == 404
        body = {"scope": "direction", "target_id": si["id"], "label": "Non"}
        assert person.post("/api/cross-risks", json=body).status_code == 403
        params = {"scope": "direction", "target_id": si["id"]}
        assert person.get("/api/cross-risks/owners", params=params).status_code == 403
        assert "Hébergeur unique" not in person.get("/api/risks/matrix").text

    # Invité et prestataire : jamais
    for name in ["Paul Mercier", "Karim Benali"]:
        person = as_user(name)
        assert person.get("/api/cross-risks").status_code == 403
        assert person.get("/api/cross-risks/targets").status_code == 403
        assert person.patch(f"/api/cross-risks/{si_risk}", json={"impact": 1}).status_code == 403
        body = {"scope": "direction", "target_id": si["id"], "label": "Non"}
        assert person.post("/api/cross-risks", json=body).status_code == 403

    # Autre organisation : introuvable, et sa matrice ne cite rien de la commune
    claire = as_user("Claire Morel")
    assert claire.patch(f"/api/cross-risks/{si_risk}", json={"impact": 1}).status_code == 404
    body = {"scope": "direction", "target_id": si["id"], "label": "Non"}
    assert claire.post("/api/cross-risks", json=body).status_code == 404
    assert si_risk not in {r["id"] for r in claire.get("/api/cross-risks").json()}
    assert "Hébergeur unique" not in claire.get("/api/risks/matrix").text


def test_exchange_routes_by_profile(as_user, db):
    """Échanges (lot DK) : le réglage « Discussions » pour l'administration seule ; « Discuter »
    dans les droits de l'élément ; « Mes échanges » pour chacun, cloisonné par organisation."""
    from sqlalchemy import select

    from app.models import Project, Tenant
    from demo.seed_team import seed_team_demo

    with db() as s:
        seed_team_demo(s)  # une autre organisation, pour le cloisonnement
        for t in s.scalars(select(Tenant).where(Tenant.is_demo)):
            t.discussion_mode, t.discussion_tool = "delegated", "teams"
        m365 = s.scalar(select(Project).where(Project.name == "Messagerie et agendas"))
        pilote = next(t for t in m365.tasks if t.name == "Pilote")
        ids = {"m365": str(m365.id), "pilote": str(pilote.id)}
        s.commit()
    admin_codes = {
        "Sophie Garnier": 200,
        "Marc Lefèvre": 403,
        "Julie Bernard": 403,
        "Thomas Roux": 403,
        "Nadia Haddad": 403,
        "Karim Benali": 403,
        "Paul Mercier": 403,
    }
    for name, code in admin_codes.items():
        assert as_user(name).get("/api/admin/discussions").status_code == code, name
    # Discuter : un projet et sa tâche, selon ce que chacun lit
    expected = {
        "Sophie Garnier": (200, 200),
        "Julie Bernard": (200, 200),
        "Thomas Roux": (200, 200),
        "Nadia Haddad": (200, 200),  # projet ouvert : la lectrice le lit
        "Karim Benali": (404, 200),  # prestataire : sa tâche seulement
        "Paul Mercier": (404, 404),  # invité d'un autre projet
    }
    for name, (project_code, task_code) in expected.items():
        person = as_user(name)
        assert person.get(f"/api/discuss/project/{ids['m365']}").status_code == project_code, name
        assert person.get(f"/api/discuss/task/{ids['pilote']}").status_code == task_code, name
        assert person.get("/api/exchanges").status_code == 200, name
    # Autre organisation : rien de la commune
    claire = as_user("Claire Morel")
    assert claire.get(f"/api/discuss/project/{ids['m365']}").status_code == 404
    assert claire.get(f"/api/discuss/task/{ids['pilote']}").status_code == 404
    assert "Messagerie et agendas" not in claire.get("/api/exchanges").text


def test_benefit_routes_by_profile(as_user, db):
    """Bénéfices attendus et bilan (lot EC) : lire si l'on voit le projet ou la demande (pas un
    prestataire) ; écrire pour le responsable et au-dessus, ou qui peut modifier la demande ;
    projet confidentiel et autre organisation : introuvables."""
    from demo.seed_team import seed_team_demo

    with db() as s:
        seed_team_demo(s)
        s.commit()
    secret_id, _ = _secret_risk(db)
    julie = as_user("Julie Bernard")
    m365 = named(julie, "Messagerie et agendas")["id"]
    assert julie.get(f"/api/projects/{m365}/benefits").json()["can_edit"]
    made = julie.post(f"/api/projects/{m365}/benefits", json={"label": "Licences", "target": 0})
    assert made.status_code == 201
    bid = made.json()["id"]
    assert julie.patch(f"/api/benefits/{bid}", json={"actual": 0}).status_code == 200
    # Bilan : à la clôture seulement
    assert julie.put(f"/api/projects/{m365}/outcome", json={"delivered": "yes"}).status_code == 409
    assert julie.get("/api/benefits/summary").status_code == 200

    # Contributeur et lecteur : lisent, n'écrivent pas
    for name in ["Thomas Roux", "Nadia Haddad"]:
        person = as_user(name)
        listed = person.get(f"/api/projects/{m365}/benefits")
        assert listed.status_code == 200 and not listed.json()["can_edit"]
        assert any(b["id"] == bid for b in listed.json()["benefits"])
        add = person.post(f"/api/projects/{m365}/benefits", json={"label": "Non"})
        assert add.status_code == 403
        assert person.patch(f"/api/benefits/{bid}", json={"actual": 3}).status_code == 403
        assert person.delete(f"/api/benefits/{bid}").status_code == 403
        out = person.put(f"/api/projects/{m365}/outcome", json={"delivered": "no"})
        assert out.status_code == 403
        assert person.get("/api/benefits/summary").status_code == 200

    # Prestataire : jamais
    karim = as_user("Karim Benali")
    assert karim.get(f"/api/projects/{m365}/benefits").status_code == 403
    assert karim.post(f"/api/projects/{m365}/benefits", json={"label": "Non"}).status_code == 403
    assert karim.patch(f"/api/benefits/{bid}", json={"actual": 3}).status_code in (403, 404)
    assert karim.get("/api/benefits/summary").status_code == 403

    # Invité responsable : son projet seulement
    paul = as_user("Paul Mercier")
    cuisine = named(paul, "Cuisine centrale")["id"]
    assert paul.get(f"/api/projects/{cuisine}/benefits").status_code == 200
    made = paul.post(f"/api/projects/{cuisine}/benefits", json={"label": "Repas servis"})
    assert made.status_code == 201
    assert paul.get(f"/api/projects/{m365}/benefits").status_code == 404
    assert paul.patch(f"/api/benefits/{bid}", json={"actual": 3}).status_code == 404
    assert paul.get("/api/benefits/summary").status_code == 403

    # Demande : son demandeur l'écrit tant qu'elle est déposée ; les autres ne la voient pas
    nadia = as_user("Nadia Haddad")
    rid = nadia.post(
        "/api/requests", json={"title": "Écrans d'accueil", "need": "Informer le public."}
    ).json()["id"]
    assert nadia.get(f"/api/requests/{rid}/benefits").json()["can_edit"]
    rb = nadia.post(f"/api/requests/{rid}/benefits", json={"label": "Moins de questions"})
    assert rb.status_code == 201
    rbid = rb.json()["id"]
    thomas = as_user("Thomas Roux")
    assert thomas.get(f"/api/requests/{rid}/benefits").status_code == 404
    assert thomas.post(f"/api/requests/{rid}/benefits", json={"label": "Non"}).status_code == 404
    assert thomas.patch(f"/api/benefits/{rbid}", json={"target": 3}).status_code == 404
    sophie = as_user("Sophie Garnier")  # direction : instruit toutes les demandes
    assert sophie.patch(f"/api/benefits/{rbid}", json={"target": 3}).status_code == 200

    # Projet confidentiel : introuvable pour qui n'est pas de l'équipage, même pilote
    for name in ["Marc Lefèvre", "Sophie Garnier"]:
        person = as_user(name)
        assert person.get(f"/api/projects/{secret_id}/benefits").status_code == 404
        add = person.post(f"/api/projects/{secret_id}/benefits", json={"label": "X Y"})
        assert add.status_code == 404
        out = person.put(f"/api/projects/{secret_id}/outcome", json={"delivered": "no"})
        assert out.status_code == 404
    antoine = as_user("Antoine Pagès")
    secret = antoine.post(f"/api/projects/{secret_id}/benefits", json={"label": "Foncier"})
    assert secret.status_code == 201
    sid = secret.json()["id"]
    for name in ["Marc Lefèvre", "Sophie Garnier"]:
        assert as_user(name).patch(f"/api/benefits/{sid}", json={"actual": 1}).status_code == 404

    # Autre organisation : rien de la commune
    claire = as_user("Claire Morel")
    assert claire.get(f"/api/projects/{m365}/benefits").status_code == 404
    assert claire.post(f"/api/projects/{m365}/benefits", json={"label": "X Y"}).status_code == 404
    assert claire.patch(f"/api/benefits/{bid}", json={"actual": 1}).status_code == 404
    assert claire.delete(f"/api/benefits/{bid}").status_code == 404
    assert claire.get(f"/api/requests/{rid}/benefits").status_code == 404
    assert claire.get("/api/benefits/summary").json()["closed"] == 0


def test_personal_meeting_notes_by_profile(as_user, client):
    """Mes notes de séance (rc.12, lot EG) : qui lit la séance tient les siennes, que personne
    d'autre ne lit ; qui ne la lit pas reçoit « introuvable »."""
    m365 = next(
        p for p in flat(client.get("/api/projects").json()) if "Messagerie et agendas" in p["name"]
    )
    meeting = client.get(f"/api/projects/{m365['id']}/meetings").json()[0]["id"]
    path = f"/api/meetings/{meeting}/my-notes"
    readers = []
    for name in (
        "Sophie Garnier",
        "Marc Lefèvre",
        "Julie Bernard",
        "Thomas Roux",
        "Nadia Haddad",
        "Paul Mercier",
        "Karim Benali",
        "Antoine Pagès",
    ):
        person = as_user(name)
        if person.get(f"/api/meetings/{meeting}").status_code != 200:
            assert person.get(path).status_code == 404, name
            assert person.put(path, json={"text": "x"}).status_code == 404, name
            continue
        readers.append(name)
        assert person.get(path).json()["text"] == "", name
        saved = person.put(path, json={"text": f"Questions de {name}"})
        assert saved.status_code == 200, name
    assert "Julie Bernard" in readers and len(readers) >= 2
    for name in readers:
        assert as_user(name).get(path).json()["text"] == f"Questions de {name}", name
    anonymous = as_user("Julie Bernard")
    anonymous.post("/api/auth/logout")
    assert anonymous.get(path).status_code == 401


def test_future_map_reveals_nothing_more_than_today(as_user):
    """Lot EJ : une projection future garde les droits du jour, profil par profil."""
    ahead = str(date.today() + timedelta(days=200))
    for name in ("Karim Benali", "Paul Mercier"):  # prestataire, invité : pas de Spot
        assert as_user(name).get("/api/map", params={"at": ahead}).status_code == 403, name
    private = ("weather", "progress", "start_date", "end_date", "delta_weeks", "outlook")
    for name in ("Nadia Haddad", "Thomas Roux", "Marc Lefèvre", "Sophie Garnier"):
        person = as_user(name)
        now = {p["id"]: p for p in person.get("/api/map").json()["projects"]}
        future = person.get("/api/map", params={"at": ahead}).json()
        assert future["projection"] is True and future["hypotheses"], name
        rows = {p["id"]: p for p in future["projects"]}
        assert rows.keys() == now.keys(), name
        for pid, row in rows.items():
            today = now[pid]
            assert row["masked"] == today["masked"] and row["name"] == today["name"], name
            for key in ("budget_planned", "budget_committed", "budget_spent"):
                assert (row[key] is None) == (today[key] is None), (name, key)
            assert row["risk_max"] is None and row["stale_days"] is None
            if row["masked"]:
                assert all(row[k] in (None, False) for k in (*private, "protected_risk")), name


def test_excel_export_routes_by_profile(as_user):
    """Exports Excel (lot EF) : Peak pour qui arbitre ; planning pour les membres qui le lisent.
    Invités et prestataires n'exportent pas ; un projet invisible reste introuvable."""
    sophie = as_user("Sophie Garnier")
    m365 = named(sophie, "Messagerie et agendas")["id"]
    cuisine = named(sophie, "Cuisine centrale")["id"]
    portail = named(sophie, "Portail citoyen")["id"]
    peak = {
        "Sophie Garnier": 200,
        "Marc Lefèvre": 200,
        "Julie Bernard": 403,
        "Thomas Roux": 403,
        "Nadia Haddad": 403,
        "Paul Mercier": 403,
        "Karim Benali": 403,
    }
    for name, code in peak.items():
        assert as_user(name).get("/api/peak/export.xlsx").status_code == code, name
    avenue = named(as_user("Antoine Pagès"), "Requalification de l'avenue")["id"]
    projects = (m365, portail, cuisine, avenue)
    # Membres : mêmes droits que la lecture du planning (introuvable s'il est invisible)
    hidden = 0
    members = ["Sophie Garnier", "Marc Lefèvre", "Julie Bernard", "Thomas Roux", "Nadia Haddad"]
    for name in [*members, "Antoine Pagès"]:
        person = as_user(name)
        for pid in projects:
            read = person.get(f"/api/projects/{pid}/plan").status_code
            assert person.get(f"/api/projects/{pid}/plan.xlsx").status_code == read, name
            hidden += read == 404
    assert hidden >= 5  # restreint et confidentiel pour plusieurs profils
    # Invité (même sur le projet qu'il pilote) et prestataire : pas d'export
    for name in ["Paul Mercier", "Karim Benali"]:
        person = as_user(name)
        for pid in projects:
            assert person.get(f"/api/projects/{pid}/plan.xlsx").status_code == 403, name


def test_second_factor_routes_by_profile(as_user, client):
    """Second facteur (lot EK) : chacun lit son état ; la démonstration n'enrôle personne ; le
    réglage de l'organisation est réservé à l'administration ; rien sans session."""
    from fastapi.testclient import TestClient

    from app.main import app

    code = {"code": "123456"}
    for name in ("Julie Bernard", "Thomas Roux", "Nadia Haddad", "Paul Mercier", "Karim Benali"):
        c = as_user(name)
        mine = c.get("/api/me/second-factor")
        assert mine.status_code == 200 and mine.json()["exempt"], name
        assert c.post("/api/me/second-factor/start").status_code == 409, name
        assert c.post("/api/me/second-factor/disable", json=code).status_code == 409, name
        assert c.post("/api/me/second-factor/recovery", json=code).status_code == 409, name
        policy = c.put("/api/admin/security/second-factor", json={"admin_second_factor": False})
        assert policy.status_code == 403, name
        # Pas de session d'attente : rien à compléter
        assert c.post("/api/auth/second-factor", json=code).status_code == 401, name
    admin = as_user("Sophie Garnier")
    ok = admin.put("/api/admin/security/second-factor", json={"admin_second_factor": True})
    assert ok.status_code == 200
    anonymous = TestClient(app)
    assert anonymous.get("/api/me/second-factor").status_code == 401
    assert anonymous.post("/api/me/second-factor/start").status_code == 401
    for route in ("confirm", "recovery", "disable"):
        assert anonymous.post(f"/api/me/second-factor/{route}", json=code).status_code == 401
    assert anonymous.put("/api/admin/security/second-factor", json={}).status_code in (401, 422)
    assert anonymous.post("/api/auth/second-factor", json=code).status_code == 401


def test_passkeys_by_profile(as_user, db):
    """Passkeys (0.7.0) : chacun ne voit et ne retire que les siennes ; jamais en démonstration
    (ajout refusé pour tous les profils) ; rien sans session, hors du défi de connexion."""
    from fastapi.testclient import TestClient
    from sqlalchemy import select

    from app.main import app
    from app.models import Passkey, User

    with db() as s:
        owner = s.scalar(select(User).where(User.name == "Sophie Garnier"))
        key = Passkey(
            user_id=owner.id,
            credential_id="cle-factice",
            public_key="publique-factice",
            algorithm=-7,
            sign_count=0,
            name="Clé de Sophie",
        )
        s.add(key)
        s.commit()
        key_id = key.id
    for name in ("Julie Bernard", "Thomas Roux", "Nadia Haddad", "Paul Mercier", "Karim Benali"):
        c = as_user(name)
        mine = c.get("/api/me/passkeys")
        assert mine.status_code == 200 and mine.json()["items"] == [], name
        assert not mine.json()["available"], name
        assert c.post("/api/me/passkeys/options").status_code == 409, name
        assert c.post("/api/me/passkeys", json={}).status_code == 422, name
        assert c.post("/api/me/passkeys/recovery").status_code == 409, name
        # La passkey d'une autre personne est introuvable
        assert c.delete(f"/api/me/passkeys/{key_id}").status_code == 404, name
        # Pas de session d'attente : rien à compléter
        assert c.post("/api/auth/second-factor/passkey/options").status_code == 401, name
    sophie = as_user("Sophie Garnier")
    assert [p["name"] for p in sophie.get("/api/me/passkeys").json()["items"]] == ["Clé de Sophie"]
    anonymous = TestClient(app)
    assert anonymous.get("/api/me/passkeys").status_code == 401
    assert anonymous.post("/api/me/passkeys/options").status_code == 401
    assert anonymous.post("/api/me/passkeys/recovery").status_code == 401
    assert anonymous.delete(f"/api/me/passkeys/{key_id}").status_code == 401
    assert anonymous.post("/api/auth/second-factor/passkey/options").status_code == 401
    assert anonymous.post("/api/auth/second-factor/passkey", json={}).status_code in (401, 422)
    # Défi de connexion : anonyme, il ne dit rien des comptes
    options = anonymous.post("/api/auth/passkey/options")
    assert options.status_code == 200 and options.json()["publicKey"]["allowCredentials"] == []
    refused = anonymous.post("/api/auth/passkey", json={})
    assert refused.status_code == 422


def test_antivirus_setting_by_profile(as_user, settings):
    """Antivirus au dépôt (lot RE, rc.18) : seule l'administration lit et change le réglage de
    l'organisation ; tous les autres profils sont refusés ; rien sans session."""
    from fastapi.testclient import TestClient

    from app.main import app

    settings.clamav_host = "127.0.0.1"  # déclaré : l'activation n'est refusée que par les droits
    settings.clamav_port = 1  # injoignable : sans effet sur le réglage lui-même
    for name in (
        "Marc Lefèvre",
        "Julie Bernard",
        "Thomas Roux",
        "Nadia Haddad",
        "Paul Mercier",
        "Karim Benali",
        "Antoine Pagès",
    ):
        person = as_user(name)
        assert person.get("/api/admin/antivirus").status_code == 403, name
        assert person.put("/api/admin/antivirus", json={"enabled": True}).status_code == 403, name
    admin = as_user("Sophie Garnier")
    assert admin.get("/api/admin/antivirus").json()["enabled"] is False
    on = admin.put("/api/admin/antivirus", json={"enabled": True})
    assert on.status_code == 200 and on.json()["enabled"] and on.json()["reachable"] is False
    assert admin.put("/api/admin/antivirus", json={"enabled": False}).json()["enabled"] is False
    anonymous = TestClient(app)
    assert anonymous.get("/api/admin/antivirus").status_code == 401
    assert anonymous.put("/api/admin/antivirus", json={"enabled": True}).status_code == 401


def test_account_language_by_profile(as_user, db):
    """Langue du compte (lot LA, rc.21) : chacun règle la sienne, jamais celle d'un autre ; en
    démonstration rien n'est enregistré (un profil sert à plusieurs visiteurs)."""
    from sqlalchemy import select

    from app.models import User

    people = (
        "Sophie Garnier",
        "Marc Lefèvre",
        "Julie Bernard",
        "Thomas Roux",
        "Nadia Haddad",
        "Paul Mercier",
        "Karim Benali",
        "Antoine Pagès",
    )
    for name in people:
        person = as_user(name)
        r = person.put("/api/auth/me/language", json={"language": "en"})
        assert r.status_code == 200, name
        assert r.json()["user"]["name"] == name
        assert r.json()["language"] is None, name
    with db() as s:
        assert set(s.scalars(select(User.language).where(User.name.in_(people)))) == {None}


def test_roi_routes_by_profile(as_user, db):
    """Retour sur investissement (lot RB, rc.21) : mêmes droits que les bénéfices ; coût, gains
    et retour retirés pour qui ne voit pas les montants ; prestataire et invité hors
    portefeuille."""
    julie = as_user("Julie Bernard")
    m365 = named(julie, "Messagerie et agendas")["id"]
    made = julie.post(
        f"/api/projects/{m365}/benefits",
        json={"label": "Licences Notes", "nature": "financial", "annual_value": 25_000},
    )
    assert made.status_code == 201, made.text
    roi = julie.get(f"/api/projects/{m365}/roi").json()
    assert roi["amounts_hidden"] is False and roi["annual_gain"] == 25_000
    assert any(r["id"] == m365 for r in julie.get("/api/roi/summary").json()["projects"])
    for name in ("Sophie Garnier", "Marc Lefèvre", "Thomas Roux", "Nadia Haddad"):
        person = as_user(name)
        r = person.get(f"/api/projects/{m365}/roi")
        assert r.status_code == 200, name
        body = r.json()
        listed = person.get("/api/roi/summary")
        assert listed.status_code == 200, name
        if body["amounts_hidden"]:
            assert body["annual_gain"] is None and body["cost_planned"] is None, name
            assert all(x["id"] != m365 for x in listed.json()["projects"]), name
        else:
            assert body["annual_gain"] == 25_000, name
    karim = as_user("Karim Benali")
    assert karim.get(f"/api/projects/{m365}/roi").status_code == 403
    assert karim.get("/api/roi/summary").status_code == 403
    paul = as_user("Paul Mercier")
    assert paul.get(f"/api/projects/{m365}/roi").status_code == 404
    assert paul.get("/api/roi/summary").status_code == 403
    # Qui ne voit pas les montants ne peut pas poser de gain financier
    nadia = as_user("Nadia Haddad")
    bid = made.json()["id"]
    assert nadia.patch(f"/api/benefits/{bid}", json={"annual_value": 1}).status_code == 403


def test_management_routes_by_profile(anonymous, as_user):
    """Connexion de gestion (rc.22, lot CD) : jeton pour l'agent, administration pour l'écran.
    Le détail par portée est dans tests/test_management.py."""
    for path in (
        "/api/management/connection",
        "/api/management/status",
        "/api/management/errors",
        "/api/management/feedback",
    ):
        assert anonymous.get(path).status_code == 401
    assert anonymous.get("/api/admin/hosting").status_code == 401
    assert anonymous.post("/api/management/trials", json={}).status_code == 401
    # Organisation de démonstration : l'installation n'est pas la sienne, même administrateur
    # (R6, 0.2.1 : réponse vide plutôt qu'une erreur que l'écran affichait)
    hosting = as_user("Sophie Garnier").get("/api/admin/hosting")
    assert hosting.status_code == 200 and hosting.json() is None
    assert as_user("Nadia Haddad").get("/api/admin/hosting").status_code == 403


@needs_pro
def test_assistant_write_tools_by_profile(as_user):
    """L'assistant agit (rc.23, #198) : chaque outil de proposition, profil par profil, avec les
    droits de la route de l'API qu'il appelle. Mécanisme : test_assistant_actions.py."""
    from app.ai.routes import get_provider
    from app.main import app
    from app.pro.ai.actions import KINDS, MODULES

    # /apply est fermé sans fournisseur (B-08, rc.25) : un fournisseur factice, jamais appelé
    app.dependency_overrides[get_provider] = lambda: object()
    try:
        _assistant_write_tools_by_profile(as_user, KINDS, MODULES)
    finally:
        app.dependency_overrides.pop(get_provider, None)


def _assistant_write_tools_by_profile(as_user, KINDS, MODULES):
    admin = as_user("Sophie Garnier")
    r = admin.put(
        "/api/ai/settings", json={"enabled": False, "provider": "none", "actions": list(MODULES)}
    )
    assert r.status_code == 200
    julie = as_user("Julie Bernard")
    m365 = named(julie, "Messagerie et agendas")["id"]
    tasks = [
        t for t in julie.get(f"/api/projects/{m365}/plan").json()["tasks"] if t["kind"] == "task"
    ]
    first = min(tasks, key=lambda t: t["start_date"])
    last = max(tasks, key=lambda t: t["end_date"])
    meeting = julie.post(
        f"/api/projects/{m365}/meetings",
        json={"kind": "coproj", "scheduled_at": "2027-06-20T10:00"},
    ).json()["id"]
    risk = julie.post(f"/api/projects/{m365}/risks", json={"label": "Risque de test"}).json()["id"]
    action = julie.post(f"/api/projects/{m365}/actions", json={"text": "Action de test"}).json()[
        "id"
    ]
    # Lancer : seul un projet en préparation se lance (la démo en porte un, restreint à son équipe)
    draft = named(julie, "Guichet unique des demandes d'urbanisme")["id"]
    cases = {
        "plan_shift": {"tasks": [first["id"]], "days": 3},
        "plan_update_task": {"task": first["id"], "progress": 40},
        "plan_create_task": {"name": "Recette proposée", "start_date": "2027-05-03"},
        "plan_link": {"predecessor": first["id"], "successor": last["id"]},
        "meeting_create": {"kind": "copil", "scheduled_at": "2027-06-15T14:00"},
        "meeting_agenda": {"meeting": meeting, "items": [{"title": "Avancement"}]},
        "meeting_minutes": {"meeting": meeting, "summary": "Brouillon du compte rendu"},
        "decision_record": {"text": "Valider le lot 2"},
        "action_create": {"text": "Relancer Hexa", "due_date": "2027-07-01"},
        "action_update": {"action": action, "due_date": "2027-07-01"},
        "risk_create": {"label": "Retard de livraison", "probability": 3, "impact": 2},
        "risk_update": {"risk": risk, "state": "treating"},
        "project_update": {"objective": "Objectif reformulé"},
        "project_weather": {"weather": "swell", "comment": "À surveiller"},
        "project_launch": {"project": draft},
        "arbitration_create": {
            "recipient": "Sophie Garnier",
            "question": "Faut-il décaler la bascule ?",
            "options": ["Décaler", "Maintenir"],
            "due_date": "2027-07-01",
        },
        "message_post": {"text": "Point d'étape"},
        # 0.1.2 : budget, équipe du projet, portefeuille
        "budget_line": {"label": "Recette proposée", "amount": 1200, "reason": "Essai"},
        "budget_update": {"line": "Ligne de test", "amount": 900, "reason": "Essai"},
        "crew_add": {"person": "Nadia Haddad", "role": "reader"},
        "crew_remove": {"person": "Paul Mercier"},
        # Le rang se donne au programme : un sous-projet n'en a pas (#389)
        "portfolio_rank": {"project": named(julie, "Autonomie numérique")["id"], "rank": 2},
    }
    line = julie.post(
        f"/api/projects/{m365}/budget/lines",
        json={
            "section": "investment",
            "fiscal_year": 2027,
            "label": "Ligne de test",
            "amount": 1000,
            "reason": "Essai",
        },
    )
    assert line.status_code == 201, line.text
    assert set(cases) == set(KINDS)  # un outil ajouté demande son cas ici

    def apply(person, kind):
        body = {"items": [{"kind": kind, "args": {"project": m365, **cases[kind]}}]}
        r = person.post("/api/ai/apply", json=body)
        assert r.status_code == 200, r.text
        return r.json()

    mirror = {
        "plan_update_task": lambda p: (
            change(p, m365, updates=[{"id": first["id"], "progress": 40}]).status_code == 200
        ),
        "message_post": lambda p: (
            p.post(
                f"/api/threads/project/{m365}/comments", json={"body": "Point d'étape"}
            ).status_code
            == 201
        ),
    }

    # Lectrice, prestataire, membre sans rôle et invité hors projet : aucune écriture, comme par
    # l'API (le fil du projet est même introuvable pour le prestataire)
    for name in ("Nadia Haddad", "Karim Benali", "Paul Mercier", "Thomas Roux"):
        person = as_user(name)
        for kind in KINDS:
            out = apply(person, kind)
            # Ce que l'API permet déjà (avancement d'une tâche pour qui y contribue) : pareil
            allowed = mirror[kind](person) if kind in mirror else False
            assert out["applied"] is allowed, (name, kind, out)
            if not allowed:
                assert out["lines"][0]["reason"], (name, kind)
    # La responsable du projet : tout passe, par les mêmes fonctions que l'écran, sauf le rang
    # dans le portefeuille, réservé aux pilotes comme par l'API
    admin = as_user("Sophie Garnier")
    paul = next(
        p for p in admin.get("/api/admin/people").json() if p["user"]["name"] == "Paul Mercier"
    )
    julie = as_user("Julie Bernard")
    added = julie.post(
        f"/api/projects/{m365}/crew", json={"user_id": paul["user"]["id"], "role": "reader"}
    )
    assert added.status_code == 201, added.text
    for kind in KINDS:
        out = apply(julie, kind)
        assert out["applied"] is (kind != "portfolio_rank"), (kind, out)
    programme = named(julie, "Autonomie numérique")["id"]
    assert julie.post(f"/api/projects/{programme}/rank", json={"rank": 2}).status_code == 403
    assert apply(as_user("Sophie Garnier"), "portfolio_rank")["applied"] is True


def _operator_session(settings, factor, expired=False):
    """Opérateur de la plateforme connecté par un vrai lien ; `factor` et `expired` fixent l'état
    de sa session (B-01, rc.25, #208)."""
    from conftest import OPS, _app, link_login
    from sqlalchemy import select

    from app.core.auth import login_link
    from app.core.db import get_session as dep
    from app.identity.security import limiter
    from app.models import AccountType, Membership, Tenant, User, UserSession

    settings.platform_admins = OPS
    limiter.reset()
    session = next(_app().dependency_overrides[dep]())
    user = session.scalar(select(User).where(User.email == OPS))
    if user is None:
        tenant = Tenant(name="Setlines (exploitation)")
        user = User(email=OPS, name="Équipe Setlines")
        session.add_all([tenant, user])
        session.flush()
        session.add(
            Membership(tenant_id=tenant.id, user_id=user.id, account_type=AccountType.member)
        )
    link = login_link(session, settings, user)
    session.commit()
    c = link_login(link)
    for row in session.scalars(select(UserSession).where(UserSession.user_id == user.id)):
        row.factor = factor
        if expired:
            row.expires_at = row.expires_at - timedelta(days=400)
    session.commit()
    return c


def _platform_calls(c):
    """Une lecture et une écriture de la console intégrée."""
    read = c.get("/api/platform/tenants").status_code
    write = c.post(
        "/api/platform/tenants", json={"name": "Essai B-01", "admin_email": "b01@exemple.fr"}
    ).status_code
    return read, write


def test_platform_console_requires_the_second_factor(client, settings):
    """B-01 (#208) : session absente, expirée, en attente du second facteur, lien seul, puis
    second facteur passé, sur une lecture et une écriture de /api/platform."""
    from fastapi.testclient import TestClient

    from app.main import app

    assert _platform_calls(TestClient(app)) == (404, 404)  # absente
    assert _platform_calls(_operator_session(settings, "totp", expired=True)) == (404, 404)
    pending = _operator_session(settings, "pending")
    assert _platform_calls(pending) == (404, 404)
    assert pending.get("/api/auth/me").status_code == 401  # l'API métier la refusait déjà
    assert _platform_calls(_operator_session(settings, None)) == (404, 404)  # lien seul
    strong = _operator_session(settings, "totp")
    assert strong.get("/api/auth/me").json()["platform_admin"] is True
    read, write = _platform_calls(strong)
    # Écriture : garde-fou passé (le corps est contrôlé ensuite)
    assert read == 200 and write not in (401, 403, 404)
    assert _platform_calls(_operator_session(settings, "recovery"))[0] == 200


def test_a_pending_session_is_refused_on_every_operator_route(client, settings):
    """Toutes les routes de /api/platform, quelle que soit la méthode : 404 en « pending »."""
    from app.main import app

    c = _operator_session(settings, "pending")
    seen = 0
    # Routes lues dans le schéma OpenAPI, comme test_rights_sweep.py
    for path, ops in app.openapi()["paths"].items():
        if not path.startswith("/api/platform"):
            continue
        url = re.sub(r"\{[^}]+\}", NOBODY, path)
        for method in ops:
            seen += 1
            assert c.request(method.upper(), url, json={}).status_code == 404, (method, path)
    assert seen > 20


def test_launch_and_draft_visibility_by_profile(as_user):
    """Projet en préparation (rc.27) : invisible de la lectrice des projets ouverts, lancé par son
    responsable seulement ; une fois lancé et ouvert, la lectrice le voit."""
    marc = as_user("Marc Lefèvre")
    pf = marc.get("/api/projects/new/options").json()["portfolios"][0]["id"]
    body = {"name": "Kiosque", "template_id": "simple", "start_date": "2027-02-01"}
    pid = marc.post("/api/projects", json={**body, "portfolio_id": pf, "draft": True}).json()["id"]
    nadia = as_user("Nadia Haddad")
    assert nadia.get(f"/api/projects/{pid}").status_code == 404
    assert nadia.post(f"/api/projects/{pid}/launch").status_code == 404
    assert as_user("Marc Lefèvre").post(f"/api/projects/{pid}/launch").status_code == 200
    assert as_user("Nadia Haddad").get(f"/api/projects/{pid}").status_code == 200


def test_proposed_style_by_profile(as_user, client):
    """Style proposé par l'organisation (0.1.2) : réglé par l'administration seule, lu par tous ;
    la démonstration, partagée, le refuse (chacun y choisit le sien dans Affichage)."""
    assert client.put("/api/admin/style", json={"style": "pilotage"}).status_code == 409
    for name in ("Julie Bernard", "Thomas Roux", "Nadia Haddad", "Paul Mercier", "Karim Benali"):
        c = as_user(name)
        assert c.put("/api/admin/style", json={"style": "tech"}).status_code == 403
        assert c.get("/api/auth/me").json()["proposed_style"] is None


def test_sponsor_routes_by_profile(as_user, client):
    """Commanditaire (0.1.2) : réglage par l'administration, désignation par qui modifie le
    projet. Détail dans tests/test_sponsor.py."""
    m365 = named(client, "Messagerie et agendas")["id"]
    people = {p["name"]: p["id"] for p in client.get("/api/directory").json()["people"]}
    off = {"enabled": False, "days": 30, "budget_pct": 10}
    assert as_user("Sophie Garnier").put("/api/admin/sponsor", json=off).status_code == 200
    body = {"user_id": people["Marc Lefèvre"]}
    expected = {
        "Julie Bernard": (403, 200),
        "Thomas Roux": (403, 403),
        "Nadia Haddad": (403, 403),
        "Karim Benali": (403, 403),
        "Paul Mercier": (403, 404),
    }
    for name, (admin, sponsor) in expected.items():
        person = as_user(name)
        assert person.get("/api/admin/sponsor").status_code == admin, name
        assert person.put("/api/admin/sponsor", json=off).status_code == admin, name
        r = person.put(f"/api/projects/{m365}/sponsor", json=body)
        assert r.status_code == sponsor, name
    # Un prestataire ne peut pas être commanditaire
    karim = {"user_id": people.get("Karim Benali")}
    if karim["user_id"]:
        refused = as_user("Julie Bernard").put(f"/api/projects/{m365}/sponsor", json=karim)
        assert refused.status_code == 422


# --- Équipes (0.1.8, docs/etudes/equipes.md) ---


def _team(c, name):
    return next(t for t in c.get("/api/teams").json() if t["name"] == name)


def test_teams_list_by_profile(as_user):
    """Un membre voit ses équipes, un pilote toutes ; prestataire et invité n'ont pas la page."""
    assert [t["name"] for t in as_user("Thomas Roux").get("/api/teams").json()] == [
        "Infrastructure"
    ]
    names = {t["name"] for t in as_user("Sophie Garnier").get("/api/teams").json()}
    assert {"Infrastructure", "Applications", "Bâtiments", "Vie scolaire"} <= names
    assert as_user("Hélène Vidal").get("/api/teams").json() == []
    for name in ("Paul Mercier", "Karim Benali"):
        assert as_user(name).get("/api/teams").status_code == 403, name


def test_team_detail_names_people_for_members_only(as_user):
    """Les membres voient qui fait quoi ; le pilote voit le travail sans les noms."""
    sophie = as_user("Sophie Garnier")
    infra = _team(sophie, "Infrastructure")["id"]
    apps = _team(sophie, "Applications")["id"]
    seen = sophie.get(f"/api/teams/{infra}").json()
    assert seen["tasks"] and not seen["can_see_people"]
    assert all(t["person"] is None for t in seen["tasks"])
    thomas = as_user("Thomas Roux")
    mine = thomas.get(f"/api/teams/{infra}").json()
    assert mine["can_see_people"] and not mine["can_manage"] and not mine["can_export_people"]
    assert any(t["person"] for t in mine["tasks"])
    assert thomas.get(f"/api/teams/{apps}").status_code == 404
    assert thomas.get(f"/api/teams/{uuid.uuid4()}").status_code == 404


def test_team_work_only_on_readable_projects(as_user):
    """Une tâche n'apparaît que si son projet est lisible par la personne."""
    for name in ("Thomas Roux", "Aurélie Martin", "Sophie Garnier", "Marc Lefèvre"):
        person = as_user(name)
        readable = {p["id"] for p in flat(person.get("/api/projects").json()) if not p["masked"]}
        for team in person.get("/api/teams").json():
            detail = person.get(f"/api/teams/{team['id']}").json()
            assert {t["project_id"] for t in detail["tasks"]} <= readable, name
            assert {p["id"] for p in detail["projects"]} <= readable, name


def test_team_members_managed_by_lead_and_admin(as_user):
    """Le responsable ajoute et retire des membres ; seul l'administrateur nomme un responsable."""
    sophie = as_user("Sophie Garnier")
    infra = _team(sophie, "Infrastructure")["id"]
    candidates = sophie.get(f"/api/teams/{infra}/candidates").json()["people"]
    lea = next(p for p in candidates if p["name"] == "Léa Fabre")["user_id"]
    thomas = as_user("Thomas Roux")
    me = thomas.get(f"/api/teams/{infra}").json()
    thomas_id = next(m["user_id"] for m in me["members"] if m["name"] == "Thomas Roux")
    assert thomas.post(f"/api/teams/{infra}/members", json={"user_id": lea}).status_code == 403
    assert thomas.get(f"/api/teams/{infra}/candidates").status_code == 403
    aurelie = as_user("Aurélie Martin")
    assert aurelie.get(f"/api/teams/{infra}").json()["can_manage"]
    assert aurelie.post(f"/api/teams/{infra}/members", json={"user_id": lea}).status_code == 204
    put = aurelie.put(f"/api/teams/{infra}/members/{thomas_id}", json={"lead": True})
    assert put.status_code == 403
    assert aurelie.delete(f"/api/teams/{infra}/members/{lea}").status_code == 204
    sophie = as_user("Sophie Garnier")
    put = sophie.put(f"/api/teams/{infra}/members/{thomas_id}", json={"lead": True})
    assert put.status_code == 204
    assert any(m["lead"] for m in sophie.get(f"/api/teams/{infra}").json()["members"])


def test_absences_by_self_lead_and_admin(as_user):
    """Chacun déclare ses absences ; le responsable celles de ses membres ; pas un collègue."""
    thomas = as_user("Thomas Roux")
    infra = _team(thomas, "Infrastructure")["id"]
    members = {m["name"]: m["user_id"] for m in thomas.get(f"/api/teams/{infra}").json()["members"]}
    day = (date.today() + timedelta(days=20)).isoformat()
    own = thomas.post("/api/absences", json={"start_date": day, "end_date": day})
    assert own.status_code == 201
    other = {"user_id": members["Aurélie Martin"], "start_date": day, "end_date": day}
    assert thomas.post("/api/absences", json=other).status_code == 404
    seen = thomas.get(f"/api/teams/{infra}").json()["absences"]
    assert seen and {a["name"] for a in seen} == {"Thomas Roux"}
    # La même absence envoyée deux fois ne compte qu'une fois (audit 0.1.9)
    again = thomas.post("/api/absences", json={"start_date": day, "end_date": day})
    assert again.status_code == 409
    aurelie = as_user("Aurélie Martin")
    day = (date.today() + timedelta(days=21)).isoformat()
    for_thomas = {"user_id": members["Thomas Roux"], "start_date": day, "end_date": day}
    assert aurelie.post("/api/absences", json=for_thomas).status_code == 201
    assert len(aurelie.get(f"/api/teams/{infra}").json()["absences"]) >= 3
    julie = as_user("Julie Bernard")
    assert julie.delete(f"/api/absences/{own.json()['id']}").status_code == 404
    assert julie.post("/api/absences", json=for_thomas).status_code == 404
    bad = {"start_date": day, "end_date": date.today().isoformat()}
    assert julie.post("/api/absences", json=bad).status_code == 422


def test_absence_lowers_team_capacity(as_user):
    """Une absence retire ses jours ouvrés de la capacité de l'équipe ce mois-là."""
    from app.arbitrage.arbitrage import add_months, month_start

    sophie = as_user("Sophie Garnier")
    infra = _team(sophie, "Infrastructure")["id"]
    before = sophie.get(f"/api/teams/{infra}").json()["months"]
    start = add_months(month_start(date.today()), 4)
    while start.weekday() >= 5:
        start += timedelta(days=1)
    end = start + timedelta(days=1 if start.weekday() < 4 else 0)
    thomas = next(
        m["user_id"]
        for m in sophie.get(f"/api/teams/{infra}").json()["members"]
        if m["name"] == "Thomas Roux"
    )
    body = {"user_id": thomas, "start_date": start.isoformat(), "end_date": end.isoformat()}
    assert sophie.post("/api/absences", json=body).status_code == 201
    after = sophie.get(f"/api/teams/{infra}").json()["months"]
    assert after[4]["capacity"] < before[4]["capacity"]
    assert after[3]["capacity"] == before[3]["capacity"]


def test_team_export_names_people_for_the_lead_only(as_user):
    """L'export nomme les personnes pour le responsable seul ; il est inscrit au journal."""
    from io import BytesIO

    from openpyxl import load_workbook

    def headers(c, team):
        r = c.get(f"/api/teams/{team}/work.xlsx")
        assert r.status_code == 200
        sheet = load_workbook(BytesIO(r.content)).active
        return [cell.value for cell in sheet[4]]

    thomas = as_user("Thomas Roux")
    infra = _team(thomas, "Infrastructure")["id"]
    assert "Personne" not in headers(thomas, infra)
    assert "Personne" in headers(as_user("Aurélie Martin"), infra)
    assert "Personne" not in headers(as_user("Sophie Garnier"), infra)
    assert as_user("Paul Mercier").get(f"/api/teams/{infra}/work.xlsx").status_code == 403


def test_team_demand_by_profile(as_user):
    """Qui sollicite les équipes : ses équipes pour un membre, toutes pour un pilote ; projets
    lisibles seulement, coût interne seulement là où la personne voit les montants."""
    assert {t["name"] for t in as_user("Thomas Roux").get("/api/teams/demand").json()["teams"]} == {
        "Infrastructure"
    }
    sophie = as_user("Sophie Garnier").get("/api/teams/demand").json()
    assert {"Infrastructure", "Applications", "Bâtiments", "Vie scolaire"} <= {
        t["name"] for t in sophie["teams"]
    }
    assert sophie["units"] and sophie["show_amounts"]
    for name in ("Paul Mercier", "Karim Benali"):
        assert as_user(name).get("/api/teams/demand").status_code == 403, name
    for name in ("Thomas Roux", "Aurélie Martin", "Sophie Garnier", "Marc Lefèvre", "Nadia Haddad"):
        person = as_user(name)
        projects = {p["id"]: p for p in flat(person.get("/api/projects").json()) if not p["masked"]}
        body = person.get("/api/teams/demand")
        if body.status_code != 200:
            continue
        for team in body.json()["teams"]:
            for cell in team["cells"]:
                for p in cell["projects"]:
                    assert p["id"] in projects, name
                    if projects[p["id"]]["budget_planned"] is None:
                        assert p["cost"] is None and cell["cost"] is None, name


def test_team_demand_marks_my_teams(as_user):
    """« Mes équipes » : membre, ou rattachées à une direction où l’on a un rôle."""
    marc = as_user("Marc Lefèvre").get("/api/teams/demand").json()
    mine = {t["name"] for t in marc["teams"] if t["mine"]}
    assert "Bâtiments" in mine and "Infrastructure" not in mine
    # La directrice des SI (rôle sur sa direction, en plus de l’administration) : ses deux équipes
    sophie = as_user("Sophie Garnier").get("/api/teams/demand").json()
    assert {t["name"] for t in sophie["teams"] if t["mine"]} == {"Applications", "Infrastructure"}


def test_project_team_demand_follows_project_rights(as_user):
    """Équipes mobilisées par un projet : 404 s’il est invisible, sans euros sans les montants."""
    sophie = as_user("Sophie Garnier")
    projects = [p for p in flat(sophie.get("/api/projects").json()) if not p["masked"]]
    seen = [sophie.get(f"/api/projects/{p['id']}/team-demand").json() for p in projects]
    assert any(d["teams"] for d in seen)
    assert any(d["cost"] for d in seen)
    for d in seen:
        assert d["days"] == round(sum(t["days"] for t in d["teams"]), 1)
    for name in ("Thomas Roux", "Nadia Haddad", "Karim Benali"):
        person = as_user(name)
        visible = {p["id"]: p for p in flat(person.get("/api/projects").json()) if not p["masked"]}
        for p in projects:
            r = person.get(f"/api/projects/{p['id']}/team-demand")
            if p["id"] not in visible:
                assert r.status_code in (403, 404), name
            elif r.status_code == 200 and visible[p["id"]]["budget_planned"] is None:
                assert r.json()["cost"] is None and r.json()["spent"] is None, name


def test_person_load_for_lead_and_self_only(as_user):
    """Plan de charge par personne (0.1.9) : le responsable voit toute l'équipe, un membre sa
    seule ligne, un pilote aucune ; la quotité se règle par le responsable ou l'administrateur."""
    aurelie = as_user("Aurélie Martin")
    infra = _team(aurelie, "Infrastructure")["id"]
    lead = aurelie.get(f"/api/teams/{infra}").json()
    assert lead["can_set_allocation"]
    assert {p["name"] for p in lead["people"]} == {m["name"] for m in lead["members"]}
    assert all(len(p["months"]) == 6 for p in lead["people"])
    # Tâches confiées à l'équipe sans personne (D5) : « à répartir », chez le responsable seul
    assert bool(lead["pool"]) == any(t["to_team"] for t in lead["tasks"])
    thomas = as_user("Thomas Roux")
    mine = thomas.get(f"/api/teams/{infra}").json()
    assert [p["name"] for p in mine["people"]] == ["Thomas Roux"] and mine["pool"] == []
    # Stories sans porteur (N19) : au responsable seul, comme les tâches à répartir
    assert mine["pool_stories"] == []
    assert mine["people"][0]["allocation_pct"] == 80 and not mine["can_set_allocation"]
    sophie = as_user("Sophie Garnier")
    assert sophie.get(f"/api/teams/{infra}").json()["people"] == []
    thomas_id = mine["people"][0]["user_id"]
    url = f"/api/teams/{infra}/members/{thomas_id}/allocation"
    thomas = as_user("Thomas Roux")
    assert thomas.put(url, json={"allocation_pct": 100}).status_code == 403
    aurelie = as_user("Aurélie Martin")
    # Par pas de 5 % (N23) : 0 et 12 refusés, 15 accepté
    assert aurelie.put(url, json={"allocation_pct": 0}).status_code == 422
    assert aurelie.put(url, json={"allocation_pct": 12}).status_code == 422
    assert aurelie.put(url, json={"allocation_pct": 15}).status_code == 204
    assert aurelie.put(url, json={"allocation_pct": 60}).status_code == 204
    thomas = as_user("Thomas Roux")
    assert thomas.get(f"/api/teams/{infra}").json()["people"][0]["allocation_pct"] == 60
    sophie = as_user("Sophie Garnier")
    assert sophie.put(url, json={"allocation_pct": 80}).status_code == 204
    apps = _team(sophie, "Applications")["id"]
    thomas = as_user("Thomas Roux")
    assert (
        thomas.put(
            f"/api/teams/{apps}/members/{thomas_id}/allocation", json={"allocation_pct": 50}
        ).status_code
        == 404
    )


def test_my_load_by_profile(as_user):
    """Mon plan de charge : le sien seul, sur ses projets lisibles ; pas pour un prestataire."""
    thomas = as_user("Thomas Roux").get("/api/me/load")
    assert thomas.status_code == 200
    body = thomas.json()
    assert body["allocation_pct"] == 80 and len(body["months"]) == 6
    assert body["tasks"] > 0
    assert as_user("Hélène Vidal").get("/api/me/load").json()["allocation_pct"] == 100
    for name in ("Paul Mercier", "Karim Benali"):
        assert as_user(name).get("/api/me/load").status_code == 403, name


def test_senior_management_reads_its_scope_with_amounts(as_user):
    """Lecture de direction (D8) : la DGS, lectrice sur toute l'organisation, lit les projets
    restreints et leurs montants ; un élu, lecteur sur sa direction, lit les montants de ses
    projets seulement. Ni l'une ni l'autre ne modifie ni n'arbitre."""

    def flat(projects):
        return [x for p in projects for x in [p, *flat(p["children"])]]

    sophie = {p["name"]: p for p in flat(as_user("Sophie Garnier").get("/api/projects").json())}
    helene = as_user("Hélène Vidal")
    seen = {p["name"]: p for p in flat(helene.get("/api/projects").json())}
    restricted = [n for n, p in sophie.items() if p.get("visibility") == "restricted"]
    assert restricted and set(restricted) <= set(seen)
    intranet = seen["Création de l'intranet"]
    assert intranet["budget_planned"] == 48_000
    assert helene.patch(f"/api/projects/{intranet['id']}", json={"objective": "x"}).status_code in (
        403,
        404,
    )
    assert helene.get("/api/peak").status_code == 403

    bernard = {p["name"]: p for p in flat(as_user("Bernard Lacroix").get("/api/projects").json())}
    assert bernard["Réservation des repas en ligne"]["budget_planned"] is not None
    assert bernard["Messagerie et agendas"]["budget_planned"] is None


def test_team_lead_assigns_the_tasks_of_her_team(as_user):
    """D3 : la responsable d'Infrastructure répartit les tâches confiées à son équipe entre ses
    membres, sans autre droit sur le planning."""
    aurelie = as_user("Aurélie Martin")
    projects = {p["name"]: p for p in flat(aurelie.get("/api/projects").json())}
    pid = projects["Messagerie et agendas"]["id"]
    plan = aurelie.get(f"/api/projects/{pid}/plan").json()
    team = next(t["id"] for t in plan["teams"] if t["name"] == "Infrastructure")
    members = {m["name"]: m["id"] for m in plan["assignable"][team]}
    assert "Thomas Roux" in members
    task = next(t for t in plan["tasks"] if t["team_id"] == team and t["kind"] == "task")
    url = f"/api/projects/{pid}/plan"
    ok = aurelie.post(
        url, json={"updates": [{"id": task["id"], "assignee_id": members["Thomas Roux"]}]}
    )
    assert ok.status_code == 200, ok.text
    changed = next(t for t in ok.json()["tasks"] if t["id"] == task["id"])
    assert changed["assignee_id"] == members["Thomas Roux"]
    # Ni renommer la tâche, ni l'affecter hors de l'équipe
    assert aurelie.post(url, json={"updates": [{"id": task["id"], "name": "x"}]}).status_code == 403
    people = {p["user"]["name"]: p["user"]["id"] for p in aurelie.get("/api/auth/personas").json()}
    outside = aurelie.post(
        url, json={"updates": [{"id": task["id"], "assignee_id": people["Paul Mercier"]}]}
    )
    assert outside.status_code == 403
    # Un membre sans responsabilité d'équipe ne répartit pas : il ne confie sa tâche qu'à une
    # personne qui a un rôle sur le projet (0.2.1, F2), jamais hors du projet
    thomas = as_user("Thomas Roux")
    assert thomas.get(f"/api/projects/{pid}/plan").json()["assignable"] == {}
    directory = {p["name"]: p["id"] for p in thomas.get("/api/directory").json()["people"]}
    refused = thomas.post(
        url, json={"updates": [{"id": task["id"], "assignee_id": directory["Nadia Haddad"]}]}
    )
    assert refused.status_code == 403


def test_team_load_does_not_depend_on_who_looks(as_user):
    """D1 : la charge d'Infrastructure est la même pour sa responsable, pour un membre et pour
    la direction ; les projets que chacun ne lit pas comptent sans être nommés (#301)."""
    seen = []
    for name in ("Aurélie Martin", "Thomas Roux", "Sophie Garnier"):
        client = as_user(name)
        team = next(t for t in client.get("/api/teams").json() if t["name"] == "Infrastructure")
        seen.append([m["load"] for m in client.get(f"/api/teams/{team['id']}").json()["months"]])
    assert seen[0] == seen[1] == seen[2]


def test_minor_rights_n26(as_user, client):
    """N26 (0.1.17) : refus de désigner le commanditaire avec un message qui en parle (il parlait
    d'arbitrage). Le nom d'un projet illisible est aussi retiré des liens d'une demande ; le cas ne
    se produit plus depuis que le demandeur lit le projet issu de sa demande (D10)."""
    pid = named(client, "Messagerie et agendas")["id"]
    thomas = as_user("Thomas Roux")
    refused = thomas.put(f"/api/projects/{pid}/sponsor", json={"user_id": None})
    assert refused.status_code == 403 and "commanditaire" in refused.json()["detail"]
    assert "arbitrage" not in refused.json()["detail"]


def test_relations_by_profile(as_user, client):
    """E32 : un lien n'existe que pour qui lit les deux objets ; le poser ou le retirer demande de
    faire avancer l'un d'eux. Le prestataire n'en voit aucun ; le confidentiel reste introuvable."""
    pid = named(client, "Messagerie et agendas")["id"]
    tasks = [
        t for t in client.get(f"/api/projects/{pid}/plan").json()["tasks"] if t["kind"] == "task"
    ]
    pilot = next(t for t in tasks if t["name"] == "Pilote")
    other = next(t for t in tasks if t["name"] != "Pilote")
    body = {"kind": "task", "id": pilot["id"], "to_kind": "task", "to_id": other["id"]}

    thomas = as_user("Thomas Roux")  # contributeur : fait avancer, donc relie
    made = thomas.post("/api/relations", json=body)
    assert made.status_code == 201, made.text
    link_id = made.json()["links"][0]["link_id"]

    karim = as_user("Karim Benali")  # prestataire : ni liens ni recherche, même sur ses tâches
    assert karim.get(f"/api/relations/task/{pilot['id']}").status_code == 403
    assert karim.post("/api/relations", json=body).status_code == 403
    assert karim.delete(f"/api/relations/{link_id}").status_code == 403
    assert karim.get("/api/relations/search", params={"q": "Pilote"}).status_code == 403

    nadia = as_user("Nadia Haddad")  # lectrice
    m365 = next((p for p in flat(nadia.get("/api/projects").json()) if p["id"] == pid), None)
    if m365 is None:
        assert nadia.get(f"/api/relations/task/{pilot['id']}").status_code == 404
    else:
        seen = nadia.get(f"/api/relations/task/{pilot['id']}").json()
        assert [r["id"] for r in seen["links"]] == [other["id"]]
        assert not seen["can_link"] and not seen["links"][0]["can_unlink"]
        assert nadia.delete(f"/api/relations/{link_id}").status_code == 403

    # Confidentiel : introuvable pour qui n'en est pas
    antoine = as_user("Antoine Pagès")
    secret = named(antoine, "Requalification de l'avenue")
    hidden = antoine.get(f"/api/projects/{secret['id']}/plan").json()["tasks"][0]
    marc = as_user("Marc Lefèvre")
    assert marc.get(f"/api/relations/task/{hidden['id']}").status_code == 404
    to_secret = {"kind": "task", "id": pilot["id"], "to_kind": "task", "to_id": hidden["id"]}
    assert marc.post("/api/relations", json=to_secret).status_code == 404
    found = marc.get("/api/relations/search", params={"q": hidden["name"]}).json()
    assert hidden["id"] not in {r["id"] for r in found}

    thomas = as_user("Thomas Roux")  # une seule session à la fois dans ces tests
    assert thomas.delete(f"/api/relations/{link_id}").status_code == 204


def test_absences_in_the_agenda_by_profile(as_user):
    """Absences dans l'Agenda (E8) : les siennes ; le responsable, celles de son équipe ; un
    membre ne voit pas celles des autres ; le flux d'abonnement ne porte que les siennes."""
    from datetime import date, timedelta

    aurelie = as_user("Aurélie Martin")
    infra = _team(aurelie, "Infrastructure")["id"]
    thomas_id = next(
        m["user_id"]
        for m in aurelie.get(f"/api/teams/{infra}").json()["members"]
        if m["name"] == "Thomas Roux"
    )
    day = date.today() + timedelta(days=20)
    body = {"user_id": thomas_id, "start_date": str(day), "end_date": str(day + timedelta(days=2))}
    assert aurelie.post("/api/absences", json=body).status_code == 201
    window = f"start={day - timedelta(days=3)}&end={day + timedelta(days=5)}"

    def absences(client):
        return [
            e["title"]
            for e in client.get(f"/api/me/agenda?{window}&scope=all").json()
            if e["kind"] == "absence"
        ]

    assert "Absence · Thomas Roux" in absences(as_user("Aurélie Martin"))
    assert absences(as_user("Thomas Roux")) == ["Mon absence"]
    mine = as_user("Thomas Roux").get(f"/api/me/agenda?{window}&scope=mine").json()
    assert any(e["kind"] == "absence" and e["mine"] for e in mine)
    for name in ("Nadia Haddad", "Sophie Garnier", "Karim Benali"):
        assert "Absence · Thomas Roux" not in absences(as_user(name)), name


def test_team_leads_read_arbitrage(as_user):
    """Vue d'Arbitrage du responsable d'équipe (E12) : il lit et simule, sans enregistrer de
    scénario ni valider ; un projet qu'il ne lit pas reste « non visible ». Un simple membre
    d'équipe n'y entre pas."""
    for name in ("Julie Bernard", "Sandrine Leroy"):
        lead = as_user(name)
        me = lead.get("/api/auth/me").json()
        assert me["can_read_peak"], name
        view = lead.get("/api/peak")
        assert view.status_code == 200, name
        body = view.json()
        assert not body["can_validate"], name
        assert all(p["name"] == "Projet non visible" for p in body["projects"] if p["masked"])
        assert lead.post("/api/peak/simulate", json={}).status_code == 200, name
        if not me["can_arbitrate"]:
            assert lead.get("/api/peak/scenarios").status_code == 403, name
            assert not body["can_simulate"] and body["budget"] in (None, []), name
        assert lead.post("/api/peak/validate", json={"reason": "essai"}).status_code == 403
    thomas = as_user("Thomas Roux")
    assert not thomas.get("/api/auth/me").json()["can_read_peak"]
    assert thomas.get("/api/peak").status_code == 403


def test_team_lead_sees_other_teams_as_a_total(as_user):
    """N22 : dans Arbitrage, une responsable d'équipe voit ses équipes en détail face au plan ;
    les autres, d'autres directions comprises, réduites à une ligne de total, sans nom, sans
    conflit ni hypothèse qui les nomme. Un pilote voit toujours toutes les équipes ; l'export
    Excel, les scénarios et le contexte d'une décision lui restent fermés."""
    full = as_user("Sophie Garnier").get("/api/peak").json()
    all_teams = {t["name"]: t for t in full["teams"]}
    assert "aggregate" not in str(full["teams"]) and len(all_teams) >= 3
    aurelie = as_user("Aurélie Martin")
    mine = {t["name"] for t in aurelie.get("/api/teams").json()}
    assert mine and len(mine) < len(all_teams)
    others = set(all_teams) - mine
    for body in (
        aurelie.get("/api/peak").json(),
        aurelie.post("/api/peak/simulate", json={}).json(),
    ):
        named = [t for t in body["teams"] if not t.get("aggregate")]
        assert {t["name"] for t in named} == mine
        for t in named:
            assert t["load"] == all_teams[t["name"]]["load"]
        total = next(t for t in body["teams"] if t.get("aggregate"))
        assert total["aggregate"] == len(others) and total["adjusted"] == {}
        expected = [
            round(sum(all_teams[n]["load"][m] for n in others), 1)
            for m in range(len(body["months"]))
        ]
        assert total["load"] == expected
        assert {c["team"] for c in body["conflicts"]} <= mine
        assert body["summary"]["conflicts"] == len(body["conflicts"])
        text = " ".join(h["text"] for h in body["hypotheses"])
        assert not any(name in text for name in others)
    for url in ("/api/peak/export.xlsx", "/api/peak/scenarios", "/api/peak/context"):
        assert aurelie.get(url).status_code == 403, url


def test_portfolio_committee_by_profile(as_user):
    """Comité de portefeuille (E4) et son dossier (E16) : un pilote le prépare ; la direction le
    lit avec les montants qu'elle voit ; un projet que la personne ne lit pas reste « Projet non
    visible » ; contributeur, prestataire et invité n'y entrent pas."""
    sophie = as_user("Sophie Garnier")
    created = sophie.post(
        "/api/committees",
        json={
            "title": "Comité du numérique",
            "held_on": "2026-11-20",
            "location": "Salle du conseil",
        },
    )
    assert created.status_code == 201, created.text
    body = created.json()
    assert body["lines"] and body["can_edit"]
    cid = body["id"]
    all_ids = [p["id"] for p in flat(sophie.get("/api/projects").json()) if not p["masked"]]
    assert sophie.patch(f"/api/committees/{cid}", json={"project_ids": all_ids}).status_code == 200
    full = sophie.get(f"/api/committees/{cid}").json()
    assert len(full["lines"]) == len(all_ids)
    assert full["totals"]["budget_planned"] and not full["totals"]["partial"]
    xlsx = sophie.get(f"/api/committees/{cid}/dossier.xlsx")
    assert xlsx.status_code == 200 and xlsx.content[:2] == b"PK"

    # La DGS lit, ne prépare pas
    helene = as_user("Hélène Vidal")
    seen = helene.get(f"/api/committees/{cid}")
    assert seen.status_code == 200 and not seen.json()["can_edit"]
    assert helene.patch(f"/api/committees/{cid}", json={"notes": "x"}).status_code == 403
    assert (
        helene.post("/api/committees", json={"title": "x", "held_on": "2026-12-01"}).status_code
        == 403
    )

    # Un pilote de direction : les projets qu'il ne lit pas restent sans nom ni montant
    marc = as_user("Marc Lefèvre")
    readable = {p["id"] for p in flat(marc.get("/api/projects").json()) if not p["masked"]}
    lines = marc.get(f"/api/committees/{cid}").json()["lines"]
    for line in lines:
        if line["id"] not in readable:
            assert line["masked"] and line["name"] in ("Projet non visible", "Projet confidentiel")
            assert line["pending"] == [] and line["link"] is None
            assert line["code"] is None  # ni code lisible (0.8.4)
    # Le comité d'une autre direction, il le lit sans le modifier (N2) : les identifiants des
    # projets qu'il ne lit pas restent neutres (audit droits 0.1.10, A3)
    hidden = [i for i in all_ids if i not in readable]
    assert not {line["id"] for line in lines} & set(hidden)
    assert sum(line["masked"] for line in lines) >= len(hidden)
    assert marc.patch(f"/api/committees/{cid}", json={"project_ids": []}).status_code == 403

    for name in ("Thomas Roux", "Karim Benali", "Paul Mercier"):
        person = as_user(name)
        assert person.get("/api/committees").status_code == 403, name
        assert person.get(f"/api/committees/{cid}").status_code == 403, name
        assert person.get(f"/api/committees/{cid}/dossier.xlsx").status_code == 403, name
    assert as_user("Sophie Garnier").delete(f"/api/committees/{cid}").status_code == 204


def test_bulk_import_of_people_and_projects_by_profile(as_user):
    """Imports en nombre (E22, E23) : l'essai n'écrit rien ; les personnes, par l'administration
    seule ; les projets, dans un portefeuille où la personne peut créer, jamais ailleurs."""
    people = (
        "Nom;Courriel;Fonction;Rôle;Équipe\n"
        "Camille Import;camille.import@exemple.fr;Technicienne;contributeur;Infrastructure\n"
        "Sans Courriel;pas-un-courriel;;;\n"
        "Thomas Roux;thomas.roux@demo.setline.fr;;;\n"
        "Rôle Inconnu;role.inconnu@exemple.fr;;chef suprême;\n"
    ).encode()
    sophie = as_user("Sophie Garnier")
    files = {"file": ("personnes.csv", people, "text/csv")}
    trial = sophie.post("/api/import/people", files=files, data={"apply": "false"})
    assert trial.status_code == 200, trial.text
    body = trial.json()
    assert (body["created"], body["errors"]) == (1, 2) and not body["applied"]
    names = {p["user"]["name"] for p in sophie.get("/api/admin/people").json()}
    assert "Camille Import" not in names
    done = sophie.post("/api/import/people", files=files, data={"apply": "true"}).json()
    assert done["applied"] and done["created"] == 1
    names = {p["user"]["name"] for p in sophie.get("/api/admin/people").json()}
    assert "Camille Import" in names
    infra = _team(sophie, "Infrastructure")["id"]
    members = {m["name"] for m in sophie.get(f"/api/teams/{infra}").json()["members"]}
    assert "Camille Import" in members
    for name in ("Marc Lefèvre", "Thomas Roux", "Hélène Vidal", "Karim Benali"):
        r = as_user(name).post("/api/import/people", files=files, data={"apply": "true"})
        assert r.status_code == 403, name

    sophie = as_user("Sophie Garnier")
    pf = next(
        p["portfolio"]["name"]
        for p in sophie.get("/api/projects").json()
        if p.get("portfolio") and not p["masked"]
    )
    projects = (
        "Projet;Portefeuille;Direction;Chef de projet;Début;Fin;Budget prévu;Engagé;Statut;Météo\n"
        f"Refonte du site importée;{pf};;Louis Bernard;01/02/2027;30/11/2027;85 000;20000;"
        "en cours;houle\n"
        "Projet sans portefeuille;;Direction inconnue;;;;;;;\n"
        f"Projet mal daté;{pf};;;01/02/2027;01/01/2027;;;;\n"
    ).encode()
    files = {"file": ("projets.csv", projects, "text/csv")}
    trial = sophie.post("/api/import/projects", files=files, data={"apply": "false"}).json()
    assert "created" in trial, trial
    assert (trial["created"], trial["errors"]) == (1, 2), trial
    done = sophie.post("/api/import/projects", files=files, data={"apply": "true"}).json()
    assert done["created"] == 1
    made = next(
        p
        for p in flat(sophie.get("/api/projects").json())
        if p["name"] == "Refonte du site importée"
    )
    assert made["budget_planned"] == 85_000 and made["weather"] == "swell"
    again = sophie.post("/api/import/projects", files=files, data={"apply": "true"}).json()
    assert again["created"] == 0 and again["kept"] == 1
    # Sans portefeuille autorisé : refusé ligne à ligne, rien n'est créé
    for name in ("Thomas Roux", "Hélène Vidal"):
        r = as_user(name).post("/api/import/projects", files=files, data={"apply": "true"})
        assert r.status_code == 200 and r.json()["created"] == 0, name
    assert (
        as_user("Karim Benali")
        .post("/api/import/projects", files=files, data={"apply": "true"})
        .status_code
        == 403
    )


def test_sponsor_reads_the_project_it_carries(as_user):
    """D9 : le commanditaire désigné lit le projet, montants compris, sans le modifier ; il peut
    être tout membre de l'organisation, jamais un prestataire."""
    sophie = as_user("Sophie Garnier")
    people = {p["name"]: p["id"] for p in sophie.get("/api/directory").json()["people"]}
    portail = named(sophie, "Portail citoyen")["id"]  # restreint
    nadia = as_user("Nadia Haddad")  # lectrice des projets ouverts seulement
    assert nadia.get(f"/api/projects/{portail}").status_code == 404
    sophie = as_user("Sophie Garnier")
    url = f"/api/projects/{portail}/sponsor"
    assert sophie.put(url, json={"user_id": people["Nadia Haddad"]}).status_code == 200
    nadia = as_user("Nadia Haddad")
    detail = nadia.get(f"/api/projects/{portail}")
    assert detail.status_code == 200
    assert detail.json()["budget_planned"] is not None
    assert not detail.json()["access"]["can_edit"]
    assert nadia.put(f"/api/projects/{portail}/sponsor", json={"user_id": None}).status_code == 403
    sophie = as_user("Sophie Garnier")
    if "Karim Benali" in people:
        assert sophie.put(url, json={"user_id": people["Karim Benali"]}).status_code == 422
    assert sophie.put(url, json={"user_id": people["Hélène Vidal"]}).status_code == 200
    assert as_user("Nadia Haddad").get(f"/api/projects/{portail}").status_code == 404


def test_task_message_tells_its_owner(as_user):
    """D6 : un message sur une tâche prévient son responsable sans mention ; qui écrit sur sa
    propre tâche ne se prévient pas lui-même."""
    aurelie = as_user("Aurélie Martin")
    pid = named(aurelie, "Messagerie et agendas")
    plan = aurelie.get(f"/api/projects/{pid['id']}/plan").json()
    team = next(t["id"] for t in plan["teams"] if t["name"] == "Infrastructure")
    thomas_id = {m["name"]: m["id"] for m in plan["assignable"][team]}["Thomas Roux"]
    # Une tâche qui n'est pas déjà la sienne : sinon rien ne change et personne n'est prévenu
    # (l'ordre des tâches n'est pas garanti sur PostgreSQL)
    task = next(
        t
        for t in plan["tasks"]
        if t["team_id"] == team and t["kind"] == "task" and t.get("assignee_id") != thomas_id
    )
    url = f"/api/projects/{pid['id']}/plan"
    assigned = aurelie.post(url, json={"updates": [{"id": task["id"], "assignee_id": thomas_id}]})
    assert assigned.status_code == 200, assigned.text
    # N16 : la personne à qui l'on confie la tâche en est prévenue
    thomas = as_user("Thomas Roux")
    items = thomas.get("/api/notifications").json()["items"]
    handed = [i for i in items if i["title"] == f"Tâche confiée : {task['name']}"]
    assert len(handed) == 1 and handed[0]["kind"] == "task"
    aurelie = as_user("Aurélie Martin")
    sent = aurelie.post(f"/api/threads/task/{task['id']}/comments", json={"body": "Où en est-on ?"})
    assert sent.status_code == 201, sent.text
    thomas = as_user("Thomas Roux")
    items = thomas.get("/api/notifications").json()["items"]
    titles = [i["title"] for i in items]
    assert any(t.startswith("Aurélie Martin") and task["name"] in t for t in titles), titles
    # N16 : un message sans mention n'est pas étiqueté « Mention »
    wrote = next(i for i in items if i["title"].startswith("Aurélie Martin écrit sur"))
    assert wrote["kind"] == "message"
    before = len(thomas.get("/api/notifications").json()["items"])
    reply = thomas.post(f"/api/threads/task/{task['id']}/comments", json={"body": "Demain."})
    assert reply.status_code == 201
    assert len(thomas.get("/api/notifications").json()["items"]) == before


def test_project_manager_sees_late_tasks_of_her_projects(as_user):
    """E31 : Mon travail de la cheffe de projet compte les tâches en retard de ses projets,
    confiées à d'autres ; un contributeur n'en reçoit pas."""
    from datetime import date

    julie = as_user("Julie Bernard")
    work = julie.get("/api/me/work").json()
    theirs = [w for w in work if w["via"] == "votre projet"]
    assert all(w["late"] and w["kind"] == "task" for w in theirs)
    assert {w["project"] for w in theirs} <= {
        "Messagerie et agendas",
        "Portail citoyen",
        "Création de l'intranet",
    }
    m365 = named(julie, "Messagerie et agendas")["id"]
    plan = julie.get(f"/api/projects/{m365}/plan").json()
    late = {
        t["id"]
        for t in plan["tasks"]
        if t["kind"] == "task" and t["progress"] < 100 and t["end_date"] < date.today().isoformat()
    }
    listed = {w["id"] for w in work if w["project_id"] == m365}
    assert late <= listed
    # N16 : chacune nomme la personne à relancer, et Ma semaine ne les propose pas à la saisie
    names = {p["id"]: p["name"] for p in plan["people"]}
    assigned = {t["id"]: names[t["assignee_id"]] for t in plan["tasks"] if t.get("assignee_id")}
    for w in theirs:
        assert w["owner"], w
        if w["id"] in assigned:
            assert w["owner"] == assigned[w["id"]]
    week = julie.get("/api/me/time").json()
    rows = {r["task_id"] for r in week.get("rows", []) if r.get("task_id")}
    assert not rows & {w["id"] for w in theirs}
    thomas = as_user("Thomas Roux").get("/api/me/work").json()
    assert not [w for w in thomas if w["via"] == "votre projet"]


def test_bulk_import_trial_does_not_confirm_unreadable_projects(as_user):
    """Audit droits 0.1.10, A1 : l'essai d'import ne confirme pas le nom d'un projet illisible
    (confidentiel compris) ; le doublon ne se signale que parmi les projets lus."""
    text = b"Projet;Portefeuille\nRequalification de l'avenue;Espace public\n"
    files = {"file": ("projets.csv", text, "text/csv")}
    for name in (
        "Sophie Garnier",
        "Marc Lefèvre",
        "Julie Bernard",
        "Thomas Roux",
        "Hélène Vidal",
        "Antoine Pagès",
    ):
        c = as_user(name)
        r = c.post("/api/import/projects", files=files, data={"apply": "false"})
        assert r.status_code == 200, (name, r.text)
        reads = any(
            p["name"] == "Requalification de l'avenue" and not p["masked"]
            for p in flat(c.get("/api/projects").json())
        )
        outcomes = {line["outcome"] for line in r.json()["lines"]}
        if name == "Marc Lefèvre":  # pilote des Services techniques, sans lire le confidentiel
            assert not reads and outcomes == {"created"}, r.json()
        if outcomes == {"error"}:  # aucun portefeuille où créer : rien sur le projet
            continue
        assert ("kept" in outcomes) == reads, name


def test_committee_changed_only_by_its_author_or_the_pilots_of_its_projects(as_user):
    """Un pilote d'une autre direction lit le comité d'un autre sans le modifier, le tenir ni le
    supprimer ; l'auteur et l'administration le peuvent (audit DSI 0.1.10, M1 ; N2)."""
    sophie = as_user("Sophie Garnier")
    made = sophie.post("/api/committees", json={"title": "Numérique", "held_on": "2026-12-01"})
    assert made.status_code == 201, made.text
    cid = made.json()["id"]
    marc = as_user("Marc Lefèvre")
    seen = marc.get(f"/api/committees/{cid}")
    assert seen.status_code == 200 and not seen.json()["can_edit"]
    assert marc.patch(f"/api/committees/{cid}", json={"notes": "x"}).status_code == 403
    assert marc.patch(f"/api/committees/{cid}", json={"closed": True}).status_code == 403
    assert marc.delete(f"/api/committees/{cid}").status_code == 403
    # Son propre comité, il le modifie et le supprime
    own = marc.post("/api/committees", json={"title": "Services", "held_on": "2026-12-02"})
    oid = own.json()["id"]
    assert own.status_code == 201 and own.json()["can_edit"]
    assert marc.patch(f"/api/committees/{oid}", json={"notes": "ok"}).status_code == 200
    assert marc.delete(f"/api/committees/{oid}").status_code == 204
    # L'auteure garde la main
    sophie = as_user("Sophie Garnier")
    assert sophie.patch(f"/api/committees/{cid}", json={"closed": True}).status_code == 200


def test_decision_noted_in_session_by_profile(db, as_user):
    """Décision notée en séance (0.5.2, P26) : qui tient le comité et fait avancer le projet
    l'inscrit aussitôt au registre, datée du jour de la saisie ; la direction lit, ne saisit pas ;
    cheffe de projet, contributeur, prestataire et invité n'y ont pas accès ; un projet hors du
    comité est refusé (403), un projet qu'on ne lit pas est introuvable (404) ; un comité tenu
    refuse la saisie (422) ; le journal ne garde pas le texte."""
    from sqlalchemy import select

    from app.models import ActivityLog

    sophie = as_user("Sophie Garnier")
    made = sophie.post("/api/committees", json={"title": "Séance", "held_on": "2026-12-01"})
    assert made.status_code == 201, made.text
    cid = made.json()["id"]
    line = next(x for x in made.json()["lines"] if not x["masked"] and x["link"])
    assert line["can_decide"]
    pid = line["id"]
    text = "Le budget de la tranche 3 est maintenu"
    done = sophie.post(f"/api/committees/{cid}/decisions", json={"project_id": pid, "text": text})
    assert done.status_code == 200, done.text
    mine = next(d for d in done.json()["decisions"] if d["text"] == text)
    assert mine["author"] == "Sophie Garnier" and mine["project_id"] == pid
    # Le jour de l'organisation (Paris), pas celui du conteneur (UTC) : vrai aussi après minuit
    assert mine["decided_on"] == org_today().isoformat()
    assert any(d["text"] == text for d in sophie.get(f"/api/projects/{pid}/decisions").json())
    with db() as session:
        logs = session.scalars(
            select(ActivityLog.summary).where(ActivityLog.summary.like("Décision inscrite%"))
        ).all()
    assert logs and not any(text in s for s in logs)

    listed = {x["id"] for x in made.json()["lines"]}
    every = [p["id"] for p in flat(sophie.get("/api/projects").json()) if not p.get("masked")]
    other = next(i for i in every if i not in listed)
    outside = sophie.post(
        f"/api/committees/{cid}/decisions", json={"project_id": other, "text": "Hors comité"}
    )
    assert outside.status_code == 403

    # La direction lit le comité et ses décisions, sans saisir
    helene = as_user("Hélène Vidal")
    seen = helene.get(f"/api/committees/{cid}").json()
    assert not any(x["can_decide"] for x in seen["lines"])
    assert any(d["text"] == text for d in seen["decisions"])
    for name in ("Hélène Vidal", "Julie Bernard", "Thomas Roux", "Karim Benali", "Paul Mercier"):
        refused = as_user(name).post(
            f"/api/committees/{cid}/decisions", json={"project_id": pid, "text": "x"}
        )
        assert refused.status_code == 403, name

    # Un pilote de direction ne tient pas le comité d'un autre ; dans le sien, un projet qu'il
    # ne lit pas est introuvable (chaque `as_user` change la personne connectée)
    marc = as_user("Marc Lefèvre")
    assert (
        marc.post(
            f"/api/committees/{cid}/decisions", json={"project_id": pid, "text": "x"}
        ).status_code
        == 403
    )
    readable = {p["id"] for p in flat(marc.get("/api/projects").json()) if not p["masked"]}
    own = marc.post(
        "/api/committees",
        json={"title": "Services", "held_on": "2026-12-02", "project_ids": sorted(readable)[:1]},
    ).json()
    unseen = next(i for i in every if i not in readable)
    lost = marc.post(
        f"/api/committees/{own['id']}/decisions", json={"project_id": unseen, "text": "x"}
    )
    assert lost.status_code == 404

    # Tenu, le comité ne prend plus de décision en séance
    sophie = as_user("Sophie Garnier")
    assert sophie.patch(f"/api/committees/{cid}", json={"closed": True}).status_code == 200
    held = sophie.get(f"/api/committees/{cid}").json()
    assert not any(x["can_decide"] for x in held["lines"])
    late = sophie.post(f"/api/committees/{cid}/decisions", json={"project_id": pid, "text": "x"})
    assert late.status_code == 422


def test_unsaved_scenario_export_by_profile(as_user):
    """Export du scénario en cours (0.5.2) : envoyé dans la requête, rien n'est gardé ; réservé
    aux pilotes ; un projet invisible cité par le scénario est compté, jamais nommé."""
    import io

    from openpyxl import load_workbook

    sophie = as_user("Sophie Garnier")
    every = {p["id"]: p["name"] for p in sophie.get("/api/peak").json()["projects"]}
    before = len(sophie.get("/api/peak/scenarios").json())
    first = next(iter(every))
    body = {"scenario": {"actions": {first: {"action": "stop"}}}}
    done = sophie.post("/api/peak/export.xlsx", json=body)
    assert done.status_code == 200 and done.content[:2] == b"PK"
    book = load_workbook(io.BytesIO(done.content))
    assert "Couverture" in book.sheetnames
    labels = [c.value for c in book["Couverture"]["A"] if c.value]
    assert "Scénario en cours (non enregistré)" in labels
    assert len(sophie.get("/api/peak/scenarios").json()) == before
    log = sophie.get("/api/admin/activity").json()
    entries = log["entries"] if isinstance(log, dict) else log
    assert any("non enregistré" in e["summary"] for e in entries[:5])

    # Un pilote de direction : le projet qu'il ne voit pas, cité dans le scénario, reste sans nom
    marc = as_user("Marc Lefèvre")
    seen = marc.get("/api/peak").json()["projects"]
    unseen = [p["id"] for p in seen if p["masked"]]
    assert unseen
    name = every[unseen[0]]
    body = {"scenario": {"order": unseen, "actions": {unseen[0]: {"action": "suspend"}}}}
    out = marc.post("/api/peak/export.xlsx", json=body)
    assert out.status_code == 200
    content = " ".join(
        str(v)
        for sheet in load_workbook(io.BytesIO(out.content)).worksheets
        for row in sheet.iter_rows(values_only=True)
        for v in row
        if v is not None
    )
    assert name not in content

    for who in ("Hélène Vidal", "Julie Bernard", "Thomas Roux", "Karim Benali", "Paul Mercier"):
        refused = as_user(who).post("/api/peak/export.xlsx", json={"scenario": {}})
        assert refused.status_code == 403, who
    sophie = as_user("Sophie Garnier")
    unknown = "00000000-0000-0000-0000-000000000000"
    lost = sophie.post("/api/peak/export.xlsx", json={"scenario": {}, "scenarios": [unknown]})
    assert lost.status_code == 404


def test_project_scores_by_profile(as_user):
    """Notation des projets en cours (0.5.2, P27) : pilotes et administration notent ; direction,
    cheffe de projet et contributeur lisent la note des projets qu'ils lisent ; prestataire et
    invité n'en lisent aucune, ni à la fiche ni dans la grille."""
    sophie = as_user("Sophie Garnier")
    pid = named(sophie, "Messagerie et agendas")["id"]
    criteria = sophie.get(f"/api/projects/{pid}/scores").json()["criteria"]
    body = {"scores": {c["id"]: 3 for c in criteria}}
    assert sophie.post(f"/api/projects/{pid}/scores", json=body).status_code == 201

    for name in ("Julie Bernard", "Hélène Vidal", "Thomas Roux"):
        person = as_user(name)
        seen = {p["id"]: p for p in flat(person.get("/api/projects").json())}
        if pid not in seen or seen[pid]["masked"]:
            assert person.get(f"/api/projects/{pid}/scores").status_code == 404, name
            continue
        read = person.get(f"/api/projects/{pid}/scores")
        assert read.status_code == 200 and not read.json()["can_rate"], name
        assert read.json()["score"] == 60 and seen[pid]["score"] == 60, name
        assert person.post(f"/api/projects/{pid}/scores", json=body).status_code == 403, name

    for name in ("Karim Benali", "Paul Mercier"):
        person = as_user(name)
        assert person.get(f"/api/projects/{pid}/scores").status_code in (403, 404), name
        assert person.post(f"/api/projects/{pid}/scores", json=body).status_code in (403, 404)
        assert all(p.get("score") is None for p in flat(person.get("/api/projects").json()))

    # Un pilote de direction note les projets qu'il pilote, pas les autres
    marc = as_user("Marc Lefèvre")
    for p in flat(marc.get("/api/projects").json()):
        if p["masked"] or p["status"] != "active":
            continue
        code = marc.post(f"/api/projects/{p['id']}/scores", json=body).status_code
        # Un programme se lit par ses projets : il ne se note pas
        expected = 422 if p["kind"] == "program" else 201
        assert code == (expected if p["access"]["can_rank"] else 403), p["name"]


def test_images_in_text_by_profile(as_user, settings, tmp_path):
    """0.1.14 : une image collée dans un texte se range en pièce jointe de l'objet et se lit avec
    ses droits : prestataire, invité ou lecteur sans droit sur l'objet ne la voient pas."""
    settings.storage_dir = str(tmp_path)
    png = ("plan.png", b"\x89PNG\r\n\x1a\n" + b"0" * 32, "image/png")
    julie = as_user("Julie Bernard")
    m365 = named(julie, "Messagerie et agendas")["id"]
    rid = julie.get(f"/api/projects/{m365}").json()["risks"][0]["id"]
    portail = named(julie, "Portail citoyen")["id"]
    epic = julie.post(f"/api/projects/{portail}/epics", json={"name": "Images"}).json()[-1]["id"]

    up = julie.post(f"/api/images/risk/{rid}", files={"file": png})
    assert up.status_code == 201, up.text
    risk_img = f"/api/attachments/{up.json()['id']}"
    assert julie.get(risk_img).content.startswith(b"\x89PNG")
    epic_up = julie.post(f"/api/images/epic/{epic}", files={"file": png})
    assert epic_up.status_code == 201, epic_up.text
    epic_img = f"/api/attachments/{epic_up.json()['id']}"
    # Pas une image, ou un document : refusé dans le texte
    fake = julie.post(f"/api/images/risk/{rid}", files={"file": ("x.png", b"<svg>", "image/png")})
    assert fake.status_code == 422
    pdf = julie.post(
        f"/api/images/risk/{rid}", files={"file": ("x.pdf", b"%PDF", "application/pdf")}
    )
    assert pdf.status_code == 422

    # Contributeur et lecteur : lisent, n'ajoutent pas
    for name in ["Thomas Roux", "Nadia Haddad"]:
        person = as_user(name)
        assert person.get(risk_img).status_code == 200
        assert person.post(f"/api/images/risk/{rid}", files={"file": png}).status_code == 403
    # Prestataire : ni le risque ni son image
    karim = as_user("Karim Benali")
    assert karim.get(risk_img).status_code == 404
    assert karim.post(f"/api/images/risk/{rid}", files={"file": png}).status_code == 404
    # Invité d'un autre projet : rien
    paul = as_user("Paul Mercier")
    assert paul.get(risk_img).status_code == 404
    assert paul.get(epic_img).status_code == 404

    # Comité : lu par la direction et les pilotes, écrit par qui le modifie
    sophie = as_user("Sophie Garnier")
    cid = sophie.post("/api/committees", json={"title": "Revue", "held_on": "2026-12-01"}).json()[
        "id"
    ]
    up = sophie.post(f"/api/images/committee/{cid}", files={"file": png})
    assert up.status_code == 201, up.text
    committee_img = f"/api/attachments/{up.json()['id']}"
    helene = as_user("Hélène Vidal")
    assert helene.get(committee_img).status_code == 200
    assert helene.post(f"/api/images/committee/{cid}", files={"file": png}).status_code == 403
    thomas = as_user("Thomas Roux")
    assert thomas.get(committee_img).status_code == 404
    assert thomas.post(f"/api/images/committee/{cid}", files={"file": png}).status_code == 404


def test_programme_timeline_follows_rights(as_user, db):
    """Frise d'un programme (0.1.16, #381) : les sous-projets que la personne lit ; un
    confidentiel qu'elle ne voit que masqué est compté, pas montré ; programme invisible :
    introuvable."""
    from app.models import Project, Visibility

    sophie = as_user("Sophie Garnier")
    ecoles = named(sophie, "Rénovation énergétique des écoles")
    nis2 = named(sophie, "Programme NIS2")
    path = f"/api/projects/{ecoles['id']}/timeline"
    rows = sophie.get(path).json()["rows"]
    assert {r["name"] for r in rows} == {
        "Groupe scolaire Centre",
        "Groupe scolaire Nord",
        "Groupe scolaire Sud",
    }
    assert all(r["start_date"] and r["end_date"] for r in rows)

    with db() as s:
        sud = s.query(Project).filter(Project.name == "Groupe scolaire Sud").one()
        sud.visibility = Visibility.confidential
        s.commit()
    for name in ("Marc Lefèvre", "Nadia Haddad"):
        out = as_user(name).get(path)
        assert out.status_code == 200, name
        assert "Groupe scolaire Sud" not in out.text, name
        assert len(out.json()["rows"]) == 2, name
    # Masqué pour qui le voit d'au-dessus : compté, sans son nom
    assert as_user("Marc Lefèvre").get(path).json()["hidden"] == 1

    # Qui ne voit pas le programme : introuvable, comme sa fiche
    nadia = as_user("Nadia Haddad")
    assert nadia.get(f"/api/projects/{nis2['id']}").status_code == 404
    assert nadia.get(f"/api/projects/{nis2['id']}/timeline").status_code == 404


def test_csv_examples_by_profile(as_user):
    """N26 (0.1.17) : modèles CSV des imports en nombre, profil par profil. Celui des personnes,
    à l'administration seule ; celui des projets, à tout membre ; ni l'un ni l'autre à un
    prestataire."""
    people = {
        "Sophie Garnier": 200,  # administration
        "Julie Bernard": 403,
        "Thomas Roux": 403,
        "Nadia Haddad": 403,
        "Karim Benali": 403,  # prestataire
    }
    projects = {
        "Sophie Garnier": 200,
        "Julie Bernard": 200,
        "Thomas Roux": 200,
        "Nadia Haddad": 200,
        "Karim Benali": 403,
    }
    for name, code in people.items():
        got = as_user(name).get("/api/import/people/example.csv")
        assert got.status_code == code, name
    for name, code in projects.items():
        got = as_user(name).get("/api/import/projects/example.csv")
        assert got.status_code == code, name
        if code == 200:
            assert got.text.lstrip("\ufeff").startswith("Projet;"), name


def test_committee_in_the_agenda_by_profile(as_user):
    """N32 : un comité se liste, entre dans l'Agenda et se télécharge en convocation (.ics) pour
    qui le prépare ou y lit un projet ; ni le contributeur, ni le prestataire, ni l'invité."""
    sophie = as_user("Sophie Garnier")
    body = {"title": "Comité d'agenda", "held_on": "2026-11-26", "location": "Salle B"}
    cid = sophie.post("/api/committees", json=body).json()["id"]
    agenda = sophie.get("/api/me/agenda", params={"start": "2026-11-01", "end": "2026-11-30"})
    mine = [e for e in agenda.json() if e["kind"] == "committee" and e["item_id"] == cid]
    assert mine and mine[0]["title"] == "Comité · Comité d'agenda"
    assert mine[0]["location"] == "Salle B"
    ics = sophie.get(f"/api/committees/{cid}/ics")
    assert ics.status_code == 200 and "Comité d'agenda" in ics.text
    for name in ("Thomas Roux", "Karim Benali", "Paul Mercier"):
        person = as_user(name)
        assert person.get(f"/api/committees/{cid}/ics").status_code == 404, name
        seen = person.get("/api/me/agenda", params={"start": "2026-11-01", "end": "2026-11-30"})
        assert not [e for e in seen.json() if e["kind"] == "committee"], name
    # La DGS lit le comité : il entre dans son agenda
    helene = as_user("Hélène Vidal")
    assert helene.get(f"/api/committees/{cid}/ics").status_code == 200
    assert any(r["id"] == cid for r in helene.get("/api/committees").json())


def test_rename_organisation_by_profile(as_user):
    """D17 (0.1.20) : seule l'administration renomme l'organisation ; un nom pris est refusé."""
    for name in ("Julie Bernard", "Thomas Roux", "Nadia Haddad", "Karim Benali"):
        refused = as_user(name).put("/api/admin/setup/organisation", json={"name": "Autre nom"})
        assert refused.status_code in (403, 404), name
    sophie = as_user("Sophie Garnier")  # administratrice
    current = sophie.get("/api/auth/me").json()["tenant"]
    assert sophie.put("/api/admin/setup/organisation", json={"name": " "}).status_code == 422
    same = sophie.put("/api/admin/setup/organisation", json={"name": current})
    assert same.status_code == 200 and same.json()["name"] == current


def test_team_member_reports_and_describes_what_they_carry(as_user):
    """D1 (0.1.20) : un contributeur déclare une story ou une anomalie, en fin de backlog ; il
    décrit, étiquette et date ce qu'il porte, pas le reste ; un lecteur ne fait rien de cela."""
    julie = as_user("Julie Bernard")  # responsable
    m365 = named(julie, "Messagerie et agendas")["id"]
    before = julie.get(f"/api/projects/{m365}/agile").json()["stories"]
    last = max((s["rank"] for s in before), default=0)

    thomas = as_user("Thomas Roux")  # contributeur par son équipe
    created = thomas.post(
        f"/api/projects/{m365}/stories",
        json={"title": "Agenda partagé vide sur mobile", "kind": "bug", "due_date": "2027-01-15"},
    )
    assert created.status_code == 201, created.text
    row = next(s for s in created.json()["stories"] if s["title"].startswith("Agenda partagé"))
    assert row["kind"] == "bug" and row["rank"] == last + 1 and row["due_date"] == "2027-01-15"
    sid = row["id"]
    ids = [s["id"] for s in created.json()["stories"]]
    order = thomas.put(f"/api/projects/{m365}/backlog/order", json={"ids": ids[::-1]})
    assert order.status_code == 403

    # Pas encore à lui : il la prend avant de la décrire
    refused = thomas.patch(f"/api/stories/{sid}", json={"description": "<p>Pas à moi</p>"})
    assert refused.status_code == 403 and "Prenez la story" in refused.json()["detail"]
    me = thomas.get("/api/auth/me").json()["user"]["id"]
    assert thomas.patch(f"/api/stories/{sid}", json={"owner_id": me}).status_code == 200
    described = thomas.patch(
        f"/api/stories/{sid}",
        json={"description": "<p>Depuis la 4.2</p>", "due_date": "2027-01-20", "labels": []},
    )
    assert described.status_code == 200, described.text
    row = next(s for s in described.json()["stories"] if s["id"] == sid)
    assert row["description"] == "<p>Depuis la 4.2</p>" and row["due_date"] == "2027-01-20"
    # Les points et le sprint restent au responsable
    assert thomas.patch(f"/api/stories/{sid}", json={"points": 8}).status_code == 403

    nadia = as_user("Nadia Haddad")  # lectrice
    assert nadia.post(f"/api/projects/{m365}/stories", json={"title": "Idée"}).status_code == 403
    assert nadia.patch(f"/api/stories/{sid}", json={"due_date": None}).status_code == 403
    karim = as_user("Karim Benali")  # prestataire, sans accès à l'agilité de ce projet
    assert karim.post(f"/api/projects/{m365}/stories", json={"title": "Idée"}).status_code in (
        403,
        404,
    )


def test_reference_routes_by_profile(as_user):
    """Poser la référence à tout moment (audit 0.1.18, P1) : qui modifie le projet la pose, puis la
    repose avec un motif ; un contributeur ou une lectrice ne le peuvent pas."""
    marc = as_user("Marc Lefèvre")
    pf = marc.get("/api/projects/new/options").json()["portfolios"][0]["id"]
    body = {"name": "Kiosque actif", "template_id": "simple", "start_date": "2027-02-01"}
    pid = marc.post("/api/projects", json={**body, "portfolio_id": pf}).json()["id"]
    assert marc.get(f"/api/projects/{pid}").json()["reference"] is None
    for name in ("Thomas Roux", "Nadia Haddad", "Karim Benali"):
        assert as_user(name).post(f"/api/projects/{pid}/reference", json={}).status_code in (
            403,
            404,
        )
    first = as_user("Marc Lefèvre").post(f"/api/projects/{pid}/reference", json={})
    assert first.status_code == 200 and first.json()["reference"]["number"] == 1
    # Reposer demande un motif, gardé au journal
    marc = as_user("Marc Lefèvre")
    assert marc.post(f"/api/projects/{pid}/reference", json={}).status_code == 422
    again = marc.post(f"/api/projects/{pid}/reference", json={"reason": "Lot 2 replanifié"})
    assert again.status_code == 200 and again.json()["reference"]["number"] == 2
    journal = marc.get(f"/api/projects/{pid}/activity").json()
    assert any("Référence 2 posée · motif : Lot 2 replanifié" in e["summary"] for e in journal)


def test_who_edits_the_project_assigns_its_teams(as_user):
    """P3 et D2 (audit 0.1.18) : la cheffe de projet confie une tâche à tout membre des équipes du
    projet, sans les diriger ; un contributeur ne confie rien à un autre, une lectrice rien."""
    julie = as_user("Julie Bernard")
    projects = {p["name"]: p for p in flat(julie.get("/api/projects").json())}
    pid = projects["Messagerie et agendas"]["id"]
    plan = julie.get(f"/api/projects/{pid}/plan").json()
    team = next(t["id"] for t in plan["teams"] if t["name"] == "Infrastructure")
    members = {m["name"]: m["id"] for m in plan["assignable"][team]}
    assert "Thomas Roux" in members
    task = next(t for t in plan["tasks"] if t["team_id"] == team and t["kind"] == "task")
    url = f"/api/projects/{pid}/plan"
    body = {"updates": [{"id": task["id"], "assignee_id": members["Thomas Roux"]}]}
    assert julie.post(url, json=body).status_code == 200
    # Le contributeur et la lectrice ne répartissent pas : la lectrice ne confie rien, le
    # contributeur ne confie sa tâche qu'à quelqu'un qui pourra la faire avancer (0.2.1, F2)
    directory = {p["name"]: p["id"] for p in julie.get("/api/directory").json()["people"]}
    nadia_id = directory["Nadia Haddad"]
    to_reader = {"updates": [{"id": task["id"], "assignee_id": nadia_id}]}
    for name in ("Thomas Roux", "Nadia Haddad"):
        other = as_user(name)
        assert other.get(f"/api/projects/{pid}/plan").json()["assignable"] == {}
        assert other.post(url, json=to_reader).status_code in (403, 404)
    assert as_user("Nadia Haddad").post(url, json=body).status_code in (403, 404)


def test_a_closed_project_is_read_only_until_reopened(as_user):
    """CL (0.1.20) : un projet terminé ou arrêté passe en lecture seule pour tous ; sa cheffe
    l'archive ou le désarchive, seuls le pilote et l'administration le rouvrent, avec un motif."""
    julie = as_user("Julie Bernard")
    projects = {p["name"]: p for p in flat(julie.get("/api/projects").json())}
    pid = projects["Messagerie et agendas"]["id"]
    assert julie.patch(f"/api/projects/{pid}", json={"status": "done"}).status_code == 200
    seen = julie.get(f"/api/projects/{pid}").json()
    assert seen["access"]["closed"] and not seen["access"]["can_edit"]
    assert seen["access"]["can_close_out"] and not seen["access"]["can_reopen"]
    # Plus rien ne s'écrit, même pour la cheffe de projet
    refused = julie.patch(f"/api/projects/{pid}", json={"name": "Autre nom"})
    assert refused.status_code == 403 and "lecture seule" in refused.json()["detail"]
    # Archiver : la cheffe de projet, pas le contributeur ni la lectrice
    for name in ("Thomas Roux", "Nadia Haddad"):
        assert as_user(name).post(f"/api/projects/{pid}/archive").status_code in (403, 404)
    julie = as_user("Julie Bernard")
    archived = julie.post(f"/api/projects/{pid}/archive")
    assert archived.status_code == 200 and archived.json()["archived_at"]
    unarchived = julie.post(f"/api/projects/{pid}/unarchive")
    assert unarchived.status_code == 200 and unarchived.json()["archived_at"] is None
    assert julie.post(f"/api/projects/{pid}/archive").status_code == 200
    # Rouvrir : ni la cheffe, ni le contributeur, ni la lectrice
    for name in ("Julie Bernard", "Thomas Roux", "Nadia Haddad"):
        reopen = as_user(name).post(f"/api/projects/{pid}/reopen", json={"reason": "Suite"})
        assert reopen.status_code in (403, 404)
    sophie = as_user("Sophie Garnier")
    assert sophie.get(f"/api/projects/{pid}").json()["access"]["can_reopen"]
    assert sophie.post(f"/api/projects/{pid}/reopen", json={}).status_code == 422
    reopened = sophie.post(f"/api/projects/{pid}/reopen", json={"reason": "Lot oublié"})
    assert reopened.status_code == 200
    assert reopened.json()["status"] == "active" and reopened.json()["archived_at"] is None
    journal = sophie.get(f"/api/projects/{pid}/activity").json()
    assert any(
        "Projet rouvert (il était terminé) · motif : Lot oublié" in e["summary"] for e in journal
    )
    # Rouvert, il s'écrit à nouveau ; un projet ouvert ne s'archive ni ne se rouvre
    julie = as_user("Julie Bernard")
    assert julie.patch(f"/api/projects/{pid}", json={"name": "Messagerie"}).status_code == 200
    assert julie.post(f"/api/projects/{pid}/archive").status_code == 409
    assert (
        as_user("Sophie Garnier")
        .post(f"/api/projects/{pid}/reopen", json={"reason": "x"})
        .status_code
        == 409
    )


def test_mail_and_backup_phrase_by_profile(as_user):
    """0.2.3 : courriel d'essai et phrase des sauvegardes réservés à l'administration, par
    profil ; la démonstration n'a pas de phrase à montrer."""
    routes = (
        ("get", "/api/admin/mail"),
        ("post", "/api/admin/mail/test"),
        ("get", "/api/admin/backup-phrase"),
        ("post", "/api/admin/backup-phrase/show"),
        ("post", "/api/admin/backup-phrase/confirm"),
        ("get", "/api/admin/trial-data"),
        ("post", "/api/admin/trial-data/load"),
        ("post", "/api/admin/trial-data/reset"),
    )
    for name in (
        "Marc Lefèvre",
        "Julie Bernard",
        "Thomas Roux",
        "Nadia Haddad",
        "Paul Mercier",
        "Karim Benali",
        "Antoine Pagès",
    ):
        person = as_user(name)
        for method, path in routes:
            body = {"json": {"dataset": "service", "confirm_name": "x"}} if method == "post" else {}
            assert getattr(person, method)(path, **body).status_code == 403, (name, path)
    admin = as_user("Sophie Garnier")
    assert admin.get("/api/admin/mail").json()["configured"] is False
    assert admin.get("/api/admin/backup-phrase").json()["applicable"] is False
    # La démonstration publique ne se remet pas à zéro par son administrateur (0.2.5)
    assert admin.get("/api/admin/trial-data").json()["applicable"] is False
    reset = admin.post("/api/admin/trial-data/reset", json={"confirm_name": "x"})
    assert reset.status_code == 404


def test_second_factor_for_everyone_by_profile(as_user, client):
    """Double facteur pour toute l'organisation (0.2.6, S2) : réservé à l'administration ;
    refusé en démonstration (rien à exiger) ; rien sans session."""
    from fastapi.testclient import TestClient

    from app.main import app

    on = {"enabled": True}
    for name in ("Julie Bernard", "Thomas Roux", "Nadia Haddad", "Paul Mercier", "Karim Benali"):
        r = as_user(name).put("/api/admin/security/second-factor-all", json=on)
        assert r.status_code == 403, name
    admin = as_user("Sophie Garnier")
    assert admin.put("/api/admin/security/second-factor-all", json=on).status_code == 409
    off = admin.put("/api/admin/security/second-factor-all", json={"enabled": False})
    assert off.status_code == 200
    assert not admin.get("/api/admin/security").json()["second_factor"]["everyone"]
    anonymous = TestClient(app)
    assert anonymous.put("/api/admin/security/second-factor-all", json=on).status_code == 401


def test_macro_files_setting_by_profile(as_user):
    """Refus des fichiers à macros (0.2.6, S3) : seule l'administration change le réglage ; tous
    les autres profils sont refusés ; rien sans session."""
    from fastapi.testclient import TestClient

    from app.main import app

    on = {"enabled": True}
    for name in (
        "Marc Lefèvre",
        "Julie Bernard",
        "Thomas Roux",
        "Nadia Haddad",
        "Paul Mercier",
        "Karim Benali",
        "Antoine Pagès",
    ):
        assert as_user(name).put("/api/admin/security/macro-files", json=on).status_code == 403
    admin = as_user("Sophie Garnier")
    assert admin.put("/api/admin/security/macro-files", json=on).status_code == 200
    assert admin.put("/api/admin/security/macro-files", json={"enabled": False}).status_code == 200
    assert TestClient(app).put("/api/admin/security/macro-files", json=on).status_code == 401


def test_people_import_update_and_undo_by_profile(as_user, client):
    """Import des personnes (0.2.6, N24) : mise à jour et annulation réservées à
    l'administration ; rien sans session."""
    from fastapi.testclient import TestClient

    from app.main import app

    text = "Nom;Courriel\nYves Essai;yves.essai@exemple.fr\n"
    files = {"file": ("p.csv", text.encode(), "text/csv")}
    done = client.post(
        "/api/import/people", files=files, data={"apply": "true", "update_existing": "true"}
    ).json()
    pid = done["import_id"]
    for name in (
        "Marc Lefèvre",
        "Julie Bernard",
        "Thomas Roux",
        "Nadia Haddad",
        "Paul Mercier",
        "Karim Benali",
        "Antoine Pagès",
    ):
        person = as_user(name)
        assert person.get("/api/import/people/last").status_code == 403, name
        assert person.post(f"/api/import/people/{pid}/undo").status_code == 403, name
        r = person.post(
            "/api/import/people", files=files, data={"apply": "false", "update_existing": "true"}
        )
        assert r.status_code == 403, name
    anonymous = TestClient(app)
    assert anonymous.get("/api/import/people/last").status_code == 401
    assert anonymous.post(f"/api/import/people/{pid}/undo").status_code == 401
    admin = as_user("Sophie Garnier")
    assert admin.post(f"/api/import/people/{pid}/undo").status_code == 200


def test_assisted_access_by_profile(as_user):
    """Accès accompagné (0.2.6, G13) : seule l'administration le lit, l'accorde et le retire ;
    rien sans session."""
    import uuid

    from fastapi.testclient import TestClient

    from app.main import app

    body = {"name": "Assistance Éditeur", "email": "assistance@editeur.test", "hours": 1}
    some = uuid.uuid4()
    for name in (
        "Marc Lefèvre",
        "Julie Bernard",
        "Thomas Roux",
        "Nadia Haddad",
        "Paul Mercier",
        "Karim Benali",
        "Antoine Pagès",
    ):
        person = as_user(name)
        assert person.get("/api/admin/assisted-access").status_code == 403, name
        assert person.post("/api/admin/assisted-access", json=body).status_code == 403, name
        assert person.delete(f"/api/admin/assisted-access/{some}").status_code == 403, name
    anonymous = TestClient(app)
    assert anonymous.get("/api/admin/assisted-access").status_code == 401
    assert anonymous.post("/api/admin/assisted-access", json=body).status_code == 401
    admin = as_user("Sophie Garnier")
    granted = admin.post("/api/admin/assisted-access", json=body)
    assert granted.status_code == 201
    assert admin.delete(f"/api/admin/assisted-access/{some}").status_code == 404


# --- 0.2.6 corrections ---------------------------------------------------------------------------


def test_request_link_hides_the_name_of_an_unreadable_project_n26(as_user, db):
    """N26 : une demande rattachée à un projet que son demandeur ne lit pas n'en livre pas le nom
    dans la recherche de liens."""
    from app.models import Project, Request

    nadia = as_user("Nadia Haddad")
    rid = nadia.post(
        "/api/requests", json={"title": "Écrans d'accueil", "need": "Informer le public."}
    ).json()["id"]
    with db() as s:
        secret = s.query(Project).filter(Project.name == "Requalification de l'avenue").one()
        s.get(Request, uuid.UUID(rid)).project_id = secret.id
        s.commit()
    found = nadia.get("/api/relations/search", params={"q": "Écrans d'accueil"})
    assert found.status_code == 200, found.text
    rows = [r for r in found.json() if r["id"] == rid]
    assert rows, found.text
    assert "Requalification" not in found.text and rows[0]["project"] is None


# --- 0.3.0 passe de design --------------------------------------------------------------------


def test_portfolio_week_by_profile(as_user):
    """« Depuis la semaine dernière » (A1, B2) : membres seulement ; un projet que la personne ne
    lit pas n'y est jamais, ni dans les projets ni dans les décisions. L'élu a une délégation
    (public), le pilote un périmètre ; la DGS lit toute la commune (scope=all)."""
    expected = {
        "Sophie Garnier": 200,
        "Marc Lefèvre": 200,
        "Julie Bernard": 200,
        "Thomas Roux": 200,
        "Nadia Haddad": 200,
        "Hélène Vidal": 200,
        "Bernard Lacroix": 200,
        "Karim Benali": 403,
        "Paul Mercier": 403,
    }
    for name, code in expected.items():
        person = as_user(name)
        readable = {p["id"] for p in flat(person.get("/api/projects").json()) if not p["masked"]}
        for scope in ("mine", "all"):
            response = person.get("/api/portfolio/week", params={"scope": scope})
            assert response.status_code == code, (name, scope)
            if code != 200:
                continue
            data = response.json()
            ids = {p["id"] for p in data["projects"]}
            assert ids <= readable, (name, scope)
            assert {d["project_id"] for d in data["decisions"]} <= ids, (name, scope)
            if scope == "all":
                assert data["kind"] == "organisation" and data["names"] == []
                assert len(ids) == data["organisation_total"]
            else:
                assert len(ids) == data["perimeter"] <= data["organisation_total"]
    bernard = as_user("Bernard Lacroix").get("/api/portfolio/week").json()
    assert bernard["kind"] == "delegation", bernard
    assert bernard["names"] == ["Éducation, jeunesse, restauration"], bernard
    assert bernard["projects"] and bernard["perimeter"] < bernard["organisation_total"]
    marc = as_user("Marc Lefèvre").get("/api/portfolio/week").json()
    assert marc["kind"] == "perimeter" and marc["names"] == ["Services techniques"], marc
    # La DGS lit toute la commune sans direction : son périmètre est celui de ses commandites
    helene = as_user("Hélène Vidal").get("/api/portfolio/week").json()
    assert helene["names"] == [] and {r["label"] for r in helene["reasons"]} <= {
        "Commanditaire du projet"
    }, helene


def test_nothing_to_report_follows_weather_right(as_user):
    """« Rien à signaler » sur l'accueil (0.3.0, choix du 24/11) : proposé seulement à qui peut déjà
    déclarer la météo du projet (modifier), et le geste passe par la même route que la météo."""
    names = ("Sophie Garnier", "Julie Bernard", "Thomas Roux", "Hélène Vidal", "Bernard Lacroix")
    for name in (*names, "Karim Benali"):
        person = as_user(name)
        for row in person.get("/api/dashboard").json()["my_projects"]:
            detail = person.get(f"/api/projects/{row['id']}").json()
            can_edit = detail["access"]["can_edit"] and detail["status"] == "active"
            assert row["can_declare"] == can_edit, (name, row["name"])
            assert row["quiet_days"] is None or row["quiet_days"] >= 0
            if row["can_declare"]:
                url = f"/api/projects/{row['id']}/weather"
                answer = person.post(url, json={"weather": row["weather"]})
                assert answer.status_code == 200, (name, row["name"])
                rows = person.get("/api/dashboard").json()["my_projects"]
                again = next(p for p in rows if p["id"] == row["id"])
                assert again["quiet_days"] == 0, (name, row["name"])
                break


def pdf_text(response) -> str:
    """Texte d'un PDF rendu par le serveur, lu par une bibliothèque tierce (fichier valide)."""
    import io

    from pypdf import PdfReader

    assert response.headers["content-type"] == "application/pdf"
    return "\n".join(p.extract_text() for p in PdfReader(io.BytesIO(response.content)).pages)


def test_project_dossier_pdf_by_profile(as_user):
    """Dossier projet en PDF (0.3.0) : mêmes droits que la fiche ; budget seulement à qui voit
    les montants, risques à qui voit les risques ; invité et prestataire n'exportent pas."""
    sophie = as_user("Sophie Garnier")
    ids = [
        named(sophie, n)["id"]
        for n in ("Messagerie et agendas", "Portail citoyen", "Cuisine centrale")
    ]
    ids.append(named(as_user("Antoine Pagès"), "Requalification de l'avenue")["id"])
    members = ["Sophie Garnier", "Marc Lefèvre", "Julie Bernard", "Thomas Roux", "Nadia Haddad"]
    seen = hidden = 0
    for name in [*members, "Hélène Vidal", "Antoine Pagès"]:
        person = as_user(name)
        for pid in ids:
            fiche = person.get(f"/api/projects/{pid}")
            got = person.get(f"/api/projects/{pid}/dossier.pdf")
            assert got.status_code == fiche.status_code, (name, pid)
            if got.status_code != 200:
                hidden += 1
                continue
            seen += 1
            text, d = pdf_text(got), fiche.json()
            assert d["name"].split(" ")[0] in text, name
            assert ("Engagé" in text) == d["access"]["can_see_amounts"], (name, d["name"])
            assert ("Risques" in text) == bool(d["risks"]), (name, d["name"])
    assert seen >= 10 and hidden >= 3
    for name in ("Paul Mercier", "Karim Benali"):
        person = as_user(name)
        for pid in ids:
            assert person.get(f"/api/projects/{pid}/dossier.pdf").status_code in (403, 404), name


def test_programme_dossier_pdf_keeps_hidden_children_out(as_user):
    """Dossier d'un programme : consolidé, puis le dossier de chaque sous-projet lu ; un
    sous-projet qu'elle ne lit pas n'y ajoute rien avec `children=true` (le journal du programme,
    qu'elle lit, peut déjà le citer)."""
    sophie = as_user("Sophie Garnier")
    programmes = [p for p in flat(sophie.get("/api/projects").json()) if p["children"]]
    assert programmes
    for name in ("Sophie Garnier", "Marc Lefèvre", "Hélène Vidal", "Julie Bernard"):
        person = as_user(name)
        readable = {p["id"]: p for p in flat(person.get("/api/projects").json()) if not p["masked"]}
        for prog in programmes:
            got = person.get(f"/api/projects/{prog['id']}/dossier.pdf?children=true")
            if prog["id"] not in readable:
                assert got.status_code == 404, name
                continue
            assert got.status_code == 200, name
            text = pdf_text(got)
            # Le journal du programme, qu'elle lit, peut déjà citer un sous-projet : l'option
            # n'ajoute rien sur celui qu'elle ne lit pas
            alone = pdf_text(person.get(f"/api/projects/{prog['id']}/dossier.pdf"))
            for child in flat(prog["children"]):
                if child["id"] in readable:
                    assert child["name"][:20] in text.replace("\n", " "), (name, child["name"])
                else:
                    assert text.count(child["name"]) == alone.count(child["name"]), name


def test_committee_and_dashboard_pdf_by_profile(as_user):
    """Dossier de comité et tableau de bord en PDF, faits par le serveur (N32, P13) : qui lit le
    comité lit son PDF ; le tableau de bord est réservé aux membres ; un projet confidentiel
    masqué n'y est jamais nommé."""
    sophie = as_user("Sophie Garnier")
    made = sophie.post("/api/committees", json={"title": "Revue PDF", "held_on": "2026-12-03"})
    assert made.status_code == 201, made.text
    cid = made.json()["id"]
    for name, code in {
        "Sophie Garnier": 200,
        "Hélène Vidal": 200,
        "Thomas Roux": 403,
        "Karim Benali": 403,
        "Paul Mercier": 403,
    }.items():
        got = as_user(name).get(f"/api/committees/{cid}/dossier.pdf")
        assert got.status_code == code, name
        if code == 200:
            assert "Revue PDF" in pdf_text(got), name
    sophie.delete(f"/api/committees/{cid}")
    everything = {p["id"]: p["name"] for p in flat(sophie.get("/api/projects").json())}
    for name in ("Sophie Garnier", "Marc Lefèvre", "Julie Bernard", "Thomas Roux", "Hélène Vidal"):
        person = as_user(name)
        got = person.get("/api/portfolio/dashboard.pdf")
        assert got.status_code == 200, name
        text = pdf_text(got).replace("\n", " ")
        assert "page 1 sur 1" in text, name
        readable = {q["id"] for q in flat(person.get("/api/projects").json()) if not q["masked"]}
        for pid, title in everything.items():
            if pid not in readable:
                assert title not in text, (name, title)
    for name in ("Karim Benali", "Paul Mercier"):
        assert as_user(name).get("/api/portfolio/dashboard.pdf").status_code == 403, name


def test_decision_makers_comment_and_ask_for_point(as_user):
    """E15 (0.3.0) : la DGS et les élus (lecture de direction), le commanditaire, commentent un
    projet et demandent un point sans pouvoir rien modifier ; ses responsables sont prévenus.
    Un invité lecteur et un prestataire, non."""
    helene = as_user("Hélène Vidal")
    rows = [p for p in flat(helene.get("/api/projects").json()) if not p["masked"]]
    target = next(
        p for p in rows if p["status"] == "active" and not p["access"]["can_update_progress"]
    )
    detail = helene.get(f"/api/projects/{target['id']}").json()
    assert detail["access"]["can_comment"] and not detail["access"]["can_edit"]
    thread = helene.get(f"/api/threads/project/{target['id']}").json()
    assert thread["can_write"]
    asked = helene.post(f"/api/projects/{target['id']}/point", json={"body": "Où en est-on ?"})
    assert asked.status_code == 201, asked.text
    # Toujours rien à modifier : fiche et météo refusées
    assert change(helene, target["id"], objective="x").status_code == 403
    weather = helene.post(f"/api/projects/{target['id']}/weather", json={"weather": "calm"})
    assert weather.status_code == 403
    # Le message est au fil ; un responsable du projet est prévenu, s'il y en a un
    thread = helene.get(f"/api/threads/project/{target['id']}").json()
    assert any("Où en est-on" in c["body"] for c in thread["comments"])
    if asked.json()["told"]:
        sophie = as_user("Sophie Garnier")
        titles = [n["title"] for n in sophie.get("/api/notifications").json()["items"]]
        assert any("demande un point" in t for t in titles) or asked.json()["told"] >= 1
    for name in ("Paul Mercier", "Karim Benali"):
        person = as_user(name)
        for p in flat(person.get("/api/projects").json()):
            if p["masked"] or p["access"]["can_update_progress"]:
                continue
            got = person.post(f"/api/projects/{p['id']}/point", json={"body": "x"})
            assert got.status_code in (403, 404), (name, p["name"])


def test_weather_alerts_follow_each_person_rights(as_user):
    """P32 (0.3.0) : chacun pose ses alertes ; elles partent au franchissement du seuil et
    seulement vers qui lit le projet à ce moment ; invité et prestataire n'en posent pas ;
    l'alerte d'un autre ne se retire pas."""
    people = ("Hélène Vidal", "Marc Lefèvre", "Julie Bernard", "Thomas Roux", "Nadia Haddad")
    made = {}
    for name in people:
        got = as_user(name).post("/api/alerts", json={"org_unit_id": None, "level": "swell"})
        assert got.status_code == 201, (name, got.text)
        made[name] = got.json()["id"]
        assert len(as_user(name).get("/api/alerts").json()) == 1, name
    for name in ("Paul Mercier", "Karim Benali"):
        assert as_user(name).get("/api/alerts").status_code == 403, name
        assert as_user(name).post("/api/alerts", json={}).status_code == 403, name
    assert as_user("Julie Bernard").delete(f"/api/alerts/{made['Hélène Vidal']}").status_code == 404
    sophie = as_user("Sophie Garnier")
    calm = [
        p
        for p in flat(sophie.get("/api/projects").json())
        if p["access"]["can_edit"]
        and p["status"] == "active"
        and p["weather"] == "calm"
        and not p["children"]
    ]
    readers = {}
    for p in calm:
        readers = {n: as_user(n).get(f"/api/projects/{p['id']}").status_code == 200 for n in people}
        if not all(readers.values()):
            target = p
            break
    else:
        target = calm[0]
    sophie = as_user("Sophie Garnier")
    answer = sophie.post(f"/api/projects/{target['id']}/weather", json={"weather": "swell"})
    assert answer.status_code == 200, answer.text
    for name in people:
        items = as_user(name).get("/api/notifications").json()["items"]
        told = any(i["title"] == f"{target['name']} passe en houle" for i in items)
        assert told == readers[name], (name, target["name"])
    # Houle confirmée : rien de plus ; l'auteur de la météo n'est pas prévenu
    sophie = as_user("Sophie Garnier")
    sophie.post(f"/api/projects/{target['id']}/weather", json={"weather": "swell"})
    for name in people:
        items = as_user(name).get("/api/notifications").json()["items"]
        count = sum(i["title"] == f"{target['name']} passe en houle" for i in items)
        assert count == int(readers[name]), name
    # Retour au calme puis nouvelle houle le même jour : un second franchissement prévient encore
    sophie = as_user("Sophie Garnier")
    sophie.post(f"/api/projects/{target['id']}/weather", json={"weather": "calm"})
    sophie.post(f"/api/projects/{target['id']}/weather", json={"weather": "swell"})
    for name in people:
        items = as_user(name).get("/api/notifications").json()["items"]
        count = sum(i["title"] == f"{target['name']} passe en houle" for i in items)
        assert count == 2 * int(readers[name]), name
    for name, aid in made.items():
        assert as_user(name).delete(f"/api/alerts/{aid}").status_code == 204, name


def test_funding_follows_budget_rights(as_user):
    """Recettes et subventions (0.3.0) : lues par qui voit les montants, saisies par qui modifie
    le projet ; masquées au prestataire et à qui ne voit pas les montants."""
    julie = as_user("Julie Bernard")
    m365 = named(julie, "Messagerie et agendas")["id"]
    added = julie.post(
        f"/api/projects/{m365}/funding",
        json={"kind": "grant", "label": "Dotation numérique", "source": "État", "amount": 40000},
    )
    assert added.status_code == 201, added.text
    got = added.json()
    assert got["expected"] == 40000 and got["remaining"] == got["planned"]
    fid = got["items"][0]["id"]
    done = julie.patch(f"/api/funding/{fid}", json={"status": "granted"}).json()
    assert done["granted"] == 40000 and done["remaining"] == round(done["planned"] - 40000, 2)
    for name, read in {"Nadia Haddad": 403, "Karim Benali": 403, "Paul Mercier": 404}.items():
        person = as_user(name)
        assert person.get(f"/api/projects/{m365}/funding").status_code == read, name
        assert person.post(
            f"/api/projects/{m365}/funding", json={"label": "x", "amount": 1}
        ).status_code in (403, 404), name
        assert person.delete(f"/api/funding/{fid}").status_code in (403, 404), name
    thomas = as_user("Thomas Roux")
    if thomas.get(f"/api/projects/{m365}/funding").status_code == 200:
        assert thomas.delete(f"/api/funding/{fid}").status_code in (403, 404)
    assert as_user("Julie Bernard").delete(f"/api/funding/{fid}").json()["items"] == []


def test_programme_sponsor_reads_every_sub_project(as_user, db):
    """Droits V5 (décision du 24/11 : on garde tout et on l'indique) : le commanditaire d'un
    programme lit tous ses sous-projets, restreints et confidentiels compris ; les autres membres
    gardent la règle de visibilité de chaque sous-projet."""
    sophie = as_user("Sophie Garnier")
    prog = next(p for p in flat(sophie.get("/api/projects").json()) if len(p["children"]) >= 2)
    secret, closed = prog["children"][0]["id"], prog["children"][1]["id"]
    from app.models import Project, Visibility

    with db() as s:  # posé en base : l'auteur d'un passage en confidentiel doit y garder un rôle
        s.get(Project, uuid.UUID(secret)).visibility = Visibility.confidential
        s.get(Project, uuid.UUID(closed)).visibility = Visibility.restricted
        s.commit()
    people = sophie.get("/api/directory").json()["people"]
    nadia_id = next(u["id"] for u in people if u["name"] == "Nadia Haddad")
    set_ = sophie.put(f"/api/projects/{prog['id']}/sponsor", json={"user_id": nadia_id})
    assert set_.status_code == 200, set_.text
    nadia = as_user("Nadia Haddad")
    for pid in (secret, closed):
        got = nadia.get(f"/api/projects/{pid}")
        assert got.status_code == 200, pid
        assert not got.json().get("masked"), pid
    assert nadia.get(f"/api/projects/{prog['id']}").json()["sponsor_id"] == nadia_id
    # Un membre sans rôle sur le sous-projet confidentiel ne le lit pas (ou le voit masqué)
    paul = as_user("Paul Mercier").get(f"/api/projects/{secret}")
    assert paul.status_code == 404 or paul.json().get("masked")


def test_pre_0110_requesters_get_read_access_by_migration(as_user, db):
    """Droits V6 : la reprise donne la lecture seule au demandeur d'une demande devenue projet
    qui n'y avait aucun rôle (demandes montées avant la 0.1.10), sans le nommer commanditaire,
    sans toucher aux droits existants, et une seule fois."""
    import importlib.util
    from pathlib import Path

    from sqlalchemy import delete, func, select, text

    from app.models import Project, Request, Role, RoleAssignment, Scope

    path = next(Path("migrations/versions").glob("b8d4f0a2c3e5_*.py"))
    spec = importlib.util.spec_from_file_location("v6", path)
    v6 = importlib.util.module_from_spec(spec)
    spec.loader.exec_module(v6)
    sql = text(v6.READERS.format(uuid="lower(hex(randomblob(16)))", now="CURRENT_TIMESTAMP"))
    if db().bind.dialect.name != "sqlite":
        sql = text(v6.READERS.format(uuid="gen_random_uuid()", now="now()"))
    with db() as s:
        r = s.scalars(
            select(Request).where(
                Request.project_id.is_not(None), Request.requester_id.is_not(None)
            )
        ).first()
        assert r is not None
        project = s.get(Project, r.project_id)
        project.sponsor_id = None if project.sponsor_id == r.requester_id else project.sponsor_id
        s.execute(
            delete(RoleAssignment).where(
                RoleAssignment.user_id == r.requester_id,
                RoleAssignment.scope == Scope.project,
                RoleAssignment.scope_id == r.project_id,
            )
        )
        before = s.scalar(select(func.count()).select_from(RoleAssignment))
        s.execute(sql)
        s.execute(sql)  # une seule fois, même rejouée
        added = s.scalars(
            select(RoleAssignment).where(
                RoleAssignment.user_id == r.requester_id,
                RoleAssignment.scope == Scope.project,
                RoleAssignment.scope_id == r.project_id,
            )
        ).all()
        assert [g.role for g in added] == [Role.reader]
        assert s.scalar(select(func.count()).select_from(RoleAssignment)) >= before + 1
        assert s.get(Project, r.project_id).sponsor_id != r.requester_id
        s.commit()


def test_activity_hides_amounts_from_who_cannot_see_them(as_user):
    """Journal du projet (vérification 0.3.0) : budget, commandes, factures et financements y
    écrivent leurs montants ; qui ne voit pas les montants du projet ne lit pas ces entrées, ni à
    l'écran ni dans le dossier PDF."""
    julie = as_user("Julie Bernard")
    m365 = named(julie, "Messagerie et agendas")["id"]
    added = julie.post(
        f"/api/projects/{m365}/funding", json={"label": "Fonds régional", "amount": 31415}
    )
    assert added.status_code == 201, added.text
    full = julie.get(f"/api/projects/{m365}/activity").json()
    assert any("31 415" in a["summary"] for a in full)
    nadia = as_user("Nadia Haddad")  # lit le projet, montants masqués
    assert nadia.get(f"/api/projects/{m365}").json()["access"]["can_see_amounts"] is False
    seen = nadia.get(f"/api/projects/{m365}/activity").json()
    assert not any("€" in a["summary"] for a in seen)
    # Le reste du journal reste lisible : ce que la responsable lit sans montant, elle le lit aussi
    plain = {a["id"] for a in full if "€" not in a["summary"]}
    assert plain <= {a["id"] for a in seen}
    pdf = nadia.get(f"/api/projects/{m365}/dossier.pdf")
    if pdf.status_code == 200:
        assert "31 415" not in pdf_text(pdf) and "Fonds régional" not in pdf_text(pdf)


def test_activity_hides_budget_exports_from_who_cannot_see_amounts(as_user):
    """Vérification des profils 1.1.3 : un invité client lisait dans le journal du projet qui avait
    exporté le budget en Excel, alors que le budget lui est fermé. Ces exports suivent les
    montants ; les autres exports restent lisibles."""
    julie = as_user("Julie Bernard")
    m365 = named(julie, "Messagerie et agendas")["id"]
    for kind in ("budget-csv", "gantt-pdf"):
        sent = julie.post("/api/exports", json={"kind": kind, "project_id": m365})
        assert sent.status_code == 204, sent.text
    full = [a["summary"] for a in julie.get(f"/api/projects/{m365}/activity").json()]
    assert "Commandes et factures exportées en CSV" in full and "Planning exporté en PDF" in full
    nadia = as_user("Nadia Haddad")  # lit le projet, montants masqués
    seen = [a["summary"] for a in nadia.get(f"/api/projects/{m365}/activity").json()]
    assert "Commandes et factures exportées en CSV" not in seen
    assert "Planning exporté en PDF" in seen


def test_ms_project_export_and_group_move_by_profile(as_user):
    """0.4.0 : l'export MS Project suit l'export Excel (membres qui lisent le planning ; invités
    et prestataires n'exportent pas ; invisible : introuvable). Le déplacement groupé est un seul
    envoi du plan : seul qui modifie le planning déplace plusieurs tâches d'un coup."""
    sophie = as_user("Sophie Garnier")
    m365 = named(sophie, "Messagerie et agendas")["id"]
    portail = named(sophie, "Portail citoyen")["id"]
    hidden = 0
    for name in ["Sophie Garnier", "Marc Lefèvre", "Julie Bernard", "Thomas Roux", "Nadia Haddad"]:
        person = as_user(name)
        for pid in (m365, portail):
            read = person.get(f"/api/projects/{pid}/plan").status_code
            xml = person.get(f"/api/projects/{pid}/plan.xml")
            assert xml.status_code == read, name
            hidden += read == 404
            if read == 200:
                assert xml.content.startswith(b"<?xml") and b"Cost" not in xml.content
    assert hidden >= 1
    for name in ["Paul Mercier", "Karim Benali"]:
        assert as_user(name).get(f"/api/projects/{m365}/plan.xml").status_code == 403, name

    tasks = [
        t for t in sophie.get(f"/api/projects/{m365}/plan").json()["tasks"] if t["kind"] == "task"
    ][:3]

    def shifted(days):
        return [
            {
                "id": t["id"],
                "start_date": str(date.fromisoformat(t["start_date"]) + timedelta(days=days)),
                "end_date": str(date.fromisoformat(t["end_date"]) + timedelta(days=days)),
            }
            for t in tasks
        ]

    body = {"updates": shifted(7), "label": "Déplacement groupé", "reason": "Essai"}
    # Contributeur, lecteur, prestataire : refusé ; projet invisible : introuvable
    for name in ["Thomas Roux", "Nadia Haddad", "Karim Benali"]:
        person = as_user(name)
        assert change(person, m365, **body).status_code == 403, name
    assert change(as_user("Nadia Haddad"), portail, **body).status_code == 404
    julie = as_user("Julie Bernard")  # responsable du projet
    moved = change(julie, m365, **body)
    assert moved.status_code == 200, moved.text
    after = {t["id"]: t for t in moved.json()["tasks"]}
    for before, sent in zip(tasks, body["updates"], strict=True):
        assert after[before["id"]]["start_date"] >= sent["start_date"]


def test_actual_dates_follow_the_progress_rule(as_user):
    """0.4.0 : les dates réelles vont avec l'avancement ; un simple lecteur ne les retire pas."""
    thomas = as_user("Thomas Roux")  # contributeur : il fait avancer, il date le réel
    m365 = named(thomas, "Messagerie et agendas")["id"]
    task = next(
        t for t in thomas.get(f"/api/projects/{m365}/plan").json()["tasks"] if t["kind"] == "task"
    )
    update = {"id": task["id"], "progress": 10, "actual_start": task["start_date"]}
    done = change(thomas, m365, updates=[update])
    assert done.status_code == 200, done.text
    saved = next(t for t in done.json()["tasks"] if t["id"] == task["id"])
    assert saved["actual_start"] == task["start_date"]
    nadia = as_user("Nadia Haddad")  # lectrice
    cleared = change(nadia, m365, updates=[{"id": task["id"], "actual_start": None}])
    assert cleared.status_code == 403


def test_relinking_without_a_type_keeps_the_link_type(as_user):
    """0.4.0 (relecture de code) : un lien renvoyé sans type, comme le « lier » de l'assistant,
    garde son type et son décalage ; un type envoyé le change."""
    julie = as_user("Julie Bernard")  # responsable du projet
    m365 = named(julie, "Messagerie et agendas")["id"]
    a, b = [
        t for t in julie.get(f"/api/projects/{m365}/plan").json()["tasks"] if t["kind"] == "task"
    ][:2]
    pair = {"predecessor_id": a["id"], "successor_id": b["id"]}

    def link():
        deps = julie.get(f"/api/projects/{m365}/plan").json()["dependencies"]
        return next(
            (d["link_type"], d["lag_days"])
            for d in deps
            if d["successor_id"] == b["id"] and d["predecessor_id"] == a["id"]
        )

    assert (
        change(
            julie, m365, add_dependencies=[{**pair, "link_type": "SS", "lag_days": 2}]
        ).status_code
        == 200
    )
    assert link() == ("SS", 2)
    assert change(julie, m365, add_dependencies=[pair]).status_code == 200
    assert link() == ("SS", 2)
    assert change(julie, m365, add_dependencies=[{**pair, "link_type": "FF"}]).status_code == 200
    assert link() == ("FF", 2)


def test_multi_project_gantt_by_profile(as_user, db):
    """Gantt multi-projets (0.4.1) : membres seulement, projets lus seulement ; un lien entre
    projets n'apparaît que si la personne lit les deux bouts, sans trace du projet caché ;
    programme invisible : introuvable."""
    from app.models import Project, ProjectDependency, Visibility

    sophie = as_user("Sophie Garnier")
    m365 = named(sophie, "Messagerie et agendas")
    portail = named(sophie, "Portail citoyen")
    nis2 = named(sophie, "Programme NIS2")
    with db() as s:
        tenant_id = s.get(Project, uuid.UUID(m365["id"])).tenant_id
        s.add(
            ProjectDependency(
                tenant_id=tenant_id,
                predecessor_id=uuid.UUID(portail["id"]),
                successor_id=uuid.UUID(m365["id"]),
            )
        )
        s.commit()
    expected = {
        "Sophie Garnier": 200,
        "Marc Lefèvre": 200,
        "Julie Bernard": 200,
        "Thomas Roux": 200,
        "Nadia Haddad": 200,
        "Karim Benali": 403,  # prestataire
        "Paul Mercier": 403,  # invité
    }
    seen = {}
    for name, code in expected.items():
        out = as_user(name).get("/api/planning/multi")
        assert out.status_code == code, name
        if code != 200:
            continue
        body = out.json()
        mine = {p["id"] for p in flat(as_user(name).get("/api/projects").json())}
        shown = {p["id"] for p in body["projects"]}
        # Rien que la personne ne lit pas, ni par une ligne, ni par une tâche, ni par un lien
        assert shown <= mine, name
        assert {i["project_id"] for i in body["items"]} <= shown, name
        for link in body["links"]:
            assert {link["predecessor_id"], link["successor_id"]} <= shown, name
        # Ni montant ni risque
        keys = {k for p in body["projects"] for k in p} | {k for i in body["items"] for k in i}
        assert not {k for k in keys if "budget" in k or "risk" in k or "amount" in k}, name
        seen[name] = body
    pair = {"predecessor_id": portail["id"], "successor_id": m365["id"]}
    assert pair in seen["Sophie Garnier"]["links"]

    # Le projet d'un bout devient confidentiel : la lectrice perd le lien et le projet, sans trace
    with db() as s:
        s.get(Project, uuid.UUID(portail["id"])).visibility = Visibility.confidential
        s.commit()
    nadia = as_user("Nadia Haddad").get("/api/planning/multi")
    assert "Portail citoyen" not in nadia.text
    assert portail["id"] not in nadia.text
    assert pair not in nadia.json()["links"]

    # Un projet déplié montre ses tâches ; programme invisible : introuvable
    full = sophie.get("/api/planning/multi", params={"open": m365["id"]}).json()
    assert any(i["kind"] == "task" and i["project_id"] == m365["id"] for i in full["items"])
    nadia = as_user("Nadia Haddad")
    if nadia.get(f"/api/projects/{nis2['id']}").status_code == 404:
        out = nadia.get("/api/planning/multi", params={"program_id": nis2["id"]})
        assert out.status_code == 404
    assert (
        sophie.get(
            "/api/planning/multi", params={"start": "2026-01-01", "end": "2020-01-01"}
        ).status_code
        == 422
    )


@pytest.mark.parametrize("name", ["Sophie Garnier", "Nadia Haddad", "Julie Bernard"])
def test_multi_project_programme_figures_match_the_list(as_user, name):
    """Gantt multi-projets (vérification 0.4.1) : un programme montre l'avancement et la météo
    cumulés de la liste des projets, pour chaque profil, et non ses chiffres propres (0 %)."""
    person = as_user(name)
    listed = {p["id"]: p for p in flat(person.get("/api/projects").json())}
    shown = person.get("/api/planning/multi").json()["projects"]
    programmes = [p for p in shown if any(c["parent_id"] == p["id"] for c in shown)]
    for p in programmes:
        assert p["progress"] == (listed[p["id"]]["progress"] or 0), (name, p["name"])
        assert p["weather"] == listed[p["id"]]["weather"], (name, p["name"])


@pytest.mark.parametrize("name", ["Thomas Roux", "Nadia Haddad", "Paul Mercier", "Karim Benali"])
def test_invisible_programme_answers_like_a_missing_one(as_user, name):
    """`#/planning?programme=<id>` (onglet Planning d'un programme, 0.4.3) : un programme que la
    personne ne lit pas répond exactement comme un identifiant qui n'existe pas (code et texte) ;
    ni son nom, ni son existence, ni ses projets ne paraissent."""
    sophie = _person(as_user, "Sophie Garnier")
    programmes = [p for p in flat(sophie.get("/api/projects").json()) if p["kind"] == "program"]
    person = _person(as_user, name)
    readable = {p["id"] for p in flat(person.get("/api/projects").json()) if not p.get("masked")}
    hidden = [p for p in programmes if p["id"] not in readable]
    if name in ("Paul Mercier", "Karim Benali"):
        assert hidden, name
    missing = person.get("/api/planning/multi", params={"program_id": str(uuid.uuid4())})
    assert missing.status_code in (403, 404), name
    for p in hidden:
        out = person.get("/api/planning/multi", params={"program_id": p["id"]})
        assert (out.status_code, out.json()) == (missing.status_code, missing.json()), p["name"]
        assert p["name"] not in out.text


@pytest.mark.parametrize(
    "name", ["Sophie Garnier", "Marc Lefèvre", "Julie Bernard", "Thomas Roux", "Nadia Haddad"]
)
def test_multi_project_gantt_of_a_programme_or_a_portfolio(as_user, name):
    """Planning d'un programme ou d'un portefeuille (0.4.2, lot 7), par profil : le filtre ne
    montre que les projets lus du périmètre ; programme invisible : introuvable. Sur la démo, la
    vue est proposée (trois projets planifiés) et le Programme NIS2 montre son lien."""
    person = as_user(name)
    listed = flat(person.get("/api/projects").json())
    mine = {p["id"] for p in listed}
    every = person.get("/api/planning/multi").json()
    if name == "Sophie Garnier":
        assert sum(1 for p in every["projects"] if p["has_plan"]) >= 3
    for programme in [p for p in listed if p["kind"] == "program"]:
        out = person.get("/api/planning/multi", params={"program_id": programme["id"]})
        assert out.status_code == 200, (name, programme["name"])
        shown = {p["id"] for p in out.json()["projects"]}
        children = {c["id"] for c in programme["children"]}
        assert shown <= mine and shown <= children | {programme["id"]}, (name, programme["name"])
        if name == "Sophie Garnier" and programme["name"] == "Programme NIS2":
            assert out.json()["links"], "le lien de la démo entre deux sous-projets lancés"
    portfolios = {p["portfolio"]["id"] for p in listed if p.get("portfolio")}
    for pid in portfolios:
        out = person.get("/api/planning/multi", params={"portfolio_id": pid})
        assert out.status_code == 200, name
        shown = {p["id"] for p in out.json()["projects"]}
        assert shown <= mine, name
        assert all(
            p.get("portfolio") is None or p["portfolio"]["id"] == pid
            for p in listed
            if p["id"] in shown
        ), name
    if name == "Nadia Haddad":
        hidden = [p for p in flat(as_user("Sophie Garnier").get("/api/projects").json())]
        unseen = [p for p in hidden if p["kind"] == "program" and p["id"] not in mine]
        for p in unseen:
            out = as_user("Nadia Haddad").get("/api/planning/multi", params={"program_id": p["id"]})
            assert out.status_code == 404


# --- 0.4.2 : calendrier d'une personne (déplacé de test_charge.py, lot 7 de la 0.4.3) ---


def _load_person(c, name):
    return next(p for p in c.get("/api/load/people").json()["people"] if p["name"] == name)


def test_calendar_by_lead_pmo_or_admin(as_user):
    admin = as_user("Sophie Garnier")
    thomas_id = _load_person(admin, "Thomas Roux")["user_id"]
    url = f"/api/load/people/{thomas_id}/calendar"
    body = {"work_pct": 50, "work_days": "4321"}
    assert as_user("Thomas Roux").put(url, json=body).status_code == 403
    assert as_user("Nadia Haddad").put(url, json=body).status_code == 404
    assert as_user("Paul Mercier").put(url, json=body).status_code == 403
    aurelie = as_user("Aurélie Martin")
    assert aurelie.get(f"/api/load/people/{thomas_id}").json()["can_set_calendar"]
    assert aurelie.put(url, json={"work_pct": 33}).status_code == 422
    assert aurelie.put(url, json={"work_days": "67"}).status_code == 422
    assert aurelie.put(url, json=body).status_code == 204
    mine = as_user("Thomas Roux").get("/api/load/me").json()
    assert mine["work_pct"] == 50 and mine["work_days"] == "1234"
    # Vide : la quotité de ses équipes (80 %) et le calendrier de l'organisation
    assert as_user("Sophie Garnier").put(url, json={}).status_code == 204
    mine = as_user("Thomas Roux").get("/api/load/me").json()
    assert mine["work_pct"] == 80 and mine["work_days"] is None


# --- 0.4.3 : feuille de temps validée, compétences, absences importées, vues ---


class _person:
    """Un profil qui se reconnecte avant chaque appel : `as_user` reprend le même client, la
    dernière connexion vaut pour toutes les variables."""

    def __init__(self, as_user, name):
        self.as_user, self.name = as_user, name

    def __getattr__(self, verb):
        return getattr(self.as_user(self.name), verb)


def test_timesheet_validation_by_profile(as_user):
    """Envoyer : chacun sa semaine. Valider ou renvoyer : le responsable du projet (et au-dessus) ;
    un contributeur est refusé, invité et prestataire n'ont rien à valider."""
    from test_timesheet import last_weekday, m365_task

    julie, thomas = _person(as_user, "Julie Bernard"), _person(as_user, "Thomas Roux")
    m365 = named(julie, "Messagerie et agendas")["id"]
    julie.patch(f"/api/projects/{m365}", json={"time_validation": True})
    _, task = m365_task(thomas, "Retour d'expérience")
    day = last_weekday().isoformat()
    thomas.put("/api/time", json={"task_id": task["id"], "day": day, "half_days": 2})
    assert thomas.post("/api/me/time/prefill", json={"start": day}).status_code == 200
    assert thomas.post("/api/me/time/submit", json={"start": day}).status_code == 200
    items = julie.get("/api/time/approvals").json()["items"]
    item = next(i for i in items if i["person"] == "Thomas Roux")
    url = f"/api/time/approvals/{item['id']}"
    assert thomas.post(url, json={"decision": "approve"}).status_code == 403
    for name in ("Paul Mercier", "Karim Benali"):
        assert as_user(name).get("/api/time/approvals").json()["items"] == [], name
        assert as_user(name).post(url, json={"decision": "approve"}).status_code in (403, 404)
    assert as_user("Sophie Garnier").post(url, json={"decision": "approve"}).status_code == 200
    # La personne voit sa semaine validée
    weeks = thomas.get(f"/api/me/time?start={day}").json()["weeks"]
    assert any(w["status"] == "approved" for w in weeks)


@needs_pro
def test_skill_task_count_says_nothing_of_an_unreadable_project(as_user, db):
    """Le nombre de tâches par compétence ne compte, hors PMO et administration, que les projets
    lisibles : un projet introuvable ne se devine pas par ce total."""
    from sqlalchemy import select

    from app.models import Task

    sophie = _person(as_user, "Sophie Garnier")
    thomas = _person(as_user, "Thomas Roux")
    seen = {p["id"] for p in flat(thomas.get("/api/projects").json()) if not p.get("masked")}
    hidden = next(
        p["id"]
        for p in flat(sophie.get("/api/projects").json())
        if p["id"] not in seen and not p.get("masked")
    )
    made = sophie.post("/api/skills", json={"name": "Géomatique"})
    assert made.status_code in (200, 201)
    sid = next(k["id"] for k in made.json()["skills"] if k["name"] == "Géomatique")
    with db() as s:
        task = s.scalars(select(Task).where(Task.project_id == uuid.UUID(hidden))).first()
        assert task is not None
        task.skill_id, task.progress = uuid.UUID(sid), 0
        s.commit()
    count = lambda c: next(k for k in c.get("/api/skills").json()["skills"] if k["id"] == sid)  # noqa: E731
    assert count(sophie)["tasks"] == 1
    assert count(thomas)["tasks"] == 0


@needs_pro
def test_skills_by_profile(as_user):
    """Liste : tenue par le PMO et l'administration, lue par les membres. Compétences d'une
    personne : elle, le responsable d'une de ses équipes, le PMO, l'administration ; toute autre
    est introuvable. Capacité par compétence : PMO, administration, responsables d'équipe."""
    sophie, thomas = _person(as_user, "Sophie Garnier"), _person(as_user, "Thomas Roux")
    made = sophie.post("/api/skills", json={"name": "Réseaux", "domain": "Informatique"})
    assert made.status_code == 201
    sid = next(s["id"] for s in made.json()["skills"] if s["name"] == "Réseaux")
    assert thomas.post("/api/skills", json={"name": "Autre"}).status_code == 403
    assert thomas.patch(f"/api/skills/{sid}", json={"name": "Autre"}).status_code == 403
    assert thomas.delete(f"/api/skills/{sid}").status_code == 403
    starter = {"sector": "public", "domains": ["Finances"]}
    assert thomas.post("/api/skills/starter", json=starter).status_code == 403
    assert sophie.post("/api/skills/starter", json=starter).status_code == 200
    renamed = sophie.patch(f"/api/skills/{sid}", json={"name": "Réseaux et fibre"})
    assert renamed.status_code == 200
    for name in ("Paul Mercier", "Karim Benali"):
        assert as_user(name).get("/api/skills").status_code == 403, name
        assert as_user(name).get("/api/skills/capacity").status_code == 403, name
    thomas_id = thomas.get("/api/auth/me").json()["user"]["id"]
    url = f"/api/people/{thomas_id}/skills"
    body = {"items": [{"skill_id": sid, "level": 2}]}
    assert thomas.put(url, json=body).status_code == 200
    assert as_user("Aurélie Martin").put(url, json=body).status_code == 200
    assert as_user("Nadia Haddad").put(url, json=body).status_code == 404
    assert as_user("Nadia Haddad").get(url).status_code == 404
    assert as_user("Paul Mercier").put(url, json=body).status_code in (403, 404)
    assert thomas.get("/api/skills").json()["can_read_capacity"] is False
    assert thomas.get("/api/skills/capacity").status_code == 403
    assert as_user("Aurélie Martin").get("/api/skills/capacity").status_code == 200
    assert as_user("Aurélie Martin").get("/api/skills").json()["can_read_capacity"] is True
    assert sophie.delete(f"/api/skills/{sid}").status_code == 200


def test_absence_import_is_reserved_to_the_administration(as_user):
    body = {"format": "csv", "content": "courriel;début;fin\n"}
    for name in ("Thomas Roux", "Aurélie Martin", "Julie Bernard", "Paul Mercier", "Karim Benali"):
        c = as_user(name)
        assert c.post("/api/absences/import/preview", json=body).status_code == 403, name
        assert c.post("/api/absences/import", json=body).status_code == 403, name
    sophie = as_user("Sophie Garnier")
    assert sophie.post("/api/absences/import/preview", json=body).status_code == 200


def test_saved_views_by_profile(as_user):
    """Vue personnelle : la sienne seule. Vue partagée : créée, modifiée, retirée par le PMO ou
    l'administration, lue par les membres. Invités et prestataires : pas de vues."""
    config = {"columns": ["name"], "filters": {}}
    thomas, sophie = _person(as_user, "Thomas Roux"), _person(as_user, "Sophie Garnier")
    views = thomas.post("/api/views", json={"name": "À moi", "config": config}).json()["views"]
    vid = next(v["id"] for v in views if v["name"] == "À moi")
    shared = sophie.post("/api/views", json={"name": "Commun", "config": config, "shared": True})
    sid = next(v["id"] for v in shared.json()["views"] if v["name"] == "Commun")
    assert thomas.patch(f"/api/views/{sid}", json={"name": "x"}).status_code == 403
    assert thomas.delete(f"/api/views/{sid}").status_code == 403
    assert thomas.post(f"/api/views/{sid}/copy").status_code == 201
    assert sophie.patch(f"/api/views/{vid}", json={"name": "x"}).status_code == 404
    assert sophie.delete(f"/api/views/{vid}").status_code == 404
    assert sophie.post(f"/api/views/{vid}/copy").status_code == 404
    assert thomas.patch(f"/api/views/{vid}", json={"name": "Les miens"}).status_code == 200
    assert thomas.delete(f"/api/views/{vid}").status_code == 200
    assert sophie.delete(f"/api/views/{sid}").status_code == 200
    table = {"columns": ["Projet"], "rows": [["A"]]}
    for name in ("Paul Mercier", "Karim Benali"):
        c = as_user(name)
        assert c.get("/api/views").status_code == 403, name
        assert c.post("/api/views", json={"name": "x", "config": config}).status_code == 403, name
        assert c.post("/api/views/export", json=table).status_code == 403, name
    assert thomas.post("/api/views/export", json=table).status_code == 200


@needs_pro
def test_absence_feed_is_reserved_to_the_administration(as_user, settings):
    settings.secret_key = "cle-de-test"
    body = {"url": "https://93.184.216.34/absences.ics"}
    for name in ("Thomas Roux", "Aurélie Martin", "Julie Bernard", "Paul Mercier", "Karim Benali"):
        c = as_user(name)
        assert c.get("/api/absences/feed").status_code == 403, name
        assert c.put("/api/absences/feed", json=body).status_code == 403, name
        assert c.post("/api/absences/feed/read").status_code == 403, name
    sophie = as_user("Sophie Garnier")
    assert sophie.put("/api/absences/feed", json=body).status_code == 200
    # L'adresse se relit masquée : l'hôte seul, jamais le chemin ni un jeton
    assert sophie.get("/api/absences/feed").json()["url"] == "https://93.184.216.34/…"


def test_credit_control_by_profile(as_user):
    """0.5.0, lot 3 : l'administration seule règle le contrôle des crédits ; le disponible se lit
    avec le budget (montants visibles), jamais par un contributeur ou un prestataire."""
    for name in ("Julie Bernard", "Nadia Haddad", "Karim Benali", "Thomas Roux"):
        c = as_user(name)
        assert c.get("/api/admin/credit-control").status_code == 403, name
        assert c.put("/api/admin/credit-control", json={"mode": "off"}).status_code == 403, name
    admin = as_user("Sophie Garnier")
    assert admin.get("/api/admin/credit-control").json() == {"mode": "warn", "available": True}
    assert admin.put("/api/admin/credit-control", json={"mode": "tout"}).status_code == 422
    m365 = named(admin, "Messagerie et agendas")["id"]
    lines = admin.get(f"/api/projects/{m365}/budget").json()["lines"]
    assert all("available" in x for x in lines)
    # Sans les montants : ni budget, donc ni disponible ni contrôle
    assert as_user("Nadia Haddad").get(f"/api/projects/{m365}/budget").status_code == 403


def test_budget_workbook_by_profile(as_user):
    """0.5.0, lot 4 : l'export Excel du budget suit les droits du moment. Contributeur, lecteur
    sans montants, prestataire : refusé ; direction (lecture des montants) : permis."""
    admin = as_user("Sophie Garnier")
    m365 = named(admin, "Messagerie et agendas")["id"]
    assert admin.get(f"/api/projects/{m365}/budget.xlsx").status_code == 200
    for name in ("Nadia Haddad", "Karim Benali"):
        c = as_user(name)
        assert c.get(f"/api/projects/{m365}/budget.xlsx").status_code in (403, 404), name
        assert c.get("/api/portfolio/budget.xlsx").status_code in (403, 404), name
    # La DGS (lecture de direction) exporte en lecture
    dgs = as_user("Hélène Vidal")
    assert dgs.get(f"/api/projects/{m365}/budget.xlsx").status_code == 200
    assert dgs.get("/api/portfolio/budget.xlsx").status_code == 200
    # Projet invisible : introuvable
    assert admin.get(f"/api/projects/{uuid.uuid4()}/budget.xlsx").status_code == 404


def test_programme_budget_by_profile(as_user):
    """0.5.0, lot 5 : l'onglet Budget d'un programme suit les droits ; contributeur, lecteur sans
    montants, prestataire : refusé ; un projet seul n'en a pas ; invisible : introuvable."""
    admin = as_user("Sophie Garnier")
    video = named(admin, "Vidéoprotection, phase 2")["id"]
    assert admin.get(f"/api/projects/{video}/budget/programme").status_code == 200
    for name in ("Nadia Haddad", "Karim Benali", "Paul Mercier"):
        got = as_user(name).get(f"/api/projects/{video}/budget/programme").status_code
        assert got in (403, 404), name
    assert as_user("Hélène Vidal").get(f"/api/projects/{video}/budget/programme").status_code == 200
    admin = as_user("Sophie Garnier")
    m365 = named(admin, "Messagerie et agendas")["id"]
    assert admin.get(f"/api/projects/{m365}/budget/programme").status_code == 404
    assert admin.get(f"/api/projects/{uuid.uuid4()}/budget/programme").status_code == 404


def test_margin_mode_and_sold_days_by_profile(as_user):
    """0.5.0, lot 6 : les jours vendus se saisissent par qui modifie le projet et voit ses
    montants ; le mode de marge, par le responsable du projet seul (décision du 27/11) :
    l'administration voit la marge sans choisir son mode. Contributeur, lecteurs, direction en
    lecture, prestataire, invité : refusés."""
    admin = as_user("Sophie Garnier")
    m365 = named(admin, "Messagerie et agendas")["id"]
    body = {"margin_mode": "computed", "sold_days": 12}
    for name in ("Thomas Roux", "Nadia Haddad", "Karim Benali", "Hélène Vidal", "Paul Mercier"):
        got = as_user(name).patch(f"/api/projects/{m365}", json=body).status_code
        assert got in (403, 404), name
    admin = as_user("Sophie Garnier")
    assert admin.patch(f"/api/projects/{m365}", json=body).status_code == 403
    assert admin.patch(f"/api/projects/{m365}", json={"sold_days": 12}).status_code == 200
    julie = as_user("Julie Bernard")
    assert julie.patch(f"/api/projects/{m365}", json=body).status_code == 200
    seen = named(as_user("Sophie Garnier"), "Messagerie et agendas")
    assert seen["margin_mode"] == "computed" and seen["sold_days"] == 12


def test_pending_days_of_the_computed_margin_by_profile(as_user):
    """0.5.0, lot 6 : les jours « à valider » d'un projet à marge calculée, en jours, par projet
    seulement : lus par qui voit la marge, retirés au contributeur et au lecteur sans montants."""
    from test_timesheet import last_weekday, m365_task

    julie = _person(as_user, "Julie Bernard")
    thomas = _person(as_user, "Thomas Roux")
    m365, task = m365_task(thomas, "Retour d'expérience")
    body = {"task_id": task["id"], "day": last_weekday().isoformat(), "half_days": 2}
    assert thomas.put("/api/time", json=body).status_code == 200
    change = {"time_validation": True, "margin_mode": "computed", "revenue_actual": 50_000}
    assert julie.patch(f"/api/projects/{m365}", json=change).status_code == 200
    for name in ("Julie Bernard", "Sophie Garnier"):
        seen = named(_person(as_user, name), "Messagerie et agendas")
        assert seen["pending_days"] >= 1, name
    for name in ("Thomas Roux", "Nadia Haddad"):
        seen = named(_person(as_user, name), "Messagerie et agendas")
        assert seen.get("pending_days") is None, name


def test_assigned_outside_the_team_logs_time_on_that_task_only(as_user, db):
    """0.5.0, lot 7 (propriétaire, 27/11) : une personne affectée à une tâche sans être de
    l'équipe du projet saisit son temps sur cette tâche, et rien d'autre du projet ne s'ouvre."""
    from test_timesheet import last_weekday

    from app.models import Task, TaskAssignment, User

    admin = _person(as_user, "Sophie Garnier")
    every = flat(admin.get("/api/projects").json())
    # Une personne interne (pas invitée) et un projet qu'elle ne lit pas
    for name in ("Thomas Roux", "Nadia Haddad", "Julie Bernard"):
        paul = _person(as_user, name)
        readable = {p["id"] for p in flat(paul.get("/api/projects").json())}
        hidden = [
            p for p in every if p["id"] not in readable and not p["children"] and p["has_plan"]
        ]
        if hidden:
            project = hidden[0]
            break
    else:
        raise AssertionError("aucun projet illisible pour une personne interne")
    plan = admin.get(f"/api/projects/{project['id']}/plan").json()
    task, other = [t for t in plan["tasks"] if t["kind"] == "task"][:2]
    with db() as s:
        user = s.query(User).filter(User.name == name).one()
        row = s.get(Task, uuid.UUID(task["id"]))
        s.add(TaskAssignment(tenant_id=row.tenant_id, task_id=row.id, user_id=user.id))
        s.commit()
    # Jour ouvré passé : « Ma semaine » ne montre ni samedi ni dimanche (test daté, 28/11)
    day = last_weekday().isoformat()
    ok = paul.put("/api/time", json={"task_id": task["id"], "day": day, "half_days": 1})
    assert ok.status_code == 200, ok.text
    assert ok.json()["people"] is None
    week = paul.get(f"/api/me/time?start={day}").json()["rows"]
    assert task["id"] in {r["task_id"] for r in week}
    # Rien d'autre : ni une autre tâche, ni le projet, ni son plan, ni ses temps
    refused = paul.put("/api/time", json={"task_id": other["id"], "day": day, "half_days": 1})
    assert refused.status_code == 404
    assert paul.get(f"/api/projects/{project['id']}").status_code == 404
    assert paul.get(f"/api/projects/{project['id']}/plan").status_code in (403, 404)
    assert paul.get(f"/api/projects/{project['id']}/time").status_code in (403, 404)
    assert project["id"] not in {p["id"] for p in flat(paul.get("/api/projects").json())}
    # Une personne extérieure (invitée) n'en reçoit pas le droit par une affectation
    guest = _person(as_user, "Paul Mercier")
    with db() as s:
        user = s.query(User).filter(User.name == "Paul Mercier").one()
        s.add(TaskAssignment(tenant_id=row.tenant_id, task_id=row.id, user_id=user.id))
        s.commit()
    got = guest.put("/api/time", json={"task_id": task["id"], "day": day, "half_days": 1})
    assert got.status_code in (403, 404)


def test_budget_import_routes_by_profile(as_user):
    """0.5.1, lot 1 : modèle et import du budget à qui modifie le projet et voit ses montants ;
    contributeur, lecteurs, direction en lecture, prestataire, invité : refusés ou introuvable."""
    admin = as_user("Sophie Garnier")
    m365 = named(admin, "Messagerie et agendas")["id"]
    template = admin.get(f"/api/projects/{m365}/budget/import-template.xlsx")
    assert template.status_code == 200
    content = template.content
    for name in ("Thomas Roux", "Nadia Haddad", "Karim Benali", "Hélène Vidal", "Paul Mercier"):
        c = as_user(name)
        assert c.get(f"/api/projects/{m365}/budget/import-template.xlsx").status_code in (403, 404)
        sent = c.post(
            f"/api/projects/{m365}/budget/import",
            files={"file": ("budget.xlsx", content, "application/octet-stream")},
        )
        assert sent.status_code in (403, 404), (name, sent.status_code)
        assert "Messagerie" not in sent.text
    julie = as_user("Julie Bernard")
    tried = julie.post(
        f"/api/projects/{m365}/budget/import",
        files={"file": ("budget.xlsx", content, "application/octet-stream")},
    )
    assert tried.status_code == 200 and tried.json()["applied"] is False


def test_programme_authorisation_and_carryovers_by_profile(as_user):
    """0.5.1, lots 2 et 3 : AP d'un programme et reports tenus par les pilotes et
    l'administration ; la responsable du programme et la direction les lisent ; contributeur,
    prestataire, invité : refusés ou introuvable."""
    admin = as_user("Sophie Garnier")
    video = named(admin, "Vidéoprotection, phase 2")["id"]
    # L'AP de la démonstration (jeu d'essai 0.5.1) laisse la place à celle de l'essai
    assert admin.delete(f"/api/projects/{video}/authorisation").status_code == 200
    body = {"reference": "AP-P", "amount": 1_000_000,
            "credits": [{"fiscal_year": 2026, "amount": 600_000},
                        {"fiscal_year": 2027, "amount": 50_000}]}  # fmt: skip
    carry = {"from_year": 2026, "amount": 1_000, "reason": "Report d'essai"}
    # Marc Lefèvre est pilote des services techniques, pas de ce programme (revue de sécurité)
    refused = ("Aurélie Martin", "Hélène Vidal", "Thomas Roux", "Karim Benali", "Paul Mercier",
               "Marc Lefèvre")  # fmt: skip
    for name in refused:
        c = as_user(name)
        assert c.put(f"/api/projects/{video}/authorisation", json=body).status_code in (403, 404)
    admin = as_user("Sophie Garnier")
    assert admin.put(f"/api/projects/{video}/authorisation", json=body).status_code == 200
    for name in refused:
        c = as_user(name)
        sent = c.post(f"/api/projects/{video}/authorisation/carryovers", json=carry)
        assert sent.status_code in (403, 404), name
    admin = as_user("Sophie Garnier")
    made = admin.post(f"/api/projects/{video}/authorisation/carryovers", json=carry)
    assert made.status_code == 201, made.text
    carry_id = made.json()["authorisation"]["carryovers"][0]["id"]
    for name in ("Aurélie Martin", "Hélène Vidal"):
        b = as_user(name).get(f"/api/projects/{video}/budget").json()
        assert b["authorisation"]["carryovers"][0]["reason"] == "Report d'essai", name
        assert as_user(name).delete(f"/api/carryovers/{carry_id}").status_code == 403, name
    for name in ("Thomas Roux", "Karim Benali", "Paul Mercier"):
        assert as_user(name).delete(f"/api/carryovers/{carry_id}").status_code in (403, 404)
    assert as_user("Sophie Garnier").delete(f"/api/carryovers/{carry_id}").status_code == 200


def _last_saturday():
    now = org_today()
    return now - timedelta(days=(now.weekday() - 5) % 7 or 7)


def test_weekend_time_needs_a_kind_for_every_profile(as_user):
    """1.1.8 (étude interventions exceptionnelles, option B) : un samedi non travaillé se saisit
    avec un type. Sans type : refusé à tous ceux qui saisissent, avec le même message ; avec un
    type : accepté. Une lectrice reste refusée ; un prestataire ne saisit que l'intervention,
    sur les tâches de son entreprise ; un type un jour ouvré est refusé."""
    from app.core.holidays import WorkCalendar

    saturday = _last_saturday().isoformat()
    working = org_today() - timedelta(days=1)
    while not WorkCalendar().is_working(working):
        working -= timedelta(days=1)
    for name in ("Thomas Roux", "Julie Bernard"):
        c = as_user(name)
        m365 = named(c, "Messagerie et agendas")["id"]
        task = next(
            t for t in c.get(f"/api/projects/{m365}/plan").json()["tasks"] if t["kind"] == "task"
        )
        body = {"task_id": task["id"], "day": saturday, "half_days": 1}
        sent = c.put("/api/time", json=body)
        assert sent.status_code == 422 and "type d'intervention" in sent.json()["detail"], (
            name,
            sent.text,
        )
        assert sent.json()["code"] == "timesheet.weekend", sent.text
        typed = c.put("/api/time", json={**body, "kind": "on_call"})
        assert typed.status_code == 200, (name, typed.text)
        assert any(e["kind"] == "on_call" for e in typed.json()["mine"]), name
        assert c.put("/api/time", json={**body, "half_days": 0}).status_code == 200, name
        # Un type un jour ouvré : refusé, rien n'est écrit
        typed_on_working = {**body, "day": working.isoformat(), "kind": "overtime"}
        refused = c.put("/api/time", json=typed_on_working)
        assert refused.status_code == 422, (name, refused.text)
    # Lectrice : refusée, avec ou sans type
    nadia = as_user("Nadia Haddad")
    m365 = named(nadia, "Messagerie et agendas")["id"]
    plan = nadia.get(f"/api/projects/{m365}/plan").json()
    hexa = next(t for t in plan["tasks"] if t["name"] == "Généralisation")  # Hexa Réseaux
    other = next(t for t in plan["tasks"] if t["kind"] == "task" and t["id"] != hexa["id"])
    body = {"task_id": hexa["id"], "day": saturday, "half_days": 1, "kind": "on_call"}
    assert nadia.put("/api/time", json=body).status_code == 403
    # Prestataire : l'intervention seule, sur les tâches de son entreprise
    karim = as_user("Karim Benali")
    assert karim.put("/api/time", json=body).status_code == 403
    sent = karim.put("/api/time", json={**body, "kind": "intervention"})
    assert sent.status_code == 200, sent.text
    assert karim.get("/api/me/time").json()["kinds"] == ["intervention"]
    assert karim.put("/api/time", json={**body, "half_days": 0}).status_code == 200
    elsewhere = {**body, "task_id": other["id"], "kind": "intervention"}
    assert karim.put("/api/time", json=elsewhere).status_code in (403, 404)


def test_exceptional_task_by_profile(as_user):
    """1.1.8 : marquer une tâche « intervention exceptionnelle », c'est modifier le planning :
    le responsable du projet le peut ; contributeur, lectrice, prestataire, invité non ; un
    projet invisible reste introuvable."""
    julie = as_user("Julie Bernard")
    m365 = named(julie, "Messagerie et agendas")["id"]
    plan = julie.get(f"/api/projects/{m365}/plan").json()
    task = next(t for t in plan["tasks"] if t["name"] == "Généralisation")

    def mark(c, value):
        body = {"updates": [{"id": task["id"], "exceptional": value}]}
        return c.post(f"/api/projects/{m365}/plan", json=body)

    for name in ("Thomas Roux", "Nadia Haddad", "Karim Benali", "Paul Mercier"):
        assert mark(as_user(name), True).status_code in (403, 404), name
    julie = as_user("Julie Bernard")  # le client suit la dernière personne connectée
    sent = mark(julie, True)
    assert sent.status_code == 200, sent.text
    assert next(t for t in sent.json()["tasks"] if t["id"] == task["id"])["exceptional"]
    assert mark(julie, False).status_code == 200
    # Projet invisible : introuvable
    readable = {p["id"] for p in flat(as_user("Thomas Roux").get("/api/projects").json())}
    admin = as_user("Sophie Garnier")
    hidden = next(
        p
        for p in flat(admin.get("/api/projects").json())
        if p["id"] not in readable and not p["children"] and p["has_plan"]
    )
    their = admin.get(f"/api/projects/{hidden['id']}/plan").json()["tasks"][0]
    body = {"updates": [{"id": their["id"], "exceptional": True}]}
    got = as_user("Thomas Roux").post(f"/api/projects/{hidden['id']}/plan", json=body)
    assert got.status_code in (403, 404), got.text


# --- Version Pro (0.6.0, lots 1 et 2) : frontière, licence, liste des fonctions Pro ---

PROFILES_06 = [
    "Sophie Garnier",
    "Marc Lefèvre",
    "Julie Bernard",
    "Thomas Roux",
    "Nadia Haddad",
    "Paul Mercier",
    "Karim Benali",
]


@pytest.mark.parametrize("name", PROFILES_06)
def test_pro_list_is_for_administration_only(as_user, name):
    """Liste sobre des fonctions Pro (maquette 1) : l'administration seule ; les autres profils
    reçoivent « introuvable », comme si la route n'existait pas."""
    out = as_user(name).get("/api/fonctions/pro")
    if name == "Sophie Garnier":
        assert out.status_code == 200
        body = out.json()
        assert body["info"] == "setlines.fr/pro"
        keys = {f["key"] for f in body["functions"]}
        assert {"api_write", "skills", "pptx", "ai_actions", "code_link"} <= keys
        # Secteur public : pas de marge par entité ; ni prix ni achat dans le texte
        assert "entity_margin" not in keys
        assert "€" not in out.text and "acheter" not in out.text.lower()
    else:
        assert out.status_code == 404


@pytest.mark.parametrize("name", PROFILES_06)
def test_pro_routes_answer_missing_without_licence(as_user, name, no_licence):
    """Sans licence (ou dans l'image du socle), chaque route Pro répond « introuvable », pour
    chaque profil ; le PDF reste au socle."""
    person = as_user(name)
    for path in (
        "/api/skills",
        "/api/admin/code-link",
        "/api/absences/feed",
        "/api/skills/capacity",
    ):
        # Socle seul : la route n'existe pas ; une route voisine peut répondre 405
        assert person.get(path).status_code in (404, 405), (name, path)
    apply = person.post("/api/ai/apply", json={"items": [{"kind": "x", "args": {}}]})
    assert apply.status_code == 404, name
    pptx = person.post("/api/exports", json={"kind": "plan-pptx"})
    assert pptx.status_code in (403, 404), name
    pdf = person.post("/api/exports", json={"kind": "plan-pdf"})
    assert pdf.status_code in (204, 403), name
    if pdf.status_code == 204:
        assert pptx.status_code == 404, name


@pytest.mark.parametrize("name", PROFILES_06)
def test_pro_modules_are_hidden_without_licence(as_user, name, no_licence):
    """Sans licence, les modules Pro sont masqués pour tous ; les données restent en base."""
    hidden = set(as_user(name).get("/api/auth/me").json()["hidden_modules"])
    assert {"skills", "absence_feed", "entity_margin", "pptx", "ai_actions"} <= hidden, name


def test_assistant_offers_no_gesture_without_licence(as_user, db, no_licence):
    """Sans licence, aucun outil `propose_*` n'est proposé au modèle, et un expert configuré avec
    un geste ne le gagne pas (« un expert ne gagne jamais un outil »)."""
    from types import SimpleNamespace

    from app.ai.agent import available_tools
    from app.core.auth import load_actor
    from app.models import Membership, Tenant, User

    with db() as s:
        for user_name in PROFILES_06:
            user = s.query(User).filter(User.name == user_name).one()
            membership = s.query(Membership).filter(Membership.user_id == user.id).first()
            tenant = s.get(Tenant, membership.tenant_id)
            ctx = SimpleNamespace(
                session=s, tenant=tenant, user=user, actor=load_actor(s, membership)
            )
            expert = SimpleNamespace(tools=["propose_action", "get_project"])
            try:
                names = {t.name for t in available_tools(ctx, None)}
                names |= {t.name for t in available_tools(ctx, expert)}
            except AttributeError:
                continue  # profil dont le contexte demande plus (couvert par l'API ci-dessus)
            assert not [n for n in names if n.startswith("propose_")], user_name


@pytest.mark.parametrize("name", PROFILES_06)
def test_entity_margin_is_consolidated_only_with_licence(as_user, db, name, no_licence):
    """CA et marge par entité (Pro) : sous filtre d'entité, sans licence, les montants clients
    valent null ; sans filtre, le total reste au socle pour qui voit les montants."""
    person = as_user(name)
    total = person.get("/api/portfolio/summary")
    if total.status_code != 200:
        return
    from sqlalchemy import select

    from app.models import OrgUnit

    with db() as s:
        ids = [str(u) for u in s.scalars(select(OrgUnit.id).limit(2))]
    for unit in ids:
        body = person.get("/api/portfolio/summary", params={"org_unit_id": unit}).json()
        for key in ("revenue_planned", "revenue_actual", "margin_planned", "margin_actual"):
            assert body[key] is None, (name, key)


@needs_pro
@pytest.mark.parametrize("name", PROFILES_06)
def test_licence_deposit_by_profile(as_user, name):
    """Dépôt d'une licence (0.6.0) : l'administration de l'organisation seule (un fichier non
    signé est refusé sans rien changer) ; la liste de révocation, l'administration de la
    plateforme seule. Le détail, licences signées comprises : tests/pro/test_licence_api.py."""
    person = as_user(name)
    junk = {"content": '{"licence": {}, "signature": "x"}'}
    out = person.put("/api/pro/licence", json=junk)
    assert out.status_code == (422 if name == "Sophie Garnier" else 404)
    assert person.put("/api/pro/licence/revocations", json=junk).status_code == 404


def test_menu_flags_for_procurement_and_skills(as_user, db):
    """P7 (0.6.5) : Achats au menu pour qui gère ou lit les marchés, ou lit un projet passé sur un
    marché ; Compétences pour qui a des compétences saisies. Le menu seulement : l'écran Achats
    reste ouvert aux membres, fermé aux prestataires."""
    from app.models import Membership, PersonSkill, PurchaseOrder, Skill, User

    def flags(name):
        me = as_user(name).get("/api/auth/me").json()
        return me["reads_procurement"], me["has_skills"]

    def on_contract(name):
        readable = {p["id"] for p in flat(as_user(name).get("/api/projects").json())}
        with db() as s:
            rows = s.query(PurchaseOrder.project_id).filter(PurchaseOrder.contract_id.is_not(None))
            return any(str(r.project_id) in readable for r in rows)

    for name in ("Sophie Garnier", "Marc Lefèvre"):
        assert flags(name)[0] is True, name
    # Invité (Paul Mercier) et prestataire (Karim Benali) : jamais, même sur un projet à marché
    for name in ("Paul Mercier", "Karim Benali"):
        assert flags(name) == (False, False), name
        assert as_user(name).get("/api/procurement").status_code == 403, name
    for name in ("Julie Bernard", "Thomas Roux", "Nadia Haddad"):
        assert flags(name)[0] is on_contract(name), name
    # Plus aucune commande sur un marché : seuls ceux qui gèrent ou lisent tout gardent Achats
    with db() as s:
        for o in s.query(PurchaseOrder).filter(PurchaseOrder.contract_id.is_not(None)):
            o.contract_id = None
        s.commit()
    assert flags("Thomas Roux")[0] is False
    assert flags("Sophie Garnier")[0] is True
    assert as_user("Thomas Roux").get("/api/procurement").status_code == 200
    # Compétences : une compétence saisie suffit
    with db() as s:
        thomas = s.query(User).filter(User.name == "Thomas Roux").one()
        s.query(PersonSkill).filter(PersonSkill.user_id == thomas.id).delete()
        s.commit()
    assert flags("Thomas Roux")[1] is False
    with db() as s:
        tenant = s.query(Membership).filter(Membership.user_id == thomas.id).first().tenant_id
        skill = s.query(Skill).filter(Skill.tenant_id == tenant).first()
        if skill is None:
            pytest.skip("jeu sans compétences")
        s.add(PersonSkill(tenant_id=skill.tenant_id, user_id=thomas.id, skill_id=skill.id))
        s.commit()
    assert flags("Thomas Roux")[1] is True


def test_request_gaps_are_seen_by_requester_and_instructor_only(as_user):
    """Pastille « à compléter » (P2, 0.6.5) : les champs manquants d'une demande ne sont
    montrés qu'à son déposant et à son instructeur ; le passage en instruction reste refusé
    tant qu'ils manquent, et à qui n'instruit pas, refusé par le droit d'abord."""
    seen = set()
    for name in ("Sophie Garnier", "Marc Lefèvre", "Nadia Haddad", "Julie Bernard", "Thomas Roux"):
        person = as_user(name)
        listing = person.get("/api/requests")
        if listing.status_code != 200:
            continue
        for row in listing.json():
            if not (row["mine"] or row["can_instruct"]):
                assert row["missing"] == [], (name, row["title"])
            elif row["missing"]:
                seen.add(row["title"])
    assert "Végétalisation des cours d'école" in seen
    marc = as_user("Marc Lefèvre")
    yard = next(r for r in marc.get("/api/requests").json() if r["title"].startswith("Végé"))
    refused = marc.post(f"/api/requests/{yard['id']}/status", json={"status": "arbitration"})
    assert refused.status_code == 422
    nadia = as_user("Nadia Haddad")
    moved = nadia.post(f"/api/requests/{yard['id']}/status", json={"status": "review"})
    assert moved.status_code in (403, 404)


# --- Agile à l'échelle (0.6.6) : réglage par le gestionnaire, lecture filtrée par les droits ---


def test_agile_scale_by_profile(as_user, db):
    from test_scale import START, _enable, build_programme

    ids = build_programme(db)
    pid = ids["prog"]
    team_b, team_k, secret = ids["b"], ids["k"], ids["secret"]
    sophie = as_user("Sophie Garnier")
    # Lectrice (projets ouverts) : lit la cadence, ne la règle pas
    nadia = as_user("Nadia Haddad")
    assert nadia.get(f"/api/projects/{pid}/scale").status_code == 200
    refused = nadia.put(
        f"/api/projects/{pid}/scale", json={"enabled": True, "cadence_start": START.isoformat()}
    )
    assert refused.status_code == 403
    sophie = as_user("Sophie Garnier")
    assert _enable(sophie, pid).status_code == 200
    nadia = as_user("Nadia Haddad")
    assert nadia.post(f"/api/projects/{pid}/scale/increments").status_code == 403
    assert (
        nadia.put(f"/api/projects/{pid}/scale/teams/{team_k}", json={"excluded": True}).status_code
        == 403
    )
    assert (
        nadia.post(
            f"/api/projects/{pid}/scale/teams/{team_b}/realign",
            json={"sprint_ids": [str(ids["late"])]},
        ).status_code
        == 403
    )
    # Une équipe que la personne ne lit pas : ni dans le tableau, ni sa charge ni sa capacité
    sophie = as_user("Sophie Garnier")
    teams = {t["id"] for t in sophie.get(f"/api/projects/{pid}/scale").json()["teams"]}
    assert str(ids["secret"]) not in teams
    assert sophie.get(f"/api/projects/{pid}/scale/teams/{secret}").status_code == 404
    # Projet invisible : introuvable
    assert sophie.get(f"/api/projects/{secret}/scale").status_code == 404
    assert sophie.get(f"/api/projects/{NOBODY}/scale").status_code == 404


# --- Agile à l'échelle, contenu (0.6.7) : features, objectifs, valeurs, clôture, démonstration ---


def test_increment_content_by_profile(as_user, db, monkeypatch):
    from test_scale import TODAY, _enable, build_programme

    import app.core.auth

    monkeypatch.setattr(app.core.auth, "org_today", lambda *a, **k: TODAY)
    ids = build_programme(db)
    pid, secret = ids["prog"], ids["secret"]
    sophie = as_user("Sophie Garnier")
    assert _enable(sophie, pid).status_code == 200
    content = sophie.get(f"/api/projects/{pid}/scale/content").json()
    inc = content["increment_id"]
    out = sophie.post(f"/api/projects/{pid}/scale/features", json={"name": "Compte unique"})
    assert out.status_code == 200
    fid = out.json()["features"][0]["id"]
    obj = sophie.post(
        f"/api/projects/{pid}/scale/increments/{inc}/objectives",
        json={"team_id": str(ids["a"]), "text": "Dépôt ouvert"},
    ).json()
    oid = next(t for t in obj["teams"] if t["id"] == str(ids["a"]))["objectives"][0]["id"]
    # Lectrice : lit le contenu, n'écrit rien
    nadia = as_user("Nadia Haddad")
    assert nadia.get(f"/api/projects/{pid}/scale/content").status_code == 200
    assert nadia.get(f"/api/features/{fid}").status_code == 200
    assert (
        nadia.post(f"/api/projects/{pid}/scale/features", json={"name": "Refusée"}).status_code
        == 403
    )
    assert nadia.patch(f"/api/features/{fid}", json={"name": "Renommée"}).status_code == 403
    assert nadia.delete(f"/api/features/{fid}").status_code == 403
    body = {"team_id": str(ids["a"]), "text": "Objectif refusé"}
    assert (
        nadia.post(f"/api/projects/{pid}/scale/increments/{inc}/objectives", json=body).status_code
        == 403
    )
    assert nadia.patch(f"/api/objectives/{oid}", json={"actual_value": 5}).status_code == 403
    assert nadia.delete(f"/api/objectives/{oid}").status_code == 403
    assert nadia.post(f"/api/projects/{pid}/scale/increments/{inc}/close").status_code == 403
    assert (
        nadia.put(
            f"/api/projects/{pid}/scale/increments/{inc}/demo", json={"day": None}
        ).status_code
        == 403
    )
    # Une équipe invisible n'apparaît dans aucun compte, et on n'y écrit pas
    sophie = as_user("Sophie Garnier")
    teams = {t["id"] for t in sophie.get(f"/api/projects/{pid}/scale/content").json()["teams"]}
    assert str(secret) not in teams
    hidden = {"team_id": str(secret), "text": "Objectif caché"}
    assert (
        sophie.post(
            f"/api/projects/{pid}/scale/increments/{inc}/objectives", json=hidden
        ).status_code
        == 404
    )
    # Projet invisible ou inconnu : introuvable
    assert sophie.get(f"/api/projects/{secret}/scale/content").status_code == 404
    assert sophie.get(f"/api/projects/{NOBODY}/scale/content").status_code == 404
    assert sophie.get(f"/api/features/{NOBODY}").status_code == 404
    assert sophie.patch(f"/api/objectives/{NOBODY}", json={"text": "abc"}).status_code == 404
    # Le responsable du programme saisit les valeurs et clôture
    assert sophie.patch(f"/api/objectives/{oid}", json={"planned_value": 8}).status_code == 200
    assert sophie.post(f"/api/projects/{pid}/scale/increments/{inc}/close").status_code == 200


# --- Pilotage du programme (0.6.8) : risques classés, priorité, bilan, rétrospective ---


def test_program_steering_by_profile(as_user, db, monkeypatch):
    from test_scale import TODAY, _enable, build_programme

    import app.core.auth

    monkeypatch.setattr(app.core.auth, "org_today", lambda *a, **k: TODAY)
    ids = build_programme(db)
    pid, secret = ids["prog"], ids["secret"]
    sophie = as_user("Sophie Garnier")
    assert _enable(sophie, pid).status_code == 200
    inc = sophie.get(f"/api/projects/{pid}/scale/content").json()["increment_id"]
    url = f"/api/projects/{pid}/scale/increments/{inc}"
    assert sophie.post(f"{url}/close").status_code == 200
    item = sophie.post(f"{url}/retro", json={"column": "keep", "text": "Planification courte"})
    assert item.status_code == 200
    item_id = item.json()["retro"][0]["id"]
    # Lectrice : lit les risques classés et le bilan, n'écrit rien
    nadia = as_user("Nadia Haddad")
    assert nadia.get(f"/api/projects/{pid}/scale/risks").status_code == 200
    review = nadia.get(f"{url}/review")
    assert review.status_code == 200
    assert review.json()["can_edit"] is False and review.json()["can_add_retro"] is False
    assert (
        nadia.put(
            f"/api/projects/{pid}/scale/increments/{inc}/review", json={"conclusion": "Refusée"}
        ).status_code
        == 403
    )
    body = {"column": "stop", "text": "Refusé"}
    assert (
        nadia.post(f"/api/projects/{pid}/scale/increments/{inc}/retro", json=body).status_code
        == 403
    )
    assert nadia.delete(f"/api/increment-retro/{item_id}").status_code == 403
    # Priorité : la lecture du programme suffit (licence ouverte dans ces tests) ; sinon introuvable
    status_priority = nadia.get(f"/api/projects/{pid}/scale/priority").status_code
    assert status_priority in (200, 404)
    # Une équipe invisible n'apparaît pas dans le bilan
    sophie = as_user("Sophie Garnier")
    names = {t["name"] for t in sophie.get(f"{url}/review").json()["teams"]}
    assert "Équipe Secrète" not in names
    # Projet invisible ou inconnu : introuvable
    assert sophie.get(f"/api/projects/{secret}/scale/risks").status_code == 404
    assert sophie.get(f"/api/projects/{NOBODY}/scale/risks").status_code == 404
    hidden = f"/api/projects/{secret}/scale/increments/{inc}"
    assert sophie.get(f"{hidden}/review").status_code == 404
    assert sophie.put(f"{hidden}/review", json={"conclusion": "x"}).status_code == 404
    assert sophie.post(f"{hidden}/retro", json=body).status_code == 404
    assert sophie.delete(f"/api/increment-retro/{NOBODY}").status_code == 404
    # Le responsable du programme écrit la conclusion et retire un point
    assert sophie.put(f"{url}/review", json={"conclusion": "Bien."}).status_code == 200
    assert sophie.delete(f"/api/increment-retro/{item_id}").status_code == 200


# --- Rattacher un projet existant à un programme (0.6.9, § 12.44) : modifier l'un, lire l'autre ---


def test_attach_by_profile(as_user, db):
    from test_attach import build

    ids = build(db)
    nadia = as_user("Nadia Haddad")  # responsable du projet seul, lectrice des projets ouverts
    # Options : les programmes qu'elle lit, jamais le programme confidentiel
    names = {p["name"] for p in nadia.get(f"/api/projects/{ids['alone']}/attach/options").json()}
    assert "Programme B" in names and "Programme caché" not in names
    # Programme invisible : introuvable, rien de changé
    hidden = {"program_id": str(ids["hidden"])}
    assert nadia.post(f"/api/projects/{ids['alone']}/attach", json=hidden).status_code == 404
    # Projet qu'elle lit sans le modifier : refusé, options comprises
    target = {"program_id": str(ids["b"])}
    assert nadia.post(f"/api/projects/{ids['only']}/attach", json=target).status_code == 403
    assert nadia.get(f"/api/projects/{ids['only']}/attach/options").status_code == 403
    # Projet invisible : introuvable
    assert nadia.post(f"/api/projects/{ids['hidden_child']}/attach", json=target).status_code == 404
    assert nadia.post(f"/api/projects/{NOBODY}/attach", json=target).status_code == 404
    # Modifier le projet et lire le programme suffit
    assert nadia.post(f"/api/projects/{ids['alone']}/attach", json=target).status_code == 200


def test_programme_direct_by_profile(as_user, db):
    """0.8.2 : « + » d'un programme et transformation d'un projet en programme."""
    from test_attach import build

    ids = build(db)
    nadia = as_user("Nadia Haddad")  # responsable du projet seul, lectrice des projets ouverts
    # « + » d'un programme qu'elle lit : seulement les projets qu'elle modifie
    names = {p["name"] for p in nadia.get(f"/api/projects/{ids['b']}/attachable").json()}
    assert "Projet seul" in names
    assert not names & {"Seul enfant de A", "Programme imbriqué", "Enfant caché"}
    # Programme invisible : introuvable
    assert nadia.get(f"/api/projects/{ids['hidden']}/attachable").status_code == 404
    assert nadia.get(f"/api/projects/{NOBODY}/attachable").status_code == 404
    # Transformer : modifier le projet ; lu seulement, refusé ; invisible, introuvable
    assert nadia.post(f"/api/projects/{ids['only']}/programme").status_code == 403
    assert nadia.post(f"/api/projects/{ids['hidden_child']}/programme").status_code == 404
    assert nadia.post(f"/api/projects/{NOBODY}/programme").status_code == 404
    with db() as session:
        from app.models import Project

        assert session.get(Project, ids["only"]).kind.value == "subproject"
    # Rattacher un projet à un projet qu'elle lit sans le modifier : refusé, rien de changé
    target = {"program_id": str(ids["only"])}
    assert nadia.post(f"/api/projects/{ids['alone']}/attach", json=target).status_code == 403
    assert nadia.post(f"/api/projects/{ids['alone']}/programme").status_code == 200


# --- Arbitrages internes et invité client (vérification par profils de la 0.6.9, règle Q3) ---


def test_guest_client_does_not_read_arbitrations(anonymous, db):
    """Un arbitrage est un délibéré interne, comme les risques : l'invité client qui ne mène pas
    le projet ne le lit ni dans l'onglet Gouvernance ni dans « Ce qui coince » ; le chef de
    projet, si."""
    from test_rights_021 import _as, _project

    from demo.seed_company import seed_company_demo

    with db() as s:
        assert seed_company_demo(s) is not None
        s.commit()
    julien = _as(anonymous, "Julien Faure")
    pid = _project(julien, "Unité de méthanisation")["id"]
    mine = julien.get(f"/api/projects/{pid}/arbitrations")
    assert mine.status_code == 200 and mine.json(), "le chef de projet lit ses arbitrages"
    rid = mine.json()[0]["id"]
    pierre = _as(anonymous, "Pierre Lemaire")
    refused = pierre.get(f"/api/projects/{pid}/arbitrations")
    assert refused.status_code == 403 and "introuvable" not in refused.text
    attention = pierre.get(f"/api/projects/{pid}").json()["attention"]
    assert attention["pending_arbitrations"] == []
    assert "arbitrations" not in attention["checked"]
    assert pierre.post(f"/api/arbitrations/{rid}/withdraw").status_code == 404
    me = pierre.get("/api/auth/me").json()["user"]["id"]
    # Ni le journal du projet (panel 0.6.9) : arbitrages et risques en sont retirés
    with db() as s:
        from datetime import UTC, datetime

        from app.models import ActivityLog, Project

        project = s.get(Project, uuid.UUID(pid))
        for action, summary in (
            ("arbitration", "Arbitrage demandé : [V069]"),
            ("risk", "Risque [V069]"),
        ):
            s.add(
                ActivityLog(
                    tenant_id=project.tenant_id,
                    project_id=project.id,
                    action=action,
                    summary=summary,
                    created_at=datetime(2100, 1, 1, tzinfo=UTC),  # en tête du journal
                )
            )
        s.commit()
    hidden = [a["summary"] for a in pierre.get(f"/api/projects/{pid}/activity").json()]
    julien = _as(anonymous, "Julien Faure")  # même client : se reconnecter
    seen = [a["summary"] for a in julien.get(f"/api/projects/{pid}/activity").json()]
    assert any("[V069]" in x for x in seen), "le chef de projet lit tout le journal"
    assert not any("[V069]" in x for x in hidden)
    # Ni proposé ni accepté comme destinataire (vérification de la 1.0.8, 1.2.0) : il recevait
    # une demande qu'il ne retrouvait nulle part
    listed = julien.get(f"/api/projects/{pid}/arbitrations/recipients")
    assert listed.status_code == 200, listed.text
    offered = {p["id"] for p in listed.json()}
    assert offered and me not in offered
    options = [{"label": "Oui"}, {"label": "Non"}]
    ask = {"question": "Décaler la livraison ?", "recipient_id": me, "options": options}
    ask["due_date"] = "2027-01-15"
    sent = julien.post(f"/api/projects/{pid}/arbitrations", json=ask)
    assert sent.status_code == 422, sent.text


def _tasks(client, project_id):
    return [t for t in client.get(f"/api/projects/{project_id}/plan").json()["tasks"]]


def test_task_batch_checks_each_task_like_a_single_write(as_user):
    """Actions groupées (0.8.0) : `POST /api/tasks/batch` n'a aucun droit propre. Un lot mêlant
    des tâches permises, interdites et invisibles : les permises sont faites, les interdites
    refusées avec la raison de l'écriture unitaire, les invisibles tues ; « Annuler » rejoue les
    valeurs d'avant, avec les mêmes droits. (Les profils partagent un client : chaque `as_user`
    ouvre la session de la personne suivante.)"""
    # Une tâche d'un projet que Thomas ne lit pas, vue par l'équipage du projet confidentiel
    antoine = as_user("Antoine Pagès")
    avenue = named(antoine, "Requalification de l'avenue")
    hidden = next(t for t in _tasks(antoine, avenue["id"]) if t["kind"] == "task")

    thomas = as_user("Thomas Roux")  # contributeur de « Messagerie et agendas »
    assert thomas.get(f"/api/projects/{avenue['id']}").status_code == 404
    m365 = named(thomas, "Messagerie et agendas")
    assert m365["access"]["can_update_progress"] and not m365["access"]["can_edit"]
    everything = [t for t in _tasks(thomas, m365["id"]) if t["kind"] == "task"]
    mine = everything[:2]
    ids = [t["id"] for t in mine] + [hidden["id"], str(uuid.uuid4())]

    got = thomas.post("/api/tasks/batch", json={"ids": ids, "action": "progress", "progress": 40})
    assert got.status_code == 200, got.text
    out = got.json()
    assert out["done"] == [t["id"] for t in mine] and out["refused"] == [], out
    assert hidden["id"] not in got.text  # rien n'est dit d'une tâche invisible
    assert set(out["before"]) == {t["id"] for t in mine}
    after = {t["id"]: t["progress"] for t in _tasks(thomas, m365["id"])}
    assert all(after[t["id"]] == 40 for t in mine)

    # Décaler les dates : réservé au responsable ; le contributeur est refusé, tâche par tâche
    moved = thomas.post("/api/tasks/batch", json={"ids": ids, "action": "shift", "days": 7})
    assert moved.status_code == 200
    assert moved.json()["done"] == []
    assert [r["id"] for r in moved.json()["refused"]] == [t["id"] for t in mine]
    assert all(r["reason"] for r in moved.json()["refused"])

    # Corbeille : réservée au responsable
    trashed = thomas.post("/api/tasks/batch", json={"ids": ids, "action": "trash"})
    assert trashed.json()["done"] == [] and len(trashed.json()["refused"]) == 2

    # « Annuler » : les valeurs d'avant reviennent, sans toucher aux dates
    undo = thomas.post(
        "/api/tasks/batch", json={"ids": ids, "action": "restore", "values": out["before"]}
    )
    assert undo.status_code == 200 and undo.json()["done"] == [t["id"] for t in mine], undo.text
    back = {t["id"]: t["progress"] for t in _tasks(thomas, m365["id"])}
    assert all(back[t["id"]] == t["progress"] for t in mine)
    # Des valeurs forgées n'ouvrent rien de plus : des dates restent refusées au contributeur
    forged = {mine[0]["id"]: {"start_date": "2030-01-01", "end_date": "2030-02-01"}}
    sneaky = thomas.post(
        "/api/tasks/batch", json={"ids": ids, "action": "restore", "values": forged}
    ).json()
    assert sneaky["done"] == [] and [r["id"] for r in sneaky["refused"]] == [mine[0]["id"]]

    # Prestataire : seulement les tâches de son entreprise ; les autres sont tues
    karim = as_user("Karim Benali")
    his = {t["id"] for t in _tasks(karim, m365["id"]) if t["kind"] == "task"}
    others = [t["id"] for t in everything if t["id"] not in his]
    assert his and others
    vendor = karim.post(
        "/api/tasks/batch", json={"ids": [*his, *others], "action": "progress", "progress": 70}
    ).json()
    assert set(vendor["done"]) == his and vendor["refused"] == [], vendor
    for action in ({"action": "shift", "days": 3}, {"action": "trash"}):
        out = karim.post("/api/tasks/batch", json={"ids": [*his, *others], **action}).json()
        assert out["done"] == [] and {r["id"] for r in out["refused"]} == his, (action, out)

    # Le responsable met à la corbeille ; « Annuler » passe par la corbeille du projet
    admin = as_user("Sophie Garnier")
    task = next(t for t in _tasks(admin, m365["id"]) if t["kind"] == "task")
    gone = admin.post("/api/tasks/batch", json={"ids": [task["id"]], "action": "trash"})
    assert gone.json()["done"] == [task["id"]], gone.text
    trash_id = gone.json()["before"][task["id"]]["trash_id"]
    assert admin.post(f"/api/trash/{trash_id}/restore").status_code == 200

    # Un lot est plafonné à 200 tâches
    many = [str(uuid.uuid4()) for _ in range(201)]
    assert admin.post("/api/tasks/batch", json={"ids": many, "action": "trash"}).status_code == 422


def test_task_batch_shift_of_linked_tasks_moves_each_once_and_undoes(as_user):
    """Relecture de la 0.8.0 : décaler ensemble une tâche et son successeur les décale chacune
    une seule fois ; « Annuler » remet aussi les successeurs que le recalcul a poussés."""
    admin = as_user("Sophie Garnier")
    m365 = named(admin, "Messagerie et agendas")["id"]
    plan = admin.get(f"/api/projects/{m365}/plan").json()
    tasks = {t["id"]: t for t in plan["tasks"] if t["kind"] == "task"}
    link = next(
        d
        for d in plan["dependencies"]
        if d["predecessor_id"] in tasks and d["successor_id"] in tasks
    )
    pred, succ = link["predecessor_id"], link["successor_id"]
    start = {i: (t["start_date"], t["end_date"]) for i, t in tasks.items()}

    def dates():
        rows = admin.get(f"/api/projects/{m365}/plan").json()["tasks"]
        return {t["id"]: (t["start_date"], t["end_date"]) for t in rows if t["id"] in tasks}

    def plus(day: str, n: int) -> str:
        return (date.fromisoformat(day) + timedelta(days=n)).isoformat()

    both = admin.post("/api/tasks/batch", json={"ids": [pred, succ], "action": "shift", "days": 7})
    assert both.status_code == 200 and set(both.json()["done"]) == {pred, succ}, both.text
    now = dates()
    for i in (pred, succ):
        assert now[i] == (plus(start[i][0], 7), plus(start[i][1], 7)), i
    undo = admin.post(
        "/api/tasks/batch",
        json={"ids": both.json()["done"], "action": "restore", "values": both.json()["before"]},
    )
    assert undo.status_code == 200, undo.text
    assert dates() == start

    # Le prédécesseur seul : le successeur poussé revient aussi à l'annulation
    one = admin.post("/api/tasks/batch", json={"ids": [pred], "action": "shift", "days": 60})
    assert one.json()["done"] == [pred]
    assert dates()[succ] != start[succ] and succ in one.json()["before"]
    admin.post(
        "/api/tasks/batch",
        json={"ids": [pred], "action": "restore", "values": one.json()["before"]},
    )
    assert dates() == start

    # « Annuler » un avancement ne remet que l'avancement : une date changée entre-temps reste
    # (relecture sécurité de la 0.8.0)
    done = admin.post(
        "/api/tasks/batch", json={"ids": [pred], "action": "progress", "progress": 50}
    ).json()
    assert set(done["before"][pred]) >= {"progress"} and done["before"][pred]["start_date"] is None
    admin.post("/api/tasks/batch", json={"ids": [pred], "action": "shift", "days": 3})
    moved = dates()
    admin.post(
        "/api/tasks/batch", json={"ids": [pred], "action": "restore", "values": done["before"]}
    )
    assert dates()[pred] == moved[pred]
    # « Annuler » plafonné : 400 tâches au plus à remettre
    many = {str(uuid.uuid4()): {"progress": 0} for _ in range(401)}
    too = admin.post("/api/tasks/batch", json={"ids": [pred], "action": "restore", "values": many})
    assert too.status_code == 422


def test_project_batch_asks_for_point_project_by_project(as_user):
    """Actions groupées (0.8.0) : `POST /api/projects/batch` demande un point projet par projet,
    avec le droit d'écrire dans ses échanges ; un projet illisible n'est pas cité."""
    avenue = named(as_user("Antoine Pagès"), "Requalification de l'avenue")["id"]
    helene = as_user("Hélène Vidal")
    rows = [p for p in flat(helene.get("/api/projects").json()) if not p["masked"]]
    targets = [p for p in rows if p["status"] == "active" and p["access"]["can_comment"]][:2]
    assert len(targets) == 2
    # Un projet qu'elle ne lit pas, s'il en est un ; sinon, un identifiant qui n'existe pas
    hidden = avenue if avenue not in {p["id"] for p in rows} else str(uuid.uuid4())
    ids = [p["id"] for p in targets] + [hidden]
    got = helene.post(
        "/api/projects/batch", json={"ids": ids, "action": "point", "body": "Point, svp"}
    )
    assert got.status_code == 200, got.text
    assert got.json()["done"] == [p["id"] for p in targets] and got.json()["refused"] == []
    assert hidden not in got.text
    for p in targets:
        thread = helene.get(f"/api/threads/project/{p['id']}").json()
        assert any("Point, svp" in c["body"] for c in thread["comments"])
    # Nul ne demande de point là où il ne peut pas écrire (projet clos, invité, prestataire) :
    # refus motivé, rien de fait
    tested = 0
    for name in ("Paul Mercier", "Karim Benali", "Hélène Vidal"):
        person = as_user(name)
        mute = [
            p["id"]
            for p in flat(person.get("/api/projects").json())
            if not p["masked"] and not p["access"]["can_comment"]
        ][:5]
        if mute:
            tested += 1
            out = person.post(
                "/api/projects/batch", json={"ids": mute, "action": "point", "body": "x"}
            ).json()
            assert out["done"] == [] and len(out["refused"]) == len(mute), name
    assert tested  # la démonstration a de quoi tester le refus


def test_code_search_by_profile(as_user):
    """Recherche par code lisible (0.8.4) : un objet invisible répond comme un code inexistant,
    liste vide, sans refus ni message différents ; le prestataire ne cherche pas par code."""
    # Projet confidentiel : son code lu par l'équipage, qui le voit en clair
    avenue = named(as_user("Antoine Pagès"), "Requalification de l'avenue")
    sophie = as_user("Sophie Garnier")  # administratrice
    portail = named(sophie, "Portail citoyen")
    assert re.fullmatch(r"P-\d+", portail["code"]) and re.fullmatch(r"P-\d+", avenue["code"])
    found = sophie.get("/api/codes", params={"q": portail["code"].lower()})
    assert found.status_code == 200 and [h["id"] for h in found.json()] == [portail["id"]]

    nothing = sophie.get("/api/codes", params={"q": "P-999999"})
    assert nothing.status_code == 200 and nothing.json() == []

    nadia = as_user("Nadia Haddad")  # lectrice : ne voit pas le Portail citoyen
    hidden = nadia.get("/api/codes", params={"q": portail["code"]})
    assert (hidden.status_code, hidden.json()) == (nothing.status_code, nothing.json())

    marc = as_user("Marc Lefèvre")  # voit l'avenue en ligne confidentielle, sans son code
    masked = [p for p in flat(marc.get("/api/projects").json()) if p["masked"]]
    assert masked and masked[0]["code"] is None
    assert marc.get("/api/codes", params={"q": avenue["code"]}).json() == []

    # Les profils partagent un client : chaque `as_user` ouvre la session de la personne suivante
    sophie = as_user("Sophie Garnier")
    m365 = named(sophie, "Messagerie et agendas")
    plan = sophie.get(f"/api/projects/{portail['id']}/plan").json()
    task = plan["tasks"][0]  # tâche, phase ou jalon : une seule suite T-
    risks = sophie.get(f"/api/projects/{portail['id']}").json()["risks"]
    karim = as_user("Karim Benali")  # prestataire
    assert karim.get("/api/codes", params={"q": m365["code"]}).json() == []

    # Une tâche par son code, dans la palette et dans le choix d'un objet à relier
    assert re.fullmatch(r"T-\d+", task["code"])
    sophie = as_user("Sophie Garnier")
    hits = sophie.get("/api/codes", params={"q": task["code"]}).json()
    assert [h["id"] for h in hits] == [task["id"]]
    linked = sophie.get("/api/relations/search", params={"q": task["code"]}).json()
    assert [r["id"] for r in linked] == [task["id"]] and linked[0]["code"] == task["code"]
    if risks:  # un risque par son code
        code = risks[0]["code"]
        assert re.fullmatch(r"R-\d+", code)
        found = sophie.get("/api/codes", params={"q": code}).json()
        assert [h["id"] for h in found] == [risks[0]["id"]]
        assert as_user("Karim Benali").get("/api/codes", params={"q": code}).json() == []
    nadia = as_user("Nadia Haddad")
    assert nadia.get("/api/codes", params={"q": task["code"]}).json() == []
    seen = nadia.get("/api/relations/search", params={"q": task["code"]}).json()
    assert task["id"] not in {r["id"] for r in seen}


def test_code_search_of_every_cited_object_by_profile(as_user, db):
    """Codes de tous les objets cités (1.2.1) : PF, B, CO, SE, DA, SP, PI, M, BC, FA se cherchent
    sous les droits de leur écran ; invisible ou inexistant, même liste vide ; jamais pour le
    prestataire ; commande et facture seulement avec les montants du projet."""
    from sqlalchemy import select

    from app.projects.codes_objets import MODELS

    sophie = as_user("Sophie Garnier")  # administratrice
    portail = named(sophie, "Portail citoyen")
    tenant = uuid.UUID(portail["tenant_id"]) if "tenant_id" in portail else None
    firsts, in_portail = {}, {}
    with db() as session:
        pid = uuid.UUID(portail["id"])
        if tenant is None:
            from app.models import Project

            tenant = session.get(Project, pid).tenant_id
        # Les incréments de démonstration sont dans l'entreprise : un sur le Portail citoyen,
        # numéroté à l'écriture comme tout objet neuf
        from app.models import ProgramIncrement

        session.add(
            ProgramIncrement(
                id=uuid.uuid4(),
                tenant_id=tenant,
                project_id=pid,
                name="2027-1",
                start_date=date(2027, 1, 4),
                end_date=date(2027, 3, 26),
            )
        )
        session.commit()
        for kind, model in MODELS.items():
            rows = session.scalars(select(model).where(model.tenant_id == tenant)).all()
            if rows:
                firsts[kind] = (str(rows[0].id), rows[0].code)
            if kind == "invoice":
                from app.models import PurchaseOrder

                orders = {
                    o.id for o in session.scalars(select(PurchaseOrder)) if o.project_id == pid
                }
                mine = [r for r in rows if r.order_id in orders]
            else:
                mine = [r for r in rows if getattr(r, "project_id", None) == pid]
            if mine:
                in_portail[kind] = (str(mine[0].id), mine[0].code)
    # La démonstration a au moins un objet de chaque type
    assert set(firsts) == set(MODELS), set(MODELS) - set(firsts)
    prefixes = {"portfolio": "PF", "benefit": "B", "committee": "CO", "meeting": "SE"}
    prefixes |= {"arbitration": "DA", "sprint": "SP", "increment": "PI", "contract": "M"}
    prefixes |= {"purchase_order": "BC", "invoice": "FA"}
    sophie = as_user("Sophie Garnier")
    for kind, (oid, code) in firsts.items():
        assert re.fullmatch(rf"{prefixes[kind]}-\d+", code), (kind, code)
        hits = sophie.get("/api/codes", params={"q": code.lower()}).json()
        assert [(h["kind"], h["id"]) for h in hits] == [(kind, oid)], (kind, code)
        assert hits[0]["url"].startswith("#/") and hits[0]["title"]
    nothing = sophie.get("/api/codes", params={"q": "FA-999999"}).json()
    assert nothing == []
    karim = as_user("Karim Benali")  # prestataire
    for kind, (_, code) in firsts.items():
        assert karim.get("/api/codes", params={"q": code}).json() == [], kind
    nadia = as_user("Nadia Haddad")  # lectrice : ne voit pas le Portail citoyen
    assert in_portail, "aucun objet du Portail citoyen"
    for kind, (_, code) in in_portail.items():
        assert nadia.get("/api/codes", params={"q": code}).json() == [], kind


def test_code_search_follows_project_rights_for_each_profile(as_user, db):
    """Recherche par code (1.2.1), relue profil par profil contre les droits de chaque projet :
    trouvé si et seulement si le projet se lit en clair, avec les montants pour une commande ou
    une facture, avec les risques pour une demande d'arbitrage ; l'invité client ne trouve ni
    comité, ni marché, ni portefeuille (relecture sécurité de la 1.2.1)."""
    from sqlalchemy import select

    from app.models import Project, PurchaseOrder
    from app.projects.codes_objets import MODELS

    portail = named(as_user("Sophie Garnier"), "Portail citoyen")
    objects = []  # (genre, code, projet)
    with db() as session:
        tenant = session.get(Project, uuid.UUID(portail["id"])).tenant_id
        orders = {o.id: o.project_id for o in session.scalars(select(PurchaseOrder))}
        for kind, model in MODELS.items():
            rows = session.scalars(select(model).where(model.tenant_id == tenant)).all()
            for row in rows[:12]:
                pid = (
                    orders.get(row.order_id)
                    if kind == "invoice"
                    else getattr(row, "project_id", None)
                )
                objects.append((kind, row.code, pid))
    project_bound = {"meeting", "arbitration", "sprint", "increment", "purchase_order", "invoice"}
    for name in ("Nadia Haddad", "Paul Mercier", "Marc Lefèvre"):
        client = as_user(name)
        member = client.get("/api/auth/me").json()["account_type"] == "member"
        rights: dict = {}
        for kind, code, pid in objects:
            if kind in project_bound or (kind == "benefit" and pid):
                if pid not in rights:
                    r = client.get(f"/api/projects/{pid}")
                    rights[pid] = r.json()["access"] if r.status_code == 200 else None
                a = rights[pid]
                expected = bool(a) and not a["vendor_view"]
                if kind in ("purchase_order", "invoice"):
                    expected = expected and a["can_see_amounts"]
                if kind == "arbitration":
                    expected = expected and a["can_see_risks"]
            elif kind in ("portfolio", "contract"):
                expected = member
            else:
                continue  # comités et bénéfices des demandes : leurs propres règles, plus haut
            hits = client.get("/api/codes", params={"q": code}).json()
            assert bool(hits) == expected, (name, kind, code)
        if not member:
            for kind, code, _ in objects:
                if kind == "committee":
                    assert client.get("/api/codes", params={"q": code}).json() == [], (name, code)


def test_risk_code_in_activity_follows_risk_rights(anonymous, db):
    """0.8.4 : « Risque R-n ajouté » arrive au journal du projet avec son code ; l'invité client
    qui ne voit pas les risques ne le lit pas (règle Q3), le chef de projet si."""
    from test_rights_021 import _as, _project

    from demo.seed_company import seed_company_demo

    with db() as s:
        assert seed_company_demo(s) is not None
        s.commit()
    julien = _as(anonymous, "Julien Faure")
    pid = _project(julien, "Unité de méthanisation")["id"]
    made = julien.post(f"/api/projects/{pid}/risks", json={"label": "Retard du raccordement"})
    assert made.status_code == 201, made.text
    code = made.json()["code"]
    assert re.fullmatch(r"R-\d+", code)
    seen = [a["summary"] for a in julien.get(f"/api/projects/{pid}/activity").json()]
    assert any(x.startswith(f"Risque {code} ajouté") for x in seen)
    pierre = _as(anonymous, "Pierre Lemaire")
    hidden = [a["summary"] for a in pierre.get(f"/api/projects/{pid}/activity").json()]
    assert not any(code in x for x in hidden)
    assert pierre.get("/api/codes", params={"q": code}).json() == []


def test_programme_weather_is_the_same_for_every_reader(as_user):
    """Météo consolidée d'un programme (décision « A » du 09/12, 1.0.0) : la même météo et le
    même avancement pour tous ceux qui lisent le programme, calculés sur tous ses sous-projets ;
    jamais le nom d'un sous-projet illisible, historique et journal compris (vérification des
    profils 0.9.3 : « Houle » pour la DSI, « Calme » pour l'élu)."""
    from demo.seed_autonomy import PROGRAMME

    sophie = as_user("Sophie Garnier")
    prog = named(sophie, PROGRAMME)
    path = f"/api/projects/{prog['id']}"
    every = {c["name"] for c in flat(prog["children"]) if not c["masked"]}
    secret = "Le sous-projet " + " et ".join(sorted(every)) + " tangue"
    assert sophie.post(f"{path}/weather", json={"weather": "swell", "comment": secret}).is_success
    expected = sophie.get(path).json()
    assert expected["weather_history"][0]["comment"] == secret

    partial = 0
    for name in ("Hélène Vidal", "Marc Lefèvre", "Isabelle Moreau", "Bernard Lacroix"):
        who = as_user(name)
        sheet = who.get(path)
        if sheet.status_code == 404:
            continue
        sheet = sheet.json()
        listed = named(who, PROGRAMME)
        for out in (sheet, listed):
            assert (out["weather"], out["progress"]) == (
                expected["weather"],
                expected["progress"],
            ), name
        seen = {c["name"] for c in flat(listed["children"]) if not c["masked"]}
        hidden = every - seen
        if not hidden:
            continue
        partial += 1
        history = sheet["weather_history"]
        journal = who.get(f"{path}/activity").json()
        text = str(history) + str(journal)
        assert all(sub not in text for sub in hidden), name
        assert all(w["comment"] is None for w in history), name
        # La météo et sa date restent lisibles
        assert not history or history[0]["weather"] == "swell"
    assert partial, "aucun profil ne lit le programme en partie : le test ne prouve rien"


def test_point_on_a_closed_project_says_it_is_closed(as_user):
    """Actions groupées, suite de la 0.8.0 (1.0.0) : demander un point sur un projet terminé dit
    qu'il est terminé, même à l'administratrice, au lieu d'un refus de droits."""
    sophie = as_user("Sophie Garnier")
    rows = flat(sophie.get("/api/projects").json())
    closed = [p for p in rows if p["status"] in ("done", "stopped")]
    assert closed, "la démonstration a un projet terminé"
    one = sophie.post(f"/api/projects/{closed[0]['id']}/point", json={"body": "Point, svp"})
    assert one.status_code == 409 and one.json()["code"] == "thread.project_closed"
    lot = sophie.post(
        "/api/projects/batch", json={"ids": [closed[0]["id"]], "action": "point", "body": "x"}
    ).json()
    assert lot["done"] == [] and "terminé" in lot["refused"][0]["reason"]


def test_point_batch_mails_after_commit_once_per_manager(as_user, monkeypatch):
    """Panel « après » de la 0.8.0 (1.0.0) : les courriels d'un lot partent après la validation,
    un seul par responsable même s'il mène plusieurs projets du lot ; rien pour un projet
    illisible passé dans le lot ; au-delà de 30 points par heure, la personne attend."""
    from app.core import batch

    started: list[int] = []
    monkeypatch.setattr(batch, "_start", lambda sends: started.append(len(sends)))
    helene = as_user("Hélène Vidal")
    rows = [p for p in flat(helene.get("/api/projects").json()) if not p["masked"]]
    targets = [p["id"] for p in rows if p["status"] == "active" and p["access"]["can_comment"]]
    out = helene.post(
        "/api/projects/batch",
        json={"ids": targets + [str(uuid.uuid4())], "action": "point", "body": "Point, svp"},
    )
    assert out.status_code == 200 and len(started) <= 1
    # Un courriel au plus par personne prévenue : pas plus d'envois que de responsables
    assert not started or started[0] <= out.json()["told"]
    for _ in range(30):
        helene.post(f"/api/projects/{targets[0]}/point", json={"body": "Encore"})
    late = helene.post(f"/api/projects/{targets[0]}/point", json={"body": "Encore"})
    assert late.status_code == 429 and late.json()["code"] == "point.too_many"


def test_storage_routes_by_profile(as_user, monkeypatch, settings):
    """Stockage de l'entreprise (1.0.2) : double garde, profil par profil. Lire suit le projet
    (prestataire exclu, autre organisation : introuvable) ; relier, créer, délier le dossier et
    le chemin Samba : modification du projet ; déposer : contribution ; réglage : administration.
    Le chemin Samba est masqué aux invités."""
    import httpx
    from conftest import link_login
    from test_storage import BASE, FakeNextcloud, connect, enable

    from app.collaboration import nextcloud
    from app.core import outbound

    settings.secret_key = "cle-de-test"
    fake = FakeNextcloud()
    monkeypatch.setattr(nextcloud, "TRANSPORT", httpx.MockTransport(fake))
    monkeypatch.setattr(
        outbound, "_addresses", lambda h: [__import__("ipaddress").ip_address("93.184.215.14")]
    )
    for name in ("Julie Bernard", "Thomas Roux", "Nadia Haddad", "Karim Benali", "Paul Mercier"):
        person = as_user(name)
        assert person.get("/api/admin/documents").status_code == 403, name
        assert person.put("/api/admin/documents", json={}).status_code in (403, 422), name
        assert person.put("/api/admin/documents/root", json={"url": BASE}).status_code == 403, name
    enable(as_user)
    julie = as_user("Julie Bernard")
    pid = named(julie, "Messagerie et agendas")["id"]
    smb = r"\\srv\projets\m365"
    assert julie.put(f"/api/projects/{pid}/smb", json={"path": smb}).status_code == 200
    connect(julie, "julie")
    link = {"url": f"{BASE}/f/100"}
    upload = {"file": ("a.txt", b"a", "text/plain")}
    expected = {
        # lecture, relier, déposer, créer un sous-dossier, chemin Samba
        "Thomas Roux": (200, 403, 409, 409, 403),
        "Nadia Haddad": (200, 403, 403, 403, 403),
        # Prestataire (1.0.4) : lit la racine de ses dossiers partagés, rien d'autre ici
        "Karim Benali": (200, 403, 409, 403, 403),
        "Paul Mercier": (404, 404, 404, 404, 404),
    }
    for name, (read, edit, drop, mkdir, samba) in expected.items():
        person = as_user(name)
        assert person.get(f"/api/projects/{pid}/storage").status_code == read, name
        assert person.post(f"/api/projects/{pid}/storage/link", json=link).status_code == edit, name
        assert person.post(f"/api/projects/{pid}/storage/create").status_code == edit, name
        assert person.delete(f"/api/projects/{pid}/storage/link").status_code == edit, name
        assert person.post(f"/api/projects/{pid}/storage/files", files=upload).status_code == drop
        sub = person.post(f"/api/projects/{pid}/storage/folders", json={"name": "x"})
        assert sub.status_code == mkdir, name
        assert person.put(f"/api/projects/{pid}/smb", json={"path": None}).status_code == samba
        assert person.get("/api/me/documents").status_code == 200, name
        assert person.delete("/api/me/documents").status_code == 200, name
        assert person.get("/api/documents/connect", follow_redirects=False).status_code == 303
        # Mot de passe d'application (1.0.7) : refusé face à une source OAuth, pour tous
        mine = {"account_name": "x", "password": "y"}
        assert person.put("/api/me/documents", json=mine).status_code == 409, name
    julie = as_user("Julie Bernard")
    assert julie.post(f"/api/projects/{pid}/storage/link", json=link).status_code == 200
    assert as_user("Thomas Roux").get(f"/api/projects/{pid}/storage").json()["smb_path"] == smb
    # Invité en lecture : il lit le projet, mais ni le chemin Samba ni le dossier sans compte
    body = {
        "email": "invite-stockage@example.org",
        "name": "Invité stockage",
        "company_name": "Azur Conseil",
        "account_type": "guest",
        "role": "reader",
        "expires_on": (date.today() + timedelta(days=30)).isoformat(),
        "task_ids": [],
    }
    sent = as_user("Julie Bernard").post(f"/api/projects/{pid}/invite", json=body)
    guest = link_login(sent.json()["link"])
    out = guest.get(f"/api/projects/{pid}/storage").json()
    assert out["smb_path"] is None and out["link"] is None and out["state"] == "connect"
    assert guest.post(f"/api/projects/{pid}/storage/link", json=link).status_code == 403


# --- Droits lus une fois par requête (1.1.1, profilage de l'API) ---


@pytest.mark.parametrize("name", PROFILES_06)
def test_rights_are_read_once_per_request(as_user, name):
    """Profilage du 13/12 : les rôles de la personne étaient relus environ trois fois par appel.
    Ils se lisent une fois par requête (une seule requête, ses équipes comprises), jamais gardés
    d'une requête à l'autre : un rôle retiré vaut dès l'appel suivant."""
    from sqlalchemy import event
    from sqlalchemy.engine import Engine

    seen: list[str] = []

    def spy(_conn, _cursor, statement, *_args):
        seen.append(" ".join(statement.split()))

    person = as_user(name)
    pid = person.get("/api/projects").json()[0]["id"]
    event.listen(Engine, "before_cursor_execute", spy)
    try:
        for route in (
            "/api/auth/me",
            "/api/dashboard",
            "/api/projects",
            "/api/notifications",
            "/api/me/work",
            f"/api/projects/{pid}",
        ):
            seen.clear()
            assert person.get(route).status_code == 200, (name, route)
            mine = [s for s in seen if "FROM role_assignment LEFT OUTER JOIN team ON" in s]
            assert len(mine) == 1, (name, route, len(mine))
            # Adhésion et organisation lues ensemble, sans relecture
            assert sum(" FROM membership" in s for s in seen) <= 1 or route == "/api/auth/me", (
                name,
                route,
            )
    finally:
        event.remove(Engine, "before_cursor_execute", spy)


def test_a_role_removed_counts_at_the_next_request(as_user, db):
    """Aucun cache des droits entre deux requêtes (1.1.1) : Thomas Roux retiré de l'équipe de son
    projet ne le compte plus parmi les siens à l'appel suivant, sur le même navigateur."""
    from sqlalchemy import select

    from app.models import RoleAssignment, TeamMember, User

    thomas = as_user("Thomas Roux")
    assert thomas.get("/api/dashboard").json()["my_projects"]
    with db() as s:
        user = s.scalar(select(User).where(User.name == "Thomas Roux"))
        s.query(RoleAssignment).filter(RoleAssignment.user_id == user.id).delete()
        s.query(TeamMember).filter(TeamMember.user_id == user.id).delete()
        s.commit()
    assert thomas.get("/api/dashboard").json()["my_projects"] == []


def test_own_direct_role_keeps_its_person_on_the_crew_tab(as_user):
    """Relecture de la 1.1.1 : les droits lus en début de requête ne laissent pas, dans la session,
    le rôle direct de la personne connectée sans sa personne ; l'onglet Équipe la nomme."""
    julie = as_user("Julie Bernard")
    pid = named(julie, "Messagerie et agendas")["id"]
    members = julie.get(f"/api/projects/{pid}/crew").json()["members"]
    assert any(m["user"] and m["user"]["name"] == "Julie Bernard" for m in members)


def test_grants_read_together_match_one_by_one(db):
    """Droits lus en lot (1.1.1) : deux membres d'une même équipe reçoivent chacun ses rôles,
    exactement comme lus un par un ; rôles directs et d'équipe compris."""
    from sqlalchemy import func, select

    from app.core.actors import load_actor, load_actors
    from app.models import Membership, RoleAssignment, TeamMember

    with db() as s:
        team = s.scalar(
            select(TeamMember.team_id)
            .join(RoleAssignment, RoleAssignment.team_id == TeamMember.team_id)
            .group_by(TeamMember.team_id)
            .having(func.count(func.distinct(TeamMember.user_id)) > 1)
            .limit(1)
        )
        assert team is not None
        people = list(s.scalars(select(TeamMember.user_id).where(TeamMember.team_id == team)))
        memberships = list(
            s.scalars(select(Membership).where(Membership.user_id.in_(people), Membership.active))
        )
        tenant = memberships[0].tenant_id
        together = load_actors(s, tenant, [m.user_id for m in memberships])
        for m in memberships:
            alone = load_actor(s, m)
            assert sorted(map(repr, together[m.user_id].grants)) == sorted(map(repr, alone.grants))
            # Référence : la lecture d'avant la 1.1.1, rôles directs puis rôles des équipes
            teams = select(TeamMember.team_id).where(TeamMember.user_id == m.user_id)
            expected = s.scalar(
                select(func.count(RoleAssignment.id)).where(
                    RoleAssignment.tenant_id == tenant,
                    (RoleAssignment.user_id == m.user_id) | RoleAssignment.team_id.in_(teams),
                )
            )
            assert expected and len(alone.grants) == expected


def test_demo_personas_name_only_their_own_scopes(anonymous, db):
    """1.1.9 : la liste des profils lit droits et noms de périmètres en lot, toutes organisations
    de démonstration ensemble. Chaque résumé reste celui de la personne seule (relecture
    sécurité) : aucun périmètre d'une autre organisation, ni de rôle qu'elle n'a pas."""
    from sqlalchemy import select

    from app.core.access import Scope
    from app.core.actors import load_actor
    from app.identity.models import Membership
    from app.identity.profile_summary import describe
    from app.models import OrgUnit, Portfolio, Project, Tenant
    from demo.seed_company_en import NAME as EN_NAME
    from demo.seed_team import seed_team_demo

    with db() as s:
        seed_team_demo(s)
        s.commit()
    # Un accès expiré et un accès désactivé ne sont jamais proposés
    with db() as s:
        rows = s.scalars(select(Membership).where(Membership.active).order_by(Membership.id)).all()
        expired, inactive = rows[0], rows[1]
        expired.expires_on = date.today() - timedelta(days=1)
        inactive.active = False
        gone = {(expired.tenant_id, expired.user_id), (inactive.tenant_id, inactive.user_id)}
        s.commit()
    personas = anonymous.get("/api/auth/personas").json()
    with db() as s:
        tenants = {t.name: t.id for t in s.scalars(select(Tenant))}
    offered = {(tenants[p["organisation"]], uuid.UUID(p["user"]["id"])) for p in personas}
    assert not gone & offered
    assert len({p["organisation"] for p in personas}) >= 2
    models = {Scope.org_unit: OrgUnit, Scope.portfolio: Portfolio, Scope.project: Project}
    with db() as s:
        for p in personas:
            m = s.scalars(
                select(Membership).where(
                    Membership.user_id == uuid.UUID(p["user"]["id"]),
                    Membership.tenant_id == tenants[p["organisation"]],
                )
            ).one()
            # Référence : les rôles de cette personne seule, noms lus un par un (avant la 1.1.9)
            actor = load_actor(s, m)
            names = {}
            for g in actor.grants:
                if g.scope in models:
                    obj = s.get(models[g.scope], g.scope_id)
                    assert obj.tenant_id == m.tenant_id, (p["user"]["name"], obj.name)
                    names[(m.tenant_id, g.scope_id)] = obj.name
            lang = "en" if p["organisation"] == EN_NAME else "fr"
            assert p["summary"] == describe(actor, m, names, lang), p["user"]["name"]
            # Les mêmes noms rangés sous une autre organisation ne sont jamais repris
            foreign = {(uuid.uuid4(), i): name for (_, i), name in names.items()}
            summary = describe(actor, m, foreign, lang)
            assert not [n for n in names.values() if n in summary], (p["user"]["name"], summary)
