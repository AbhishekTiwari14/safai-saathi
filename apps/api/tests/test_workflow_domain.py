"""Unit tests for pure workflow transition policy, SLA boundaries, and sorting."""

from __future__ import annotations

import uuid
from datetime import UTC, datetime, timedelta

import pytest

from app.domain.workflow import (
    DomainRuleError,
    ReportSnapshot,
    compute_due_at,
    compute_urgency,
    evaluate_transition,
    priority_sort_key,
)


def test_sla_boundaries_exact_0h_and_2h():
    received = datetime(2026, 12, 14, 10, 0, tzinfo=UTC)
    due = compute_due_at(received)
    assert due == received + timedelta(hours=24)

    # Exact 0 hours remaining -> OVERDUE
    assert compute_urgency("NEW", due, due) == ("OVERDUE", 0)
    assert compute_urgency("FIELD", due, due + timedelta(seconds=1)) == ("OVERDUE", -1)

    # Exact 2 hours remaining -> DUE_SOON
    at_2h = due - timedelta(hours=2)
    assert compute_urgency("NEW", due, at_2h) == ("DUE_SOON", 7200)
    assert compute_urgency("NEW", due, at_2h - timedelta(seconds=1)) == ("NORMAL", 7201)

    # Closed cases never show overdue
    assert compute_urgency("RESOLVED", due, due + timedelta(hours=5)) == (
        "CLOSED",
        -18000,
    )


def test_priority_sort_order_is_deterministic():
    now = datetime(2026, 12, 15, 10, 0, tzinfo=UTC)
    items = [
        ("RESOLVED", now - timedelta(hours=5), "SS-099"),
        ("NEW", now + timedelta(hours=6), "SS-107"),
        ("NEW", now + timedelta(minutes=35), "SS-104"),
        ("NEW", now + timedelta(minutes=35), "SS-103"),
        ("FIELD", now - timedelta(hours=1), "SS-102"),
        ("NEW", now - timedelta(hours=4), "SS-101"),
    ]
    ordered = sorted(items, key=lambda x: priority_sort_key(x[0], x[1], x[2], now))
    assert [x[2] for x in ordered] == [
        "SS-101",
        "SS-102",
        "SS-103",
        "SS-104",
        "SS-107",
        "SS-099",
    ]


def test_valid_transitions_and_role_guards():
    ev_id = uuid.uuid4()
    rep_id = uuid.uuid4()

    v = evaluate_transition(
        stage="NEW",
        role="inspector",
        action="VERIFY",
        payload={
            "locality": "राजाजीपुरम",
            "landmark": "शिव मंदिर के पीछे",
            "issue": "कूड़ा नहीं उठा",
        },
        reopened_count=0,
    )
    assert v.to_stage == "FIELD"

    req = evaluate_transition(
        stage="NEW",
        role="inspector",
        action="REQUEST_INFO",
        payload={"reason": "गली संख्या स्पष्ट नहीं है।"},
        reopened_count=0,
    )
    assert req.to_stage == "WAITING"

    add = evaluate_transition(
        stage="WAITING",
        role="inspector",
        action="ADD_INFO",
        payload={"additionalInfo": "मंदिर के पीछे गली 3 बताई गई।", "landmark": "गली 3"},
        reopened_count=0,
    )
    assert add.to_stage == "NEW"

    sub = evaluate_transition(
        stage="FIELD",
        role="field",
        action="SUBMIT_REPORT",
        payload={
            "originalNote": "मेन रोड साफ़, गली बाकी है।",
            "confirmedSummary": "गली 3 में कार्य बाकी है।",
            "completion": "partial",
            "remainingWork": "गली 3 से कूड़ा उठाना बाकी है।",
            "evidenceId": ev_id,
        },
        reopened_count=0,
        has_valid_evidence=True,
    )
    assert sub.to_stage == "REVIEW"
    assert sub.create_report is not None

    ret = evaluate_transition(
        stage="REVIEW",
        role="inspector",
        action="RETURN",
        payload={
            "reason": "गली 3 अभी भी साफ़ नहीं हुई।",
            "nextAction": "छोटी गाड़ी भेजकर गली साफ़ कराएँ।",
        },
        reopened_count=0,
    )
    assert ret.to_stage == "FIELD"

    app = evaluate_transition(
        stage="REVIEW",
        role="inspector",
        action="APPROVE",
        payload={
            "confirmedComplete": True,
            "resolutionMessage": "गली से पूरा कूड़ा उठवा दिया गया है।",
        },
        reopened_count=0,
        latest_report=ReportSnapshot(
            id=rep_id, attempt=2, completion="complete", evidence_id=ev_id
        ),
    )
    assert app.to_stage == "RESOLVED"

    reopen = evaluate_transition(
        stage="RESOLVED",
        role="inspector",
        action="REOPEN",
        payload={
            "reason": "नागरिक ने गली में कचरा शेष बताया।",
            "disputedFeedback": "गली के अंत में कचरा बाकी है।",
        },
        reopened_count=0,
    )
    assert reopen.to_stage == "FIELD"
    assert reopen.updates["reopened_count"] == 1
    assert reopen.updates["feedback"] == "DISPUTED"

    rej = evaluate_transition(
        stage="NEW",
        role="inspector",
        action="REJECT",
        payload={
            "reasonCode": "OUT_OF_SCOPE",
            "explanation": "नगर निगम सीमा से बाहर का क्षेत्र।",
        },
        reopened_count=0,
    )
    assert rej.to_stage == "REJECTED"


@pytest.mark.parametrize(
    ("stage", "role", "action", "payload", "expected_status"),
    [
        (
            "NEW",
            "field",
            "VERIFY",
            {"locality": "क", "landmark": "ख", "issue": "ग"},
            403,
        ),
        (
            "REVIEW",
            "field",
            "APPROVE",
            {"confirmedComplete": True, "resolutionMessage": "ok"},
            403,
        ),
        (
            "NEW",
            "inspector",
            "APPROVE",
            {"confirmedComplete": True, "resolutionMessage": "ok"},
            409,
        ),
        (
            "WAITING",
            "inspector",
            "VERIFY",
            {"locality": "कख", "landmark": "गघ", "issue": "चछ"},
            409,
        ),
        (
            "REJECTED",
            "inspector",
            "REOPEN",
            {"reason": "फिर खोलें", "disputedFeedback": "विवाद"},
            409,
        ),
        ("NEW", "inspector", "REQUEST_INFO", {"reason": "क"}, 422),
        (
            "NEW",
            "inspector",
            "REJECT",
            {"reasonCode": "INVALID", "explanation": "सही कारण"},
            422,
        ),
        (
            "NEW",
            "inspector",
            "REJECT",
            {"reasonCode": "OTHER", "explanation": "कम"},
            422,
        ),
    ],
)
def test_forbidden_transitions_roles_and_reasons(
    stage, role, action, payload, expected_status
):
    with pytest.raises(DomainRuleError) as exc_info:
        evaluate_transition(
            stage=stage,
            role=role,
            action=action,
            payload=payload,
            reopened_count=0,
        )
    assert exc_info.value.status_code == expected_status


def test_approve_requires_complete_report_evidence_and_attestation():
    ev_id = uuid.uuid4()
    rep_id = uuid.uuid4()

    with pytest.raises(DomainRuleError) as no_rep:
        evaluate_transition(
            stage="REVIEW",
            role="inspector",
            action="APPROVE",
            payload={"confirmedComplete": True, "resolutionMessage": "सफ़ाई हो गई।"},
            reopened_count=0,
            latest_report=None,
        )
    assert no_rep.value.code == "report_and_evidence_required"

    with pytest.raises(DomainRuleError) as partial_rep:
        evaluate_transition(
            stage="REVIEW",
            role="inspector",
            action="APPROVE",
            payload={"confirmedComplete": True, "resolutionMessage": "सफ़ाई हो गई।"},
            reopened_count=0,
            latest_report=ReportSnapshot(
                id=rep_id, attempt=1, completion="partial", evidence_id=ev_id
            ),
        )
    assert partial_rep.value.code == "incomplete_report_cannot_approve"

    with pytest.raises(DomainRuleError) as no_attest:
        evaluate_transition(
            stage="REVIEW",
            role="inspector",
            action="APPROVE",
            payload={"confirmedComplete": False, "resolutionMessage": "सफ़ाई हो गई।"},
            reopened_count=0,
            latest_report=ReportSnapshot(
                id=rep_id, attempt=1, completion="complete", evidence_id=ev_id
            ),
        )
    assert no_attest.value.code == "completion_attestation_required"
