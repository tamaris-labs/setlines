"""Données d'un essai par son administrateur (0.2.5) : charger, repartir de zéro, recharger."""

from conftest import link_login
from test_platform import new_org

URL = "/api/admin/trial-data"


def _trial(operator, name="Essai Remise", email="remise@exemple.fr", **extra):
    out = new_org(operator, name=name, admin_email=email, **extra)
    assert out.status_code == 201, out.text
    return out.json()["tenant"], link_login(out.json()["link"])


def test_admin_of_a_trial_loads_resets_and_reloads(operator, db):
    import uuid

    from sqlalchemy import select

    from app.models import ActivityLog

    t, claire = _trial(operator, days=30)
    tid = uuid.UUID(t["id"])
    state = claire.get(URL).json()
    assert state["applicable"] and state["empty"] and state["sample_dataset"] is None
    assert {d["id"] for d in state["datasets"]} >= {"commune", "service", "entreprise"}
    loaded = claire.post(f"{URL}/load", json={"dataset": "service"})
    assert loaded.status_code == 200, loaded.text
    assert loaded.json()["sample_dataset"] == "service" and not loaded.json()["empty"]
    assert claire.get("/api/projects").json()
    # Pas de jeu par-dessus des données : il faut repartir de zéro
    assert claire.post(f"{URL}/load", json={"dataset": "commune"}).status_code == 409
    wrong = claire.post(f"{URL}/reset", json={"confirm_name": "autre", "dataset": None})
    assert wrong.status_code == 422
    # Repartir de zéro en rechargeant un autre jeu
    body = {"confirm_name": "Essai Remise", "dataset": "commune"}
    reloaded = claire.post(f"{URL}/reset", json=body)
    assert reloaded.status_code == 200, reloaded.text
    assert reloaded.json()["sample_dataset"] == "commune"
    # Repartir de zéro sans jeu : vide, l'administratrice reste
    empty = claire.post(f"{URL}/reset", json={"confirm_name": "Essai Remise"})
    assert empty.status_code == 200, empty.text
    assert empty.json()["empty"] and empty.json()["sample_dataset"] is None
    assert claire.get("/api/projects").json() == []
    assert claire.get("/api/auth/me").json()["is_admin"]
    with db() as s:
        summaries = list(s.scalars(select(ActivityLog.summary).where(ActivityLog.tenant_id == tid)))
    assert any("remise à zéro" in x for x in summaries)
    assert "Organisation remise à zéro (jeu retiré : Commune)" in summaries


def test_a_real_organisation_cannot_be_reset(operator):
    """Sans échéance ni mode évaluation : une vraie organisation, rien à proposer."""
    _, claire = _trial(operator, name="Vraie Orga", email="vraie@exemple.fr")
    assert claire.get(URL).json()["applicable"] is False
    assert claire.post(f"{URL}/load", json={"dataset": "service"}).status_code == 404
    reset = claire.post(f"{URL}/reset", json={"confirm_name": "Vraie Orga"})
    assert reset.status_code == 404


def test_evaluation_install_is_a_trial(operator, settings):
    settings.env = "evaluation"
    _, claire = _trial(operator, name="Kit Essai", email="kit@exemple.fr")
    assert claire.get(URL).json()["applicable"] is True


def test_trial_box_opens_sample_data_without_an_end_date(operator, db):
    """Case « organisation d'essai » de la console (0.2.6) : indépendante de la date de fin, elle
    ouvre le chargement et la remise à zéro ; décochée, plus rien ; jamais pour une
    démonstration."""
    t, claire = _trial(operator, name="Essai Sans Fin", email="sansfin@exemple.fr")
    assert t["is_trial"] is False and claire.get(URL).json()["applicable"] is False
    on = operator.put(f"/api/platform/tenants/{t['id']}/trial", json={"trial": True})
    assert on.status_code == 200 and on.json()["is_trial"] and on.json()["expires_at"] is None
    assert claire.get(URL).json()["applicable"] is True
    assert claire.post(f"{URL}/load", json={"dataset": "service"}).status_code == 200
    off = operator.put(f"/api/platform/tenants/{t['id']}/trial", json={"trial": False})
    assert off.status_code == 200 and not off.json()["is_trial"]
    assert claire.get(URL).json()["applicable"] is False
    # Cochée dès la création
    t2, _ = _trial(operator, name="Essai Coché", email="coche@exemple.fr", trial=True)
    assert t2["is_trial"] is True
    demo = next(x for x in operator.get("/api/platform/tenants").json() if x["is_demo"])
    refused = operator.put(f"/api/platform/tenants/{demo['id']}/trial", json={"trial": True})
    assert refused.status_code == 409
