"""Authentification unique (lot L11), avec un faux fournisseur OpenID Connect.

Le faux fournisseur publie sa configuration et ses clés, échange le code contre un jeton signé ;
on vérifie que Setlines n'accepte que des jetons valides, reconnaît les personnes par leur courriel
et ne donne jamais plus que les droits prévus.
"""

import time
from urllib.parse import parse_qs, urlparse

import httpx
import jwt
import pytest
from cryptography.hazmat.primitives.asymmetric import rsa
from fastapi.testclient import TestClient

ISSUER = "https://idp.exemple.fr"


def make_key(kid):
    private = rsa.generate_private_key(public_exponent=65537, key_size=2048)
    public = jwt.algorithms.RSAAlgorithm.to_jwk(private.public_key(), as_dict=True)
    return private, {**public, "kid": kid, "alg": "RS256", "use": "sig"}


KEY, JWK = make_key("k1")
OTHER, _ = make_key("k1")  # même identifiant, autre clé : signature invalide


class FakeIdp:
    def __init__(self):
        self.claims = {}
        self.key = KEY
        self.userinfo = None
        self.nonce = None
        self.token_requests = []
        self.keys = [JWK]
        self.kid = "k1"

    def id_token(self, client_id):
        now = int(time.time())
        payload = {
            "iss": ISSUER,
            "aud": client_id,
            "sub": "abc",
            "iat": now,
            "exp": now + 300,
            "nonce": self.nonce,
            **self.claims,
        }
        headers = {"kid": self.kid} if self.kid else {}
        return jwt.encode(payload, self.key, algorithm="RS256", headers=headers)

    def get(self, url, headers=None, timeout=None):
        if url.endswith("/.well-known/openid-configuration"):
            return httpx.Response(
                200,
                json={
                    "issuer": ISSUER,
                    "authorization_endpoint": f"{ISSUER}/authorize",
                    "token_endpoint": f"{ISSUER}/token",
                    "jwks_uri": f"{ISSUER}/jwks",
                    "userinfo_endpoint": f"{ISSUER}/userinfo",
                },
            )
        if url.endswith("/jwks"):
            return httpx.Response(200, json={"keys": self.keys})
        if url.endswith("/userinfo"):
            if isinstance(self.userinfo, str):
                return httpx.Response(
                    200, text=self.userinfo, headers={"content-type": "application/jwt"}
                )
            return httpx.Response(200, json=self.userinfo or {})
        return httpx.Response(404)

    def post(self, url, data=None, headers=None, timeout=None):
        self.token_requests.append(data)
        return httpx.Response(
            200, json={"id_token": self.id_token(data["client_id"]), "access_token": "at"}
        )


@pytest.fixture()
def idp(monkeypatch):
    import ipaddress

    from app.core import outbound
    from app.identity import sso

    fake = FakeIdp()

    def handle(request: httpx.Request) -> httpx.Response:
        # Le client sortant appelle l'adresse résolue : seul le chemin compte ici
        url = f"{ISSUER}{request.url.path}"
        if request.method == "POST":
            form = {k: v[0] for k, v in parse_qs(request.content.decode()).items()}
            return fake.post(url, data=form)
        return fake.get(url, headers=dict(request.headers))

    monkeypatch.setattr(sso, "TRANSPORT", httpx.MockTransport(handle))
    # Le faux fournisseur a une adresse publique (pas de résolution DNS en test)
    monkeypatch.setattr(
        outbound, "_addresses", lambda host: [ipaddress.ip_address("93.184.215.14")]
    )
    return fake


@pytest.fixture()
def provider(as_user, settings):
    """Un fournisseur actif, créé par l'administratrice."""
    settings.secret_key = "cle-de-test"

    def make(**over):
        sophie = as_user("Sophie Garnier")
        body = {
            "kind": "entra",
            "label": "Microsoft",
            "issuer": ISSUER,
            "client_id": "setline-app",
            "client_secret": "secret-du-client",
            "enabled": True,
            **over,
        }
        out = sophie.post("/api/admin/sso", json=body)
        assert out.status_code == 201, out.text
        sophie.post("/api/auth/logout")
        return out.json()["providers"][-1]

    return make


def login(client, idp, provider_id, claims, nonce_override=None):
    start = client.get(f"/api/auth/sso/{provider_id}/start", follow_redirects=False)
    assert start.status_code == 303
    query = parse_qs(urlparse(start.headers["location"]).query)
    assert query["code_challenge_method"] == ["S256"] and query["redirect_uri"][0].endswith(
        "/api/auth/sso/callback"
    )
    idp.nonce = nonce_override or query["nonce"][0]
    idp.claims = claims
    back = client.get(
        f"/api/auth/sso/callback?code=c0de&state={query['state'][0]}", follow_redirects=False
    )
    return back, query["state"][0]


def test_known_member_signs_in(anonymous, idp, provider):
    p = provider()
    assert [b["label"] for b in anonymous.get("/api/auth/sso").json()] == ["Microsoft"]
    back, _ = login(
        anonymous, idp, p["id"], {"preferred_username": "Julie.Bernard@demo.setline.fr"}
    )
    assert back.status_code == 303 and back.headers["location"].endswith("/#/?accueil")
    assert anonymous.get("/api/auth/me").json()["user"]["name"] == "Julie Bernard"
    # Le secret et le vérificateur PKCE partent à l'échange du code
    sent = idp.token_requests[-1]
    assert sent["client_secret"] == "secret-du-client" and len(sent["code_verifier"]) >= 43


def test_entra_without_email_claim_uses_preferred_username(anonymous, idp, provider):
    p = provider()
    back, _ = login(anonymous, idp, p["id"], {"preferred_username": "nadia.haddad@demo.setline.fr"})
    assert back.headers["location"].endswith("/#/?accueil")
    assert anonymous.get("/api/auth/me").json()["user"]["name"] == "Nadia Haddad"


def test_proconnect_signed_userinfo(anonymous, idp, provider):
    p = provider(kind="proconnect", label="ProConnect", scopes=None)
    now = int(time.time())
    idp.userinfo = jwt.encode(
        {
            "iss": ISSUER,
            "aud": "setline-app",
            "sub": "abc",
            "iat": now,
            "exp": now + 60,
            "email": "marc.lefevre@demo.setline.fr",
        },
        KEY,
        algorithm="RS256",
        headers={"kid": "k1"},
    )
    start = anonymous.get(f"/api/auth/sso/{p['id']}/start", follow_redirects=False)
    query = parse_qs(urlparse(start.headers["location"]).query)
    assert query["scope"] == ["openid email given_name usual_name"] and query["acr_values"]
    idp.nonce, idp.claims = query["nonce"][0], {}
    back = anonymous.get(
        f"/api/auth/sso/callback?code=c&state={query['state'][0]}", follow_redirects=False
    )
    assert back.headers["location"].endswith("/#/?accueil"), back.headers["location"]
    assert anonymous.get("/api/auth/me").json()["user"]["name"] == "Marc Lefèvre"


def test_unknown_person_is_refused_unless_auto_create(anonymous, idp, provider):
    p = provider()
    back, _ = login(anonymous, idp, p["id"], {"preferred_username": "inconnu@demo.setline.fr"})
    assert back.headers["location"].endswith("sso=inconnu")
    assert anonymous.get("/api/auth/me").status_code == 401


def test_auto_create_gives_default_rights_only(anonymous, idp, provider):
    p = provider(auto_create=True, allowed_domains="demo.setline.fr")
    back, _ = login(
        anonymous,
        idp,
        p["id"],
        {"preferred_username": "lea.nouvelle@demo.setline.fr", "name": "Léa Nouvelle"},
    )
    assert back.headers["location"].endswith("/#/?accueil")
    me = anonymous.get("/api/auth/me").json()
    assert me["user"]["name"] == "Léa Nouvelle" and me["is_member"] and not me["is_admin"]
    names = {x["name"] for x in anonymous.get("/api/projects").json()}
    assert "Portail citoyen" not in names  # restreint : pas de droit implicite
    other, _ = login(
        anonymous, idp, p["id"], {"sub": "pirate", "preferred_username": "pirate@ailleurs.com"}
    )
    assert other.headers["location"].endswith("sso=domaine")


def test_forged_tokens_are_refused(anonymous, idp, provider):
    p = provider()
    back, _ = login(
        anonymous, idp, p["id"], {"preferred_username": "julie.bernard@demo.setline.fr"}, "autre"
    )
    assert back.headers["location"].endswith("sso=erreur")  # nonce différent
    idp.key = OTHER
    back, _ = login(
        anonymous, idp, p["id"], {"preferred_username": "julie.bernard@demo.setline.fr"}
    )
    assert back.headers["location"].endswith("sso=erreur")  # signature invalide
    idp.key = KEY
    back, _ = login(
        anonymous,
        idp,
        p["id"],
        {"preferred_username": "julie.bernard@demo.setline.fr", "aud": "autre-appli"},
    )
    assert back.headers["location"].endswith("sso=erreur")  # audience
    assert anonymous.get("/api/auth/me").status_code == 401


def test_token_without_kid_needs_a_single_key(anonymous, idp, provider):
    """ADFS (1.0.2) : sans `kid`, le jeton n'est accepté que si le fournisseur n'a qu'une clé."""
    p = provider()
    idp.kid = None
    idp.keys = [JWK, make_key("k2")[1]]
    back, _ = login(
        anonymous, idp, p["id"], {"preferred_username": "julie.bernard@demo.setline.fr"}
    )
    assert back.headers["location"].endswith("sso=erreur")
    idp.keys = [JWK]
    back, _ = login(
        anonymous, idp, p["id"], {"preferred_username": "julie.bernard@demo.setline.fr"}
    )
    assert back.headers["location"].endswith("accueil")


def test_state_is_single_use(anonymous, idp, provider):
    p = provider()
    back, state = login(
        anonymous, idp, p["id"], {"preferred_username": "julie.bernard@demo.setline.fr"}
    )
    assert back.headers["location"].endswith("/#/?accueil")
    # Même navigateur, cookie de l'état rejoué (1.0.0) : refusé quand même, l'état a servi
    again = TestClient(anonymous.app).get(
        f"/api/auth/sso/callback?code=x&state={state}",
        headers={"cookie": f"setline_sso_state={state}"},
        follow_redirects=False,
    )
    assert again.headers["location"].endswith("sso=erreur")
    cancel = anonymous.get("/api/auth/sso/callback?error=access_denied", follow_redirects=False)
    assert cancel.headers["location"].endswith("sso=annule")


def test_disabled_provider_is_hidden(anonymous, idp, provider):
    p = provider(enabled=False)
    assert anonymous.get("/api/auth/sso").json() == []
    start = anonymous.get(f"/api/auth/sso/{p['id']}/start", follow_redirects=False)
    assert start.headers["location"].endswith("sso=indisponible")


def test_settings_admin_only_and_secret_hidden(as_user, settings, idp):
    for name in ("Julie Bernard", "Marc Lefèvre", "Karim Benali", "Paul Mercier"):
        assert as_user(name).get("/api/admin/sso").status_code == 403
    sophie = as_user("Sophie Garnier")
    body = {"kind": "oidc", "label": "Annuaire", "issuer": ISSUER, "client_id": "x"}
    refused = sophie.post("/api/admin/sso", json={**body, "client_secret": "s"})
    assert refused.status_code == 422 and "SETLINE_SECRET_KEY" in refused.json()["detail"]
    settings.secret_key = "k"
    lax = sophie.post("/api/admin/sso", json={**body, "auto_create": True})
    assert lax.status_code == 422 and "domaines" in lax.json()["detail"]
    out = sophie.post("/api/admin/sso", json={**body, "client_secret": "s3cr3t"}).json()
    assert "s3cr3t" not in str(out) and out["providers"][0]["has_secret"]
    assert out["redirect_uri"].endswith("/api/auth/sso/callback")
    pid = out["providers"][0]["id"]
    assert sophie.post(f"/api/admin/sso/{pid}/check").json()["ok"]
    assert sophie.delete(f"/api/admin/sso/{pid}").json()["providers"] == []


# --- Audit T-01 : identité liée au sujet, adresse vérifiée à la première liaison ---


def test_unverified_email_never_links_an_account(anonymous, idp, provider):
    """OpenID Connect générique : sans « email_verified », pas de liaison par l'adresse."""
    p = provider(kind="oidc", label="Annuaire")
    back, _ = login(anonymous, idp, p["id"], {"email": "julie.bernard@demo.setline.fr"})
    assert back.headers["location"].endswith("sso=non_verifie")
    ok, _ = login(
        anonymous, idp, p["id"], {"email": "julie.bernard@demo.setline.fr", "email_verified": True}
    )
    assert ok.headers["location"].endswith("/#/?accueil")
    # Entra : le claim « email » seul n'est pas une adresse vérifiée
    q = provider(kind="entra", label="Microsoft")
    entra, _ = login(anonymous, idp, q["id"], {"email": "marc.lefevre@demo.setline.fr"})
    assert entra.headers["location"].endswith("sso=non_verifie")


def test_the_subject_decides_once_linked(anonymous, idp, provider):
    p = provider()
    first, _ = login(
        anonymous, idp, p["id"], {"preferred_username": "julie.bernard@demo.setline.fr"}
    )
    assert first.headers["location"].endswith("/#/?accueil")
    anonymous.post("/api/auth/logout")
    # Même sujet, adresse changée chez le fournisseur : c'est toujours Julie
    again, _ = login(anonymous, idp, p["id"], {"preferred_username": "julie@autre.fr"})
    assert again.headers["location"].endswith("/#/?accueil")
    assert anonymous.get("/api/auth/me").json()["user"]["name"] == "Julie Bernard"
    anonymous.post("/api/auth/logout")
    # Un autre compte du fournisseur (autre sujet) avec l'adresse de Julie : refusé
    intruder, _ = login(
        anonymous,
        idp,
        p["id"],
        {"sub": "autre-sujet", "preferred_username": "julie.bernard@demo.setline.fr"},
    )
    assert intruder.headers["location"].endswith("sso=deja_lie")


def test_required_sso_blocks_email_links_except_bypass(
    anonymous, idp, provider, settings, monkeypatch
):
    """Connexion unique obligatoire : plus de lien par courriel, sauf démonstration ou recette."""
    from app.identity import account

    issued = []
    real = account.login_link
    monkeypatch.setattr(account, "login_link", lambda *a: issued.append(1) or real(*a))
    provider(required=True, allowed_domains="demo.setline.fr")
    email = {"email": "julie.bernard@demo.setline.fr"}
    settings.demo_login, settings.sso_bypass = False, False
    assert anonymous.post("/api/auth/login", json=email).status_code == 200
    assert issued == []  # même réponse, mais aucun lien émis
    settings.sso_bypass = True  # recette, tests
    anonymous.post("/api/auth/login", json=email)
    assert issued == [1]
    settings.demo_login, settings.sso_bypass = True, False  # démonstration
    assert anonymous.post("/api/auth/login", json=email).json()["link"]
    # Une adresse hors des domaines concernés (invité, prestataire) garde son lien
    settings.demo_login = False
    anonymous.post("/api/auth/login", json={"email": "paul.mercier@azur-conseil.fr"})
    assert len(issued) == 3


def test_issuer_on_cloud_metadata_is_refused(as_user, settings, idp, monkeypatch):
    """T-07 : l'adresse du fournisseur ne peut pas viser les métadonnées de l'hébergeur."""
    import ipaddress

    from app.core import outbound

    monkeypatch.setattr(
        outbound, "_addresses", lambda host: [ipaddress.ip_address("169.254.169.254")]
    )
    settings.secret_key = "cle-de-test"
    sophie = as_user("Sophie Garnier")
    body = {"kind": "oidc", "label": "Piège", "issuer": "https://piege.exemple", "client_id": "x"}
    refused = sophie.post("/api/admin/sso", json=body)
    assert refused.status_code == 422 and "réservée" in refused.json()["detail"]


# --- Verrous entre organisations ---


def _account_elsewhere(db, email: str, name: str):
    """Un compte qui existe déjà, membre d'une autre organisation seulement."""
    from app.models import AccountType, Membership, Tenant, User

    with db() as s:
        other = Tenant(name="Organisation voisine")
        user = User(email=email, name=name)
        s.add_all([other, user])
        s.flush()
        s.add(Membership(tenant_id=other.id, user_id=user.id, account_type=AccountType.member))
        s.commit()
        return other.id, user.id


def test_auto_create_never_attaches_an_existing_account(anonymous, idp, provider, db):
    """Le fournisseur d'une organisation ne prouve pas l'adresse : un compte qui existe déjà
    ailleurs n'y est pas rattaché par la création à la volée."""
    from app.models import Membership, Tenant

    _, user_id = _account_elsewhere(db, "voisine@demo.setline.fr", "Voisine Existante")
    p = provider(auto_create=True, allowed_domains="demo.setline.fr")
    back, _ = login(anonymous, idp, p["id"], {"preferred_username": "voisine@demo.setline.fr"})
    assert back.headers["location"].endswith("sso=inconnu")
    assert anonymous.get("/api/auth/me").status_code == 401
    with db() as s:
        demo = s.query(Tenant).filter(Tenant.is_demo).one()
        assert (
            s.query(Membership).filter_by(tenant_id=demo.id, user_id=user_id).one_or_none() is None
        )


def test_single_sign_on_session_does_not_switch_organisation(anonymous, idp, provider, db):
    """Une session ouverte par connexion unique ne passe pas dans une autre organisation :
    celle-ci demande sa propre connexion."""
    from app.models import AccountType, Membership, Tenant, User

    with db() as s:
        other = Tenant(name="Organisation voisine")
        s.add(other)
        s.flush()
        julie = s.query(User).filter(User.name == "Julie Bernard").one()
        s.add(Membership(tenant_id=other.id, user_id=julie.id, account_type=AccountType.member))
        s.commit()
        other_id = other.id
    p = provider()
    claims = {"preferred_username": "julie.bernard@demo.setline.fr"}
    back, _ = login(anonymous, idp, p["id"], claims)
    assert back.headers["location"].endswith("/#/?accueil")
    moved = anonymous.post("/api/auth/organisation", json={"tenant_id": str(other_id)})
    assert moved.status_code == 403, moved.text
    assert anonymous.get("/api/auth/me").json()["tenant"] == "Commune de démonstration"


def test_state_from_another_browser_is_refused(anonymous, idp, provider):
    """Test d'intrusion 0.8.1, F4 (1.0.0) : une adresse de retour volée à une connexion démarrée
    ailleurs, ouverte par un navigateur qui n'a pas démarré la connexion, ne connecte personne."""
    p = provider()
    start = anonymous.get(f"/api/auth/sso/{p['id']}/start", follow_redirects=False)
    assert "setline_sso_state" in start.headers["set-cookie"]
    query = parse_qs(urlparse(start.headers["location"]).query)
    idp.nonce, idp.claims = (
        query["nonce"][0],
        {"preferred_username": "nadia.haddad@demo.setline.fr"},
    )
    anonymous.cookies.clear()  # la victime : un autre navigateur
    back = anonymous.get(
        f"/api/auth/sso/callback?code=c&state={query['state'][0]}", follow_redirects=False
    )
    assert back.headers["location"].endswith("sso=erreur")
    assert anonymous.get("/api/auth/me").status_code == 401
