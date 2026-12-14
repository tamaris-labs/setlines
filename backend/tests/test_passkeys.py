"""Passkeys (WebAuthn) dans l'application (0.7.0) : enregistrement, connexion sans lien ni code,
second facteur, retrait, export et effacement, refus."""

from datetime import timedelta

import pytest
from fastapi.testclient import TestClient
from passkey_authenticator import Authenticator, cbor
from sqlalchemy import select, update

from app.core.auth import login_link, now
from app.core.privacy import erase
from app.identity import passkeys as pk
from app.identity import security
from app.identity.webauthn import WebAuthnError, cbor_decode
from app.main import app
from app.models import (
    AccountType,
    Membership,
    Passkey,
    Role,
    RoleAssignment,
    Scope,
    Tenant,
    User,
    UserSession,
    WebauthnChallenge,
)

RP, ORIGIN = "localhost", "http://localhost:5173"


# --- Module et partie de confiance ---


def test_cbor_round_trip_and_refusals():
    value = {1: 2, -3: b"\x00" * 32, "fmt": "none", "l": [1, -1, True, None]}
    assert cbor_decode(cbor(value)) == (value, len(cbor(value)))
    refused = (b"", b"\x58", b"\x5f", b"\x9f\xff", b"\xfb" + b"\x00" * 8, b"\x42\x00")
    # Texte CBOR illisible (UTF-8 invalide) : refusé comme le reste, 400 et non 500 (0.7.1)
    for raw in (*refused, b"\x62\xff\xfe"):
        with pytest.raises(WebAuthnError):
            cbor_decode(raw)


def test_relying_party_comes_from_the_public_address(settings):
    settings.public_url = "https://setlines.ville.fr/"
    assert pk.relying_party(settings) == ("setlines.ville.fr", "https://setlines.ville.fr")
    settings.public_url = "https://projets.ville.fr:8443"
    assert pk.relying_party(settings) == ("projets.ville.fr", "https://projets.ville.fr:8443")
    settings.public_url = "http://localhost:5173"
    assert pk.relying_party(settings) == ("localhost", "http://localhost:5173")
    # WebAuthn refuse http hors de localhost
    settings.public_url = "http://intranet.ville.local"
    assert pk.relying_party(settings) is None


# --- Organisation réelle ---


@pytest.fixture()
def real(db, settings, anonymous):
    settings.demo_login = False
    settings.secret_key = "cle-de-test-uniquement-pas-un-secret"
    settings.env = "production"
    security.limiter.reset()
    with db() as s:
        tenant = Tenant(name="Ville réelle")
        other = Tenant(name="Syndicat des eaux")
        s.add_all([tenant, other])
        s.flush()
        people = {}
        for email, name, admin in (
            ("admin@ville.test", "Alice Admin", True),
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
    return {"tenant_id": tenant.id, "other_id": other.id, "people": people}


def link(db, settings, email):
    with db() as s:
        user = s.scalar(select(User).where(User.email == email))
        url = login_link(s, settings, user)
        s.commit()
    c = TestClient(app)
    from conftest import open_link

    r = open_link(c, url)
    assert r.status_code == 303
    return c, r.headers["location"]


def add_passkey(c, device, name="Téléphone"):
    options = c.post("/api/me/passkeys/options")
    assert options.status_code == 200, options.text
    body = options.json()
    r = c.post(
        "/api/me/passkeys",
        json={
            "challenge_id": body["challenge_id"],
            "name": name,
            "credential": device.create(body),
        },
    )
    assert r.status_code == 200, r.text
    return r.json()


def passkey_login(device, client=None, **kw):
    c = client or TestClient(app)
    options = c.post("/api/auth/passkey/options")
    assert options.status_code == 200, options.text
    body = options.json()
    assert body["publicKey"]["allowCredentials"] == []
    r = c.post(
        "/api/auth/passkey",
        json={"challenge_id": body["challenge_id"], "credential": device.get(body, **kw)},
    )
    return c, r


def test_register_then_sign_in_without_link_nor_code(real, db, settings):
    c, _ = link(db, settings, "membre@ville.test")
    listing = c.get("/api/me/passkeys").json()
    assert listing["items"] == [] and listing["available"] and listing["fresh"]
    device = Authenticator(RP, ORIGIN)
    first = add_passkey(c, device, "  Téléphone   de Chloé ")
    # Premier second facteur : dix codes de secours, montrés une fois
    assert len(first["recovery_codes"]) == 10
    item = first["passkeys"]["items"][0]
    assert item["name"] == "Téléphone de Chloé" and item["last_used_at"] is None
    # La session qui l'a ajoutée vaut second facteur
    assert c.get("/api/me/second-factor").json()["satisfied"]
    # Connexion d'un geste, dans un navigateur neuf
    fresh, r = passkey_login(device)
    assert r.status_code == 200, r.text
    assert r.json()["user"]["name"] == "Chloé Membre"
    me = fresh.get("/api/auth/me").json()
    assert me["second_factor_enabled"]
    with db() as s:
        key = s.scalar(select(Passkey))
        assert key.last_used_at is not None and key.sign_count == 1
        opened = s.scalar(
            select(UserSession).where(UserSession.method == "passkey").order_by(UserSession.id)
        )
        assert opened.factor == "passkey"
    # Défi consommé : le rejouer ne marche pas
    with db() as s:
        assert s.scalar(select(WebauthnChallenge)) is None


def test_admin_with_passkey_can_administer(real, db, settings):
    c, _ = link(db, settings, "admin@ville.test")
    assert c.get("/api/admin/security").status_code == 403
    device = Authenticator(RP, ORIGIN, "ed25519")
    add_passkey(c, device)
    assert c.get("/api/admin/security").status_code == 200
    fresh, r = passkey_login(device)
    assert r.status_code == 200 and not r.json()["second_factor_due"]
    assert fresh.get("/api/admin/security").status_code == 200


def test_link_then_passkey_as_second_factor(real, db, settings):
    c, _ = link(db, settings, "membre@ville.test")
    device = Authenticator(RP, ORIGIN)
    codes = add_passkey(c, device)["recovery_codes"]
    # Le lien demande désormais le second facteur
    pending, location = link(db, settings, "membre@ville.test")
    assert location.endswith("code=1")
    assert pending.get("/api/projects").status_code == 401
    options = pending.post("/api/auth/second-factor/passkey/options")
    assert options.status_code == 200, options.text
    body = options.json()
    assert body["publicKey"]["allowCredentials"][0]["id"] == pk.b64url(device.credential_id)
    r = pending.post(
        "/api/auth/second-factor/passkey",
        json={"challenge_id": body["challenge_id"], "credential": device.get(body)},
    )
    assert r.status_code == 200, r.text
    assert pending.get("/api/projects").status_code == 200
    # Appareil perdu : un code de secours remplace la passkey
    lost, _ = link(db, settings, "membre@ville.test")
    ok = lost.post("/api/auth/second-factor", json={"code": codes[0]})
    assert ok.status_code == 200, ok.text


def test_second_factor_refuses_someone_elses_passkey(real, db, settings):
    alice, _ = link(db, settings, "admin@ville.test")
    hers = Authenticator(RP, ORIGIN)
    add_passkey(alice, hers)
    chloe, _ = link(db, settings, "membre@ville.test")
    add_passkey(chloe, Authenticator(RP, ORIGIN))
    pending, _ = link(db, settings, "membre@ville.test")
    body = pending.post("/api/auth/second-factor/passkey/options").json()
    r = pending.post(
        "/api/auth/second-factor/passkey",
        json={"challenge_id": body["challenge_id"], "credential": hers.get(body)},
    )
    assert r.status_code == 400 and r.json()["detail"] == "Passkey refusée"
    assert pending.get("/api/projects").status_code == 401


def test_adding_or_removing_needs_a_session_that_passed_the_second_factor(real, db, settings):
    c, _ = link(db, settings, "membre@ville.test")
    add_passkey(c, Authenticator(RP, ORIGIN))
    key = c.get("/api/me/passkeys").json()["items"][0]["id"]
    with db() as s:
        s.execute(update(UserSession).values(factor=None))
        s.commit()
    assert not c.get("/api/me/passkeys").json()["fresh"]
    refused = c.post("/api/me/passkeys/options")
    assert refused.status_code == 403 and "reconnectez-vous" in refused.json()["detail"]
    assert c.delete(f"/api/me/passkeys/{key}").status_code == 403
    assert c.post("/api/me/passkeys/recovery").status_code == 403
    # Ni par le TOTP : poser une application ferait de cette session une session forte (panel
    # sécurité d'avant publication)
    started = c.post("/api/me/second-factor/start")
    assert started.status_code == 403 and "reconnectez-vous" in started.json()["detail"]
    confirmed = c.post("/api/me/second-factor/confirm", json={"code": "123456"})
    assert confirmed.status_code == 403


def test_single_sign_on_session_never_changes_the_account_factors(real, db, settings):
    """Verrou entre organisations : une connexion unique ne vaut que pour l'organisation de son
    fournisseur ; elle n'ajoute ni ne retire de passkey, qui ouvrirait les autres."""
    c, _ = link(db, settings, "membre@ville.test")
    add_passkey(c, Authenticator(RP, ORIGIN))
    key = c.get("/api/me/passkeys").json()["items"][0]["id"]
    with db() as s:
        s.execute(update(UserSession).values(factor="sso"))
        s.commit()
    assert not c.get("/api/me/passkeys").json()["fresh"]
    assert c.post("/api/me/passkeys/options").status_code == 403
    assert c.delete(f"/api/me/passkeys/{key}").status_code == 403
    assert c.post("/api/me/passkeys/recovery").status_code == 403
    # Même sans second facteur posé sur le compte
    bare, _ = link(db, settings, "admin@ville.test")
    with db() as s:
        s.execute(update(UserSession).values(factor="sso"))
        s.commit()
    assert bare.post("/api/me/passkeys/options").status_code == 403


def test_removal_closes_passkey_sessions_and_last_one_clears_codes(real, db, settings):
    c, _ = link(db, settings, "membre@ville.test")
    phone, laptop = Authenticator(RP, ORIGIN), Authenticator(RP, ORIGIN, "ed25519")
    add_passkey(c, phone, "Téléphone")
    add_passkey(c, laptop, "Portable")
    elsewhere, r = passkey_login(phone)
    assert r.status_code == 200
    items = c.get("/api/me/passkeys").json()["items"]
    removed = c.delete(f"/api/me/passkeys/{items[0]['id']}")
    assert removed.status_code == 200, removed.text
    assert removed.json()["closed_sessions"] == 1
    assert elsewhere.get("/api/auth/me").status_code == 401
    # La session courante reste, et la passkey retirée ne connecte plus
    assert c.get("/api/auth/me").status_code == 200
    _, again = passkey_login(phone)
    assert again.status_code == 401 and again.json()["detail"] == "Passkey refusée"
    last = c.get("/api/me/passkeys").json()["items"][0]["id"]
    assert c.delete(f"/api/me/passkeys/{last}").status_code == 200
    with db() as s:
        user = s.scalar(select(User).where(User.email == "membre@ville.test"))
        assert user.totp_recovery_hash is None
    # Plus de second facteur : le lien ouvre de nouveau une session ordinaire
    _, location = link(db, settings, "membre@ville.test")
    assert location.endswith("/#/?accueil")


def test_someone_elses_passkey_is_not_found(real, db, settings):
    alice, _ = link(db, settings, "admin@ville.test")
    add_passkey(alice, Authenticator(RP, ORIGIN))
    key = alice.get("/api/me/passkeys").json()["items"][0]["id"]
    chloe, _ = link(db, settings, "membre@ville.test")
    assert chloe.get("/api/me/passkeys").json()["items"] == []
    assert chloe.delete(f"/api/me/passkeys/{key}").status_code == 404


def test_refusals_at_sign_in(real, db, settings):
    c, _ = link(db, settings, "membre@ville.test")
    device = Authenticator(RP, ORIGIN)
    add_passkey(c, device)
    # Compteur en recul : clé possiblement copiée
    _, ok = passkey_login(device, count=5)
    assert ok.status_code == 200
    _, back = passkey_login(device, count=3)
    assert back.status_code == 401 and back.json()["detail"] == "Passkey refusée"
    # Sans vérification de la personne
    _, no_uv = passkey_login(device, flags=0x01)
    assert no_uv.status_code == 401
    # Autre origine
    phishing = Authenticator(RP, "https://setlines-connexion.example")
    phishing.credential_id, phishing.key, phishing.cose = (
        device.credential_id,
        device.key,
        device.cose,
    )
    phishing.user_handle, phishing.count = device.user_handle, 50
    _, wrong = passkey_login(phishing)
    assert wrong.status_code == 401
    # Identifiant de personne absent ou étranger
    device.user_handle = None
    _, anonymous_handle = passkey_login(device)
    assert anonymous_handle.status_code == 401
    # Défi rejoué
    fresh = TestClient(app)
    body = fresh.post("/api/auth/passkey/options").json()
    device.user_handle = None
    with db() as s:
        device.user_handle = s.scalar(select(Passkey.user_id)).bytes
    first = fresh.post(
        "/api/auth/passkey",
        json={"challenge_id": body["challenge_id"], "credential": device.get(body, count=90)},
    )
    assert first.status_code == 200, first.text
    replay = fresh.post(
        "/api/auth/passkey",
        json={"challenge_id": body["challenge_id"], "credential": device.get(body, count=91)},
    )
    assert replay.status_code == 400
    # Au journal : le motif ; à l'écran : rien de plus que « Passkey refusée »
    from app.models import LoginEvent

    with db() as s:
        details = [
            e.detail for e in s.scalars(select(LoginEvent).where(LoginEvent.method == "passkey"))
        ]
    assert any("recul" in (d or "") for d in details)


def test_sign_in_refused_when_access_is_over(real, db, settings):
    c, _ = link(db, settings, "membre@ville.test")
    device = Authenticator(RP, ORIGIN)
    add_passkey(c, device)
    with db() as s:
        s.execute(update(Tenant).values(suspended_at=now()))
        s.commit()
    _, r = passkey_login(device)
    assert r.status_code == 401 and r.json()["detail"] == "Passkey refusée"


def test_sign_in_opens_the_first_usable_organisation(real, db, settings):
    c, _ = link(db, settings, "membre@ville.test")
    device = Authenticator(RP, ORIGIN)
    add_passkey(c, device)
    with db() as s:
        uid = real["people"]["membre@ville.test"]
        s.add(Membership(tenant_id=real["other_id"], user_id=uid, account_type=AccountType.member))
        s.execute(update(Tenant).where(Tenant.id == real["tenant_id"]).values(suspended_at=now()))
        s.commit()
    _, r = passkey_login(device)
    assert r.status_code == 200, r.text
    current = [o for o in r.json()["organisations"] if o["current"]]
    assert current[0]["name"] == "Syndicat des eaux"


def test_at_most_ten_passkeys(real, db, settings):
    c, _ = link(db, settings, "membre@ville.test")
    for i in range(pk.MAX_PASSKEYS):
        add_passkey(c, Authenticator(RP, ORIGIN), f"Clé {i}")
    assert c.post("/api/me/passkeys/options").status_code == 409


def test_export_and_erasure(real, db, settings):
    alice, _ = link(db, settings, "admin@ville.test")
    add_passkey(alice, Authenticator(RP, ORIGIN))
    chloe, _ = link(db, settings, "membre@ville.test")
    add_passkey(chloe, Authenticator(RP, ORIGIN), "Clé perso")
    mine = chloe.get("/api/me/export").json()
    assert [p["name"] for p in mine["data"]["passkeys"]] == ["Clé perso"]
    assert "credential_id" not in str(mine) and "public_key" not in str(mine)
    # L'administration n'en voit rien
    with db() as s:
        m = s.scalar(
            select(Membership).where(Membership.user_id == real["people"]["membre@ville.test"])
        )
    by_admin = alice.get(f"/api/admin/people/{m.id}/export")
    assert by_admin.status_code == 200 and "passkeys" not in by_admin.json()["data"]
    # Effacée de sa seule organisation : le compte part, ses passkeys avec lui
    with db() as s:
        user = s.get(User, real["people"]["membre@ville.test"])
        erase(s, real["tenant_id"], user)
        s.commit()
    with db() as s:
        owners = {p.user_id for p in s.scalars(select(Passkey))}
        assert owners == {real["people"]["admin@ville.test"]}


def test_renew_recovery_codes_with_passkeys_only(real, db, settings):
    c, _ = link(db, settings, "membre@ville.test")
    first = add_passkey(c, Authenticator(RP, ORIGIN))["recovery_codes"]
    renewed = c.post("/api/me/passkeys/recovery")
    assert renewed.status_code == 200, renewed.text
    codes = renewed.json()["recovery_codes"]
    assert len(codes) == 10 and not set(codes) & set(first)
    # Une seconde passkey ne régénère pas les codes
    assert add_passkey(c, Authenticator(RP, ORIGIN))["recovery_codes"] == []


def test_challenges_are_purged(real, db, settings):
    c = TestClient(app)
    assert c.post("/api/auth/passkey/options").status_code == 200
    with db() as s:
        s.execute(update(WebauthnChallenge).values(expires_at=now() - timedelta(minutes=5)))
        s.commit()
        assert security.purge(s)["webauthn_challenges"] == 1


def test_never_in_demonstration(client, as_user, db):
    listing = client.get("/api/me/passkeys")
    assert listing.status_code == 200 and not listing.json()["available"]
    assert client.post("/api/me/passkeys/options").status_code == 409
    # Une passkey posée par erreur sur un profil de démonstration ne l'ouvre pas
    device = Authenticator(RP, ORIGIN)
    with db() as s:
        user = s.scalar(select(User).where(User.name == "Sophie Garnier"))
        device.user_handle = user.id.bytes
        s.add(
            Passkey(
                user_id=user.id,
                credential_id=pk.b64url(device.credential_id),
                public_key=pk.b64url(device.cose),
                algorithm=-7,
                sign_count=0,
                name="Démo",
            )
        )
        s.commit()
    _, r = passkey_login(device)
    assert r.status_code == 401
