"""API and transactional service tests for P2/P3 complaint list, detail, and actions."""

from __future__ import annotations

import json
import uuid
from datetime import UTC, datetime, timedelta
from unittest.mock import patch

import jwt
from cryptography.hazmat.primitives.asymmetric import ec
from fastapi.testclient import TestClient
from sqlalchemy import create_engine, event
from sqlalchemy.orm import Session, sessionmaker
from sqlalchemy.pool import StaticPool

from app.auth import JWKSProvider
from app.config import Settings
from app.domain.workflow import compute_due_at
from app.main import create_app
from app.models import Base, Complaint, Event, Evidence, Membership, Report, Workspace


def _make_key_and_jwk(kid: str = "kid-test"):
    priv = ec.generate_private_key(ec.SECP256R1())
    jwk_dict = json.loads(jwt.algorithms.ECAlgorithm.to_jwk(priv.public_key()))
    jwk_dict["kid"] = kid
    jwk_dict["use"] = "sig"
    jwk_dict["alg"] = "ES256"
    return priv, jwk_dict


def _token(priv, *, sub: uuid.UUID, kid: str = "kid-test") -> str:
    now = datetime.now(UTC)
    return jwt.encode(
        {
            "sub": str(sub),
            "iss": "https://demo-project.supabase.co/auth/v1",
            "aud": "authenticated",
            "exp": int((now + timedelta(minutes=15)).timestamp()),
            "iat": int(now.timestamp()),
        },
        priv,
        algorithm="ES256",
        headers={"kid": kid},
    )


def _setup_test_app():
    # Strip PostgreSQL schema name for SQLite relational unit tests while keeping real FKs & constraints.
    engine = create_engine(
        "sqlite://",
        connect_args={"check_same_thread": False},
        poolclass=StaticPool,
        execution_options={"schema_translate_map": {"safai_saathi": None}},
    )

    @event.listens_for(engine, "connect")
    def _enable_fk(dbapi_conn, _conn_record):
        cur = dbapi_conn.cursor()
        cur.execute("PRAGMA foreign_keys=ON")
        cur.close()

    Base.metadata.create_all(engine)
    factory = sessionmaker(bind=engine, autoflush=False, expire_on_commit=False)

    priv, jwk = _make_key_and_jwk()
    jwks = JWKSProvider(
        "https://demo-project.supabase.co/auth/v1/.well-known/jwks.json",
        fetcher=lambda _: {"keys": [jwk]},
    )
    settings = Settings(
        web_origin="http://localhost:3000",
        supabase_url="https://demo-project.supabase.co",
        supabase_jwt_audience="authenticated",
        database_url="",
    )

    ws_a_id = uuid.uuid4()
    ws_b_id = uuid.uuid4()
    insp_a_id = uuid.uuid4()
    field_a_id = uuid.uuid4()
    insp_b_id = uuid.uuid4()

    now = datetime.now(UTC)
    case_new_id = uuid.uuid4()
    case_wait_id = uuid.uuid4()
    case_other_ws_id = uuid.uuid4()
    case_reopen_id = uuid.uuid4()

    with Session(engine) as s:
        s.add_all(
            [
                Workspace(id=ws_a_id, label="गोमती नगर · वार्ड 14"),
                Workspace(id=ws_b_id, label="इंदिरा नगर · वार्ड 22"),
                Membership(
                    user_id=insp_a_id,
                    workspace_id=ws_a_id,
                    role="inspector",
                    display_name="निरीक्षक राजेश शर्मा",
                    active=True,
                ),
                Membership(
                    user_id=field_a_id,
                    workspace_id=ws_a_id,
                    role="field",
                    display_name="कर्मी अमित वर्मा",
                    active=True,
                ),
                Membership(
                    user_id=insp_b_id,
                    workspace_id=ws_b_id,
                    role="inspector",
                    display_name="निरीक्षक सीमा गुप्ता",
                    active=True,
                ),
            ]
        )
        s.flush()

        rec1 = now - timedelta(hours=23, minutes=25)
        rec2 = now - timedelta(hours=26)
        rec_other = now - timedelta(hours=5)
        rec_resolved = now - timedelta(hours=27)

        s.add_all(
            [
                Complaint(
                    id=case_new_id,
                    workspace_id=ws_a_id,
                    docket="SS-104",
                    original_text="गाड़ी मेन रोड से रोज़ जाती है, पर मंदिर के पीछे वाली गली में तीन दिन से नहीं आई।",
                    source="हेल्पलाइन",
                    resident_name="श्रीमती सरला देवी",
                    locality="राजाजीपुरम",
                    landmark="शिव मंदिर के पीछे वाली गली",
                    issue="मंदिर के पीछे गली छूटी",
                    received_at=rec1,
                    due_at=compute_due_at(rec1),
                    stage="NEW",
                    version=1,
                ),
                Complaint(
                    id=case_wait_id,
                    workspace_id=ws_a_id,
                    docket="SS-101",
                    original_text="गली में कूड़ा गाड़ी नहीं आई।",
                    source="व्हाट्सऐप",
                    resident_name="अनाम नागरिक",
                    locality=None,
                    landmark=None,
                    issue="स्थान अधूरा",
                    received_at=rec2,
                    due_at=compute_due_at(rec2),
                    stage="WAITING",
                    version=2,
                ),
                Complaint(
                    id=case_other_ws_id,
                    workspace_id=ws_b_id,
                    docket="SS-901",
                    original_text="इंदिरा नगर गली 4 में कूड़ा पड़ा है।",
                    source="हेल्पलाइन",
                    resident_name="सुनील राय",
                    locality="इंदिरा नगर",
                    landmark="सेक्टर 8",
                    issue="कूड़ा उठाव छूटा",
                    received_at=rec_other,
                    due_at=compute_due_at(rec_other),
                    stage="NEW",
                    version=1,
                ),
                Complaint(
                    id=case_reopen_id,
                    workspace_id=ws_a_id,
                    docket="SS-115",
                    original_text="डाकघर गली में कूड़ा बाकी है।",
                    source="हेल्पलाइन",
                    resident_name="किरण अवस्थी",
                    locality="विशेष खंड",
                    landmark="डाकघर के पीछे",
                    issue="असहमति पर पुनः जांच",
                    received_at=rec_resolved,
                    due_at=compute_due_at(rec_resolved),
                    stage="RESOLVED",
                    version=4,
                    feedback="CONFIRMED",
                ),
            ]
        )
        s.flush()

        ev_id = uuid.uuid4()
        s.add(
            Evidence(
                id=ev_id,
                complaint_id=case_reopen_id,
                kind="field",
                private_path="samples/ss-115.jpg",
                sha256="a" * 64,
                media_type="image/jpeg",
                byte_count=1000,
                uploaded_by=field_a_id,
            )
        )
        s.flush()
        s.add(
            Report(
                complaint_id=case_reopen_id,
                attempt=1,
                original_note="सफ़ाई हो गई",
                confirmed_summary="सफ़ाई हो गई",
                completion="complete",
                remaining_work=None,
                evidence_id=ev_id,
                submitted_by=field_a_id,
            )
        )
        s.add_all(
            [
                Event(
                    complaint_id=case_new_id,
                    seq=1,
                    actor_id=insp_a_id,
                    actor_name="सिस्टम",
                    action="CREATED",
                    from_stage=None,
                    to_stage="NEW",
                    request_id=uuid.uuid4(),
                    request_hash="h1",
                ),
                Event(
                    complaint_id=case_wait_id,
                    seq=1,
                    actor_id=insp_a_id,
                    actor_name="सिस्टम",
                    action="CREATED",
                    from_stage=None,
                    to_stage="NEW",
                    request_id=uuid.uuid4(),
                    request_hash="h2",
                ),
                Event(
                    complaint_id=case_wait_id,
                    seq=2,
                    actor_id=insp_a_id,
                    actor_name="निरीक्षक राजेश शर्मा",
                    action="REQUEST_INFO",
                    from_stage="NEW",
                    to_stage="WAITING",
                    reason="गली बताएँ",
                    request_id=uuid.uuid4(),
                    request_hash="h3",
                ),
            ]
        )
        s.commit()

    app = create_app(settings, session_factory=factory, jwks_provider=jwks)
    return {
        "client": TestClient(app),
        "factory": factory,
        "priv": priv,
        "insp_a": insp_a_id,
        "field_a": field_a_id,
        "insp_b": insp_b_id,
        "case_new": case_new_id,
        "case_wait": case_wait_id,
        "case_other_ws": case_other_ws_id,
        "case_reopen": case_reopen_id,
    }


def test_list_cases_orders_overdue_then_due_soon_and_scopes_workspace():
    ctx = _setup_test_app()
    client = ctx["client"]
    tok = _token(ctx["priv"], sub=ctx["insp_a"])

    resp = client.get("/v1/cases", headers={"Authorization": f"Bearer {tok}"})
    assert resp.status_code == 200
    body = resp.json()
    assert body["counts"]["openTotal"] == 2
    assert body["counts"]["overdue"] == 1
    assert body["counts"]["dueSoon"] == 1
    assert [item["docket"] for item in body["items"]] == ["SS-101", "SS-104"]

    # Workspace B docket SS-901 must never appear for Workspace A inspector.
    all_resp = client.get(
        "/v1/cases", params={"stage": "ALL"}, headers={"Authorization": f"Bearer {tok}"}
    )
    dockets = [item["docket"] for item in all_resp.json()["items"]]
    assert "SS-901" not in dockets


def test_cross_workspace_access_returns_404_on_read_and_action():
    ctx = _setup_test_app()
    client = ctx["client"]
    tok_a = _token(ctx["priv"], sub=ctx["insp_a"])
    foreign_id = ctx["case_other_ws"]

    assert (
        client.get(
            f"/v1/cases/{foreign_id}", headers={"Authorization": f"Bearer {tok_a}"}
        ).status_code
        == 404
    )
    act = client.post(
        f"/v1/cases/{foreign_id}/actions",
        headers={"Authorization": f"Bearer {tok_a}"},
        json={
            "requestId": str(uuid.uuid4()),
            "expectedVersion": 1,
            "action": "VERIFY",
            "payload": {
                "locality": "इंदिरा नगर",
                "landmark": "सेक्टर 8",
                "issue": "कूड़ा उठाव छूटा",
            },
        },
    )
    assert act.status_code == 404


def test_verify_idempotency_stale_conflict_and_original_text_preservation():
    ctx = _setup_test_app()
    client = ctx["client"]
    tok = _token(ctx["priv"], sub=ctx["insp_a"])
    cid = ctx["case_new"]

    before = client.get(
        f"/v1/cases/{cid}", headers={"Authorization": f"Bearer {tok}"}
    ).json()
    orig_due = before["complaint"]["dueAt"]
    orig_text = before["complaint"]["originalText"]

    req_id = str(uuid.uuid4())
    payload = {
        "locality": "राजाजीपुरम · सेक्टर E",
        "landmark": "शिव मंदिर के पीछे गली 2",
        "issue": "मंदिर के पीछे वाली गली से कूड़ा उठाना बाकी",
    }

    r1 = client.post(
        f"/v1/cases/{cid}/actions",
        headers={"Authorization": f"Bearer {tok}"},
        json={
            "requestId": req_id,
            "expectedVersion": 1,
            "action": "VERIFY",
            "payload": payload,
        },
    )
    assert r1.status_code == 200
    assert r1.json()["replayed"] is False
    assert r1.json()["complaint"]["stage"] == "FIELD"
    assert r1.json()["complaint"]["version"] == 2
    assert r1.json()["complaint"]["dueAt"] == orig_due
    assert r1.json()["complaint"]["originalText"] == orig_text

    # Exact replay with same requestId + payload returns stored response without incrementing version.
    r_replay = client.post(
        f"/v1/cases/{cid}/actions",
        headers={"Authorization": f"Bearer {tok}"},
        json={
            "requestId": req_id,
            "expectedVersion": 1,
            "action": "VERIFY",
            "payload": payload,
        },
    )
    assert r_replay.status_code == 200
    assert r_replay.json()["replayed"] is True
    assert r_replay.json()["complaint"]["version"] == 2

    # Conflicting payload reuse of same requestId returns 409.
    r_conflict_req = client.post(
        f"/v1/cases/{cid}/actions",
        headers={"Authorization": f"Bearer {tok}"},
        json={
            "requestId": req_id,
            "expectedVersion": 1,
            "action": "VERIFY",
            "payload": {**payload, "landmark": "बदला हुआ स्थान"},
        },
    )
    assert r_conflict_req.status_code == 409
    assert r_conflict_req.json()["detail"] == "conflicting_request_id"

    # Stale expectedVersion returns 409.
    r_stale = client.post(
        f"/v1/cases/{cid}/actions",
        headers={"Authorization": f"Bearer {tok}"},
        json={
            "requestId": str(uuid.uuid4()),
            "expectedVersion": 1,
            "action": "REJECT",
            "payload": {"reasonCode": "OTHER", "explanation": "अमान्य प्रयास"},
        },
    )
    assert r_stale.status_code == 409
    assert r_stale.json()["detail"] == "stale_version"


def test_request_info_add_info_reopen_due_preserved_and_role_denied():
    ctx = _setup_test_app()
    client = ctx["client"]
    insp_tok = _token(ctx["priv"], sub=ctx["insp_a"])
    field_tok = _token(ctx["priv"], sub=ctx["field_a"])

    # Field worker cannot verify NEW case.
    r_field = client.post(
        f"/v1/cases/{ctx['case_new']}/actions",
        headers={"Authorization": f"Bearer {field_tok}"},
        json={
            "requestId": str(uuid.uuid4()),
            "expectedVersion": 1,
            "action": "VERIFY",
            "payload": {
                "locality": "राजाजीपुरम",
                "landmark": "मंदिर के पीछे",
                "issue": "कूड़ा छूटा",
            },
        },
    )
    assert r_field.status_code == 403

    # Inspector records additional info on WAITING case -> returns to NEW.
    r_add = client.post(
        f"/v1/cases/{ctx['case_wait']}/actions",
        headers={"Authorization": f"Bearer {insp_tok}"},
        json={
            "requestId": str(uuid.uuid4()),
            "expectedVersion": 2,
            "action": "ADD_INFO",
            "payload": {
                "additionalInfo": "निवासी ने बताया कि हनुमान मंदिर गली 4 है।",
                "locality": "गोमती नगर",
                "landmark": "हनुमान मंदिर गली 4",
            },
        },
    )
    assert r_add.status_code == 200
    assert r_add.json()["complaint"]["stage"] == "NEW"
    assert r_add.json()["complaint"]["version"] == 3

    # Reopening RESOLVED case preserves original due_at and increments reopenedCount.
    before_reopen = client.get(
        f"/v1/cases/{ctx['case_reopen']}",
        headers={"Authorization": f"Bearer {insp_tok}"},
    ).json()
    r_reopen = client.post(
        f"/v1/cases/{ctx['case_reopen']}/actions",
        headers={"Authorization": f"Bearer {insp_tok}"},
        json={
            "requestId": str(uuid.uuid4()),
            "expectedVersion": 4,
            "action": "REOPEN",
            "payload": {
                "reason": "गली के अंत में कूड़ा शेष है।",
                "disputedFeedback": "निवासी असंतुष्ट",
            },
        },
    )
    assert r_reopen.status_code == 200
    assert r_reopen.json()["complaint"]["stage"] == "FIELD"
    assert r_reopen.json()["complaint"]["reopenedCount"] == 1
    assert r_reopen.json()["complaint"]["dueAt"] == before_reopen["complaint"]["dueAt"]


def test_transaction_rolls_back_complaint_update_if_event_insert_fails():
    ctx = _setup_test_app()
    client = ctx["client"]
    tok = _token(ctx["priv"], sub=ctx["insp_a"])
    cid = ctx["case_new"]

    with patch.object(
        Session, "commit", side_effect=RuntimeError("simulated_commit_failure")
    ):
        try:
            client.post(
                f"/v1/cases/{cid}/actions",
                headers={"Authorization": f"Bearer {tok}"},
                json={
                    "requestId": str(uuid.uuid4()),
                    "expectedVersion": 1,
                    "action": "REQUEST_INFO",
                    "payload": {"reason": "गली का नाम स्पष्ट नहीं है।"},
                },
            )
        except RuntimeError:
            pass

    after = client.get(
        f"/v1/cases/{cid}", headers={"Authorization": f"Bearer {tok}"}
    ).json()
    assert after["complaint"]["stage"] == "NEW"
    assert after["complaint"]["version"] == 1
    assert len(after["events"]) == 1
