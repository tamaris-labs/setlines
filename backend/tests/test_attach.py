"""Rattacher un projet existant à un programme (0.6.9, decoupage-0.6.md § 12.44) : règles,
retour en projet simple, refus d'un sous-programme sous l'Agile à l'échelle. Les droits par profil
sont dans test_rights.py (test_attach_by_profile)."""

import uuid
from datetime import date, timedelta

from sqlalchemy import select

from app.models import (
    Method,
    Project,
    ProjectKind,
    Role,
    RoleAssignment,
    Scope,
    User,
    Visibility,
)

START = date(2027, 1, 4)


def _tenant_and_portfolio(session):
    from test_scale import _tenant

    tenant = _tenant(session)
    portfolio_id = session.scalar(
        select(Project.portfolio_id).where(
            Project.tenant_id == tenant.id, Project.portfolio_id.is_not(None)
        )
    )
    return tenant, portfolio_id


def _new(session, tenant, portfolio_id, name, kind, parent=None, **kw):
    p = Project(
        id=uuid.uuid4(),
        tenant_id=tenant.id,
        portfolio_id=portfolio_id,
        parent_id=parent.id if parent else None,
        kind=kind,
        method=Method.waterfall,
        name=name,
        manager="Julie Bernard",
        progress=0,
        budget_planned=0,
        budget_committed=0,
        start_date=START,
        end_date=START + timedelta(days=200),
        rank=None if parent else 900,
        **kw,
    )
    session.add(p)
    return p


def build(db):
    """Deux programmes ouverts (A avec un seul enfant, B), un programme confidentiel, un
    programme à l'Agile à l'échelle, un projet seul et un programme à sous-projets. Nadia
    Haddad, lectrice des projets ouverts, est responsable du projet seul."""
    with db() as session:
        tenant, pf = _tenant_and_portfolio(session)
        a = _new(session, tenant, pf, "Programme A", ProjectKind.program)
        b = _new(session, tenant, pf, "Programme B", ProjectKind.program)
        hidden = _new(
            session,
            tenant,
            pf,
            "Programme caché",
            ProjectKind.program,
            visibility=Visibility.confidential,
        )
        scaled = _new(session, tenant, pf, "Programme à l'échelle", ProjectKind.program)
        scaled.agile_scale = True
        alone = _new(session, tenant, pf, "Projet seul", ProjectKind.project)
        nested = _new(session, tenant, pf, "Programme imbriqué", ProjectKind.program)
        session.flush()
        only = _new(session, tenant, pf, "Seul enfant de A", ProjectKind.subproject, a)
        _new(session, tenant, pf, "Enfant de B", ProjectKind.subproject, b)
        _new(session, tenant, pf, "Équipe", ProjectKind.subproject, scaled)
        _new(session, tenant, pf, "Sous-projet imbriqué", ProjectKind.subproject, nested)
        hidden_child = _new(session, tenant, pf, "Enfant caché", ProjectKind.subproject, hidden)
        nadia = session.scalar(select(User).where(User.name == "Nadia Haddad"))
        session.add(
            RoleAssignment(
                tenant_id=tenant.id,
                user_id=nadia.id,
                scope=Scope.project,
                scope_id=alone.id,
                role=Role.manager,
            )
        )
        session.commit()
        return {
            "a": a.id,
            "b": b.id,
            "hidden": hidden.id,
            "hidden_child": hidden_child.id,
            "scaled": scaled.id,
            "alone": alone.id,
            "nested": nested.id,
            "only": only.id,
        }


def _attach(client, project_id, program_id):
    return client.post(f"/api/projects/{project_id}/attach", json={"program_id": str(program_id)})


def test_attach_moves_out_of_ranking(as_user, db):
    ids = build(db)
    sophie = as_user("Sophie Garnier")
    out = _attach(sophie, ids["alone"], ids["b"])
    assert out.status_code == 200, out.text
    body = out.json()
    assert body["kind"] == "subproject"
    assert body["rank"] is None
    assert [c["name"] for c in body["breadcrumb"]] == ["Programme B"]
    with db() as session:
        ranks = sorted(
            r
            for r in session.scalars(
                select(Project.rank).where(
                    Project.parent_id.is_(None),
                    Project.rank.is_not(None),
                    Project.tenant_id == session.get(Project, ids["b"]).tenant_id,
                )
            )
        )
        assert ranks == list(range(1, len(ranks) + 1))
    # Déjà rattaché : refusé, avec le motif
    again = _attach(sophie, ids["alone"], ids["b"])
    assert again.status_code == 422
    assert "déjà rattaché" in again.json()["detail"]


def test_programme_without_children_stays_a_programme(as_user, db):
    """0.8.2 : un programme se crée vide ; perdre son dernier sous-projet ne le défait plus."""
    ids = build(db)
    sophie = as_user("Sophie Garnier")
    with db() as session:
        session.get(Project, ids["a"]).agile_scale = True
        session.commit()
    assert _attach(sophie, ids["only"], ids["b"]).status_code == 200
    with db() as session:
        a = session.get(Project, ids["a"])
        assert a.kind == ProjectKind.program
        assert a.agile_scale is True
        assert a.rank == 900


def test_no_subprogramme_under_agile_scale(as_user, db):
    ids = build(db)
    sophie = as_user("Sophie Garnier")
    refused = _attach(sophie, ids["nested"], ids["scaled"])
    assert refused.status_code == 422
    assert "sous-programme" in refused.json()["detail"]
    # Un projet sans sous-projet y devient une équipe
    assert _attach(sophie, ids["alone"], ids["scaled"]).status_code == 200


def test_no_cycle(as_user, db):
    ids = build(db)
    sophie = as_user("Sophie Garnier")
    with db() as session:
        child = session.scalar(select(Project.id).where(Project.parent_id == ids["nested"]))
    assert _attach(sophie, ids["nested"], ids["nested"]).status_code == 422
    assert _attach(sophie, ids["nested"], child).status_code == 422
    # Un programme et ses sous-projets se rattachent ailleurs ensemble
    assert _attach(sophie, ids["nested"], ids["b"]).status_code == 200
    with db() as session:
        b = session.get(Project, ids["b"])
        assert session.get(Project, child).portfolio_id == b.portfolio_id


def test_attach_options(as_user, db):
    ids = build(db)
    sophie = as_user("Sophie Garnier")
    names = {p["name"] for p in sophie.get(f"/api/projects/{ids['nested']}/attach/options").json()}
    assert "Programme B" in names
    assert "Programme à l'échelle" not in names  # sous-programme refusé
    assert "Programme imbriqué" not in names  # lui-même
    # 0.8.2 : un projet sans travail propre est proposé, après les programmes, et le deviendra
    options = sophie.get(f"/api/projects/{ids['nested']}/attach/options").json()
    alone = next(o for o in options if o["name"] == "Projet seul")
    assert alone["becomes_programme"] is True
    flags = [o["becomes_programme"] for o in options]
    assert flags == sorted(flags)  # les programmes d'abord, puis les projets


def test_archived_programme_refused(as_user, db):
    ids = build(db)
    sophie = as_user("Sophie Garnier")
    with db() as session:
        from app.core.auth import now

        session.get(Project, ids["b"]).archived_at = now()
        session.commit()
    refused = _attach(sophie, ids["alone"], ids["b"])
    assert refused.status_code == 422
    assert "archivé" in refused.json()["detail"]


def test_team_leaving_agile_scale_drops_its_features(as_user, db):
    from app.models import Feature, Story

    ids = build(db)
    sophie = as_user("Sophie Garnier")
    with db() as session:
        team = session.scalar(select(Project).where(Project.parent_id == ids["scaled"]))
        feature = Feature(tenant_id=team.tenant_id, project_id=ids["scaled"], name="F1")
        session.add(feature)
        session.flush()
        story = Story(
            tenant_id=team.tenant_id, project_id=team.id, title="S1", feature_id=feature.id
        )
        session.add(story)
        session.commit()
        team_id, story_id = team.id, story.id
    assert _attach(sophie, team_id, ids["b"]).status_code == 200
    with db() as session:
        assert session.get(Story, story_id).feature_id is None
