"""Compiled conditional LangGraph workflow for Stage 3 (REVIEW) grievance assistance."""

from __future__ import annotations

from typing import Any, Literal, TypedDict

from langgraph.graph import END, START, StateGraph

from app.ai.client import (
    AIMalformedOutputError,
    AIProviderError,
    AIQuotaError,
    AITimeoutError,
    GeminiAdapter,
)
from app.ai.grounding import validate_review_output
from app.ai.prompts import REVIEW_SYSTEM_PROMPT, build_review_prompt
from app.ai.schemas import ReviewAssistOutput

ReviewMode = Literal["missing_report", "text_only", "multimodal"]
ReviewRoute = Literal["concern", "insufficient_evidence", "no_concern"]
ErrorKind = Literal["none", "quota", "timeout", "malformed", "provider"]
ReviewStatus = Literal["ok", "abstained", "error", "timeout", "quota"]


class ReviewGraphState(TypedDict, total=False):
    docket: str
    resident_original: str
    additional_info: str | None
    verified_locality: str | None
    verified_landmark: str | None
    has_report: bool
    field_note: str | None
    report_summary: str | None
    reported_completion: Literal["complete", "partial", "unknown"]
    reported_remaining_work: str | None
    prior_return_reason: str | None
    has_evidence_record: bool
    image_bytes: bytes | None
    image_mime_type: str | None
    image_label: str | None
    model: str
    timeout_seconds: float

    mode: ReviewMode
    trace: list[str]
    attempt_outcomes: list[str]
    raw_output: dict[str, Any] | None
    validated_output: dict[str, Any] | None
    grounding_valid: bool
    grounding_reasons: list[str]
    error_kind: ErrorKind
    status: ReviewStatus
    latency_ms: int | None
    input_tokens: int | None
    output_tokens: int | None
    final_route: ReviewRoute
    message: str


def _append_trace(state: ReviewGraphState, node_name: str) -> list[str]:
    return [*state.get("trace", []), node_name]


def build_review_graph(adapter: GeminiAdapter):
    """Build and compile the read-only LangGraph review pipeline bound to an adapter."""

    def load_snapshot(state: ReviewGraphState) -> ReviewGraphState:
        trace = _append_trace(state, "load_snapshot")
        if not state.get("has_report"):
            return {"trace": trace, "mode": "missing_report", "error_kind": "none"}
        if state.get("image_bytes") is not None:
            return {"trace": trace, "mode": "multimodal", "error_kind": "none"}
        return {"trace": trace, "mode": "text_only", "error_kind": "none"}

    def route_after_snapshot(
        state: ReviewGraphState,
    ) -> Literal["handle_missing_report", "analyze_multimodal", "analyze_text_only"]:
        mode = state.get("mode", "missing_report")
        if mode == "missing_report":
            return "handle_missing_report"
        if mode == "multimodal":
            return "analyze_multimodal"
        return "analyze_text_only"

    def handle_missing_report(state: ReviewGraphState) -> ReviewGraphState:
        trace = _append_trace(state, "handle_missing_report")
        payload = ReviewAssistOutput(
            hasConcern=True,
            route="insufficient_evidence",
            reportedCompletion="unknown",
            visualObservation=None,
            photoVisibility="unavailable",
            remainingWork="समीक्षा से पहले फील्ड रिपोर्ट और प्रमाणिक फ़ोटो साक्ष्य आवश्यक है।",
            locationUncertainty="फील्ड रिपोर्ट उपलब्ध न होने से स्थान सत्यापन अधूरा है।",
            contradictions=[],
            evidenceLimitations=["नवीनतम फील्ड रिपोर्ट उपलब्ध नहीं है।"],
            quotes=[],
            citizenMessageDraft=None,
        ).model_dump()
        return {
            "trace": trace,
            "validated_output": payload,
            "grounding_valid": True,
            "grounding_reasons": [],
            "status": "abstained",
            "final_route": "insufficient_evidence",
            "latency_ms": None,
            "input_tokens": None,
            "output_tokens": None,
            "message": "फील्ड रिपोर्ट या साक्ष्य के बिना AI समीक्षा पूरा होने की पुष्टि नहीं कर सकती।",
        }

    async def _run_model(
        state: ReviewGraphState, *, with_image: bool
    ) -> ReviewGraphState:
        node_name = "analyze_multimodal" if with_image else "analyze_text_only"
        trace = _append_trace(state, node_name)
        prompt = build_review_prompt(
            docket=state["docket"],
            resident_original=state["resident_original"],
            additional_info=state.get("additional_info"),
            verified_locality=state.get("verified_locality"),
            verified_landmark=state.get("verified_landmark"),
            field_note=state.get("field_note") or "",
            report_summary=state.get("report_summary") or "",
            reported_completion=state.get("reported_completion", "unknown"),
            reported_remaining_work=state.get("reported_remaining_work"),
            prior_return_reason=state.get("prior_return_reason"),
            has_image=with_image,
            image_label=state.get("image_label") if with_image else None,
        )
        try:
            res = await adapter.generate_structured(
                model=state["model"],
                system_instruction=REVIEW_SYSTEM_PROMPT,
                user_prompt=prompt,
                schema_cls=ReviewAssistOutput,
                timeout_seconds=state["timeout_seconds"],
                image_bytes=state.get("image_bytes") if with_image else None,
                image_mime_type=state.get("image_mime_type") if with_image else None,
            )
            return {
                "trace": trace,
                "raw_output": res.parsed,
                "latency_ms": res.latency_ms,
                "input_tokens": res.input_tokens,
                "output_tokens": res.output_tokens,
                "attempt_outcomes": list(getattr(res, "attempt_outcomes", ("ok",))),
                "error_kind": "none",
            }
        except AIQuotaError as exc:
            return {
                "trace": trace,
                "raw_output": None,
                "attempt_outcomes": list(getattr(exc, "attempt_outcomes", ("quota",))),
                "error_kind": "quota",
            }
        except AITimeoutError as exc:
            return {
                "trace": trace,
                "raw_output": None,
                "attempt_outcomes": list(
                    getattr(exc, "attempt_outcomes", ("timeout",))
                ),
                "error_kind": "timeout",
            }
        except AIMalformedOutputError as exc:
            return {
                "trace": trace,
                "raw_output": None,
                "attempt_outcomes": list(getattr(exc, "attempt_outcomes", ("error",))),
                "error_kind": "malformed",
            }
        except AIProviderError as exc:
            return {
                "trace": trace,
                "raw_output": None,
                "attempt_outcomes": list(getattr(exc, "attempt_outcomes", ("error",))),
                "error_kind": "provider",
            }

    async def analyze_text_only(state: ReviewGraphState) -> ReviewGraphState:
        return await _run_model(state, with_image=False)

    async def analyze_multimodal(state: ReviewGraphState) -> ReviewGraphState:
        return await _run_model(state, with_image=True)

    def reconcile_and_validate(state: ReviewGraphState) -> ReviewGraphState:
        trace = _append_trace(state, "reconcile_and_validate")
        err = state.get("error_kind", "none")
        if err != "none" or state.get("raw_output") is None:
            return {
                "trace": trace,
                "validated_output": None,
                "grounding_valid": False,
                "grounding_reasons": [f"provider_{err}"],
                "final_route": "insufficient_evidence",
            }

        parsed = ReviewAssistOutput.model_validate(state["raw_output"])
        sources = {
            "resident_original": state.get("resident_original") or "",
            "additional_info": state.get("additional_info") or "",
            "field_note": state.get("field_note") or "",
            "report_summary": state.get("report_summary") or "",
            "prior_return": state.get("prior_return_reason") or "",
            "report_note": f"{state.get('field_note') or ''} {state.get('report_summary') or ''}",
        }
        grounding = validate_review_output(
            parsed,
            sources=sources,
            mode="multimodal" if state.get("mode") == "multimodal" else "text_only",
            report_completion=state.get("reported_completion", "unknown"),
            report_remaining_work=state.get("reported_remaining_work"),
        )
        data = dict(grounding.data)

        if not state.get("has_evidence_record"):
            data["hasConcern"] = True
            data["route"] = "insufficient_evidence"
            data["citizenMessageDraft"] = None
            limitation = "फ़ोटो साक्ष्य संलग्न नहीं है—अधूरे साक्ष्य के साथ निस्तारण स्वीकृत न करें।"
            if limitation not in data.get("evidenceLimitations", []):
                data["evidenceLimitations"] = [
                    *data.get("evidenceLimitations", []),
                    limitation,
                ]

        if not grounding.valid:
            # Reject unsupported LLM claims rather than surfacing ungrounded reasoning.
            incomplete = state.get(
                "reported_completion", "unknown"
            ) != "complete" or bool(
                (state.get("reported_remaining_work") or "").strip()
            )
            abstained = ReviewAssistOutput(
                hasConcern=True,
                route="concern" if incomplete else "insufficient_evidence",
                reportedCompletion=state.get("reported_completion", "unknown"),
                visualObservation=None,
                photoVisibility="unavailable",
                remainingWork=state.get("reported_remaining_work")
                or (
                    "फील्ड रिपोर्ट अधूरी होने से आगे कार्रवाई आवश्यक है।" if incomplete else None
                ),
                locationUncertainty="AI उद्धरण मूल स्रोत से पूरी तरह मेल नहीं खाए; कृपया मूल रिपोर्ट और फ़ोटो स्वयं जांचें।",
                contradictions=(
                    [
                        "फील्ड रिपोर्ट में काम अधूरा दर्ज है—बाकी काम पूरा होने से पहले निस्तारण स्वीकृत न करें।"
                    ]
                    if incomplete
                    else []
                ),
                evidenceLimitations=[
                    "AI उत्तर में स्रोत-आधारित उद्धरण अधूरे पाए गए, इसलिए असमर्थित दावे हटा दिए गए हैं।",
                ],
                quotes=[],
                citizenMessageDraft=None,
            ).model_dump()
            return {
                "trace": trace,
                "validated_output": abstained,
                "grounding_valid": False,
                "grounding_reasons": list(grounding.reasons),
                "status": "abstained",
                "final_route": abstained["route"],
            }

        route: ReviewRoute = data["route"]
        return {
            "trace": trace,
            "validated_output": data,
            "grounding_valid": True,
            "grounding_reasons": [],
            "status": "ok",
            "final_route": route,
        }

    def route_after_reconcile(
        state: ReviewGraphState,
    ) -> Literal[
        "finalize_error",
        "finalize_insufficient",
        "finalize_concern",
        "finalize_no_concern",
    ]:
        if state.get("error_kind", "none") != "none":
            return "finalize_error"
        route = state.get("final_route", "insufficient_evidence")
        if route == "concern":
            return "finalize_concern"
        if route == "no_concern" and state.get("status") == "ok":
            return "finalize_no_concern"
        return "finalize_insufficient"

    def finalize_concern(state: ReviewGraphState) -> ReviewGraphState:
        return {
            "trace": _append_trace(state, "finalize_concern"),
            "message": "AI समीक्षा ने अधूरा काम या संभावित विसंगति चिह्नित की है। कृपया वापस भेजने या सत्यापन पर निर्णय लें।",
        }

    def finalize_insufficient(state: ReviewGraphState) -> ReviewGraphState:
        msg = "AI समीक्षा में पर्याप्त साक्ष्य या स्रोत-आधारित उद्धरण नहीं मिले। कृपया मूल विवरण और फ़ोटो स्वयं जांचकर निर्णय लें।"
        return {
            "trace": _append_trace(state, "finalize_insufficient"),
            "message": state.get("message") or msg,
        }

    def finalize_no_concern(state: ReviewGraphState) -> ReviewGraphState:
        return {
            "trace": _append_trace(state, "finalize_no_concern"),
            "message": "स्रोत पाठ के आधार पर कोई स्पष्ट विरोधाभास नहीं मिला। फ़ोटो और स्थान की अंतिम पुष्टि अधिकारी स्वयं करें।",
        }

    def finalize_error(state: ReviewGraphState) -> ReviewGraphState:
        err = state.get("error_kind", "provider")
        status: ReviewStatus
        msg: str
        if err == "quota":
            status = "quota"
            msg = "AI सीमा (कोटा) अस्थायी रूप से पूर्ण हो गई है। आप बिना AI के सीधे समीक्षा और निर्णय जारी रख सकते हैं।"
        elif err == "timeout":
            status = "timeout"
            msg = "AI समीक्षा समय-सीमा से अधिक समय ले रही है। कृपया पुनः प्रयास करें या सीधे मैनुअल निर्णय लें।"
        else:
            status = "error"
            msg = "AI समीक्षा अभी उपलब्ध नहीं है। आप मूल रिपोर्ट और फ़ोटो देखकर मैनुअल निर्णय जारी रख सकते हैं।"
        return {
            "trace": _append_trace(state, "finalize_error"),
            "status": status,
            "message": msg,
        }

    builder = StateGraph(ReviewGraphState)
    builder.add_node("load_snapshot", load_snapshot)
    builder.add_node("handle_missing_report", handle_missing_report)
    builder.add_node("analyze_text_only", analyze_text_only)
    builder.add_node("analyze_multimodal", analyze_multimodal)
    builder.add_node("reconcile_and_validate", reconcile_and_validate)
    builder.add_node("finalize_concern", finalize_concern)
    builder.add_node("finalize_insufficient", finalize_insufficient)
    builder.add_node("finalize_no_concern", finalize_no_concern)
    builder.add_node("finalize_error", finalize_error)

    builder.add_edge(START, "load_snapshot")
    builder.add_conditional_edges("load_snapshot", route_after_snapshot)
    builder.add_edge("handle_missing_report", END)
    builder.add_edge("analyze_text_only", "reconcile_and_validate")
    builder.add_edge("analyze_multimodal", "reconcile_and_validate")
    builder.add_conditional_edges("reconcile_and_validate", route_after_reconcile)
    builder.add_edge("finalize_concern", END)
    builder.add_edge("finalize_insufficient", END)
    builder.add_edge("finalize_no_concern", END)
    builder.add_edge("finalize_error", END)

    return builder.compile()
