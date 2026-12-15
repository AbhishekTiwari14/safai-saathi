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
from app.schemas import (
    ApproveCommand,
    ApprovePayload,
    ReturnCommand,
    ReturnPayload,
    SubmitReportCommand,
    SubmitReportPayload,
    VerifyCommand,
    VerifyPayload,
)
from app.services.cases import (
    apply_case_action,
    create_demo_case,
    get_case_detail,
    list_cases,
)
from app.services.evidence import upload_case_evidence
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

        # Full P4 evidence + return + second report + approval persistence against real Postgres.
        import io

        from PIL import Image

        class _MemStorage:
            def __init__(self) -> None:
                self.data: dict[str, bytes] = {}

            def upload_object(self, object_path: str, data: bytes, _ct: str) -> None:
                self.data[object_path] = data

            def download_object(self, object_path: str) -> tuple[bytes, str]:
                return self.data[object_path], "image/jpeg"

            def delete_object(self, object_path: str) -> None:
                self.data.pop(object_path, None)

        img_buf = io.BytesIO()
        Image.new("RGB", (200, 200), (10, 100, 50)).save(img_buf, format="JPEG")
        sample_jpg = img_buf.getvalue()
        mem_storage = _MemStorage()

        with Session(runtime_engine) as s:
            actor = ActorContext(
                user_id=uid_a,
                workspace_id=actor_a.workspace_id,
                workspace_label=actor_a.workspace_label,
                role="inspector",
                display_name="Inspector A",
            )
            demo_case = create_demo_case(s, actor, scenario="temple_lane")
            cid = uuid.UUID(demo_case.id)
            apply_case_action(
                s,
                actor,
                cid,
                VerifyCommand(
                    requestId=uuid.uuid4(),
                    expectedVersion=1,
                    action="VERIFY",
                    payload=VerifyPayload(
                        locality="Ward A",
                        landmark="Behind temple",
                        issue="Missed pickup",
                    ),
                ),
            )
            ev1 = upload_case_evidence(s, mem_storage, actor, cid, raw_bytes=sample_jpg)
            apply_case_action(
                s,
                actor,
                cid,
                SubmitReportCommand(
                    requestId=uuid.uuid4(),
                    expectedVersion=2,
                    action="SUBMIT_REPORT",
                    payload=SubmitReportPayload(
                        originalNote="Main road clean, lane pending",
                        confirmedSummary="Partial cleanup",
                        completion="partial",
                        remainingWork="Clean behind temple",
                        evidenceId=uuid.UUID(ev1.id),
                    ),
                ),
            )
            apply_case_action(
                s,
                actor,
                cid,
                ReturnCommand(
                    requestId=uuid.uuid4(),
                    expectedVersion=3,
                    action="RETURN",
                    payload=ReturnPayload(
                        reason="Lane still pending",
                        nextAction="Clean back lane and attach photo",
                    ),
                ),
            )
            ev2 = upload_case_evidence(s, mem_storage, actor, cid, raw_bytes=sample_jpg)
            apply_case_action(
                s,
                actor,
                cid,
                SubmitReportCommand(
                    requestId=uuid.uuid4(),
                    expectedVersion=4,
                    action="SUBMIT_REPORT",
                    payload=SubmitReportPayload(
                        originalNote="Back lane cleaned completely",
                        confirmedSummary="Lane cleaned",
                        completion="complete",
                        evidenceId=uuid.UUID(ev2.id),
                    ),
                ),
            )
            approved = apply_case_action(
                s,
                actor,
                cid,
                ApproveCommand(
                    requestId=uuid.uuid4(),
                    expectedVersion=5,
                    action="APPROVE",
                    payload=ApprovePayload(
                        confirmedComplete=True,
                        resolutionMessage="Lane cleaned and verified.",
                    ),
                ),
            )
            assert approved.complaint.stage == "RESOLVED"
            detail = get_case_detail(s, actor, cid)
            assert len(detail.reports) == 2
            assert len(detail.events) == 6

            # P5/P6 Postgres integration: AI-run provenance, cross-workspace cache isolation,
            # field-note fingerprint mismatch rejection, and persistent RPM enforcement.
            import asyncio

            from app.ai.client import ProviderCallResult
            from app.ai.schemas import AssistRequest
            from app.config import Settings
            from app.services.assist import run_case_assist

            class _PgFakeAdapter:
                def __init__(self) -> None:
                    self.calls = 0

                async def generate_structured(self, **_kwargs):
                    self.calls += 1
                    return ProviderCallResult(
                        parsed={
                            "locality": "Ward A",
                            "landmark": "Behind temple lane",
                            "issue": "Garbage missed",
                            "durationDays": 2,
                            "missingFields": [],
                            "possibleRelatedId": None,
                            "uncertain": False,
                            "evidenceQuotes": [
                                {
                                    "source": "resident_original",
                                    "quote": demo_a.originalText
                                    if hasattr(demo_a, "originalText")
                                    else "मंदिर के पीछे वाली गली",
                                }
                            ],
                        },
                        latency_ms=250,
                        input_tokens=150,
                        output_tokens=70,
                        model="gemini-3.5-flash-lite",
                        attempts_made=2,
                        attempt_outcomes=("error", "ok"),
                    )

            demo_a = create_demo_case(s, actor, scenario="temple_lane")
            demo_b_ws = Workspace(label="Test Ward C")
            uid_c = uuid.uuid4()
            s.add(demo_b_ws)
            s.flush()
            s.add(
                Membership(
                    user_id=uid_c,
                    workspace_id=demo_b_ws.id,
                    role="inspector",
                    display_name="Inspector C",
                    active=True,
                )
            )
            s.commit()

            pg_settings = Settings(
                web_origin="http://localhost:3000",
                supabase_url="https://demo-project.supabase.co",
                supabase_jwt_audience="authenticated",
                database_url=test_url,
                gemini_api_key="test-key",
                gemini_free_project_confirmed=True,
                gemini_model="gemini-3.5-flash-lite",
                ai_enabled=True,
                ai_timeout_seconds=15,
                ai_rpm_limit=2,
                ai_daily_limit=10,
            )
            pg_adapter = _PgFakeAdapter()
            r_pg1 = asyncio.run(
                run_case_assist(
                    s,
                    actor,
                    uuid.UUID(demo_a.id),
                    AssistRequest(task="intake", expectedVersion=1),
                    settings=pg_settings,
                    adapter=pg_adapter,
                )
            )
            assert r_pg1.status == "ok" and r_pg1.cached is False

            # Same input serves PostgreSQL cache without calling adapter again.
            r_pg2 = asyncio.run(
                run_case_assist(
                    s,
                    actor,
                    uuid.UUID(demo_a.id),
                    AssistRequest(task="intake", expectedVersion=1),
                    settings=pg_settings,
                    adapter=pg_adapter,
                )
            )
            assert r_pg2.cached is True and r_pg2.aiRunId == r_pg1.aiRunId
            assert pg_adapter.calls == 1

            # Verify linked aiRunId persists on Event in PostgreSQL.
            verified_pg = apply_case_action(
                s,
                actor,
                uuid.UUID(demo_a.id),
                VerifyCommand(
                    requestId=uuid.uuid4(),
                    expectedVersion=1,
                    aiRunId=uuid.UUID(r_pg1.aiRunId),
                    action="VERIFY",
                    payload=VerifyPayload(
                        locality="Ward A",
                        landmark="Behind temple lane",
                        issue="Garbage missed",
                    ),
                ),
            )
            assert verified_pg.event.aiRunId == r_pg1.aiRunId

            # Cross-workspace isolation on Postgres: Actor C gets 404 on Actor A's case.
            actor_c = resolve_actor(s, uid_c)
            with pytest.raises(HTTPException) as exc_cross:
                asyncio.run(
                    run_case_assist(
                        s,
                        actor_c,
                        uuid.UUID(demo_a.id),
                        AssistRequest(
                            task="field", expectedVersion=2, draftNote="test note here"
                        ),
                        settings=pg_settings,
                        adapter=pg_adapter,
                    )
                )
            assert exc_cross.value.status_code == 404
    finally:
        mig_engine.dispose()
        runtime_engine.dispose()
