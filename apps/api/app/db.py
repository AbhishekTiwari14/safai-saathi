"""SQLAlchemy engine and session helpers configured for psycopg 3 and PgBouncer."""

from __future__ import annotations

from collections.abc import Generator
from typing import Any
from urllib.parse import urlparse

from sqlalchemy import Engine, create_engine
from sqlalchemy.orm import Session, sessionmaker
from sqlalchemy.pool import NullPool

_LOCAL_HOSTS = {"", "localhost", "127.0.0.1", "::1", "postgres"}


def normalize_psycopg_url(url: str) -> str:
    if url.startswith("postgresql://"):
        return "postgresql+psycopg://" + url[len("postgresql://") :]
    if url.startswith("postgres://"):
        return "postgresql+psycopg://" + url[len("postgres://") :]
    return url


def build_connect_args(url: str, *, transaction_pooler: bool) -> dict[str, Any]:
    args: dict[str, Any] = {"connect_timeout": 10}
    if transaction_pooler:
        # Supabase transaction pooler (port 6543) does not preserve server-side prepared statements.
        args["prepare_threshold"] = None
    parsed = urlparse(url)
    host = (parsed.hostname or "").lower()
    if "sslmode=" not in (parsed.query or "") and host not in _LOCAL_HOSTS:
        args["sslmode"] = "require"
    return args


def create_runtime_engine(database_url: str) -> Engine:
    """Create a serverless-safe NullPool engine for transaction-pooled runtime queries."""
    return create_engine(
        normalize_psycopg_url(database_url),
        poolclass=NullPool,
        connect_args=build_connect_args(database_url, transaction_pooler=True),
    )


def create_migration_engine(migration_url: str) -> Engine:
    """Create a NullPool engine for session-pooled Alembic migrations."""
    return create_engine(
        normalize_psycopg_url(migration_url),
        poolclass=NullPool,
        connect_args=build_connect_args(migration_url, transaction_pooler=False),
    )


def create_session_factory(engine: Engine) -> sessionmaker[Session]:
    return sessionmaker(bind=engine, autoflush=False, expire_on_commit=False)


def yield_session(
    factory: sessionmaker[Session],
) -> Generator[Session, None, None]:
    session = factory()
    try:
        yield session
    finally:
        session.close()
