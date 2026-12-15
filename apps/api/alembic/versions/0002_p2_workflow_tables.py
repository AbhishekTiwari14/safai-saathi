"""Add complaints, evidence, reports, ai_runs, events tables and RLS protections.

Revision ID: 0002_p2_workflow_tables
Revises: 0001_p1_workspaces_memberships
Create Date: 2026-12-15
"""

from __future__ import annotations

from collections.abc import Sequence

import sqlalchemy as sa
from sqlalchemy.dialects import postgresql

from alembic import op

revision: str = "0002_p2_workflow_tables"
down_revision: str | Sequence[str] | None = "0001_p1_workspaces_memberships"
branch_labels: str | Sequence[str] | None = None
depends_on: str | Sequence[str] | None = None

SCHEMA = "safai_saathi"


def upgrade() -> None:
    op.create_table(
        "complaints",
        sa.Column("id", postgresql.UUID(as_uuid=True), nullable=False),
        sa.Column("workspace_id", postgresql.UUID(as_uuid=True), nullable=False),
        sa.Column("docket", sa.String(length=32), nullable=False),
        sa.Column("original_text", sa.Text(), nullable=False),
        sa.Column("source", sa.String(length=64), nullable=False),
        sa.Column("resident_name", sa.String(length=120), nullable=False),
        sa.Column("locality", sa.String(length=160), nullable=True),
        sa.Column("landmark", sa.String(length=200), nullable=True),
        sa.Column("issue", sa.String(length=200), nullable=False),
        sa.Column("possible_duplicate_docket", sa.String(length=32), nullable=True),
        sa.Column("received_at", sa.DateTime(timezone=True), nullable=False),
        sa.Column("due_at", sa.DateTime(timezone=True), nullable=False),
        sa.Column("stage", sa.String(length=24), nullable=False),
        sa.Column("version", sa.Integer(), server_default=sa.text("1"), nullable=False),
        sa.Column(
            "feedback",
            sa.String(length=24),
            server_default=sa.text("'NONE'"),
            nullable=False,
        ),
        sa.Column(
            "reopened_count", sa.Integer(), server_default=sa.text("0"), nullable=False
        ),
        sa.Column(
            "updated_at",
            sa.DateTime(timezone=True),
            server_default=sa.text("now()"),
            nullable=False,
        ),
        sa.CheckConstraint(
            "stage IN ('NEW', 'WAITING', 'FIELD', 'REVIEW', 'RESOLVED', 'REJECTED')",
            name="ck_complaints_stage",
        ),
        sa.CheckConstraint(
            "feedback IN ('NONE', 'PENDING', 'CONFIRMED', 'DISPUTED')",
            name="ck_complaints_feedback",
        ),
        sa.ForeignKeyConstraint(
            ["workspace_id"],
            [f"{SCHEMA}.workspaces.id"],
            ondelete="RESTRICT",
        ),
        sa.PrimaryKeyConstraint("id"),
        sa.UniqueConstraint(
            "workspace_id", "docket", name="uq_complaints_workspace_docket"
        ),
        schema=SCHEMA,
    )
    op.create_index(
        "ix_safai_saathi_complaints_workspace_stage_due",
        "complaints",
        ["workspace_id", "stage", "due_at"],
        unique=False,
        schema=SCHEMA,
    )

    op.create_table(
        "evidence",
        sa.Column("id", postgresql.UUID(as_uuid=True), nullable=False),
        sa.Column("complaint_id", postgresql.UUID(as_uuid=True), nullable=False),
        sa.Column("kind", sa.String(length=24), nullable=False),
        sa.Column("private_path", sa.String(length=300), nullable=False),
        sa.Column("sha256", sa.String(length=64), nullable=False),
        sa.Column("media_type", sa.String(length=64), nullable=False),
        sa.Column("byte_count", sa.Integer(), nullable=False),
        sa.Column("uploaded_by", postgresql.UUID(as_uuid=True), nullable=False),
        sa.Column(
            "created_at",
            sa.DateTime(timezone=True),
            server_default=sa.text("now()"),
            nullable=False,
        ),
        sa.CheckConstraint("kind IN ('intake', 'field')", name="ck_evidence_kind"),
        sa.CheckConstraint("byte_count > 0", name="ck_evidence_byte_count"),
        sa.ForeignKeyConstraint(
            ["complaint_id"],
            [f"{SCHEMA}.complaints.id"],
            ondelete="RESTRICT",
        ),
        sa.PrimaryKeyConstraint("id"),
        schema=SCHEMA,
    )
    op.create_index(
        "ix_safai_saathi_evidence_complaint",
        "evidence",
        ["complaint_id"],
        unique=False,
        schema=SCHEMA,
    )

    op.create_table(
        "reports",
        sa.Column("id", postgresql.UUID(as_uuid=True), nullable=False),
        sa.Column("complaint_id", postgresql.UUID(as_uuid=True), nullable=False),
        sa.Column("attempt", sa.Integer(), nullable=False),
        sa.Column("original_note", sa.Text(), nullable=False),
        sa.Column("confirmed_summary", sa.Text(), nullable=False),
        sa.Column("completion", sa.String(length=24), nullable=False),
        sa.Column("remaining_work", sa.Text(), nullable=True),
        sa.Column("evidence_id", postgresql.UUID(as_uuid=True), nullable=True),
        sa.Column("submitted_by", postgresql.UUID(as_uuid=True), nullable=False),
        sa.Column(
            "submitted_at",
            sa.DateTime(timezone=True),
            server_default=sa.text("now()"),
            nullable=False,
        ),
        sa.CheckConstraint("attempt >= 1", name="ck_reports_attempt"),
        sa.CheckConstraint(
            "completion IN ('complete', 'partial', 'unknown')",
            name="ck_reports_completion",
        ),
        sa.ForeignKeyConstraint(
            ["complaint_id"],
            [f"{SCHEMA}.complaints.id"],
            ondelete="RESTRICT",
        ),
        sa.ForeignKeyConstraint(
            ["evidence_id"],
            [f"{SCHEMA}.evidence.id"],
            ondelete="RESTRICT",
        ),
        sa.PrimaryKeyConstraint("id"),
        sa.UniqueConstraint(
            "complaint_id", "attempt", name="uq_reports_complaint_attempt"
        ),
        sa.UniqueConstraint("evidence_id", name="uq_reports_evidence_id"),
        schema=SCHEMA,
    )

    op.create_table(
        "ai_runs",
        sa.Column("id", postgresql.UUID(as_uuid=True), nullable=False),
        sa.Column("workspace_id", postgresql.UUID(as_uuid=True), nullable=False),
        sa.Column("complaint_id", postgresql.UUID(as_uuid=True), nullable=False),
        sa.Column("actor_id", postgresql.UUID(as_uuid=True), nullable=False),
        sa.Column("case_version", sa.Integer(), nullable=False),
        sa.Column("task", sa.String(length=24), nullable=False),
        sa.Column("input_hash", sa.String(length=64), nullable=False),
        sa.Column("prompt_version", sa.String(length=32), nullable=False),
        sa.Column("model", sa.String(length=64), nullable=False),
        sa.Column("status", sa.String(length=24), nullable=False),
        sa.Column(
            "validated_json", postgresql.JSONB(astext_type=sa.Text()), nullable=True
        ),
        sa.Column("latency_ms", sa.Integer(), nullable=True),
        sa.Column("input_tokens", sa.Integer(), nullable=True),
        sa.Column("output_tokens", sa.Integer(), nullable=True),
        sa.Column(
            "created_at",
            sa.DateTime(timezone=True),
            server_default=sa.text("now()"),
            nullable=False,
        ),
        sa.CheckConstraint(
            "task IN ('intake', 'field', 'review')", name="ck_ai_runs_task"
        ),
        sa.CheckConstraint(
            "status IN ('ok', 'abstained', 'error', 'timeout', 'quota')",
            name="ck_ai_runs_status",
        ),
        sa.ForeignKeyConstraint(
            ["complaint_id"],
            [f"{SCHEMA}.complaints.id"],
            ondelete="RESTRICT",
        ),
        sa.ForeignKeyConstraint(
            ["workspace_id"],
            [f"{SCHEMA}.workspaces.id"],
            ondelete="RESTRICT",
        ),
        sa.PrimaryKeyConstraint("id"),
        schema=SCHEMA,
    )

    op.create_table(
        "events",
        sa.Column("id", postgresql.UUID(as_uuid=True), nullable=False),
        sa.Column("complaint_id", postgresql.UUID(as_uuid=True), nullable=False),
        sa.Column("seq", sa.Integer(), nullable=False),
        sa.Column("actor_id", postgresql.UUID(as_uuid=True), nullable=False),
        sa.Column("actor_name", sa.String(length=120), nullable=False),
        sa.Column("action", sa.String(length=32), nullable=False),
        sa.Column("from_stage", sa.String(length=24), nullable=True),
        sa.Column("to_stage", sa.String(length=24), nullable=False),
        sa.Column("reason", sa.Text(), nullable=True),
        sa.Column("report_id", postgresql.UUID(as_uuid=True), nullable=True),
        sa.Column("ai_run_id", postgresql.UUID(as_uuid=True), nullable=True),
        sa.Column("request_id", postgresql.UUID(as_uuid=True), nullable=False),
        sa.Column("request_hash", sa.String(length=64), nullable=False),
        sa.Column(
            "details",
            postgresql.JSONB(astext_type=sa.Text()),
            server_default=sa.text("'{}'::jsonb"),
            nullable=False,
        ),
        sa.Column(
            "created_at",
            sa.DateTime(timezone=True),
            server_default=sa.text("now()"),
            nullable=False,
        ),
        sa.CheckConstraint("seq >= 1", name="ck_events_seq"),
        sa.ForeignKeyConstraint(
            ["ai_run_id"],
            [f"{SCHEMA}.ai_runs.id"],
            ondelete="RESTRICT",
        ),
        sa.ForeignKeyConstraint(
            ["complaint_id"],
            [f"{SCHEMA}.complaints.id"],
            ondelete="RESTRICT",
        ),
        sa.ForeignKeyConstraint(
            ["report_id"],
            [f"{SCHEMA}.reports.id"],
            ondelete="RESTRICT",
        ),
        sa.PrimaryKeyConstraint("id"),
        sa.UniqueConstraint(
            "complaint_id", "request_id", name="uq_events_complaint_request"
        ),
        sa.UniqueConstraint("complaint_id", "seq", name="uq_events_complaint_seq"),
        schema=SCHEMA,
    )
    op.create_index(
        "ix_safai_saathi_events_complaint_seq",
        "events",
        ["complaint_id", "seq"],
        unique=False,
        schema=SCHEMA,
    )

    for tbl in ("complaints", "evidence", "reports", "ai_runs", "events"):
        op.execute(f"ALTER TABLE {SCHEMA}.{tbl} ENABLE ROW LEVEL SECURITY")
    op.execute(f"REVOKE ALL ON ALL TABLES IN SCHEMA {SCHEMA} FROM PUBLIC")
    op.execute(
        f"""
        DO $$
        BEGIN
            IF EXISTS (SELECT 1 FROM pg_roles WHERE rolname = 'anon') THEN
                REVOKE ALL ON ALL TABLES IN SCHEMA {SCHEMA} FROM anon;
            END IF;
            IF EXISTS (SELECT 1 FROM pg_roles WHERE rolname = 'authenticated') THEN
                REVOKE ALL ON ALL TABLES IN SCHEMA {SCHEMA} FROM authenticated;
            END IF;
        END
        $$;
        """
    )


def downgrade() -> None:
    op.drop_index(
        "ix_safai_saathi_events_complaint_seq", table_name="events", schema=SCHEMA
    )
    op.drop_table("events", schema=SCHEMA)
    op.drop_table("ai_runs", schema=SCHEMA)
    op.drop_table("reports", schema=SCHEMA)
    op.drop_index(
        "ix_safai_saathi_evidence_complaint", table_name="evidence", schema=SCHEMA
    )
    op.drop_table("evidence", schema=SCHEMA)
    op.drop_index(
        "ix_safai_saathi_complaints_workspace_stage_due",
        table_name="complaints",
        schema=SCHEMA,
    )
    op.drop_table("complaints", schema=SCHEMA)
