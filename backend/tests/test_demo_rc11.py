"""Jeu de démonstration de la rc.11 (issue #119) : « Répondre » et les risques transverses."""

from sqlalchemy import func, select

from app.models import Comment, CrossRisk, Notification
from demo.seed import demo_tenant, seed_cross_risks, seed_mentions

VENDOR = "Prestataire unique pour la maintenance des bâtiments"


def to_reply(client):
    items = client.get("/api/notifications").json()["items"]
    return [n for n in items if n["kind"] == "mention" and n["thread_type"]]


def cross_labels(client):
    return {r["label"] for r in client.get("/api/cross-risks").json()}


def test_julie_and_sophie_each_have_a_mention_they_can_answer(as_user):
    for name in ("Julie Bernard", "Sophie Garnier"):
        client = as_user(name)
        mentions = to_reply(client)
        assert len(mentions) == 1, name
        mention = mentions[0]
        assert mention["can_reply"], name
        assert mention["project_name"] == "Messagerie et agendas"
        answer = {"body": "Bien noté."}
        reply = client.post(f"/api/notifications/{mention['id']}/reply", json=answer)
        assert reply.status_code == 201, reply.text


def test_someone_else_does_not_receive_these_mentions(as_user):
    assert to_reply(as_user("Karim Benali")) == []


def test_cross_risks_show_in_their_scope_only(as_user):
    assert len(cross_labels(as_user("Sophie Garnier"))) == 2
    assert cross_labels(as_user("Marc Lefèvre")) == {VENDOR}
    assert cross_labels(as_user("Julie Bernard")) == set()


def test_seeding_again_changes_nothing(db):
    with db() as session:
        tenant = demo_tenant(session)

        def counts():
            return [
                session.scalar(
                    select(func.count()).select_from(model).where(model.tenant_id == tenant.id)
                )
                for model in (Notification, Comment, CrossRisk)
            ]

        before = counts()
        seed_mentions(session, tenant)
        seed_cross_risks(session, tenant)
        assert counts() == before


def test_top_risks_include_the_cross_risks_one_can_see(as_user):
    """rc.12 : « Récifs les plus critiques » compte aussi les risques transverses visibles."""

    def top_cross(name):
        top = as_user(name).get("/api/dashboard").json()["top_risks"] or []
        return {r["label"] for r in top if r["scope"] in ("direction", "portfolio")}

    assert VENDOR in top_cross("Marc Lefèvre")
    assert top_cross("Marc Lefèvre") <= {VENDOR}
    assert top_cross("Julie Bernard") == set()


def test_demo_has_pending_arbitrations_one_late(as_user):
    """rc.12 (lot ED) : la démonstration montre l'indicateur et un arbitrage en retard."""
    # Deux de Julie sur la messagerie, un d'Aurélie sur les espaces SharePoint (#389)
    mine = as_user("Sophie Garnier").get("/api/me/arbitrations").json()
    assert len(mine) == 3
    assert sum(1 for r in mine if r["late"]) == 1
    assert len(as_user("Marc Lefèvre").get("/api/me/arbitrations").json()) == 1
    assert as_user("Thomas Roux").get("/api/me/arbitrations").json() == []
    # La direction suit ceux des autres, pas ceux qu'elle doit rendre (déjà listés) : la toiture
    # à Marc, et les accords de commanditaire attendus d'Isabelle Moreau sur l'éclairage (0.1.2)
    # et d'Hélène Vidal sur le Portail citoyen (audit 0.1.10)
    pending = as_user("Sophie Garnier").get("/api/dashboard").json()["arbitrations"]
    assert pending["pending"] == 3
    assert {i["recipient"] for i in pending["items"]} == {
        "Marc Lefèvre",
        "Isabelle Moreau",
        "Hélène Vidal",
    }
