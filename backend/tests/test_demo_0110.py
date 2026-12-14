"""Jeu de démonstration : les fonctions de la 0.1.10 ont de quoi se montrer (audit des jeux de
démonstration et du responsable d'équipe, 12 novembre 2026)."""

from sqlalchemy import select

from app.models import (
    ArbitrationRequest,
    ArbitrationStatus,
    ObjectLink,
    Project,
    Story,
    User,
)


def _flat(projects):
    out = []
    for p in projects:
        out.append(p)
        out.extend(_flat(p.get("children") or []))
    return out


def test_object_links_read_from_both_sides(as_user, db):
    """E32 : des liens entre objets, lisibles des deux côtés par la DSI et par Julie Bernard."""
    with db() as session:
        links = session.scalars(select(ObjectLink)).all()
    kinds = {k for link in links for k in (link.a_kind, link.b_kind)}
    assert len(links) >= 4
    assert {"task", "risk", "decision", "action", "request", "story"} <= kinds
    for name in ("Sophie Garnier", "Julie Bernard"):
        c = as_user(name)
        for link in links:
            one = c.get(f"/api/relations/{link.a_kind}/{link.a_id}")
            other = c.get(f"/api/relations/{link.b_kind}/{link.b_id}")
            assert one.status_code == 200 and other.status_code == 200, (name, link.a_kind)
            assert str(link.b_id) in {r["id"] for r in one.json()["links"]}, name
            assert str(link.a_id) in {r["id"] for r in other.json()["links"]}, name


def test_sponsors_and_a_request_for_the_dgs(db):
    """Commanditaires : l'intranet et un projet en préparation en ont un ; un accord attend la
    DGS (pas seulement la DSI ni l'élue aux travaux)."""
    with db() as session:
        projects = {p.name: p for p in session.scalars(select(Project))}
        names = {u.id: u.name for u in session.scalars(select(User))}
        assert names[projects["Création de l'intranet"].sponsor_id] == "Hélène Vidal"
        guichet = projects["Guichet unique des demandes d'urbanisme"]
        assert names[guichet.sponsor_id] == "Isabelle Moreau"
        pending = session.scalars(
            select(ArbitrationRequest).where(ArbitrationRequest.status == ArbitrationStatus.pending)
        ).all()
        dgs = [r for r in pending if r.recipient_name == "Hélène Vidal"]
        assert dgs and projects["Portail citoyen"].sponsor_gap
        assert {r.recipient_name for r in pending} - {"Sophie Garnier"}


def test_requester_follows_the_project_of_her_request(as_user):
    """« Où en est ma demande » (E20, D10) : Nadia Haddad lit le projet né de sa demande."""
    nadia = as_user("Nadia Haddad")
    intranet = next(
        p for p in _flat(nadia.get("/api/projects").json()) if p["name"] == "Création de l'intranet"
    )
    assert not intranet["masked"]
    assert nadia.get(f"/api/projects/{intranet['id']}").status_code == 200


def test_story_owners_carry_their_id(db):
    """La story RGAA portée par Julie Bernard compte chez elle : son identifiant est posé."""
    with db() as session:
        julie = session.scalar(select(User).where(User.name == "Julie Bernard"))
        stories = session.scalars(select(Story).where(Story.owner_name.is_not(None))).all()
        rgaa = next(s for s in stories if s.title.startswith("Accessibilité RGAA"))
        assert rgaa.owner_id == julie.id
        assert all(s.owner_id is not None for s in stories)
