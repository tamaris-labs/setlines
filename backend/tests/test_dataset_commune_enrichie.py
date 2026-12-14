"""Jeu d'exemple « Commune enrichie » (0.2.5) : la commune de la démonstration, plus l'inclusion
numérique, le numérique responsable, un assistant de rédaction encadré, la cartographie
applicative et l'accessibilité numérique."""

from sqlalchemy import func, select

from app.models import (
    ArbitrationRequest,
    Attachment,
    BudgetLine,
    Comment,
    Membership,
    Project,
    Request,
    RequestStatus,
    Risk,
    Task,
    TaskKind,
    Tenant,
    User,
    WeatherReport,
)
from app.organisation import sample_data
from demo.seed_commune_plus import GREEN, ITEMS, PROGRAMME

ADDED = [PROGRAMME, *(x.name for x in GREEN), *(x.name for x in ITEMS)]


def _tenant(session, name: str) -> Tenant:
    tenant = Tenant(name=name)
    session.add(tenant)
    session.flush()
    return tenant


def _projects(session, tenant) -> dict[str, Project]:
    return {
        p.name: p for p in session.scalars(select(Project).where(Project.tenant_id == tenant.id))
    }


def test_commune_enrichie_loads_clears_and_reloads(db):
    with db() as s:
        base = _tenant(s, "Essai Commune")
        sample_data.load(s, base, "commune")
        s.commit()
        base_count = len(_projects(s, base))

        tenant = _tenant(s, "Essai Enrichie")
        sample_data.load(s, tenant, "commune-enrichie")
        s.commit()
        projects = _projects(s, tenant)
        assert tenant.sample_dataset == "commune-enrichie"
        # La commune entière, plus les ajouts
        assert len(projects) == base_count + len(ADDED) > base_count
        assert set(_projects(s, base)) <= set(projects)
        assert "Autonomie numérique" in projects
        assert projects["Messagerie et agendas"].parent_id == projects["Autonomie numérique"].id

        # Chaque ajout vit dans les écrans clés : planning, risques, météo, budget
        for name in ADDED[1:]:
            p = projects[name]
            assert p.portfolio_id == projects["Messagerie et agendas"].portfolio_id
            tasks = s.scalars(select(Task).where(Task.project_id == p.id)).all()
            assert sum(1 for x in tasks if x.kind == TaskKind.task) == 5
            assert sum(1 for x in tasks if x.kind == TaskKind.milestone) >= 3
            assert s.scalars(select(Risk).where(Risk.project_id == p.id)).all()
            assert s.scalars(select(WeatherReport).where(WeatherReport.project_id == p.id)).all()
            assert s.scalars(select(BudgetLine).where(BudgetLine.project_id == p.id)).all()
            assert float(p.budget_planned) > 0
        # Jeux d'essai 0.5.0 : une ligne dépassée et une commande sans ligne (contrôle des crédits)
        from app.budget.credits import committed_on
        from app.models import PurchaseOrder

        postes = projects["Allongement de la durée de vie des postes"]
        lines = s.scalars(select(BudgetLine).where(BudgetLine.project_id == postes.id)).all()
        assert any(committed_on(s, x.id) > float(x.amount) for x in lines)
        orders = s.scalars(select(PurchaseOrder).where(PurchaseOrder.project_id == postes.id)).all()
        assert any(o.budget_line_id is None for o in orders)
        # Complément du 19 novembre : description, sources citées, documents et échanges
        for name in ADDED:
            p = projects[name]
            assert p.objective and len(p.objective.splitlines()) >= 5
            files = s.scalars(select(Attachment).where(Attachment.project_id == p.id)).all()
            assert len(files) >= 3
            assert all(f.content_type == "application/pdf" and f.size for f in files)
            comments = s.scalars(select(Comment).where(Comment.project_id == p.id)).all()
            assert comments
            texts = [p.objective, *(c.body for c in comments)]
            assert any("https://" in x for x in texts)
        pending = s.scalars(
            select(Request).where(
                Request.tenant_id == tenant.id, Request.status == RequestStatus.arbitration
            )
        ).all()
        assert any(r.title == "Remplacement du logiciel d'état civil" for r in pending)
        assert s.scalar(
            select(func.count())
            .select_from(ArbitrationRequest)
            .where(ArbitrationRequest.tenant_id == tenant.id)
        )

        # Toutes les personnes du jeu sont sur son domaine
        emails = s.scalars(
            select(User.email)
            .join(Membership, Membership.user_id == User.id)
            .where(Membership.tenant_id == tenant.id)
        ).all()
        assert emails and all(e.endswith("essaienrichie.exemple.invalid") for e in emails)
        assert "aurelie.martin@essaienrichie.exemple.invalid" in emails

        # Retiré entièrement
        sample_data.clear(s, tenant)
        s.commit()
        assert not _projects(s, tenant)
        assert not s.scalars(select(Request).where(Request.tenant_id == tenant.id)).all()
        assert not s.scalars(
            select(User).where(User.email.endswith("@essaienrichie.exemple.invalid"))
        ).all()
        assert sample_data.is_empty(s, tenant)

        # Et rechargé
        sample_data.load(s, tenant, "commune-enrichie")
        s.commit()
        assert len(_projects(s, tenant)) == base_count + len(ADDED)
