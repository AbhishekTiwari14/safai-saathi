"""Strict Pydantic v2 schemas for AI assistance inputs, model outputs, and HTTP API."""

from __future__ import annotations

from typing import Any, Literal

from pydantic import BaseModel, ConfigDict, Field


class StrictAIModel(BaseModel):
    model_config = ConfigDict(strict=True, extra="forbid")


class SourceQuote(StrictAIModel):
    source: Literal[
        "resident_original",
        "additional_info",
        "field_note",
        "report_summary",
        "prior_return",
    ]
    quote: str = Field(min_length=1, max_length=400)


class IntakeAssistOutput(StrictAIModel):
    locality: str | None = Field(default=None, max_length=160)
    landmark: str | None = Field(default=None, max_length=200)
    issue: str | None = Field(default=None, max_length=200)
    durationDays: int | None = Field(default=None, ge=0, le=365)
    missingFields: list[str] = Field(default_factory=list, max_length=8)
    possibleRelatedId: str | None = Field(default=None, max_length=64)
    uncertain: bool
    evidenceQuotes: list[SourceQuote] = Field(default_factory=list, max_length=8)


class FieldAssistOutput(StrictAIModel):
    summary: str = Field(min_length=2, max_length=500)
    completion: Literal["complete", "partial", "unknown"]
    workDone: str | None = Field(default=None, max_length=400)
    remainingWork: str | None = Field(default=None, max_length=500)
    suggestedNextAction: str | None = Field(default=None, max_length=400)
    missingOrUncertain: list[str] = Field(default_factory=list, max_length=8)
    fieldQuotes: list[str] = Field(default_factory=list, max_length=8)


class ReviewAssistOutput(StrictAIModel):
    hasConcern: bool
    route: Literal["concern", "insufficient_evidence", "no_concern"]
    reportedCompletion: Literal["complete", "partial", "unknown"]
    visualObservation: str | None = Field(default=None, max_length=500)
    photoVisibility: Literal["unavailable", "limited", "relevant"]
    remainingWork: str | None = Field(default=None, max_length=500)
    locationUncertainty: str | None = Field(default=None, max_length=400)
    contradictions: list[str] = Field(default_factory=list, max_length=8)
    evidenceLimitations: list[str] = Field(default_factory=list, max_length=8)
    quotes: list[SourceQuote] = Field(default_factory=list, max_length=8)
    citizenMessageDraft: str | None = Field(default=None, max_length=500)


class IntakeCandidateOut(BaseModel):
    id: str
    docket: str
    locality: str | None
    landmark: str | None
    snippet: str


class AssistRequest(BaseModel):
    model_config = ConfigDict(extra="forbid")

    task: Literal["intake", "field", "review"]
    expectedVersion: int = Field(ge=1)
    draftNote: str | None = Field(default=None, max_length=2000)
    additionalInfo: str | None = Field(default=None, max_length=1000)


class AssistResponse(BaseModel):
    aiRunId: str | None
    task: Literal["intake", "field", "review"]
    status: Literal["ok", "abstained", "error", "timeout", "quota", "disabled"]
    cached: bool
    model: str
    promptVersion: str
    caseVersion: int
    inputHash: str
    latencyMs: int | None
    inputTokens: int | None
    outputTokens: int | None
    attemptsMade: int = Field(default=1, ge=1, le=2)
    graphTrace: list[str]
    candidates: list[IntakeCandidateOut] = Field(default_factory=list)
    result: dict[str, Any] | None
    message: str
