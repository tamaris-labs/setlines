# ruff: noqa: F811 (fixtures importées des tests de la 0.3.4 et de L10)
"""Assistants et 0.5.3 (plan § 8), profil par profil : fil d'une demande et conformité lus par
les outils MCP `requests`, `project` et `portfolio`, et par l'assistant intégré ; un prestataire
ne lit ni fil ni conformité, aucun auteur de point n'est rendu, le contenu est marqué non fiable.

Outils cités : requests, project (include compliance), portfolio ; get_project, portfolio_summary.
"""

from test_ai import ask, fake  # noqa: F401 (fixture)
from test_compliance import add
from test_rights_034 import (  # noqa: F401 (fixtures)
    ADMIN,
    MANAGER,
    VENDOR,
    _rates,
    call,
    ok,
    open_for,
    people,
)

from app.ai.agent import nis2_line
from app.compliance.assistant import UNTRUSTED

M365 = "Messagerie et agendas"


def aipd(people):
    """L'AIPD posée sur tous les projets : sa portée par défaut est numérique (0.8.6)."""
    add(people[ADMIN], "aipd")


def test_project_and_portfolio_carry_compliance_without_authors(people, db):
    aipd(people)
    c = open_for(people, db, MANAGER)
    sheet = ok(c, "project", project=M365, include=["compliance"])
    state = sheet[0]["compliance"] if isinstance(sheet, list) else sheet["compliance"]
    assert state["checklists"] and state["content"] == UNTRUSTED
    point = state["checklists"][0]["points"][0]
    assert "author" not in point and point["state"] == "todo"
    gaps = ok(c, "portfolio")["compliance"]
    assert any(r["name"] == M365 for r in gaps["projects"])


def test_a_vendor_reads_neither_thread_nor_compliance(people, fake):
    """Un prestataire n'a pas d'accès MCP ; par l'assistant intégré, la conformité d'un projet où
    il a des tâches n'est pas rendue, comme à l'écran (404)."""
    aipd(people)
    for name in (MANAGER, VENDOR):
        provider = fake([("get_project", {"project": M365}), ("portfolio_summary", {})])
        answer = ask(people[name])
        if name == MANAGER:
            assert answer.status_code == 200 and '"checklists"' in provider.text
        else:
            assert answer.status_code != 200 or '"checklists"' not in provider.text


def test_the_requests_tool_gives_the_thread(people, db):
    sandrine = people[ADMIN]
    r = sandrine.post(
        "/api/requests", json={"title": "Portail familles", "need": "Inscriptions en ligne " * 2}
    ).json()
    sandrine.post(f"/api/requests/{r['id']}/comments", json={"comment": "Budget à confirmer"})
    c = open_for(people, db, ADMIN)
    detail = ok(c, "requests", request=str(r["number"]))
    thread = detail["thread"]
    assert thread["events"] and detail["content"] == UNTRUSTED
    assert [m["text"] for m in thread["messages"]] == ["Budget à confirmer"]


def test_the_expert_context_carries_the_nis2_status():
    assert "entité essentielle" in nis2_line("essential")
    assert "à déterminer" in nis2_line("unknown")
