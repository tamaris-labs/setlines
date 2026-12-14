"""Cloisonnement des organisations dans PostgreSQL (row level security).

Utilisé par les migrations : toute nouvelle table qui porte tenant_id doit être protégée par
`protect(op, "nom_de_table")` dans sa migration ; un test vérifie qu'aucune n'est oubliée.
"""

POLICY = "tenant_isolation"
CONDITION = (
    "current_setting('setline.bypass', true) = 'on' "
    "OR {column}::text = current_setting('setline.tenant_id', true)"
)


def protect_sql(table: str, column: str = "tenant_id") -> list[str]:
    cond = CONDITION.format(column=column)
    return [
        f'ALTER TABLE "{table}" ENABLE ROW LEVEL SECURITY',
        f'ALTER TABLE "{table}" FORCE ROW LEVEL SECURITY',
        f'DROP POLICY IF EXISTS {POLICY} ON "{table}"',
        f'CREATE POLICY {POLICY} ON "{table}" USING ({cond}) WITH CHECK ({cond})',
    ]


def unprotect_sql(table: str) -> list[str]:
    return [
        f'DROP POLICY IF EXISTS {POLICY} ON "{table}"',
        f'ALTER TABLE "{table}" NO FORCE ROW LEVEL SECURITY',
        f'ALTER TABLE "{table}" DISABLE ROW LEVEL SECURITY',
    ]


def protect(op, table: str, column: str = "tenant_id") -> None:
    if op.get_bind().dialect.name != "postgresql":
        return
    for sql in protect_sql(table, column):
        op.execute(sql)


TENANT_TABLES_SQL = """
select table_name from information_schema.columns
where table_schema = current_schema() and column_name = 'tenant_id'
order by table_name
"""

_GRANTS = [
    "GRANT USAGE ON SCHEMA %I TO setline_app",
    "GRANT SELECT, INSERT, UPDATE, DELETE ON ALL TABLES IN SCHEMA %I TO setline_app",
    "GRANT USAGE, SELECT ON ALL SEQUENCES IN SCHEMA %I TO setline_app",
    "ALTER DEFAULT PRIVILEGES IN SCHEMA %I"
    " GRANT SELECT, INSERT, UPDATE, DELETE ON TABLES TO setline_app",
    "ALTER DEFAULT PRIVILEGES IN SCHEMA %I GRANT USAGE, SELECT ON SEQUENCES TO setline_app",
]

APP_ROLE_SQL = """
DO $$
BEGIN
  IF NOT EXISTS (SELECT 1 FROM pg_roles WHERE rolname = 'setline_app') THEN
    BEGIN
      CREATE ROLE setline_app NOLOGIN NOSUPERUSER NOBYPASSRLS;
    EXCEPTION WHEN insufficient_privilege THEN
      RAISE NOTICE 'Rôle setline_app non créé (droits insuffisants) : le propriétaire des
tables est soumis au RLS (FORCE)';
    END;
  END IF;
  IF EXISTS (SELECT 1 FROM pg_roles WHERE rolname = 'setline_app') THEN
{grants}
  END IF;
END
$$;
""".replace(
    "{grants}",
    "\n".join(f"    EXECUTE format('{g}', current_schema());" for g in _GRANTS),
)


# --- Comptes de connexion (B-19, rc.26) ---
#
# Le compte propriétaire des tables (POSTGRES_USER de l'image, superutilisateur) ne sert plus
# qu'aux migrations et à la restauration. L'API se connecte avec un login sans privilège, membre
# de setline_app (soumis au RLS) ; la sauvegarde avec un login en lecture seule. Le RLS protège
# d'une erreur de filtre dans le code, pas d'une injection SQL : setline.bypass est un réglage
# que toute session peut poser ; ce qui borne une injection, c'est ce login sans privilège.

APP_LOGIN = "setline_api"
BACKUP_LOGIN = "setline_backup"

_LOGIN_SQL = """
DO $$
BEGIN
  IF NOT EXISTS (SELECT 1 FROM pg_roles WHERE rolname = '{login}') THEN
    EXECUTE format('CREATE ROLE {login} LOGIN PASSWORD %L', current_setting('setline.mot'));
  ELSE
    EXECUTE format('ALTER ROLE {login} LOGIN PASSWORD %L', current_setting('setline.mot'));
  END IF;
  ALTER ROLE {login} NOSUPERUSER NOBYPASSRLS NOCREATEDB NOCREATEROLE;
  {grant}
END
$$;
"""


def login_sql(login: str) -> str:
    grant = (
        "GRANT setline_app TO setline_api;"
        if login == APP_LOGIN
        else "GRANT pg_read_all_data TO setline_backup;"
    )
    return _LOGIN_SQL.replace("{login}", login).replace("{grant}", grant)


def ensure_logins(connection, app_password: str | None, backup_password: str | None) -> list[str]:
    """Crée (ou remet au mot de passe de .env) les logins de l'API et de la sauvegarde."""
    from sqlalchemy import text

    done = []
    for login, password in ((APP_LOGIN, app_password), (BACKUP_LOGIN, backup_password)):
        if not password:
            continue
        # Mot de passe passé en paramètre, jamais dans le texte de la commande (journaux)
        connection.execute(text("select set_config('setline.mot', :p, true)"), {"p": password})
        connection.execute(text(login_sql(login)))
        done.append(login)
    connection.execute(text("select set_config('setline.mot', '', true)"))
    return done


def grant_app_role(database_url: str) -> list[str]:
    """Recrée le rôle applicatif et ses droits (après une restauration sur un autre serveur),
    puis les logins de l'API et de la sauvegarde si leurs mots de passe sont fournis."""
    import os

    from sqlalchemy import create_engine, text

    engine = create_engine(database_url)
    with engine.begin() as connection:
        connection.execute(text(APP_ROLE_SQL))
        logins = ensure_logins(
            connection,
            os.environ.get("SETLINE_DB_APP_PASSWORD"),
            os.environ.get("SETLINE_DB_BACKUP_PASSWORD"),
        )
    engine.dispose()
    return logins


if __name__ == "__main__":  # python -m app.core.rls
    from app.core.config import get_settings

    settings = get_settings()
    # Compte propriétaire des tables, s'il est déclaré à part (B-19) : lui seul donne les droits
    logins = grant_app_role(settings.migration_database_url or settings.database_url)
    done = f" ; logins : {', '.join(logins)}" if logins else ""
    print("Rôle setline_app et droits en place" + done)
