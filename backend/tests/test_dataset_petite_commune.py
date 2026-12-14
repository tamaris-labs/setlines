"""Jeu « Petite commune » (0.2.5) : se charge dans un essai vide, se retire, se recharge."""

from pathlib import Path

from sqlalchemy import func, select

from app.core.config import get_settings
from app.models import (
    Attachment,
    Comment,
    Membership,
    Portfolio,
    Project,
    Request,
    Risk,
    Task,
    TaskKind,
    Tenant,
    User,
    Weather,
    WeatherReport,
)
from app.organisation import sample_data

DATASET = "petite-commune"


def _count(s, model, tenant):
    return s.scalar(select(func.count()).select_from(model).where(model.tenant_id == tenant.id))


def test_small_town_dataset_loads_clears_and_reloads(db, tmp_path, monkeypatch):
    monkeypatch.setattr(get_settings(), "storage_dir", str(tmp_path))
    with db() as s:
        tenant = Tenant(name="Essai Petite Commune")
        s.add(tenant)
        s.flush()
        assert sample_data.is_empty(s, tenant)

        sample_data.load(s, tenant, DATASET)
        s.commit()
        assert tenant.sample_dataset == DATASET and tenant.sector == "public"
        projects = s.scalars(select(Project).where(Project.tenant_id == tenant.id)).all()
        assert len(projects) == 10
        assert {p.weather for p in projects} == set(Weather)
        assert _count(s, Portfolio, tenant) == 2
        assert _count(s, Risk, tenant) >= 6 and _count(s, Request, tenant) == 4
        milestones = s.scalar(
            select(func.count())
            .select_from(Task)
            .where(Task.tenant_id == tenant.id, Task.kind == TaskKind.milestone)
        )
        assert milestones >= 6
        suite = next(p for p in projects if p.name == "Passage à la Suite territoriale")
        assert any("ProConnect" in task.name for task in suite.tasks)

        # Une vraie description par projet, des sources citées, des échanges et des documents
        assert all(p.objective and len(p.objective) > 300 for p in projects)
        texts = [p.objective for p in projects]
        texts += s.scalars(select(Comment.body).where(Comment.tenant_id == tenant.id)).all()
        texts += s.scalars(
            select(WeatherReport.comment).where(WeatherReport.tenant_id == tenant.id)
        ).all()
        assert sum("https://" in text for text in texts) >= 10
        assert _count(s, Comment, tenant) >= 5
        documents = s.scalars(select(Attachment).where(Attachment.tenant_id == tenant.id)).all()
        assert len(documents) >= 3
        for doc in documents:
            data = (tmp_path / doc.storage_key).read_bytes()
            assert data.startswith(b"%PDF") and len(data) == doc.size

        people = s.scalars(
            select(User)
            .join(Membership, Membership.user_id == User.id)
            .where(Membership.tenant_id == tenant.id)
        ).all()
        domain = "essaipetitecommune" + sample_data.DOMAIN_SUFFIX
        assert 6 <= len(people) <= 9
        assert all(u.email.endswith("@" + domain) for u in people)

        sample_data.clear(s, tenant)
        s.commit()
        assert sample_data.is_empty(s, tenant) and tenant.sample_dataset is None
        for model in (Project, Task, Risk, Request, Portfolio, Membership, Comment, Attachment):
            assert _count(s, model, tenant) == 0
        assert s.scalar(select(User).where(User.email.endswith(domain))) is None

        sample_data.load(s, tenant, DATASET)
        s.commit()
        assert _count(s, Project, tenant) == 10
        assert Path(tmp_path, "attachments", str(tenant.id)).is_dir()
