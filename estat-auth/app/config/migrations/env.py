import asyncio
import os
from logging.config import fileConfig

from alembic import context
from sqlalchemy import pool
from sqlalchemy.engine import Connection
from sqlalchemy.ext.asyncio import async_engine_from_config

from apps import INSTALLED_APPS
from config.apps import load_models
from config.db import Base
from config.settings import DB_SETTINGS

load_models()

EXCLUDED_TABLES = (
    "auth_group",
    "auth_group_permissions",
    'auth_permission',
    'auth_user',
    'auth_user_groups',
    'auth_user_user_permissions',
    'django_admin_log',
    'django_content_type',
    'django_migrations',
    'django_session',
)

# `alembic -x app=<app_nomi> revision --autogenerate ...` berilsa,
# faqat shu app'ga tegishli jadvallar solishtiriladi.
CURRENT_APP = context.get_x_argument(as_dictionary=True).get("app")


def _table_app(object, type_):
    table = object if type_ == "table" else getattr(object, "table", None)
    if table is None:
        return None
    return table.info.get("app")


def include_object(object, name, type_, reflected, compare_to):
    if type_ == "table" and name in EXCLUDED_TABLES:
        return False

    if CURRENT_APP:
        # Bazada bor, lekin modelda yo'q jadvallar boshqa app'ga tegishli bo'lishi mumkin - tegmaymiz
        if reflected and compare_to is None:
            return False
        return _table_app(object, type_) == CURRENT_APP

    return True


def check_version_locations() -> None:
    locations = {
        os.path.normcase(os.path.abspath(path.strip()))
        for path in (config.get_main_option("version_locations") or "").splitlines()
        if path.strip()
    }
    root = os.path.dirname(os.path.abspath(config.config_file_name))
    for app in INSTALLED_APPS:
        path = os.path.normcase(os.path.abspath(os.path.join(root, "apps", app, "migrations")))
        if path not in locations:
            raise RuntimeError(
                f"'{app}' app'ining migrations papkasi alembic.ini dagi version_locations ga qo'shilmagan"
            )


config = context.config

if config.config_file_name is not None:
    fileConfig(config.config_file_name)

target_metadata = Base.metadata
# MIGRATION_URL: pgbouncer bo'lsa uni chetlab, to'g'ridan-to'g'ri Postgres (DDL va advisory lock uchun)
config.set_main_option("sqlalchemy.url", DB_SETTINGS.MIGRATION_URL.replace("%", "%%"))
check_version_locations()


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
        include_object=include_object,
    )

    with context.begin_transaction():
        context.run_migrations()


def do_run_migrations(connection: Connection) -> None:
    context.configure(connection=connection, target_metadata=target_metadata, include_object=include_object)

    with context.begin_transaction():
        context.run_migrations()


async def run_async_migrations() -> None:
    """In this scenario we need to create an Engine
    and associate a connection with the context.

    """

    connectable = async_engine_from_config(
        config.get_section(config.config_ini_section, {}),
        prefix="sqlalchemy.",
        poolclass=pool.NullPool,
    )

    async with connectable.connect() as connection:
        await connection.run_sync(do_run_migrations)

    await connectable.dispose()


def run_migrations_online() -> None:
    """Run migrations in 'online' mode."""

    asyncio.run(run_async_migrations())


if context.is_offline_mode():
    run_migrations_offline()
else:
    run_migrations_online()
