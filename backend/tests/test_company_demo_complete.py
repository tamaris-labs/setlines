"""Démonstration d'entreprise complète (audit rc.24, B-05, constat S-08) : aucun écran de la carte
de connexion d'Olivier Marchand n'est vide ; TRI d'exemple plausible ; jumeau anglais identique."""

from datetime import UTC, datetime, timedelta

from sqlalchemy import func, select

from app.models import (
    Action,
    Baseline,
    Benefit,
    BudgetLine,
    BudgetSection,
    Contract,
    Decision,
    Meeting,
    MeetingNote,
    Project,
    PurchaseOrder,
    Request,
    RequestEvent,
    RequestStatus,
    Risk,
    Tenant,
    Theme,
    WeatherReport,
)
from app.portfolio.roi import Gain, compute
from demo.seed_company import NAME, seed_company_demo

DECIDED = (RequestStatus.accepted, RequestStatus.rejected, RequestStatus.on_hold)


def _as(anonymous, name):
    personas = anonymous.get("/api/auth/personas").json()
    person = next(p for p in personas if p["user"]["name"] == name)
    assert (
        anonymous.post("/api/auth/demo", json={"user_id": person["user"]["id"]}).status_code == 200
    )
    return anonymous


def _flat(projects):
    out = []
    for p in projects:
        out += [p, *_flat(p["children"])]
    return out


def _counts(s, tenant_id):
    def n(model, *where):
        return s.scalar(
            select(func.count()).select_from(model).where(model.tenant_id == tenant_id, *where)
        )

    return {
        "projects": n(Project),
        "objectives": n(Project, Project.objective.is_not(None)),
        "plan_tiers": n(Project, Project.plan_tier.is_not(None)),
        "risks": n(Risk),
        "requests_decided": n(Request, Request.status.in_(DECIDED)),
        "requests_open": n(Request, Request.status.not_in(DECIDED)),
        "meetings": n(Meeting),
        "capex": n(BudgetLine, BudgetLine.section == BudgetSection.investment),
        "opex": n(BudgetLine, BudgetLine.section == BudgetSection.operating),
        "contracts": n(Contract),
        "orders": n(PurchaseOrder),
        "baselines": n(Baseline),
        "weather_reports": n(WeatherReport),
        "benefits": n(Benefit),
    }


def test_the_company_demo_has_something_on_every_screen(db):
    with db() as s:
        seed_company_demo(s)
        s.commit()
        tenant = s.scalar(select(Tenant).where(Tenant.name == NAME))
        got = _counts(s, tenant.id)
        # 8 projets du jeu initial, le programme « Autonomie numérique » et ses 8 projets (#389)
        assert got["projects"] == 23 and got["objectives"] == 23
        assert got["risks"] >= 10
        assert got["requests_decided"] >= 1 and got["requests_open"] >= 1
        assert got["meetings"] >= 2
        assert got["capex"] >= 1 and got["opex"] >= 1
        assert got["contracts"] >= 1 and got["orders"] >= 1
        assert got["baselines"] == 1 and got["plan_tiers"] >= 5
        assert got["benefits"] >= 8
        # Une météo des dix derniers jours par projet : aucun « pas de mise à jour »
        recent = datetime.now(UTC) - timedelta(days=10)
        for p in s.scalars(select(Project).where(Project.tenant_id == tenant.id)):
            last = max(
                r.created_at.replace(tzinfo=r.created_at.tzinfo or UTC)
                for r in s.scalars(select(WeatherReport).where(WeatherReport.project_id == p.id))
            )
            assert last > recent, p.name


def test_olivier_marchand_sees_the_filled_screens(anonymous, db):
    with db() as s:
        seed_company_demo(s)
        s.commit()
    c = _as(anonymous, "Olivier Marchand")
    projects = _flat(c.get("/api/projects").json())
    assert (
        len(projects) == 23
    )  # dont « Autonomie numérique » (8 projets) et « Services en ligne » (5)
    requests = c.get("/api/requests").json()
    statuses = {r["status"] for r in requests}
    assert statuses & {"accepted", "rejected", "on_hold"}
    assert statuses - {"accepted", "rejected", "on_hold"}
    suppliers = c.get("/api/suppliers").json()
    assert suppliers
    quality = c.get("/api/quality").json()
    codes = {f["code"] for p in quality["projects"] for f in p["findings"]}
    assert not codes & {"no_objective", "stale"}


def test_the_example_irr_is_plausible(db):
    with db() as s:
        seed_company_demo(s)
        s.commit()
        tenant = s.scalar(select(Tenant).where(Tenant.name == NAME))
        checked = 0
        for p in s.scalars(select(Project).where(Project.tenant_id == tenant.id)):
            gains = [
                Gain(b.annual_value, b.annual_value_actual, b.value_years)
                for b in s.scalars(select(Benefit).where(Benefit.project_id == p.id))
                if b.nature == "financial"
            ]
            if not gains:
                continue
            running = float(p.running_maintenance or 0) + float(p.running_licences or 0)
            figures = compute(float(p.budget_planned or 0), None, gains, running, rate=0.04)
            assert figures["irr"] is not None and figures["irr"] < 0.5, p.name
            checked += 1
        # Les deux exemples d'origine, les cinq projets du programme qui portent un gain (#389)
        # et le jumeau numérique, chiffré depuis sa demande (0.2.1, D3)
        assert checked == 8


def test_the_english_twin_has_the_same_objects_as_the_french_demo(db):
    from demo.seed_company_en import NAME as EN_NAME

    with db() as s:
        seed_company_demo(s)
        seed_company_demo(s, en=True)
        s.commit()
        fr = s.scalar(select(Tenant).where(Tenant.name == NAME))
        en = s.scalar(select(Tenant).where(Tenant.name == EN_NAME))
        assert _counts(s, fr.id) == _counts(s, en.id)
        texts = [
            *s.scalars(select(Risk.label).where(Risk.tenant_id == en.id)),
            *s.scalars(select(Request.title).where(Request.tenant_id == en.id)),
            *s.scalars(select(Benefit.label).where(Benefit.tenant_id == en.id)),
            *s.scalars(select(BudgetLine.label).where(BudgetLine.tenant_id == en.id)),
            *s.scalars(select(PurchaseOrder.label).where(PurchaseOrder.tenant_id == en.id)),
            *s.scalars(select(Meeting.title).where(Meeting.tenant_id == en.id)),
            *s.scalars(select(Meeting.summary).where(Meeting.tenant_id == en.id)),
            *s.scalars(select(Risk.action).where(Risk.tenant_id == en.id)),
            *s.scalars(select(Request.need).where(Request.tenant_id == en.id)),
            *s.scalars(select(Request.benefits).where(Request.tenant_id == en.id)),
            *s.scalars(select(Request.decision_note).where(Request.tenant_id == en.id)),
            *s.scalars(select(WeatherReport.comment).where(WeatherReport.tenant_id == en.id)),
            *s.scalars(select(Project.objective).where(Project.tenant_id == en.id)),
            *s.scalars(select(Theme.name).where(Theme.tenant_id == en.id)),
            *s.scalars(select(Contract.title).where(Contract.tenant_id == en.id)),
            *s.scalars(select(Decision.text).where(Decision.tenant_id == en.id)),
            *s.scalars(
                select(RequestEvent.comment).where(
                    RequestEvent.request_id.in_(
                        select(Request.id).where(Request.tenant_id == en.id)
                    )
                )
            ),
            *s.scalars(select(Action.text).where(Action.tenant_id == en.id)),
            *s.scalars(
                select(MeetingNote.text).where(
                    MeetingNote.meeting_id.in_(select(Meeting.id).where(Meeting.tenant_id == en.id))
                )
            ),
        ]
        texts = [t for t in texts if t]
        assert texts and not [t for t in texts if any(ch in t for ch in "éèêàçÉ")]


def test_the_logistics_overhaul_spends_beyond_its_estimate(db):
    """Le récit de la page Entreprises se rejoue : des temps passés au-delà de l'estimé (C28)."""
    from app.models import Task, TimeEntry

    with db() as s:
        seed_company_demo(s)
        project = s.scalar(select(Project).where(Project.name == "Refonte du SI logistique"))
        task = s.scalar(
            select(Task).where(Task.project_id == project.id, Task.name == "Développement")
        )
        entries = s.scalars(select(TimeEntry).where(TimeEntry.task_id == task.id)).all()
        assert entries and all(e.billable for e in entries)
        assert task.effort and sum(e.half_days for e in entries) / 2 > task.effort


def test_revenue_and_margin_follow_the_entity_filter(anonymous, db):
    """L'en-tête du portefeuille se recalcule pour la BU filtrée (audit privé, C29)."""
    with db() as s:
        seed_company_demo(s)
        s.commit()
    c = _as(anonymous, "Olivier Marchand")
    group = c.get("/api/portfolio/summary").json()
    units = {
        p["portfolio"]["org_unit"]["id"]
        for p in _flat(c.get("/api/projects").json())
        if p.get("portfolio") and p["portfolio"].get("org_unit")
    }
    parts = [c.get(f"/api/portfolio/summary?org_unit_id={u}").json() for u in units]
    assert len(parts) > 1 and all(p["projects"] < group["projects"] for p in parts)
    assert sum(p["projects"] for p in parts) <= group["projects"]
    assert any((p["revenue_planned"] or 0) < (group["revenue_planned"] or 0) for p in parts)


def test_every_company_theme_filters_to_some_projects(db):
    """Retour du 12 novembre : le filtre Thème du portefeuille donnait une liste vide, les thèmes
    n'étant posés que sur les demandes."""
    with db() as s:
        seed_company_demo(s)
        s.commit()
        tenant = s.scalar(select(Tenant).where(Tenant.name == NAME))
        projects = list(s.scalars(select(Project).where(Project.tenant_id == tenant.id)))
        used = {t.theme_id for p in projects for t in p.themes}
        assert all(p.themes for p in projects if p.portfolio_id), [
            p.name for p in projects if not p.themes
        ]
        names = {t.name for t in s.scalars(select(Theme).where(Theme.tenant_id == tenant.id))}
        assert (
            {"Digital", "Performance industrielle"}
            <= {t.name for t in s.scalars(select(Theme).where(Theme.id.in_(used)))}
            <= names
        )


def test_every_company_team_has_a_member(db):
    """Retour du 12 novembre : « 0 membre » sur une équipe chargée à 26 %."""
    from app.models import Team, TeamMember

    with db() as s:
        seed_company_demo(s)
        s.commit()
        tenant = s.scalar(select(Tenant).where(Tenant.name == NAME))
        for team in s.scalars(select(Team).where(Team.tenant_id == tenant.id)):
            count = s.scalar(select(func.count()).where(TeamMember.team_id == team.id))
            assert count >= 1, team.name


def test_persona_summaries_do_not_count_read_access(anonymous, db):
    """0.2.1, F6 : « Responsable · Unité de méthanisation (+13) » comptait les accès en lecture,
    là où « Équipe et droits » disait dix projets."""
    import re

    from app.core.auth import load_actor
    from app.models import Membership, Role, User

    with db() as s:
        seed_company_demo(s)
        s.commit()
        tenant = s.scalar(select(Tenant).where(Tenant.name == NAME))
        julien = s.scalar(select(User).where(User.name == "Julien Faure"))
        member = s.scalar(
            select(Membership).where(
                Membership.tenant_id == tenant.id, Membership.user_id == julien.id
            )
        )
        grants = load_actor(s, member).grants
        working = len({(g.scope, g.scope_id) for g in grants if g.role != Role.reader})
        assert working == 14  # dont 4 équipes de « Services en ligne » (0.6.6)
    persona = next(
        p
        for p in anonymous.get("/api/auth/personas").json()
        if p["user"]["name"] == "Julien Faure" and p["organisation"] == NAME
    )
    shown = re.search(r"\(\+(\d+)\)", persona["summary"])
    assert (int(shown.group(1)) + 1 if shown else 1) == working, persona["summary"]
