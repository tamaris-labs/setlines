"""Décision rejouable (étape 4) : instantané figé à la validation, relu face à aujourd'hui."""


def ids(view):
    return {p["name"]: p["id"] for p in view["projects"]}


def test_a_decision_is_frozen_and_replayed(client):
    view = client.get("/api/peak").json()
    names = ids(view)
    target = names["Réservation des repas en ligne"]
    order = [target] + [p["id"] for p in view["projects"] if p["id"] != target]
    options = [
        {"name": "Repas en ligne en tête", "text": "gagne 9 semaines", "chosen": True},
        {"name": "Statu quo", "text": "rien ne bouge", "chosen": False},
    ]
    body = {"order": order, "actions": {}, "reason": "Les repas d'abord"}
    sent = client.post(
        "/api/peak/validate", json={**body, "name": "Repas en ligne en tête", "options": options}
    )
    assert sent.status_code == 200, sent.text
    decisions = client.get("/api/peak/decisions").json()
    latest = decisions[0]
    assert latest["name"] == "Repas en ligne en tête" and latest["replayable"]
    assert latest["reason"] == "Les repas d'abord"
    # Juste après : tout tient, rien n'a changé
    out = client.get(f"/api/peak/decisions/{latest['id']}").json()
    assert out["then"]["complete"] and len(out["then"]["options"]) == 2
    assert out["then"]["hypotheses"] and out["now"]["hypotheses"]
    known = [r for r in out["rows"] if r["verdict"] not in ("hidden", "new", "unknown")]
    assert known and all(r["verdict"] == "held" for r in known)
    assert "tiennent la date prévue" in out["sentence"]
    # Un arbitrage suivant arrête un projet : la relecture le dit, sans réécrire la décision
    stop = names["Plan mercredi"]
    client.post("/api/peak/validate", json={"order": [], "actions": {stop: {"action": "stop"}}})
    again = client.get(f"/api/peak/decisions/{latest['id']}").json()
    row = next(r for r in again["rows"] if r["name"] == "Plan mercredi")
    assert row["verdict"] == "stopped"
    assert any(c["tag"] == "Décision" for c in again["changes"])
    assert any("Plan mercredi" in c["text"] for c in again["changes"])
    assert again["decision"]["name"] == "Repas en ligne en tête"


def test_replay_reevaluates_rights(as_user):
    """Un projet invisible pour la personne reste « non visible », sans date."""
    marc = as_user("Marc Lefèvre")
    decision = marc.get("/api/peak/decisions").json()[-1]
    out = marc.get(f"/api/peak/decisions/{decision['id']}").json()
    hidden = [r for r in out["rows"] if r["verdict"] == "hidden"]
    assert hidden and all(r["then_end"] is None and r["id"] is None for r in hidden)
    assert all(r["name"] == "Projet non visible" for r in hidden)


def test_later_decision_counted_when_clock_goes_back(client, db):
    """Horloge recalée en arrière (exécuteur WSL) : l'arbitrage suivant reste « postérieur »."""
    import uuid
    from datetime import UTC, datetime, timedelta

    from sqlalchemy import update

    from app.models import Baseline

    view = client.get("/api/peak").json()
    order = [p["id"] for p in view["projects"]]
    sent = client.post("/api/peak/validate", json={"order": order, "actions": {}, "name": "Avant"})
    assert sent.status_code == 200, sent.text
    first = client.get("/api/peak/decisions").json()[0]
    # L'arbitrage déjà validé paraît dater d'une heure plus tard que l'horloge actuelle
    with db() as session:
        session.execute(
            update(Baseline)
            .where(Baseline.id == uuid.UUID(first["id"]))
            .values(created_at=datetime.now(UTC) + timedelta(hours=1))
        )
        session.commit()
    client.post("/api/peak/validate", json={"order": order, "actions": {}, "name": "Après"})
    decisions = client.get("/api/peak/decisions").json()
    assert [d["name"] for d in decisions[:2]] == ["Après", "Avant"]
    again = client.get(f"/api/peak/decisions/{first['id']}").json()
    assert any(c["tag"] == "Décision" for c in again["changes"])


def test_a_decision_replays_in_english(client):
    """Contre-vérification 0.2.1 : relue en anglais, la décision ne garde aucun texte français
    (hypothèses du jour de la décision, étiquettes, phrase d'écart)."""
    view = client.get("/api/peak").json()
    order = [p["id"] for p in view["projects"]]
    sent = client.post(
        "/api/peak/validate",
        json={"order": order, "actions": {}, "reason": "Ordre courant", "name": "Ordre courant"},
    )
    assert sent.status_code == 200, sent.text
    latest = client.get("/api/peak/decisions").json()[0]
    out = client.get(f"/api/peak/decisions/{latest['id']}", headers={"X-Setline-Lang": "en"}).json()
    french = ("projet", "Sur les", "Conflits", "Capacité", "Réserve", "dépendance")
    assert out["sentence"].startswith(("Of the", "No project")), out["sentence"]
    for h in out["then"]["hypotheses"] + out["now"]["hypotheses"]:
        assert not any(w in h["text"] for w in french), h["text"]
    for c in out["changes"]:
        assert c["tag"] in ("Assumption", "Decision", "New", "Project"), c
    # En français, rien ne change
    fr = client.get(f"/api/peak/decisions/{latest['id']}").json()
    assert fr["sentence"].startswith(("Sur les", "Aucun projet"))
