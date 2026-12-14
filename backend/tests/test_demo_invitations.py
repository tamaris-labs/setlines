"""Démonstration sur invitation et limite de questions par jour (rc.14)."""

import hashlib
import os
import re
import subprocess
from pathlib import Path

import pytest
from conftest import needs_pro

from app.ai.providers import Reply
from app.ai.routes import get_provider
from app.core.config import Settings, get_settings
from app.main import app

TOKEN = "jeton-du-testeur-camille-0123456789"
DIGEST = hashlib.sha256(TOKEN.encode()).hexdigest()


class Always:
    name = "fake"

    def complete(self, system, messages, tools):
        return Reply([{"type": "text", "text": "Réponse"}])


def use(**extra):
    on = Settings(
        database_url="sqlite+pysqlite:///:memory:",
        seed_demo=False,
        demo_login=True,
        ai_provider="openai",
        ai_base_url="http://localhost:11434/v1",
        **extra,
    )
    app.dependency_overrides[get_settings] = lambda: on
    return on


@pytest.fixture()
def demo(anonymous):
    yield anonymous
    app.dependency_overrides.pop(get_provider, None)


def login_as(c, name):
    personas = c.get("/api/auth/personas").json()
    user_id = next(p["user"]["id"] for p in personas if p["user"]["name"] == name)
    assert c.post("/api/auth/demo", json={"user_id": user_id}).status_code == 200
    return c


def test_invitation_link_opens_the_assistant(demo):
    use(demo_invites=f"Camille:{DIGEST}")
    c = login_as(demo, "Julie Bernard")
    status = c.get("/api/ai/status").json()
    assert status["reserved"] is True and status["enabled"] is False
    assert status["reserved_cause"] == "no_link"
    assert c.get("/api/ai/experts").json() == []
    assert c.post("/api/ai/ask", json={"question": "x"}).status_code == 403
    bad = c.get("/api/demo/invitation/faux", follow_redirects=False)
    assert "invitation=invalide" in bad.headers["location"] and "setline_invite" not in bad.cookies
    ok = c.get(f"/api/demo/invitation/{TOKEN}", follow_redirects=False)
    assert ok.status_code == 303 and "invitation=ok" in ok.headers["location"]
    app.dependency_overrides[get_provider] = lambda: Always()
    assert c.get("/api/ai/status").json()["reserved"] is False
    assert c.post("/api/ai/ask", json={"question": "x"}).status_code == 200


def test_whole_demo_can_be_reserved(demo):
    use(demo_invites=f"Camille:{DIGEST}", demo_invite_all=True)
    assert demo.get("/api/auth/personas").status_code == 403
    demo.get(f"/api/demo/invitation/{TOKEN}", follow_redirects=False)
    assert demo.get("/api/auth/personas").status_code == 200


def test_without_invitations_nothing_changes(demo):
    use()
    c = login_as(demo, "Julie Bernard")
    assert c.get("/api/ai/status").json()["reserved"] is False
    assert c.get("/api/demo/invitation/x", follow_redirects=False).status_code == 303


def test_daily_limit_counts_per_tester_across_personas(demo):
    use(demo_invites=f"Camille:{DIGEST}", ai_daily_questions=2)
    demo.get(f"/api/demo/invitation/{TOKEN}", follow_redirects=False)
    app.dependency_overrides[get_provider] = lambda: Always()
    julie = login_as(demo, "Julie Bernard")
    assert julie.get("/api/ai/status").json()["questions_left"] == 2
    assert julie.post("/api/ai/ask", json={"question": "un"}).status_code == 200
    # Changer de profil ne remet pas le compteur à zéro : c'est le même testeur
    sophie = login_as(demo, "Sophie Garnier")
    assert sophie.post("/api/ai/ask", json={"question": "deux"}).status_code == 200
    assert sophie.get("/api/ai/status").json()["questions_left"] == 0
    refused = sophie.post("/api/ai/ask", json={"question": "trois"})
    assert refused.status_code == 429 and "2 questions" in refused.json()["detail"]


def test_daily_limit_per_person_outside_invitations(demo):
    use(ai_daily_questions=1)
    app.dependency_overrides[get_provider] = lambda: Always()
    julie = login_as(demo, "Julie Bernard")
    assert julie.post("/api/ai/ask", json={"question": "un"}).status_code == 200
    assert julie.post("/api/ai/ask", json={"question": "deux"}).status_code == 429
    paul = login_as(demo, "Paul Mercier")
    assert paul.post("/api/ai/ask", json={"question": "un"}).status_code == 200


JULIE = "julie.bernard@demo.setline.fr"


def test_whole_demo_reserved_closes_login_links_and_sessions(demo):
    use(demo_invites=f"Camille:{DIGEST}", demo_invite_all=True)
    refused = demo.post("/api/auth/login", json={"email": JULIE})
    assert refused.status_code == 403 and "invitation" in refused.json()["detail"]

    demo.cookies.set("setline_invite", TOKEN)
    link = demo.post("/api/auth/login", json={"email": JULIE}).json()["link"]
    from conftest import open_link

    # Le lien seul n'ouvre rien, et il n'est pas consommé
    demo.cookies.delete("setline_invite")
    bare = open_link(demo, link)
    assert "connexion" in bare.headers["location"] and "setline_session" not in bare.cookies

    demo.cookies.set("setline_invite", TOKEN)
    assert open_link(demo, link).cookies.get("setline_session")
    assert demo.get("/api/auth/me").status_code == 200

    # Une session ne survit pas à l'invitation retirée
    demo.cookies.delete("setline_invite")
    assert demo.get("/api/auth/me").status_code == 401


def test_login_stays_open_when_only_the_assistant_is_reserved(demo):
    use(demo_invites=f"Camille:{DIGEST}")
    assert demo.post("/api/auth/login", json={"email": JULIE}).json()["link"]


SCRIPT = Path(__file__).parents[2] / "deploy" / "ovh" / "invitation-demo.sh"


@pytest.mark.skipif(os.name == "nt" or not SCRIPT.exists(), reason="script bash du serveur")
@pytest.mark.parametrize("locale", ["C.UTF-8", "C"])
def test_invitation_script_works_whatever_the_locale(locale):
    env = {**os.environ, "LC_ALL": locale}
    done = subprocess.run(
        ["bash", str(SCRIPT), "Élodie"], env=env, capture_output=True, text=True, encoding="utf-8"
    )
    assert done.returncode == 0, done.stderr
    token = re.search(r"/api/demo/invitation/([0-9a-f]+)", done.stdout).group(1)
    assert f"Élodie:{hashlib.sha256(token.encode()).hexdigest()}" in done.stdout

    for bad in ("", "Camille,Paul", "Camille:x", "Camille Paul", "Ca$mille", "x" * 41):
        refused = subprocess.run(["bash", str(SCRIPT), bad], env=env, capture_output=True)
        assert refused.returncode == 2


def test_the_link_keeps_its_language_up_to_the_demo(demo):
    """Lien venu du site anglais (rc.20) : la démo s'ouvre en anglais (constat du 3 novembre)."""
    use(demo_invites=f"Camille:{DIGEST}")
    en = demo.get(f"/api/demo/invitation/{TOKEN}?lang=en", follow_redirects=False)
    assert en.status_code == 303 and "/?lang=en#/connexion?invitation=ok" in en.headers["location"]
    plain = demo.get(f"/api/demo/invitation/{TOKEN}", follow_redirects=False)
    assert "lang=" not in plain.headers["location"]
    odd = demo.get(f"/api/demo/invitation/{TOKEN}?lang=xx", follow_redirects=False)
    assert "lang=" not in odd.headers["location"]


@needs_pro
def test_apply_is_closed_like_ask(demo):
    """B-08 (rc.25) : /api/ai/apply refusé quand l'assistant est réservé (403) ou sans
    fournisseur (409), comme /ask."""
    use(demo_invites=f"Camille:{DIGEST}")
    c = login_as(demo, "Julie Bernard")
    body = {"items": [{"kind": "plan_update_task", "args": {}}]}
    app.dependency_overrides[get_provider] = lambda: Always()
    assert c.post("/api/ai/apply", json=body).status_code == 403
    c.get(f"/api/demo/invitation/{TOKEN}", follow_redirects=False)
    assert c.post("/api/ai/apply", json=body).status_code == 200
    app.dependency_overrides[get_provider] = lambda: None
    assert c.post("/api/ai/apply", json=body).status_code == 409
