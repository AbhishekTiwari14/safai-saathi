"""Alembic environment using MIGRATION_DATABASE_URL and private schema isolation."""

from __future__ import annotations

from logging.config import fileConfig

from sqlalchemy import text

from alembic import context
from app.config import get_migration_database_url
from app.db import create_migration_engine
from app.models import SCHEMA_NAME, Base

config = context.config

if config.config_file_name is not None:
    fileConfig(config.config_file_name)

target_metadata = Base.metadata


def _include_name(name: str | None, type_: str, _parent_names: dict) -> bool:
    if type_ == "schema":
        return name == SCHEMA_NAME
    return True


def _resolve_migration_url() -> str:
    override = config.get_main_option("sqlalchemy.url")
    if override:
        return override
    url = get_migration_database_url()
    if not url:
        raise RuntimeError(
            "MIGRATION_DATABASE_URL must be configured before running Alembic migrations."
        )
    return url


def run_migrations_offline() -> None:
    url = _resolve_migration_url()
    context.configure(
        url=url,
        target_metadata=target_metadata,
        literal_binds=True,
        dialect_opts={"paramstyle": "named"},
        include_schemas=True,
        include_name=_include_name,
        version_table_schema=SCHEMA_NAME,
    )
    with context.begin_transaction():
        context.run_migrations()


def run_migrations_online() -> None:
    engine = create_migration_engine(_resolve_migration_url())
    try:
        with engine.connect() as connection:
            connection.execute(text(f"CREATE SCHEMA IF NOT EXISTS {SCHEMA_NAME}"))
            connection.execute(text(f"REVOKE ALL ON SCHEMA {SCHEMA_NAME} FROM PUBLIC"))
            connection.commit()

            context.configure(
                connection=connection,
                target_metadata=target_metadata,
                include_schemas=True,
                include_name=_include_name,
                version_table_schema=SCHEMA_NAME,
            )
            with context.begin_transaction():
                context.run_migrations()
    finally:
        engine.dispose()


if context.is_offline_mode():
    run_migrations_offline()
else:
    run_migrations_online()
