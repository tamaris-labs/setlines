"""Reprise d'un backlog par fichier CSV (0.6.3, lot 1, D12) : lecture pure, puis l'API."""

import io
import uuid

import pytest
from sqlalchemy import func, select
from test_rights import named

from app.agile.backlog_import import read_backlog
from app.core.tables import ImportError_
from app.models import Epic, Story, StoryKind, StoryStatus, User

JIRA = (
    "Summary,Issue key,Issue id,Issue Type,Status,Assignee,Parent,Parent summary,"
    "Story point estimate,Labels,Labels,Description\n"
    "Parcours d'inscription,PORT-1,2001,Epic,To Do,,,,,,,\n"
    "Page d'accueil,PORT-2,2002,Story,In Progress,Julie Bernard,2001,Parcours d'inscription,5,"
    "front,urgent,Le texte\n"
    "Bouton cassé,PORT-3,2003,Bug,To Do,julie.bernard@demo.setline.fr,2001,"
    "Parcours d'inscription,2,,,\n"
    "Mettre à jour la CI,PORT-4,2004,Task,Done,Personne Externe,,,1,,,\n"
    "Idée abandonnée,PORT-5,2005,Story,Cancelled,,,,,,,\n"
    "=cmd|' /C calc'!A0,PORT-6,2006,Story,To Do,,,,3,,,\n"
    "Points libres,PORT-7,2007,Story,To Do,,,,beaucoup,,,\n"
)
LINEAR = (
    "ID,Team,Title,Description,Status,Estimate,Priority,Project,Assignee,Labels,Parent issue\n"
    "ENG-1,Eng,Moteur de recherche,,Todo,3,High,Recherche,Thomas Roux,front,\n"
    "ENG-2,Eng,Index des documents,,Done,2,Low,Recherche,,,ENG-1\n"
    "ENG-3,Eng,Doublon à ignorer,,Duplicate,,,,,,\n"
)
GITHUB = (
    "Number,Title,State,Labels,Assignees,Milestone,Body\n"
    "41,Corriger la pagination,open,bug,thomas.roux@demo.setline.fr,Version 1,Détail\n"
    "42,Documenter l'API,closed,,,Version 1,\n"
)


def post(client, pid, content, route="", name="backlog.csv", **data):
    return client.post(
        f"/api/projects/{pid}/backlog/import{route}",
        files={"file": (name, io.BytesIO(content.encode()))},
        data=data,
    )


def portail(client):
    return uuid.UUID(named(client, "Portail citoyen")["id"])


def count(db, pid, model):
    with db() as s:
        return s.scalar(select(func.count()).select_from(model).where(model.project_id == pid))


# --- Lecture pure ---


def test_jira_tickets_become_stories_with_epic_by_name_and_neutralised_titles():
    b = read_backlog(JIRA.encode())
    assert b.source == "jira"
    stories = [t for t in b.tickets if not t.is_epic]
    assert [t.title for t in stories][:2] == ["Page d'accueil", "Bouton cassé"]
    first, bug, task, *_ = stories
    assert (first.kind, first.status, first.points) == (StoryKind.story, StoryStatus.doing, 5)
    assert first.epic == "Parcours d'inscription" and first.labels == ["front", "urgent"]
    assert bug.kind == StoryKind.bug and bug.email == "julie.bernard@demo.setline.fr"
    assert task.kind == StoryKind.tech and task.status == StoryStatus.done
    assert (6, "ticket annulé ou doublon : non repris") in b.rejected
    formula = next(t for t in stories if t.key == "PORT-6")
    assert formula.title.startswith("'=cmd")
    assert any("points illisibles" in n for _, n in b.corrected)
    assert b.mapping["title"] == "Summary" and b.mapping["epic_name"] == "Parent summary"


def test_the_epic_comes_from_the_parent_key_when_the_name_is_missing():
    text = (
        "Summary,Issue key,Issue id,Issue Type,Status,Parent\n"
        "Grande épopée,A-1,11,Epic,To Do,\n"
        "Une story,A-2,12,Story,To Do,11\n"
        "Une sous-tâche,A-3,13,Sub-task,To Do,12\n"
        "Orpheline,A-4,14,Story,To Do,A-99\n"
    )
    stories = {t.title: t for t in read_backlog(text.encode()).tickets}
    assert stories["Une story"].epic == "Grande épopée"
    assert stories["Une sous-tâche"].epic == "Grande épopée"  # remonte jusqu'à l'epic
    assert stories["Orpheline"].epic is None


def test_linear_and_github_are_recognised():
    linear = read_backlog(LINEAR.encode())
    assert linear.source == "linear"
    first, second = (t for t in linear.tickets)
    assert first.epic == "Recherche" and first.points == 3 and first.assignee == "Thomas Roux"
    assert second.status == StoryStatus.done
    assert [r[0] for r in linear.rejected] == [4]
    github = read_backlog(GITHUB.encode())
    assert github.source == "github"
    bug, doc = github.tickets
    assert bug.email == "thomas.roux@demo.setline.fr" and bug.epic == "Version 1"
    assert doc.status == StoryStatus.done  # « closed »


def test_a_file_without_a_title_column_is_refused():
    with pytest.raises(ImportError_, match="titre"):
        read_backlog(b"Foo;Bar\n1;2\n")


# --- API ---


def test_preview_says_the_source_and_what_it_found(client):
    pid = portail(client)
    out = post(client, pid, JIRA, "/preview")
    assert out.status_code == 200, out.text
    body = out.json()
    assert body["source"] == "jira" and body["row_count"] == 5
    assert body["mapping"]["points"] == "Story point estimate"
    assert body["rows"][0]["title"] == "Page d'accueil"
    assert body["epics"] == ["Parcours d'inscription"]
    assert post(client, pid, "Foo;Bar\n1;2\n", "/preview").status_code == 422
    assert post(client, pid, JIRA, "/preview", name="export.xlsx").status_code == 422


def test_dry_run_writes_nothing_and_matches_the_real_import(client, db):
    pid = portail(client)
    before = (count(db, pid, Story), count(db, pid, Epic))
    dry = post(client, pid, JIRA, dry_run="true")
    assert dry.status_code == 200, dry.text
    assert dry.json()["dry_run"] is True
    assert (count(db, pid, Story), count(db, pid, Epic)) == before
    real = post(client, pid, JIRA)
    assert real.status_code == 201, real.text
    for key in ("imported", "epics_created", "epics_reused", "assigned", "assigned_as_text"):
        assert real.json()[key] == dry.json()[key], key
    assert real.json()["rejected"] == dry.json()["rejected"]
    assert real.json()["dry_run"] is False
    assert count(db, pid, Story) == before[0] + real.json()["imported"]
    assert count(db, pid, Epic) == before[1] + real.json()["epics_created"]


def test_import_links_people_and_epics_without_creating_accounts(client, db):
    pid = portail(client)
    with db() as s:
        users_before = s.scalar(select(func.count()).select_from(User))
    out = post(client, pid, JIRA)
    assert out.status_code == 201, out.text
    body = out.json()
    # Julie par son nom, puis par son courriel ; l'externe reste en texte
    assert body["assigned"] == 2 and body["assigned_as_text"] == 1
    assert body["epics_created"] == 1 and body["epics_reused"] == 0
    with db() as s:
        assert s.scalar(select(func.count()).select_from(User)) == users_before
        julie = s.scalar(select(User).where(User.email == "julie.bernard@demo.setline.fr"))
        rows = {x.title: x for x in s.scalars(select(Story).where(Story.project_id == pid))}
        epic = s.scalar(
            select(Epic).where(Epic.project_id == pid, Epic.name == "Parcours d'inscription")
        )
        assert (
            rows["Page d'accueil"].owner_id == julie.id
            and rows["Page d'accueil"].epic_id == epic.id
        )
        assert (
            rows["Bouton cassé"].owner_id == julie.id and rows["Bouton cassé"].kind == StoryKind.bug
        )
        external = rows["Mettre à jour la CI"]
        assert external.owner_id is None and external.owner_name == "Personne Externe"
        assert external.status == StoryStatus.done and external.done_at is not None
        assert "'=cmd|' /C calc'!A0" in rows
    # Rejouer le même fichier : rien n'est doublé, l'epic existante est retrouvée par son nom
    again = post(client, pid, JIRA).json()
    assert again["imported"] == 0 and again["epics_created"] == 0 and again["epics_reused"] == 1
    assert any("déjà dans le backlog" in r["reason"] for r in again["rejected"])
    other = post(
        client,
        pid,
        "Summary,Parent summary\nNouvelle story,Parcours d'inscription\n",
    ).json()
    assert other["imported"] == 1 and other["epics_created"] == 0 and other["epics_reused"] == 1


def test_known_labels_are_kept_and_unknown_ones_are_reported(client, db):
    pid = portail(client)
    label = client.post("/api/labels", json={"name": "Front"})
    assert label.status_code in (200, 201), label.text
    out = post(client, pid, JIRA).json()
    notes = [c["note"] for c in out["corrected"]]
    assert any("« urgent » inconnue" in n for n in notes)
    assert not any("« front » inconnue" in n for n in notes)
    with db() as s:
        story = s.scalar(
            select(Story).where(Story.project_id == pid, Story.title == "Page d'accueil")
        )
        assert len(story.labels) == 1


def test_linear_and_github_files_import(client, db):
    pid = portail(client)
    linear = post(client, pid, LINEAR).json()
    assert linear["imported"] == 2 and linear["epics_created"] == 1
    assert [r["row"] for r in linear["rejected"]] == [4]
    github = post(client, pid, GITHUB).json()
    assert github["imported"] == 2 and github["assigned"] + github["assigned_as_text"] == 1
    with db() as s:
        done = s.scalar(
            select(Story).where(Story.project_id == pid, Story.title == "Documenter l'API")
        )
        assert done.status == StoryStatus.done


def test_a_waterfall_project_has_no_backlog_to_import(client):
    m365 = named(client, "Messagerie et agendas")["id"]
    assert post(client, m365, JIRA).status_code == 409
