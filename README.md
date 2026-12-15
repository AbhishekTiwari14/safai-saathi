<div align="center">

# सफाई साथी · Safai Saathi

**AI-assisted grievance resolution for municipal field officers**

*From citizen complaints to evidence-backed resolution.*

<p>
  <img src="https://img.shields.io/badge/Next.js-16-065f46?style=flat-square&logo=nextdotjs&logoColor=white" alt="Next.js 16" />
  <img src="https://img.shields.io/badge/FastAPI-Python%203.12-0f766e?style=flat-square&logo=fastapi&logoColor=white" alt="FastAPI" />
  <img src="https://img.shields.io/badge/Gemini-3.5%20Flash%20Lite-047857?style=flat-square&logo=googlegemini&logoColor=white" alt="Gemini 3.5 Flash Lite" />
  <img src="https://img.shields.io/badge/LangGraph-Conditional%20Review-115e59?style=flat-square" alt="LangGraph" />
  <img src="https://img.shields.io/badge/Supabase-Auth%20%C2%B7%20Postgres%20%C2%B7%20Storage-0d9488?style=flat-square&logo=supabase&logoColor=white" alt="Supabase" />
  <a href="https://github.com/AbhishekTiwari14/safai-saathi/actions/workflows/ci.yml">
    <img src="https://github.com/AbhishekTiwari14/safai-saathi/actions/workflows/ci.yml/badge.svg" alt="GitHub Actions CI" />
  </a>
</p>

<p>
  <a href="https://safai-saathi-web.vercel.app">
    <img src="https://img.shields.io/badge/Live%20Application-safai--saathi--web.vercel.app-065f46?style=for-the-badge" alt="Open Live Application" />
  </a>
  &nbsp;
  <a href="https://youtu.be/DBRss0zffG4">
    <img src="https://img.shields.io/badge/Watch%20Demo%20Video-3%3A29%20YouTube-0f766e?style=for-the-badge&logo=youtube&logoColor=white" alt="Watch Demo Video (3:29)" />
  </a>
</p>

<a href="https://youtu.be/DBRss0zffG4">
  <img src="https://img.youtube.com/vi/DBRss0zffG4/hqdefault.jpg" alt="Watch Safai Saathi end-to-end demo video (3:29)" width="540" />
</a>

<p><sub>Click thumbnail to watch the recorded walkthrough (<strong>3:29</strong>) on YouTube · Live API health: <a href="https://safai-saathi-api.vercel.app/health">safai-saathi-api.vercel.app/health</a></sub></p>

</div>

> **Reviewer Access**: Open [safai-saathi-web.vercel.app/login](https://safai-saathi-web.vercel.app/login) and sign in with the demo inspector account **`inspector@safai-saathi.example`** (password supplied privately with the assignment submission; never published in Git). All resident names, dockets, localities, and sample photos are synthetic fictional data.

---

## Project Highlights

| Metric | Measured Scope & Meaning |
| :--- | :--- |
| **3** AI-assisted stages | Intake extraction, field report drafting, and conditional LangGraph multimodal review |
| **54** automated local tests | `45` backend (`ruff` + `pytest` offline), `6` frontend unit (`vitest`), `3` Playwright E2E + CI PostgreSQL integration |
| **3 / 3** held-out checks passed | Strict Pydantic schema and source-quote grounding on `S04`, `F04`, `R04` *(small sample; not general accuracy)* |
| **₹0** expenditure | Deployed on Vercel Hobby, Supabase Free, and Google AI Studio free tier with zero paid services |

---

## Contents

- [Product Preview](#product-preview)
- [Problem and Research](#problem-and-research)
- [Product Workflow](#product-workflow)
- [AI Engineering](#ai-engineering)
- [Architecture](#architecture)
- [Evaluation](#evaluation)
- [Expected Impact](#expected-impact)
- [Local Development](#local-development)
- [Security and Limitations](#security-and-limitations)

---

## Product Preview

Safai Saathi puts a ward sanitation inspector (**सफाई निरीक्षक**) in full control of missed door-to-door garbage pickup grievances. Overdue cases appear at the top of the queue, incomplete work cannot be approved on paper, and Gemini AI remains strictly advisory with verbatim Hindi evidence quotes.

<div align="center">
  <a href="docs/screenshots/dashboard-desktop.png">
    <img src="docs/screenshots/dashboard-desktop.png" alt="Prioritized Hindi grievance dashboard showing overdue and pending complaints in Lucknow" width="760" />
  </a>
  <p><sub>Prioritized Hindi queue on <code>/cases</code> — overdue cases sorted first, remaining 24-hour IST deadlines, status filters, and fresh practice-case creation.</sub></p>
</div>

---

## Problem and Research

- **Core operational failure**: Residents in dense residential lanes behind temples, water tanks, or schools frequently report missed door-to-door collection even when municipal vehicles cover the adjacent main road. Closing a ticket based on main-road service leaves the underlying lane unresolved.
- **Documented municipal procedures & reporting**:
  - **Lucknow Municipal Corporation complaint intake**: LMC's integrated complaint system tracks phone, WhatsApp, and web submissions with docket numbers, control-room verification, routing, and feedback ([LMC Integrated Complaint System, p. 60](https://lmc.up.nic.in/pdf/Sampati_Kar_Niyamawali.pdf#page=60)).
  - **Sanitation inspector 24-hour target**: The Uttar Pradesh citizen charter assigns missed primary household garbage collection to the ward sanitation inspector with a **24-hour resolution SLA** ([UP Urban Development Citizen Charter, Row 1](https://urbandevelopment.up.nic.in/assets/pdfs/citizen_charter.pdf)).
  - **Paper-closure & surge risk**: An April 2025 Lucknow mayoral inspection highlighted grievances closed on paper despite pending site work ([Times of India, Apr 2025](https://timesofindia.indiatimes.com/city/lucknow/lmcs-inspection-shows-how-plaints-resolved-only-on-paper/articleshow/120215249.cms)), while an April 2026 staffing disruption drove over 2,600 complaints in two days ([Times of India, Apr 2026](https://timesofindia.indiatimes.com/city/lucknow/garbage-complaints-surge-on-lmc-helpline/articleshow/130188228.cms)).
  - **Evidence & reopening standards**: Photo proof, explicit remarks, bounded rejection codes, and citizen dispute reopening draw from the national manual ([Swachhata Engineer 2.0 User Manual](https://www.swachh.city/assets/files/Swachhata-Engineer2.0-User-Manual_V2.1.pdf)).
- **Documented SOP vs. proposed workflow**: Existing municipal systems define intake, SLA targets, and citizen feedback, whereas Safai Saathi's strict state machine, non-bypassable incomplete-work approval lock, mandatory return instructions, and evidence-grounded AI advisory layers are **our proposed product design**. No official municipal affiliation, integration, or endorsement is claimed.
- **Why Hindi-first mobile UX matters**: Field sanitation officers work on Android devices on-site. Locally bundled `Noto Sans Devanagari`, 48 px tap targets, 360 px single-column layouts, preserved directional landmark phrasing (e.g., `मंदिर के पीछे वाली गली`), and legible IST deadlines eliminate translation ambiguity during field inspections.

---

## Product Workflow

### 01 — Complaint verification

- **Officer task**: Inspect the resident's raw complaint alongside any control-room updates, verify the exact locality, landmark, and issue, request missing information, or reject out-of-scope duplicates.
- **AI assistance (`AI से शिकायत समझें`)**: Extracts structured Hindi locality, full directional landmark qualifier, issue, stated duration (`durationDays`), missing details, deterministic duplicate candidates, and verbatim source quotes.
- **Human decision**: Inspector reviews quotes, clicks **`सुझाव फॉर्म में भरें`** if helpful, edits any field directly, attests clarity, and submits `VERIFY` (optionally recording an `overrideReason`).
- **Resulting state**: `NEW` → `FIELD` (or `WAITING` / `REJECTED`), retaining original resident text intact.

<div align="center">
  <a href="docs/screenshots/stage1-intake-ai-desktop.png">
    <img src="docs/screenshots/stage1-intake-ai-desktop.png" alt="Stage 1 Hindi complaint verification screen showing Gemini extracted fields and verbatim source quote" width="760" />
  </a>
  <p><sub>Stage 1 (<code>NEW</code>): Advisory AI extraction alongside verbatim resident quote and editable verification inputs.</sub></p>
</div>

---

### 02 — Field reporting

- **Officer task**: Upload photographic proof (compressed client-side up to 2 MB, EXIF metadata stripped server-side into private Supabase Storage), write a field observation, record completion status (`complete`, `partial`, or `unknown`), and specify any remaining work.
- **AI assistance (`AI से रिपोर्ट तैयार करें`)**: Drafts an honest Hindi summary, completion status, and pending work solely from the officer's `field_note` without copying resident allegations or marking future/dispatched plans as complete.
- **Human decision**: Inspector accepts or modifies the draft; backend cryptographically binds `aiRunId` to the submitted `originalNote` SHA-256 fingerprint.
- **Resulting state**: `FIELD` → `REVIEW`, appending an immutable `Report` attempt linked to its private `Evidence` object.

<div align="center">
  <a href="docs/screenshots/stage2-field-ai-mobile.png">
    <img src="docs/screenshots/stage2-field-ai-mobile.png" alt="Stage 2 mobile view at 390px showing staged evidence photo and Gemini Hindi field draft" width="320" />
  </a>
  <p><sub>Stage 2 mobile view (<code>390px</code>): Staged evidence upload, field observation, and grounded AI report draft.</sub></p>
</div>

---

### 03 — Resolution review

- **Officer task**: Compare original complaint, verified landmark, immutable field report(s), and private photograph side by side to decide between `APPROVE`, `RETURN`, or `REJECT`.
- **AI assistance (`AI से समाधान की समीक्षा करें`)**: Runs a compiled read-only conditional LangGraph pipeline over report text and allowlisted staged evidence photos, highlighting incomplete work, inner-lane mismatches, visual findings, and photographic limitations.
- **Human decision**: Deterministic domain rules disable approval whenever completion is not `complete` or evidence is missing. Inspector returns incomplete tickets (`RETURN`) or approves complete ones (`APPROVE`) with mandatory completion attestation and resolution message (requiring explicit `overrideReason` if approving over an AI concern).
- **Resulting state**: `REVIEW` → `FIELD` (on `RETURN`) or `RESOLVED` (with citizen feedback tracked as `PENDING`).

<div align="center">
  <a href="docs/screenshots/stage3-review-concern-desktop.png">
    <img src="docs/screenshots/stage3-review-concern-desktop.png" alt="Stage 3 resolution review showing LangGraph multimodal concern about garbage bags near the main road corner and disabled approval notice" width="760" />
  </a>
  <p><sub>Stage 3 (<code>REVIEW</code>): LangGraph multimodal analysis inspects <code>partial-lane.jpg</code>, notes corner garbage bags and inner-lane uncertainty, and reinforces the return decision.</sub></p>
</div>

---

### Rework, reopening & multi-attempt history

When an officer returns an incomplete cleanup, all prior field reports, photographs, return instructions, and AI provenance remain immutable. Submitting a second cleanup (`clean-lane.jpg`) preserves **Attempt #1** alongside **Attempt #2**, and resolved tickets support citizen-disputed reopening (`REOPEN`: `RESOLVED` → `FIELD`) while preserving the original 24-hour `due_at` deadline.

<div align="center">
  <a href="docs/screenshots/resolved-history-desktop.png">
    <img src="docs/screenshots/resolved-history-desktop.png" alt="Resolved complaint detail preserving both Attempt 1 partial photo and Attempt 2 clean photo alongside full audit timeline" width="760" />
  </a>
  <p><sub>Completed complaint preserving both field attempts (<code>partial-lane.jpg</code> and <code>clean-lane.jpg</code>), chronological decisions, and linked <code>aiRunId</code> provenance.</sub></p>
</div>

### Reviewer walkthrough (fresh practice case)

> **Note**: Reference case `SS-104` was exercised and resolved during the final recorded demonstration video. To test the full loop yourself, create a fresh practice case as described below (cloning preserves all existing records and creates a new 24-hour deadline scenario).

1. Sign in at [safai-saathi-web.vercel.app/login](https://safai-saathi-web.vercel.app/login) and click **`+ नया अभ्यास केस जोड़ें`** on `/cases`.
2. **Stage 1 (`NEW` → `FIELD`)**: Click **`AI से शिकायत समझें`**, review the extracted temple back-lane landmark and quote, click **`सुझाव फॉर्म में भरें`**, tick confirmation, and submit **`कार्रवाई शुरू करें`**.
3. **Stage 2 (`FIELD` → `REVIEW`, partial cleanup)**: Click **`नमूना 1: आधा काम (गली बाकी)`** (`partial-lane.jpg`), type `"मेन रोड साफ़ है, मंदिर के पीछे वाली गली बाकी है; कल छोटी गाड़ी भेजेंगे।"`, click **`AI से रिपोर्ट तैयार करें`** to see `आंशिक पूरा` preserved, fill/apply, and submit.
4. **Stage 3 Return (`REVIEW` → `FIELD`)**: Observe **`1. निस्तारण स्वीकृत करें`** is locked by deterministic policy. Click **`AI से समाधान की समीक्षा करें`** to view multimodal concern flags and photographic limitations, apply return instructions, and submit **`फिर से काम के लिए भेजें`**.
5. **Second attempt & Approval (`FIELD` → `REVIEW` → `RESOLVED`)**: Upload **`नमूना 2: पूरा काम (गली साफ़)`** (`clean-lane.jpg`), confirm completed back-lane cleaning, submit to `REVIEW`, run **`AI से समाधान की समीक्षा करें`**, verify visually, attest completion, and approve. Both attempts and photos remain visible across page reloads.

---

## AI Engineering

AI outputs (`AI सुझाव`) are strictly read-only advisory artifacts. LangGraph has **zero state-mutation tools** and cannot verify, submit reports, return, approve, reject, or reopen complaints.

| Stage & Prompt | Inputs | Pydantic Output Contract | Source Grounding & Guardrails | Officer Control & Fallback |
| :--- | :--- | :--- | :--- | :--- |
| **Intake** (`intake-v1`) | Resident text, `ADD_INFO` events, top 4 workspace duplicate candidates | `IntakeAssistOutput` | Verbatim NFC quote in claimed source; blocks truncated landmarks (`के पीछे`/`के पास`); `possibleRelatedId` restricted to supplied dockets | Accept/edit/override with optional reason; manual verification unaffected when AI fails |
| **Field** (`field-v1`) | Resident text, verified location, prior return guidance, officer `draftNote` | `FieldAssistOutput` | Quotes validated strictly against `field_note` (never resident complaint); forces `partial`/`unknown` on pending/tomorrow/dispatch phrases | Cryptographic `originalNote` SHA-256 verification on `SUBMIT_REPORT`; typed draft preserved on errors |
| **Review** (`review-v1`) | Snapshot + latest `Report` + allowlisted image bytes (`partial-lane.jpg`/`clean-lane.jpg`) | `ReviewAssistOutput` via LangGraph | `photoVisibility="unavailable"` and `visualObservation=None` in text-only mode; incomplete status blocks closure draft & sets `hasConcern=true` | Mandatory human attestation; explicit `overrideReason` (`422` otherwise) to approve over AI concern |

### Conditional LangGraph Review Pipeline
Implemented in [`apps/api/app/ai/review_graph.py`](apps/api/app/ai/review_graph.py):
- `load_snapshot` → conditional branch (`route_after_snapshot`):
  - No latest report → `handle_missing_report` → `END` (`insufficient_evidence`, zero Gemini calls)
  - Evidence SHA-256 matches server-allowlisted staged sample → `analyze_multimodal`
  - Missing photo or arbitrary uploaded image → `analyze_text_only`
- `reconcile_and_validate` validates source quotes, enforces incomplete-work holds, appends photographic limitations, and routes (`route_after_reconcile`) to `finalize_concern`, `finalize_insufficient`, `finalize_no_concern`, or `finalize_error`.

### Reliability, Provenance & Boundaries
- **Model & Structured Outputs**: `gemini-3.5-flash-lite` via `google-genai` (`temperature=0.0`, strict JSON schema matching `StrictAIModel`).
- **Prompt Injection Defense**: All resident text, additional details, field notes, and return instructions are isolated inside `<untrusted_data>` delimiters.
- **Bounded Transient Retries**: Maximum **1 jittered retry** (`0.6s–1.1s`) strictly for retryable `500`/`502`/`503`/`504` or transport failures within the `AI_TIMEOUT_SECONDS=15` budget; never retries `400`/`401`/`403`/`404`, `429` quota exhaustion, or malformed JSON.
- **Persistent Rate Limits & Caching**: Every provider attempt (including failed attempt #1 prior to retry) writes a row to PostgreSQL `ai_runs` keyed by SHA-256 hash (`VARCHAR(64)`), enforcing workspace `12` RPM and `50` daily ceilings across serverless instances while serving identical cache hits without burning quota.
- **Manual Continuation**: When `AI_ENABLED=false`, quota is reached, or upstream `503` persists past 1 retry, the UI displays an informative Hindi fallback while keeping every manual field and typed draft intact.

---

## Architecture

```mermaid
flowchart TD
  U["Inspector Browser (Mobile / Desktop Hindi UI)"] --> W["Next.js 16 App Router (apps/web)"]
  W --> Auth["Supabase Auth (Email/Password JWT)"]
  W --> API["FastAPI API (apps/api)"]
  API --> Sec["ES256 JWKS Verify + Workspace Scoping"]
  Sec --> TX["Transactional Workflow Engine (SELECT FOR UPDATE + Events)"]
  TX --> DB["Supabase PostgreSQL 17 (Pooler 6543 / NullPool)"]
  API --> Img["Evidence Service (Pillow Validate, EXIF Strip, SHA-256)"]
  Img --> Buck["Private Supabase Storage Bucket (evidence)"]
  API --> AI["Assist Service (Single-Flight Lock, PostgreSQL Cache & Limits)"]
  AI --> LG["Compiled Read-Only LangGraph Review Pipeline"]
  AI --> Pyd["Strict Pydantic + Grounding Validation"]
  LG --> Gem["Google GenAI SDK (gemini-3.5-flash-lite, max 1 retry)"]
```

```mermaid
stateDiagram-v2
  [*] --> NEW
  NEW --> FIELD : VERIFY (locality, landmark, issue)
  NEW --> WAITING : REQUEST_INFO (reason)
  WAITING --> NEW : ADD_INFO (details)
  NEW --> REJECTED : REJECT (code, explanation)
  FIELD --> REVIEW : SUBMIT_REPORT (note, summary, completion, private photo)
  REVIEW --> FIELD : RETURN (reason, nextAction)
  REVIEW --> REJECTED : REJECT (code, explanation)
  REVIEW --> RESOLVED : APPROVE (complete report + photo + attestation + message)
  RESOLVED --> FIELD : REOPEN (reason, disputedFeedback — preserves due_at)
```

### Technology & Rationale

| Choice | Role | Rationale & Zero-Cost Fit |
| :--- | :--- | :--- |
| **Next.js 16 + Tailwind + TanStack Query** | Frontend web app (`apps/web`) | Fast Hindi App Router UX, optimistic conflict handling, locally bundled Devanagari font, zero-cost Vercel Hobby deployment |
| **FastAPI + SQLAlchemy 2 + Alembic** | Typed REST backend (`apps/api`) | Strict Pydantic validation, clean domain state-machine isolation, PgBouncer transaction pooler compatibility (`NullPool`, `prepare_threshold=None`) |
| **Supabase Auth, Postgres 17 & Storage** | Identity, persistence, private photos | ES256 asymmetric JWKS auth, private server-proxied `evidence` bucket, relational concurrency locks (`SELECT FOR UPDATE`), ₹0 free tier |
| **Gemini 3.5 Flash Lite + LangGraph** | Stage 1–3 AI assistance | Selected via P0V/P6 feasibility (`15` RPM / `500` RPD free quota; Hydrogen/3.8 Flash failed P0V and `2.5-flash-lite` returned `404`); LangGraph cleanly isolates Stage 3 branching |
| **Omitted infrastructure** | Deliberately excluded | Avoided pgvector, Redis, Celery, and paid observability; PostgreSQL `ai_runs` handles caching, rate accounting, and provenance within Hobby limits |

---

## Evaluation

Full methodology, failure traces, and benchmarks are published in **[docs/EVALUATION.md](docs/EVALUATION.md)** using the sanitized fixture **[docs/fixtures/eval-cases.json](docs/fixtures/eval-cases.json)**.

| Phase | Configuration | Availability / Attempts | Schema Valid | Grounding Valid | Mean Latency (Succeeded) | Tokens (In / Out) | Key Observations |
| :--- | :--- | :--- | :--- | :--- | :--- | :--- | :--- |
| **P5 Dev + Browser** | `attempts=1`, zero retry | `7 / 12` (`5× 503`) | `7 / 7` (`58.3%` total) | `7 / 7` | `3,757 ms` | `5,118 / 1,255` | Caught `F01`, `R03` contradiction, `partial-lane.jpg` bags; 5× `503` degraded cleanly to manual UX |
| **P6 Held-Out** (`S04`, `F04`, `R04`) | Max 1 retry, frozen prompts | `3 / 3` (1st attempt) | `3 / 3` | `3 / 3` | `2,181 ms` | `1,473 / 471` | Handled Hinglish extraction & partial counts; `R04` (`photo=null`) had 0 text contradictions, routed `insufficient_evidence` |
| **P6 Browser (`SS-205`)** | Max 1 retry | `2 / 2` post-fix (pre-fix failed) | `2 / 2` | `2 / 2` | `7,140 ms` | `2,295 / 539` | Observed **1 conservative false concern** on completed `clean-lane.jpg` (`contradictions=[]`); pre-fix bug caught and fixed |
| **P6 Hosted (`SS-207`)** | Max 1 retry (Vercel prod) | `3 / 3` across `5` attempts (`1/3` 1st-attempt) | `3 / 3` | `3 / 3` | `4,138 ms` | `2,946 / 632` | Hosted Stage 2 & Stage 3 recovered on attempt 2 via bounded retry; verified end-to-end `RESOLVED` |

> Measured figures distinguish provider availability from schema validity, strict grounding, and task correctness on small synthetic samples. They do not represent general 100% accuracy or production reliability outside free-tier bounds.

---

## Expected Impact

*(Unmeasured hypotheses — no municipal pilot, time-motion study, or cost study has been conducted.)*

- **Lower manual triage effort**: Surfacing locality, directional qualifiers, and duplicate candidates may reduce inspector reading overhead on unstructured complaint text.
- **Structured field preparation**: Drafting summaries directly from crew notes may make pending sub-tasks more explicit before review submission.
- **Premature closure prevention**: Highlighting main-road versus back-lane mismatches alongside deterministic locks helps surface incomplete work prior to closure.
- **Supervisory auditability**: Preserving immutable report attempts, private photos, AI run telemetry, and human `overrideReason` edits creates a transparent record.

---

## Local Development

### Prerequisites
- Node.js `24` (`npm.cmd` in Windows PowerShell)
- Python `3.12` and `uv`
- Supabase Free project (with a private Storage bucket named `evidence`) or isolated local PostgreSQL `17` for integration tests
- Unbilled Google AI Studio API key (`GEMINI_FREE_PROJECT_CONFIRMED=true`)

### Quick Start

```powershell
# 1. Backend migrations, demo inspector account, and synthetic seed data
cd apps/api
uv python install 3.12
uv sync --frozen
uv run alembic upgrade head
uv run python -m scripts.provision_demo --email inspector@safai-saathi.example --role inspector
uv run python -m scripts.seed_demo

# 2. Start FastAPI (http://localhost:8000/health)
uv run uvicorn app.main:app --port 8000
```

```powershell
# 3. Start Next.js frontend in a second terminal (http://localhost:3000)
cd apps/web
npm.cmd ci
npm.cmd run dev
```

<details>
<summary><strong>Environment variables reference (<code>apps/api/.env</code> &amp; <code>apps/web/.env.local</code>)</strong></summary>

Copy `apps/api/.env.example` to `apps/api/.env` and `apps/web/.env.example` to `apps/web/.env.local`. Never commit `.env` files or set `TEST_DATABASE_URL` to your demo database.

**Backend (`apps/api/.env`)**:
- `WEB_ORIGIN=http://localhost:3000`
- `SUPABASE_URL=https://<project-ref>.supabase.co`
- `SUPABASE_JWT_AUDIENCE=authenticated`
- `DATABASE_URL=<supabase-transaction-pooler-port-6543-uri>`
- `MIGRATION_DATABASE_URL=<supabase-session-pooler-port-5432-uri>` *(migrations & seeding only)*
- `SUPABASE_SECRET_KEY=<server-only-supabase-secret-key>`
- `EVIDENCE_BUCKET=evidence`
- `GEMINI_API_KEY=<unbilled-ai-studio-key>`
- `GEMINI_FREE_PROJECT_CONFIRMED=true`
- `GEMINI_MODEL=gemini-3.5-flash-lite`
- `AI_ENABLED=true` *(leave `false` to verify manual-only mode)*
- `AI_TIMEOUT_SECONDS=15`, `AI_RPM_LIMIT=12`, `AI_DAILY_LIMIT=50`
- `DEMO_MODE=true`
- `TEST_DATABASE_URL=` *(empty unless running destructive integration tests against an isolated Postgres instance)*

**Frontend (`apps/web/.env.local`)**:
- `NEXT_PUBLIC_API_URL=http://localhost:8000`
- `NEXT_PUBLIC_SUPABASE_URL=https://<project-ref>.supabase.co`
- `NEXT_PUBLIC_SUPABASE_PUBLISHABLE_KEY=<supabase-anon-publishable-key>`

</details>

<details>
<summary><strong>Offline tests, E2E checks, and storage setup details</strong></summary>

- Ensure a **private** bucket named `evidence` exists in Supabase Storage (`Public bucket = OFF`). All uploads and reads proxy exclusively through authenticated FastAPI `/v1/cases/{id}/evidence` endpoints using server-only credentials.
- Set `DEMO_USER_PASSWORD` cleanly in your shell or enter interactively when running `python -m scripts.provision_demo`.

```powershell
# Backend lint, formatting, offline unit suite (zero live Gemini calls)
cd apps/api
uv run ruff check .
uv run ruff format --check .
uv run pytest -m "not integration and not live"
uv run python -m scripts.probe --offline

# Frontend lint, typecheck, Vitest, production build, and mocked Playwright E2E
cd ../web
npm.cmd run check
npm.cmd run build
npm.cmd run test:e2e
```

</details>

---

## Security and Limitations

- **Synthetic demonstration data**: All residents, dockets, localities, and sample images are fictional.
- **Staged-photo multimodal allowlist**: Visual inference runs server-side **only** when uploaded photos match SHA-256 hashes of server-allowlisted demonstration images (`partial-lane.jpg`, `clean-lane.jpg`).
- **Text-only fallback for arbitrary uploads**: User-uploaded photos outside the allowlist remain encrypted in private Storage and route cleanly through text-only AI review (`photoVisibility="unavailable"`).
- **Photographic evidence boundaries**: A clean photograph alone never establishes exact street location or full-lane completion; deterministic workflow locks require completion status and human attestation.
- **Intermittent upstream `503` drops**: Free-tier `gemini-3.5-flash-lite` experiences capacity fluctuations; bounded 1-retry recovers isolated errors while preserving manual Hindi forms on persistent outages.
- **Small evaluation dataset & false concerns**: Grounding and model metrics reflect 8 synthetic text prompts (`dev` + `heldout`) plus 2 staged photographs; Stage 3 can flag conservative false concerns (`SS-205`), overridden cleanly with inspector `overrideReason`.
- **Workspace isolation & database role**: The hosted API connects over Supabase's transaction pooler with table-owner privileges, so tenant isolation relies on server-side `workspace_id` scoping in application services rather than runtime PostgreSQL RLS.
- **Authentication & signup status**: Supabase Auth `/auth/v1/settings` reports `disable_signup: false`; unprovisioned accounts remain blocked at login/API lookup with `403 membership_not_provisioned` because workspace access requires explicit server-side provisioning.
- **Free-tier limits & message recording**: PostgreSQL `ai_runs` enforces `12` RPM and `50` daily workspace limits; citizen-facing resolution messages are saved in audit history and **not** transmitted via SMS or WhatsApp.
