"""Second facteur (TOTP) et alerte de rafale d'échecs (lot EK, rc.12)."""

import time
from datetime import timedelta

import pytest
from fastapi.testclient import TestClient
from sqlalchemy import delete, select

from app.core.auth import login_link
from app.identity import second_factor as sf
from app.identity import security
from app.main import app
from app.models import (
    AccountType,
    ActivityLog,
    LoginAttempt,
    LoginEvent,
    Membership,
    Notification,
    Role,
    RoleAssignment,
    Scope,
    Tenant,
    User,
    UserSession,
)

# --- Logique TOTP : vecteurs de la RFC 6238 (annexe B, SHA-1, huit chiffres) ---

RFC_KEY = b"12345678901234567890"
RFC_VECTORS = [
    (59, "94287082"),
    (1111111109, "07081804"),
    (1111111111, "14050471"),
    (1234567890, "89005924"),
    (2000000000, "69279037"),
    (20000000000, "65353130"),
]


@pytest.mark.parametrize(("at", "expected"), RFC_VECTORS)
def test_rfc6238_vectors(at, expected):
    assert sf.totp(RFC_KEY, at, digits=8) == expected


def test_rfc4226_hotp_vectors():
    # Annexe D de la RFC 4226 : six chiffres, compteurs 0 à 3
    assert [sf.hotp(RFC_KEY, c) for c in range(4)] == ["755224", "287082", "359152", "969429"]


def test_check_accepts_one_step_of_drift_and_never_twice():
    secret = sf.new_secret()
    key = sf._key(secret)
    at = 1_800_000_000.0
    step = int(at // 30)
    assert sf.check(secret, sf.totp(key, at), at, None) == step
    assert sf.check(secret, sf.totp(key, at - 30), at, None) == step - 1
    assert sf.check(secret, sf.totp(key, at + 30), at, None) == step + 1
    assert sf.check(secret, sf.totp(key, at - 90), at, None) is None
    # Déjà utilisé (ou plus ancien que le dernier accepté) : refusé
    assert sf.check(secret, sf.totp(key, at), at, step) is None
    assert sf.check(secret, "12 34", at, None) is None
    # Espaces tolérés
    code = sf.totp(key, at)
    assert sf.check(secret, f"{code[:3]} {code[3:]}", at, None) == step


def test_recovery_codes_are_single_use():
    user = User(email="x@y.fr", name="X")
    codes = sf.recovery_codes()
    assert len(codes) == 10 and len(set(codes)) == 10
    user.totp_recovery_hash = sf.hash_codes(codes)
    assert codes[0] not in str(user.totp_recovery_hash)
    assert sf.use_recovery(user, codes[0].upper())
    assert not sf.use_recovery(user, codes[0])
    assert not sf.use_recovery(user, "")
    assert len(user.totp_recovery_hash) == 9


def test_otpauth_uri_and_qr():
    uri = sf.otpauth_uri("ABCDEF", "a@b.fr")
    assert uri.startswith("otpauth://totp/Setlines%3Aa%40b.fr?secret=ABCDEF&issuer=Setlines")
    assert "<svg" in sf.qr_svg(uri)


# --- Parcours de connexion (hors démonstration) ---


@pytest.fixture()
def real(db, settings, anonymous):
    """Organisation réelle : deux administrateurs et une contributrice, hors démonstration."""
    settings.demo_login = False
    settings.secret_key = "cle-de-test-uniquement-pas-un-secret"
    settings.env = "production"  # hors évaluation : le double facteur est exigé (0.2.3, A9)
    security.limiter.reset()
    with db() as s:
        tenant = Tenant(name="Ville réelle")
        s.add(tenant)
        s.flush()
        people = {}
        for email, name, admin in (
            ("admin@ville.test", "Alice Admin", True),
            ("second@ville.test", "Bruno Second", True),
            ("membre@ville.test", "Chloé Membre", False),
        ):
            u = User(email=email, name=name)
            s.add(u)
            s.flush()
            s.add(Membership(tenant_id=tenant.id, user_id=u.id, account_type=AccountType.member))
            if admin:
                s.add(
                    RoleAssignment(
                        tenant_id=tenant.id, user_id=u.id, scope=Scope.tenant, role=Role.admin
                    )
                )
            people[email] = u.id
        s.commit()
    return {"tenant_id": tenant.id, "people": people}


def open_link(db, settings, email):
    """Ouvre le lien de connexion d'une personne dans un navigateur neuf."""
    with db() as s:
        user = s.scalar(select(User).where(User.email == email))
        link = login_link(s, settings, user)
        s.commit()
    c = TestClient(app)
    from conftest import open_link

    r = open_link(c, link)
    assert r.status_code == 303
    return c, r.headers["location"]


def secret_of(c):
    r = c.post("/api/me/second-factor/start")
    assert r.status_code == 200, r.text
    body = r.json()
    assert body["uri"].startswith("otpauth://totp/") and "<svg" in body["qr_svg"]
    return body["secret"]


def code(secret, shift=0):
    return sf.totp(sf._key(secret), time.time() + shift)


def enrol(c, secret):
    r = c.post("/api/me/second-factor/confirm", json={"code": code(secret)})
    assert r.status_code == 200, r.text
    return r.json()["recovery_codes"]


def test_admin_without_second_factor_cannot_administer(real, db, settings):
    c, location = open_link(db, settings, "admin@ville.test")
    assert location.endswith("/#/?accueil")  # pas encore enrôlé : connexion normale
    me = c.get("/api/auth/me").json()
    assert me["second_factor_due"] and not me["second_factor_enabled"]
    # Le reste de l'application reste ouvert ; l'administration est fermée
    assert c.get("/api/projects").status_code == 200
    refused = c.get("/api/admin/security")
    assert refused.status_code == 403 and "Double facteur" in refused.json()["detail"]
    assert (
        c.put("/api/admin/security/second-factor", json={"admin_second_factor": False}).status_code
        == 403
    )
    status = c.get("/api/me/second-factor").json()
    assert status["required"] and not status["satisfied"] and not status["exempt"]


def test_without_server_key_the_admin_is_not_locked_out(real, db, settings):
    """Audit équipe de développement (16/11) : installation `docker compose` sans
    SETLINE_SECRET_KEY. Le double facteur ne peut pas s'activer (422) : il n'est donc pas exigé,
    sinon les Réglages restent fermés sans issue (pas de taille, d'invitation ni de projet)."""
    settings.secret_key = None
    c, _ = open_link(db, settings, "admin@ville.test")
    assert c.post("/api/me/second-factor/start").status_code == 422
    assert not c.get("/api/auth/me").json()["second_factor_due"]
    assert c.get("/api/admin/security").status_code == 200
    assert not c.get("/api/me/second-factor").json()["required"]


def test_real_organisation_next_to_the_demonstration_is_not_a_demo(real, db, settings):
    """Audit du 16/11 (tech lead A11) : un serveur qui offre aussi la démonstration grisait les
    Fonctions d'une vraie organisation (« Démonstration partagée »), le serveur les acceptant."""
    settings.demo_login, settings.allow_demo_with_real_data = True, True
    c, _ = open_link(db, settings, "admin@ville.test")
    me = c.get("/api/auth/me").json()
    assert me["demo"] and not me["demo_organisation"]


def test_enrolment_then_login_with_code_and_recovery(real, db, settings):
    c, _ = open_link(db, settings, "admin@ville.test")
    secret = secret_of(c)
    # Un faux premier code ne suffit pas
    assert c.post("/api/me/second-factor/confirm", json={"code": "000000"}).status_code in (400,)
    recovery = enrol(c, secret)
    assert len(recovery) == 10
    # La session qui vient d'enrôler a passé le second facteur
    assert c.get("/api/admin/security").status_code == 200
    assert not c.get("/api/auth/me").json()["second_factor_due"]
    # La clé n'est plus jamais rendue
    assert c.post("/api/me/second-factor/start").status_code == 409
    status = c.get("/api/me/second-factor").json()
    assert status["enabled"] and status["recovery_left"] == 10 and "secret" not in status
    with db() as s:
        user = s.get(User, real["people"]["admin@ville.test"])
        assert user.totp_secret_enc and secret not in user.totp_secret_enc
        assert all(r not in str(user.totp_recovery_hash) for r in recovery)

    # Nouvelle connexion : le lien n'ouvre qu'une session d'attente
    c2, location = open_link(db, settings, "admin@ville.test")
    assert location.endswith("/#/connexion?code=1")
    pending = c2.get("/api/auth/me")
    assert pending.status_code == 401 and "Second facteur" in pending.json()["detail"]
    assert c2.get("/api/projects").status_code == 401
    assert c2.get("/api/admin/security").status_code == 401
    assert c2.post("/api/auth/second-factor", json={"code": "000000"}).status_code == 400
    # Le code de l'enrôlement ne resert pas ; le suivant passe. Codes tirés du pas enregistré,
    # pas de l'horloge : un test qui franchit une limite de 30 s ne change pas de code
    with db() as s:
        step = s.get(User, real["people"]["admin@ville.test"]).totp_last_step
    key = sf._key(secret)
    assert c2.post("/api/auth/second-factor", json={"code": sf.hotp(key, step)}).status_code == 400
    ok = c2.post("/api/auth/second-factor", json={"code": sf.hotp(key, step + 1)})
    assert ok.status_code == 200, ok.text
    assert ok.json()["user"]["email"] == "admin@ville.test" and not ok.json()["second_factor_due"]
    assert c2.get("/api/admin/security").status_code == 200
    # La session d'attente a disparu : on ne la rejoue pas
    assert c2.post("/api/auth/second-factor", json={"code": code(secret, 30)}).status_code == 401

    # Code de secours : une fois seulement
    c3, _ = open_link(db, settings, "admin@ville.test")
    assert c3.post("/api/auth/second-factor", json={"code": recovery[0]}).status_code == 200
    assert c3.get("/api/me/second-factor").json()["recovery_left"] == 9
    sessions = c3.get("/api/me/sessions").json()
    assert any(s["method"] == "lien par courriel + code de secours" for s in sessions)
    c4, _ = open_link(db, settings, "admin@ville.test")
    assert c4.post("/api/auth/second-factor", json={"code": recovery[0]}).status_code == 400

    # Cinq codes erronés sont déjà comptés : on repart d'un compteur vide (dix minutes plus tard)
    with db() as s:
        s.execute(delete(LoginAttempt))
        s.commit()
    # Désactivation avec un code : l'administration se referme
    assert c3.post("/api/me/second-factor/disable", json={"code": "111111"}).status_code == 400
    off = c3.post("/api/me/second-factor/disable", json={"code": recovery[1]})
    assert off.status_code == 200 and not off.json()["enabled"]
    assert c3.get("/api/admin/security").status_code == 403
    _, location = open_link(db, settings, "admin@ville.test")
    assert location.endswith("/#/?accueil")


def test_optional_for_members_and_policy_can_be_lifted(real, db, settings):
    member, _ = open_link(db, settings, "membre@ville.test")
    me = member.get("/api/auth/me").json()
    assert not me["second_factor_due"]
    assert not member.get("/api/me/second-factor").json()["required"]
    # Facultatif mais possible ; ensuite, le code est demandé à la connexion
    enrol(member, secret_of(member))
    _, location = open_link(db, settings, "membre@ville.test")
    assert location.endswith("/#/connexion?code=1")

    # Le réglage d'organisation : seul un administrateur qui a passé le second facteur le change
    alice, _ = open_link(db, settings, "admin@ville.test")
    enrol(alice, secret_of(alice))
    view = alice.get("/api/admin/security").json()
    assert view["second_factor"]["required"]
    assert view["second_factor"]["admins_without"] == ["Bruno Second"]
    bruno, _ = open_link(db, settings, "second@ville.test")
    assert bruno.get("/api/admin/security").status_code == 403
    r = alice.put("/api/admin/security/second-factor", json={"admin_second_factor": False})
    assert r.status_code == 200
    assert bruno.get("/api/admin/security").status_code == 200
    assert not bruno.get("/api/auth/me").json()["second_factor_due"]


def test_codes_are_rate_limited(real, db, settings):
    alice, _ = open_link(db, settings, "admin@ville.test")
    enrol(alice, secret_of(alice))
    c, _ = open_link(db, settings, "admin@ville.test")
    for _ in range(5):
        assert c.post("/api/auth/second-factor", json={"code": "000000"}).status_code == 400
    refused = c.post("/api/auth/second-factor", json={"code": "000000"})
    assert refused.status_code == 429
    assert int(refused.headers["retry-after"]) > 0


def test_never_in_demonstration(client, as_user):
    """Démonstration : ni code à la connexion, ni enrôlement, administration ouverte."""
    assert client.get("/api/admin/security").status_code == 200
    me = client.get("/api/auth/me").json()
    assert me["is_admin"] and not me["second_factor_due"]
    status = client.get("/api/me/second-factor").json()
    assert status["exempt"] and not status["required"]
    assert client.post("/api/me/second-factor/start").status_code == 409
    view = client.get("/api/admin/security").json()
    assert view["second_factor"]["exempt"]


def test_sso_session_counts_as_second_factor(real, db, settings):
    from app.core.auth import open_session

    with db() as s:
        m = s.scalar(
            select(Membership).where(Membership.user_id == real["people"]["admin@ville.test"])
        )
        token = open_session(s, settings, m, None, "SSO Entra ID")
        s.commit()
    c = TestClient(app)
    c.cookies.set("setline_session", token)
    assert c.get("/api/admin/security").status_code == 200
    assert c.get("/api/me/second-factor").json()["satisfied"]


def test_secrets_are_not_exported(real, db, settings):
    from app.core.privacy import collect

    alice, _ = open_link(db, settings, "admin@ville.test")
    enrol(alice, secret_of(alice))
    with db() as s:
        users = collect(s, real["tenant_id"])["app_user"]
    alice_row = next(u for u in users if u["email"] == "admin@ville.test")
    assert "totp_secret_enc" not in alice_row and "totp_recovery_hash" not in alice_row
    assert alice_row["totp_enabled_at"]


# --- Rafale d'échecs ---


def test_burst_of_failures_alerts_admins_once(real, db, settings, monkeypatch):
    # Fenêtre très large : le test ne dépend pas de l'heure à laquelle il tourne
    monkeypatch.setattr(security, "BURST_MINUTES", 10**6)
    alice, _ = open_link(db, settings, "admin@ville.test")
    enrol(alice, secret_of(alice))
    c, _ = open_link(db, settings, "admin@ville.test")
    for _ in range(4):
        c.post("/api/auth/second-factor", json={"code": "135791"})
    with db() as s:
        assert not s.scalars(select(Notification).where(Notification.kind == "security")).all()
    c.post("/api/auth/second-factor", json={"code": "135791"})  # cinquième échec : seuil
    with db() as s:
        alerts = s.scalars(select(Notification).where(Notification.kind == "security")).all()
        assert {a.user_id for a in alerts} == {
            real["people"]["admin@ville.test"],
            real["people"]["second@ville.test"],
        }
        assert all("Alice Admin" in a.title and a.urgent for a in alerts)
        # Rien de secret ni d'adresse dans le message
        assert all("135791" not in (a.body or "") and "@" not in (a.body or "") for a in alerts)
        # Un échec de plus dans la même fenêtre : pas de nouvelle alerte
        security.record(
            s,
            "failure",
            tenant_id=real["tenant_id"],
            user=s.get(User, real["people"]["admin@ville.test"]),
            method="lien",
            detail="essai",
        )
        s.commit()
        assert (
            len(s.scalars(select(Notification).where(Notification.kind == "security")).all()) == 2
        )
    view = alice.get("/api/admin/security").json()
    assert view["burst_rule"] == {"minutes": 10**6, "account": 5, "organisation": 20}
    assert any(b["scope"] == "account" and b["name"] == "Alice Admin" for b in view["bursts"])


def test_burst_for_the_organisation(real, db, settings, monkeypatch):
    monkeypatch.setattr(security, "BURST_MINUTES", 10**6)
    with db() as s:
        for _ in range(security.BURST_ORGANISATION):
            security.record(s, "failure", tenant_id=real["tenant_id"], method="lien", detail="x")
        s.commit()
        alerts = s.scalars(select(Notification).where(Notification.kind == "security")).all()
        keys = {n.key.split(":")[1] for n in alerts}
        assert keys == {"organisation"}
        events = s.scalars(
            select(LoginEvent).where(LoginEvent.tenant_id == real["tenant_id"])
        ).all()
    assert any(b["scope"] == "organisation" for b in security.bursts(events))


def test_second_factor_for_everyone_at_next_login(real, db, settings):
    """Double facteur pour toute l'organisation (0.2.6, S2) : désactivé par défaut ; activé par
    l'administrateur, les sessions en cours continuent, et chacun le pose à sa connexion suivante
    avant tout autre écran."""
    member, _ = open_link(db, settings, "membre@ville.test")
    assert member.get("/api/projects").status_code == 200
    # Session ouverte une minute avant le réglage : le test ne dépend pas d'un saut d'horloge
    with db() as s:
        for row in s.scalars(select(UserSession)):
            row.created_at = row.created_at - timedelta(minutes=1)
        s.commit()
    alice, _ = open_link(db, settings, "admin@ville.test")
    enrol(alice, secret_of(alice))
    assert not alice.get("/api/admin/security").json()["second_factor"]["everyone"]
    r = alice.put("/api/admin/security/second-factor-all", json={"enabled": True})
    assert r.status_code == 200
    view = alice.get("/api/admin/security").json()["second_factor"]
    assert view["everyone"] and view["members_without"] == 2
    with db() as s:
        logged = s.scalars(select(ActivityLog).where(ActivityLog.action == "settings")).all()
        assert any("toute l'organisation" in a.summary for a in logged)
    # Session ouverte avant le réglage : rien ne change jusqu'à la connexion suivante
    assert member.get("/api/projects").status_code == 200
    assert not member.get("/api/auth/me").json()["second_factor_enroll_due"]

    # Connexion suivante : seule la mise en place du second facteur est ouverte
    member, location = open_link(db, settings, "membre@ville.test")
    assert location.endswith("/#/?accueil")
    me = member.get("/api/auth/me")
    assert me.status_code == 200 and me.json()["second_factor_enroll_due"]
    refused = member.get("/api/projects")
    assert refused.status_code == 403 and "exige le double facteur" in refused.json()["detail"]
    assert member.get("/api/me/second-factor").json()["required"]
    enrol(member, secret_of(member))
    assert member.get("/api/projects").status_code == 200
    assert not member.get("/api/auth/me").json()["second_factor_enroll_due"]
    # Ensuite, le code est demandé à chaque connexion
    _, location = open_link(db, settings, "membre@ville.test")
    assert location.endswith("/#/connexion?code=1")

    # Retiré : plus rien n'est exigé des personnes sans second facteur
    off = alice.put("/api/admin/security/second-factor-all", json={"enabled": False})
    assert off.status_code == 200
    bruno, _ = open_link(db, settings, "second@ville.test")
    assert not bruno.get("/api/auth/me").json()["second_factor_enroll_due"]


def test_second_factor_for_everyone_needs_the_server_key(real, db, settings):
    alice, _ = open_link(db, settings, "admin@ville.test")
    enrol(alice, secret_of(alice))
    settings.secret_key = None
    r = alice.put("/api/admin/security/second-factor-all", json={"enabled": True})
    assert r.status_code == 422
