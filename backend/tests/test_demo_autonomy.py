"""Programme « Autonomie numérique » du jeu de démonstration (#389) : la commune, ses droits par
profil, ses documents de références, puis l'entreprise et sa traduction anglaise."""

from conftest import login
from sqlalchemy import select

from app.models import (
    ArbitrationRequest,
    Attachment,
    Benefit,
    BudgetLine,
    BudgetSection,
    LoadProfile,
    Project,
    ProjectDependency,
    ProjectKind,
    ProjectStatus,
    PurchaseOrder,
    Risk,
    Task,
    TaskKind,
    Team,
    Tenant,
    Visibility,
    Weather,
    WeatherReport,
)
from demo.seed_autonomy import LEAD, LOAD, PROGRAMME, SUBS

NEW = {sub.name for sub in SUBS}


def flat(projects):
    out = []
    for p in projects:
        out += [p, *flat(p["children"])]
    return out


def _children(session, name=PROGRAMME, tenant_id=None):
    where = [Project.name == name]
    if tenant_id is not None:
        where.append(Project.tenant_id == tenant_id)
    programme = session.scalar(select(Project).where(*where))
    children = session.scalars(select(Project).where(Project.parent_id == programme.id)).all()
    return programme, children


def _consolidated(children):
    """La règle de l'écran (`frontend/src/lib/weather.ts`) : part du budget en grosse mer, plus de
    25 % → grosse mer, plus de 10 % → houle, sinon calme."""
    total = sum(float(c.budget_planned) for c in children)
    rough = sum(float(c.budget_planned) for c in children if c.weather == Weather.rough) / total
    return Weather.rough if rough > 0.25 else Weather.swell if rough > 0.10 else Weather.calm


def test_the_showcase_project_enters_a_programme_of_eight_projects(db):
    with db() as s:
        programme, children = _children(s)
        assert programme.kind == ProjectKind.program and programme.visibility == Visibility.open
        assert programme.rank == 1 and programme.plan_tier is not None
        assert {c.name for c in children} == {LEAD, *NEW} and len(children) == 8
        lead = next(c for c in children if c.name == LEAD)
        # Le fil rouge n'a pas changé : son budget, son avancement, sa météo, son planning
        assert lead.kind == ProjectKind.subproject and lead.rank is None
        assert float(lead.budget_planned) == 260_000
        assert lead.weather == Weather.calm and lead.visibility == Visibility.open
        assert any(t.name == "Pilote" for t in lead.tasks)
        # Les chiffres de l'étude : 500 k€ d'investissement sur les huit projets
        ids = [c.id for c in children]
        invest = s.scalars(
            select(BudgetLine.amount).where(
                BudgetLine.project_id.in_(ids), BudgetLine.section == BudgetSection.investment
            )
        ).all()
        assert sum(float(x) for x in invest) == 500_000
        new = [c for c in children if c.name in NEW]
        assert [c.name for c in new if c.status == ProjectStatus.done] == ["Visioconférence"]
        assert [c.name for c in new if c.status == ProjectStatus.draft] == [
            "Hébergement hors cloud Microsoft"
        ]
        assert sorted(c.weather.value for c in new) == sorted(
            ["calm", "calm", "calm", "calm", "swell", "swell", "rough"]
        )
        for child in new:
            assert child.objective and child.visibility == Visibility.restricted, child.name
            assert child.manager == "Aurélie Martin" and child.sponsor_id == programme.sponsor_id
            reports = s.scalars(
                select(WeatherReport)
                .where(WeatherReport.project_id == child.id)
                .order_by(WeatherReport.created_at.desc())
            ).all()
            assert reports and reports[0].comment and reports[0].weather == child.weather
            assert s.scalars(select(Benefit).where(Benefit.project_id == child.id)).first()
            milestones = [t for t in child.tasks if t.kind == TaskKind.milestone]
            assert len(milestones) >= 4, child.name
            # La charge interne de l'étude, confiée à l'équipe du projet, pèse dans l'Arbitrage
            team, days = LOAD[child.name]
            team_id = s.scalar(select(Team.id).where(Team.name == team))
            inside = [t for t in child.tasks if t.kind == TaskKind.task and not t.vendor]
            assert all(t.team_id == team_id and t.effort for t in inside), child.name
            profile = s.scalars(
                select(LoadProfile.days).where(
                    LoadProfile.project_id == child.id, LoadProfile.team_id == team_id
                )
            ).all()
            # En préparation : pas encore de tâches, un profil de charge mensuel
            assert bool(inside) != bool(profile), child.name
            assert abs(sum(t.effort for t in inside) + sum(profile) - days) <= 3, child.name
            if child.weather != Weather.calm:
                risks = s.scalars(select(Risk).where(Risk.project_id == child.id)).all()
                assert risks and all(r.category and r.action and r.owner_id for r in risks)
        assert len(s.scalars(select(Benefit).where(Benefit.project_id == programme.id)).all()) == 3
        # La météo calculée à l'écran rejoint celle que déclare la directrice : houle
        assert programme.weather == Weather.swell and _consolidated(children) == Weather.swell


def test_the_programme_keeps_the_seeds_it_must_not_block(db):
    """Les bénéfices, la dépendance et les arbitrages de la démonstration existent toujours : leur
    création s'arrête dès qu'il en existe un, le programme passe donc après."""
    with db() as s:
        _programme, children = _children(s)
        lead = next(c for c in children if c.name == LEAD)
        sharepoint = next(c for c in children if c.name == "Espaces SharePoint et extranets")
        assert s.scalars(select(Benefit).where(Benefit.project_id == lead.id)).first()
        pending = s.scalars(select(ArbitrationRequest)).all()
        assert len([a for a in pending if a.project_id == lead.id]) == 2
        mine = [a for a in pending if a.project_id == sharepoint.id]
        assert len(mine) == 1 and mine[0].requester_name == "Aurélie Martin"
        assert mine[0].recipient_name == "Sophie Garnier" and len(mine[0].options) == 3
        # Deux de la démonstration (dont le lien du Programme NIS2, 0.4.2) et celle du programme
        assert len(s.scalars(select(ProjectDependency)).all()) == 3
        # Commandes rattachées au marché du programme, jamais « hors marché »
        orders = s.scalars(
            select(PurchaseOrder).where(PurchaseOrder.project_id.in_([c.id for c in children]))
        ).all()
        assert all(o.contract_id for o in orders if o.project_id != lead.id)


def test_rights_by_profile_on_the_programme(anonymous):
    """Le programme est ouvert comme le fil rouge ; ses sept nouveaux projets sont restreints :
    leur responsable, la direction des systèmes d'information et la direction générale."""
    seen = {}
    for who in ("Sophie Garnier", "Aurélie Martin", "Hélène Vidal", "Julie Bernard"):
        seen[who] = {p["name"] for p in flat(login(anonymous, who).get("/api/projects").json())}
    for who in ("Sophie Garnier", "Aurélie Martin", "Hélène Vidal"):
        assert {PROGRAMME, LEAD, *NEW} <= seen[who], who
    # La cheffe de projet de la messagerie : son projet et le programme, pas les projets restreints
    assert {PROGRAMME, LEAD} <= seen["Julie Bernard"] and not NEW & seen["Julie Bernard"]
    for who in ("Nadia Haddad", "Thomas Roux", "Marc Lefèvre"):
        names = {p["name"] for p in flat(login(anonymous, who).get("/api/projects").json())}
        assert not NEW & names, who
    # Le prestataire ne lit que le projet où il intervient
    karim = flat(login(anonymous, "Karim Benali").get("/api/projects").json())
    assert LEAD in {p["name"] for p in karim} and not NEW & {p["name"] for p in karim}
    # Un projet restreint est introuvable pour qui ne le voit pas
    sophie = login(anonymous, "Sophie Garnier")
    hidden = next(p for p in flat(sophie.get("/api/projects").json()) if p["name"] in NEW)
    nadia = login(anonymous, "Nadia Haddad")
    assert nadia.get(f"/api/projects/{hidden['id']}").status_code == 404


def test_public_references_are_attached_as_links_never_as_copies(db):
    from demo.files import PRODUCTS, REFERENCES, REFERENCES_OF, references_pdf

    assert set(REFERENCES_OF) == {PROGRAMME, LEAD, *NEW}
    used = {key for keys, _products in REFERENCES_OF.values() for key in keys}
    assert used == set(REFERENCES)  # aucune référence orpheline
    for title, publisher, day, url, summary in REFERENCES.values():
        assert url.startswith("https://") and " " not in url
        assert title and publisher and day and summary.endswith(".")
    assert all(url.startswith("https://") for url in PRODUCTS.values())
    # Un PDF d'une page : chaque source et chaque produit est un lien cliquable
    data = references_pdf("Suite bureautique")
    assert data.startswith(b"%PDF") and data.rstrip().endswith(b"%%EOF")
    assert b"Euro-Office" in data and data.count(b"/Subtype /Link") >= 5
    assert b"/URI (https://github.com/Euro-Office)" in data
    with db() as s:
        names = set(s.scalars(select(Attachment.filename)))
        for project in REFERENCES_OF:
            assert f"Références publiques - {project}.pdf" in names
        assert "Note de cadrage - Autonomie numérique.pdf" in names
        assert "Inventaire des espaces SharePoint.csv" in names


def test_the_company_has_the_same_programme_in_french_and_in_english(db):
    from demo.seed_company import seed_company_demo
    from demo.seed_company_autonomy import EN
    from demo.seed_company_autonomy import PROGRAMME as COMPANY_PROGRAMME
    from demo.seed_company_autonomy import SUBS as COMPANY_SUBS
    from demo.seed_company_en import NAME as EN_NAME

    with db() as s:
        french = seed_company_demo(s)
        english = seed_company_demo(s, en=True)
        s.commit()
        programme, children = _children(s, COMPANY_PROGRAMME, french.id)
        assert programme.kind == ProjectKind.program and len(children) == 8
        assert {c.name for c in children} == {sub["name"] for sub in COMPANY_SUBS}
        ids = [c.id for c in children]
        invest = s.scalars(
            select(BudgetLine.amount).where(
                BudgetLine.project_id.in_(ids), BudgetLine.section == BudgetSection.investment
            )
        ).all()
        assert sum(float(x) for x in invest) == 820_000
        assert programme.weather == Weather.swell and _consolidated(children) == Weather.swell
        # La charge interne de l'étude (1 230 jours) repose sur une équipe à part, qui a ses membres
        from app.models import TeamMember
        from demo.seed_company_autonomy import DAYS, TEAM

        team = s.scalar(select(Team).where(Team.tenant_id == french.id, Team.name == TEAM))
        assert s.scalars(select(TeamMember).where(TeamMember.team_id == team.id)).all()
        efforts = s.scalars(
            select(Task.effort).where(Task.project_id.in_(ids), Task.kind == TaskKind.task)
        ).all()
        profile = s.scalars(
            select(LoadProfile.days).where(
                LoadProfile.project_id.in_(ids), LoadProfile.team_id == team.id
            )
        ).all()
        total = sum(efforts) + sum(profile)
        assert all(efforts) and abs(total - sum(DAYS)) <= 12 and sum(DAYS) == 1230
        assert not s.scalars(
            select(Task).where(
                Task.project_id.in_(ids), Task.kind == TaskKind.task, Task.team_id != team.id
            )
        ).all()
        # Le jumeau anglais : le même programme, sans un texte resté en français
        en = s.scalar(select(Tenant).where(Tenant.name == EN_NAME))
        assert en.id == english.id
        twin, twins = _children(s, "Digital autonomy", en.id)
        assert len(twins) == 8 and "Office suite" in {c.name for c in twins}
        scope = [twin.id, *(c.id for c in twins)]
        texts = [
            *s.scalars(select(Project.name).where(Project.id.in_(scope))),
            *s.scalars(select(Project.objective).where(Project.id.in_(scope))),
            *s.scalars(select(Task.name).where(Task.project_id.in_(scope))),
            *s.scalars(select(Risk.label).where(Risk.project_id.in_(scope))),
            *s.scalars(select(Risk.action).where(Risk.project_id.in_(scope))),
            *s.scalars(select(Benefit.label).where(Benefit.project_id.in_(scope))),
            *s.scalars(select(Benefit.indicator).where(Benefit.project_id.in_(scope))),
            *s.scalars(select(Benefit.unit).where(Benefit.project_id.in_(scope))),
            *s.scalars(select(BudgetLine.label).where(BudgetLine.project_id.in_(scope))),
            *s.scalars(select(PurchaseOrder.label).where(PurchaseOrder.project_id.in_(scope))),
            *s.scalars(select(WeatherReport.comment).where(WeatherReport.project_id.in_(scope))),
        ]
        assert len(texts) > 150
        french_left = [t for t in texts if t in EN and EN[t] != t]
        assert not french_left, french_left[:5]
        assert not [t for t in texts if t and any(c in t for c in "éèêàçùô")], "accents français"


def test_the_programme_sheet_tells_what_waits_in_its_projects_by_profile(anonymous):
    """Fiche du programme (0.1.18) : elle reprend ce qui attend dans ses projets, et seulement
    dans ceux que la personne lit, avec ses droits sur chacun."""
    sophie = login(anonymous, "Sophie Garnier")
    pid = next(p["id"] for p in sophie.get("/api/projects").json() if p["name"] == PROGRAMME)

    below = sophie.get(f"/api/projects/{pid}").json()["children_attention"]
    names = {c["name"] for c in below}
    # Les projets en cours ou en préparation ; un projet terminé n'attend plus rien
    assert LEAD in names and "Espaces SharePoint et extranets" in names
    assert "Visioconférence" not in names
    lead = next(c for c in below if c["name"] == LEAD)
    assert lead["attention"]["pending_arbitrations"], "les arbitrages du fil rouge remontent"
    assert any(c["risks"] for c in below) and all(c["can_see_risks"] for c in below)

    # La cheffe de projet de la messagerie lit le programme, pas ses projets restreints
    julie = login(anonymous, "Julie Bernard")
    assert {c["name"] for c in julie.get(f"/api/projects/{pid}").json()["children_attention"]} == {
        LEAD
    }
    # Une lectrice : le fil rouge seulement, comme dans sa liste de projets
    nadia = login(anonymous, "Nadia Haddad")
    seen = nadia.get(f"/api/projects/{pid}")
    if seen.status_code == 200:
        assert {c["name"] for c in seen.json()["children_attention"]} <= {LEAD}
    # Le prestataire du fil rouge : rien ne remonte pour lui, ni actions, ni arbitrages, ni risques
    karim = login(anonymous, "Karim Benali")
    seen = karim.get(f"/api/projects/{pid}")
    assert seen.status_code == 404 or seen.json()["children_attention"] == []
    # Une invitée d'un autre projet ne trouve pas le programme
    paul = login(anonymous, "Paul Mercier")
    assert paul.get(f"/api/projects/{pid}").status_code == 404
