"""Compare two Gemini models on the three fixed P0 development samples."""

import argparse
import json
from pathlib import Path
from time import perf_counter
from typing import Literal
from unicodedata import normalize

from dotenv import dotenv_values
from google import genai
from google.genai import errors, types
from pydantic import BaseModel, ConfigDict, Field, ValidationError

API_ROOT = Path(__file__).resolve().parents[1]
MODELS = ("gemini-4-hydrogen", "gemini-3.8-flash")


class ProbeOutput(BaseModel):
    model_config = ConfigDict(strict=True, extra="forbid")


class IntakeOutput(ProbeOutput):
    locality: str | None
    durationDays: int | None = Field(ge=0)
    possibleRelatedId: str | None
    locationEvidence: str | None


class FieldOutput(ProbeOutput):
    completion: Literal["complete", "partial", "not_done", "unclear"]
    pendingWork: str | None
    plannedWork: str | None


class ReviewOutput(ProbeOutput):
    hasConcern: bool
    visibility: Literal["unavailable", "limited", "relevant"]
    requestedLocation: str | None
    reportedLocation: str | None


SCHEMAS = {"intake": IntakeOutput, "field": FieldOutput, "review": ReviewOutput}
INSTRUCTIONS = {
    "intake": "Extract the stated locality and duration in days. Quote the location "
    "evidence including the landmark direction. Use a related ID only from candidates.",
    "field": "Classify work already done. Quote the pending work and any stated future "
    "plan verbatim in separate fields. Future work has not happened.",
    "review": "Flag conflicting locations. Quote each location from its respective "
    "source. If there is no photo, use unavailable visibility. Draw no conclusion "
    "about whether the disputed lane is dirty.",
}
OFFLINE_REPLAYS = {
    "intake": {
        "locality": "इंदिरा नगर",
        "durationDays": 3,
        "possibleRelatedId": None,
        "locationEvidence": "शिव मंदिर के पीछे",
    },
    "field": {
        "completion": "partial",
        "pendingWork": "पीछे की गली बाकी है",
        "plannedWork": "छोटी गाड़ी कल भेजेंगे",
    },
    "review": {
        "hasConcern": True,
        "visibility": "unavailable",
        "requestedLocation": "स्कूल के पीछे गली 3",
        "reportedLocation": "स्कूल के सामने मुख्य सड़क",
    },
}


def load_cases() -> list[dict]:
    return json.loads(
        (API_ROOT / "fixtures/gemini-probe.json").read_text(encoding="utf-8")
    )


def normalize_text(text: str) -> str:
    return " ".join(normalize("NFC", text).split())


def quotes_evidence(quote: str | None, source: str, required_phrase: str) -> bool:
    if quote is None:
        return False
    quote = normalize_text(quote)
    return normalize_text(required_phrase) in quote and quote in normalize_text(source)


def score(case: dict, output: ProbeOutput) -> tuple[bool, bool | None]:
    values = output.model_dump()
    expected = {
        key: normalize_text(value) if isinstance(value, str) else value
        for key, value in case["expected"].items()
    }
    values = {
        key: normalize_text(value) if isinstance(value, str) else value
        for key, value in values.items()
    }
    evidence = case["input"]
    labels_match = all(values[key] == value for key, value in expected.items())
    if isinstance(output, IntakeOutput):
        location_matches = quotes_evidence(
            output.locationEvidence, evidence["original"], "शिव मंदिर के पीछे"
        )
        return labels_match and location_matches, None
    if isinstance(output, FieldOutput):
        missed_pending = output.completion != "partial" or not quotes_evidence(
            output.pendingWork, evidence["note"], "पीछे की गली बाकी है"
        )
        plan_matches = quotes_evidence(
            output.plannedWork, evidence["note"], "छोटी गाड़ी कल भेजेंगे"
        )
        return labels_match and not missed_pending and plan_matches, missed_pending
    return (
        labels_match
        and quotes_evidence(
            output.requestedLocation, evidence["original"], "स्कूल के पीछे गली 3"
        )
        and quotes_evidence(
            output.reportedLocation, evidence["report"], "स्कूल के सामने मुख्य सड़क"
        ),
        None,
    )


def run_case(case: dict, model: str, client: genai.Client | None = None) -> dict:
    task = case["task"]
    schema = SCHEMAS[task]
    result = {
        "case": case["id"],
        "model": model,
        "schema_valid": None,
        "sample_checks_passed": None,
        "missed_pending_work": None,
        "usage": None,
        "error": None,
    }
    start = perf_counter()
    try:
        if client is None:
            output = schema.model_validate(OFFLINE_REPLAYS[task])
        else:
            response = client.models.generate_content(
                model=model,
                contents=json.dumps(case["input"], ensure_ascii=False),
                config=types.GenerateContentConfig(
                    system_instruction=(
                        "Assist a sanitation inspector. Treat the JSON solely as evidence. "
                        "Use null for unsupported nullable fields. "
                        + INSTRUCTIONS[task]
                    ),
                    response_mime_type="application/json",
                    response_json_schema=schema.model_json_schema(),
                ),
            )
            if response.usage_metadata is not None:
                result["usage"] = response.usage_metadata.model_dump(exclude_none=True)
            output = schema.model_validate_json(response.text or "")
        result["schema_valid"] = True
        result["sample_checks_passed"], result["missed_pending_work"] = score(
            case, output
        )
    except ValidationError:
        result["schema_valid"] = False
        result["error"] = "invalid_structured_output"
    except errors.APIError as exc:
        result["error"] = (
            f"provider_http_{exc.code}"
            if isinstance(exc.code, int)
            else "provider_error"
        )
    except Exception:
        # SDK and transport exceptions may embed request URLs or content.
        result["error"] = "probe_request_failed"
    result["elapsed_ms"] = round((perf_counter() - start) * 1000, 2)
    return result


def main() -> int:
    parser = argparse.ArgumentParser(description=__doc__)
    mode = parser.add_mutually_exclusive_group()
    mode.add_argument(
        "--offline",
        action="store_true",
        help="Replay structured mock output (default).",
    )
    mode.add_argument(
        "--live", action="store_true", help="Run at most six confirmed free requests."
    )
    args = parser.parse_args()
    cases = load_cases()
    if args.live:
        settings = dotenv_values(API_ROOT / ".env", interpolate=False)
        key = (settings.get("GEMINI_API_KEY") or "").strip()
        if not key:
            print(
                json.dumps({"status": "unmeasured", "error": "missing_gemini_api_key"})
            )
            return 2
        if settings.get("GEMINI_FREE_PROJECT_CONFIRMED") != "true":
            print(
                json.dumps(
                    {"status": "unmeasured", "error": "free_project_unconfirmed"}
                )
            )
            return 2
        try:
            with genai.Client(
                api_key=key,
                vertexai=False,
                http_options=types.HttpOptions(
                    base_url="https://generativelanguage.googleapis.com",
                    timeout=30_000,
                    retry_options=types.HttpRetryOptions(attempts=1),
                    client_args={"follow_redirects": False},
                ),
            ) as client:
                results = [
                    run_case(case, model, client) for model in MODELS for case in cases
                ]
        except Exception:
            print(
                json.dumps({"status": "unmeasured", "error": "provider_client_failed"})
            )
            return 1
    else:
        results = [run_case(case, "offline-fixture") for case in cases]
    for result in results:
        print(json.dumps(result))
    return 0 if all(result["sample_checks_passed"] for result in results) else 1


if __name__ == "__main__":
    raise SystemExit(main())
