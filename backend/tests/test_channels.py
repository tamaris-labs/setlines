"""Canaux Teams et Slack (lot L11) : un canal ne reçoit que ce que ses membres peuvent lire."""

import ipaddress
import json

import httpx
import pytest

from app.collaboration import channels
from app.collaboration.channels import valid_url
from app.core import outbound

SLACK = "https://hooks.slack.com/services/T000/B000/XXXX"
TEAMS = (
    "https://prod-01.westeurope.logic.azure.com/workflows/abc/triggers/manual/paths/invoke?sig=x"
)


def flat(projects):
    out = []
    for p in projects:
        out += [p, *flat(p["children"])]
    return out


def pid(client, name):
    return next(p["id"] for p in flat(client.get("/api/projects").json()) if p["name"] == name)


@pytest.fixture()
def sent(monkeypatch, settings):
    """Capture les envois vers Teams et Slack (aucun appel réseau réel)."""
    settings.secret_key = "cle-de-test"
    calls = []
    monkeypatch.setattr(
        outbound, "_addresses", lambda host: [ipaddress.ip_address("93.184.215.14")]
    )

    def fake(request):
        url = f"https://{request.headers['host']}{request.url.raw_path.decode()}"
        calls.append({"url": url, "json": json.loads(request.content)})
        return httpx.Response(200, text="ok")

    monkeypatch.setattr(channels, "TRANSPORT", httpx.MockTransport(fake))
    return calls


def test_only_known_webhook_hosts():
    assert valid_url("slack", SLACK) and valid_url("teams", TEAMS)
    assert valid_url("teams", "https://acme.webhook.office.com/webhookb2/x")
    assert not valid_url("slack", "http://hooks.slack.com/services/x")  # https seulement
    assert not valid_url("slack", "https://hooks.slack.com.evil.fr/x")
    assert not valid_url("teams", "https://10.0.0.5/interne")  # rien vers le réseau interne
    assert not valid_url("teams", SLACK)


def test_project_channel_by_manager_receives_weather(as_user, sent):
    julie = as_user("Julie Bernard")
    m365 = pid(julie, "Messagerie et agendas")
    body = {"kind": "slack", "name": "#m365", "url": SLACK, "events": ["weather", "decision"]}
    hooks = julie.post(f"/api/projects/{m365}/channels", json=body)
    assert hooks.status_code == 201
    out = hooks.json()[0]
    assert out["host"] == "hooks.slack.com" and "XXXX" not in json.dumps(out)
    weather = {"weather": "rough", "comment": "budget 120 k€"}
    julie.post(f"/api/projects/{m365}/weather", json=weather)
    assert len(sent) == 1
    text = json.dumps(sent[0]["json"], ensure_ascii=False)
    assert "Messagerie et agendas" in text and "grosse mer" in text
    # Le commentaire (et ses montants) ne sort pas ; « 120 » seul peut être dans un identifiant
    assert "120 k€" not in text
    # Décision hors séance : son texte part dans le canal du projet
    julie.post(f"/api/projects/{m365}/decisions", json={"text": "Généralisation reportée"})
    assert "Généralisation reportée" in json.dumps(sent[-1]["json"], ensure_ascii=False)
    assert julie.post(f"/api/channels/{out['id']}/test").json()["last_error"] is None


def test_who_may_create_channels(as_user, sent):
    body = {"kind": "teams", "name": "Canal", "url": TEAMS, "events": ["weather"]}
    thomas = as_user("Thomas Roux")  # contributeur
    m365 = pid(thomas, "Messagerie et agendas")
    assert thomas.post(f"/api/projects/{m365}/channels", json=body).status_code == 403
    karim = as_user("Karim Benali")
    assert karim.post(f"/api/projects/{m365}/channels", json=body).status_code == 403
    sophie = as_user("Sophie Garnier")
    portail = pid(sophie, "Portail citoyen")
    nadia = as_user("Nadia Haddad")
    assert nadia.get("/api/admin/channels").status_code == 403
    hidden = nadia.post(f"/api/projects/{portail}/channels", json=body)
    assert hidden.status_code == 404  # projet invisible : introuvable
    sophie = as_user("Sophie Garnier")
    bad = sophie.post(
        f"/api/projects/{m365}/channels", json={**body, "url": "https://exemple.fr/x"}
    )
    assert bad.status_code == 422


def test_confidential_project_never_feeds_a_channel(as_user, sent):
    antoine = as_user("Antoine Pagès")  # équipage du projet confidentiel
    avenue = pid(antoine, "Requalification de l'avenue")
    body = {"kind": "slack", "name": "#avenue", "url": SLACK, "events": ["weather"]}
    refused = antoine.post(f"/api/projects/{avenue}/channels", json=body)
    assert refused.status_code == 422 and "confidentiel" in refused.json()["detail"]
    sophie = as_user("Sophie Garnier")
    sophie.post("/api/admin/channels", json={**body, "events": ["weather", "project"]})
    antoine = as_user("Antoine Pagès")
    antoine.post(f"/api/projects/{avenue}/weather", json={"weather": "swell"})
    assert sent == []


def test_org_channel_speaks_of_open_projects_only(as_user, sent):
    sophie = as_user("Sophie Garnier")
    body = {"kind": "teams", "name": "DSI", "url": TEAMS, "events": ["weather", "project"]}
    assert sophie.post("/api/admin/channels", json=body).status_code == 201
    portail = pid(sophie, "Portail citoyen")  # restreint
    sophie.post(f"/api/projects/{portail}/weather", json={"weather": "rough"})
    assert sent == []
    m365 = pid(sophie, "Messagerie et agendas")  # ouvert
    sophie.post(f"/api/projects/{m365}/weather", json={"weather": "swell"})
    assert len(sent) == 1
    card = sent[0]["json"]["attachments"][0]["content"]
    assert card["type"] == "AdaptiveCard"
    assert card["actions"][0]["url"].endswith(f"/#/projets/{m365}")


def test_failures_are_recorded_not_raised(as_user, sent, monkeypatch):
    julie = as_user("Julie Bernard")
    m365 = pid(julie, "Messagerie et agendas")
    body = {"kind": "slack", "name": "#m365", "url": SLACK, "events": ["weather"]}
    hook = julie.post(f"/api/projects/{m365}/channels", json=body).json()[0]

    def down(request):
        raise httpx.ConnectError("panne")

    monkeypatch.setattr(channels, "TRANSPORT", httpx.MockTransport(down))
    ok = julie.post(f"/api/projects/{m365}/weather", json={"weather": "rough"})
    assert ok.status_code == 200  # l'action passe malgré le canal en panne
    listed = julie.get(f"/api/projects/{m365}/channels").json()[0]
    assert listed["last_error"].startswith("Canal injoignable")
    off = julie.patch(f"/api/channels/{hook['id']}", json={"active": False}).json()
    assert off["active"] is False
    assert julie.delete(f"/api/channels/{hook['id']}").status_code == 204
