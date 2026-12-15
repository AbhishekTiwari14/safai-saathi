"""SQLAlchemy ORM models for P1 workspaces/memberships and P2 grievance workflow."""

from __future__ import annotations

import uuid
from datetime import datetime
from typing import Any

from sqlalchemy import (
    JSON,
    Boolean,
    CheckConstraint,
    DateTime,
    ForeignKey,
    Index,
    Integer,
    MetaData,
    String,
    Text,
    UniqueConstraint,
    Uuid,
    func,
    text,
)
from sqlalchemy.dialects.postgresql import JSONB
from sqlalchemy.orm import DeclarativeBase, Mapped, mapped_column, relationship

SCHEMA_NAME = "safai_saathi"


class Base(DeclarativeBase):
    metadata = MetaData(schema=SCHEMA_NAME)


class Workspace(Base):
    """Isolated municipal inspection workspace (e.g. a Lucknow ward)."""

    __tablename__ = "workspaces"

    id: Mapped[uuid.UUID] = mapped_column(
        Uuid(as_uuid=True), primary_key=True, default=uuid.uuid4
    )
    label: Mapped[str] = mapped_column(String(160), nullable=False)
    created_at: Mapped[datetime] = mapped_column(
        DateTime(timezone=True), server_default=func.now(), nullable=False
    )


class Membership(Base):
    """Server-authoritative mapping from verified Supabase user_id to workspace and role."""

    __tablename__ = "memberships"
    __table_args__ = (
        CheckConstraint("role IN ('inspector', 'field')", name="ck_memberships_role"),
        {"schema": SCHEMA_NAME},
    )

    id: Mapped[uuid.UUID] = mapped_column(
        Uuid(as_uuid=True), primary_key=True, default=uuid.uuid4
    )
    user_id: Mapped[uuid.UUID] = mapped_column(
        Uuid(as_uuid=True), nullable=False, unique=True
    )
    workspace_id: Mapped[uuid.UUID] = mapped_column(
        Uuid(as_uuid=True),
        ForeignKey(f"{SCHEMA_NAME}.workspaces.id", ondelete="RESTRICT"),
        nullable=False,
        index=True,
    )
    role: Mapped[str] = mapped_column(String(32), nullable=False)
    display_name: Mapped[str] = mapped_column(String(120), nullable=False)
    active: Mapped[bool] = mapped_column(
        Boolean, nullable=False, server_default=text("true"), default=True
    )
    created_at: Mapped[datetime] = mapped_column(
        DateTime(timezone=True), server_default=func.now(), nullable=False
    )

    workspace: Mapped[Workspace] = relationship()


class Complaint(Base):
    """Sanitation missed-pickup grievance scoped to a single workspace."""

    __tablename__ = "complaints"
    __table_args__ = (
        CheckConstraint(
            "stage IN ('NEW', 'WAITING', 'FIELD', 'REVIEW', 'RESOLVED', 'REJECTED')",
            name="ck_complaints_stage",
        ),
        CheckConstraint(
            "feedback IN ('NONE', 'PENDING', 'CONFIRMED', 'DISPUTED')",
            name="ck_complaints_feedback",
        ),
        UniqueConstraint(
            "workspace_id", "docket", name="uq_complaints_workspace_docket"
        ),
        Index(
            "ix_safai_saathi_complaints_workspace_stage_due",
            "workspace_id",
            "stage",
            "due_at",
        ),
        {"schema": SCHEMA_NAME},
    )

    id: Mapped[uuid.UUID] = mapped_column(
        Uuid(as_uuid=True), primary_key=True, default=uuid.uuid4
    )
    workspace_id: Mapped[uuid.UUID] = mapped_column(
        Uuid(as_uuid=True),
        ForeignKey(f"{SCHEMA_NAME}.workspaces.id", ondelete="RESTRICT"),
        nullable=False,
    )
    docket: Mapped[str] = mapped_column(String(32), nullable=False)
    original_text: Mapped[str] = mapped_column(Text, nullable=False)
    source: Mapped[str] = mapped_column(String(64), nullable=False)
    resident_name: Mapped[str] = mapped_column(String(120), nullable=False)
    locality: Mapped[str | None] = mapped_column(String(160), nullable=True)
    landmark: Mapped[str | None] = mapped_column(String(200), nullable=True)
    issue: Mapped[str] = mapped_column(String(200), nullable=False)
    possible_duplicate_docket: Mapped[str | None] = mapped_column(
        String(32), nullable=True
    )
    received_at: Mapped[datetime] = mapped_column(
        DateTime(timezone=True), nullable=False
    )
    due_at: Mapped[datetime] = mapped_column(DateTime(timezone=True), nullable=False)
    stage: Mapped[str] = mapped_column(String(24), nullable=False)
    version: Mapped[int] = mapped_column(
        Integer, nullable=False, server_default=text("1"), default=1
    )
    feedback: Mapped[str] = mapped_column(
        String(24), nullable=False, server_default=text("'NONE'"), default="NONE"
    )
    reopened_count: Mapped[int] = mapped_column(
        Integer, nullable=False, server_default=text("0"), default=0
    )
    updated_at: Mapped[datetime] = mapped_column(
        DateTime(timezone=True), server_default=func.now(), nullable=False
    )


class Evidence(Base):
    """Private evidence metadata attached to a complaint."""

    __tablename__ = "evidence"
    __table_args__ = (
        CheckConstraint("kind IN ('intake', 'field')", name="ck_evidence_kind"),
        CheckConstraint("byte_count > 0", name="ck_evidence_byte_count"),
        Index("ix_safai_saathi_evidence_complaint", "complaint_id"),
        {"schema": SCHEMA_NAME},
    )

    id: Mapped[uuid.UUID] = mapped_column(
        Uuid(as_uuid=True), primary_key=True, default=uuid.uuid4
    )
    complaint_id: Mapped[uuid.UUID] = mapped_column(
        Uuid(as_uuid=True),
        ForeignKey(f"{SCHEMA_NAME}.complaints.id", ondelete="RESTRICT"),
        nullable=False,
    )
    kind: Mapped[str] = mapped_column(String(24), nullable=False)
    private_path: Mapped[str] = mapped_column(String(300), nullable=False)
    sha256: Mapped[str] = mapped_column(String(64), nullable=False)
    media_type: Mapped[str] = mapped_column(String(64), nullable=False)
    byte_count: Mapped[int] = mapped_column(Integer, nullable=False)
    uploaded_by: Mapped[uuid.UUID] = mapped_column(Uuid(as_uuid=True), nullable=False)
    created_at: Mapped[datetime] = mapped_column(
        DateTime(timezone=True), server_default=func.now(), nullable=False
    )


class Report(Base):
    """Immutable field visit report (retained across returns and reopenings)."""

    __tablename__ = "reports"
    __table_args__ = (
        CheckConstraint("attempt >= 1", name="ck_reports_attempt"),
        CheckConstraint(
            "completion IN ('complete', 'partial', 'unknown')",
            name="ck_reports_completion",
        ),
        UniqueConstraint(
            "complaint_id", "attempt", name="uq_reports_complaint_attempt"
        ),
        UniqueConstraint("evidence_id", name="uq_reports_evidence_id"),
        {"schema": SCHEMA_NAME},
    )

    id: Mapped[uuid.UUID] = mapped_column(
        Uuid(as_uuid=True), primary_key=True, default=uuid.uuid4
    )
    complaint_id: Mapped[uuid.UUID] = mapped_column(
        Uuid(as_uuid=True),
        ForeignKey(f"{SCHEMA_NAME}.complaints.id", ondelete="RESTRICT"),
        nullable=False,
    )
    attempt: Mapped[int] = mapped_column(Integer, nullable=False)
    original_note: Mapped[str] = mapped_column(Text, nullable=False)
    confirmed_summary: Mapped[str] = mapped_column(Text, nullable=False)
    completion: Mapped[str] = mapped_column(String(24), nullable=False)
    remaining_work: Mapped[str | None] = mapped_column(Text, nullable=True)
    evidence_id: Mapped[uuid.UUID | None] = mapped_column(
        Uuid(as_uuid=True),
        ForeignKey(f"{SCHEMA_NAME}.evidence.id", ondelete="RESTRICT"),
        nullable=True,
    )
    submitted_by: Mapped[uuid.UUID] = mapped_column(Uuid(as_uuid=True), nullable=False)
    submitted_at: Mapped[datetime] = mapped_column(
        DateTime(timezone=True), server_default=func.now(), nullable=False
    )


class AIRun(Base):
    """Redacted telemetry record for AI assist invocations (activated in P5)."""

    __tablename__ = "ai_runs"
    __table_args__ = (
        CheckConstraint(
            "task IN ('intake', 'field', 'review')", name="ck_ai_runs_task"
        ),
        CheckConstraint(
            "status IN ('ok', 'abstained', 'error', 'timeout', 'quota')",
            name="ck_ai_runs_status",
        ),
        {"schema": SCHEMA_NAME},
    )

    id: Mapped[uuid.UUID] = mapped_column(
        Uuid(as_uuid=True), primary_key=True, default=uuid.uuid4
    )
    workspace_id: Mapped[uuid.UUID] = mapped_column(
        Uuid(as_uuid=True),
        ForeignKey(f"{SCHEMA_NAME}.workspaces.id", ondelete="RESTRICT"),
        nullable=False,
    )
    complaint_id: Mapped[uuid.UUID] = mapped_column(
        Uuid(as_uuid=True),
        ForeignKey(f"{SCHEMA_NAME}.complaints.id", ondelete="RESTRICT"),
        nullable=False,
    )
    actor_id: Mapped[uuid.UUID] = mapped_column(Uuid(as_uuid=True), nullable=False)
    case_version: Mapped[int] = mapped_column(Integer, nullable=False)
    task: Mapped[str] = mapped_column(String(24), nullable=False)
    input_hash: Mapped[str] = mapped_column(String(64), nullable=False)
    prompt_version: Mapped[str] = mapped_column(String(32), nullable=False)
    model: Mapped[str] = mapped_column(String(64), nullable=False)
    status: Mapped[str] = mapped_column(String(24), nullable=False)
    validated_json: Mapped[dict[str, Any] | None] = mapped_column(
        JSON().with_variant(JSONB(), "postgresql"), nullable=True
    )
    latency_ms: Mapped[int | None] = mapped_column(Integer, nullable=True)
    input_tokens: Mapped[int | None] = mapped_column(Integer, nullable=True)
    output_tokens: Mapped[int | None] = mapped_column(Integer, nullable=True)
    created_at: Mapped[datetime] = mapped_column(
        DateTime(timezone=True), server_default=func.now(), nullable=False
    )


class Event(Base):
    """Append-only audit trail with per-case sequence and idempotent request tracking."""

    __tablename__ = "events"
    __table_args__ = (
        CheckConstraint("seq >= 1", name="ck_events_seq"),
        UniqueConstraint("complaint_id", "seq", name="uq_events_complaint_seq"),
        UniqueConstraint(
            "complaint_id", "request_id", name="uq_events_complaint_request"
        ),
        Index("ix_safai_saathi_events_complaint_seq", "complaint_id", "seq"),
        {"schema": SCHEMA_NAME},
    )

    id: Mapped[uuid.UUID] = mapped_column(
        Uuid(as_uuid=True), primary_key=True, default=uuid.uuid4
    )
    complaint_id: Mapped[uuid.UUID] = mapped_column(
        Uuid(as_uuid=True),
        ForeignKey(f"{SCHEMA_NAME}.complaints.id", ondelete="RESTRICT"),
        nullable=False,
    )
    seq: Mapped[int] = mapped_column(Integer, nullable=False)
    actor_id: Mapped[uuid.UUID] = mapped_column(Uuid(as_uuid=True), nullable=False)
    actor_name: Mapped[str] = mapped_column(String(120), nullable=False)
    action: Mapped[str] = mapped_column(String(32), nullable=False)
    from_stage: Mapped[str | None] = mapped_column(String(24), nullable=True)
    to_stage: Mapped[str] = mapped_column(String(24), nullable=False)
    reason: Mapped[str | None] = mapped_column(Text, nullable=True)
    report_id: Mapped[uuid.UUID | None] = mapped_column(
        Uuid(as_uuid=True),
        ForeignKey(f"{SCHEMA_NAME}.reports.id", ondelete="RESTRICT"),
        nullable=True,
    )
    ai_run_id: Mapped[uuid.UUID | None] = mapped_column(
        Uuid(as_uuid=True),
        ForeignKey(f"{SCHEMA_NAME}.ai_runs.id", ondelete="RESTRICT"),
        nullable=True,
    )
    request_id: Mapped[uuid.UUID] = mapped_column(Uuid(as_uuid=True), nullable=False)
    request_hash: Mapped[str] = mapped_column(String(64), nullable=False)
    details: Mapped[dict[str, Any]] = mapped_column(
        JSON().with_variant(JSONB(), "postgresql"),
        nullable=False,
        default=dict,
    )
    created_at: Mapped[datetime] = mapped_column(
        DateTime(timezone=True), server_default=func.now(), nullable=False
    )
