import json
import logging
from collections.abc import Iterator
from contextlib import contextmanager

import anyio
from fastapi import Request
from sqlalchemy import create_engine, event
from sqlalchemy.orm import DeclarativeBase, Session, sessionmaker

from app.core.config import get_settings


class Base(DeclarativeBase):
    pass


def enforce_sqlite_foreign_keys(engine) -> None:
    """SQLite n'applique pas les clés étrangères par défaut : on l'exige, comme PostgreSQL."""

    @event.listens_for(engine, "connect")
    def _on_connect(dbapi_connection, _record):
        cursor = dbapi_connection.cursor()
        cursor.execute("PRAGMA foreign_keys=ON")
        cursor.close()


# --- Cloisonnement des organisations dans la base (RLS PostgreSQL) ---
#
# Chaque table qui porte tenant_id a une politique « tenant_isolation » : une ligne n'est visible
# (et ne s'écrit) que si son organisation est celle de la requête en cours. La valeur est posée à
# chaque début de transaction, à partir de session.info :
# - par défaut : rien (ni organisation, ni accès système) — une session oubliée ne voit aucune
#   ligne d'organisation (audit du 27 octobre, T-04 : avant, le défaut était l'accès système) ;
# - accès « système », sans filtre : demandé explicitement par `system()`, seulement pour les
#   usages listés dans SYSTEM_USES (connexion, console de la plateforme, tâches de fond) ;
# - dès que la personne est authentifiée (auth.current_context) : son organisation seulement.
# Une erreur de filtre dans le code ne peut donc plus faire fuiter les données d'une autre
# organisation. Rôle sans privilège : voir la migration « securite ».

APP_ROLE = "setline_app"


#: Seuls usages de l'accès système (vérifié par tests/test_rls_usage.py)
SYSTEM_USES = {
    "auth.py": "lire la session de connexion avant de connaître l'organisation",
    "account.py": "connexion par lien, démonstration, profils, déconnexion",
    "passkeys.py": "connexion par passkey : clé et personne avant l'organisation (0.7.0)",
    "sso.py": "connexion unique : fournisseur et personne avant l'ouverture de session",
    "platform.py": "console des opérateurs : la liste des organisations elle-même",
    "invitations.py": "visites de la démonstration par lien : table de plateforme (rc.19)",
    "privacy.py": "export d'une organisation par l'opérateur avant suppression",
    "main.py": "démarrage : jeu de démonstration, administrateur initial, contrôles",
    "watch.py": "veille quotidienne : alertes et purges de toutes les organisations",
    "files.py": "partage externe : retrouver le jeton, puis cloisonner à son organisation",
    "inbound.py": "réponse par courriel : retrouver le fil, puis cloisonner à son organisation",
    "agenda.py": "abonnement iCal : retrouver le jeton, puis cloisonner à son organisation",
    "mailbox.py": "relevé des boîtes aux lettres de toutes les organisations, puis cloisonner",
    "maintenance.py": "bandeau de maintenance : table de plateforme, lue avant connexion",
    "management.py": "connexion de gestion : jeton et portées, tables d'instance (rc.22, CD)",
    "oauth.py": "OAuth des assistants : application, code et jeton avant l'organisation (0.3.3)",
    "oauth_tokens.py": "OAuth des assistants : échange des jetons avant l'organisation (0.3.3)",
    "controle_demo.py": "contrôle de la démo après déploiement : profils de chaque organisation",
    "crypto.py": "rechiffrement des secrets de toutes les organisations après rotation de la clé",
    "invited.py": "invitations reçues : ses propres appartenances en attente dans d'autres "
    "organisations, acceptées ou refusées par la personne elle-même (1.0.4)",
    # Version Pro (0.6.0), absents de l'image du socle
    "licence_api.py": "licence d'instance, partagée par toutes les organisations",
    "scim.py": "annuaire SCIM : retrouver le jeton, puis cloisonner à son organisation (0.6.1)",
    "elsewhere.py": "import de personnes : une personne a-t-elle un accès ailleurs (1.0.0)",
    "licence_store.py": "dépôt d'une licence par la ligne de commande, hors requête",
    "groups.py": "mutualisation : la plateforme crée les groupes et leurs invitations (0.6.4)",
    "groups_read.py": "mutualisation : qui est dans quel groupe, puis chaque membre consentant "
    "lu dans son propre cloisonnement, en lecture seule (0.6.4)",
}


def scope(session: Session, tenant_id) -> None:
    """Restreint la session à une organisation, tout de suite et pour les transactions suivantes."""
    session.info["tenant_id"] = str(tenant_id)
    session.info.pop("system", None)
    from app.core.observability import note_tenant

    note_tenant(tenant_id)  # ligne de journal de la requête (0.8.1, lot 4d)
    if session.get_bind().dialect.name == "postgresql":
        _apply(session.connection(), session.info)


def system(session: Session) -> Session:
    """Accès système, sans filtre d'organisation : seulement pour les usages de SYSTEM_USES."""
    session.info.pop("tenant_id", None)
    session.info["system"] = True
    if session.get_bind().dialect.name == "postgresql" and session.in_transaction():
        _apply(session.connection(), session.info)
    return session


@contextmanager
def system_scope(session: Session):
    """Accès système le temps d'un bloc, puis retour à l'organisation d'avant (SYSTEM_USES)."""
    previous = session.info.get("tenant_id")
    system(session)
    try:
        yield session
    finally:
        if previous:
            scope(session, previous)


def _apply(connection, info: dict) -> None:
    from sqlalchemy import text

    tenant = info.get("tenant_id") or ""
    bypass = "on" if info.get("system") and not tenant else "off"
    # Portée de la transaction (B-08, rc.25, S-06) : rien ne survit au retour de la connexion
    # dans le pool ; chaque transaction repose le filtre au début (after_begin ci-dessous)
    connection.execute(
        text(
            "select set_config('setline.bypass', :b, true), "
            "set_config('setline.tenant_id', :t, true)"
        ),
        {"b": bypass, "t": tenant},
    )


@event.listens_for(Session, "after_begin")
def _rls_on_begin(session, _transaction, connection) -> None:
    if connection.dialect.name == "postgresql":
        _apply(connection, session.info)


def _use_app_role(engine) -> None:
    """Connecté en super-utilisateur (Docker, CI) : on passe au rôle applicatif, soumis au RLS."""

    @event.listens_for(engine, "connect")
    def _on_connect(dbapi_connection, _record):
        cursor = dbapi_connection.cursor()
        cursor.execute(
            "select case when exists(select 1 from pg_roles where rolname = %s) "
            "then pg_has_role(current_user, %s, 'MEMBER') else false end",
            (APP_ROLE, APP_ROLE),
        )
        if cursor.fetchone()[0]:
            cursor.execute(f"set role {APP_ROLE}")
        cursor.close()
        dbapi_connection.commit()


def make_engine(url: str | None = None):
    url = url or get_settings().database_url
    sqlite = url.startswith("sqlite")
    connect_args = {"check_same_thread": False} if sqlite else {}
    # Réservoir accordé au nombre de requêtes admises à la fois (Admission, plus bas)
    pool = {} if sqlite else {"pool_size": get_settings().db_pool_size, "max_overflow": 4}
    engine = create_engine(url, connect_args=connect_args, pool_pre_ping=True, **pool)
    if sqlite:
        enforce_sqlite_foreign_keys(engine)
    else:
        _use_app_role(engine)
    return engine


engine = make_engine()
SessionLocal = sessionmaker(bind=engine, autoflush=False, expire_on_commit=False)


# --- Unité de travail (B-16, rc.26) ---
#
# Une requête, une transaction : la route écrit (et `flush()` si elle a besoin des identifiants),
# la validation se fait une fois, juste avant l'envoi de la réponse (UnitOfWork, ci-dessous).
# Réponse d'erreur (4xx, 5xx) ou exception : tout est annulé. Les dépendances `yield` de FastAPI
# se ferment après l'envoi de la réponse : valider là serait trop tard (un échec ne se verrait
# plus et la requête suivante du même écran pourrait lire l'état d'avant).
#
# Un `commit()` reste permis dans une route quand il est voulu : écriture gardée même si la
# réponse est une erreur (tentative comptée), ou écriture à rendre durable avant un envoi
# (courriel, canal). Il porte alors le commentaire « # commit volontaire : <raison> » ;
# tests/test_unit_of_work.py interdit tout autre `commit()` nouveau dans les routeurs.

SESSIONS = "setline.sessions"
REFUSED = "Enregistrement impossible : rien n'a été écrit. Réessayez."


def unit_of_work(request: Request | None, session: Session) -> Iterator[Session]:
    """Inscrit la session pour la validation de fin de requête ; annule sur exception."""
    if request is not None:
        request.scope.setdefault("state", {}).setdefault(SESSIONS, []).append(session)
    try:
        yield session
    except BaseException:
        session.rollback()
        raise
    else:
        # Écriture faite après l'envoi de la réponse (rare) ; hors requête HTTP : seule validation
        session.commit()


def finish(sessions: list[Session], ok: bool) -> None:
    """Valide (réponse réussie) ou annule (réponse d'erreur) les sessions de la requête."""
    for session in sessions:
        if ok:
            session.commit()
        else:
            session.rollback()


class UnitOfWork:
    """Intergiciel : valide la transaction de la requête au moment d'envoyer la réponse."""

    def __init__(self, inner):
        self.inner = inner

    async def __call__(self, scope, receive, send):
        if scope["type"] != "http":
            return await self.inner(scope, receive, send)
        sessions: list[Session] = []
        scope.setdefault("state", {})[SESSIONS] = sessions
        failed = False

        async def sending(message):
            nonlocal failed
            if message["type"] == "http.response.start" and sessions:
                ok = message["status"] < 400
                try:
                    await anyio.to_thread.run_sync(finish, list(sessions), ok)
                except Exception:
                    logging.getLogger("setline.db").exception("Validation de la requête refusée")
                    await anyio.to_thread.run_sync(finish, list(sessions), False)
                    failed = True
                    body = json.dumps({"detail": REFUSED}).encode()
                    await send(
                        {
                            "type": "http.response.start",
                            "status": 500,
                            "headers": [
                                (b"content-type", b"application/json"),
                                (b"content-length", str(len(body)).encode()),
                            ],
                        }
                    )
                    await send({"type": "http.response.body", "body": body})
                    return
                sessions.clear()
            elif failed:
                return
            await send(message)

        await self.inner(scope, receive, sending)


class Admission:
    """Intergiciel le plus extérieur : au plus `limit` requêtes à la fois dans ce processus.

    Mesure du 15 novembre 2026 : une requête garde sa connexion à la base du début à la fin, mais
    rend son fil d'exécution entre deux étapes. À 50 personnes actives, des requêtes tenaient les
    connexions en attendant un fil, pendant que les fils attendaient une connexion : 30 s de
    blocage, puis des erreurs 500. Ici, la requête en trop attend à l'entrée, sans rien tenir.
    `/api/health` passe toujours : la surveillance doit répondre même sous charge.

    Les traitements longs (`slow`) ont leur propre file de LONG places, prises sur la marge du
    réservoir : une question à l'assistant (jusqu'à plusieurs minutes) ou un fichier passé à
    l'antivirus attendent entre eux, sans jamais prendre la place d'un écran ordinaire."""

    LONG = 4  # = max_overflow du réservoir (make_engine)

    def __init__(self, inner, limit: int | None = None):
        self.inner = inner
        self.limit = limit or get_settings().db_pool_size
        self.gate: anyio.Semaphore | None = None
        self.long: anyio.Semaphore | None = None

    async def __call__(self, scope, receive, send):
        if scope["type"] != "http" or scope.get("path") == "/api/health":
            return await self.inner(scope, receive, send)
        if self.gate is None:
            self.gate = anyio.Semaphore(self.limit)
            self.long = anyio.Semaphore(self.LONG)
        async with self.long if slow(scope) else self.gate:
            await self.inner(scope, receive, send)


def slow(scope) -> bool:
    """Demande qui attend un service extérieur : question à l'assistant IA, ou fichier envoyé
    (formulaire multipart : pièce jointe, document, enregistrement), passé à l'antivirus."""
    if scope.get("method") != "POST":
        return False
    if (scope.get("path") or "").startswith("/api/ai/"):
        return True
    kind = dict(scope.get("headers") or []).get(b"content-type", b"")
    return kind.startswith(b"multipart/")


def get_session(request: Request = None) -> Iterator[Session]:  # type: ignore[assignment]
    with SessionLocal() as session:
        yield from unit_of_work(request, session)


def get_system_session(request: Request = None) -> Iterator[Session]:  # type: ignore[assignment]
    """Session en accès système (voir SYSTEM_USES) : à déclarer par `SystemSession`."""
    with SessionLocal() as session:
        yield from unit_of_work(request, system(session))


# --- Texte enrichi nettoyé à l'enregistrement (0.2.2) ---
#
# Toute colonne texte dont la valeur est du HTML d'éditeur (`richtext.is_html`) passe par le même
# filtre que l'affichage : un `<script>` ou un attribut d'événement n'est jamais gardé en base.


@event.listens_for(Session, "before_flush")
def _clean_rich_text(session, _context, _instances) -> None:
    from sqlalchemy import String, inspect

    from app.core.richtext import is_html, sanitize_html

    new = set(session.new)
    for obj in list(new) + list(session.dirty):
        state = inspect(obj)
        for attr in state.mapper.column_attrs:
            column = attr.columns[0]
            if not isinstance(column.type, String) or attr.key.endswith(("_enc", "_hash")):
                continue
            if obj not in new and not state.attrs[attr.key].history.has_changes():
                continue
            value = getattr(obj, attr.key, None)
            if isinstance(value, str) and is_html(value):
                clean = sanitize_html(value)
                if clean != value:
                    setattr(obj, attr.key, clean)
