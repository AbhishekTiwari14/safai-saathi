"""P4 tests for private photographic evidence, EXIF stripping, and full workflow."""

from __future__ import annotations

import io
import json
import uuid
from datetime import UTC, datetime, timedelta
from unittest.mock import patch

import jwt
from cryptography.hazmat.primitives.asymmetric import ec
from fastapi.testclient import TestClient
from PIL import Image
from sqlalchemy import create_engine, event
from sqlalchemy.orm import Session, sessionmaker
from sqlalchemy.pool import StaticPool

from app.auth import JWKSProvider
from app.config import Settings
from app.domain.workflow import compute_due_at
from app.main import create_app
from app.models import Base, Complaint, Event, Membership, Workspace
from app.storage import StorageError


class FakeMemoryStorage:
    def __init__(self) -> None:
        self.objects: dict[str, tuple[bytes, str]] = {}
        self.deleted: list[str] = []
        self.fail_next_upload = False

    def upload_object(self, object_path: str, data: bytes, content_type: str) -> None:
        if self.fail_next_upload:
            self.fail_next_upload = False
            raise StorageError("simulated_storage_outage")
        self.objects[object_path] = (data, content_type)

    def download_object(self, object_path: str) -> tuple[bytes, str]:
        if object_path not in self.objects:
            raise StorageError("not_found")
        return self.objects[object_path]

    def delete_object(self, object_path: str) -> None:
        self.deleted.append(object_path)
        self.objects.pop(object_path, None)


def _make_key_and_jwk(kid: str = "kid-p4"):
    priv = ec.generate_private_key(ec.SECP256R1())
    jwk_dict = json.loads(jwt.algorithms.ECAlgorithm.to_jwk(priv.public_key()))
    jwk_dict["kid"] = kid
    jwk_dict["use"] = "sig"
    jwk_dict["alg"] = "ES256"
    return priv, jwk_dict


def _token(priv, *, sub: uuid.UUID, kid: str = "kid-p4") -> str:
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


def _make_jpeg_with_exif(
    size: tuple[int, int] = (320, 240), *, color: tuple[int, int, int] = (40, 120, 60)
) -> bytes:
    img = Image.new("RGB", size, color)
    exif = Image.Exif()
    exif[0x010F] = "CameraMakeSecret"
    exif[0x0110] = "GPSCameraModel"
    buf = io.BytesIO()
    img.save(buf, format="JPEG", exif=exif.tobytes())
    return buf.getvalue()


def _make_png(size: tuple[int, int] = (240, 240)) -> bytes:
    img = Image.new("RGBA", size, (30, 90, 160, 200))
    buf = io.BytesIO()
    img.save(buf, format="PNG")
    return buf.getvalue()


def _setup_p4_app(*, demo_mode: bool = True):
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
        demo_mode=demo_mode,
    )
    storage = FakeMemoryStorage()

    ws_a_id = uuid.uuid4()
    ws_b_id = uuid.uuid4()
    insp_a_id = uuid.uuid4()
    field_a_id = uuid.uuid4()
    insp_b_id = uuid.uuid4()

    case_new_id = uuid.uuid4()
    case_other_field_id = uuid.uuid4()
    case_foreign_id = uuid.uuid4()
    now = datetime.now(UTC)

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
        rec = now - timedelta(hours=10)
        s.add_all(
            [
                Complaint(
                    id=case_new_id,
                    workspace_id=ws_a_id,
                    docket="SS-201",
                    original_text="मंदिर के पीछे वाली गली में कूड़ा पड़ा है।",
                    source="हेल्पलाइन",
                    resident_name="श्रीमती सरला देवी",
                    locality="गोमती नगर · विनीत खंड",
                    landmark="हनुमान मंदिर के पीछे वाली गली",
                    issue="मंदिर के पीछे गली में कूड़ा",
                    received_at=rec,
                    due_at=compute_due_at(rec),
                    stage="NEW",
                    version=1,
                ),
                Complaint(
                    id=case_other_field_id,
                    workspace_id=ws_a_id,
                    docket="SS-202",
                    original_text="दूसरी गली में कूड़ा पड़ा है।",
                    source="व्हाट्सऐप",
                    resident_name="रमेश वर्मा",
                    locality="गोमती नगर",
                    landmark="पार्क के पास",
                    issue="कूड़ा उठाव छूटा",
                    received_at=rec,
                    due_at=compute_due_at(rec),
                    stage="FIELD",
                    version=2,
                ),
                Complaint(
                    id=case_foreign_id,
                    workspace_id=ws_b_id,
                    docket="SS-901",
                    original_text="दूसरे वार्ड की शिकायत",
                    source="हेल्पलाइन",
                    resident_name="सुनील राय",
                    locality="इंदिरा नगर",
                    landmark="सेक्टर 8",
                    issue="कूड़ा उठाव छूटा",
                    received_at=rec,
                    due_at=compute_due_at(rec),
                    stage="FIELD",
                    version=2,
                ),
            ]
        )
        s.flush()
        s.add(
            Event(
                complaint_id=case_new_id,
                seq=1,
                actor_id=insp_a_id,
                actor_name="निरीक्षक राजेश शर्मा",
                action="CREATED",
                from_stage=None,
                to_stage="NEW",
                request_id=uuid.uuid4(),
                request_hash="seed-h1",
            )
        )
        s.commit()

    app = create_app(
        settings,
        session_factory=factory,
        jwks_provider=jwks,
        storage_client=storage,
    )
    return {
        "client": TestClient(app),
        "storage": storage,
        "priv": priv,
        "insp_a": insp_a_id,
        "field_a": field_a_id,
        "insp_b": insp_b_id,
        "case_new": case_new_id,
        "case_other_field": case_other_field_id,
        "case_foreign": case_foreign_id,
    }


def test_image_validation_exif_stripping_and_security():
    ctx = _setup_p4_app()
    client = ctx["client"]
    storage = ctx["storage"]
    tok_a = _token(ctx["priv"], sub=ctx["field_a"])
    tok_b = _token(ctx["priv"], sub=ctx["insp_b"])
    cid = ctx["case_other_field"]

    # Corrupt, wrong-format, undersized, and oversized uploads are rejected with 422.
    assert (
        client.post(
            f"/v1/cases/{cid}/evidence",
            headers={"Authorization": f"Bearer {tok_a}"},
            files={"file": ("bad.jpg", b"not-an-image", "image/jpeg")},
        ).status_code
        == 422
    )
    assert (
        client.post(
            f"/v1/cases/{cid}/evidence",
            headers={"Authorization": f"Bearer {tok_a}"},
            files={"file": ("tiny.png", _make_png((50, 50)), "image/png")},
        ).status_code
        == 422
    )
    oversize = b"x" * (2 * 1024 * 1024 + 10)
    assert (
        client.post(
            f"/v1/cases/{cid}/evidence",
            headers={"Authorization": f"Bearer {tok_a}"},
            files={"file": ("big.jpg", oversize, "image/jpeg")},
        ).status_code
        == 422
    )

    # Valid JPEG with EXIF tags is re-encoded cleanly with metadata stripped.
    raw_with_exif = _make_jpeg_with_exif()
    assert b"CameraMakeSecret" in raw_with_exif
    up = client.post(
        f"/v1/cases/{cid}/evidence",
        headers={"Authorization": f"Bearer {tok_a}"},
        files={"file": ("lane.jpg", raw_with_exif, "image/jpeg")},
    )
    assert up.status_code == 200
    ev = up.json()
    assert ev["mediaType"] == "image/jpeg"
    assert ev["byteCount"] > 0

    # Unauthenticated and foreign-workspace downloads fail.
    ev_id = ev["id"]
    assert client.get(f"/v1/cases/{cid}/evidence/{ev_id}").status_code == 401
    assert (
        client.get(
            f"/v1/cases/{cid}/evidence/{ev_id}",
            headers={"Authorization": f"Bearer {tok_b}"},
        ).status_code
        == 404
    )
    # Cross-case upload to foreign workspace fails with 404.
    assert (
        client.post(
            f"/v1/cases/{ctx['case_foreign']}/evidence",
            headers={"Authorization": f"Bearer {tok_a}"},
            files={"file": ("lane.jpg", raw_with_exif, "image/jpeg")},
        ).status_code
        == 404
    )

    # Authorized download returns stripped JPEG with no EXIF tags and no-store cache headers.
    dl = client.get(
        f"/v1/cases/{cid}/evidence/{ev_id}",
        headers={"Authorization": f"Bearer {tok_a}"},
    )
    assert dl.status_code == 200
    assert dl.headers["cache-control"] == "no-store"
    assert dl.headers["x-content-type-options"] == "nosniff"
    assert b"CameraMakeSecret" not in dl.content
    with Image.open(io.BytesIO(dl.content)) as out_img:
        assert len(out_img.getexif()) == 0
    assert len(storage.objects) == 1


def test_storage_failure_and_orphan_cleanup_on_db_error():
    ctx = _setup_p4_app()
    client = ctx["client"]
    storage = ctx["storage"]
    tok = _token(ctx["priv"], sub=ctx["field_a"])
    cid = ctx["case_other_field"]

    storage.fail_next_upload = True
    r_503 = client.post(
        f"/v1/cases/{cid}/evidence",
        headers={"Authorization": f"Bearer {tok}"},
        files={"file": ("lane.png", _make_png(), "image/png")},
    )
    assert r_503.status_code == 503
    assert len(storage.objects) == 0

    with patch.object(Session, "commit", side_effect=RuntimeError("db_commit_fail")):
        try:
            client.post(
                f"/v1/cases/{cid}/evidence",
                headers={"Authorization": f"Bearer {tok}"},
                files={"file": ("lane.png", _make_png(), "image/png")},
            )
        except RuntimeError:
            pass
    assert len(storage.objects) == 0
    assert len(storage.deleted) == 1


def test_full_p4_lifecycle_and_evidence_ownership_guards():
    ctx = _setup_p4_app()
    client = ctx["client"]
    insp_tok = _token(ctx["priv"], sub=ctx["insp_a"])
    field_tok = _token(ctx["priv"], sub=ctx["field_a"])
    cid = ctx["case_new"]

    initial_detail = client.get(
        f"/v1/cases/{cid}", headers={"Authorization": f"Bearer {insp_tok}"}
    ).json()
    orig_due = initial_detail["complaint"]["dueAt"]

    # 1. NEW -> FIELD
    v_resp = client.post(
        f"/v1/cases/{cid}/actions",
        headers={"Authorization": f"Bearer {insp_tok}"},
        json={
            "requestId": str(uuid.uuid4()),
            "expectedVersion": 1,
            "action": "VERIFY",
            "payload": {
                "locality": "गोमती नगर · विनीत खंड",
                "landmark": "हनुमान मंदिर के पीछे वाली गली",
                "issue": "मंदिर के पीछे गली में कूड़ा",
            },
        },
    )
    assert v_resp.status_code == 200
    assert v_resp.json()["complaint"]["stage"] == "FIELD"

    # Foreign/cross-complaint evidence upload (uploaded to case_other_field) cannot be attached to cid.
    other_ev = client.post(
        f"/v1/cases/{ctx['case_other_field']}/evidence",
        headers={"Authorization": f"Bearer {field_tok}"},
        files={"file": ("other.png", _make_png(), "image/png")},
    ).json()["id"]
    bad_attach = client.post(
        f"/v1/cases/{cid}/actions",
        headers={"Authorization": f"Bearer {field_tok}"},
        json={
            "requestId": str(uuid.uuid4()),
            "expectedVersion": 2,
            "action": "SUBMIT_REPORT",
            "payload": {
                "originalNote": "गलत केस की फ़ोटो",
                "confirmedSummary": "गलत प्रयास",
                "completion": "complete",
                "evidenceId": other_ev,
            },
        },
    )
    assert bad_attach.status_code == 422

    # 2. FIELD -> REVIEW (Attempt 1: partial)
    ev1 = client.post(
        f"/v1/cases/{cid}/evidence",
        headers={"Authorization": f"Bearer {field_tok}"},
        files={"file": ("attempt1.jpg", _make_jpeg_with_exif(), "image/jpeg")},
    ).json()["id"]

    # Incomplete status without remainingWork is rejected.
    no_rem = client.post(
        f"/v1/cases/{cid}/actions",
        headers={"Authorization": f"Bearer {field_tok}"},
        json={
            "requestId": str(uuid.uuid4()),
            "expectedVersion": 2,
            "action": "SUBMIT_REPORT",
            "payload": {
                "originalNote": "मेन रोड साफ़ है।",
                "confirmedSummary": "आंशिक कार्य",
                "completion": "partial",
                "evidenceId": ev1,
            },
        },
    )
    assert no_rem.status_code == 422

    rep1 = client.post(
        f"/v1/cases/{cid}/actions",
        headers={"Authorization": f"Bearer {field_tok}"},
        json={
            "requestId": str(uuid.uuid4()),
            "expectedVersion": 2,
            "action": "SUBMIT_REPORT",
            "payload": {
                "originalNote": "मेन रोड साफ़ है, मंदिर के पीछे की गली बाकी है।",
                "confirmedSummary": "मुख्य सड़क साफ़; मंदिर के पीछे गली में कचरा शेष।",
                "completion": "partial",
                "remainingWork": "मंदिर के पीछे वाली गली से कूड़ा उठाना बाकी है।",
                "evidenceId": ev1,
            },
        },
    )
    assert rep1.status_code == 200
    assert rep1.json()["complaint"]["stage"] == "REVIEW"

    # Incomplete report cannot be approved.
    bad_approve = client.post(
        f"/v1/cases/{cid}/actions",
        headers={"Authorization": f"Bearer {insp_tok}"},
        json={
            "requestId": str(uuid.uuid4()),
            "expectedVersion": 3,
            "action": "APPROVE",
            "payload": {
                "confirmedComplete": True,
                "resolutionMessage": "गलत स्वीकृति प्रयास",
            },
        },
    )
    assert bad_approve.status_code == 422

    # 3. REVIEW -> FIELD (RETURN)
    ret = client.post(
        f"/v1/cases/{cid}/actions",
        headers={"Authorization": f"Bearer {insp_tok}"},
        json={
            "requestId": str(uuid.uuid4()),
            "expectedVersion": 3,
            "action": "RETURN",
            "payload": {
                "reason": "पीछे की गली में कूड़ा अभी भी बाकी है।",
                "nextAction": "छोटी गाड़ी भेजकर मंदिर के पीछे की गली साफ़ कराएँ।",
            },
        },
    )
    assert ret.status_code == 200
    assert ret.json()["complaint"]["stage"] == "FIELD"
    assert ret.json()["complaint"]["dueAt"] == orig_due

    # Reusing ev1 from Attempt 1 on Attempt 2 must be rejected.
    reuse_ev1 = client.post(
        f"/v1/cases/{cid}/actions",
        headers={"Authorization": f"Bearer {field_tok}"},
        json={
            "requestId": str(uuid.uuid4()),
            "expectedVersion": 4,
            "action": "SUBMIT_REPORT",
            "payload": {
                "originalNote": "पुरानी फ़ोटो फिर भेजी",
                "confirmedSummary": "पुरानी फ़ोटो",
                "completion": "complete",
                "evidenceId": ev1,
            },
        },
    )
    assert reuse_ev1.status_code == 422

    # 4. FIELD -> REVIEW (Attempt 2: complete with new photo)
    ev2 = client.post(
        f"/v1/cases/{cid}/evidence",
        headers={"Authorization": f"Bearer {field_tok}"},
        files={"file": ("attempt2.png", _make_png(), "image/png")},
    ).json()["id"]
    rep2 = client.post(
        f"/v1/cases/{cid}/actions",
        headers={"Authorization": f"Bearer {field_tok}"},
        json={
            "requestId": str(uuid.uuid4()),
            "expectedVersion": 4,
            "action": "SUBMIT_REPORT",
            "payload": {
                "originalNote": "मंदिर के पीछे वाली गली से पूरा कूड़ा उठ गया।",
                "confirmedSummary": "पूरी गली साफ़ कर दी गई है।",
                "completion": "complete",
                "evidenceId": ev2,
            },
        },
    )
    assert rep2.status_code == 200
    assert rep2.json()["complaint"]["stage"] == "REVIEW"

    # 5. REVIEW -> RESOLVED (APPROVE)
    app_resp = client.post(
        f"/v1/cases/{cid}/actions",
        headers={"Authorization": f"Bearer {insp_tok}"},
        json={
            "requestId": str(uuid.uuid4()),
            "expectedVersion": 5,
            "action": "APPROVE",
            "payload": {
                "confirmedComplete": True,
                "resolutionMessage": "मंदिर के पीछे वाली गली की सफ़ाई पूरी हो गई है।",
            },
        },
    )
    assert app_resp.status_code == 200
    assert app_resp.json()["complaint"]["stage"] == "RESOLVED"
    assert app_resp.json()["complaint"]["feedback"] == "PENDING"
    assert app_resp.json()["complaint"]["dueAt"] == orig_due

    # 6. RESOLVED -> FIELD (REOPEN)
    reopen_resp = client.post(
        f"/v1/cases/{cid}/actions",
        headers={"Authorization": f"Bearer {insp_tok}"},
        json={
            "requestId": str(uuid.uuid4()),
            "expectedVersion": 6,
            "action": "REOPEN",
            "payload": {
                "reason": "नागरिक ने गली के कोने में कचरा बाकी बताया।",
                "disputedFeedback": "गली के अंत में कचरा छूटा",
            },
        },
    )
    assert reopen_resp.status_code == 200
    assert reopen_resp.json()["complaint"]["stage"] == "FIELD"
    assert reopen_resp.json()["complaint"]["feedback"] == "DISPUTED"
    assert reopen_resp.json()["complaint"]["reopenedCount"] == 1
    assert reopen_resp.json()["complaint"]["dueAt"] == orig_due

    # Both reports and all 7 chronological audit events remain intact.
    final_detail = client.get(
        f"/v1/cases/{cid}", headers={"Authorization": f"Bearer {insp_tok}"}
    ).json()
    assert len(final_detail["reports"]) == 2
    assert [r["attempt"] for r in final_detail["reports"]] == [1, 2]
    assert [e["action"] for e in final_detail["events"]] == [
        "CREATED",
        "VERIFY",
        "SUBMIT_REPORT",
        "RETURN",
        "SUBMIT_REPORT",
        "APPROVE",
        "REOPEN",
    ]


def test_demo_case_clone_endpoint_enforces_role_and_demo_flag():
    ctx = _setup_p4_app(demo_mode=True)
    client = ctx["client"]
    insp_tok = _token(ctx["priv"], sub=ctx["insp_a"])
    field_tok = _token(ctx["priv"], sub=ctx["field_a"])

    assert (
        client.post(
            "/v1/demo/cases",
            headers={"Authorization": f"Bearer {field_tok}"},
            json={"scenario": "temple_lane"},
        ).status_code
        == 403
    )

    c1 = client.post(
        "/v1/demo/cases",
        headers={"Authorization": f"Bearer {insp_tok}"},
        json={"scenario": "temple_lane"},
    )
    assert c1.status_code == 200
    assert c1.json()["docket"].startswith("SS-20")
    assert c1.json()["stage"] == "NEW"

    ctx_off = _setup_p4_app(demo_mode=False)
    insp_off = _token(ctx_off["priv"], sub=ctx_off["insp_a"])
    assert (
        ctx_off["client"]
        .post(
            "/v1/demo/cases",
            headers={"Authorization": f"Bearer {insp_off}"},
        )
        .status_code
        == 404
    )
