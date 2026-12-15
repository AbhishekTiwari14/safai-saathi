"""Deterministic evidence-grounding and incomplete-work validation rules."""

from __future__ import annotations

import re
from dataclasses import dataclass
from unicodedata import normalize

from app.ai.schemas import FieldAssistOutput, IntakeAssistOutput, ReviewAssistOutput

_QUALIFIER_PREFIXES = (
    "मंदिर के पीछे",
    "मंदिर के सामने",
    "मंदिर के पास",
    "स्कूल के पीछे",
    "स्कूल के सामने",
    "स्कूल के पास",
    "मस्जिद के पीछे",
    "मस्जिद के सामने",
    "टंकी के पीछे",
    "टंकी के सामने",
    "टंकी के पास",
    "गेट के पीछे",
    "गेट के सामने",
    "गेट के पास",
    "डाकघर के पीछे",
    "चौराहे के पास",
)

_INCOMPLETE_MARKERS = (
    "बाकी",
    "शेष",
    "अधूरा",
    "नहीं उठ",
    "नहीं आई",
    "नहीं आया",
    "नहीं जा",
    "कल भेज",
    "कल साफ",
    "कल साफ़",
    "कल उठ",
    "कल होग",
    "कल कर",
    "कल झाड़ू",
    "भेजेंगे",
    "भेजनी",
    "उठेगा",
    "उठेगी",
    "बचे हैं",
    "छूटा",
    "छूट ग",
    "बाद में",
    "अभी पड़ा",
    "पड़ा है",
)

_UNCERTAIN_DISPATCH_MARKERS = (
    "बता दिया",
    "बोल दिया",
    "कह दिया",
    "संदेश भेजा",
)


@dataclass(frozen=True)
class GroundingResult:
    valid: bool
    reasons: tuple[str, ...]
    data: dict


def normalize_text(text: str) -> str:
    return " ".join(normalize("NFC", text).split())


def contains_quote(quote: str, source: str) -> bool:
    q = normalize_text(quote)
    s = normalize_text(source)
    return bool(q) and q in s


def drops_preceding_qualifier(quote: str, source: str) -> bool:
    """Detect if a short location quote strips a preceding landmark+direction qualifier."""
    q = normalize_text(quote)
    s = normalize_text(source)
    if not q or q not in s:
        return False
    idx = s.find(q)
    prefix_window = s[max(0, idx - 40) : idx + len(q)]
    for qual in _QUALIFIER_PREFIXES:
        if qual in prefix_window and qual not in q:
            return True
    return False


def has_incomplete_work_marker(text: str) -> bool:
    norm = normalize_text(text)
    return any(m in norm for m in _INCOMPLETE_MARKERS)


def has_dispatch_only_marker(text: str) -> bool:
    norm = normalize_text(text)
    if any(m in norm for m in _UNCERTAIN_DISPATCH_MARKERS):
        # Dispatching a driver alone without pickup confirmation is uncertain.
        if "उठा लिया" not in norm and "साफ़" not in norm and "साफ" not in norm:
            return True
    return False


def validate_intake_output(
    output: IntakeAssistOutput,
    *,
    resident_original: str,
    additional_info: str | None,
    candidate_ids: set[str],
) -> GroundingResult:
    reasons: list[str] = []
    sources = {
        "resident_original": resident_original,
        "additional_info": additional_info or "",
    }

    if not output.evidenceQuotes and (
        output.locality or output.landmark or output.issue
    ):
        reasons.append("missing_evidence_quotes")

    for sq in output.evidenceQuotes:
        if sq.source not in {"resident_original", "additional_info"}:
            reasons.append("invalid_quote_source")
            continue
        src_text = sources[sq.source]
        if not contains_quote(sq.quote, src_text):
            reasons.append("ungrounded_quote")
        elif drops_preceding_qualifier(sq.quote, src_text):
            reasons.append("truncated_location_qualifier")

    if (
        output.possibleRelatedId is not None
        and output.possibleRelatedId not in candidate_ids
    ):
        reasons.append("hallucinated_candidate_id")

    combined_src = f"{resident_original} {additional_info or ''}"
    if output.landmark and not contains_quote(output.landmark, combined_src):
        # Allow minor normalization if at least one validated quote contains the key landmark token.
        if not any(
            token in normalize_text(sq.quote)
            for sq in output.evidenceQuotes
            for token in re.split(r"\s+", normalize_text(output.landmark))
            if len(token) >= 3
        ):
            reasons.append("ungrounded_landmark")

    if output.landmark and drops_preceding_qualifier(output.landmark, combined_src):
        reasons.append("truncated_landmark_qualifier")

    return GroundingResult(
        valid=len(reasons) == 0,
        reasons=tuple(dict.fromkeys(reasons)),
        data=output.model_dump(),
    )


def validate_field_output(
    output: FieldAssistOutput,
    *,
    field_note: str,
) -> GroundingResult:
    reasons: list[str] = []
    data = output.model_dump()

    if not output.fieldQuotes:
        reasons.append("missing_field_quotes")
    for q in output.fieldQuotes:
        if not contains_quote(q, field_note):
            reasons.append("field_quote_not_in_note")

    # Deterministic incomplete-work & planned-work enforcement.
    if has_incomplete_work_marker(field_note) and data["completion"] == "complete":
        data["completion"] = "partial"
        if not data.get("remainingWork"):
            data["remainingWork"] = normalize_text(field_note)
        data["missingOrUncertain"] = list(
            dict.fromkeys(
                [
                    *data.get("missingOrUncertain", []),
                    "फील्ड नोट में बाकी/भविष्य का काम दर्ज होने से स्थिति आंशिक रखी गई है।",
                ]
            )
        )
    elif has_dispatch_only_marker(field_note) and data["completion"] == "complete":
        data["completion"] = "unknown"
        if not data.get("remainingWork"):
            data["remainingWork"] = "केवल सूचना दी गई है; कूड़ा उठने की पुष्टि बाकी है।"

    if (
        data["completion"] != "complete"
        and not (data.get("remainingWork") or "").strip()
    ):
        reasons.append("missing_remaining_work_for_incomplete_status")

    return GroundingResult(
        valid=len(reasons) == 0,
        reasons=tuple(dict.fromkeys(reasons)),
        data=data,
    )


def validate_review_output(
    output: ReviewAssistOutput,
    *,
    sources: dict[str, str],
    mode: str,
    report_completion: str,
    report_remaining_work: str | None,
) -> GroundingResult:
    reasons: list[str] = []
    data = output.model_dump()

    if not output.quotes:
        reasons.append("missing_review_quotes")
    for sq in output.quotes:
        src = sources.get(sq.source, "")
        if not contains_quote(sq.quote, src):
            reasons.append("ungrounded_review_quote")
        elif drops_preceding_qualifier(sq.quote, src):
            reasons.append("truncated_location_qualifier")

    if mode != "multimodal":
        data["photoVisibility"] = "unavailable"
        data["visualObservation"] = None
        if "फ़ोटो उपलब्ध नहीं या विश्लेषण नहीं हुआ" not in data["evidenceLimitations"]:
            data["evidenceLimitations"] = [
                *data.get("evidenceLimitations", []),
                "फ़ोटो उपलब्ध नहीं या विश्लेषण से बाहर होने के कारण केवल पाठ की तुलना की गई है।",
            ]
    else:
        limitation_note = "फ़ोटो अकेले सटीक स्थान या पूरी गली की सफ़ाई साबित नहीं करती।"
        if limitation_note not in data.get("evidenceLimitations", []):
            data["evidenceLimitations"] = [
                *data.get("evidenceLimitations", []),
                limitation_note,
            ]

    # Deterministic guard: never allow closure draft when worker marked incomplete
    # or when text contains incomplete markers.
    report_note = sources.get("report_note", "")
    incomplete_detected = (
        report_completion != "complete"
        or bool((report_remaining_work or "").strip())
        or has_incomplete_work_marker(report_note)
    )
    if incomplete_detected:
        data["hasConcern"] = True
        data["route"] = "concern"
        data["citizenMessageDraft"] = None
        if report_completion != "complete":
            caution = "फील्ड रिपोर्ट में काम अधूरा दर्ज है—बाकी काम पूरा होने से पहले निस्तारण स्वीकृत न करें।"
            if caution not in data.get("contradictions", []):
                data["contradictions"] = [*data.get("contradictions", []), caution]
    elif data["route"] != "no_concern" or data["hasConcern"]:
        data["citizenMessageDraft"] = None

    return GroundingResult(
        valid=len(reasons) == 0,
        reasons=tuple(dict.fromkeys(reasons)),
        data=data,
    )
