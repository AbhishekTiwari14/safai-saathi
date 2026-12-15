"""Pure deterministic workflow state machine and SLA priority policy."""

from __future__ import annotations

import uuid
from dataclasses import dataclass
from datetime import datetime, timedelta
from typing import Any, Literal

Stage = Literal["NEW", "WAITING", "FIELD", "REVIEW", "RESOLVED", "REJECTED"]
Action = Literal[
    "VERIFY",
    "REQUEST_INFO",
    "ADD_INFO",
    "SUBMIT_REPORT",
    "RETURN",
    "APPROVE",
    "REJECT",
    "REOPEN",
]
UrgencyBucket = Literal["OVERDUE", "DUE_SOON", "NORMAL", "CLOSED"]
RejectReasonCode = Literal[
    "OUT_OF_SCOPE", "UNVERIFIABLE_LOCATION", "DUPLICATE_CONFIRMED", "OTHER"
]

OPEN_STAGES: tuple[Stage, ...] = ("NEW", "WAITING", "FIELD", "REVIEW")
SLA_DURATION = timedelta(hours=24)
DUE_SOON_WINDOW = timedelta(hours=2)

TRANSITIONS: dict[tuple[str, str], Stage] = {
    ("NEW", "VERIFY"): "FIELD",
    ("NEW", "REQUEST_INFO"): "WAITING",
    ("WAITING", "ADD_INFO"): "NEW",
    ("FIELD", "SUBMIT_REPORT"): "REVIEW",
    ("REVIEW", "RETURN"): "FIELD",
    ("REVIEW", "APPROVE"): "RESOLVED",
    ("NEW", "REJECT"): "REJECTED",
    ("REVIEW", "REJECT"): "REJECTED",
    ("RESOLVED", "REOPEN"): "FIELD",
}

INSPECTOR_ONLY_ACTIONS: frozenset[str] = frozenset(
    {"VERIFY", "REQUEST_INFO", "ADD_INFO", "RETURN", "APPROVE", "REJECT", "REOPEN"}
)
FIELD_ALLOWED_ACTIONS: frozenset[str] = frozenset({"SUBMIT_REPORT"})
REJECT_REASON_CODES: frozenset[str] = frozenset(
    {"OUT_OF_SCOPE", "UNVERIFIABLE_LOCATION", "DUPLICATE_CONFIRMED", "OTHER"}
)


class DomainRuleError(Exception):
    """Raised when a workflow command violates role, transition, or guard policy."""

    def __init__(self, status_code: int, code: str) -> None:
        super().__init__(code)
        self.status_code = status_code
        self.code = code


@dataclass(frozen=True)
class ReportSnapshot:
    id: uuid.UUID
    attempt: int
    completion: str
    evidence_id: uuid.UUID | None


@dataclass(frozen=True)
class TransitionOutcome:
    from_stage: str
    to_stage: Stage
    reason: str | None
    updates: dict[str, Any]
    event_details: dict[str, Any]
    create_report: dict[str, Any] | None = None


def compute_due_at(received_at: datetime) -> datetime:
    """Apply the 24-hour Lucknow missed-pickup service target."""
    return received_at + SLA_DURATION


def compute_urgency(
    stage: str, due_at: datetime, now: datetime
) -> tuple[UrgencyBucket, int]:
    """Compute urgency bucket and signed remaining seconds relative to now."""
    remaining = int((due_at - now).total_seconds())
    if stage not in OPEN_STAGES:
        return "CLOSED", remaining
    if remaining <= 0:
        return "OVERDUE", remaining
    if remaining <= int(DUE_SOON_WINDOW.total_seconds()):
        return "DUE_SOON", remaining
    return "NORMAL", remaining


def priority_sort_key(
    stage: str, due_at: datetime, docket: str, now: datetime
) -> tuple[int, int, datetime, str]:
    """Sort open cases OVERDUE -> DUE_SOON -> NORMAL, then due_at asc, docket asc."""
    bucket, _ = compute_urgency(stage, due_at, now)
    is_closed = 0 if stage in OPEN_STAGES else 1
    bucket_rank = {"OVERDUE": 0, "DUE_SOON": 1, "NORMAL": 2, "CLOSED": 3}[bucket]
    return (is_closed, bucket_rank, due_at, docket)


def allowed_actions_for(stage: str, role: str) -> list[str]:
    actions: list[str] = []
    for (from_stage, action), _ in TRANSITIONS.items():
        if from_stage != stage:
            continue
        if role == "inspector":
            actions.append(action)
        elif role == "field" and action in FIELD_ALLOWED_ACTIONS:
            actions.append(action)
    return actions


def _require_non_empty(value: Any, *, field: str, min_len: int = 2) -> str:
    if not isinstance(value, str):
        raise DomainRuleError(422, f"invalid_{field}")
    cleaned = " ".join(value.split())
    if len(cleaned) < min_len:
        raise DomainRuleError(422, f"invalid_{field}")
    return cleaned


def evaluate_transition(
    *,
    stage: str,
    role: str,
    action: str,
    payload: dict[str, Any],
    reopened_count: int,
    latest_report: ReportSnapshot | None = None,
    has_valid_evidence: bool = False,
) -> TransitionOutcome:
    """Validate role, stage transition, and action-specific preconditions."""
    if role == "field" and action not in FIELD_ALLOWED_ACTIONS:
        raise DomainRuleError(403, "forbidden_role")
    if role not in {"inspector", "field"}:
        raise DomainRuleError(403, "forbidden_role")
    if action in INSPECTOR_ONLY_ACTIONS and role != "inspector":
        raise DomainRuleError(403, "forbidden_role")

    to_stage = TRANSITIONS.get((stage, action))
    if to_stage is None:
        raise DomainRuleError(409, "invalid_transition")

    if action == "VERIFY":
        locality = _require_non_empty(payload.get("locality"), field="locality")
        landmark = _require_non_empty(payload.get("landmark"), field="landmark")
        issue = _require_non_empty(payload.get("issue"), field="issue")
        return TransitionOutcome(
            from_stage=stage,
            to_stage=to_stage,
            reason=None,
            updates={"locality": locality, "landmark": landmark, "issue": issue},
            event_details={"locality": locality, "landmark": landmark, "issue": issue},
        )

    if action == "REQUEST_INFO":
        reason = _require_non_empty(payload.get("reason"), field="reason", min_len=4)
        return TransitionOutcome(
            from_stage=stage,
            to_stage=to_stage,
            reason=reason,
            updates={},
            event_details={"requestedDetail": reason},
        )

    if action == "ADD_INFO":
        additional_info = _require_non_empty(
            payload.get("additionalInfo"), field="additional_info", min_len=4
        )
        updates: dict[str, Any] = {}
        details: dict[str, Any] = {"additionalInfo": additional_info}
        if payload.get("locality"):
            loc = _require_non_empty(payload["locality"], field="locality")
            updates["locality"] = loc
            details["locality"] = loc
        if payload.get("landmark"):
            lm = _require_non_empty(payload["landmark"], field="landmark")
            updates["landmark"] = lm
            details["landmark"] = lm
        return TransitionOutcome(
            from_stage=stage,
            to_stage=to_stage,
            reason=additional_info,
            updates=updates,
            event_details=details,
        )

    if action == "SUBMIT_REPORT":
        original_note = _require_non_empty(
            payload.get("originalNote"), field="original_note", min_len=4
        )
        confirmed_summary = _require_non_empty(
            payload.get("confirmedSummary"), field="confirmed_summary", min_len=4
        )
        completion = payload.get("completion")
        if completion not in {"complete", "partial", "unknown"}:
            raise DomainRuleError(422, "invalid_completion")
        if not has_valid_evidence or not payload.get("evidenceId"):
            raise DomainRuleError(422, "evidence_required")
        remaining_raw = payload.get("remainingWork")
        remaining_work = (
            " ".join(remaining_raw.split())
            if isinstance(remaining_raw, str) and remaining_raw.strip()
            else None
        )
        if completion != "complete" and not remaining_work:
            raise DomainRuleError(422, "remaining_work_required")
        if completion == "complete" and remaining_work is not None:
            raise DomainRuleError(422, "complete_cannot_have_remaining_work")
        return TransitionOutcome(
            from_stage=stage,
            to_stage=to_stage,
            reason=confirmed_summary,
            updates={},
            event_details={"completion": completion},
            create_report={
                "original_note": original_note,
                "confirmed_summary": confirmed_summary,
                "completion": completion,
                "remaining_work": remaining_work,
                "evidence_id": uuid.UUID(str(payload["evidenceId"])),
            },
        )

    if action == "RETURN":
        reason = _require_non_empty(payload.get("reason"), field="reason", min_len=4)
        next_action = _require_non_empty(
            payload.get("nextAction"), field="next_action", min_len=4
        )
        return TransitionOutcome(
            from_stage=stage,
            to_stage=to_stage,
            reason=reason,
            updates={},
            event_details={"nextAction": next_action},
        )

    if action == "APPROVE":
        if latest_report is None or latest_report.evidence_id is None:
            raise DomainRuleError(422, "report_and_evidence_required")
        if latest_report.completion != "complete":
            raise DomainRuleError(422, "incomplete_report_cannot_approve")
        if payload.get("confirmedComplete") is not True:
            raise DomainRuleError(422, "completion_attestation_required")
        resolution_message = _require_non_empty(
            payload.get("resolutionMessage"), field="resolution_message", min_len=4
        )
        return TransitionOutcome(
            from_stage=stage,
            to_stage=to_stage,
            reason=resolution_message,
            updates={"feedback": "PENDING"},
            event_details={
                "approvedAttempt": latest_report.attempt,
                "resolutionMessage": resolution_message,
            },
        )

    if action == "REJECT":
        reason_code = payload.get("reasonCode")
        if reason_code not in REJECT_REASON_CODES:
            raise DomainRuleError(422, "invalid_reason_code")
        explanation = _require_non_empty(
            payload.get("explanation"), field="explanation", min_len=5
        )
        return TransitionOutcome(
            from_stage=stage,
            to_stage=to_stage,
            reason=explanation,
            updates={},
            event_details={"reasonCode": reason_code, "explanation": explanation},
        )

    if action == "REOPEN":
        reason = _require_non_empty(payload.get("reason"), field="reason", min_len=4)
        disputed_feedback = _require_non_empty(
            payload.get("disputedFeedback"), field="disputed_feedback", min_len=4
        )
        return TransitionOutcome(
            from_stage=stage,
            to_stage=to_stage,
            reason=reason,
            updates={
                "feedback": "DISPUTED",
                "reopened_count": reopened_count + 1,
            },
            event_details={"disputedFeedback": disputed_feedback},
        )

    raise DomainRuleError(409, "invalid_transition")
