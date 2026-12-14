"""Jeux de démonstration de la 0.2.1 (vérification par profils de la 0.2.0 : D1 à D4)."""

import pytest
from sqlalchemy import select

from app.models import Project


def test_d1_isabelle_has_the_lighting_agreement_to_give(as_user, db):
    """D1 : le parcours de l'élue se joue ; l'accord de l'Éclairage public LED (21 jours) attend
    Isabelle Moreau, sa commanditaire."""
    with db() as s:
        p = s.scalar(select(Project).where(Project.name == "Éclairage public LED"))
        assert p.sponsor_id is not None
    mine = as_user("Isabelle Moreau").get("/api/me/arbitrations").json()
    assert any("Éclairage" in (a.get("project") or "") for a in mine), mine


def test_d1_a_demo_in_place_gets_its_sponsors_back(as_user, db):
    """D1 : la démo vérifiée avait perdu les commanditaires d'Isabelle Moreau (aucun accord en
    attente) ; au redémarrage, une démonstration en place les retrouve, et la demande d'accord
    de l'éclairage public avec eux."""
    from app.models import ArbitrationRequest
    from demo.seed import SPONSORS, demo_tenant, seed_lifecycle

    with db() as s:
        for p in s.scalars(select(Project).where(Project.name.in_(SPONSORS))):
            p.sponsor_id, p.sponsor_gap = None, None
        s.query(ArbitrationRequest).filter(
            ArbitrationRequest.recipient_name == "Isabelle Moreau"
        ).delete()
        s.commit()
        seed_lifecycle(s, demo_tenant(s))
        s.commit()
    mine = as_user("Isabelle Moreau").get("/api/me/arbitrations").json()
    assert any(a["project"] == "Éclairage public LED" for a in mine), mine


def _member(anonymous, organisation, name):
    personas = anonymous.get("/api/auth/personas").json()
    person = next(
        p for p in personas if p["user"]["name"] == name and p["organisation"] == organisation
    )
    r = anonymous.post("/api/auth/demo", json={"user_id": person["user"]["id"]})
    assert r.status_code == 200
    return anonymous


def test_d2_workshop_sites_are_chained(anonymous, db):
    """D2 : sur Cuisine Durand, les tâches se suivent (« les suivantes suivent ») ; une
    démonstration en place reçoit les liens au redémarrage, une seule fois."""
    from app.models import Dependency, Tenant
    from demo.seed_workshop import NAME, seed_workshop_demo, seed_workshop_links

    with db() as s:
        seed_workshop_demo(s)
        s.commit()
        tenant = s.scalar(select(Tenant).where(Tenant.name == NAME))
        s.query(Dependency).filter(Dependency.tenant_id == tenant.id).delete()
        s.commit()
        seed_workshop_links(s)
        seed_workshop_links(s)
        s.commit()
    c = _member(anonymous, NAME, "Camille Morel")
    kitchen = next(p for p in c.get("/api/projects").json() if p["name"] == "Cuisine Durand")
    plan = c.get(f"/api/projects/{kitchen['id']}/plan").json()
    names = {t["id"]: t["name"] for t in plan["tasks"]}
    links = {(names[d["predecessor_id"]], names[d["successor_id"]]) for d in plan["dependencies"]}
    assert ("Pose des meubles", "Plan de travail") in links
    assert ("Finitions", "Réception avec le client") in links
    assert len(plan["dependencies"]) == len(links)


def test_d4_team_cards_name_a_person(anonymous, db):
    """D4 : au Service numérique, chaque carte d'une équipe est confiée à une personne
    (« qui fait quoi », filtre « Mes cartes »)."""
    from app.models import Task, Tenant
    from demo.seed_team import NAME, seed_team_demo

    with db() as s:
        seed_team_demo(s)
        s.commit()
        tenant = s.scalar(select(Tenant).where(Tenant.name == NAME))
        tasks = s.scalars(
            select(Task).where(Task.tenant_id == tenant.id, Task.team_id.is_not(None))
        ).all()
        assert tasks and all(t.assignee_id is not None for t in tasks)
    c = _member(anonymous, NAME, "Hugo Lambert")
    me = c.get("/api/auth/me").json()["user"]["id"]
    park = next(p for p in c.get("/api/projects").json() if p["name"].startswith("Renouvellement"))
    plan = c.get(f"/api/projects/{park['id']}/plan").json()
    assert any(t.get("assignee_id") == me for t in plan["tasks"]), "aucune carte à Hugo"


def test_claire_has_tasks_and_times_on_her_week(anonymous, db):
    """1.1.1 (retour du propriétaire, 13/12) : Claire Morel, cheffe du Service numérique, avait
    un pli « Ma semaine, temps passés » vide. Deux tâches lui sont confiées, avec des temps passés ;
    une démonstration en place les reçoit une seule fois."""
    from app.models import Task, Tenant, TimeEntry
    from demo.seed_team import LEAD_TASKS, NAME, seed_team_demo, seed_team_icons

    with db() as s:
        seed_team_demo(s)
        s.commit()
        tenant = s.scalar(select(Tenant).where(Tenant.name == NAME))
        times = s.query(TimeEntry).filter(TimeEntry.tenant_id == tenant.id).count()
        seed_team_icons(s)
        assert s.query(TimeEntry).filter(TimeEntry.tenant_id == tenant.id).count() == times
        names = {
            t.name
            for t in s.scalars(
                select(Task).where(Task.tenant_id == tenant.id, Task.owner == "Claire Morel")
            )
        }
        assert names == set(LEAD_TASKS)
    c = _member(anonymous, NAME, "Claire Morel")
    week = c.get("/api/me/time").json()
    assert {r["task"] for r in week["rows"]} >= set(LEAD_TASKS), week["rows"]
    # Des temps dès la semaine en cours, même un lundi (balayage de la 1.1.1, lundi 14/12)
    assert any(r["cells"] for r in week["rows"]), week["rows"]
    last = c.get("/api/me/time", params={"start": _monday_before()}).json()
    assert any(r["cells"] for r in last["rows"]), last["rows"]


def _monday_before() -> str:
    from datetime import date, timedelta

    today = date.today()
    return (today - timedelta(days=today.weekday() + 7)).isoformat()


@pytest.mark.parametrize("en", [False, True])
def test_d3_orvane_has_a_committee_a_decision_and_a_roi(anonymous, db, en):
    """D3 : le parcours PMO d'Orvane se joue (comité préparé, décision à rendre par Olivier
    Marchand, retour sur investissement de la demande acceptée) ; une démonstration en place les
    reçoit une seule fois."""
    from app.models import Benefit, Committee
    from demo.seed_company import NAME, seed_company_demo
    from demo.seed_company_en import NAME as EN_NAME
    from demo.seed_company_showcase import seed_company_showcase

    name = EN_NAME if en else NAME
    with db() as s:
        seed_company_demo(s, en=en)
        s.commit()
        from app.models import Tenant

        tenant = s.scalar(select(Tenant).where(Tenant.name == name))
        assert seed_company_showcase(s, tenant, en=en) == 0
        committees = s.scalars(select(Committee).where(Committee.tenant_id == tenant.id)).all()
        # Le comité de direction, et depuis la 0.8.2 une séance du comité d'investissement
        assert sorted(len(c.project_ids) for c in committees) == [1, 5]
        assert all(c.body_id for c in committees)
        roi = s.scalars(
            select(Benefit).where(Benefit.tenant_id == tenant.id, Benefit.request_id.is_not(None))
        ).all()
        assert [b.annual_value for b in roi] == [90_000]
    c = _member(anonymous, name, "Olivier Marchand")
    assert len(c.get("/api/me/arbitrations").json()) == 1
    assert len(c.get("/api/committees").json()) == 2


@pytest.mark.parametrize("en", [False, True])
def test_orvane_has_an_investment_request_for_its_committee(anonymous, db, en):
    """0.8.2 (lot 2d) : instances ouvertes, comité de direction et d'investissement, et une
    demande d'investissement chiffrée qui attend la séance."""
    from app.models import ArbitrationRequest, GoverningBody, Tenant
    from demo.seed_company import NAME, seed_company_demo
    from demo.seed_company_en import NAME as EN_NAME
    from demo.seed_company_showcase import seed_company_showcase

    name = EN_NAME if en else NAME
    with db() as s:
        seed_company_demo(s, en=en)
        s.commit()
        tenant = s.scalar(select(Tenant).where(Tenant.name == name))
        seed_company_showcase(s, tenant, en=en)  # rejouée : rien en double
        s.commit()
        assert tenant.bodies_enabled
        bodies = s.scalars(select(GoverningBody).where(GoverningBody.tenant_id == tenant.id)).all()
        assert len(bodies) == 2
        asked = s.scalars(
            select(ArbitrationRequest).where(
                ArbitrationRequest.tenant_id == tenant.id, ArbitrationRequest.kind == "investment"
            )
        ).all()
        assert len(asked) == 1 and float(asked[0].amount) == 450_000 and asked[0].body_id
        # Le montant n'est que dans `amount`, retiré selon le rôle (vérification des profils, 0.8.2)
        assert "450" not in asked[0].question
        from app.portfolio.snapshots import dates

        assert dates(s, tenant.id), "la revue de fin de cycle a besoin des photos du portefeuille"
    c = _member(anonymous, name, "Olivier Marchand")
    held = [
        x
        for x in c.get("/api/committees").json()
        if "investissement" in x["title"].lower() or "investment" in x["title"].lower()
    ]
    assert len(held) == 1
    dossier = c.get(f"/api/committees/{held[0]['id']}").json()
    pending = [p for line in dossier["lines"] for p in line["pending"]]
    assert [p["investment"] for p in pending] == [True] and pending[0]["amount"] == 450_000


def test_e3_a_craftsman_finds_a_site_template():
    """E3 : un artisan trouve un modèle de chantier, devis signé et réception protégés."""
    from datetime import date

    from app.models import MilestoneKind
    from app.planning.templates import BY_ID, for_sector

    assert "chantier" in [t.id for t in for_sector("private")]
    assert "chantier" not in [t.id for t in for_sector("public")]
    items = __import__("app.planning.templates", fromlist=["generate"]).generate(
        BY_ID["chantier"], date(2026, 12, 1), date(2027, 1, 15)
    )
    protected = {i.name for i in items if i.milestone_kind == MilestoneKind.contractual}
    assert {"Devis signé", "Réception avec le client"} <= protected


def test_e3_the_workshop_kanban_no_longer_shares_the_requests_screen_name(db):
    """E3 : le Kanban de l'Atelier ne s'appelle plus « Demandes … » comme l'écran ; une
    démonstration en place est renommée."""
    from app.models import Tenant
    from demo.seed_workshop import KANBAN, NAME, OLD_KANBAN, seed_workshop_demo, seed_workshop_links

    with db() as s:
        seed_workshop_demo(s)
        tenant = s.scalar(select(Tenant).where(Tenant.name == NAME))
        kanban = s.scalar(
            select(Project).where(Project.tenant_id == tenant.id, Project.name == KANBAN)
        )
        kanban.name = OLD_KANBAN
        s.flush()
        seed_workshop_links(s)
        assert kanban.name == KANBAN
