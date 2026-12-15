# Safai Saathi — AI Evaluation & Reliability Report

This report documents the empirical evaluation, grounding checks, failure analysis, and operational boundaries of the AI assistance layer in Safai Saathi. All figures reflect directly observed test runs and live free-tier evaluations on fictional Lucknow missed-pickup cases. No operational municipal impact is claimed from synthetic evaluation results.

---

## 1. Architecture & Versions Under Test

- **Selected Model**: `gemini-3.5-flash-lite` via `google-genai` SDK (`temperature=0.0`, strict JSON Schema mode).
- **Prompt Versions**: `intake-v1`, `field-v1`, `review-v1` (wrapping all resident text, additional info, field notes, and return instructions inside `<untrusted_data>` delimiters).
- **Pydantic Contracts**: `IntakeAssistOutput`, `FieldAssistOutput`, `ReviewAssistOutput` (`strict=True`, `extra="forbid"`).
- **Orchestration**: Compiled read-only LangGraph `StateGraph` (`app/ai/review_graph.py`) for Stage 3 (`REVIEW`) with zero workflow-mutation tools (`load_snapshot` → `handle_missing_report` | `analyze_text_only` | `analyze_multimodal` → `reconcile_and_validate` → `finalize_concern` | `finalize_insufficient` | `finalize_no_concern` | `finalize_error`).

---

## 2. Evaluation Methodology & Split Hygiene

1. **Offline Deterministic Suite (`pytest -m "not integration and not live"`)**: Uses mocked `GeminiAdapter` stubs across 45 backend tests (`11` AI-specific tests) plus PostgreSQL integration checks (`test_integration_db.py`) verifying schema strictness, verbatim quote grounding, landmark-qualifier preservation, hallucinated duplicate ID rejection, incomplete/planned/dispatch-only work detection, contradiction guards, prompt-injection delimiters, cross-workspace `404` isolation, `aiRunId` field-note fingerprint binding, persistent RPM/RPD counters, cache isolation, bounded retry accounting, and manual `AI_ENABLED=false` continuation.
2. **Development Evaluation & P5 Browser Testing (Strict 12-call cap, retries disabled)**: Evaluated development split (`S01`, `S03`, `F01`, `R01`, `R03`) and live browser workflows (`SS-101`, `SS-206`) with `MAX_TRANSIENT_RETRIES = 0`.
3. **Model Verification & Bounded 1-Retry Investigation (P6)**: Tested `gemini-2.5-flash-lite` and `gemini-3.5-flash-lite` on unbilled credentials, then enabled at most **1 jittered retry** (`0.6s–1.1s`) strictly for transient `503`/`5xx`/transport failures within the overall request deadline, persisting every attempt in PostgreSQL `ai_runs` so rate limits account for retries. Never retries `400`/`401`/`403`/`404`, `429` quota errors, or schema validation errors.
4. **Held-Out Evaluation (`S04`, `F04`, `R04`)**: Executed once **after** freezing prompts and grounding code, without prompt tuning afterwards. Failed provider attempts are never excluded from denominators.

---

## 3. Empirical Results

### 3.1 Model Selection Evidence
- **P0V probe** eliminated `gemini-4-hydrogen` and `gemini-3.8-flash` (failed 3/3 requests; capped at 20 RPD) while `gemini-3.5-flash-lite` completed 3/3 structured outputs (15 RPM / 500 RPD quota on this unbilled project).
- **P6 check**: calling `gemini-2.5-flash-lite` on dev `F01` returned HTTP `404 ClientError` (not active on the project despite appearing in `models.list()`). Consequently, `gemini-3.5-flash-lite` was retained with 1 bounded transient retry.

### 3.2 P5 Development & Browser Baseline (`attempts=1`, zero retries)
- **Live Gemini requests**: `12` attempted (`5` dev eval + `7` browser walkthrough).
- **Provider reliability**: `7 / 12` succeeded (`58.3%`); `5 / 12` failed with upstream `ServerError code=503 UNAVAILABLE` (`R01`, 2× `SS-206` field assist, 2× `SS-206` attempt-2 clean review). Zero crashes; all 5 failures routed cleanly to Hindi manual continuation while preserving drafts.
- **Succeeded cases (7 / 7)**:
  - **Schema validity**: `7 / 7` (`100%` of HTTP 200 responses; `58.3%` of all attempts).
  - **Strict grounding validity**: `7 / 7` (`100%` of HTTP 200 responses).
  - **Mean latency (7 succeeded)**: `3,757 ms` (range `1,723–5,138 ms`).
  - **Token usage (7 succeeded)**: `5,118` input / `1,255` output tokens.
  - **Partial-work detection**: `F01` (`completion="partial"`), `R03` (caught internal contradiction `"आखिरी दो घरों से कल कूड़ा उठाना बाकी है"`), and `SS-206` v3 multimodal review on `partial-lane.jpg` (identified black garbage bags near corner, flagged inner-lane uncertainty, blocked approval, recorded AI provenance on `RETURN`).

### 3.3 P6 Frozen Held-Out Results (`S04`, `F04`, `R04`, bounded 1-retry enabled)

| Case | Split | Task | First-Attempt | Retries | Schema & Grounding | Latency (ms) | Tokens (In / Out) | Observed Behavior |
| :--- | :--- | :--- | :--- | :--- | :--- | :--- | :--- | :--- |
| `S04` | heldout | `intake` | Yes | 0 | Valid / Valid | 2,019 | 374 / 77 | Extracted Hinglish `"Aliganj"`, `durationDays=4`, `possibleRelatedId=null`, verbatim quote |
| `F04` | heldout | `field` | Yes | 0 | Valid / Valid | 3,055 | 431 / 186 | Hinglish partial-completion (`"last 3 ghar abhi baaki hain"`) → Hindi `"partial"`, remaining work preserved |
| `R04` | heldout | `review` | Yes | 0 | Valid / Valid | 1,468 | 668 / 208 | Model found `contradictions=[]`, `reportedCompletion="complete"`, `photoVisibility="unavailable"`; graph safety rule routed `"insufficient_evidence"` due to `photo=null` |

- **Held-Out Totals**: `3 / 3` first-attempt success (`3` total attempts), `3 / 3` schema & grounding valid, `1,473` input / `471` output tokens, mean latency `2,181 ms`.

### 3.4 P6 Real Browser Reliability & Clean-Lane Multimodal Verification (`SS-205`)
- **Initial pre-fix failure (counted honestly)**: Field AI triggered `503` on attempt 1, `400 ClientError` on attempt 2, and exposed a PostgreSQL `VARCHAR(64)` overflow (`StringDataRightTruncation`) on `:retry-1` hash suffixes (`500`). Fixed by hashing retry suffixes (`compute_input_hash`) to 64 hex chars before running verification again.
- **Post-fix `SS-205` browser verification**:
  - **Stage 2 Field AI**: Succeeded on first attempt (`5,430 ms`, `469 / 198` tokens), produced verified complete Hindi summary and verbatim field quote, accepted & attached as provenance.
  - **Stage 3 Clean-Lane Multimodal (`clean-lane.jpg`)**: Succeeded on first attempt (`8,850 ms`, `1,826 / 341` tokens). Correctly visually identified the clean lane (`visualObservation`) and appended photographic limitation notice (`"फ़ोटो अकेले सटीक स्थान या पूरी गली की सफ़ाई साबित नहीं करती।"`), while conservatively flagging `hasConcern=true` despite `contradictions=[]`. Officer reviewed the photo in person, supplied explicit `overrideReason`, and completed `APPROVE` → `RESOLVED`.

### 3.5 Hosted Production Verification (`SS-207`, Vercel Hobby)
Verified in incognito Chromium against live production (`https://safai-saathi-web.vercel.app` & `https://safai-saathi-api.vercel.app`) across a full fresh cloned case (`SS-207` → `RESOLVED`):
- **Stage 1 (`intake`, v1)**: `attemptsMade=1`, `status="ok"`, `8,763 ms`, `700 / 81` tokens, full qualifier `"मंदिर के पीछे वाली गली"` preserved.
- **Stage 2 (`field`, v2, `clean-lane.jpg`)**: Attempt 1 transient error recovered on Attempt 2 (`attemptsMade=2`, `status="ok"`, `956 ms`, `466 / 154` tokens, `completion="complete"`, both attempts persisted in `ai_runs`).
- **Stage 3 (`review`, v3, `clean-lane.jpg` multimodal)**: Attempt 1 transient error recovered on Attempt 2 (`attemptsMade=2`, `status="ok"`, `2,695 ms`, `1,780 / 397` tokens, `route="no_concern"`, `hasConcern=false`, citizen draft applied → `APPROVE` → `RESOLVED`).
- **Hosted totals**: `3 / 3` AI operations succeeded (`1 / 3` first-attempt, `2 / 3` recovered via bounded 1-retry; `5` total provider attempts, `2,946` input / `632` output tokens on succeeded calls). Across all P6 checks (model check + held-out + local browser + hosted verification), total provider usage was `14 / 20` authorized attempts.

---

## 4. Failure Modes & Known Limitations

1. **Upstream Preview Capacity Drops (`HTTP 503`)**: `gemini-3.5-flash-lite` free tier experiences periodic `503 UNAVAILABLE` spikes. Bounded 1-retry recovers transient single-call glitches within execution deadlines, while persistent outages degrade gracefully to manual Hindi forms without losing inspector drafts.
2. **Conservative False Concerns on Clean Completion (`REVIEW`)**: Under strict grounding caution rules, Stage 3 may mark `hasConcern=true` even when no textual or visual contradiction exists (`SS-205` `clean-lane.jpg`). The UI surfaces an explicit `overrideReason` provenance field so human inspectors remain final decision-makers.
3. **Staged Photo Allowlist Privacy Restriction**: Multimodal image inference runs server-side **only** when uploaded evidence matches SHA-256 hashes of server-allowlisted demonstration images (`partial-lane.jpg`, `clean-lane.jpg`). Arbitrary user-uploaded photos stay in private Supabase Storage and undergo text-only AI review (`photoVisibility="unavailable"`). Do not broaden this allowlist without an explicit privacy and PII review.
4. **Runtime Database Role Boundary**: The serverless API connects through the Supabase transaction pooler (`port 6543`) while migrations use the session pooler (`port 5432`). Because shared Supabase demo credentials carry table-owner privileges, tenant isolation is enforced in application queries (`workspace_id` scoping), not runtime PostgreSQL RLS.
5. **Authentication Gateway Setting**: Public email signup in Supabase Auth (`disable_signup`) was observed as `false`, though unprovisioned accounts receive `403 membership_not_provisioned` because workspace memberships require explicit server-side provisioning.

---

## 5. Reproduction & ₹0 Guardrails

- **Sanitized evaluation fixture**: Public evaluation inputs and expectations for the evaluated cases (`S01`, `S03`, `S04`, `F01`, `F04`, `R01`, `R03`, `R04`) are published in [docs/fixtures/eval-cases.json](fixtures/eval-cases.json) alongside probe fixtures in [apps/api/fixtures/gemini-probe.json](../apps/api/fixtures/gemini-probe.json) and staged images in [apps/api/fixtures/samples/](../apps/api/fixtures/samples/).
- **Offline automated checks** (zero live Gemini calls, zero cost):
  ```powershell
  cd apps/api
  uv run ruff check .
  uv run ruff format --check .
  uv run pytest -m "not integration and not live"
  uv run python -m scripts.probe --offline
  ```
  ```powershell
  cd apps/web
  npm.cmd run check
  npm.cmd run build
  npm.cmd run test:e2e
  ```
- **Opt-in live probe** (only with an unbilled API key and `GEMINI_FREE_PROJECT_CONFIRMED=true` in ignored `apps/api/.env`):
  ```powershell
  cd apps/api
  uv run python -m scripts.probe --live
  ```
- **Cost & billing**: All evaluations run strictly on Google AI Studio free tier (`GEMINI_FREE_PROJECT_CONFIRMED=true`), Supabase free tier, and Vercel Hobby. Billing remains disabled and no paid inference or paid add-ons are used.
