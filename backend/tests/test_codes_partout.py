"""Codes courts partout (1.2.0, docs/etudes/codes-courts/README.md) : le code devant le nom
partout où un objet est cité, dans les réponses de l'API, les exports PDF, l'ordre du jour et le
compte rendu des comités, et l'objet des courriels (« [Setlines] [T-45] … »)."""

import io
import re

from sqlalchemy import select
from test_rights import flat, named

from app.collaboration import notify as notify_module
from app.collaboration.notify import notify
from app.core import auth
from app.core.codes import with_code
from app.models import Tenant, User

CODE = {
    "project": r"P-\d+",
    "program": r"P-\d+",
    "phase": r"T-\d+",
    "task": r"T-\d+",
    "milestone": r"T-\d+",
    "story": r"S-\d+",
    "action": r"A-\d+",
    "decision": r"DC-\d+",
}


def pdf_text(response) -> str:
    from pypdf import PdfReader

    assert response.status_code == 200, response.text
    return "\n".join(p.extract_text() for p in PdfReader(io.BytesIO(response.content)).pages)


def test_with_code_puts_the_code_before_the_name():
    assert with_code("T-45", "Recette") == "T-45 Recette"
    assert with_code(None, "Recette") == "Recette"


# --- Réponses de l'API ---


def test_search_gives_the_code_of_each_task(client):
    pid = named(client, "Messagerie et agendas")["id"]
    task = next(
        t for t in client.get(f"/api/projects/{pid}/plan").json()["tasks"] if t["kind"] == "task"
    )
    found = client.get("/api/search", params={"q": task["name"][:12]}).json()["tasks"]
    hit = next(t for t in found if t["id"] == task["id"])
    assert hit["code"] == task["code"] and re.fullmatch(r"T-\d+", hit["code"])


def test_breadcrumb_gives_the_code_of_each_level(client):
    child = next(p for p in flat(client.get("/api/projects").json()) if p["parent_id"])
    d = client.get(f"/api/projects/{child['id']}").json()
    assert d["breadcrumb"]
    for level in d["breadcrumb"]:
        assert re.fullmatch(r"P-\d+", level["code"]), level


def test_task_thread_and_project_context_give_codes(client):
    pid = named(client, "Messagerie et agendas")["id"]
    task = next(
        t for t in client.get(f"/api/projects/{pid}/plan").json()["tasks"] if t["kind"] == "task"
    )
    nodes = client.get(f"/api/tasks/{task['id']}/thread").json()["nodes"]
    for node in nodes:
        if node["kind"] == "request":
            assert node.get("code") is None  # déjà dans son titre
            continue
        assert re.fullmatch(CODE[node["kind"]], node["code"]), node
    assert next(n for n in nodes if n["kind"] == "task")["code"] == task["code"]

    context = client.get(f"/api/context/project/{pid}").json()
    project = next(s for s in context["trail"] if s["kind"] == "project")
    assert re.fullmatch(r"P-\d+", project["code"])
    if context["next_milestone"]:
        assert re.fullmatch(r"T-\d+", context["next_milestone"]["code"])
    for mark in context["marks"]:
        if mark["kind"] == "decision":
            assert re.fullmatch(r"DC-\d+", mark["code"])


def test_risk_task_and_problem_action_carry_codes(client, as_user):
    """La tâche menacée d'un risque a son code ; l'action « Problème » cite le risque traité par
    son code et son libellé, seulement pour qui voit les risques du projet."""
    julie = as_user("Julie Bernard")
    pid = named(julie, "Messagerie et agendas")["id"]
    milestone = julie.get(f"/api/projects/{pid}").json()["milestones"][0]
    made = julie.post(
        f"/api/projects/{pid}/risks",
        json={"label": "Licences en retard", "task_id": milestone["id"], "state": "occurred"},
    )
    assert made.status_code == 201, made.text
    risk = made.json()
    assert risk["task"]["code"] == milestone["code"] and milestone["code"].startswith("T-")
    seen = 0
    for name in ["Julie Bernard", "Thomas Roux", "Nadia Haddad", "Hélène Vidal", "Antoine Pagès"]:
        person = as_user(name)
        got = person.get(f"/api/projects/{pid}/actions")
        if got.status_code != 200:
            continue
        sees_risks = person.get(f"/api/projects/{pid}").json()["access"]["can_see_risks"]
        action = next(a for a in got.json() if a["risk_id"] == risk["id"])
        if sees_risks:
            seen += 1
            assert action["risk_code"] == risk["code"] and action["risk_label"] == risk["label"]
        else:
            assert action["risk_code"] is None and action["risk_label"] is None, name
            assert "Licences en retard" not in str(action.get("risk_label"))
    assert seen >= 2


# --- Comités : décisions, ordre du jour, PDF ---


def test_committee_decisions_have_their_code_in_the_answer_and_the_pdf(as_user):
    sophie = as_user("Sophie Garnier")
    made = sophie.post("/api/committees", json={"title": "Revue", "held_on": "2026-12-01"}).json()
    pid = next(x["id"] for x in made["lines"] if not x["masked"] and x["link"])
    url = f"/api/committees/{made['id']}/decisions"
    out = sophie.post(url, json={"project_id": pid, "text": "Renfort d'un mois"}).json()
    taken = next(d for d in out["decisions"] if d["text"] == "Renfort d'un mois")
    assert re.fullmatch(r"DC-\d+", taken["code"])
    text = pdf_text(sophie.get(f"/api/committees/{made['id']}/dossier.pdf"))
    assert taken["code"] in text


def test_default_agenda_puts_the_milestone_codes_before_their_names(as_user):
    julie = as_user("Julie Bernard")
    pid = named(julie, "Messagerie et agendas")["id"]
    created = julie.post(
        f"/api/projects/{pid}/meetings",
        json={"kind": "copil", "scheduled_at": "2027-02-15T14:00:00", "participant_ids": []},
    )
    assert created.status_code == 201, created.text
    for item in created.json()["agenda"]:
        if item["title"].startswith("Jalons à venir : "):
            names = item["title"].removeprefix("Jalons à venir : ").split(", ")
            assert all(re.match(r"T-\d+ ", n) for n in names), item["title"]


# --- Exports PDF ---


def test_project_dossier_pdf_shows_the_codes(client):
    pid = named(client, "Messagerie et agendas")["id"]
    d = client.get(f"/api/projects/{pid}").json()
    text = pdf_text(client.get(f"/api/projects/{pid}/dossier.pdf"))
    assert "Code" in text
    assert d["code"] in text
    tasks = client.get(f"/api/projects/{pid}/plan").json()["tasks"]
    assert tasks[0]["code"] in text
    for m in d["milestones"][:2]:
        assert m["code"] in text
    for r in d["risks"][:2]:
        assert r["code"] in text


def test_portfolio_dashboard_pdf_shows_project_codes(client):
    text = pdf_text(client.get("/api/portfolio/dashboard.pdf"))
    assert "Code" in text and re.search(r"P-\d+", text)


# --- Objet des courriels ---


def test_email_subject_carries_the_code(db, monkeypatch):
    sent = []
    monkeypatch.setattr(notify_module, "send_mail", lambda *a, **k: sent.append(a))
    with db() as s:
        user = s.scalar(select(User).where(User.name == "Julie Bernard"))
        tenant = s.scalar(select(Tenant).where(Tenant.is_demo))
        n = notify(
            s,
            auth.get_settings(),
            tenant.id,
            user.id,
            key="test-code",
            kind="task",
            title="Tâche confiée : Recette",
            urgent=True,
            code="T-45",
        )
        # Le titre dans l'application ne change pas : il se traduit par gabarit
        assert n is not None and n.title == "Tâche confiée : Recette"
        s.commit()
    assert sent[-1][2] == "[Setlines] [T-45] Tâche confiée : Recette"


def test_a_mention_on_a_task_mails_its_code(as_user, monkeypatch):
    """La mention sur une tâche passe son code à `notify` : il ira dans l'objet du courriel
    (envoyé tout de suite quand la mention a une adresse de réponse, sinon dans le résumé)."""
    from app.collaboration import discussion

    calls = []
    real = discussion.notify

    def spy(*args, **kwargs):
        calls.append(kwargs)
        return real(*args, **kwargs)

    monkeypatch.setattr(discussion, "notify", spy)
    julie = as_user("Julie Bernard")
    pid = named(julie, "Messagerie et agendas")["id"]
    task = next(
        t for t in julie.get(f"/api/projects/{pid}/plan").json()["tasks"] if t["kind"] == "task"
    )
    thomas_id = as_user("Thomas Roux").get("/api/auth/me").json()["user"]["id"]
    julie = as_user("Julie Bernard")
    r = julie.post(
        f"/api/threads/task/{task['id']}/comments", json={"body": "a", "mentions": [thomas_id]}
    )
    assert r.status_code == 201, r.text
    mention = next(c for c in calls if c["kind"] == "mention")
    assert mention["code"] == task["code"]
