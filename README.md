# सफाई साथी · Safai Saathi

**Hindi-first, evidence-grounded AI workflow assistant for municipal sanitation grievance resolution (fictional Lucknow demonstration).**

- **Live Web App**: https://safai-saathi-web.vercel.app
- **Live API Health**: https://safai-saathi-api.vercel.app/health
- **Evaluation Report**: [docs/EVALUATION.md](docs/EVALUATION.md)

Safai Saathi helps ward sanitation inspectors (**सफाई निरीक्षक**) prevent premature grievance closures when field crews clean a main road while leaving an inner residential lane pending. Officers decide every workflow transition; Gemini AI drafts structured extractions, field summaries, and review warnings strictly bounded by verbatim evidence quotations.

> **Demo Access**: Sign in at [safai-saathi-web.vercel.app/login](https://safai-saathi-web.vercel.app/login) using the demo inspector credentials provided separately for evaluation (`inspector@safai-saathi.example`), or provision local test accounts with [`provision_demo.py`](apps/api/scripts/provision_demo.py). Passwords and secrets are never committed to Git. All data in the application is fictional (synthetic).

---

## Problem Research & Domain Context

- **Service failure mode**: Door-to-door primary waste collection complaints frequently arise inside narrow residential lanes behind landmarks (temples, water tanks, schools), whereas collection vehicles may cover only the adjoining main road.
- **Lucknow municipal grievance context**:
  - Lucknow Municipal Corporation's integrated complaint system tracks intake across phone, WhatsApp, and web portals with docket assignment, control-room verification, and citizen feedback tracking ([LMC Integrated Complaint System, p. 60](https://lmc.up.nic.in/pdf/Sampati_Kar_Niyamawali.pdf#page=60)).
  - Under the Uttar Pradesh urban citizen charter, missed primary household waste collection is assigned to the ward sanitation inspector with a **24-hour resolution target** ([UP Urban Development Citizen Charter, Row 1](https://urbandevelopment.up.nic.in/assets/pdfs/citizen_charter.pdf)).
  - An April 2025 Lucknow mayoral inspection documented complaints marked closed on paper despite uncollected waste ([Times of India, Apr 2025](https://timesofindia.indiatimes.com/city/lucknow/lmcs-inspection-shows-how-plaints-resolved-only-on-paper/articleshow/120215249.cms)), while an April 2026 staffing disruption produced over 2,600 garbage complaints in two days ([Times of India, Apr 2026](https://timesofindia.indiatimes.com/city/lucknow/garbage-complaints-surge-on-lmc-helpline/articleshow/130188228.cms)).
  - Evidence design—photographic proof, explicit comments, bounded rejection reasons, and citizen reopening—draws from the national municipal manual ([Swachhata Engineer 2.0 Manual](https://www.swachh.city/assets/files/Swachhata-Engineer2.0-User-Manual_V2.1.pdf)).
- **Why Hindi-first mobile UX**: Ward sanitation inspectors operate on Android phones in the field. Bundling Noto Sans Devanagari locally, enforcing 48 px touch targets, preserving full Hindi directional qualifiers (e.g., `मंदिर के पीछे वाली गली`), and keeping 24-hour IST deadlines visible reduces friction at 360 px mobile widths.
- **Boundary**: Safai Saathi's multi-stage review loop, return step, and AI assistance are **our proposed product workflow** inspired by public municipal procedures. We claim no official affiliation, integration, deployment, or endorsement by Lucknow Municipal Corporation or the Government of Uttar Pradesh.

---

## Product Walkthrough

### Priority Dashboard & Stages
1. **Prioritized Queue (`/cases`)**: Pending complaints sort deterministically—overdue (`समय पार`), due within 2 hours (`2 घंटे में देय`), and remaining pending—with stable tie-breaking and status filters.
2. **Stage 1 — Complaint Verification (`NEW` / `WAITING`)**: Shows original resident text separately from officer-confirmed locality, landmark, and issue. Officers can verify to `FIELD`, request missing details (`WAITING`), or reject with a reason code.
3. **Stage 2 — Field Reporting (`FIELD`)**: Records crew field observations, officer-confirmed summary, completion status (`complete`, `partial`, or `unknown`), mandatory remaining work when incomplete, and a private uploaded photograph (compressed client-side up to 2 MB, EXIF-stripped server-side).
4. **Stage 3 — Resolution Review (`REVIEW`) & Reopening (`RESOLVED`)**: Side-by-side comparison of resident words, field attempt(s), and private evidence photos. Incomplete or photo-less reports cannot be approved (`422 incomplete_report_cannot_approve`). Officers return incomplete work to `FIELD` with clear instructions, approve verified work with human attestation (`RESOLVED`), or reopen disputed cases (`REOPEN`) while preserving original 24-hour `due_at` deadlines and full immutable report/audit history.

### Reviewer Incomplete-Work Walkthrough (5 Minutes)
1. Sign in at `/login` and click **`+ नया अभ्यास केस जोड़ें`** on `/cases` to clone a fresh practice case (`POST /v1/demo/cases`, preserving seeded reference case `SS-104`).
2. **Verify (Stage 1)**: Click **`AI से शिकायत समझें`**, inspect the extracted landmark (`हनुमान मंदिर के पीछे वाली गली`), verbatim quote, and missing-field flags, click **`सुझाव फॉर्म में भरें`**, confirm the checkbox, and submit (**`NEW` → `FIELD`**).
3. **Partial Field Report (Attempt 1)**: Select staged sample **`नमूना 1: आधा काम (गली बाकी)`** (`partial-lane.jpg`), enter a note such as `"मेन रोड साफ़ कर दी है, पर मंदिर के पीछे वाली गली बाकी है और कल छोटी गाड़ी जाएगी।"`, click **`AI से रिपोर्ट तैयार करें`**, verify status stays `आंशिक पूरा`, and submit (**`FIELD` → `REVIEW`**).
4. **AI Concern & Return**: In `REVIEW`, observe that **`1. निस्तारण स्वीकृत करें`** is blocked while incomplete. Click **`AI से समाधान की समीक्षा करें`**—LangGraph analyzes the complaint, report, and `partial-lane.jpg` from private Storage, flags the corner garbage bags and inner-lane gap, and pre-fills return instructions. Submit **`फिर से काम के लिए भेजें`** (**`REVIEW` → `FIELD`**).
5. **Final Cleanup & Approval (Attempt 2)**: Back in `FIELD` (with prior return instructions shown), upload **`नमूना 2: पूरा काम (गली साफ़)`** (`clean-lane.jpg`), confirm completed back-lane cleaning, submit to `REVIEW`, run AI review if desired, attest completion, and approve (**`REVIEW` → `RESOLVED`**). Both report attempts, both private photos, and full AI provenance persist across reload.

---

## Screenshots

| Prioritized Hindi Dashboard (`1280px`) | Stage 1 Verification & AI Extract (`1280px`) |
| :---: | :---: |
| [![Prioritized Hindi Dashboard](docs/screenshots/dashboard-desktop.png)](docs/screenshots/dashboard-desktop.png) | [![Stage 1 Intake AI](docs/screenshots/stage1-intake-ai-desktop.png)](docs/screenshots/stage1-intake-ai-desktop.png) |

| Stage 2 Mobile Field AI (`390px`) | Stage 3 Multimodal Review Concern (`1280px`) | Completed Multi-Attempt History (`1280px`) |
| :---: | :---: | :---: |
| [![Stage 2 Field AI Mobile](docs/screenshots/stage2-field-ai-mobile.png)](docs/screenshots/stage2-field-ai-mobile.png) | [![Stage 3 Review AI Concern](docs/screenshots/stage3-review-concern-desktop.png)](docs/screenshots/stage3-review-concern-desktop.png) | [![Completed Multi-Attempt History](docs/screenshots/resolved-history-desktop.png)](docs/screenshots/resolved-history-desktop.png) |

---

## AI Functionality & Evidence Grounding

AI outputs are strictly advisory (`AI सुझाव`) and **never mutate workflow state**. Every stage enforces strict Pydantic schemas (`strict=True`, `extra="forbid"`), `<untrusted_data>` prompt-injection wrappers, and server-side grounding validators ([grounding.py](apps/api/app/ai/grounding.py)):

| Stage | Inputs | Task & Structured Output | Deterministic Grounding & Safeguards | Officer Control & Fallback |
| :--- | :--- | :--- | :--- | :--- |
| **1. Intake** (`intake-v1`) | Resident `original_text`, `ADD_INFO` events, top 4 same-workspace candidates | `IntakeAssistOutput` (locality, landmark, issue, `durationDays`, `missingFields`, `possibleRelatedId`, verbatim quotes) | Verbatim NFC substring check per claimed source; rejects dropped directional qualifiers (`के पीछे`/`के सामने`/`के पास`); rejects invented candidate IDs | Officer inspects, accepts, edits, or records `overrideReason`; manual verification always available |
| **2. Field** (`field-v1`) | Resident text, verified location, prior `RETURN` instructions, officer `draftNote` | `FieldAssistOutput` (Hindi summary, completion, `remainingWork`, next action, field quotes) | Quotes validated strictly against `field_note` (never resident complaint); forces `partial`/`unknown` on pending/future/dispatch markers | Bound server-side via `originalNote` SHA-256 on `SUBMIT_REPORT`; unsent draft preserved on error |
| **3. Review** (`review-v1`) | Snapshot + latest immutable report + allowlisted evidence photo bytes | Conditional LangGraph (`StateGraph`) → `ReviewAssistOutput` (concern flag, route, photo visibility, visual note, contradictions, limitations, message draft) | Zero mutation tools in graph; missing/unapproved photos forced `photoVisibility="unavailable"`; incomplete status blocks `no_concern` & closure draft | Approving over an accepted concern requires explicit `overrideReason` (`422` otherwise) |

### Conditional LangGraph Review Pipeline
Defined in [`apps/api/app/ai/review_graph.py`](apps/api/app/ai/review_graph.py):
1. `load_snapshot` checks report and allowlisted image availability before branching (`route_after_snapshot`):
   - No report → `handle_missing_report` → `END` (`insufficient_evidence`, zero Gemini calls)
   - Allowlisted demonstration photo present → `analyze_multimodal`
   - Missing or arbitrary non-allowlisted photo → `analyze_text_only`
2. `reconcile_and_validate` validates source quotes, incomplete-work contradictions, and photographic limitations, then routes (`route_after_reconcile`) to `finalize_concern`, `finalize_insufficient`, `finalize_no_concern`, or `finalize_error`.

---

## Architecture & Workflow State Machine

```mermaid
flowchart TD
  U["Sanitation Inspector (Hindi Mobile/Desktop Browser)"] --> W["Next.js 16 App Router (apps/web)"]
  W --> SAuth["Supabase Auth (Email/Password JWT)"]
  W --> API["FastAPI Backend (apps/api)"]
  API --> JWT["ES256 JWKS Verification + Workspace Scoping"]
  JWT --> WF["Transactional Workflow Service (SELECT FOR UPDATE + Events)"]
  WF --> PG["Supabase PostgreSQL 17 (Transaction Pooler 6543 / NullPool)"]
  API --> Ev["Evidence Service (Pillow Decode, EXIF Strip, SHA-256)"]
  Ev --> Storage["Private Supabase Storage Bucket (evidence)"]
  API --> AI["Assist Service (Single-Flight Lock, PostgreSQL Cache & Limits)"]
  AI --> LG["Compiled Read-Only LangGraph Review Pipeline"]
  AI --> Pyd["Pydantic Strict Validation + Source Grounding"]
  LG --> Gemini["Google GenAI SDK (gemini-3.5-flash-lite, max 1 retry on 503)"]
```

```mermaid
stateDiagram-v2
  [*] --> NEW
  NEW --> FIELD : VERIFY (locality, landmark, issue)
  NEW --> WAITING : REQUEST_INFO (reason)
  WAITING --> NEW : ADD_INFO (details)
  NEW --> REJECTED : REJECT (code, explanation)
  FIELD --> REVIEW : SUBMIT_REPORT (note, summary, status, private photo)
  REVIEW --> FIELD : RETURN (reason, nextAction)
  REVIEW --> REJECTED : REJECT (code, explanation)
  REVIEW --> RESOLVED : APPROVE (complete report + photo + human attestation + message)
  RESOLVED --> FIELD : REOPEN (reason, disputedFeedback — preserves due_at)
```

---

## Key Technical Decisions

- **Next.js 16 + FastAPI separation**: Keeps React/Tailwind UI cleanly isolated from Python Pydantic workflow rules, Pillow image sanitization, PostgreSQL row locking, and Google GenAI / LangGraph orchestration, deploying cleanly as two ₹0 Vercel Hobby projects (`apps/web` and `apps/api`).
- **PostgreSQL transactional concurrency & append-only audit**: Row locking (`SELECT ... FOR UPDATE`), `expectedVersion` optimistic concurrency (`409` stale conflict), `requestId` idempotency, immutable `reports`, and `ai_runs` linkage on `events` prevent lost updates or silent retries.
- **Supabase Auth + Private Storage**: Asymmetric ES256 JWKS verification on FastAPI (`NullPool` + `prepare_threshold=None` for PgBouncer port `6543`); evidence photos upload/download exclusively through authenticated FastAPI routes using server-only Storage credentials.
- **Gemini 3.5 Flash Lite + Bounded Retry + Manual Fallback**: Chosen from P0V/P6 feasibility checks (15 RPM, 500 RPD free quota; `gemini-2.5-flash-lite` returned `404` and Hydrogen/3.8 Flash failed P0V checks). Uses 1 jittered retry (`0.6s–1.1s`) solely for transient `503`/`5xx` capacity errors, persisting every attempt in `ai_runs` for accurate RPM/daily accounting, while falling back cleanly to manual Hindi forms without wiping drafts.
- **No unnecessary infrastructure**: Avoided pgvector, Redis, message queues, and paid APM tools to stay strictly within ₹0 Hobby/Free limits while relying on deterministic locality/token ranking and PostgreSQL-backed caching (`ai_runs`).

---

## Evaluation Summary

Full metrics, failure examples, and reproduction details live in **[docs/EVALUATION.md](docs/EVALUATION.md)** using the sanitized fixture [docs/fixtures/eval-cases.json](docs/fixtures/eval-cases.json):

| Benchmark Phase | Model & Retry Setting | Availability / Attempts | Schema Valid | Strict Grounding Valid | Mean Latency (Succeeded) | Tokens (In / Out) | Notable Findings |
| :--- | :--- | :--- | :--- | :--- | :--- | :--- | :--- |
| **P5 Dev + Browser** | `gemini-3.5-flash-lite`, `attempts=1` | `7 / 12` (5× `503`) | `7 / 7` succeeded (`58.3%` total) | `7 / 7` succeeded | `3,757 ms` | `5,118 / 1,255` | Caught `F01`, `R03` contradiction, `partial-lane.jpg` corner bags; 5× `503` degraded cleanly to manual UX |
| **P6 Held-Out** (`S04`, `F04`, `R04`) | `gemini-3.5-flash-lite`, max 1 retry | `3 / 3` (1st attempt) | `3 / 3` (`100%`) | `3 / 3` (`100%`) | `2,181 ms` | `1,473 / 471` | Hinglish `S04`/`F04` extracted cleanly; `R04` (`photo=null`) had 0 text contradictions, routed `insufficient_evidence` due to missing photo |
| **P6 Browser (`SS-205`)** | `gemini-3.5-flash-lite`, max 1 retry | `2 / 2` post-fix (1st attempt) | `2 / 2` | `2 / 2` | `7,140 ms` | `2,295 / 539` | Observed 1 conservative false concern on `clean-lane.jpg` (`contradictions=[]`); pre-fix attempt hit `503` + `400` + `VARCHAR(64)` bug (fixed) |
| **P6 Hosted (`SS-207`)** | `gemini-3.5-flash-lite`, max 1 retry | `3 / 3` across `5` attempts | `3 / 3` | `3 / 3` | `4,138 ms` | `2,946 / 632` | Hosted Stage 2 & Stage 3 recovered on attempt 2 via bounded retry; verified end-to-end `RESOLVED` |

---

## Expected Impact *(Unmeasured)*

The measurements above evaluate technical validity on synthetic scenarios only. No field pilot, time-motion study, cost-savings study, or municipal operational trial has been conducted. Plausible but **unmeasured** operational hypotheses include:
- Reduced inspector reading effort when parsing noisy helpline text and isolating directional landmarks.
- More consistent completion summaries and explicit remaining-work documentation before field submission.
- Earlier detection of mismatches between main-road cleanups and pending inner-lane complaints.
- Clearer supervisory auditability across returns, photographic attempts, and AI overrides.

---

## Local Setup

### Prerequisites
- Node.js `24` (`npm.cmd` on Windows), Python `3.12` + `uv`, PostgreSQL (CI / isolated local test DB) or Supabase Free project, private Supabase Storage bucket named `evidence`, and an unbilled Google AI Studio project.

### 1. Environment Configuration
- Backend: copy `apps/api/.env.example` to `apps/api/.env` and fill `SUPABASE_URL`, `DATABASE_URL` (port `6543` transaction pooler), `MIGRATION_DATABASE_URL` (port `5432` session pooler), `SUPABASE_SECRET_KEY`, and `GEMINI_API_KEY`. Keep `TEST_DATABASE_URL=` blank and never point destructive tests at your demo database. Set `GEMINI_FREE_PROJECT_CONFIRMED=true` and `AI_ENABLED=true` only when testing live unbilled Gemini inference.
- Frontend: copy `apps/web/.env.example` to `apps/web/.env.local` and configure `NEXT_PUBLIC_API_URL=http://localhost:8000`, `NEXT_PUBLIC_SUPABASE_URL`, and `NEXT_PUBLIC_SUPABASE_PUBLISHABLE_KEY`.

### 2. Migrate, Provision Demo Account & Seed Synthetic Data
```powershell
cd apps/api
uv python install 3.12
uv sync --frozen
uv run alembic upgrade head
uv run python -m scripts.provision_demo --email inspector@safai-saathi.example --role inspector
uv run python -m scripts.seed_demo
```
*(Set `DEMO_USER_PASSWORD` in environment or enter at the prompt; never commit passwords or `.env` files.)*

### 3. Run Servers & Automated Checks
```powershell
# Terminal 1 — FastAPI API (http://localhost:8000/health)
cd apps/api
uv run uvicorn app.main:app --port 8000

# Terminal 2 — Next.js Frontend (http://localhost:3000)
cd apps/web
npm.cmd run dev
```

```powershell
# Verification commands (zero live Gemini calls)
cd apps/api
uv run ruff check .
uv run ruff format --check .
uv run pytest -m "not integration and not live"
uv run python -m scripts.probe --offline

cd ../web
npm.cmd run check
npm.cmd run build
npm.cmd run test:e2e
```

---

## Security & Known Limitations

- **Fictional data only**: All seeded residents, localities, and staged sample images (`partial-lane.jpg`, `clean-lane.jpg`) are synthetic demonstration fixtures.
- **Staged-photo privacy allowlist**: Multimodal image inference runs server-side **only** for SHA-256-allowlisted demonstration images. Arbitrary inspector-uploaded images remain in private Storage and undergo **text-only** review (`photoVisibility="unavailable"`).
- **Photographic evidence boundaries**: A clean photograph alone never establishes exact street location or full-lane service delivery; deterministic rules enforce missing-work holds and human attestation.
- **Upstream Gemini preview variability & false concerns**: Free-tier `gemini-3.5-flash-lite` exhibits occasional `503` drops (mitigated by 1 bounded retry and manual fallback); Stage 3 can conservatively flag a concern even on completed work (`SS-205`), handled via explicit inspector `overrideReason`.
- **Small evaluation corpus**: Evaluation rests on 8 synthetic text cases (`dev` + `heldout`) and 2 staged sample photographs; general accuracy across arbitrary real municipal datasets is unmeasured.
- **Database role & signup boundaries**: Backend runtime uses the Supabase transaction pooler with table-owner privileges, so tenant isolation is enforced via server-side `workspace_id` filtering rather than runtime PostgreSQL RLS. Public email signup (`disable_signup`) is currently `false` on the Supabase Auth project, while `safai_saathi.memberships` enforces `403 membership_not_provisioned` against unprovisioned accounts.
- **Free-tier limits & message delivery**: Production enforces workspace RPM (`12`) and daily (`50`) limits in PostgreSQL `ai_runs`. Approved citizen resolution messages are stored in the audit record and **not** sent over real SMS/WhatsApp.
