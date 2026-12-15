"""Idempotent synthetic Lucknow missed-pickup dataset seeder for P2/P3.

Preserves any existing complaints in the workspace rather than overwriting edits.
"""

from __future__ import annotations

import argparse
import hashlib
import json
import uuid
from datetime import UTC, datetime, timedelta
from pathlib import Path

from dotenv import dotenv_values
from sqlalchemy import select
from sqlalchemy.orm import Session

from app.config import get_migration_database_url
from app.db import create_migration_engine
from app.domain.workflow import compute_due_at
from app.models import Complaint, Event, Evidence, Membership, Report, Workspace

API_ROOT = Path(__file__).resolve().parents[1]
SEED_NS = uuid.UUID("72a4f501-b27d-4e92-a8c7-57b3c92b0001")


def _det_uuid(scope: str) -> uuid.UUID:
    return uuid.uuid5(SEED_NS, scope)


def _hash_payload(tag: str) -> str:
    return hashlib.sha256(tag.encode("utf-8")).hexdigest()


def _build_demo_cases(now: datetime) -> list[dict]:
    return [
        {
            "docket": "SS-101",
            "resident_name": "श्रीमती कमला तिवारी",
            "source": "हेल्पलाइन",
            "locality": "गोमती नगर · विश्वास खंड",
            "landmark": "पानी की टंकी के पास वाली गली",
            "issue": "तीन दिन से घर-घर कूड़ा गाड़ी नहीं आई",
            "original_text": "विश्वास खंड में पानी की टंकी के पास वाली गली में तीन दिन से कूड़ा गाड़ी नहीं आई, गली में बदबू फैल रही है।",
            "age": timedelta(hours=29, minutes=30),
            "stage": "NEW",
            "version": 1,
            "events": [
                ("CREATED", None, "NEW", None, {}),
            ],
        },
        {
            "docket": "SS-102",
            "resident_name": "अमित कुमार वर्मा",
            "source": "व्हाट्सऐप",
            "locality": "गोमती नगर · विभूति खंड",
            "landmark": "सामुदायिक केंद्र के पीछे गली 2",
            "issue": "सुबह कूड़ा संग्रहण छूटा",
            "original_text": "विभूति खंड सामुदायिक केंद्र के पीछे वाली गली में कल और आज दोनों दिन कूड़ा नहीं उठा।",
            "age": timedelta(hours=26, minutes=15),
            "stage": "NEW",
            "version": 1,
            "events": [
                ("CREATED", None, "NEW", None, {}),
            ],
        },
        {
            "docket": "SS-103",
            "resident_name": "मोहम्मद रफ़ीक़",
            "source": "वार्ड कार्यालय",
            "locality": "गोमती नगर · विजय खंड",
            "landmark": "प्राइमरी स्कूल के सामने गली 2",
            "issue": "स्कूल मार्ग की गली से कूड़ा नहीं उठा",
            "original_text": "विजय खंड प्राइमरी स्कूल के सामने गली 2 में दो दिन से कचरा पड़ा है।",
            "age": timedelta(hours=25, minutes=20),
            "stage": "FIELD",
            "version": 2,
            "events": [
                ("CREATED", None, "NEW", None, {}),
                ("VERIFY", "NEW", "FIELD", None, {"locality": "गोमती नगर · विजय खंड"}),
            ],
        },
        {
            "docket": "SS-104",
            "resident_name": "श्रीमती सरला देवी",
            "source": "हेल्पलाइन",
            "locality": "राजाजीपुरम",
            "landmark": "शिव मंदिर के पीछे वाली गली",
            "issue": "मुख्य सड़क साफ़, मंदिर के पीछे गली छूटी",
            "original_text": "गाड़ी मेन रोड से रोज़ जाती है, पर मंदिर के पीछे वाली गली में तीन दिन से नहीं आई।",
            "age": timedelta(hours=23, minutes=25),
            "stage": "NEW",
            "version": 1,
            "events": [
                ("CREATED", None, "NEW", None, {}),
            ],
        },
        {
            "docket": "SS-105",
            "resident_name": "राजीव श्रीवास्तव",
            "source": "जनसुनवाई पोर्टल",
            "locality": "गोमती नगर · पत्रकार पुरम",
            "landmark": "चौराहे के बाएँ मोड़ पर आवासीय लेन",
            "issue": "दो दिन से डोर-टू-डोर कचरा उठाव बंद",
            "original_text": "पत्रकार पुरम चौराहे के बाएँ मोड़ वाली लेन में दो दिन से कूड़ा गाड़ी नहीं आई है।",
            "age": timedelta(hours=22, minutes=30),
            "stage": "NEW",
            "version": 1,
            "events": [
                ("CREATED", None, "NEW", None, {}),
            ],
        },
        {
            "docket": "SS-106",
            "resident_name": "अनाम नागरिक",
            "source": "व्हाट्सऐप",
            "locality": None,
            "landmark": None,
            "issue": "स्थान अधूरा — गली/मोहल्ला स्पष्ट नहीं",
            "original_text": "हमारे घर के पास चार दिन से कूड़ा गाड़ी नहीं रुकी, नाले के किनारे ढेर लगा है।",
            "age": timedelta(hours=3),
            "stage": "NEW",
            "version": 1,
            "events": [
                ("CREATED", None, "NEW", None, {}),
            ],
        },
        {
            "docket": "SS-107",
            "resident_name": "पूनम सिंह",
            "source": "हेल्पलाइन",
            "locality": "गोमती नगर · विनय खंड",
            "landmark": "पार्क नंबर 4 के उत्तरी गेट के पास",
            "issue": "पार्क के पास आवासीय पंक्ति में कूड़ा छूटा",
            "original_text": "विनय खंड पार्क नंबर 4 के उत्तरी गेट के पास आज सुबह कूड़ा नहीं उठाया गया।",
            "age": timedelta(hours=2),
            "stage": "NEW",
            "version": 1,
            "events": [
                ("CREATED", None, "NEW", None, {}),
            ],
        },
        {
            "docket": "SS-108",
            "resident_name": "सुरेश चंद्र गुप्ता",
            "source": "हेल्पलाइन",
            "locality": "राजाजीपुरम",
            "landmark": "शिव मंदिर चौराहे के पास दाईं गली",
            "issue": "संभावित जुड़ी शिकायत — पास की गली में छूटा उठाव",
            "possible_duplicate_docket": "SS-104",
            "original_text": "राजाजीपुरम शिव मंदिर के पास दाईं गली में भी आज कूड़ा गाड़ी नहीं आई है।",
            "age": timedelta(hours=1, minutes=30),
            "stage": "NEW",
            "version": 1,
            "events": [
                ("CREATED", None, "NEW", None, {}),
            ],
        },
        {
            "docket": "SS-109",
            "resident_name": "वंदना मिश्रा",
            "source": "जनसुनवाई पोर्टल",
            "locality": "विकास नगर · सेक्टर 4",
            "landmark": None,
            "issue": "सही गली और मकान संख्या की पुष्टि बाकी",
            "original_text": "विकास नगर सेक्टर 4 में कई दिनों से कूड़ा नहीं उठ रहा, कृपया उठवाएँ।",
            "age": timedelta(hours=5),
            "stage": "WAITING",
            "version": 2,
            "events": [
                ("CREATED", None, "NEW", None, {}),
                (
                    "REQUEST_INFO",
                    "NEW",
                    "WAITING",
                    "कृपया गली संख्या या नज़दीकी पहचान चिह्न बताएँ।",
                    {"requestedDetail": "गली संख्या या नज़दीकी पहचान चिह्न"},
                ),
            ],
        },
        {
            "docket": "SS-110",
            "resident_name": "हरीश चंद्र यादव",
            "source": "वार्ड कार्यालय",
            "locality": "गोमती नगर · विपुल खंड",
            "landmark": "मस्जिद के पीछे गली 3",
            "issue": "वापस भेजा गया कार्य — पीछे की गली की सफ़ाई बाकी",
            "original_text": "विपुल खंड मस्जिद के पीछे गली 3 में तीन दिन से कचरा पड़ा है।",
            "age": timedelta(hours=19),
            "stage": "FIELD",
            "version": 4,
            "report": {
                "attempt": 1,
                "original_note": "मुख्य सड़क साफ़ है, पीछे की गली बाकी है।",
                "confirmed_summary": "मुख्य सड़क से कूड़ा उठा, पीछे गली 3 बाकी।",
                "completion": "partial",
                "remaining_work": "मस्जिद के पीछे गली 3 का कूड़ा बाकी है।",
                "evidence_path": "samples/ss-110-attempt-1.jpg",
            },
            "events": [
                ("CREATED", None, "NEW", None, {}),
                ("VERIFY", "NEW", "FIELD", None, {}),
                (
                    "SUBMIT_REPORT",
                    "FIELD",
                    "REVIEW",
                    "आंशिक कार्य रिपोर्ट",
                    {"completion": "partial"},
                ),
                (
                    "RETURN",
                    "REVIEW",
                    "FIELD",
                    "पीछे की गली से कूड़ा उठाकर नई फ़ोटो भेजें।",
                    {"nextAction": "छोटी गाड़ी भेजकर गली 3 साफ़ करें"},
                ),
            ],
        },
        {
            "docket": "SS-111",
            "resident_name": "श्रीमती मीनाक्षी जोशी",
            "source": "हेल्पलाइन",
            "locality": "गोमती नगर · विराट खंड",
            "landmark": "बाज़ार मोड़ के पीछे वाली लेन",
            "issue": "समीक्षा हेतु रिपोर्ट — गली के आख़िरी हिस्से की जाँच",
            "original_text": "विराट खंड बाज़ार मोड़ के पीछे वाली लेन में कूड़ा गाड़ी नहीं पहुँची।",
            "age": timedelta(hours=16),
            "stage": "REVIEW",
            "version": 3,
            "report": {
                "attempt": 1,
                "original_note": "बाज़ार मोड़ साफ़ हो गया, आख़िरी 4 घरों के पास ढेर बाकी है।",
                "confirmed_summary": "आंशिक कार्य — लेन के अंतिम हिस्से में कूड़ा शेष।",
                "completion": "partial",
                "remaining_work": "अंतिम 4 घरों के सामने कूड़ा शेष।",
                "evidence_path": "samples/ss-111-attempt-1.jpg",
            },
            "events": [
                ("CREATED", None, "NEW", None, {}),
                ("VERIFY", "NEW", "FIELD", None, {}),
                (
                    "SUBMIT_REPORT",
                    "FIELD",
                    "REVIEW",
                    "आंशिक रिपोर्ट दर्ज",
                    {"completion": "partial"},
                ),
            ],
        },
        {
            "docket": "SS-112",
            "resident_name": "दीपक कुमार सिंह",
            "source": "व्हाट्सऐप",
            "locality": "गोमती नगर · विनीत खंड",
            "landmark": "अस्पताल मार्ग गली 1",
            "issue": "निरीक्षक स्वीकृति प्रतीक्षित — पूरा काम दर्ज",
            "original_text": "विनीत खंड अस्पताल मार्ग गली 1 में दो दिन से कचरा भरा है।",
            "age": timedelta(hours=12),
            "stage": "REVIEW",
            "version": 3,
            "report": {
                "attempt": 1,
                "original_note": "पूरी गली से कूड़ा उठा लिया गया और ठेला खाली कराया।",
                "confirmed_summary": "विनीत खंड गली 1 की पूरी सफ़ाई हो गई है।",
                "completion": "complete",
                "remaining_work": None,
                "evidence_path": "samples/ss-112-attempt-1.jpg",
            },
            "events": [
                ("CREATED", None, "NEW", None, {}),
                ("VERIFY", "NEW", "FIELD", None, {}),
                (
                    "SUBMIT_REPORT",
                    "FIELD",
                    "REVIEW",
                    "पूर्ण कार्य रिपोर्ट",
                    {"completion": "complete"},
                ),
            ],
        },
        {
            "docket": "SS-113",
            "resident_name": "डॉ. अशोक बाजपेयी",
            "source": "हेल्पलाइन",
            "locality": "गोमती नगर · विक्रांत खंड",
            "landmark": "मुख्य चौराहा पूर्व गली",
            "issue": "कूड़ा उठाव पूरा, नागरिक पुष्टि प्राप्त",
            "original_text": "विक्रांत खंड मुख्य चौराहा पूर्व गली से आज कूड़ा नहीं उठा।",
            "age": timedelta(hours=28),
            "stage": "RESOLVED",
            "version": 4,
            "feedback": "CONFIRMED",
            "report": {
                "attempt": 1,
                "original_note": "पूरी गली साफ़ की गई।",
                "confirmed_summary": "गली से पूरा कूड़ा उठवा दिया गया।",
                "completion": "complete",
                "remaining_work": None,
                "evidence_path": "samples/ss-113-attempt-1.jpg",
            },
            "events": [
                ("CREATED", None, "NEW", None, {}),
                ("VERIFY", "NEW", "FIELD", None, {}),
                (
                    "SUBMIT_REPORT",
                    "FIELD",
                    "REVIEW",
                    "पूर्ण कार्य रिपोर्ट",
                    {"completion": "complete"},
                ),
                (
                    "APPROVE",
                    "REVIEW",
                    "RESOLVED",
                    "गली की सफ़ाई पूरी हो गई है।",
                    {"approvedAttempt": 1},
                ),
            ],
        },
        {
            "docket": "SS-114",
            "resident_name": "रमेश पाल",
            "source": "जनसुनवाई पोर्टल",
            "locality": "चिनहट ग्रामीण क्षेत्र",
            "landmark": "पंचायत भवन के पास",
            "issue": "नगर निगम कार्यक्षेत्र से बाहर का क्षेत्र",
            "original_text": "चिनहट ग्राम पंचायत भवन के पास से कूड़ा नहीं उठा।",
            "age": timedelta(hours=10),
            "stage": "REJECTED",
            "version": 2,
            "events": [
                ("CREATED", None, "NEW", None, {}),
                (
                    "REJECT",
                    "NEW",
                    "REJECTED",
                    "यह स्थान लखनऊ नगर निगम के वार्ड कार्यक्षेत्र से बाहर है।",
                    {"reasonCode": "OUT_OF_SCOPE"},
                ),
            ],
        },
        {
            "docket": "SS-115",
            "resident_name": "श्रीमती किरण अवस्थी",
            "source": "हेल्पलाइन",
            "locality": "गोमती नगर · विशेष खंड",
            "landmark": "डाकघर के पीछे वाली गली",
            "issue": "नागरिक असहमति पर पुनः खोली गई शिकायत",
            "original_text": "डाकघर के पीछे वाली गली में कूड़ा अभी भी पड़ा है।",
            "age": timedelta(hours=27),
            "stage": "FIELD",
            "version": 5,
            "feedback": "DISPUTED",
            "reopened_count": 1,
            "report": {
                "attempt": 1,
                "original_note": "गली के बाहर से कूड़ा उठा।",
                "confirmed_summary": "डाकघर मार्ग साफ़ कराया गया।",
                "completion": "complete",
                "remaining_work": None,
                "evidence_path": "samples/ss-115-attempt-1.jpg",
            },
            "events": [
                ("CREATED", None, "NEW", None, {}),
                ("VERIFY", "NEW", "FIELD", None, {}),
                (
                    "SUBMIT_REPORT",
                    "FIELD",
                    "REVIEW",
                    "रिपोर्ट 1 दर्ज",
                    {"completion": "complete"},
                ),
                (
                    "APPROVE",
                    "REVIEW",
                    "RESOLVED",
                    "निस्तारण दर्ज",
                    {"approvedAttempt": 1},
                ),
                (
                    "REOPEN",
                    "RESOLVED",
                    "FIELD",
                    "निवासी ने बताया कि गली के भीतर कूड़ा अभी बाकी है।",
                    {"disputedFeedback": "अंदर की गली में कचरा शेष"},
                ),
            ],
        },
    ]


def seed_workspace(
    session: Session,
    *,
    workspace_id: uuid.UUID,
    actor_id: uuid.UUID,
    actor_name: str,
    now: datetime,
) -> dict[str, int]:
    created_count = 0
    preserved_count = 0

    for item in _build_demo_cases(now):
        docket = item["docket"]
        existing = session.execute(
            select(Complaint).where(
                Complaint.workspace_id == workspace_id,
                Complaint.docket == docket,
            )
        ).scalar_one_or_none()
        if existing is not None:
            preserved_count += 1
            continue

        received_at = now - item["age"]
        due_at = compute_due_at(received_at)
        complaint_id = _det_uuid(f"{workspace_id}:{docket}:complaint")
        complaint = Complaint(
            id=complaint_id,
            workspace_id=workspace_id,
            docket=docket,
            original_text=item["original_text"],
            source=item["source"],
            resident_name=item["resident_name"],
            locality=item["locality"],
            landmark=item["landmark"],
            issue=item["issue"],
            possible_duplicate_docket=item.get("possible_duplicate_docket"),
            received_at=received_at,
            due_at=due_at,
            stage=item["stage"],
            version=item["version"],
            feedback=item.get("feedback", "NONE"),
            reopened_count=item.get("reopened_count", 0),
            updated_at=received_at,
        )
        session.add(complaint)
        session.flush()

        report_id: uuid.UUID | None = None
        if "report" in item:
            rep = item["report"]
            ev_id = _det_uuid(f"{workspace_id}:{docket}:evidence:1")
            session.add(
                Evidence(
                    id=ev_id,
                    complaint_id=complaint_id,
                    kind="field",
                    private_path=rep["evidence_path"],
                    sha256=_hash_payload(f"{docket}:sample-evidence-1"),
                    media_type="image/jpeg",
                    byte_count=102400,
                    uploaded_by=actor_id,
                    created_at=received_at + timedelta(hours=1),
                )
            )
            session.flush()
            report_id = _det_uuid(f"{workspace_id}:{docket}:report:1")
            session.add(
                Report(
                    id=report_id,
                    complaint_id=complaint_id,
                    attempt=rep["attempt"],
                    original_note=rep["original_note"],
                    confirmed_summary=rep["confirmed_summary"],
                    completion=rep["completion"],
                    remaining_work=rep["remaining_work"],
                    evidence_id=ev_id,
                    submitted_by=actor_id,
                    submitted_at=received_at + timedelta(hours=1),
                )
            )
            session.flush()

        for seq, (action, from_stage, to_stage, reason, details) in enumerate(
            item["events"], start=1
        ):
            session.add(
                Event(
                    id=_det_uuid(f"{workspace_id}:{docket}:event:{seq}"),
                    complaint_id=complaint_id,
                    seq=seq,
                    actor_id=actor_id,
                    actor_name=actor_name,
                    action=action,
                    from_stage=from_stage,
                    to_stage=to_stage,
                    reason=reason,
                    report_id=report_id if action == "SUBMIT_REPORT" else None,
                    request_id=_det_uuid(f"{workspace_id}:{docket}:req:{seq}"),
                    request_hash=_hash_payload(f"{docket}:{seq}:{action}"),
                    details=details,
                    created_at=received_at + timedelta(minutes=seq * 10),
                )
            )
        created_count += 1

    session.commit()
    return {"created": created_count, "preserved": preserved_count}


def main() -> int:
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--workspace-label", default="गोमती नगर · वार्ड 14")
    args = parser.parse_args()

    url = (
        get_migration_database_url()
        or (
            dotenv_values(API_ROOT / ".env", interpolate=False).get(
                "MIGRATION_DATABASE_URL"
            )
            or ""
        ).strip()
    )
    if not url:
        raise SystemExit("MIGRATION_DATABASE_URL must be configured before seeding.")

    engine = create_migration_engine(url)
    try:
        with Session(engine) as session:
            workspace = session.execute(
                select(Workspace).where(Workspace.label == args.workspace_label)
            ).scalar_one_or_none()
            if workspace is None:
                raise SystemExit(
                    f"Workspace '{args.workspace_label}' not found. Run provision_demo first."
                )

            membership = session.execute(
                select(Membership)
                .where(
                    Membership.workspace_id == workspace.id,
                    Membership.active.is_(True),
                )
                .limit(1)
            ).scalar_one_or_none()
            actor_id = (
                membership.user_id
                if membership is not None
                else _det_uuid("seed-system-actor")
            )
            actor_name = (
                membership.display_name if membership is not None else "सिस्टम इनटेक डेस्क"
            )
            stats = seed_workspace(
                session,
                workspace_id=workspace.id,
                actor_id=actor_id,
                actor_name=actor_name,
                now=datetime.now(UTC),
            )
            print(json.dumps({"status": "seeded", **stats}))
            return 0
    finally:
        engine.dispose()


if __name__ == "__main__":
    raise SystemExit(main())
