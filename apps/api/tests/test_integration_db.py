"""Real PostgreSQL integration tests (requires isolated TEST_DATABASE_URL)."""

from __future__ import annotations

import os
import uuid
from pathlib import Path

import pytest
from alembic.config import Config
from sqlalchemy import text
from sqlalchemy.orm import Session

from alembic import command
from app.auth import AuthError, resolve_actor
from app.db import create_migration_engine, create_runtime_engine
from app.models import Membership, Workspace

API_ROOT = Path(__file__).resolve().parents[1]


def _get_isolated_test_db_url() -> str:
    url = os.environ.get("TEST_DATABASE_URL", "").strip()
    if not url:
        pytest.skip("TEST_DATABASE_URL is not configured for integration tests.")
    lowered = url.lower()
    if "supabase.co" in lowered or "pooler.supabase.com" in lowered:
        pytest.fail(
            "Refusing to run destructive integration tests against Supabase DB."
        )
    return url


@pytest.mark.integration
def test_alembic_migration_and_workspace_isolation_against_postgres():
    test_url = _get_isolated_test_db_url()
    alembic_cfg = Config(str(API_ROOT / "alembic.ini"))
    alembic_cfg.set_main_option("script_location", str(API_ROOT / "alembic"))
    alembic_cfg.set_main_option("sqlalchemy.url", test_url)

    command.downgrade(alembic_cfg, "base")
    command.upgrade(alembic_cfg, "head")

    mig_engine = create_migration_engine(test_url)
    runtime_engine = create_runtime_engine(test_url)
    try:
        uid_a = uuid.uuid4()
        uid_b = uuid.uuid4()
        with Session(mig_engine) as session:
            ws_a = Workspace(label="Test Ward A")
            ws_b = Workspace(label="Test Ward B")
            session.add_all([ws_a, ws_b])
            session.flush()
            session.add_all(
                [
                    Membership(
                        user_id=uid_a,
                        workspace_id=ws_a.id,
                        role="inspector",
                        display_name="Inspector A",
                        active=True,
                    ),
                    Membership(
                        user_id=uid_b,
                        workspace_id=ws_b.id,
                        role="field",
                        display_name="Field B",
                        active=True,
                    ),
                ]
            )
            session.commit()

        with Session(runtime_engine) as session:
            actor_a = resolve_actor(session, uid_a)
            actor_b = resolve_actor(session, uid_b)
            assert actor_a.workspace_label == "Test Ward A"
            assert actor_a.role == "inspector"
            assert actor_b.workspace_label == "Test Ward B"
            assert actor_b.role == "field"
            assert actor_a.workspace_id != actor_b.workspace_id
            with pytest.raises(AuthError):
                resolve_actor(session, uuid.uuid4())
            rls_enabled = session.execute(
                text(
                    "SELECT relrowsecurity FROM pg_class c "
                    "JOIN pg_namespace n ON n.oid = c.relnamespace "
                    "WHERE n.nspname = 'safai_saathi' AND c.relname = 'memberships'"
                )
            ).scalar_one()
            assert rls_enabled is True
    finally:
        mig_engine.dispose()
        runtime_engine.dispose()
