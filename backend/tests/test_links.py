"""Lot SJ (rc.19) : chaque « Ouvrir » mène à l'objet, pas seulement à son projet."""

from sqlalchemy import select

from app.core import links
from app.models import Notification, Project


def test_links_name_the_object():
    assert links.message("project", "#/projets/p", "c") == "#/projets/p?onglet=echanges&message=c"
    assert links.message("task", "#/projets/p/planning?tache=t", "c") == (
        "#/projets/p/planning?tache=t&message=c"
    )
    assert links.action("p", "a") == "#/projets/p?onglet=instances&action=a"
    assert links.decision("p", "d") == "#/projets/p?onglet=gouvernance&decision=d"
    assert links.arbitration("p", "r") == "#/projets/p?onglet=arbitrages&arbitrage=r"
    # La carte d'un projet en Kanban s'ouvre dans le Kanban (audit 0.1.18, P28)
    assert links.task("p", "t") == "#/projets/p/planning?tache=t"
    assert links.task("p", "t", kanban=True) == "#/projets/p/kanban?tache=t"


def test_every_seeded_notification_leads_to_its_object(client, db):
    """Retour du 3 novembre : une mention dans « Messagerie et agendas » ouvrait le projet."""
    with db() as s:
        rows = s.scalars(select(Notification)).all()
        assert rows
        for n in rows:
            if n.kind == "mention":
                assert "message=" in (n.link or ""), n.link
            if n.kind in ("action", "action-late"):
                assert "action=" in (n.link or ""), n.link
            if n.kind == "arbitration":
                assert "arbitrage=" in (n.link or ""), n.link


def test_a_new_mention_on_a_project_points_to_the_message(client, as_user, db):
    with db() as s:
        m365 = s.scalar(select(Project).where(Project.name == "Messagerie et agendas"))
        project_id = m365.id
    julie = next(
        p["user"]["id"]
        for p in client.get("/api/auth/personas").json()
        if p["user"]["name"] == "Julie Bernard"
    )
    sent = client.post(
        f"/api/threads/project/{project_id}/comments",
        json={"body": "Julie, peux-tu relire le plan de bascule ?", "mentions": [julie]},
    )
    assert sent.status_code == 201, sent.text
    comment_id = sent.json()["comments"][-1]["id"]
    with db() as s:
        n = s.scalar(select(Notification).where(Notification.key.like(f"mention:{comment_id}:%")))
        assert n.link == f"#/projets/{project_id}?onglet=echanges&message={comment_id}"


def test_deadlines_open_the_task_itself(as_user):
    for name in ("Karim Benali", "Julie Bernard", "Sophie Garnier"):
        deadlines = as_user(name).get("/api/dashboard").json()["deadlines"]
        for e in deadlines:
            assert (
                e["link"]
                == f"#/projets/{e['project_id']}/planning?tache=" + e["link"].split("=")[-1]
            )
            assert e["link"].split("=")[-1] != e["project_id"]
