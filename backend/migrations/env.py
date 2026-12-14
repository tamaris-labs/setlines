from logging.config import fileConfig

from alembic import context
from sqlalchemy import engine_from_config, pool

# this is the Alembic Config object, which provides
# access to the values within the .ini file in use.
config = context.config

# Interpret the config file for Python logging.
# This line sets up loggers basically.
if config.config_file_name is not None:
    fileConfig(config.config_file_name)

# add your model's MetaData object here
# for 'autogenerate' support
# from myapp import mymodel
# target_metadata = mymodel.Base.metadata
from app import models  # noqa: E402,F401
from app.core.config import get_settings  # noqa: E402
from app.core.db import Base  # noqa: E402
from app.core.extensions import load_pro  # noqa: E402

# Modèles de la version Pro, si elle est dans l'image (0.6.0) : comparés à leur branche « pro »
load_pro()

# Compte propriétaire des tables s'il est déclaré à part (B-19, rc.26) ; sinon celui de l'API
_settings = get_settings()
config.set_main_option(
    "sqlalchemy.url",
    (_settings.migration_database_url or _settings.database_url).replace("%", "%%"),
)
target_metadata = Base.metadata

# other values from the config, defined by the needs of env.py,
# can be acquired:
# my_important_option = config.get_main_option("my_important_option")
# ... etc.


#: Index écrits à la main dans une migration (expressions propres à PostgreSQL), absents des
#: modèles : l'autogénération ne doit pas proposer de les supprimer.
MANUAL_INDEXES = {"ix_expert_document_fts"}


def include_object(obj, name, type_, reflected, compare_to):
    return not (type_ == "index" and name in MANUAL_INDEXES)


def run_migrations_offline() -> None:
    """Run migrations in 'offline' mode.

    This configures the context with just a URL
    and not an Engine, though an Engine is acceptable
    here as well.  By skipping the Engine creation
    we don't even need a DBAPI to be available.

    Calls to context.execute() here emit the given string to the
    script output.

    """
    url = config.get_main_option("sqlalchemy.url")
    context.configure(
        url=url,
        target_metadata=target_metadata,
        literal_binds=True,
        dialect_opts={"paramstyle": "named"},
    )

    with context.begin_transaction():
        context.run_migrations()


def run_migrations_online() -> None:
    """Run migrations in 'online' mode.

    In this scenario we need to create an Engine
    and associate a connection with the context.

    """
    connectable = engine_from_config(
        config.get_section(config.config_ini_section, {}),
        prefix="sqlalchemy.",
        poolclass=pool.NullPool,
    )

    with connectable.connect() as connection:
        if connection.dialect.name == "postgresql":
            # Les migrations voient toutes les organisations (cloisonnement RLS levé)
            from sqlalchemy import text

            connection.execute(text("select set_config('setline.bypass', 'on', false)"))
            connection.commit()
        context.configure(
            connection=connection,
            target_metadata=target_metadata,
            include_object=include_object,
            render_as_batch=connection.dialect.name == "sqlite",
        )

        with context.begin_transaction():
            context.run_migrations()


if context.is_offline_mode():
    run_migrations_offline()
else:
    run_migrations_online()
