# सफाई साथी · Safai Saathi

A Hindi-first demo for Lucknow sanitation inspectors handling missed household waste pickup. It uses fictional cases. Inspectors make decisions. AI assistance is limited to drafts and evidence gaps.

## Why missed pickup

In April 2025, a reported Lucknow mayoral inspection found that some grievances had been marked complete while work remained unresolved. The demo is designed around the inspector verifying the reported location and checking what work remains before closing a case. [Lucknow inspection coverage](https://timesofindia.indiatimes.com/city/lucknow/lmcs-inspection-shows-how-plaints-resolved-only-on-paper/articleshow/120215249.cms)

The Uttar Pradesh citizen charter is the reference for the sanitation inspector’s role and the 24-hour missed primary collection target. The national Swachhata Engineer manual informs the evidence and citizen-feedback design. [UP citizen charter](https://urbandevelopment.up.nic.in/assets/pdfs/citizen_charter.pdf) · [Swachhata Engineer manual](https://www.swachh.city/assets/files/Swachhata-Engineer2.0-User-Manual_V2.1.pdf)

## Run locally

Use Node.js 24 and npm for `apps/web`. Use uv with Python 3.12 for `apps/api`. The P0 landing page, health checks, and graph smoke use local code and fixtures.

Run the frontend commands from `apps/web` in PowerShell.

```powershell
npm.cmd ci
npm.cmd run check
npm.cmd run build
npm.cmd run dev
```

Open `http://localhost:3000` for the Hindi landing page, `http://localhost:3000/login` for inspector sign-in, `http://localhost:3000/cases` for the protected workspace shell, and `http://localhost:3000/api/health` for process health. The Devanagari font is bundled with the app.

Run the API commands from `apps/api` in a separate terminal.

```powershell
uv python install 3.12
uv sync --frozen
uv run alembic upgrade head
uv run ruff check .
uv run ruff format --check .
uv run pytest -m "not integration and not live"
uv run python -m scripts.probe --offline
uv run uvicorn app.main:app --port 8000
```

Open `http://localhost:8000/health` and `http://localhost:8000/smoke/langgraph`. The temporary smoke route runs a compiled conditional graph against one fixed, fictional partial pickup. It returns the branch name with no model call. Both health routes return `{"status":"ok"}`. Authenticated workspace lookup uses `GET /v1/me` with a Supabase ES256 `Authorization: Bearer` token verified against the project's JWKS.

## Authentication and database setup (P1)

- Configure `apps/api/.env` from `apps/api/.env.example` and `apps/web/.env.local` from `apps/web/.env.example`. Keep `TEST_DATABASE_URL` empty for normal runs and never point destructive integration tests at the demo database.
- `DATABASE_URL` uses the Supabase transaction pooler (port `6543`) with `NullPool` and `prepare_threshold=None`. `MIGRATION_DATABASE_URL` uses the session pooler (port `5432`) for `uv run alembic upgrade head`.
- Disable public registration in the Supabase Auth dashboard (`Authentication -> Sign In / Providers -> Allow new users to sign up: OFF`) and provision fictional demo accounts explicitly using `uv run python -m scripts.provision_demo` from `apps/api`.

## Gemini feasibility probe

Offline mode is the default. It validates structured fixture outputs for intake extraction, partial field work, and conflicting locations. Live results require a separate opt-in.

Confirm that your Google AI Studio project is unbilled and has free quota for both models. Put `GEMINI_API_KEY` and `GEMINI_FREE_PROJECT_CONFIRMED=true` in the ignored `apps/api/.env`. Run the live probe from `apps/api`.

```powershell
uv run python -m scripts.probe --live
```

The probe sends the same three fictional inputs to `gemini-4-hydrogen` and `gemini-3.8-flash`. Each run allows six requests with retries disabled and reports schema validity, sample checks, whether pending work was missed, elapsed time, available token usage, and sanitized errors. [Hydrogen pricing](https://aistudio.google.com/docs/models/gemini-4-hydrogen#pricing) · [Flash pricing](https://aistudio.google.com/docs/models/gemini-3.8-flash#pricing)

## Deployment roots

Use separate Vercel Hobby projects rooted at `apps/web` (Next.js) and `apps/api` (FastAPI). The API exports `app` from `app/main.py` and also includes a Dockerfile for an independent container build. Each root has its own lockfile and environment template. Keep server credentials in backend configuration and use only public values for the frontend. Use Supabase Free for later database, authentication, and storage work. [Vercel monorepos](https://vercel.com/docs/monorepos) · [FastAPI on Vercel](https://vercel.com/docs/frameworks/backend/fastapi) · [Supabase plans](https://supabase.com/pricing)
