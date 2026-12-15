"""Typed Pydantic v2 contracts for P2/P3 complaint list, detail, and actions."""

from __future__ import annotations

import uuid
from datetime import datetime
from typing import Annotated, Any, Literal

from pydantic import BaseModel, ConfigDict, Field

from app.domain.workflow import RejectReasonCode, Stage, UrgencyBucket


class StrictModel(BaseModel):
    model_config = ConfigDict(extra="forbid")


class CaseSummaryOut(BaseModel):
    id: str
    docket: str
    locality: str | None
    landmark: str | None
    issue: str
    source: str
    residentName: str
    stage: Stage
    urgency: UrgencyBucket
    remainingSeconds: int
    receivedAt: datetime
    dueAt: datetime
    version: int
    feedback: str
    reopenedCount: int
    possibleDuplicateDocket: str | None


class CaseDetailComplaintOut(CaseSummaryOut):
    originalText: str
    updatedAt: datetime


class CaseCountsOut(BaseModel):
    openTotal: int
    overdue: int
    dueSoon: int
    newCount: int
    waitingCount: int
    fieldCount: int
    reviewCount: int
    resolvedCount: int
    rejectedCount: int


class CaseListResponse(BaseModel):
    serverTime: datetime
    counts: CaseCountsOut
    items: list[CaseSummaryOut]


class ReportOut(BaseModel):
    id: str
    attempt: int
    originalNote: str
    confirmedSummary: str
    completion: str
    remainingWork: str | None
    evidenceId: str | None
    submittedBy: str
    submittedAt: datetime


class EventOut(BaseModel):
    id: str
    seq: int
    actorId: str
    actorName: str
    action: str
    fromStage: str | None
    toStage: str
    reason: str | None
    reportId: str | None
    aiRunId: str | None
    details: dict[str, Any]
    createdAt: datetime


class CaseDetailResponse(BaseModel):
    complaint: CaseDetailComplaintOut
    reports: list[ReportOut]
    events: list[EventOut]
    allowedActions: list[str]


class VerifyPayload(StrictModel):
    locality: str = Field(min_length=2, max_length=160)
    landmark: str = Field(min_length=2, max_length=200)
    issue: str = Field(min_length=2, max_length=200)


class RequestInfoPayload(StrictModel):
    reason: str = Field(min_length=4, max_length=500)


class AddInfoPayload(StrictModel):
    additionalInfo: str = Field(min_length=4, max_length=1000)
    locality: str | None = Field(default=None, max_length=160)
    landmark: str | None = Field(default=None, max_length=200)


class SubmitReportPayload(StrictModel):
    originalNote: str = Field(min_length=4, max_length=2000)
    confirmedSummary: str = Field(min_length=4, max_length=2000)
    completion: Literal["complete", "partial", "unknown"]
    remainingWork: str | None = Field(default=None, max_length=1000)
    evidenceId: uuid.UUID


class ReturnPayload(StrictModel):
    reason: str = Field(min_length=4, max_length=500)
    nextAction: str = Field(min_length=4, max_length=500)


class ApprovePayload(StrictModel):
    confirmedComplete: bool
    resolutionMessage: str = Field(min_length=4, max_length=1000)


class RejectPayload(StrictModel):
    reasonCode: RejectReasonCode
    explanation: str = Field(min_length=5, max_length=1000)


class ReopenPayload(StrictModel):
    reason: str = Field(min_length=4, max_length=500)
    disputedFeedback: str = Field(min_length=4, max_length=1000)


class _ActionBase(StrictModel):
    requestId: uuid.UUID
    expectedVersion: int = Field(ge=1)
    aiRunId: uuid.UUID | None = None
    overrideReason: str | None = Field(default=None, max_length=500)


class VerifyCommand(_ActionBase):
    action: Literal["VERIFY"]
    payload: VerifyPayload


class RequestInfoCommand(_ActionBase):
    action: Literal["REQUEST_INFO"]
    payload: RequestInfoPayload


class AddInfoCommand(_ActionBase):
    action: Literal["ADD_INFO"]
    payload: AddInfoPayload


class SubmitReportCommand(_ActionBase):
    action: Literal["SUBMIT_REPORT"]
    payload: SubmitReportPayload


class ReturnCommand(_ActionBase):
    action: Literal["RETURN"]
    payload: ReturnPayload


class ApproveCommand(_ActionBase):
    action: Literal["APPROVE"]
    payload: ApprovePayload


class RejectCommand(_ActionBase):
    action: Literal["REJECT"]
    payload: RejectPayload


class ReopenCommand(_ActionBase):
    action: Literal["REOPEN"]
    payload: ReopenPayload


ActionCommand = Annotated[
    VerifyCommand
    | RequestInfoCommand
    | AddInfoCommand
    | SubmitReportCommand
    | ReturnCommand
    | ApproveCommand
    | RejectCommand
    | ReopenCommand,
    Field(discriminator="action"),
]


class ActionResponse(BaseModel):
    complaint: CaseDetailComplaintOut
    event: EventOut
    replayed: bool


class EvidenceOut(BaseModel):
    id: str
    complaintId: str
    kind: str
    mediaType: str
    byteCount: int
    sha256: str
    createdAt: datetime


class DemoCaseRequest(StrictModel):
    scenario: Literal["temple_lane", "overdue", "missing_location"] = "temple_lane"
