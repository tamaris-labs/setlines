"""Demande d'investissement (0.8.2, gouvernance d'entreprise, choix A du 05/12) : un arbitrage
adressé au comité d'investissement, trois options fixes, le montant demandé, rendu en séance et
inscrit au registre ; montant retiré pour qui ne voit pas ceux du projet.

Routes citées : POST /api/projects/{project_id}/arbitrations (`kind`, `amount`),
GET /api/projects/{project_id}/arbitrations, POST /api/committees,
POST /api/committees/{committee_id}/arbitrations/{request_id}/answer.
"""

from test_rights_bodies import ask
from test_rights_compliance import pid

from app.governance.pending import PendingDecision, pending_text

INV = "Comité d'investissement"
NOBODY = "00000000-0000-0000-0000-000000000001"
PROFILES = ("Sophie Garnier", "Marc Lefèvre", "Julie Bernard", "Nadia Haddad", "Karim Benali")


def _enable(sophie):
    out = sophie.put("/api/admin/bodies", json={"enabled": True, "bodies": [{"name": INV}]})
    assert out.status_code == 200, out.text
    return out.json()["bodies"][0]["id"]


def test_an_investment_request_goes_to_the_committee_with_its_amount(as_user):
    body_id = _enable(as_user("Sophie Garnier"))
    julie = as_user("Julie Bernard")
    m365 = pid(julie, "Messagerie et agendas")
    # Sans montant : refusé
    assert ask(julie, m365, body_id=body_id, kind="investment").status_code == 422
    made = ask(julie, m365, body_id=body_id, kind="investment", amount=450000)
    assert made.status_code == 201, made.text
    r = made.json()
    assert r["kind"] == "investment" and r["amount"] == 450000
    # Les options sont fixées par le serveur, quelles que soient celles envoyées
    assert [o["label"] for o in r["options"]] == ["Engager", "Différer", "Refuser"]
    # Un arbitrage ordinaire ne porte pas de montant
    other = ask(julie, m365, body_id=body_id, amount=12).json()
    assert other["kind"] == "decision" and other["amount"] is None

    sophie = as_user("Sophie Garnier")
    session = {"title": "Comité", "held_on": "2026-12-02", "project_ids": [m365]}
    held = sophie.post("/api/committees", json={**session, "body_id": body_id}).json()
    line = next(x for x in held["lines"] if x["id"] == m365)
    pending = next(p for p in line["pending"] if p["id"] == r["id"])
    assert pending["investment"] and pending["amount"] == 450000
    url = f"/api/committees/{held['id']}/arbitrations/{r['id']}/answer"
    assert sophie.post(url, json={"option": 0, "answer": "Engagé."}).status_code == 200
    register = sophie.get(f"/api/projects/{m365}/decisions").json()
    decided = [d["text"] for d in register if d["text"].startswith(f"Décision du {INV} du ")]
    assert any("Engager" in text for text in decided)


def test_investment_amount_by_profile(as_user):
    """Le montant suit les droits sur les montants du projet : retiré pour qui ne les voit pas,
    à la lecture comme au dossier ; et qui ne les voit pas ne demande pas d'investissement."""
    body_id = _enable(as_user("Sophie Garnier"))
    julie = as_user("Julie Bernard")
    m365 = pid(julie, "Messagerie et agendas")
    assert ask(julie, m365, body_id=body_id, kind="investment", amount=450000).status_code == 201
    for name in PROFILES:
        c = as_user(name)
        project = c.get(f"/api/projects/{m365}")
        if project.status_code != 200:
            assert project.status_code == 404, name  # prestataire : introuvable
            assert c.get(f"/api/projects/{m365}/arbitrations").status_code == 404, name
            continue
        sees = project.json()["access"]["can_see_amounts"]
        listed = c.get(f"/api/projects/{m365}/arbitrations")
        if listed.status_code != 200:
            continue  # arbitrages réservés à l'équipe et au suivi des risques
        mine = [a for a in listed.json() if a["kind"] == "investment"]
        assert mine and all((a["amount"] == 450000) == sees for a in mine), name
        if not sees and project.json()["access"]["can_edit"]:
            refused = ask(c, m365, body_id=body_id, kind="investment", amount=1)
            assert refused.status_code == 403, name


def test_pending_text_says_the_amount_only_when_seen():
    base = {"id": NOBODY, "question": "Lancer ?", "due_date": "2027-01-04", "recipient": INV}
    assert pending_text(PendingDecision(**base)) == "Lancer ?"
    seen = PendingDecision(**base, investment=True, amount=450000)
    assert pending_text(seen) == "Investissement de 450\u202f000 € : Lancer ?"
    assert pending_text(PendingDecision(**base, investment=True)) == "Investissement : Lancer ?"
