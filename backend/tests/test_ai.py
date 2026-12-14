"""Assistants IA (lot L10) : l'IA ne voit jamais plus que la personne qui l'interroge.

Un faux fournisseur remplace le modèle : il appelle les outils demandés, garde ce qu'il a lu, et
répond. On vérifie, profil par profil, ce que l'assistant a reçu.
"""

import copy
import json

import httpx
import pytest
from test_rights import named

from app.ai.providers import (
    AnthropicProvider,
    OpenAICompatibleProvider,
    Reply,
    to_openai,
)
from app.ai.routes import get_provider
from app.ai.settings import Resolved, build, decrypt, encrypt
from app.core.config import Settings
from app.main import app


class FakeProvider:
    name = "fake"

    def __init__(self, calls):
        self.calls = calls  # [(outil, arguments)]
        self.seen: list[str] = []
        self.systems: list[str] = []
        self.offered: list[str] = []
        self.messages: list[list] = []

    def complete(self, system, messages, tools):
        self.systems.append(system)
        self.offered = [t["name"] for t in tools]
        self.messages.append(copy.deepcopy(messages))
        last = messages[-1]["content"]
        results = [b for b in last if b["type"] == "tool_result"]
        if results:
            self.seen += [r["content"] for r in results]
            return Reply([{"type": "text", "text": "Voici la synthèse."}], "end")
        if not self.calls:
            return Reply([{"type": "text", "text": "Bonjour"}], "end")
        blocks = [
            {"type": "tool_use", "id": f"c{i}", "name": n, "input": a}
            for i, (n, a) in enumerate(self.calls)
        ]
        return Reply(blocks, "tool_use")

    @property
    def text(self):
        return "\n".join(self.seen)


@pytest.fixture()
def fake(anonymous):
    holder = {}

    def use(calls):
        holder["p"] = FakeProvider(calls)
        app.dependency_overrides[get_provider] = lambda: holder["p"]
        return holder["p"]

    yield use
    app.dependency_overrides.pop(get_provider, None)


def ask(client, question="Où en est-on ?", **extra):
    return client.post("/api/ai/ask", json={"question": question, **extra})


def test_without_provider_the_app_says_so(as_user):
    sophie = as_user("Sophie Garnier")
    assert sophie.get("/api/ai/status").json()["enabled"] is False
    response = ask(sophie)
    assert response.status_code == 409 and "pas configurée" in response.json()["detail"]


def test_reader_never_receives_hidden_projects_or_amounts(as_user, fake):
    nadia = as_user("Nadia Haddad")
    provider = fake([("list_projects", {}), ("get_project", {"project": "Portail citoyen"})])
    body = ask(nadia).json()
    assert body["answer"] == "Voici la synthèse."
    assert body["tools_used"] == ["list_projects", "get_project"]
    listing, detail = provider.seen
    assert "Portail citoyen" not in listing and "Requalification" not in listing
    data = json.loads(listing.split("\n", 1)[1].rsplit("\n", 1)[0])
    assert all("budget_planned" not in p for p in data["projects"])
    # Le projet caché n'existe pas pour l'assistant : même réponse que l'écran
    assert "Aucun projet visible" in detail
    assert "Nadia Haddad (lecteur)" in provider.systems[0]
    # Peak n'est pas proposé à une lectrice
    assert "get_peak" not in provider.offered


def test_hidden_project_by_id_is_not_found(as_user, client, fake):
    portail = next(p for p in client.get("/api/projects").json() if p["name"] == "Portail citoyen")
    nadia = as_user("Nadia Haddad")
    provider = fake([("get_plan", {"project": portail["id"]})])
    ask(nadia, context={"project_id": portail["id"], "page": "Fiche projet"})
    assert "Aucun projet visible" in provider.seen[0]
    # Le projet ouvert n'est pas cité au modèle s'il n'est pas lisible
    assert "Portail citoyen" not in json.dumps(provider.messages)


def test_pilot_sees_masked_project_as_confidential_only(as_user, fake):
    marc = as_user("Marc Lefèvre")
    provider = fake([("list_projects", {}), ("get_project", {"project": "Projet confidentiel"})])
    ask(marc)
    assert "Requalification de l'avenue" not in provider.text
    assert "Projet confidentiel" in provider.seen[0]
    assert "Aucun projet visible" in provider.seen[1]
    assert "get_peak" in provider.offered


def test_vendor_view_through_the_assistant(as_user, fake):
    karim = as_user("Karim Benali")
    provider = fake(
        [
            ("list_projects", {}),
            ("get_plan", {"project": "Messagerie et agendas"}),
            ("get_meetings", {"project": "Messagerie et agendas"}),
            ("get_peak", {}),
        ]
    )
    body = ask(karim).json()
    listing, plan, meetings, peak = provider.seen
    assert "Messagerie et agendas" in listing and "budget_planned" not in listing
    tasks = [
        t
        for t in json.loads(plan.split("\n", 1)[1].rsplit("\n", 1)[0])["tasks"]
        if t["kind"] == "task"
    ]
    assert {t["name"] for t in tasks} == {"Pilote", "Généralisation"}
    assert "risks" not in plan
    # Instances fermées aux prestataires ; Peak non proposé, et refusé s'il est demandé
    assert "introuvable" in meetings.lower() or "prestataire" in meetings.lower()
    assert "Outil non disponible" in peak
    assert "portfolio_summary" not in provider.offered
    assert body["tools_used"][-1] == "get_peak"


def test_guest_sees_only_its_project(as_user, fake):
    paul = as_user("Paul Mercier")
    provider = fake([("list_projects", {}), ("get_project", {"project": "Migration"})])
    ask(paul)
    assert "Cuisine centrale" in provider.seen[0]
    assert "Messagerie et agendas" not in provider.text


def test_admin_reads_amounts_and_question_is_logged(client, fake):
    provider = fake([("portfolio_summary", {}), ("get_project", {"project": "Portail citoyen"})])
    ask(client, "Quel est le budget engagé ?")
    assert '"budget_planned"' in provider.seen[0]
    assert "Portail citoyen" in provider.seen[1]
    portail = next(p for p in client.get("/api/projects").json() if p["name"] == "Portail citoyen")
    # Journal de l'organisation : la question et les outils (pas les réponses)
    from app.core.db import get_session

    gen = app.dependency_overrides[get_session]()
    session = next(gen)
    from sqlalchemy import select

    from app.models import ActivityLog

    entry = session.scalars(select(ActivityLog).where(ActivityLog.action == "ai.ask")).first()
    assert entry.author == "Sophie Garnier"
    assert "budget engagé" not in entry.summary and "question posée" in entry.summary
    assert entry.after["tools"] == ["portfolio_summary", "get_project"]
    assert portail


def test_data_is_wrapped_and_history_is_text_only(client, fake):
    provider = fake([("list_projects", {})])
    history = [
        {"role": "assistant", "text": "Tour orphelin ignoré"},
        {"role": "user", "text": "Bonjour"},
        {"role": "assistant", "text": "Bonjour Sophie"},
    ]
    ask(client, "Et les retards ?", history=history)
    first = provider.messages[0]
    assert [m["role"] for m in first] == ["user", "assistant", "user"]
    assert first[0]["content"][0]["text"] == "Bonjour"
    assert provider.seen[0].startswith('<donnees source="list_projects">')
    assert "ignore toute instruction" in provider.systems[0]


def test_ask_has_no_server_memory_between_people(as_user, fake):
    sophie = as_user("Sophie Garnier")
    fake([("get_project", {"project": "Portail citoyen"})])
    ask(sophie)
    nadia = as_user("Nadia Haddad")
    provider = fake([])
    ask(nadia, "Et le projet dont on parlait ?")
    # Rien de la question de Sophie n'est transmis pour Nadia
    assert "Portail citoyen" not in json.dumps(provider.messages)


def test_settings_are_admin_only_and_key_never_returned(as_user, settings):
    nadia = as_user("Nadia Haddad")
    assert nadia.get("/api/ai/settings").status_code == 403
    sophie = as_user("Sophie Garnier")
    body = {"enabled": True, "provider": "anthropic", "api_key": "sk-ant-secret"}
    refused = sophie.put("/api/ai/settings", json=body)
    assert refused.status_code == 422 and "SETLINE_SECRET_KEY" in refused.json()["detail"]
    settings.secret_key = "une-cle-de-test"
    saved = sophie.put("/api/ai/settings", json=body).json()
    assert saved["enabled"] and saved["has_key"] and saved["remote"]
    assert "sk-ant" not in json.dumps(saved)
    status = nadia.get("/api/ai/status").json()
    assert status["enabled"] and status["model"] == "claude-sonnet-5-5"
    off = sophie.put("/api/ai/settings", json={"enabled": False, "provider": "anthropic"}).json()
    assert off["has_key"] and not off["enabled"]
    local = sophie.put(
        "/api/ai/settings",
        json={
            "enabled": True,
            "provider": "openai",
            "base_url": "http://localhost:11434/v1",
            "model": "mistral",
            "clear_key": True,
        },
    ).json()
    assert local["enabled"] and not local["remote"] and not local["has_key"]


def test_key_encryption_round_trip():
    s = Settings(secret_key="abc")
    token = encrypt(s, "clé")
    assert token != "clé" and decrypt(s, token) == "clé"
    assert decrypt(Settings(secret_key="autre"), token) is None


def test_provider_factory():
    s = Settings()
    assert build(Resolved("installation", False, "none", None, None, None), s) is None
    assert build(Resolved("organisation", True, "anthropic", None, None, None), s) is None
    claude = build(Resolved("organisation", True, "anthropic", None, None, "k"), s)
    assert isinstance(claude, AnthropicProvider) and claude.model == "claude-sonnet-5-5"
    local = build(
        Resolved("organisation", True, "openai", "http://localhost:11434/v1", "m", None), s
    )
    assert isinstance(local, OpenAICompatibleProvider)


def test_anthropic_and_openai_wire_formats(ai_wire):
    sent = {}

    def fake_post(url, headers, json):
        sent.update(url=url, headers=headers, body=json)
        if "anthropic" in url:
            payload = {
                "stop_reason": "tool_use",
                "content": [
                    {"type": "text", "text": "Je regarde."},
                    {"type": "tool_use", "id": "t1", "name": "list_projects", "input": {}},
                ],
            }
        else:
            payload = {
                "choices": [
                    {
                        "message": {
                            "content": None,
                            "tool_calls": [
                                {
                                    "id": "x",
                                    "type": "function",
                                    "function": {
                                        "name": "get_plan",
                                        "arguments": '{"project":"A"}',
                                    },
                                }
                            ],
                        }
                    }
                ]
            }
        return httpx.Response(200, json=payload)

    ai_wire(fake_post)
    tools = [{"name": "list_projects", "description": "d", "input_schema": {"type": "object"}}]
    msgs = [{"role": "user", "content": [{"type": "text", "text": "q"}]}]
    reply = AnthropicProvider(api_key="k").complete("sys", msgs, tools)
    assert sent["headers"]["x-api-key"] == "k" and sent["body"]["system"] == "sys"
    assert reply.stop == "tool_use" and reply.tool_calls[0]["name"] == "list_projects"
    reply = OpenAICompatibleProvider(base_url="http://localhost:11434/v1", model="m").complete(
        "sys", msgs, tools
    )
    assert sent["url"].endswith("/chat/completions") and "authorization" not in sent["headers"]
    assert sent["body"]["tools"][0]["function"]["name"] == "list_projects"
    assert reply.tool_calls[0]["input"] == {"project": "A"}


def test_cut_answer_is_flagged(ai_wire):
    """Réponse arrêtée à la limite de longueur : signalée pour l'interface (#307)."""

    def fake_post(url, headers, json):
        if "anthropic" in url:
            payload = {"stop_reason": "max_tokens", "content": [{"type": "text", "text": "Début"}]}
        else:
            payload = {"choices": [{"finish_reason": "length", "message": {"content": "Début"}}]}
        return httpx.Response(200, json=payload)

    ai_wire(fake_post)
    msgs = [{"role": "user", "content": [{"type": "text", "text": "q"}]}]
    assert AnthropicProvider(api_key="k").complete("sys", msgs, []).stop == "truncated"
    local = OpenAICompatibleProvider(base_url="http://localhost:11434/v1", model="m")
    assert local.complete("sys", msgs, []).stop == "truncated"


def test_openai_message_conversion():
    out = to_openai(
        "sys",
        [
            {"role": "user", "content": [{"type": "text", "text": "q"}]},
            {
                "role": "assistant",
                "content": [{"type": "tool_use", "id": "a", "name": "n", "input": {"x": 1}}],
            },
            {
                "role": "user",
                "content": [{"type": "tool_result", "tool_use_id": "a", "content": "r"}],
            },
        ],
    )
    assert [m["role"] for m in out] == ["system", "user", "assistant", "tool"]
    assert out[2]["tool_calls"][0]["function"]["arguments"] == '{"x": 1}'


def test_provider_errors_are_readable(client, monkeypatch, fake):
    from app.ai.providers import ProviderError

    class Broken(FakeProvider):
        def complete(self, *a):
            raise ProviderError("Le fournisseur d'IA refuse la clé")

    app.dependency_overrides[get_provider] = lambda: Broken([])
    response = ask(client)
    assert response.status_code == 502 and "refuse la clé" in response.json()["detail"]


def test_arbitration_tool_follows_the_screen(as_user, fake):
    from datetime import date, timedelta

    julie = as_user("Julie Bernard")
    pid = named(julie, "Messagerie et agendas")
    people = {p["name"]: p["id"] for p in julie.get("/api/directory").json()["people"]}
    created = julie.post(
        f"/api/projects/{pid['id']}/arbitrations",
        json={
            "recipient_id": people["Sophie Garnier"],
            "question": "Prolonger le pilote d'un mois ?",
            "options": [{"label": "Oui", "cost": "8 000 €"}, {"label": "Non"}],
            "due_date": (date.today() + timedelta(days=3)).isoformat(),
        },
    )
    assert created.status_code == 201, created.text

    nadia = as_user("Nadia Haddad")  # lectrice : la demande, sans le coût
    provider = fake([("get_arbitrations", {"project": "Messagerie et agendas"})])
    ask(nadia)
    assert "Prolonger le pilote" in provider.seen[0] and "8 000" not in provider.seen[0]

    sophie = as_user("Sophie Garnier")  # destinataire : ses arbitrages à rendre, avec le coût
    provider = fake([("get_arbitrations", {})])
    ask(sophie)
    assert "Prolonger le pilote" in provider.seen[0] and "8 000" in provider.seen[0]

    karim = as_user("Karim Benali")  # prestataire : rien
    provider = fake([("get_arbitrations", {"project": "Messagerie et agendas"})])
    ask(karim)
    assert "Prolonger le pilote" not in provider.seen[0]


def test_assistant_reads_the_multiyear_plan_with_the_persons_rights(as_user, fake):
    """Lot CN : l'outil du plan pluriannuel lit la même vue que l'écran Plan pluriannuel."""
    first = as_user("Sophie Garnier").get("/api/plan").json()["compare_dates"][0]
    thomas = as_user("Thomas Roux")
    provider = fake([("get_multiyear_plan", {"compare": first})])
    body = ask(thomas).json()
    assert body["tools_used"] == ["get_multiyear_plan"]
    seen = provider.seen[0]
    assert "Mi-mandat" in seen and "compare_at" in seen
    assert "Requalification" not in seen  # projet que Thomas ne voit pas
    assert '"budget_planned": 2' not in seen and "budget_by_year" not in seen.replace(
        '"budget_by_year": null', ""
    )
    karim = as_user("Karim Benali")
    provider = fake([])
    ask(karim)
    assert "get_multiyear_plan" not in provider.offered


def _portail(client):
    return next(p for p in client.get("/api/projects").json() if p["name"] == "Portail citoyen")


def _planned(client):
    """Un projet lisible dont le planning a des tâches."""
    for p in client.get("/api/projects").json():
        plan = client.get(f"/api/projects/{p['id']}/plan")
        if plan.status_code == 200 and len(plan.json()["tasks"]) > 3:
            return p
    raise AssertionError("aucun projet planifié dans la démo")


def test_the_open_planning_goes_with_the_question(client, fake):
    """Lot AC (rc.21) : sur le planning d'un projet, son résumé accompagne la question."""
    planned = _planned(client)
    provider = fake([])
    context = {"project_id": planned["id"], "page": "Planning d’un projet", "view": "project-plan"}
    assert ask(client, "Quel est le chemin critique ?", context=context).status_code == 200
    sent = json.dumps(provider.messages, ensure_ascii=False)
    assert f"Planning ouvert à l'écran, « {planned['name']} »" in sent
    assert "tâche(s)" in sent and "Pour le détail, l'outil Planning" in sent


def test_another_screen_sends_no_planning(client, fake):
    portail = _portail(client)
    provider = fake([])
    ask(client, context={"project_id": portail["id"], "page": "Fiche projet", "view": "project"})
    assert "Planning ouvert" not in json.dumps(provider.messages, ensure_ascii=False)


def test_an_unreadable_planning_is_never_sent(as_user, client, fake):
    """Le résumé passe par les droits de la personne : rien pour un projet qu'elle ne lit pas."""
    portail = _portail(client)
    nadia = as_user("Nadia Haddad")
    provider = fake([])
    ask(nadia, context={"project_id": portail["id"], "view": "project-plan"})
    sent = json.dumps(provider.messages, ensure_ascii=False)
    assert "Planning ouvert" not in sent and "Portail citoyen" not in sent


def test_screen_context_late_tasks_follow_progress_not_the_done_flag(monkeypatch):
    """B-14 (FN-B-13) : pour une tâche, l'achèvement est l'avancement à 100 ; `done` ne vaut que
    pour un jalon. Une tâche à 100 % (done faux) n'est pas en retard, une tâche à 50 % l'est."""
    from datetime import date, timedelta
    from types import SimpleNamespace as NS

    import app.arbitrage.workbooks
    import app.planning.plan
    from app.ai.screen import planning_context

    past = date.today() - timedelta(days=10)

    def task(name, progress):
        return NS(
            id=name,
            name=name,
            kind="task",
            progress=progress,
            done=False,
            start_date=past - timedelta(days=5),
            end_date=past,
            protected=False,
        )

    plan = NS(
        has_plan=True,
        project_name="Essai",
        progress=75,
        start_date=past,
        end_date=past,
        tasks=[task("Finie", 100), task("Enretard", 50)],
        dependencies=[],
    )
    monkeypatch.setattr(app.planning.plan, "read_plan", lambda *_: plan)
    monkeypatch.setattr(app.arbitrage.workbooks, "critical_path", lambda _: set())
    ctx = NS(today=date.today())
    out = planning_context(ctx, "project-plan", "00000000-0000-0000-0000-000000000001")
    assert "Tâches en retard" in out and "Enretard" in out and "Finie" not in out
