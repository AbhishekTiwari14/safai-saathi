"""Workspace-scoped, cached, rate-limited AI assistance service across all 3 workflow stages."""

from __future__ import annotations

import asyncio
import hashlib
import json
import re
import uuid
from datetime import UTC, datetime, timedelta
from typing import Any

from fastapi import HTTPException, status
from sqlalchemy import func, select
from sqlalchemy.orm import Session

from app.ai.client import (
    AIMalformedOutputError,
    AIProviderError,
    AIQuotaError,
    AITimeoutError,
    GeminiAdapter,
)
from app.ai.grounding import validate_field_output, validate_intake_output
from app.ai.prompts import (
    FIELD_SYSTEM_PROMPT,
    INTAKE_SYSTEM_PROMPT,
    PROMPT_VERSIONS,
    build_field_prompt,
    build_intake_prompt,
)
from app.ai.review_graph import ReviewGraphState, build_review_graph
from app.ai.samples import is_approved_sample_evidence
from app.ai.schemas import (
    AssistRequest,
    AssistResponse,
    FieldAssistOutput,
    IntakeAssistOutput,
    IntakeCandidateOut,
)
from app.auth import ActorContext
from app.config import Settings
from app.models import AIRun, Complaint, Event, Evidence, Report
from app.services.evidence import fetch_case_evidence_bytes
from app.storage import EvidenceStorage

_SINGLE_FLIGHT_LOCKS: dict[str, asyncio.Lock] = {}

_REQUIRED_STAGE: dict[str, str] = {
    "intake": "NEW",
    "field": "FIELD",
    "review": "REVIEW",
}


def _utc_now(now: datetime | None = None) -> datetime:
    if now is None:
        return datetime.now(UTC)
    if now.tzinfo is None:
        return now.replace(tzinfo=UTC)
    return now.astimezone(UTC)


def _get_flight_lock(key: str) -> asyncio.Lock:
    if len(_SINGLE_FLIGHT_LOCKS) > 512:
        # Evict unlocked entries to prevent unbounded growth in long-lived test/server processes.
        stale = [k for k, lock in _SINGLE_FLIGHT_LOCKS.items() if not lock.locked()]
        for k in stale[:256]:
            _SINGLE_FLIGHT_LOCKS.pop(k, None)
    lock = _SINGLE_FLIGHT_LOCKS.get(key)
    if lock is None:
        lock = asyncio.Lock()
        _SINGLE_FLIGHT_LOCKS[key] = lock
    return lock


def _tokenize_hindi_keywords(*parts: str | None) -> set[str]:
    tokens: set[str] = set()
    for part in parts:
        if not part:
            continue
        for tok in re.split(r"[\s,।.|/\-()]+", part):
            cleaned = tok.strip()
            if len(cleaned) >= 3:
                tokens.add(cleaned)
    return tokens


def _find_duplicate_candidates(
    db: Session,
    *,
    workspace_id: uuid.UUID,
    complaint: Complaint,
    limit: int = 4,
) -> list[IntakeCandidateOut]:
    """Deterministically rank same-workspace candidate complaints by locality/keyword overlap."""
    rows = (
        db.execute(
            select(Complaint)
            .where(
                Complaint.workspace_id == workspace_id,
                Complaint.id != complaint.id,
            )
            .order_by(Complaint.received_at.desc())
            .limit(40)
        )
        .scalars()
        .all()
    )

    target_tokens = _tokenize_hindi_keywords(
        complaint.locality, complaint.landmark, complaint.issue, complaint.original_text
    )
    loc_lower = (complaint.locality or "").strip().lower()

    scored: list[tuple[int, Complaint]] = []
    for row in rows:
        score = 0
        if loc_lower and row.locality and loc_lower == row.locality.strip().lower():
            score += 5
        cand_tokens = _tokenize_hindi_keywords(
            row.locality, row.landmark, row.issue, row.original_text
        )
        overlap = len(target_tokens & cand_tokens)
        score += min(overlap, 6)
        if row.docket == complaint.possible_duplicate_docket:
            score += 10
        if score > 0:
            scored.append((score, row))

    scored.sort(key=lambda item: (-item[0], item[1].docket))
    return [
        IntakeCandidateOut(
            id=str(row.id),
            docket=row.docket,
            locality=row.locality,
            landmark=row.landmark,
            snippet=row.original_text[:160],
        )
        for _, row in scored[:limit]
    ]


def compute_input_hash(payload: dict[str, Any]) -> str:
    canonical = json.dumps(payload, sort_keys=True, ensure_ascii=False)
    return hashlib.sha256(canonical.encode("utf-8")).hexdigest()


def normalize_draft_note(raw: str | None) -> str | None:
    if not raw or not raw.strip():
        return None
    return " ".join(raw.split())


def compute_field_input_hash(
    *,
    workspace_id: uuid.UUID,
    complaint_id: uuid.UUID,
    case_version: int,
    prompt_version: str,
    model: str,
    draft_note: str | None,
    prior_return_reason: str | None,
    prior_return_next_action: str | None,
    locality: str | None,
    landmark: str | None,
) -> str:
    return compute_input_hash(
        {
            "workspace_id": str(workspace_id),
            "complaint_id": str(complaint_id),
            "version": case_version,
            "task": "field",
            "prompt_version": prompt_version,
            "model": model,
            "draft_note": normalize_draft_note(draft_note),
            "prior_return_reason": prior_return_reason,
            "prior_return_next_action": prior_return_next_action,
            "locality": locality,
            "landmark": landmark,
        }
    )


def _enforce_rate_limits(
    db: Session,
    *,
    workspace_id: uuid.UUID,
    settings: Settings,
    current: datetime,
) -> None:
    minute_ago = current - timedelta(seconds=60)
    day_ago = current - timedelta(hours=24)

    rpm_count = db.execute(
        select(func.count(AIRun.id)).where(
            AIRun.workspace_id == workspace_id,
            AIRun.created_at >= minute_ago,
        )
    ).scalar_one()
    if int(rpm_count) >= settings.ai_rpm_limit:
        raise HTTPException(
            status_code=status.HTTP_429_TOO_MANY_REQUESTS,
            detail="ai_rate_limited",
        )

    daily_count = db.execute(
        select(func.count(AIRun.id)).where(
            AIRun.workspace_id == workspace_id,
            AIRun.created_at >= day_ago,
        )
    ).scalar_one()
    if int(daily_count) >= settings.ai_daily_limit:
        raise HTTPException(
            status_code=status.HTTP_429_TOO_MANY_REQUESTS,
            detail="ai_daily_limit_reached",
        )


def _lookup_cached_run(
    db: Session,
    *,
    workspace_id: uuid.UUID,
    complaint_id: uuid.UUID,
    case_version: int,
    task: str,
    input_hash: str,
    prompt_version: str,
    model: str,
) -> AIRun | None:
    return db.execute(
        select(AIRun)
        .where(
            AIRun.workspace_id == workspace_id,
            AIRun.complaint_id == complaint_id,
            AIRun.case_version == case_version,
            AIRun.task == task,
            AIRun.input_hash == input_hash,
            AIRun.prompt_version == prompt_version,
            AIRun.model == model,
            AIRun.status == "ok",
            AIRun.validated_json.is_not(None),
        )
        .order_by(AIRun.created_at.desc())
        .limit(1)
    ).scalar_one_or_none()


def _persist_ai_run(
    db: Session,
    *,
    workspace_id: uuid.UUID,
    complaint_id: uuid.UUID,
    actor_id: uuid.UUID,
    case_version: int,
    task: str,
    input_hash: str,
    prompt_version: str,
    model: str,
    run_status: str,
    validated_json: dict[str, Any] | None,
    latency_ms: int | None,
    input_tokens: int | None,
    output_tokens: int | None,
    current: datetime,
) -> AIRun:
    row = AIRun(
        workspace_id=workspace_id,
        complaint_id=complaint_id,
        actor_id=actor_id,
        case_version=case_version,
        task=task,
        input_hash=input_hash,
        prompt_version=prompt_version,
        model=model,
        status=run_status,
        validated_json=validated_json,
        latency_ms=latency_ms,
        input_tokens=input_tokens,
        output_tokens=output_tokens,
        created_at=current,
    )
    db.add(row)
    db.commit()
    db.refresh(row)
    return row


async def run_case_assist(
    db: Session,
    actor: ActorContext,
    case_id: uuid.UUID,
    req: AssistRequest,
    *,
    settings: Settings,
    adapter: GeminiAdapter | None,
    storage_client: EvidenceStorage | None = None,
    now: datetime | None = None,
) -> AssistResponse:
    """Validate stage & ownership, serve cache or run bounded Gemini assist, and persist provenance."""
    if req.task in {"intake", "review"} and actor.role != "inspector":
        raise HTTPException(
            status_code=status.HTTP_403_FORBIDDEN, detail="forbidden_role"
        )
    if req.task == "field" and actor.role not in {"inspector", "field"}:
        raise HTTPException(
            status_code=status.HTTP_403_FORBIDDEN, detail="forbidden_role"
        )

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

    if complaint.version != req.expectedVersion:
        raise HTTPException(
            status_code=status.HTTP_409_CONFLICT, detail="stale_version"
        )

    if complaint.stage != _REQUIRED_STAGE[req.task]:
        raise HTTPException(
            status_code=status.HTTP_409_CONFLICT, detail="invalid_stage_for_assist"
        )

    prompt_version = PROMPT_VERSIONS[req.task]
    model = settings.gemini_model

    if (
        not settings.ai_enabled
        or not settings.gemini_free_project_confirmed
        or adapter is None
    ):
        db.rollback()
        return AssistResponse(
            aiRunId=None,
            task=req.task,
            status="disabled",
            cached=False,
            model=model,
            promptVersion=prompt_version,
            caseVersion=complaint.version,
            inputHash="",
            latencyMs=None,
            inputTokens=None,
            outputTokens=None,
            graphTrace=[],
            candidates=[],
            result=None,
            message="AI सहायता अभी बंद है। आप बिना AI के सीधे जांच और निर्णय जारी रख सकते हैं।",
        )

    # Extract stage-specific read-only snapshot BEFORE releasing transaction or calling Gemini.
    draft_note = normalize_draft_note(req.draftNote)
    if req.task == "field" and (not draft_note or len(draft_note) < 4):
        raise HTTPException(
            status_code=status.HTTP_422_UNPROCESSABLE_CONTENT,
            detail="field_note_required",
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
    add_info_parts = [
        str(e.details.get("additionalInfo"))
        for e in events
        if e.action == "ADD_INFO"
        and isinstance(e.details, dict)
        and e.details.get("additionalInfo")
    ]
    if req.additionalInfo and req.additionalInfo.strip():
        add_info_parts.append(" ".join(req.additionalInfo.split()))
    combined_additional_info = " | ".join(add_info_parts) if add_info_parts else None

    return_events = [e for e in events if e.action == "RETURN"]
    latest_return = return_events[-1] if return_events else None
    prior_return_reason = latest_return.reason if latest_return else None
    prior_return_next_action = (
        str(latest_return.details.get("nextAction"))
        if latest_return
        and isinstance(latest_return.details, dict)
        and latest_return.details.get("nextAction")
        else None
    )

    candidates: list[IntakeCandidateOut] = []
    latest_report: Report | None = None
    evidence_row: Evidence | None = None
    image_bytes: bytes | None = None
    image_mime_type: str | None = None
    image_label: str | None = None

    if req.task == "intake":
        candidates = _find_duplicate_candidates(
            db, workspace_id=actor.workspace_id, complaint=complaint
        )
        hash_payload = {
            "workspace_id": str(actor.workspace_id),
            "complaint_id": str(complaint.id),
            "version": complaint.version,
            "task": req.task,
            "prompt_version": prompt_version,
            "model": model,
            "original_text": complaint.original_text,
            "additional_info": combined_additional_info,
            "candidates": [c.docket for c in candidates],
        }
    elif req.task == "field":
        hash_payload = None
    else:
        latest_report = db.execute(
            select(Report)
            .where(Report.complaint_id == complaint.id)
            .order_by(Report.attempt.desc())
            .limit(1)
        ).scalar_one_or_none()
        if latest_report is not None and latest_report.evidence_id is not None:
            evidence_row = db.execute(
                select(Evidence).where(
                    Evidence.id == latest_report.evidence_id,
                    Evidence.complaint_id == complaint.id,
                )
            ).scalar_one_or_none()
            if (
                evidence_row is not None
                and storage_client is not None
                and is_approved_sample_evidence(
                    evidence_row.sha256, evidence_row.private_path
                )
            ):
                try:
                    image_bytes, image_mime_type = fetch_case_evidence_bytes(
                        db,
                        storage_client,
                        actor,
                        complaint.id,
                        evidence_row.id,
                    )
                    image_label = (
                        "मंजूरी प्राप्त प्रदर्शन साक्ष्य फ़ोटो (Demonstration Evidence)"
                    )
                except Exception:
                    # Preserve text-only review fallback if storage retrieval fails.
                    image_bytes = None
                    image_mime_type = None
                    image_label = None

        hash_payload = {
            "workspace_id": str(actor.workspace_id),
            "complaint_id": str(complaint.id),
            "version": complaint.version,
            "task": req.task,
            "prompt_version": prompt_version,
            "model": model,
            "report_id": str(latest_report.id) if latest_report else None,
            "report_attempt": latest_report.attempt if latest_report else None,
            "report_completion": latest_report.completion if latest_report else None,
            "evidence_sha256": evidence_row.sha256 if evidence_row else None,
            "has_image_bytes": image_bytes is not None,
            "prior_return_reason": prior_return_reason,
        }

    # Preserve primitive values needed after ending the read transaction before external I/O.
    complaint_id_val = complaint.id
    complaint_docket = complaint.docket
    complaint_version = complaint.version
    complaint_original_text = complaint.original_text
    complaint_locality = complaint.locality
    complaint_landmark = complaint.landmark

    report_exists = latest_report is not None
    report_note = latest_report.original_note if latest_report else None
    report_summary = latest_report.confirmed_summary if latest_report else None
    report_completion = latest_report.completion if latest_report else "unknown"
    report_remaining = latest_report.remaining_work if latest_report else None
    has_evidence_record = evidence_row is not None

    input_hash = (
        compute_field_input_hash(
            workspace_id=actor.workspace_id,
            complaint_id=complaint_id_val,
            case_version=complaint_version,
            prompt_version=prompt_version,
            model=model,
            draft_note=draft_note,
            prior_return_reason=prior_return_reason,
            prior_return_next_action=prior_return_next_action,
            locality=complaint_locality,
            landmark=complaint_landmark,
        )
        if req.task == "field"
        else compute_input_hash(hash_payload)  # type: ignore[arg-type]
    )

    # Check persistent cache first (fast path outside single-flight lock).
    cached_run = _lookup_cached_run(
        db,
        workspace_id=actor.workspace_id,
        complaint_id=complaint_id_val,
        case_version=complaint_version,
        task=req.task,
        input_hash=input_hash,
        prompt_version=prompt_version,
        model=model,
    )
    if cached_run is not None:
        db.rollback()
        return AssistResponse(
            aiRunId=str(cached_run.id),
            task=req.task,
            status="ok",
            cached=True,
            model=cached_run.model,
            promptVersion=cached_run.prompt_version,
            caseVersion=cached_run.case_version,
            inputHash=cached_run.input_hash,
            latencyMs=cached_run.latency_ms,
            inputTokens=cached_run.input_tokens,
            outputTokens=cached_run.output_tokens,
            graphTrace=(
                ["cache_hit"]
                if req.task != "review"
                else ["load_snapshot", "cache_hit"]
            ),
            candidates=candidates,
            result=cached_run.validated_json,
            message="पिछला सत्यापित AI विश्लेषण पुनः उपयोग किया गया है।",
        )

    flight_key = f"{actor.workspace_id}:{complaint_id_val}:{req.task}:{input_hash}"
    flight_lock = _get_flight_lock(flight_key)

    async with flight_lock:
        # Re-check cache once lock acquired so concurrent duplicate clicks share one result.
        cached_run = _lookup_cached_run(
            db,
            workspace_id=actor.workspace_id,
            complaint_id=complaint_id_val,
            case_version=complaint_version,
            task=req.task,
            input_hash=input_hash,
            prompt_version=prompt_version,
            model=model,
        )
        if cached_run is not None:
            db.rollback()
            return AssistResponse(
                aiRunId=str(cached_run.id),
                task=req.task,
                status="ok",
                cached=True,
                model=cached_run.model,
                promptVersion=cached_run.prompt_version,
                caseVersion=cached_run.case_version,
                inputHash=cached_run.input_hash,
                latencyMs=cached_run.latency_ms,
                inputTokens=cached_run.input_tokens,
                outputTokens=cached_run.output_tokens,
                graphTrace=(
                    ["cache_hit"]
                    if req.task != "review"
                    else ["load_snapshot", "cache_hit"]
                ),
                candidates=candidates,
                result=cached_run.validated_json,
                message="पिछला सत्यापित AI विश्लेषण पुनः उपयोग किया गया है।",
            )

        _enforce_rate_limits(
            db,
            workspace_id=actor.workspace_id,
            settings=settings,
            current=current,
        )
        # End DB transaction so no pooled connection is held open during Gemini inference.
        db.rollback()

        if req.task == "review":
            graph = build_review_graph(adapter)
            initial_state: ReviewGraphState = {
                "docket": complaint_docket,
                "resident_original": complaint_original_text,
                "additional_info": combined_additional_info,
                "verified_locality": complaint_locality,
                "verified_landmark": complaint_landmark,
                "has_report": report_exists,
                "field_note": report_note,
                "report_summary": report_summary,
                "reported_completion": report_completion,  # type: ignore[typeddict-item]
                "reported_remaining_work": report_remaining,
                "prior_return_reason": prior_return_reason,
                "has_evidence_record": has_evidence_record,
                "image_bytes": image_bytes,
                "image_mime_type": image_mime_type,
                "image_label": image_label,
                "model": model,
                "timeout_seconds": settings.ai_timeout_seconds,
                "trace": [],
            }
            final_state = await graph.ainvoke(initial_state)
            run_status = final_state.get("status", "error")
            validated_json = final_state.get("validated_output")
            latency_ms = final_state.get("latency_ms")
            in_tokens = final_state.get("input_tokens")
            out_tokens = final_state.get("output_tokens")
            graph_trace = list(final_state.get("trace", []))
            attempt_outcomes = list(final_state.get("attempt_outcomes", []))
            message = str(final_state.get("message") or "")
        else:
            (
                run_status,
                validated_json,
                latency_ms,
                in_tokens,
                out_tokens,
                graph_trace,
                attempt_outcomes,
                message,
            ) = await _run_single_stage_assist(
                task=req.task,
                docket=complaint_docket,
                resident_original=complaint_original_text,
                additional_info=combined_additional_info,
                verified_locality=complaint_locality,
                verified_landmark=complaint_landmark,
                prior_return_reason=prior_return_reason,
                prior_return_next_action=prior_return_next_action,
                draft_note=draft_note,
                candidates=candidates,
                model=model,
                timeout_seconds=settings.ai_timeout_seconds,
                adapter=adapter,
            )

        # Record any prior failed retry attempts first so persistent rate limits count every provider call.
        for idx, prior_status in enumerate(attempt_outcomes[:-1], start=1):
            retry_hash = compute_input_hash(
                {"base_hash": input_hash, "retry_attempt": idx}
            )
            _persist_ai_run(
                db,
                workspace_id=actor.workspace_id,
                complaint_id=complaint_id_val,
                actor_id=actor.user_id,
                case_version=complaint_version,
                task=req.task,
                input_hash=retry_hash,
                prompt_version=prompt_version,
                model=model,
                run_status=prior_status
                if prior_status in {"error", "timeout", "quota"}
                else "error",
                validated_json=None,
                latency_ms=None,
                input_tokens=None,
                output_tokens=None,
                current=current,
            )

        ai_run = _persist_ai_run(
            db,
            workspace_id=actor.workspace_id,
            complaint_id=complaint_id_val,
            actor_id=actor.user_id,
            case_version=complaint_version,
            task=req.task,
            input_hash=input_hash,
            prompt_version=prompt_version,
            model=model,
            run_status=run_status,
            validated_json=validated_json,
            latency_ms=latency_ms,
            input_tokens=in_tokens,
            output_tokens=out_tokens,
            current=current,
        )
        return AssistResponse(
            aiRunId=str(ai_run.id),
            task=req.task,
            status=run_status,  # type: ignore[arg-type]
            cached=False,
            model=ai_run.model,
            promptVersion=ai_run.prompt_version,
            caseVersion=ai_run.case_version,
            inputHash=ai_run.input_hash,
            latencyMs=ai_run.latency_ms,
            inputTokens=ai_run.input_tokens,
            outputTokens=ai_run.output_tokens,
            attemptsMade=max(1, len(attempt_outcomes)),
            graphTrace=graph_trace,
            candidates=candidates,
            result=validated_json,
            message=message,
        )


async def _run_single_stage_assist(
    *,
    task: str,
    docket: str,
    resident_original: str,
    additional_info: str | None,
    verified_locality: str | None,
    verified_landmark: str | None,
    prior_return_reason: str | None,
    prior_return_next_action: str | None,
    draft_note: str | None,
    candidates: list[IntakeCandidateOut],
    model: str,
    timeout_seconds: float,
    adapter: GeminiAdapter,
) -> tuple[
    str,
    dict[str, Any] | None,
    int | None,
    int | None,
    int | None,
    list[str],
    list[str],
    str,
]:
    candidate_prompt_rows = [
        {
            "id": c.docket,
            "locality": c.locality,
            "landmark": c.landmark,
            "snippet": c.snippet,
        }
        for c in candidates
    ]

    try:
        if task == "intake":
            res = await adapter.generate_structured(
                model=model,
                system_instruction=INTAKE_SYSTEM_PROMPT,
                user_prompt=build_intake_prompt(
                    docket=docket,
                    resident_original=resident_original,
                    additional_info=additional_info,
                    candidates=candidate_prompt_rows,
                ),
                schema_cls=IntakeAssistOutput,
                timeout_seconds=timeout_seconds,
            )
            parsed_intake = IntakeAssistOutput.model_validate(res.parsed)
            grounding = validate_intake_output(
                parsed_intake,
                resident_original=resident_original,
                additional_info=additional_info,
                candidate_ids={c.docket for c in candidates}
                | {c.id for c in candidates},
            )
            outcomes = list(getattr(res, "attempt_outcomes", ("ok",)))
            if not grounding.valid:
                return (
                    "abstained",
                    {
                        "locality": None,
                        "landmark": None,
                        "issue": None,
                        "durationDays": None,
                        "missingFields": [
                            "AI उद्धरण मूल शिकायत से पूरी तरह सत्यापित नहीं हुए—कृपया विवरण स्वयं भरें।"
                        ],
                        "possibleRelatedId": None,
                        "uncertain": True,
                        "evidenceQuotes": [],
                    },
                    res.latency_ms,
                    res.input_tokens,
                    res.output_tokens,
                    ["intake_extract", "grounding_abstained"],
                    outcomes,
                    "AI के कुछ दावे मूल शिकायत में नहीं मिले, इसलिए अवांछित अनुमान हटा दिए गए हैं। कृपया विवरण स्वयं जांचकर भरें।",
                )
            return (
                "ok",
                grounding.data,
                res.latency_ms,
                res.input_tokens,
                res.output_tokens,
                ["intake_extract", "grounding_verified"],
                outcomes,
                "AI ने मूल शिकायत से तथ्य और उद्धरण निकाले हैं। स्वीकार करने से पहले स्थान और विवरण की जांच करें।",
            )

        # Stage 2: Field report assist
        res = await adapter.generate_structured(
            model=model,
            system_instruction=FIELD_SYSTEM_PROMPT,
            user_prompt=build_field_prompt(
                docket=docket,
                resident_original=resident_original,
                verified_locality=verified_locality,
                verified_landmark=verified_landmark,
                prior_return_reason=prior_return_reason,
                prior_return_next_action=prior_return_next_action,
                field_note=draft_note or "",
            ),
            schema_cls=FieldAssistOutput,
            timeout_seconds=timeout_seconds,
        )
        parsed_field = FieldAssistOutput.model_validate(res.parsed)
        grounding = validate_field_output(
            parsed_field,
            field_note=draft_note or "",
        )
        outcomes = list(getattr(res, "attempt_outcomes", ("ok",)))
        if not grounding.valid:
            return (
                "abstained",
                None,
                res.latency_ms,
                res.input_tokens,
                res.output_tokens,
                ["field_draft", "grounding_abstained"],
                outcomes,
                "AI ड्राफ्ट में फील्ड नोट से सटीक उद्धरण सत्यापित नहीं हो पाए। कृपया अपना अधिकारी-सत्यापित सारांश स्वयं लिखें।",
            )
        return (
            "ok",
            grounding.data,
            res.latency_ms,
            res.input_tokens,
            res.output_tokens,
            ["field_draft", "grounding_verified"],
            outcomes,
            "AI ने आपके फील्ड नोट के आधार पर ड्राफ्ट तैयार किया है। सबमिट करने से पहले स्थिति और बाकी काम जांचें।",
        )

    except AIQuotaError as exc:
        return (
            "quota",
            None,
            None,
            None,
            None,
            [f"{task}_provider_quota"],
            list(getattr(exc, "attempt_outcomes", ("quota",))),
            "AI सीमा (कोटा) अभी पूर्ण हो गई है। आप बिना AI के सीधे फॉर्म भरकर आगे बढ़ सकते हैं।",
        )
    except AITimeoutError as exc:
        return (
            "timeout",
            None,
            None,
            None,
            None,
            [f"{task}_provider_timeout"],
            list(getattr(exc, "attempt_outcomes", ("timeout",))),
            "AI से उत्तर मिलने में समय सीमा पार हो गई। कृपया पुनः प्रयास करें या सीधे मैनुअल फॉर्म भरें।",
        )
    except AIMalformedOutputError as exc:
        return (
            "error",
            None,
            None,
            None,
            None,
            [f"{task}_malformed_output"],
            list(getattr(exc, "attempt_outcomes", ("error",))),
            "AI से मान्य संरचना में उत्तर नहीं मिला। कृपया मैनुअल प्रविष्टि के साथ कार्य जारी रखें।",
        )
    except AIProviderError as exc:
        return (
            "error",
            None,
            None,
            None,
            None,
            [f"{task}_provider_error"],
            list(getattr(exc, "attempt_outcomes", ("error",))),
            "AI सेवा अभी उपलब्ध नहीं है। आप बिना AI के सीधे कार्य जारी रख सकते हैं।",
        )
