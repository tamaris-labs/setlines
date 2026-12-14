"""Connexion de gestion (rc.22, lot CD de #177) : jeton d'instance, portées, accords, journal.

Profils : agent (jeton), anonyme, administratrice, membre non administrateur ; une portée
absente répond 404, un jeton invalide 401.
"""

import uuid
from datetime import timedelta

import pytest
from sqlalchemy import select, update

from app.core.auth import now
from app.identity.management import alerts_of
from app.models import ManagementEvent, Tenant

ADMIN_ONLY = "Karim Benali"  # membre sans l'administration (voir le jeu de démonstration)
ROUTES = [
    "/api/management/status",
    "/api/management/errors",
    "/api/management/alerts",
    "/api/management/activity",
    "/api/management/feedback",
]


@pytest.fixture()
def own_install(db, settings):
    """Une installation propre à une organisation (kit, client) : rien de la plateforme."""
    with db() as s:
        s.execute(update(Tenant).values(is_demo=False))
        s.commit()


def agent(anonymous, token):
    anonymous.headers["Authorization"] = f"Management {token}"
    return anonymous


def test_no_token_no_connection(anonymous, own_install):
    for path in ["/api/management/connection", *ROUTES]:
        assert anonymous.get(path).status_code == 401
    anonymous.headers["Authorization"] = "Management " + "x" * 43
    assert anonymous.get("/api/management/connection").status_code == 401
    anonymous.headers["Authorization"] = "Bearer " + "x" * 43
    assert anonymous.get("/api/management/connection").status_code == 401


def test_admin_creates_a_token_shown_once_and_nothing_is_granted(client, own_install):
    view = client.get("/api/admin/hosting").json()
    assert not view["token"]["active"]
    assert {g["scope"]: g["state"] for g in view["scopes"]} == dict.fromkeys(
        ["observer", "alerter", "assister", "operer"], "none"
    )
    made = client.post("/api/admin/hosting/token").json()
    assert len(made["token"]) >= 40 and made["hosting"]["token"]["active"]
    assert made["token"] not in client.get("/api/admin/hosting").text
    token = made["token"]
    cookies = dict(client.cookies)
    client.cookies.clear()
    a = agent(client, token)
    assert a.get("/api/management/connection").json() == {
        "scopes": [],
        "requested": [],
        "managed_by": "organisation",
    }
    # Sans portée accordée : introuvable, et le refus entre au journal (une fois par heure)
    for path in ROUTES:
        assert a.get(path).status_code == 404
        assert a.get(path).status_code == 404
    assert a.post("/api/management/actions", json={"name": "sauvegarde"}).status_code == 404
    a.headers.pop("Authorization")
    client.cookies.update(cookies)
    kinds = [e["kind"] for e in client.get("/api/admin/hosting").json()["journal"]]
    assert kinds.count("denied") == 4 and kinds[-1] == "token"


def test_request_grant_use_and_revoke(client, own_install):
    token = client.post("/api/admin/hosting/token").json()["token"]
    cookies = dict(client.cookies)
    client.cookies.clear()
    a = agent(client, token)
    asked = a.post("/api/management/requests", json={"scope": "observer", "note": "Supervision"})
    assert asked.json()["requested"] == ["observer"]
    assert a.get("/api/management/status").status_code == 404
    a.headers.pop("Authorization")
    client.cookies.update(cookies)

    row = next(
        g for g in client.get("/api/admin/hosting").json()["scopes"] if g["scope"] == "observer"
    )
    assert row["state"] == "requested" and row["note"] == "Supervision"
    assert (
        client.post("/api/admin/hosting/scopes/observer", json={"decision": "grant"}).status_code
        == 200
    )
    # L'administrateur accorde aussi sans demande
    client.post("/api/admin/hosting/scopes/operer", json={"decision": "grant"})

    client.cookies.clear()
    a = agent(client, token)
    assert a.get("/api/management/connection").json()["scopes"] == ["observer", "operer"]
    status = a.get("/api/management/status").json()
    assert status["organisations"] >= 1 and status["database"] == "ok" and status["version"]
    # Réglages en place (0.1.1) : ni hôte SMTP, ni clé, ni fournisseur détaillé au-delà du nom
    assert status["mail"] in ("smtp", "journal") and status["production"] is False
    assert set(status) >= {"production", "mail", "assistant"}
    # Aucun nom, aucun contenu : des nombres et des versions
    assert "Sophie" not in a.get("/api/management/status").text
    assert a.get("/api/management/alerts").status_code == 404
    assert a.post("/api/management/actions", json={"name": "sauvegarde"}).status_code == 204
    assert a.post("/api/management/actions", json={"name": "rm -rf"}).status_code == 422
    a.headers.pop("Authorization")
    client.cookies.update(cookies)

    assert (
        client.post("/api/admin/hosting/scopes/observer", json={"decision": "revoke"}).status_code
        == 200
    )
    assert (
        client.post("/api/admin/hosting/scopes/observer", json={"decision": "revoke"}).status_code
        == 409
    )
    view = client.get("/api/admin/hosting").json()
    kinds = [e["kind"] for e in view["journal"]]
    assert {"request", "grant", "action", "revoke"} <= set(kinds)
    decided = next(g for g in view["scopes"] if g["scope"] == "operer")
    assert decided["decided_by"] == "Sophie Garnier"

    client.cookies.clear()
    a = agent(client, token)
    assert a.get("/api/management/status").status_code == 404
    a.headers.pop("Authorization")
    client.cookies.update(cookies)


def test_refuse_then_new_token_replaces_the_old(client, own_install):
    first = client.post("/api/admin/hosting/token").json()["token"]
    cookies = dict(client.cookies)
    client.cookies.clear()
    agent(client, first).post("/api/management/requests", json={"scope": "assister"})
    client.headers.pop("Authorization")
    client.cookies.update(cookies)
    assert (
        client.post("/api/admin/hosting/scopes/assister", json={"decision": "refuse"}).status_code
        == 200
    )
    assert (
        client.post("/api/admin/hosting/scopes/assister", json={"decision": "refuse"}).status_code
        == 409
    )
    second = client.post("/api/admin/hosting/token").json()["token"]
    client.cookies.clear()
    assert agent(client, first).get("/api/management/connection").status_code == 401
    assert agent(client, second).get("/api/management/connection").status_code == 200
    client.headers.pop("Authorization")
    client.cookies.update(cookies)
    client.post("/api/admin/hosting/token/revoke")
    client.cookies.clear()
    assert agent(client, second).get("/api/management/connection").status_code == 401


def test_assister_reads_aggregates_and_sets_the_notice(client, own_install):
    token = client.post("/api/admin/hosting/token").json()["token"]
    client.post("/api/admin/hosting/scopes/assister", json={"decision": "grant"})
    client.cookies.clear()
    a = agent(client, token)
    activity = a.get("/api/management/activity").json()
    assert activity["people"] >= 1 and activity["projects"] >= 1
    start = now()
    posted = a.post(
        "/api/management/notice",
        json={
            "message": "Mise à jour ce soir",
            "starts_at": start.isoformat(),
            "ends_at": (start + timedelta(hours=1)).isoformat(),
        },
    )
    assert posted.status_code == 201
    notice = posted.json()[0]
    a.headers.pop("Authorization")
    assert a.get("/api/maintenance").json()[0]["message"] == "Mise à jour ce soir"
    a = agent(client, token)
    assert a.delete(f"/api/management/notice/{notice['id']}").json() == []
    too_long = a.post(
        "/api/management/notice",
        json={
            "message": "Trop long",
            "starts_at": start.isoformat(),
            "ends_at": (start + timedelta(days=20)).isoformat(),
        },
    )
    assert too_long.status_code == 422


def test_hosting_is_for_administrators_only(anonymous, as_user, db, settings):
    assert anonymous.get("/api/admin/hosting").status_code == 401
    member = as_user(ADMIN_ONLY)  # profil de démonstration : se connecter avant de l'ôter
    with db() as s:
        s.execute(update(Tenant).values(is_demo=False))
        s.commit()
    for method, path, body in [
        ("get", "/api/admin/hosting", None),
        ("post", "/api/admin/hosting/token", None),
        ("post", "/api/admin/hosting/token/revoke", None),
        ("post", "/api/admin/hosting/scopes/observer", {"decision": "grant"}),
    ]:
        sent = member.get(path) if method == "get" else member.post(path, json=body)
        assert sent.status_code == 403, path


def test_platform_install_is_managed_by_its_configuration(client, settings, db):
    """Démo et essai : les portées viennent de la configuration ; l'écran n'existe pas pour une
    organisation hébergée ; la console ne peut rien demander de plus."""
    # Organisation de démonstration : pas d'onglet Hébergement, sans erreur (null, R6 0.2.1)
    shown = client.get("/api/admin/hosting")
    assert shown.status_code == 200 and shown.json() is None
    settings.management_token = "t" * 48
    settings.management_scopes = "observer, inconnue"
    settings.platform_admins = "ops@setlines.fr"
    client.cookies.clear()
    a = agent(client, "t" * 48)
    assert a.get("/api/management/connection").json() == {
        "scopes": ["observer"],
        "requested": [],
        "managed_by": "platform",
    }
    assert a.get("/api/management/status").status_code == 200
    assert a.get("/api/management/activity").status_code == 404
    assert a.post("/api/management/requests", json={"scope": "operer"}).status_code == 409
    with db() as s:
        assert s.scalar(select(ManagementEvent).where(ManagementEvent.kind == "request")) is None


def test_alerts_are_computed_from_the_console_views():
    class B:
        tracked, late = True, True

    class AV:
        managed, organisations_enabled, state, up_to_date = True, 1, "arret", None

    assert [a.key for a in alerts_of(B(), AV())] == ["sauvegarde", "antivirus"]
    AV.organisations_enabled, AV.up_to_date = 0, False
    B.late = False
    assert [a.key for a in alerts_of(B(), AV())] == ["antivirus:signatures"]
    assert alerts_of(None, None) == []


# --- Lot CF : la console pilote la démonstration par la connexion de gestion ---


def test_demo_state_and_visits_need_assister(client, own_install, settings, tmp_path, db):
    settings.demo_state_file = str(tmp_path / "partage" / "etat.json")
    token = client.post("/api/admin/hosting/token").json()["token"]
    client.cookies.clear()
    a = agent(client, token)
    assert a.put("/api/management/demo-state", json={"ai": False}).status_code == 404
    assert a.get("/api/management/demo-visits").status_code == 404
    a.headers.pop("Authorization")
    client.cookies.clear()


def test_demo_state_is_written_by_the_demo_itself(client, own_install, settings, tmp_path, db):
    from app.identity.demo_access import read_state, record_visit

    settings.demo_state_file = str(tmp_path / "partage" / "etat.json")
    token = client.post("/api/admin/hosting/token").json()["token"]
    client.post("/api/admin/hosting/scopes/assister", json={"decision": "grant"})
    client.cookies.clear()
    a = agent(client, token)
    done = a.put("/api/management/demo-state", json={"ai": False, "revoked": ["abc", "def", ""]})
    assert done.status_code == 200 and done.json() == {"ai": False, "revoked": 2, "model": None}
    state = read_state(settings)
    assert state.ai is False and state.revoked == {"abc", "def"} and state.model is None
    # Modèle de l'assistant choisi depuis la console (#199) : liste fermée, relu sans redémarrer
    refused = a.put("/api/management/demo-state", json={"ai": True, "model": "gpt-9"})
    assert refused.status_code == 422
    chosen = a.put("/api/management/demo-state", json={"ai": True, "model": "claude-haiku-5-5"})
    assert chosen.json() == {"ai": True, "revoked": 0, "model": "claude-haiku-5-5"}
    assert read_state(settings).model == "claude-haiku-5-5"
    # Les visites de la démonstration, par lien, jour et profil
    with db() as s:
        record_visit(s, "lien-1", "lien")
        record_visit(s, "lien-1", "direction")
        record_visit(s, "lien-1", "direction")
        s.commit()
    rows = a.get("/api/management/demo-visits").json()
    assert [(r["link_id"], r["profile"], r["count"]) for r in rows] == [
        ("lien-1", "direction", 2),
        ("lien-1", "lien", 1),
    ]
    with db() as s:
        kinds = s.scalars(select(ManagementEvent.kind)).all()
    assert "demo-state" in kinds


def test_signed_export_round_trip(db, settings, tmp_path):
    """L'export relit `demo_contact` tant que la table existe (installation d'avant CF‑2) ;
    ici la table est partie : contacts vides, état et audits toujours exportés et signés."""
    from app.identity.demo_access import write_state
    from app.platform.platform_export import export, verify

    settings.demo_link_secret = "secret-partage"
    settings.demo_state_file = str(tmp_path / "etat.json")
    write_state(
        settings,
        False,
        ["x1"],
        [
            {
                "id": "audit-1",
                "label": "Audit",
                "expires_at": "2027-01-01T00:00:00+00:00",
                "created_at": "2026-11-01T00:00:00+00:00",
                "created_by": "ops",
            }
        ],
    )
    with db() as s:
        document = export(s, settings)
    data = verify("secret-partage", document)
    assert data is not None and data["state"] == {"ai": False, "revoked": ["x1"]}
    assert data["contacts"] == []
    assert data["audits"][0]["id"] == "audit-1"
    document["data"]["state"]["ai"] = True
    assert verify("secret-partage", document) is None
    assert verify("mauvais", document) is None


def test_export_reads_a_legacy_demo_contact_table(db, settings, tmp_path):
    """Sur une installation pas encore migrée, la table existe : l'export la lit telle quelle."""
    import sqlalchemy as sa

    from app.platform.platform_export import export, verify

    settings.demo_link_secret = "secret-partage"
    settings.demo_state_file = str(tmp_path / "etat.json")
    with db() as s:
        bind = s.get_bind()
        meta = sa.MetaData()
        table = sa.Table(
            "demo_contact",
            meta,
            sa.Column("id", sa.Uuid(), primary_key=True),
            sa.Column("created_at", sa.DateTime(timezone=True)),
            sa.Column("purpose", sa.String(20)),
            sa.Column("source", sa.String(20)),
            sa.Column("name", sa.String(120)),
            sa.Column("organisation", sa.String(160)),
            sa.Column("role", sa.String(120)),
            sa.Column("email", sa.String(254)),
            sa.Column("message", sa.Text()),
            sa.Column("status", sa.String(20)),
            sa.Column("note", sa.Text()),
            sa.Column("link_id", sa.String(32)),
            sa.Column("link_expires_at", sa.DateTime(timezone=True)),
            sa.Column("link_mailed", sa.Boolean()),
            sa.Column("revoked_at", sa.DateTime(timezone=True)),
            sa.Column("last_contact_at", sa.DateTime(timezone=True)),
        )
        meta.create_all(bind)
        s.execute(
            table.insert().values(
                id=uuid.uuid4(),
                created_at=now(),
                purpose="demo",
                source="form",
                name="Ana",
                email="ana@exemple.fr",
                status="invited",
                link_id="x1",
                link_mailed=True,
                last_contact_at=now(),
            )
        )
        s.commit()
        try:
            data = verify("secret-partage", export(s, settings))
        finally:
            meta.drop_all(bind)
    assert data is not None and [c["email"] for c in data["contacts"]] == ["ana@exemple.fr"]
    assert data["contacts"][0]["link_id"] == "x1" and data["contacts"][0]["link_mailed"] is True


def test_config_token_is_withdrawn_from_the_hosting_screen(
    client, anonymous, own_install, settings
):
    """Revue de sécurité du lot CI (M3) : le jeton écrit dans .env par le kit se retire aussi
    depuis Réglages › Hébergement, et l'écran le montre."""
    settings.management_token = "c" * 48
    view = client.get("/api/admin/hosting").json()
    assert view["token"]["active"] and view["token"]["from_config"]
    a = agent(anonymous, "c" * 48)
    assert a.get("/api/management/connection").status_code == 200
    done = client.post("/api/admin/hosting/token/revoke")
    assert done.status_code == 200, done.text
    assert not done.json()["token"]["active"] and not done.json()["token"]["from_config"]
    assert a.get("/api/management/connection").status_code == 401
    # Un jeton créé ensuite vaut ; celui de la configuration reste retiré
    token = client.post("/api/admin/hosting/token").json()["token"]
    assert agent(anonymous, token).get("/api/management/connection").status_code == 200
    assert agent(anonymous, "c" * 48).get("/api/management/connection").status_code == 401


def test_scope_requests_are_capped_per_hour(client, anonymous, own_install, db):
    """#187 : un jeton valide ne remplit pas le journal de l'administrateur à force de demandes."""
    token = client.post("/api/admin/hosting/token").json()["token"]
    a = agent(anonymous, token)
    for _ in range(5):
        assert a.post("/api/management/requests", json={"scope": "alerter"}).status_code == 200
    with db() as s:
        events = s.scalars(select(ManagementEvent).where(ManagementEvent.kind == "request")).all()
    assert len(events) == 1


def test_several_organisations_grant_only_through_the_configuration(
    client, anonymous, own_install, db, settings
):
    """#187 : sur une installation à plusieurs organisations, aucune n'accorde pour les autres ;
    l'écran disparaît, la console ne peut rien demander, seules les portées de la configuration
    valent (même une portée accordée avant l'arrivée de la seconde organisation)."""
    token = client.post("/api/admin/hosting/token").json()["token"]
    a = agent(anonymous, token)
    a.post("/api/management/requests", json={"scope": "observer"})
    anonymous.headers.pop("Authorization")
    assert (
        client.post("/api/admin/hosting/scopes/observer", json={"decision": "grant"}).status_code
        == 200
    )
    assert agent(anonymous, token).get("/api/management/status").status_code == 200
    with db() as s:
        s.add(Tenant(name="Seconde organisation"))
        s.commit()
    # Installation partagée : plus d'onglet Hébergement (null, R6 0.2.1)
    shown = client.get("/api/admin/hosting")
    assert shown.status_code == 200 and shown.json() is None
    a = agent(anonymous, token)
    assert a.get("/api/management/connection").json()["managed_by"] == "platform"
    assert a.get("/api/management/status").status_code == 404
    assert a.post("/api/management/requests", json={"scope": "alerter"}).status_code == 409
    settings.management_scopes = "observer"
    assert a.get("/api/management/status").status_code == 200


# --- rc.23 : les retours remontent à la console (#196) ---


def test_feedback_needs_assister_and_carries_the_link(client, own_install, db):
    from app.models import Feedback

    made = client.post(
        "/api/feedback",
        json={
            "kind": "bug",
            "title": "Bouton absent",
            "message": "Le bouton d'export manque",
            "page": "#/projets",
            "context": {"style": "registre", "inconnu": "x"},
        },
    )
    assert made.status_code == 201, made.text
    with db() as s:
        row = s.get(Feedback, uuid.UUID(made.json()["id"]))
        assert row.link_id is None  # installation propre : aucun lien de démonstration
        row.link_id = "lien-abc"
        s.commit()
    token = client.post("/api/admin/hosting/token").json()["token"]
    cookies = dict(client.cookies)
    client.cookies.clear()
    a = agent(client, token)
    assert a.get("/api/management/feedback").status_code == 404
    a.headers.pop("Authorization")
    client.cookies.update(cookies)
    client.post("/api/admin/hosting/scopes/assister", json={"decision": "grant"})
    client.cookies.clear()
    a = agent(client, token)
    rows = a.get("/api/management/feedback").json()
    item = next(r for r in rows if r["title"] == "Bouton absent")
    assert item["link_id"] == "lien-abc" and item["kind"] == "bug" and item["status"] == "new"
    assert item["organisation"] and item["author"] and item["page"] == "#/projets"
    assert item["context"] == {"style": "registre"}


# --- rc.23 : essai ouvert pour un prospect depuis la Console Setlines ---


def test_trial_opened_by_the_console_on_the_platform_only(anonymous, settings, db):
    settings.management_token = "j" * 40
    settings.management_scopes = "observer"
    a = agent(anonymous, settings.management_token)
    body = {
        "name": "Ville d'Essai",
        "admin_email": "dsi@ville-essai.fr",
        "admin_name": "Dominique Martin",
        "days": 21,
        "dataset": "commune",
    }
    assert a.post("/api/management/trials", json=body).status_code == 404
    settings.management_scopes = "observer,assister"
    made = a.post("/api/management/trials", json=body)
    assert made.status_code == 201, made.text
    out = made.json()
    assert out["name"] == "Ville d'Essai" and out["expires_at"] and "link" not in out
    # Même nom : refusé, rien n'est créé deux fois
    assert a.post("/api/management/trials", json=body).status_code == 409
    assert a.post("/api/management/trials", json={**body, "days": 400}).status_code == 422
    with db() as s:
        tenant = s.get(Tenant, uuid.UUID(out["tenant_id"]))
        assert tenant.expires_at is not None and not tenant.is_demo
        kinds = s.scalars(select(ManagementEvent.kind)).all()
    assert "trial" in kinds


def test_trial_with_every_dataset_offered_by_the_console(anonymous, settings, db):
    """0.9.4 : « Commune enrichie » était refusée (HTTP 422), l'essai n'acceptait que trois jeux."""
    settings.management_token = "j" * 40
    settings.management_scopes = "observer,assister"
    a = agent(anonymous, settings.management_token)
    body = {
        "name": "Mairie d'Essai",
        "admin_email": "dgs@mairie-essai.fr",
        "admin_name": "Camille Durand",
        "days": 30,
        "dataset": "commune-enrichie",
    }
    made = a.post("/api/management/trials", json=body)
    assert made.status_code == 201, made.text
    unknown = {**body, "name": "Autre", "dataset": "x"}
    assert a.post("/api/management/trials", json=unknown).status_code == 422


def test_no_trial_on_an_own_install(client, own_install):
    token = client.post("/api/admin/hosting/token").json()["token"]
    client.post("/api/admin/hosting/scopes/assister", json={"decision": "grant"})
    client.cookies.clear()
    a = agent(client, token)
    body = {"name": "Autre", "admin_email": "a@b.fr", "admin_name": "Autre Personne"}
    assert a.post("/api/management/trials", json=body).status_code == 404


def test_a_screen_token_expires_after_ninety_days(client, own_install, db):
    """B-08 (rc.25) : un jeton créé dans Réglages › Hébergement vaut 90 jours."""
    from app.models import ManagementToken

    made = client.post("/api/admin/hosting/token").json()
    token = made["token"]
    assert made["hosting"]["token"]["expires_at"]
    client.cookies.clear()
    assert agent(client, token).get("/api/management/connection").status_code == 200
    with db() as s:
        s.execute(update(ManagementToken).values(created_at=now() - timedelta(days=91)))
        s.commit()
    refused = agent(client, token).get("/api/management/connection")
    assert refused.status_code == 401 and "expiré" in refused.json()["detail"]
