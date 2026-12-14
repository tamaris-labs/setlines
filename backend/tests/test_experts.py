"""Experts de l'assistant (rc.14, lot « Experts, modèle »).

Un expert = des consignes, un référentiel, des outils autorisés. Il lit avec l'identité de la
personne, jamais au-delà ; son référentiel apporte du savoir, pas de droits.
"""

import json

import pytest
from conftest import needs_pro

from app.ai import knowledge
from app.ai.providers import (
    AnthropicProvider,
    Reply,
    System,
    Usage,
    anthropic_system,
)
from app.ai.routes import get_provider
from app.core.config import Settings, get_settings
from app.main import app

# --- Recherche dans le référentiel (fonctions pures) ---


def test_passages_are_split_by_section_and_ranked_by_rare_terms():
    body = (
        "# Comité de pilotage\n\nIntroduction.\n\n## Préparer le Copil\n\nOrdre du jour, "
        "décisions attendues, météo des projets.\n\n## Après la séance\n\nRelevé de décisions "
        "et actions avec porteur."
    )
    passages = knowledge.split_passages("Comité de pilotage", body, "éditeur")
    assert len(passages) == 3
    found = knowledge.rank("Quelles décisions attendre du copil ?", passages, limit=1)
    assert found and "Ordre du jour" in found[0].text
    assert knowledge.rank("le la les", passages) == []  # mots vides seulement


def test_fts_query_keeps_only_safe_words():
    assert knowledge.fts_query("Budget ; DROP TABLE x -- & sécurité !") == (
        "budget | drop | table | securite"
    )
    assert knowledge.fts_query("le la") == ""


# --- Consignes et cache ---


def test_system_prompt_keeps_fixed_part_for_cache():
    system = System([("socle", True), ("variable", False)])
    assert str(system) == "socle\n\nvariable" and "socle" in system
    blocks = anthropic_system(system)
    assert blocks[0]["cache_control"] == {"type": "ephemeral"}
    assert "cache_control" not in blocks[1]
    assert anthropic_system("simple") == "simple"


def test_anthropic_usage_is_read(ai_wire):
    import httpx

    class Response:
        status_code = 200

        def json(self):
            return {
                "content": [{"type": "text", "text": "ok"}],
                "stop_reason": "end_turn",
                "usage": {
                    "input_tokens": 100,
                    "output_tokens": 20,
                    "cache_read_input_tokens": 900,
                    "cache_creation_input_tokens": 0,
                },
            }

    ai_wire(lambda *a: httpx.Response(200, json=Response().json()))
    reply = AnthropicProvider(api_key="k").complete("s", [], [])
    assert (reply.usage.input, reply.usage.output, reply.usage.cached) == (1000, 20, 900)


# --- Faux fournisseur et IA activée ---


class Scripted:
    name = "fake"

    def __init__(self, replies):
        self.replies = list(replies)
        self.received = []

    def complete(self, system, messages, tools):
        self.received.append(
            {
                "system": str(system),
                "messages": json.loads(json.dumps(messages)),
                "tools": [t["name"] for t in tools],
            }
        )
        return self.replies.pop(0)


def text(t, tokens=0):
    return Reply([{"type": "text", "text": t}], usage=Usage(input=tokens, output=10))


def calls(*items, tokens=0):
    return Reply(
        [
            {"type": "tool_use", "id": f"c{i}", "name": n, "input": a}
            for i, (n, a) in enumerate(items)
        ],
        "tool_use",
        Usage(input=tokens, output=10),
    )


@pytest.fixture()
def ai_on(anonymous):
    """IA configurée pour l'installation (modèle local) : les experts deviennent visibles."""
    on = Settings(
        database_url="sqlite+pysqlite:///:memory:",
        seed_demo=False,
        demo_login=True,
        ai_provider="openai",
        ai_base_url="http://localhost:11434/v1",
    )
    app.dependency_overrides[get_settings] = lambda: on
    yield on


@pytest.fixture()
def script(anonymous):
    def use(*replies):
        provider = Scripted(replies)
        app.dependency_overrides[get_provider] = lambda: provider
        return provider

    yield use
    app.dependency_overrides.pop(get_provider, None)


@pytest.fixture()
def fiches(tmp_path, monkeypatch):
    """Référentiel de l'éditeur de test pour l'expert DSI."""
    folder = tmp_path / "dsi"
    folder.mkdir()
    (folder / "01-securite.md").write_text(
        "# Sécurité des systèmes\n\n## Hygiène\n\nLe guide d'hygiène informatique de l'ANSSI "
        "liste des mesures de base : sauvegardes hors ligne, comptes d'administration séparés.",
        encoding="utf-8",
    )
    (folder / "sources.md").write_text("# Sources\n\nANSSI, guide d'hygiène.", encoding="utf-8")
    monkeypatch.setattr(knowledge, "ROOT", tmp_path)
    knowledge.publisher_passages.cache_clear()
    yield folder
    knowledge.publisher_passages.cache_clear()


# --- Liste des experts ---


def test_experts_are_hidden_without_ai(client):
    assert client.get("/api/ai/experts").json() == []


def test_publisher_experts_listed_without_their_instructions(ai_on, as_user):
    julie = as_user("Julie Bernard")
    experts = julie.get("/api/ai/experts").json()
    assert [e["id"] for e in experts][:3] == ["dsi", "dgs", "chef-de-projet"]
    assert {e["origin"] for e in experts} == {"editeur"}
    dumped = json.dumps(experts, ensure_ascii=False)
    assert "Posture" not in dumped and "SOCLE" not in dumped


def test_vendor_gets_no_expert(ai_on, as_user, script):
    karim = as_user("Karim Benali")
    assert karim.get("/api/ai/experts").json() == []
    script(text("x"))
    refused = karim.post("/api/ai/ask", json={"question": "Bilan ?", "expert": "dsi"})
    assert refused.status_code == 404


def test_experts_follow_the_sector_of_the_organisation(ai_on, client, as_user, script):
    """Lot PG (rc.20) : PMO d'entreprise et directeur financier pour le privé ; les experts
    propres aux collectivités n'y sont pas proposés. Mêmes droits que les autres experts."""
    public = [e["id"] for e in client.get("/api/ai/experts").json()]
    assert "dgs" in public and "pmo-entreprise" not in public
    client.put("/api/admin/sector", json={"sector": "private"})
    private = [e["id"] for e in client.get("/api/ai/experts").json()]
    assert {"pmo-entreprise", "directeur-financier"} <= set(private)
    assert not {"dgs", "dga", "commande-publique"} & set(private)
    assert "dsi" in private and "chef-de-projet" in private
    script(text("x"))
    refused = client.post("/api/ai/ask", json={"question": "x", "expert": "dgs"})
    assert refused.status_code == 404
    karim = as_user("Karim Benali")
    assert karim.get("/api/ai/experts").json() == []


def test_unknown_expert_is_not_found(ai_on, client, script):
    script(text("x"))
    assert client.post("/api/ai/ask", json={"question": "x", "expert": "pirate"}).status_code == 404
    other = "00000000-0000-0000-0000-000000000000"
    assert client.post("/api/ai/ask", json={"question": "x", "expert": other}).status_code == 404


# --- Question à un expert ---


def test_expert_answers_with_its_instructions_and_found_passages(ai_on, as_user, script, fiches):
    julie = as_user("Julie Bernard")
    provider = script(text("Réponse de l'expert", tokens=1200))
    body = julie.post(
        "/api/ai/ask",
        json={"question": "Où en est la sécurité et les sauvegardes ?", "expert": "dsi"},
    ).json()
    assert body["answer"] == "Réponse de l'expert" and body["expert"] == "dsi"
    sent = provider.received[0]
    assert "Expert : DSI" in sent["system"] and "directeur des systèmes" in sent["system"]
    assert "Julie Bernard" in sent["system"]  # partie variable, après la partie fixe
    question = json.dumps(sent["messages"][-1], ensure_ascii=False)
    assert 'source=\\"referentiel\\"' in question and "Sécurité des systèmes" in question
    assert "search_referentiel" in sent["tools"]


def test_referentiel_tool_returns_passages(ai_on, as_user, script, fiches):
    julie = as_user("Julie Bernard")
    provider = script(
        calls(("search_referentiel", {"query": "comptes d'administration"})), text("fin")
    )
    julie.post("/api/ai/ask", json={"question": "Bonnes pratiques ?", "expert": "dsi"})
    result = json.dumps(provider.received[1]["messages"][-1], ensure_ascii=False)
    assert "Hygiène" in result and "ANSSI" in result


def test_expert_reads_with_the_person_rights(ai_on, as_user, script):
    """Nadia (direction) ne voit pas le Portail citoyen : l'expert DSI non plus."""
    nadia = as_user("Nadia Haddad")
    provider = script(
        calls(("get_project", {"project": "Portail citoyen"})), text("Je ne sais pas")
    )
    nadia.post("/api/ai/ask", json={"question": "Et le portail ?", "expert": "dsi"})
    result = json.dumps(provider.received[1]["messages"][-1], ensure_ascii=False)
    assert "Aucun projet visible" in result  # même refus que pour l'assistant général


def test_token_cap_stops_the_loop(ai_on, client, script):
    from app.ai.experts import PUBLISHER

    cap = PUBLISHER["dsi"].token_cap
    script(calls(("list_projects", {}), tokens=cap), text(""))
    body = client.post("/api/ai/ask", json={"question": "Tout", "expert": "dsi"}).json()
    assert "plafond" in body["answer"]
    assert body["tools_used"] == []  # la lecture demandée au-delà du plafond n'est pas faite


def test_token_cap_answers_with_what_was_read(ai_on, client, script):
    """Retour du 11 novembre (audit financier, expert DSI) : au plafond, ce qui a été lu sert à
    répondre, au lieu d'un « précisez » qui perd tout."""
    from app.ai.agent import WRAP_UP
    from app.ai.experts import PUBLISHER

    cap = PUBLISHER["dsi"].token_cap
    provider = script(
        calls(("list_projects", {}), tokens=100),
        calls(("get_project", {"project": "Portail citoyen"}), tokens=cap),
        text("Audit : trois projets à surveiller."),
    )
    body = client.post("/api/ai/ask", json={"question": "Audit financier", "expert": "dsi"}).json()
    assert body["answer"].startswith("Audit : trois projets à surveiller.")
    assert "plafond" in body["answer"] and "précisez un projet" in body["answer"]
    assert body["tools_used"] == ["list_projects"]
    last = json.dumps(provider.received[-1]["messages"][-1], ensure_ascii=False)
    assert WRAP_UP in last and "tool_result" in last  # la consigne suit les lectures faites


def test_empty_truncated_reply_is_asked_again_shorter(ai_on, client, script):
    """Retour du 11 novembre : « Je n'ai pas de réponse » et « Réponse coupée » ensemble."""
    from app.ai.agent import SHORTER
    from app.ai.providers import Reply

    provider = script(Reply([], "truncated"), text("L'essentiel en trois points."))
    body = client.post("/api/ai/ask", json={"question": "Audit financier", "expert": "dsi"}).json()
    assert body["answer"] == "L'essentiel en trois points."
    assert body["truncated"] is False
    assert SHORTER in json.dumps(provider.received[-1]["messages"][-1], ensure_ascii=False)


def test_too_many_steps_still_answers(ai_on, client, script):
    from app.ai.agent import MAX_STEPS

    script(*[calls(("list_projects", {})) for _ in range(MAX_STEPS)], text("Bilan."))
    body = client.post("/api/ai/ask", json={"question": "Tout", "expert": "dsi"}).json()
    assert body["answer"].startswith("Bilan.") and f"{MAX_STEPS} étapes" in body["answer"]


@needs_pro
def test_proposal_title_is_cut_on_a_word():
    from app.pro.ai.actions import _short

    title = (
        "Vérifier le service fait et mettre en paiement la facture FA-2026-1342 "
        "(25 000 € TTC, reçue le 02/10/2026)"
    )
    short = _short(title)
    assert len(short) <= 80 and short.endswith(" …")
    assert "(25" not in short and title.startswith(short[:-2])


def test_usage_is_recorded_per_person_day_and_expert(ai_on, as_user, script, db):
    from sqlalchemy import select

    from app.models import AiUsage, User

    julie = as_user("Julie Bernard")
    script(text("a", tokens=500), text("b", tokens=300))
    julie.post("/api/ai/ask", json={"question": "Un", "expert": "dsi"})
    julie.post("/api/ai/ask", json={"question": "Deux", "expert": "dsi"})
    with db() as s:
        uid = s.scalar(select(User.id).where(User.name == "Julie Bernard"))
        row = s.scalar(select(AiUsage).where(AiUsage.user_id == uid, AiUsage.expert == "dsi"))
        assert (row.questions, row.input_tokens, row.output_tokens) == (2, 800, 20)


def test_organisation_expert_is_limited_to_its_tools(ai_on, client, script, db):
    from sqlalchemy import select

    from app.models import Expert, ExpertDocument, Tenant

    with db() as s:
        tenant = s.scalars(select(Tenant)).first()
        expert = Expert(
            tenant_id=tenant.id,
            name="Achats publics",
            instructions="Rappelle les seuils de procédure.",
            tools=["list_projects", "get_budget"],
            created_by="Sophie Garnier",
        )
        s.add(expert)
        s.flush()
        s.add(
            ExpertDocument(
                tenant_id=tenant.id,
                expert_id=expert.id,
                title="Guide interne des achats",
                content="## Seuils\n\nAu-delà du seuil, la procédure adaptée s'applique.",
                created_by="Sophie Garnier",
            )
        )
        s.commit()
        expert_id = str(expert.id)
    listed = client.get("/api/ai/experts").json()
    assert any(e["id"] == expert_id and e["origin"] == "organisation" for e in listed)
    provider = script(text("ok"))
    client.post("/api/ai/ask", json={"question": "Quel seuil de procédure ?", "expert": expert_id})
    sent = provider.received[0]
    assert set(sent["tools"]) == {"list_projects", "get_budget", "search_referentiel"}
    assert "Rappelle les seuils" in sent["system"]
    assert "Guide interne des achats" in json.dumps(sent["messages"][-1], ensure_ascii=False)


def test_general_assistant_unchanged_without_expert(ai_on, client, script):
    provider = script(text("ok"))
    body = client.post("/api/ai/ask", json={"question": "Bonjour"}).json()
    assert body["expert"] is None
    assert "search_referentiel" not in provider.received[0]["tools"]


# --- Volet de rendu (export Word) ---


def test_render_docx_by_profile(as_user):
    import io

    from docx import Document

    md = (
        "# Note\n\n## État\n\n- **Portail** en houle\n\n"
        "| Projet | Météo |\n|---|---|\n| M365 | calme |"
    )
    for name in ("Sophie Garnier", "Julie Bernard", "Karim Benali", "Marc Lefèvre"):
        r = as_user(name).post(
            "/api/ai/render/docx", json={"title": "Note aux élus", "markdown": md}
        )
        assert r.status_code == 200, name
        doc = Document(io.BytesIO(r.content))
        text = "\n".join(p.text for p in doc.paragraphs)
        assert "Note aux élus" in text and "Portail en houle" in text
        assert doc.tables[0].cell(1, 0).text == "M365"


def test_render_requires_a_session(anonymous):
    assert (
        anonymous.post("/api/ai/render/docx", json={"title": "x", "markdown": "y"}).status_code
        == 401
    )


# --- Recherche web proposée (Anthropic seulement) ---


@pytest.fixture()
def web_on(anonymous):
    on = Settings(
        database_url="sqlite+pysqlite:///:memory:",
        seed_demo=False,
        demo_login=True,
        ai_provider="anthropic",
        ai_api_key="cle-de-test",
        ai_web_search=True,
    )
    app.dependency_overrides[get_settings] = lambda: on
    yield on


def test_web_search_is_off_by_default(ai_on, client, script):
    provider = script(text("ok"))
    client.post("/api/ai/ask", json={"question": "x", "expert": "dsi"})
    assert "propose_web_search" not in provider.received[0]["tools"]
    assert client.get("/api/ai/status").json()["web_search"] is False
    refused = client.post("/api/ai/ask", json={"question": "x", "expert": "dsi", "web_query": "y"})
    assert refused.status_code == 409


def test_expert_proposes_a_web_search_without_running_it(web_on, as_user, script):
    julie = as_user("Julie Bernard")
    assert julie.get("/api/ai/status").json()["web_search"] is True
    provider = script(
        calls(
            ("propose_web_search", {"query": "NIS2 collectivités 2026", "reason": "texte récent"})
        ),
        text("Voici ce que je sais ; une recherche web préciserait."),
    )
    body = julie.post("/api/ai/ask", json={"question": "NIS2 ?", "expert": "dsi"}).json()
    assert body["proposals"] == [
        {"type": "web_search", "query": "NIS2 collectivités 2026", "reason": "texte récent"}
    ]
    assert "web_search" not in provider.received[0]["tools"]  # rien n'est cherché
    # L'assistant général ne propose pas de recherche web
    general = script(text("ok"))
    julie.post("/api/ai/ask", json={"question": "x"})
    assert "propose_web_search" not in general.received[0]["tools"]


def test_accepted_web_search_cites_sources_and_is_counted(web_on, as_user, script, db):
    from sqlalchemy import select

    from app.models import ActivityLog, AiUsage

    seen = {}

    class Web:
        name = "fake"

        def complete(self, system, messages, tools):
            seen["tools"] = tools
            return Reply(
                [{"type": "text", "text": "La transposition est en cours."}],
                usage=Usage(input=100, output=20, web_searches=2),
                citations=[("Loi résilience", "https://exemple.gouv.fr/nis2")],
            )

    app.dependency_overrides[get_provider] = lambda: Web()
    julie = as_user("Julie Bernard")
    body = julie.post(
        "/api/ai/ask",
        json={"question": "NIS2 ?", "expert": "dsi", "web_query": "NIS2 collectivités 2026"},
    ).json()
    app.dependency_overrides.pop(get_provider, None)
    assert {"type": "web_search_20250305", "name": "web_search", "max_uses": 3} in seen["tools"]
    assert not any(t.get("name") == "propose_web_search" for t in seen["tools"])
    assert "Sources web" in body["answer"] and "https://exemple.gouv.fr/nis2" in body["answer"]
    with db() as s:
        assert s.scalar(select(AiUsage.web_searches).where(AiUsage.expert == "dsi")) == 2
        log = s.scalars(select(ActivityLog).where(ActivityLog.action == "ai.ask")).all()[-1]
        assert log.after["web_query"] == "NIS2 collectivités 2026"


def test_web_search_setting_only_for_anthropic(client):
    saved = client.put(
        "/api/ai/settings",
        json={"enabled": False, "provider": "none", "web_search": True},
    )
    assert saved.status_code == 200 and saved.json()["web_search"] is False


def test_anthropic_citations_and_web_count_are_read(ai_wire):
    import httpx

    class Response:
        status_code = 200

        def json(self):
            return {
                "content": [
                    {"type": "server_tool_use", "id": "s1", "name": "web_search", "input": {}},
                    {"type": "web_search_tool_result", "tool_use_id": "s1", "content": []},
                    {
                        "type": "text",
                        "text": "Réponse",
                        "citations": [
                            {"url": "https://a.fr", "title": "A"},
                            {"url": "https://a.fr", "title": "A"},
                        ],
                    },
                ],
                "stop_reason": "end_turn",
                "usage": {
                    "input_tokens": 5,
                    "output_tokens": 5,
                    "server_tool_use": {"web_search_requests": 1},
                },
            }

    ai_wire(lambda *a: httpx.Response(200, json=Response().json()))
    reply = AnthropicProvider(api_key="k").complete("s", [], [])
    assert reply.citations == [("A", "https://a.fr")] and reply.usage.web_searches == 1
    assert reply.text == "Réponse" and reply.tool_calls == []


def _set_limit(s, name, value):
    from sqlalchemy import select

    from app.models import Tenant

    tenant = s.scalar(select(Tenant).where(Tenant.name == name))
    tenant.ai_monthly_questions = value
    s.commit()


def test_platform_ai_limit_counts_the_month_and_is_not_the_organisations_key(
    ai_on, as_user, script, db
):
    from app.models import AiSettings

    julie = as_user("Julie Bernard")
    with db() as s:
        _set_limit(s, "Commune de démonstration", 1)
    script(text("a", tokens=10), text("b", tokens=10), text("c", tokens=10))
    assert julie.get("/api/ai/status").json()["month_left"] == 1
    assert julie.post("/api/ai/ask", json={"question": "Un"}).status_code == 200
    assert julie.get("/api/ai/status").json()["month_left"] == 0
    refused = julie.post("/api/ai/ask", json={"question": "Deux"})
    assert refused.status_code == 429 and "Limite" in refused.json()["detail"]
    # 0 ferme l'IA de la plateforme
    with db() as s:
        _set_limit(s, "Commune de démonstration", 0)
    assert julie.get("/api/ai/status").json()["enabled"] is False
    # Avec ses propres réglages, l'organisation paie : la limite ne s'applique pas
    from sqlalchemy import select

    from app.models import Tenant

    with db() as s:
        tenant = s.scalar(select(Tenant).where(Tenant.name == "Commune de démonstration"))
        tenant.ai_monthly_questions = 1
        s.add(
            AiSettings(
                tenant_id=tenant.id,
                provider="openai",
                base_url="http://localhost:11434/v1",
                enabled=True,
            )
        )
        s.commit()
    assert julie.get("/api/ai/status").json()["month_left"] is None
    assert julie.post("/api/ai/ask", json={"question": "Trois"}).status_code == 200


def test_platform_ai_needs_a_grant_when_required(ai_on, as_user, db):
    julie = as_user("Julie Bernard")
    assert julie.get("/api/ai/status").json()["enabled"] is True
    ai_on.ai_platform_requires_grant = True
    assert julie.get("/api/ai/status").json()["enabled"] is False
    with db() as s:
        _set_limit(s, "Commune de démonstration", 50)
    status = julie.get("/api/ai/status").json()
    assert status["enabled"] is True and status["month_left"] == 50


def test_expert_answers_on_its_own_model(as_user, ai_on, anonymous):
    """Modèle par expert (rc.17) : l'expert qui en a un l'utilise, les autres gardent le leur."""
    from dataclasses import dataclass

    @dataclass
    class Recording:
        model: str = "organisation"
        name: str = "fake"

        def complete(self, system, messages, tools):
            models.append(self.model)
            return Reply([{"type": "text", "text": "Réponse."}], "end", Usage(input=1, output=1))

    models: list[str] = []
    app.dependency_overrides[get_provider] = lambda: Recording()
    try:
        sophie = as_user("Sophie Garnier")
        sophie.put("/api/ai/experts/rssi", json={"model": "modele-puissant", "active": True})
        for expert in ("rssi", "dsi", None):
            response = sophie.post("/api/ai/ask", json={"question": "Bonjour", "expert": expert})
            assert response.status_code == 200, response.text
    finally:
        app.dependency_overrides.pop(get_provider, None)
    assert models == ["modele-puissant", "organisation", "organisation"]


def test_advised_model_applies_with_anthropic_only(as_user, ai_on, anonymous):
    """Modèle conseillé (rc.18) : chez Anthropic, l'expert livré sans modèle prend le conseil ;
    un modèle réglé par l'administration passe avant ; ailleurs, le modèle de l'organisation."""
    from dataclasses import dataclass

    from app.ai.experts import PUBLISHER
    from app.ai.providers import MODEL_CHOICES

    models: list[str] = []

    def recording(provider_name):
        @dataclass
        class Recording:
            model: str = "organisation"
            name: str = provider_name

            def complete(self, system, messages, tools):
                models.append(self.model)
                text = [{"type": "text", "text": "Réponse."}]
                return Reply(text, "end", Usage(input=1, output=1))

        return Recording

    sophie = as_user("Sophie Garnier")
    sophie.put("/api/ai/experts/rssi", json={"model": "modele-choisi", "active": True})
    try:
        for provider_name in ("anthropic", "openai"):
            app.dependency_overrides[get_provider] = recording(provider_name)
            for expert in ("dsi", "chef-de-projet", "rssi", None):
                question = {"question": "Bonjour", "expert": expert}
                response = sophie.post("/api/ai/ask", json=question)
                assert response.status_code == 200, response.text
    finally:
        app.dependency_overrides.pop(get_provider, None)
    assert models == [
        "claude-opus-5-5",
        "claude-sonnet-5-5",
        "modele-choisi",
        "organisation",
        "organisation",
        "organisation",
        "modele-choisi",
        "organisation",
    ]
    # Chaque expert livré a son conseil, pris parmi les modèles proposés
    assert all(e.advised_model in MODEL_CHOICES["anthropic"] for e in PUBLISHER.values())


# --- Expert « Setlines » (0.1.2) : l'aide de l'application, lue selon le rôle ---


def test_setlines_expert_answers_from_help_read_with_the_person_role(ai_on, as_user, script):
    julie = as_user("Julie Bernard")
    provider = script(text("Ouvrez [Planning](#/planning)."))
    julie.post(
        "/api/ai/ask",
        json={"question": "Comment choisir les fonctions affichées ?", "expert": "setlines"},
    )
    sent = provider.received[0]
    # Aucun outil d'écriture : l'expert répond et donne le lien, la personne fait le geste
    assert set(sent["tools"]) == {"search_help", "search_referentiel"}
    assert "Expert : Setlines" in sent["system"] and "jamais un lien inventé" in sent["system"]
    question = json.dumps(sent["messages"][-1], ensure_ascii=False)
    # Le réglage des fonctions est réservé à l'administration : Julie ne le reçoit pas
    assert "Projets, Pilotage seul ou Complet" not in question
    sophie = as_user("Sophie Garnier")
    provider = script(text("ok"))
    sophie.post(
        "/api/ai/ask",
        json={"question": "Comment choisir les fonctions affichées ?", "expert": "setlines"},
    )
    question = json.dumps(provider.received[0]["messages"][-1], ensure_ascii=False)
    assert 'source=\\"aide\\"' in question and "Écran : #/parametrage" in question


def test_help_hides_admin_settings_and_hidden_modules(as_user, db):
    from app.models import Tenant

    assert "fonctions" in {a["id"] for a in as_user("Sophie Garnier").get("/api/help").json()}
    julie = as_user("Julie Bernard")
    assert "fonctions" not in {a["id"] for a in julie.get("/api/help").json()}
    with db() as s:
        s.query(Tenant).update({Tenant.hidden_modules: ["peak"]})
        s.commit()
    ids = {a["id"] for a in julie.get("/api/help").json()}
    assert "peak" not in ids and "planning" in ids


def test_help_follows_the_screen_it_leads_to_everywhere(ai_on, as_user, db, script):
    """Simplicité fonctionnelle, P10 (propriétaire, 29/11) : un article suit son module, sinon
    celui de l'écran vers lequel il mène, à l'écran comme pour l'assistant ; l'article des
    arbitrages suit les instances (le panneau Arbitrages est masqué avec elles)."""
    from app.models import Tenant

    julie = as_user("Julie Bernard")
    ids = {a["id"] for a in julie.get("/api/help").json()}
    assert {"comites", "arbitrages"} <= ids
    with db() as s:
        s.query(Tenant).update({Tenant.hidden_modules: ["governance", "instances"]})
        s.commit()
    ids = {a["id"] for a in julie.get("/api/help").json()}
    assert not ids & {"comites", "arbitrages"}  # #/comites : gouvernance ; module instances
    query = {"query": "comité de portefeuille dossier"}
    provider = script(calls(("search_help", query)), text("ok"))
    julie.post("/api/ai/ask", json={"question": "Le comité ?", "expert": "setlines"})
    read = json.dumps(provider.received[-1]["messages"], ensure_ascii=False)
    assert "tool_result" in read and "Le comité de portefeuille et son dossier" not in read
