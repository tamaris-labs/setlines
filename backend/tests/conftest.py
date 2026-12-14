import os

os.environ["SETLINE_DATABASE_URL"] = "sqlite+pysqlite:///:memory:"
os.environ["SETLINE_SEED_DEMO"] = "false"
os.environ["SETLINE_LINKS_IN_LOG"] = "true"  # pas de SMTP en test : liens au journal, déclaré
os.environ["SETLINE_DEMO_TEAM"] = "false"  # la petite démo a son propre test
os.environ["SETLINE_DEMO_COMPANY"] = "false"  # la démo d'entreprise aussi (test_company_demo.py)
os.environ["SETLINE_DEMO_SLIDING"] = "false"  # dates du jeu de démonstration connues

import pytest  # noqa: E402
from fastapi import Request  # noqa: E402
from fastapi.testclient import TestClient  # noqa: E402
from sqlalchemy import create_engine  # noqa: E402
from sqlalchemy.orm import sessionmaker  # noqa: E402
from sqlalchemy.pool import StaticPool  # noqa: E402

from app.core import background  # noqa: E402
from app.core.config import Settings, get_settings  # noqa: E402
from app.core.db import (  # noqa: E402
    Base,
    enforce_sqlite_foreign_keys,
    get_session,
    get_system_session,
    unit_of_work,
)
from app.core.extensions import REGISTRY, pro_present  # noqa: E402
from app.main import app  # noqa: E402
from app.organisation.modules import MODULES as _MODULES  # noqa: E402
from app.organisation.modules import PRO as _PRO_MODULES  # noqa: E402
from demo.seed import seed_demo  # noqa: E402

#: Version Pro dans l'image (0.6.0) : sans `app/pro/`, les tests qui la demandent sont sautés et
#: le dossier `tests/pro/` n'est pas lu (job « socle seul » de la CI)
PRO = pro_present()
needs_pro = pytest.mark.skipif(not PRO, reason="version Pro absente de l'image")
collect_ignore = [] if PRO else ["pro"]

#: Envois en arrière-plan (1.0.4) joués aussitôt, dans le fil du test : ce qu'un test vérifie
#: après une réponse (canal, courriel) est déjà parti
background.INLINE = True
#: Socle seul : sans licence possible, toute fonction Pro reste masquée (`modules.unlicensed`)
SOCLE_OFF: frozenset[str] = frozenset() if PRO else frozenset(_PRO_MODULES & set(_MODULES))


@pytest.fixture(autouse=True)
def _licence(request, monkeypatch):
    """Licence ouverte par défaut dans l'image Pro, pour que les tests d'avant la 0.6.0 jouent
    les fonctions Pro comme avant. `@pytest.mark.real_licence` garde la vraie lecture (tests de
    la licence) ; la fixture `no_licence` les ferme toutes (tests « sans licence »)."""
    if PRO and request.node.get_closest_marker("real_licence") is None:
        monkeypatch.setattr(REGISTRY, "licence", lambda feature, tenant: True)


@pytest.fixture()
def no_licence(monkeypatch):
    """Aucune licence : chaque fonction Pro est fermée, comme dans l'image du socle."""
    monkeypatch.setattr(REGISTRY, "licence", lambda feature, tenant: False)


@pytest.fixture()
def settings():
    return Settings(database_url="sqlite+pysqlite:///:memory:", seed_demo=False, demo_login=True)


#: Tests de droits rejoués sur PostgreSQL (B-18, rc.26) : base jetable, un schéma par processus
#: de test, recréé à chaque test. Ex. SETLINE_TEST_RIGHTS_PG_URL=postgresql+psycopg://… pytest
#: tests/test_rights*.py
RIGHTS_PG = os.environ.get("SETLINE_TEST_RIGHTS_PG_URL")


def _postgres_factory(request):
    from sqlalchemy import text
    from sqlalchemy.pool import NullPool

    worker = getattr(request.config, "workerinput", {}).get("workerid", "seul")
    schema = f"essai_{worker}"
    engine = create_engine(
        RIGHTS_PG, poolclass=NullPool, connect_args={"options": f"-csearch_path={schema}"}
    )
    with engine.begin() as connection:
        connection.execute(text(f'drop schema if exists "{schema}" cascade'))
        connection.execute(text(f'create schema "{schema}"'))
    Base.metadata.create_all(engine)
    request.addfinalizer(engine.dispose)
    factory = sessionmaker(bind=engine, expire_on_commit=False)
    with factory() as session:
        seed_demo(session)
    return factory


@pytest.fixture()
def db(request):
    """Base en mémoire, avec le jeu de démonstration (PostgreSQL si SETLINE_TEST_RIGHTS_PG_URL)."""
    if RIGHTS_PG:
        yield _postgres_factory(request)
        return
    engine = create_engine(
        "sqlite+pysqlite:///:memory:",
        connect_args={"check_same_thread": False},
        poolclass=StaticPool,
    )
    enforce_sqlite_foreign_keys(engine)
    Base.metadata.create_all(engine)
    factory = sessionmaker(bind=engine, expire_on_commit=False)
    with factory() as session:
        seed_demo(session)
    yield factory
    # Libère la base en mémoire (une par test) : sans cela, chaque test en garde une (~12 Mo).
    engine.dispose()
    # SQLAlchemy garde, par modèle, les requêtes compilées pour chaque dialecte rencontré, donc
    # pour chaque base de test : on les vide pour que la base disparaisse vraiment.
    for mapper in Base.registry.mappers:
        cache = getattr(mapper, "_compiled_cache", None)
        if cache is not None:
            cache.clear()


ADMIN = "Sophie Garnier"


def login(c: TestClient, name: str) -> TestClient:
    """Connecte le client sous un profil de démonstration (section 8 bis)."""
    personas = c.get("/api/auth/personas").json()
    user_id = next(p["user"]["id"] for p in personas if p["user"]["name"] == name)
    response = c.post("/api/auth/demo", json={"user_id": user_id})
    assert response.status_code == 200, response.text
    return c


#: Base et réglages du test en cours. Les surcharges ci-dessous sont des fonctions uniques, pas
#: recréées à chaque test : FastAPI met en cache (4096 entrées) toute fonction de dépendance qu'il
#: rencontre, et une fermeture neuve par test gardait ainsi en vie la base du test, soit ~12 Mo
#: par test.
_CURRENT: dict = {}


def _override_session(request: Request = None):
    with _CURRENT["db"]() as session:
        yield from unit_of_work(request, session)


def _override_settings():
    return _CURRENT["settings"]


@pytest.fixture()
def anonymous(db, settings):
    """Client sans session."""

    _CURRENT["db"], _CURRENT["settings"] = db, settings
    app.dependency_overrides[get_session] = _override_session
    app.dependency_overrides[get_system_session] = _override_session
    app.dependency_overrides[get_settings] = _override_settings
    with TestClient(app) as c:
        yield c
    app.dependency_overrides.clear()
    _CURRENT.clear()


@pytest.fixture()
def client(anonymous):
    """Client connecté comme administratrice : tout sauf le confidentiel."""
    return login(anonymous, ADMIN)


@pytest.fixture()
def as_user(anonymous):
    """Se connecter sous un autre profil : as_user("Karim Benali")."""
    return lambda name: login(anonymous, name)


def open_link(c, link: str, **kw):
    """Le bouton « Se connecter » de la page du lien : le jeton part en POST (audit RSSI)."""
    token = link.split("token=", 1)[1]
    return c.post("/api/auth/verify", data={"token": token}, follow_redirects=False, **kw)


def link_login(link: str):
    """Ouvre une vraie session par un lien de connexion (hors démonstration)."""
    from fastapi.testclient import TestClient

    from app.main import app as application

    c = TestClient(application)
    assert open_link(c, link).status_code == 303
    return c


OPS = "ops@setlines.fr"


@pytest.fixture()
def operator(settings, client):
    """Un opérateur de la plateforme, connecté par un vrai lien depuis l'organisation
    d'exploitation : la console n'existe jamais depuis une démonstration (lot CK)."""
    from sqlalchemy import select

    from app.core.auth import login_link
    from app.core.db import get_session as dep
    from app.models import AccountType, Membership, Role, RoleAssignment, Scope, Tenant, User

    settings.platform_admins = f"Sophie.Garnier@demo.setline.fr, {OPS}"
    from app.identity.security import limiter

    limiter.reset()
    session = next(_app().dependency_overrides[dep]())
    user = session.scalar(select(User).where(User.email == OPS))
    if user is None:
        tenant = Tenant(name="Setlines (exploitation)")
        user = User(email=OPS, name="Équipe Setlines")
        session.add_all([tenant, user])
        session.flush()
        session.add(
            Membership(tenant_id=tenant.id, user_id=user.id, account_type=AccountType.member)
        )
        session.add(
            RoleAssignment(
                tenant_id=tenant.id, user_id=user.id, scope=Scope.tenant, role=Role.admin
            )
        )
    link = login_link(session, settings, user)
    session.commit()
    c = link_login(link)
    # La console exige le second facteur passé (B-01, rc.25, #208)
    from app.models import UserSession

    for row in session.scalars(select(UserSession).where(UserSession.user_id == user.id)):
        row.factor = "totp"
    session.commit()
    return c


def _app():
    from app.main import app as application

    return application


@pytest.fixture(autouse=True)
def _login_rate_reset():
    """Le compteur des demandes de lien vit en mémoire, par processus : sans remise à zéro, un
    test pouvait recevoir 429 selon les tests passés avant lui sur le même processus (xdist)."""
    from app.identity.security import limiter

    limiter.reset()


@pytest.fixture(autouse=True)
def _breaker_reset():
    """Coupe-circuit des appels sortants et plafonds de l'assistant (1.0.4) : en mémoire, par
    processus ; un test qui simule une panne ne coupe pas l'hôte du suivant."""
    from app.ai import limits
    from app.core.outbound import BREAKER
    from app.identity.sso import forget_cache

    BREAKER.reset()
    limits.reset()
    forget_cache()


@pytest.fixture()
def ai_wire(monkeypatch):
    """Fournisseur d'IA simulé derrière le client sortant commun (1.0.4) : `ai_wire(handler)`,
    où `handler(url, headers, body)` rend une `httpx.Response`. Aucun appel réseau."""
    import ipaddress
    import json as _json

    import httpx

    from app.ai import providers
    from app.core import outbound

    def address(host):
        return [ipaddress.ip_address("127.0.0.1" if host == "localhost" else "93.184.215.14")]

    monkeypatch.setattr(outbound, "_addresses", address)

    def install(handler):
        def handle(request):
            url = f"{request.url.scheme}://{request.headers['host']}{request.url.raw_path.decode()}"
            return handler(url, dict(request.headers), _json.loads(request.content or b"{}"))

        monkeypatch.setattr(providers, "TRANSPORT", httpx.MockTransport(handle))

    return install
