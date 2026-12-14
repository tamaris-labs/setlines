"""Plafond du corps des requêtes (1.0.0 ; test d'intrusion 0.8.1, M2) : un gros corps JSON est
refusé avant toute lecture, même sans compte ; un envoi de fichiers garde son plafond propre."""

from app.core.bodylimit import BODY_MAX_MB


def test_big_json_body_is_refused_before_login(anonymous):
    big = b'{"email": "' + b"a" * (BODY_MAX_MB * 1024 * 1024) + b'"}'
    out = anonymous.post(
        "/api/auth/login", content=big, headers={"content-type": "application/json"}
    )
    assert out.status_code == 413
    assert out.json()["code"] == "file.too_large"


def test_small_bodies_and_uploads_still_pass(anonymous, as_user):
    assert anonymous.post("/api/auth/login", json={"email": "x@exemple.fr"}).status_code != 413
    sophie = as_user("Sophie Garnier")
    project = sophie.get("/api/projects").json()[0]
    # Un dépôt de 9 Mo (au-delà du plafond JSON) n'est pas refusé par le plafond général
    files = {"file": ("note.txt", b"x" * (9 * 1024 * 1024), "text/plain")}
    out = sophie.post(f"/api/projects/{project['id']}/files", files=files)
    assert out.status_code != 413 or "25" in out.text


def test_cookie_write_from_another_site_is_refused(as_user):
    """Contrôle d'origine (1.0.0 ; intrusion 0.8.1, F3) : une écriture par cookie venue d'un
    autre site (même domaine enregistrable compris) est refusée ; la même depuis l'interface
    passe, comme une écriture sans en-tête d'origine (client hors navigateur)."""
    sophie = as_user("Sophie Garnier")
    body = {"name": "Origine contrôlée"}
    other = sophie.post(
        "/api/zz-origine", json=body, headers={"origin": "https://demo.setlines.fr"}
    )
    assert other.status_code == 403 and other.json()["code"] == "core.origin"
    fetch = sophie.post("/api/zz-origine", json=body, headers={"sec-fetch-site": "same-site"})
    assert fetch.status_code == 403
    same = sophie.post("/api/zz-origine", json=body, headers={"origin": "http://testserver"})
    assert same.status_code == 404  # passée jusqu'au routage
    assert sophie.get("/api/me", headers={"origin": "https://demo.setlines.fr"}).status_code != 403


def test_link_login_form_posts_with_null_origin(as_user):
    """1.0.1 : la page de connexion par lien (`Referrer-Policy: no-referrer`) poste son formulaire
    avec `Origin: null` ; un ancien cookie de Setlines ne doit pas bloquer la connexion. Une
    origine « null » venue d'un autre site reste refusée."""
    sophie = as_user("Sophie Garnier")
    body = {"name": "Origine nulle"}
    same = {"origin": "null", "sec-fetch-site": "same-origin"}
    assert sophie.post("/api/zz-origine", json=body, headers=same).status_code == 404
    other = {"origin": "null", "sec-fetch-site": "cross-site"}
    assert sophie.post("/api/zz-origine", json=body, headers=other).status_code == 403
