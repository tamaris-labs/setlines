"""Démonstration sur demande (rc.19) : liens signés, état partagé, visites. Le formulaire du
site, les contacts et la console sont dans la Console Setlines depuis la rc.22 (lot CF)."""

from datetime import UTC, datetime, timedelta

import pytest

from app.identity.demo_access import link_of, make_token, new_link_id, read_state, write_state
from app.models import DemoVisit

SECRET = "secret-partage-de-la-demonstration-0123456789"


@pytest.fixture()
def shared(settings, tmp_path):
    settings.demo_link_secret = SECRET
    settings.demo_state_file = str(tmp_path / "partage" / "etat.json")
    settings.demo_link_url = "https://demo.example"
    return settings


def token(settings, days=30, link=None):
    return make_token(settings, link or new_link_id(), datetime.now(UTC) + timedelta(days=days))


def persona(c, name):
    personas = c.get("/api/auth/personas")
    assert personas.status_code == 200, personas.text
    return next(p["user"]["id"] for p in personas.json() if p["user"]["name"] == name)


# --- Liens signés (lot SG) ---


def test_a_signed_link_is_checked_offline(shared):
    link = new_link_id()
    good = token(shared, link=link)
    assert link_of(shared, good) == link
    assert link_of(shared, good[:-2] + "xx") is None  # signature altérée
    assert link_of(shared, token(shared, days=-1)) is None  # expiré
    other = shared.model_copy(update={"demo_link_secret": "un-autre-secret"})
    assert link_of(other, good) is None
    write_state(shared, True, [link])
    assert link_of(shared, good) is None  # révoqué par la console
    assert link_of(shared, None) is None and link_of(shared, "a.b.c") is None


def test_the_demo_is_closed_without_a_link_even_without_ai(anonymous, shared):
    """Constat du 3 novembre : la fermeture ne dépend plus de l'assistant."""
    assert anonymous.get("/api/auth/personas").status_code == 403
    assert anonymous.post("/api/auth/login", json={"email": "x@y.fr"}).status_code == 403
    opened = anonymous.get(f"/api/demo/invitation/{token(shared)}", follow_redirects=False)
    assert opened.status_code == 303 and "invitation=ok" in opened.headers["location"]
    assert anonymous.get("/api/auth/personas").status_code == 200


def test_without_secret_the_demo_stays_open(anonymous, settings):
    settings.demo_link_secret = ""
    assert anonymous.get("/api/auth/personas").status_code == 200


def test_a_revoked_link_closes_the_demo_again(anonymous, shared):
    link = new_link_id()
    anonymous.get(f"/api/demo/invitation/{token(shared, link=link)}", follow_redirects=False)
    assert anonymous.get("/api/auth/personas").status_code == 200
    write_state(shared, True, [link])
    assert anonymous.get("/api/auth/personas").status_code == 403


def test_the_console_switch_closes_the_assistant(anonymous, shared, db):
    anonymous.get(f"/api/demo/invitation/{token(shared)}", follow_redirects=False)
    user = persona(anonymous, "Julie Bernard")
    assert anonymous.post("/api/auth/demo", json={"user_id": user}).status_code == 200
    assert anonymous.get("/api/ai/status").json()["reserved"] is False
    assert anonymous.get("/api/ai/status").json()["reserved_cause"] is None
    write_state(shared, False, [])
    assert read_state(shared).ai is False
    closed = anonymous.get("/api/ai/status").json()
    assert closed["reserved"] is True
    # Cause distincte (rc.25, B-13) : lien valable, assistant coupé depuis la console
    assert closed["reserved_cause"] == "link_closed"
    # L'autre cause, « sans lien personnel », est dans test_demo_invitations.py


def test_visits_count_the_link_and_the_profiles_not_what_is_done(anonymous, shared, db):
    link = new_link_id()
    anonymous.get(f"/api/demo/invitation/{token(shared, link=link)}", follow_redirects=False)
    for name in ("Julie Bernard", "Karim Benali", "Julie Bernard"):
        anonymous.post("/api/auth/demo", json={"user_id": persona(anonymous, name)})
    with db() as s:
        rows = {v.profile: v.count for v in s.query(DemoVisit).filter_by(link_id=link)}
    assert rows == {"lien": 1, "Julie Bernard": 2, "Karim Benali": 1}


def test_the_old_contact_routes_are_gone(operator):
    """Lot CF‑2 : les contacts, l'assistant et les liens d'audit se pilotent depuis la Console
    Setlines ; l'essai ne les sert plus."""
    for method, path in (
        ("get", "/api/platform/contacts"),
        ("put", "/api/platform/demo-settings"),
        ("get", "/api/platform/audit-links"),
        ("post", "/api/public/contact"),
    ):
        assert getattr(operator, method)(path).status_code in (404, 405), (method, path)


# --- rc.23 : retours rattachés au lien (#196), modèle choisi depuis la console (#199) ---


def test_a_feedback_keeps_the_link_of_the_session(anonymous, shared, db):
    import uuid

    from app.models import Feedback

    link = new_link_id()
    anonymous.get(f"/api/demo/invitation/{token(shared, link=link)}", follow_redirects=False)
    anonymous.post("/api/auth/demo", json={"user_id": persona(anonymous, "Julie Bernard")})
    sent = anonymous.post(
        "/api/feedback",
        json={"kind": "idea", "title": "Un export", "message": "Pouvoir exporter le planning"},
    )
    assert sent.status_code == 201, sent.text
    with db() as s:
        row = s.get(Feedback, uuid.UUID(sent.json()["id"]))
        assert row.link_id == link and row.author == "Julie Bernard"


def test_the_console_chooses_the_model_of_the_assistant(shared):
    from app.identity.demo_access import DEMO_MODELS, demo_model

    assert demo_model(shared) is None
    write_state(shared, True, [], model="claude-haiku-5-5")
    assert demo_model(shared) == "claude-haiku-5-5"
    write_state(shared, True, [], model="modele-inconnu")
    assert demo_model(shared) is None
    assert "claude-sonnet-5-5" in DEMO_MODELS


def test_the_assistant_of_the_demo_only_uses_the_chosen_model(shared):
    """L'état est partagé avec l'essai : seule la démonstration applique le modèle choisi."""
    from app.ai.settings import _demo_model

    write_state(shared, True, [], model="claude-haiku-5-5")
    shared.demo_login = False
    assert _demo_model(shared) is None
    shared.demo_login = True
    assert _demo_model(shared) == "claude-haiku-5-5"
