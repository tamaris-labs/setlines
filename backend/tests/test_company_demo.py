"""Troisième démonstration : ETI fictive de services et d'ingénierie (lot PC, rc.20)."""

from datetime import date

import pytest
from sqlalchemy import select

from demo.seed import RECOMMENDED, reference_emails
from demo.seed_company import NAME, PEOPLE, seed_company_demo


@pytest.fixture()
def company_demo(db):
    with db() as s:
        assert seed_company_demo(s) is not None
        assert seed_company_demo(s) is None  # une seule fois
        s.commit()


def _as(anonymous, name):
    personas = anonymous.get("/api/auth/personas").json()
    person = next(p for p in personas if p["user"]["name"] == name)
    assert (
        anonymous.post("/api/auth/demo", json={"user_id": person["user"]["id"]}).status_code == 200
    )
    return anonymous


def flat(projects):
    out = []
    for p in projects:
        out += [p, *flat(p["children"])]
    return out


def test_seven_private_profiles_on_the_login_page(anonymous, company_demo):
    personas = [p for p in anonymous.get("/api/auth/personas").json() if p["organisation"] == NAME]
    assert len(personas) == len(PEOPLE) == 7
    assert {p["account_type"] for p in personas} == {"member", "guest"}
    assert any(p["recommended"] for p in personas)
    assert set(RECOMMENDED) <= reference_emails()


def test_the_pmo_sees_entities_clients_revenue_and_billable_time(anonymous, company_demo):
    c = _as(anonymous, "Olivier Marchand")
    me = c.get("/api/auth/me").json()
    assert me["tenant"] == NAME and me["sector"] == "private" and me["currency"] == "EUR"
    meta = c.get("/api/meta").json()
    assert meta["unit_label"] == "Entité" and len(meta["org_units"]) == 5
    projects = flat(c.get("/api/projects").json())
    # 8 projets du jeu initial, le programme « Autonomie numérique » et ses 8 projets (#389)
    assert len(projects) == 23  # dont « Services en ligne » et ses 5 équipes (0.6.6)
    clients = [p for p in projects if p["client_name"]]
    assert len(clients) == 4 and all(p["revenue_planned"] for p in clients)
    summary = c.get("/api/portfolio/summary").json()
    assert summary["client_projects"] == 4 and summary["revenue_planned"] == 1_400_000
    refonte = next(p for p in clients if p["name"] == "Refonte du SI logistique")
    # Marge calculée (P25, 0.5.0) : CA réalisé − achats facturés − temps valorisés, jours vendus
    assert refonte["margin_mode"] == "computed" and refonte["sold_days"] == 120
    costs = refonte["budget_spent"] + (refonte["margin_time_cost"] or 0)
    assert refonte["margin_actual"] == round(refonte["revenue_actual"] - costs, 2)
    assert 0 < refonte["margin_actual"] and refonte["consumed_days"] is not None
    time = c.get(f"/api/projects/{clients[0]['id']}/time").json()
    assert time["spent_days"] > 0 and time["billable_days"] == time["spent_days"]
    templates = [t["id"] for t in c.get("/api/templates").json()]
    assert templates[0] == "projet-client" and "travaux" not in templates


def test_rights_by_profile_in_the_company(anonymous, company_demo):
    # Directrice de BU : les montants de son entité seulement (les projets ouverts se lisent)
    leila = {
        p["name"]: p for p in flat(_as(anonymous, "Leïla Mansouri").get("/api/projects").json())
    }
    assert leila["Unité de méthanisation"]["revenue_planned"] == 680_000
    assert leila["Refonte du SI logistique"]["revenue_planned"] is None
    # Client invité : son projet, sans aucun montant
    pierre = flat(_as(anonymous, "Pierre Lemaire").get("/api/projects").json())
    assert [p["name"] for p in pierre] == ["Unité de méthanisation"]
    assert pierre[0]["revenue_planned"] is None and pierre[0]["budget_planned"] is None
    # Consultante : ses projets, sans les montants
    emma = flat(_as(anonymous, "Emma Girard").get("/api/projects").json())
    assert emma and all(p["margin_planned"] is None for p in emma)


# --- Jumeau anglais (lot PE, rc.20) ---


def test_the_english_twin_is_listed_in_english_and_fully_translated(anonymous, db):
    from sqlalchemy import select

    from app.models import OrgUnit, Project, Task, Tenant
    from demo.seed_company_en import EN
    from demo.seed_company_en import NAME as EN_NAME

    with db() as s:
        assert seed_company_demo(s) is not None
        assert seed_company_demo(s, en=True) is not None
        assert seed_company_demo(s, en=True) is None  # une seule fois
        s.commit()
        en = s.scalar(select(Tenant).where(Tenant.name == EN_NAME))
        assert en.plan_name == "Strategic plan" and en.sector == "private"
        texts = [
            *s.scalars(select(Project.name).where(Project.tenant_id == en.id)),
            *s.scalars(select(Task.name).where(Task.tenant_id == en.id)),
            *s.scalars(select(OrgUnit.name).where(OrgUnit.tenant_id == en.id)),
        ]
        assert texts and not [t for t in texts if t in EN and EN[t] != t]
    personas = anonymous.get("/api/auth/personas").json()
    by_org = {p["organisation"]: p["lang"] for p in personas}
    assert by_org[EN_NAME] == "en" and by_org[NAME] == "fr"
    english = [p for p in personas if p["organisation"] == EN_NAME]
    assert len(english) == 7 and any(p["recommended"] for p in english)


def test_the_english_twin_translates_people_and_roles(anonymous, db):
    """Lot SC (rc.21.1) : fonctions des personnes et rôles de l'écran de choix en anglais, sans
    toucher aux personnes de l'organisation française."""
    from demo.seed_company_en import NAME as EN_NAME

    with db() as s:
        seed_company_demo(s)
        seed_company_demo(s, en=True)
        s.commit()
    personas = anonymous.get("/api/auth/personas").json()
    english = [p for p in personas if p["organisation"] == EN_NAME]
    french = [p for p in personas if p["organisation"] == NAME]
    titles = {p["user"]["title"] for p in english}
    assert "Purchasing manager, Hydris Energy" in titles and "Chief executive officer" in titles
    assert not [t for t in titles if any(c in (t or "") for c in "éèêàçÉ")]
    summaries = " ".join(p["summary"] for p in english)
    assert "Lead · the whole organisation" in summaries and "Administrator" in summaries
    for word in ("Pilote", "toute l'organisation", "Lecteur", "Responsable", "Administrateur"):
        assert word not in summaries, word
    # L'organisation française garde ses fonctions et ses rôles en français
    assert "Directrice générale" in {p["user"]["title"] for p in french}
    assert any("Pilote" in p["summary"] for p in french)


def test_the_company_shows_npv_and_running_costs(anonymous, company_demo):
    """rc.21.1 (SH, D3) : VAN et TRI activés dans le jeu « entreprise », avec un exemple."""
    pmo = _as(anonymous, "Olivier Marchand")
    erp = next(
        p
        for p in flat(pmo.get("/api/projects").json())
        if p["name"] == "Déploiement de l'ERP groupe"
    )
    roi = pmo.get(f"/api/projects/{erp['id']}/roi").json()
    assert roi["npv_enabled"] is True and roi["running_cost"] == 90_000
    assert roi["net_annual_gain"] == 90_000 and len(roi["cash_flows"]) == 7
    assert roi["npv"] is not None


# --- Projet Scrum de l'entreprise (0.1.3, #272) ---


def test_the_b2b_portal_is_run_in_scrum_with_sprints_and_backlog(anonymous, company_demo):
    c = _as(anonymous, "Julien Faure")
    portal = next(
        p for p in flat(c.get("/api/projects").json()) if p["name"] == "Portail client B2B"
    )
    assert portal["method"] == "scrum" and 0 < portal["progress"] < 100
    agile = c.get(f"/api/projects/{portal['id']}/agile").json()
    assert agile["can_edit"] and agile["current_sprint_id"]
    sprints = agile["sprints"]
    states = [s["status"] for s in sprints if s["kind"] == "sprint"]
    assert states.count("closed") == 3 and "active" in states and "planned" in states
    closed = [s for s in sprints if s["status"] == "closed" and s["kind"] == "sprint"]
    assert all(s["done_points"] for s in closed)
    stories = agile["stories"]
    metrics = c.get(f"/api/projects/{portal['id']}/agile/metrics")
    assert metrics.status_code == 200
    assert len(stories) == 20 and any(s["sprint_id"] is None for s in stories)
    assert all(s["epic_id"] for s in stories if s["sprint_id"])


def test_the_english_b2b_portal_backlog_is_translated(db):
    from sqlalchemy import select

    from app.models import Epic, RetroItem, Sprint, Story, Tenant, WorkItem
    from demo.seed_company_en import NAME as EN_NAME

    with db() as s:
        seed_company_demo(s, en=True)
        s.commit()
        en = s.scalar(select(Tenant).where(Tenant.name == EN_NAME))
        sprints = select(Sprint.id).where(Sprint.tenant_id == en.id)
        texts = [
            *s.scalars(select(Story.title).where(Story.tenant_id == en.id)),
            *s.scalars(select(Epic.name).where(Epic.tenant_id == en.id)),
            *s.scalars(select(Sprint.goal).where(Sprint.tenant_id == en.id)),
            *s.scalars(select(Sprint.notes).where(Sprint.tenant_id == en.id)),
            *s.scalars(select(Sprint.name).where(Sprint.tenant_id == en.id)),
            *s.scalars(select(WorkItem.title).where(WorkItem.tenant_id == en.id)),
            *s.scalars(select(RetroItem.text).where(RetroItem.sprint_id.in_(sprints))),
        ]
        texts = [t for t in texts if t]
        assert len(texts) > 30
        assert not [t for t in texts if any(ch in t for ch in "éèêàçÉ")], texts


def test_scoring_criteria_speak_to_a_company(db, company_demo):
    """0.1.14 : ni « habitants », ni « élus », ni « mandat » dans les critères d'une entreprise."""
    from sqlalchemy import select

    from app.models import RequestCriterion, Tenant

    with db() as s:
        tenant = s.scalar(select(Tenant).where(Tenant.name == NAME))
        criteria = s.scalars(
            select(RequestCriterion).where(RequestCriterion.tenant_id == tenant.id)
        ).all()
    assert len(criteria) == 5
    text = " ".join(f"{c.name} {c.description}" for c in criteria)
    assert "clients" in text and "plan stratégique" in text
    assert not any(word in text for word in ("habitants", "élus", "mandat"))


def test_english_demo_accounts_speak_english(db):
    """P28 (0.1.20, audit PMO A11) : les comptes de la démonstration anglaise ont leur langue."""
    from sqlalchemy import select

    from app.models import User
    from demo.seed_company import DOMAIN
    from demo.seed_company_en import DOMAIN as EN_DOMAIN

    with db() as s:
        seed_company_demo(s)
        seed_company_demo(s, en=True)
        s.commit()
        english = s.scalars(select(User).where(User.email.like(f"%@{EN_DOMAIN}"))).all()
        french = s.scalars(select(User).where(User.email.like(f"%@{DOMAIN}"))).all()
        assert english and all(u.language == "en" for u in english)
        assert french and all(u.language is None for u in french)


def test_the_biogas_plant_shows_links_and_its_reference(db):
    """P2 : l'unité de méthanisation montre liens, chemin critique et écart à la référence, en
    français comme dans le jumeau anglais."""
    from app.models import Dependency, Project
    from demo.seed_company import LINKED_PROJECT, LINKED_SLIP, seed_company_demo

    with db() as s:
        seed_company_demo(s)
        s.commit()
        project = s.scalar(select(Project).where(Project.name == LINKED_PROJECT))
        links = s.scalars(select(Dependency).where(Dependency.project_id == project.id)).all()
        assert len(links) == 4  # quatre tâches et le procès-verbal, enchaînés
        by_id = {t.id: t for t in project.tasks}
        assert all(
            by_id[x.predecessor_id].end_date <= by_id[x.successor_id].start_date for x in links
        )
        ref = project.reference
        assert project.launched_at and ref["tasks"]
        end = date.fromisoformat(ref["end_date"])
        assert (project.end_date - end).days == LINKED_SLIP
