"""Real PostgreSQL integration tests (requires isolated TEST_DATABASE_URL)."""

from __future__ import annotations

import os
import uuid
from concurrent.futures import ThreadPoolExecutor
from datetime import UTC, datetime
from pathlib import Path

import pytest
from alembic.config import Config
from fastapi import HTTPException
from sqlalchemy import text
from sqlalchemy.orm import Session

from alembic import command
from app.auth import ActorContext, AuthError, resolve_actor
from app.db import create_migration_engine, create_runtime_engine
from app.models import Membership, Workspace
from app.schemas import VerifyCommand, VerifyPayload
from app.services.cases import apply_case_action, list_cases
from scripts.seed_demo import seed_workspace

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
def test_alembic_migrations_seed_and_competing_actions_against_postgres():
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
            s1 = seed_workspace(
                session,
                workspace_id=ws_a.id,
                actor_id=uid_a,
                actor_name="Inspector A",
                now=datetime.now(UTC),
            )
            s2 = seed_workspace(
                session,
                workspace_id=ws_a.id,
                actor_id=uid_a,
                actor_name="Inspector A",
                now=datetime.now(UTC),
            )
            assert s1["created"] == 15
            assert s2["created"] == 0 and s2["preserved"] == 15

        with Session(runtime_engine) as session:
            actor_a = resolve_actor(session, uid_a)
            actor_b = resolve_actor(session, uid_b)
            assert actor_a.workspace_id != actor_b.workspace_id
            with pytest.raises(AuthError):
                resolve_actor(session, uuid.uuid4())

            for tbl in ("workspaces", "memberships", "complaints", "reports", "events"):
                rls = session.execute(
                    text(
                        "SELECT relrowsecurity FROM pg_class c "
                        "JOIN pg_namespace n ON n.oid = c.relnamespace "
                        "WHERE n.nspname = 'safai_saathi' AND c.relname = :tbl"
                    ),
                    {"tbl": tbl},
                ).scalar_one()
                assert rls is True

            cases_a = list_cases(session, actor_a, stage="NEW")
            target_id = uuid.UUID(cases_a.items[0].id)
            target_version = cases_a.items[0].version

        # Competing writers with distinct requestIds and the same expectedVersion:
        # exactly one succeeds and one receives HTTP 409 conflict.
        def _attempt_verify(idx: int) -> int:
            with Session(runtime_engine) as worker_session:
                try:
                    apply_case_action(
                        worker_session,
                        ActorContext(
                            user_id=uid_a,
                            workspace_id=actor_a.workspace_id,
                            workspace_label=actor_a.workspace_label,
                            role="inspector",
                            display_name="Inspector A",
                        ),
                        target_id,
                        VerifyCommand(
                            requestId=uuid.uuid4(),
                            expectedVersion=target_version,
                            action="VERIFY",
                            payload=VerifyPayload(
                                locality=f"Locality {idx}",
                                landmark=f"Landmark {idx}",
                                issue="Missed pickup",
                            ),
                        ),
                    )
                    return 200
                except HTTPException as exc:
                    return exc.status_code

        with ThreadPoolExecutor(max_workers=2) as pool:
            statuses = sorted(pool.map(_attempt_verify, (1, 2)))
        assert statuses == [200, 409]
    finally:
        mig_engine.dispose()
        runtime_engine.dispose()
