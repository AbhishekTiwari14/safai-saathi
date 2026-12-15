"""Transactional complaint queries and write service."""

from __future__ import annotations

import hashlib
import json
import uuid
from datetime import UTC, datetime, timedelta

from fastapi import HTTPException, status
from sqlalchemy import func, select
from sqlalchemy.orm import Session

from app.auth import ActorContext
from app.domain.workflow import (
    OPEN_STAGES,
    DomainRuleError,
    ReportSnapshot,
    allowed_actions_for,
    compute_due_at,
    compute_urgency,
    evaluate_transition,
    priority_sort_key,
)
from app.models import Complaint, Event, Evidence, Report
from app.schemas import (
    ActionCommand,
    ActionResponse,
    CaseCountsOut,
    CaseDetailComplaintOut,
    CaseDetailResponse,
    CaseListResponse,
    CaseSummaryOut,
    EventOut,
    ReportOut,
)


def _utc_now(now: datetime | None = None) -> datetime:
    if now is None:
        return datetime.now(UTC)
    if now.tzinfo is None:
        return now.replace(tzinfo=UTC)
    return now.astimezone(UTC)


def _as_utc(dt: datetime) -> datetime:
    if dt.tzinfo is None:
        return dt.replace(tzinfo=UTC)
    return dt.astimezone(UTC)


def _to_summary(complaint: Complaint, now: datetime) -> CaseSummaryOut:
    due_at = _as_utc(complaint.due_at)
    received_at = _as_utc(complaint.received_at)
    urgency, remaining_seconds = compute_urgency(complaint.stage, due_at, now)
    return CaseSummaryOut(
        id=str(complaint.id),
        docket=complaint.docket,
        locality=complaint.locality,
        landmark=complaint.landmark,
        issue=complaint.issue,
        source=complaint.source,
        residentName=complaint.resident_name,
        stage=complaint.stage,  # type: ignore[arg-type]
        urgency=urgency,
        remainingSeconds=remaining_seconds,
        receivedAt=received_at,
        dueAt=due_at,
        version=complaint.version,
        feedback=complaint.feedback,
        reopenedCount=complaint.reopened_count,
        possibleDuplicateDocket=complaint.possible_duplicate_docket,
    )


def _to_detail_complaint(complaint: Complaint, now: datetime) -> CaseDetailComplaintOut:
    summary = _to_summary(complaint, now)
    return CaseDetailComplaintOut(
        **summary.model_dump(),
        originalText=complaint.original_text,
        updatedAt=_as_utc(complaint.updated_at),
    )


def _to_report_out(report: Report) -> ReportOut:
    return ReportOut(
        id=str(report.id),
        attempt=report.attempt,
        originalNote=report.original_note,
        confirmedSummary=report.confirmed_summary,
        completion=report.completion,
        remainingWork=report.remaining_work,
        evidenceId=str(report.evidence_id) if report.evidence_id else None,
        submittedBy=str(report.submitted_by),
        submittedAt=_as_utc(report.submitted_at),
    )


def _to_event_out(event: Event) -> EventOut:
    return EventOut(
        id=str(event.id),
        seq=event.seq,
        actorId=str(event.actor_id),
        actorName=event.actor_name,
        action=event.action,
        fromStage=event.from_stage,
        toStage=event.to_stage,
        reason=event.reason,
        reportId=str(event.report_id) if event.report_id else None,
        aiRunId=str(event.ai_run_id) if event.ai_run_id else None,
        details=dict(event.details or {}),
        createdAt=_as_utc(event.created_at),
    )


def _compute_request_hash(command: ActionCommand) -> str:
    canonical = json.dumps(
        {
            "action": command.action,
            "payload": command.payload.model_dump(mode="json"),
            "aiRunId": str(command.aiRunId) if command.aiRunId else None,
        },
        sort_keys=True,
        ensure_ascii=False,
    )
    return hashlib.sha256(canonical.encode("utf-8")).hexdigest()


def list_cases(
    db: Session,
    actor: ActorContext,
    *,
    q: str | None = None,
    stage: str | None = None,
    urgency: str | None = None,
    now: datetime | None = None,
) -> CaseListResponse:
    current = _utc_now(now)
    rows = (
        db.execute(
            select(Complaint).where(Complaint.workspace_id == actor.workspace_id)
        )
        .scalars()
        .all()
    )

    counts = {
        "openTotal": 0,
        "overdue": 0,
        "dueSoon": 0,
        "newCount": 0,
        "waitingCount": 0,
        "fieldCount": 0,
        "reviewCount": 0,
        "resolvedCount": 0,
        "rejectedCount": 0,
    }
    stage_count_keys = {
        "NEW": "newCount",
        "WAITING": "waitingCount",
        "FIELD": "fieldCount",
        "REVIEW": "reviewCount",
        "RESOLVED": "resolvedCount",
        "REJECTED": "rejectedCount",
    }

    summaries_with_sort: list[tuple[tuple, CaseSummaryOut]] = []
    search_term = (q or "").strip().lower()
    stage_filter = (stage or "OPEN").strip().upper()
    urgency_filter = (urgency or "").strip().upper()

    for row in rows:
        due_at = _as_utc(row.due_at)
        bucket, _ = compute_urgency(row.stage, due_at, current)
        counts[stage_count_keys[row.stage]] += 1
        if row.stage in OPEN_STAGES:
            counts["openTotal"] += 1
            if bucket == "OVERDUE":
                counts["overdue"] += 1
            elif bucket == "DUE_SOON":
                counts["dueSoon"] += 1

        if stage_filter == "OPEN" and row.stage not in OPEN_STAGES:
            continue
        if stage_filter not in {"", "ALL", "OPEN"} and row.stage != stage_filter:
            continue
        if urgency_filter and bucket != urgency_filter:
            continue
        if search_term:
            haystack = " ".join(
                part
                for part in (
                    row.docket,
                    row.locality or "",
                    row.landmark or "",
                    row.issue,
                )
            ).lower()
            if search_term not in haystack:
                continue

        summaries_with_sort.append(
            (
                priority_sort_key(row.stage, due_at, row.docket, current),
                _to_summary(row, current),
            )
        )

    summaries_with_sort.sort(key=lambda item: item[0])
    return CaseListResponse(
        serverTime=current,
        counts=CaseCountsOut(**counts),
        items=[item[1] for item in summaries_with_sort],
    )


def get_case_detail(
    db: Session,
    actor: ActorContext,
    case_id: uuid.UUID,
    *,
    now: datetime | None = None,
) -> CaseDetailResponse:
    current = _utc_now(now)
    complaint = db.execute(
        select(Complaint).where(
            Complaint.id == case_id,
            Complaint.workspace_id == actor.workspace_id,
        )
    ).scalar_one_or_none()
    if complaint is None:
        raise HTTPException(
            status_code=status.HTTP_404_NOT_FOUND, detail="case_not_found"
        )

    reports = (
        db.execute(
            select(Report)
            .where(Report.complaint_id == complaint.id)
            .order_by(Report.attempt.asc())
        )
        .scalars()
        .all()
    )
    events = (
        db.execute(
            select(Event)
            .where(Event.complaint_id == complaint.id)
            .order_by(Event.seq.asc())
        )
        .scalars()
        .all()
    )

    return CaseDetailResponse(
        complaint=_to_detail_complaint(complaint, current),
        reports=[_to_report_out(r) for r in reports],
        events=[_to_event_out(e) for e in events],
        allowedActions=allowed_actions_for(complaint.stage, actor.role),
    )


def apply_case_action(
    db: Session,
    actor: ActorContext,
    case_id: uuid.UUID,
    command: ActionCommand,
    *,
    now: datetime | None = None,
) -> ActionResponse:
    current = _utc_now(now)
    request_hash = _compute_request_hash(command)

    try:
        complaint = db.execute(
            select(Complaint)
            .where(
                Complaint.id == case_id,
                Complaint.workspace_id == actor.workspace_id,
            )
            .with_for_update()
        ).scalar_one_or_none()

        if complaint is None:
            raise HTTPException(
                status_code=status.HTTP_404_NOT_FOUND, detail="case_not_found"
            )

        existing_event = db.execute(
            select(Event).where(
                Event.complaint_id == complaint.id,
                Event.request_id == command.requestId,
            )
        ).scalar_one_or_none()
        if existing_event is not None:
            if (
                existing_event.actor_id == actor.user_id
                and existing_event.request_hash == request_hash
            ):
                db.rollback()
                return ActionResponse(
                    complaint=_to_detail_complaint(complaint, current),
                    event=_to_event_out(existing_event),
                    replayed=True,
                )
            raise HTTPException(
                status_code=status.HTTP_409_CONFLICT, detail="conflicting_request_id"
            )

        if complaint.version != command.expectedVersion:
            raise HTTPException(
                status_code=status.HTTP_409_CONFLICT, detail="stale_version"
            )

        latest_report_row = db.execute(
            select(Report)
            .where(Report.complaint_id == complaint.id)
            .order_by(Report.attempt.desc())
            .limit(1)
        ).scalar_one_or_none()
        latest_snapshot = (
            ReportSnapshot(
                id=latest_report_row.id,
                attempt=latest_report_row.attempt,
                completion=latest_report_row.completion,
                evidence_id=latest_report_row.evidence_id,
            )
            if latest_report_row is not None
            else None
        )

        has_valid_evidence = False
        if command.action == "SUBMIT_REPORT":
            ev_id = command.payload.evidenceId
            evidence_row = db.execute(
                select(Evidence).where(
                    Evidence.id == ev_id,
                    Evidence.complaint_id == complaint.id,
                )
            ).scalar_one_or_none()
            already_used = (
                db.execute(
                    select(Report.id).where(Report.evidence_id == ev_id)
                ).scalar_one_or_none()
                is not None
            )
            has_valid_evidence = evidence_row is not None and not already_used

        try:
            outcome = evaluate_transition(
                stage=complaint.stage,
                role=actor.role,
                action=command.action,
                payload=command.payload.model_dump(),
                reopened_count=complaint.reopened_count,
                latest_report=latest_snapshot,
                has_valid_evidence=has_valid_evidence,
            )
        except DomainRuleError as exc:
            raise HTTPException(status_code=exc.status_code, detail=exc.code) from exc

        created_report: Report | None = None
        if outcome.create_report is not None:
            next_attempt = (latest_report_row.attempt if latest_report_row else 0) + 1
            created_report = Report(
                complaint_id=complaint.id,
                attempt=next_attempt,
                original_note=outcome.create_report["original_note"],
                confirmed_summary=outcome.create_report["confirmed_summary"],
                completion=outcome.create_report["completion"],
                remaining_work=outcome.create_report["remaining_work"],
                evidence_id=outcome.create_report["evidence_id"],
                submitted_by=actor.user_id,
                submitted_at=current,
            )
            db.add(created_report)
            db.flush()

        for attr, val in outcome.updates.items():
            setattr(complaint, attr, val)
        complaint.stage = outcome.to_stage
        complaint.version += 1
        complaint.updated_at = current

        max_seq = db.execute(
            select(func.coalesce(func.max(Event.seq), 0)).where(
                Event.complaint_id == complaint.id
            )
        ).scalar_one()

        new_event = Event(
            complaint_id=complaint.id,
            seq=int(max_seq) + 1,
            actor_id=actor.user_id,
            actor_name=actor.display_name,
            action=command.action,
            from_stage=outcome.from_stage,
            to_stage=outcome.to_stage,
            reason=outcome.reason,
            report_id=created_report.id if created_report is not None else None,
            ai_run_id=command.aiRunId,
            request_id=command.requestId,
            request_hash=request_hash,
            details=outcome.event_details,
            created_at=current,
        )
        db.add(new_event)
        db.commit()
        db.refresh(complaint)
        db.refresh(new_event)

        return ActionResponse(
            complaint=_to_detail_complaint(complaint, current),
            event=_to_event_out(new_event),
            replayed=False,
        )
    except Exception:
        db.rollback()
        raise


MAX_DEMO_CLONES = 10


def create_demo_case(
    db: Session,
    actor: ActorContext,
    *,
    scenario: str = "temple_lane",
    now: datetime | None = None,
) -> CaseDetailComplaintOut:
    """Clone a fresh synthetic complaint in the inspector's workspace without mutating existing cases."""
    if actor.role != "inspector":
        raise HTTPException(
            status_code=status.HTTP_403_FORBIDDEN, detail="forbidden_role"
        )
    current = _utc_now(now)
    existing_dockets = (
        db.execute(
            select(Complaint.docket).where(Complaint.workspace_id == actor.workspace_id)
        )
        .scalars()
        .all()
    )
    clone_numbers: list[int] = []
    for d in existing_dockets:
        if d.startswith("SS-"):
            suffix = d[3:]
            if suffix.isdigit() and int(suffix) >= 201:
                clone_numbers.append(int(suffix))
    if len(clone_numbers) >= MAX_DEMO_CLONES:
        raise HTTPException(
            status_code=status.HTTP_409_CONFLICT, detail="demo_clone_limit_reached"
        )
    next_num = max(clone_numbers, default=200) + 1
    docket = f"SS-{next_num}"

    templates = {
        "temple_lane": {
            "resident_name": "श्रीमती सरला देवी (अभ्यास)",
            "source": "हेल्पलाइन",
            "locality": f"{actor.workspace_label} · विनीत खंड",
            "landmark": "हनुमान मंदिर के पीछे वाली गली",
            "issue": "मुख्य सड़क साफ़, मंदिर के पीछे गली छूटी",
            "original_text": "गाड़ी मेन रोड से रोज़ जाती है, पर मंदिर के पीछे वाली गली में तीन दिन से नहीं आई।",
            "age": timedelta(hours=23, minutes=25),
        },
        "overdue": {
            "resident_name": "अमित कुमार (अभ्यास)",
            "source": "व्हाट्सऐप",
            "locality": f"{actor.workspace_label} · विश्वास खंड",
            "landmark": "पानी की टंकी के पास गली 2",
            "issue": "24 घंटे से अधिक से कचरा संग्रहण लंबित",
            "original_text": "विश्वास खंड पानी की टंकी के पास गली 2 में दो दिन से कूड़ा गाड़ी नहीं आई।",
            "age": timedelta(hours=26, minutes=10),
        },
        "missing_location": {
            "resident_name": "अनाम नागरिक (अभ्यास)",
            "source": "व्हाट्सऐप",
            "locality": None,
            "landmark": None,
            "issue": "स्थान अधूरा — गली/मोहल्ला स्पष्ट नहीं",
            "original_text": "हमारे घर के सामने तीन दिन से कूड़ा गाड़ी नहीं रुकी, कृपया उठवाएँ।",
            "age": timedelta(hours=1, minutes=30),
        },
    }
    tpl = templates.get(scenario, templates["temple_lane"])
    received_at = current - tpl["age"]
    due_at = compute_due_at(received_at)

    complaint = Complaint(
        workspace_id=actor.workspace_id,
        docket=docket,
        original_text=tpl["original_text"],
        source=tpl["source"],
        resident_name=tpl["resident_name"],
        locality=tpl["locality"],
        landmark=tpl["landmark"],
        issue=tpl["issue"],
        received_at=received_at,
        due_at=due_at,
        stage="NEW",
        version=1,
        feedback="NONE",
        reopened_count=0,
        updated_at=current,
    )
    try:
        db.add(complaint)
        db.flush()
        db.add(
            Event(
                complaint_id=complaint.id,
                seq=1,
                actor_id=actor.user_id,
                actor_name=actor.display_name,
                action="CREATED",
                from_stage=None,
                to_stage="NEW",
                reason="नया अभ्यास केस जोड़ा गया",
                request_id=uuid.uuid4(),
                request_hash=hashlib.sha256(
                    f"demo:{docket}:{current.isoformat()}".encode("utf-8")
                ).hexdigest(),
                details={"scenario": scenario, "demoClone": True},
                created_at=current,
            )
        )
        db.commit()
        db.refresh(complaint)
        return _to_detail_complaint(complaint, current)
    except Exception:
        db.rollback()
        raise
