"""Cloisonnement des organisations dans PostgreSQL (RLS).

Ces tests demandent une base PostgreSQL migrée (SETLINE_TEST_PG_URL) ; la CI les lance dans le
travail « backend-postgres ». Ils vérifient que la base elle-même, et pas seulement le code,
empêche une requête authentifiée de voir ou d'écrire les données d'une autre organisation.
"""

import os
import uuid

import pytest
from sqlalchemy import select, text
from sqlalchemy.exc import DBAPIError
from sqlalchemy.orm import sessionmaker

URL = os.environ.get("SETLINE_TEST_PG_URL")
pytestmark = pytest.mark.skipif(not URL, reason="SETLINE_TEST_PG_URL non défini")


@pytest.fixture(scope="module")
def factory():
    from app.core.db import make_engine, system
    from demo.seed import seed_demo

    engine = make_engine(URL)
    with system(sessionmaker(bind=engine)()) as s:  # base neuve (CI) : jeu de démonstration
        seed_demo(s)
        s.commit()
    yield sessionmaker(bind=engine, expire_on_commit=False)
    engine.dispose()


@pytest.fixture()
def two_tenants(factory):
    from app.core.db import system
    from app.models import Project, ProjectKind, Tenant

    with system(factory()) as s:  # accès système : sans filtre
        demo = s.scalars(select(Tenant).where(Tenant.name.not_like("Organisation témoin%"))).first()
        other = Tenant(name=f"Organisation témoin {uuid.uuid4().hex[:6]}")
        s.add(other)
        s.flush()
        s.add(Project(tenant_id=other.id, kind=ProjectKind.project, name="Projet témoin"))
        s.commit()
        ids = (demo.id, other.id)
    yield ids
    with system(factory()) as s:
        s.execute(text("delete from tenant where id = :i"), {"i": ids[1]})
        s.commit()


def test_every_tenant_table_is_protected(factory):
    with factory() as s:
        rows = s.execute(
            text(
                """
                select c.relname, c.relrowsecurity, c.relforcerowsecurity,
                       exists(select 1 from pg_policy p where p.polrelid = c.oid
                              and p.polname = 'tenant_isolation')
                from pg_class c
                join information_schema.columns i
                  on i.table_name = c.relname and i.column_name = 'tenant_id'
                 and i.table_schema = current_schema()
                where c.relkind = 'r'
                """
            )
        ).all()
    assert rows
    unprotected = [r[0] for r in rows if not (r[1] and r[2] and r[3])]
    assert unprotected == [], f"Tables sans cloisonnement : {unprotected}"


def test_the_application_role_is_subject_to_rls(factory):
    with factory() as s:
        superuser, bypass = s.execute(
            text("select rolsuper, rolbypassrls from pg_roles where rolname = current_user")
        ).one()
    assert not superuser and not bypass


def test_scoped_session_sees_only_its_organisation(factory, two_tenants):
    from app.core.db import scope
    from app.models import Project, Tenant

    demo, other = two_tenants
    with factory() as s:
        scope(s, demo)
        # Requête volontairement sans filtre : la base filtre d'elle-même
        names = set(s.scalars(select(Project.name)))
        assert "Projet témoin" not in names and names
        assert [t.id for t in s.scalars(select(Tenant))] == [demo]
        # Et cela tient d'une transaction à l'autre
        s.commit()
        assert "Projet témoin" not in set(s.scalars(select(Project.name)))
    with factory() as s:
        scope(s, other)
        assert set(s.scalars(select(Project.name))) == {"Projet témoin"}


def test_scoped_session_cannot_write_elsewhere(factory, two_tenants):
    from app.core.db import scope
    from app.models import Project, ProjectKind

    demo, other = two_tenants
    with factory() as s:
        scope(s, demo)
        s.add(Project(tenant_id=other, kind=ProjectKind.project, name="Intrus"))
        with pytest.raises(DBAPIError):
            s.flush()
        s.rollback()
    with factory() as s:
        scope(s, demo)
        updated = s.execute(
            text("update project set name = 'Piraté' where tenant_id = :t"), {"t": other}
        )
        assert updated.rowcount == 0
        s.rollback()


def test_pooled_connection_does_not_keep_the_scope(factory, two_tenants):
    from app.core.db import scope
    from app.models import Project

    demo, _ = two_tenants
    with factory() as s:
        scope(s, demo)
        s.scalars(select(Project)).all()
    with factory() as s:  # nouvelle session, peut-être la même connexion : rien
        assert set(s.scalars(select(Project.name))) == set()


def test_a_session_without_scope_sees_nothing(factory, two_tenants):
    """T-04 : l'accès système n'est plus le défaut ; il se demande, et se voit dans le code."""
    from app.core.db import system
    from app.models import Project, Tenant

    with factory() as s:
        assert s.scalars(select(Tenant)).all() == []
        assert s.scalars(select(Project)).all() == []
    with system(factory()) as s:
        assert "Projet témoin" in set(s.scalars(select(Project.name)))


def test_api_requests_are_scoped(factory, two_tenants):
    from fastapi.testclient import TestClient

    from app.core.config import Settings, get_settings
    from app.core.db import get_session, get_system_session, system
    from app.main import app

    def session():
        with factory() as s:
            yield s

    def system_session():
        with system(factory()) as s:
            yield s

    app.dependency_overrides[get_session] = session
    app.dependency_overrides[get_system_session] = system_session
    app.dependency_overrides[get_settings] = lambda: Settings(demo_login=True)
    try:
        with TestClient(app) as c:
            admin = next(
                p
                for p in c.get("/api/auth/personas").json()
                if p["user"]["name"] == "Sophie Garnier"
            )
            assert (
                c.post("/api/auth/demo", json={"user_id": admin["user"]["id"]}).status_code == 200
            )
            names = {p["name"] for p in c.get("/api/projects").json()}
            assert names and "Projet témoin" not in names
    finally:
        app.dependency_overrides.clear()


def test_switching_organisation_through_the_api(factory, two_tenants):
    """T-05 sur PostgreSQL : la bascule ouvre l'autre organisation, et seulement elle."""
    from fastapi.testclient import TestClient

    from app.core.config import Settings, get_settings
    from app.core.db import get_session, get_system_session, system
    from app.main import app
    from app.models import AccountType, Membership, User

    demo, other = two_tenants
    with system(factory()) as s:
        julie = s.scalars(select(User).where(User.name == "Julie Bernard")).one()
        s.add(Membership(tenant_id=other, user_id=julie.id, account_type=AccountType.member))
        s.commit()

    def session():
        with factory() as s:
            yield s

    def system_session():
        with system(factory()) as s:
            yield s

    app.dependency_overrides[get_session] = session
    app.dependency_overrides[get_system_session] = system_session
    app.dependency_overrides[get_settings] = lambda: Settings(demo_login=True)
    try:
        with TestClient(app) as c:
            persona = next(
                p
                for p in c.get("/api/auth/personas").json()
                if p["user"]["name"] == "Julie Bernard"
            )
            assert (
                c.post("/api/auth/demo", json={"user_id": persona["user"]["id"]}).status_code == 200
            )
            moved = c.post("/api/auth/organisation", json={"tenant_id": str(other)})
            assert moved.status_code == 200, moved.text
            assert {p["name"] for p in c.get("/api/projects").json()} <= {"Projet témoin"}
            back = c.post("/api/auth/organisation", json={"tenant_id": str(demo)})
            assert back.status_code == 200
            assert "Projet témoin" not in {p["name"] for p in c.get("/api/projects").json()}
    finally:
        app.dependency_overrides.clear()


def test_token_requests_are_scoped(factory, two_tenants):
    """0.3.2 : une requête portée par un jeton personnel est cloisonnée à l'organisation du
    jeton, par la base elle-même (RLS), comme une session."""
    from datetime import timedelta

    from fastapi.testclient import TestClient

    from app.core import auth
    from app.core.config import Settings, get_settings
    from app.core.db import get_session, get_system_session, system
    from app.main import app
    from app.models import ApiToken, Membership, Tenant, User

    demo, other = two_tenants
    raw = "stl_rls_" + uuid.uuid4().hex
    with system(factory()) as s:
        tenant = s.get(Tenant, demo)
        was_demo = tenant.is_demo
        tenant.is_demo, tenant.api_enabled, tenant.api_policy = False, True, "external"
        julie = s.scalars(select(User).where(User.name == "Julie Bernard")).one()
        m = s.scalars(
            select(Membership).where(Membership.tenant_id == demo, Membership.user_id == julie.id)
        ).one()
        m.api_allowed_until = auth.org_today() + timedelta(days=5)
        m.api_charter_at = auth.now()
        s.add(
            ApiToken(
                tenant_id=demo,
                user_id=julie.id,
                name="rls",
                token_hash=auth.digest(raw),
                prefix=raw[:10],
                scope="read",
                expires_at=auth.now() + timedelta(days=1),
            )
        )
        s.commit()

    seen = {}

    def session():
        with factory() as s:
            yield s

    def system_session():
        with system(factory()) as s:
            yield s
            seen["info"] = dict(s.info)

    app.dependency_overrides[get_session] = session
    app.dependency_overrides[get_system_session] = system_session
    app.dependency_overrides[get_settings] = lambda: Settings()
    try:
        with TestClient(app) as c:
            c.headers["Authorization"] = f"Bearer {raw}"
            assert c.get("/api/v1/me").status_code == 200
            assert seen["info"].get("tenant_id") == str(demo) and not seen["info"].get("system")
            for path in ("/api/v1/projects",):
                r = c.get(path)
                if r.status_code == 200:
                    assert "Projet témoin" not in r.text
    finally:
        app.dependency_overrides.clear()
        with system(factory()) as s:
            s.get(Tenant, demo).is_demo = was_demo
            s.execute(text("delete from api_token where name = 'rls'"))
            s.commit()


def test_licences_are_partitioned_but_the_instance_one_is_shared(factory, two_tenants):
    """0.6.0 : une organisation lit sa licence et celle de l'instance (sans organisation), jamais
    celle d'une autre ; elle n'écrit pas de licence d'instance."""
    pro = pytest.importorskip("app.pro.models")
    from datetime import date

    from app.core.db import scope, system

    demo, other = two_tenants

    def record(tenant_id, licence_id):
        return pro.LicenceRecord(
            licence_id=licence_id,
            kid="test",
            scope="organisation" if tenant_id else "instance",
            tenant_id=tenant_id,
            instance=None if tenant_id else "test",
            kind="client",
            modules=["skills"],
            not_before=date(2026, 1, 1),
            not_after=date(2027, 1, 1),
            fingerprint="0" * 64,
            content="{}",
            deposited_by="test",
        )

    tag = uuid.uuid4().hex[:6]
    with system(factory()) as s:
        s.add_all([record(other, f"autre-{tag}"), record(None, f"instance-{tag}")])
        s.commit()
    try:
        with factory() as s:
            scope(s, demo)
            seen = set(s.scalars(select(pro.LicenceRecord.licence_id)))
            assert f"instance-{tag}" in seen and f"autre-{tag}" not in seen
            s.add(record(None, f"intrus-{tag}"))
            with pytest.raises(DBAPIError):
                s.flush()
            s.rollback()
    finally:
        with system(factory()) as s:
            s.execute(text("delete from licence where licence_id like :t"), {"t": f"%-{tag}"})
            s.commit()


def test_group_reading_is_isolated_and_read_only(factory, two_tenants):
    """Mutualisation (0.6.4, relecture de sécurité) : la lecture d'un membre se fait dans une
    session à part, cloisonnée à ce membre et en lecture seule ; rien d'un autre membre n'y paraît,
    et une écriture y échoue, même sur ses propres lignes."""
    from app.core.extensions import pro_present

    if not pro_present():
        pytest.skip("version Pro absente")
    from app.models import Project
    from app.pro import groups_read

    demo_id, other_id = two_tenants
    with factory() as request_session:
        with groups_read._isolated(request_session, other_id) as s:
            assert s is not request_session
            names = set(s.scalars(select(Project.name)))
            assert names == {"Projet témoin"}
            assert not s.scalars(select(Project.id).where(Project.tenant_id == demo_id)).first()
            with pytest.raises(DBAPIError):
                s.execute(
                    text("update project set name = name where tenant_id = :t"), {"t": other_id}
                )
