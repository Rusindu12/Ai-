# NOVA AI — Ultimate AI Business Platform

**NOVA AI** is a complete, production-ready full-stack AI platform with a shared backend, database, AI Gateway, payment system, credit & subscription system, and centralized financial dashboard — serving both an **Android APK (Flutter)** and a **responsive Web App (Next.js + React + TypeScript)** from one unified platform.

```
┌─────────────────┐         ┌──────────────────────┐         ┌─────────────────┐
│  Android (Flutter)│       │      Web (Next.js)     │       │   Admin Dashboard │
│   (installable    │◄───────┤    React + TypeScript  │◄───────┤   (mobile-friendly)│
│    APK)           │  HTTPS  │     responsive web      │         │   (in Web app)  │
└─────────────────┘         └──────────────────────┘         └─────────────────┘
         │                         │                         │
         └───────────┬─────────────┴─────────────┬───────────┘
                     ▼                           ▼
            ┌──────────────────────────────────────────────┐
            │     Shared Backend — Python FastAPI          │
            │  REST + WebSockets · AI Gateway · Auth ·     │
            │  Credits · Subscriptions · Payments ·        │
            │  Immutable Double-Entry Ledger · Finance     │
            └──────────────────────────────────────────────┘
                                 │
              ┌──────────────────┴──────────────────┐
              ▼                                     ▼
        PostgreSQL 16                           Redis 7
  (schema.sql · Alembic · 25 models)           (cache · rate-limit · sessions)
```

## 25 Final Deliverables

| # | Deliverable | Location |
|---|-------------|----------|
| 1 | Complete Android Flutter source project | `mobile/` |
| 2 | Installable Android APK | Built via CI → `releases/NOVA-AI.apk` |
| 3 | Complete responsive Web App | `web/` |
| 4 | Backend source code | `backend/app/` |
| 5 | PostgreSQL database schema | `backend/schema.sql` |
| 6 | Database migrations | `backend/alembic/` |
| 7 | Secure AI Gateway | `backend/app/services/ai_gateway.py` |
| 8 | AI model routing & fallback | `backend/app/services/ai_gateway.py` |
| 9 | User authentication | `backend/app/api/auth_routes.py` |
| 10 | Admin Dashboard | `backend/app/api/admin_routes.py` + `web/app/admin` |
| 11 | Monthly & yearly subscriptions | `backend/app/services/payments.py` |
| 12 | Secure payment gateway | `backend/app/services/payments.py` |
| 13 | Free & paid credit system | `backend/app/services/ledger.py` |
| 14 | Atomic financial accounting ledger | `backend/schema.sql` + `backend/app/services/ledger.py` |
| 15 | Unified Financial Dashboard | `backend/app/services/finance.py` |
| 16 | Income & expense management | `backend/app/services/finance.py` |
| 17 | AI service cost tracking | `backend/app/services/ai_gateway.py` + `finance.py` |
| 18 | Profit & loss reports | `backend/app/services/finance.py` |
| 19 | Docker configuration | `docker-compose.yml` |
| 20 | Environment configuration examples | `.env.example` |
| 21 | Automated tests | `backend/tests/test_nova_platform.py` |
| 22 | Android APK build instructions | `.github/workflows/nova-ai-apk.yml` |
| 23 | Web deployment instructions | `docs/web.md` |
| 24 | Backend deployment instructions | `docs/backend.md` |
| 25 | Installation & maintenance documentation | `docs/` + this README |

## Tech Stack

- **Android**: Flutter + Dart, installable APK, dark/light themes, phone & tablet
- **Web**: Next.js 14 + React + TypeScript, responsive (desktop/tablet/mobile)
- **Backend**: Python FastAPI (REST + WebSockets)
- **Database**: PostgreSQL 16 (25 models, double-entry triggers, idempotency keys)
- **Cache/Queue**: Redis 7 (with `fakeredis` fallback for dev/tests)
- **AI Gateway**: Ollama / Qwen / Llama / self-hosted OpenAI-compatible + optional paid providers, primary/backup, automatic fallback, health checks, cost & usage tracking
- **Payments**: PayHere (Sri Lanka/LKR) + Stripe + Sandbox mode; hosted/tokenized checkout; verified server-side webhooks; PCI guardrails (no raw card storage)
- **Auth**: JWT + Bcrypt + TOTP MFA + RBAC; one-time `RS2011` admin bootstrap (env secret only)
- **DevOps**: Docker Compose, GitHub Actions CI (APK build/sign/verify), Alembic migrations

## Quick Start (Local Dev)

### Prerequisites
- Python 3.11 (`venv` already at `.venv/`)
- Node.js 22 + npm
- No system PostgreSQL/Redis required — the backend uses an embedded `pgserver` (PostgreSQL 16) and `fakeredis` fallback.

### 1. Backend
```bash
cd /home/user/Ai-
PYTHONPATH=backend .venv/bin/uvicorn app.main:app --host 0.0.0.0 --port 8000
```
The backend boots an embedded PostgreSQL 16, seeds the platform, and listens on `0.0.0.0:8000`.

### 2. Run the automated test suite
```bash
PYTHONPATH=backend .venv/bin/pytest backend/tests/test_nova_platform.py -v
# Expected: 6 passed (health, auth/sync, all 16 AI services, RS2011/MFA/RBAC,
# payments/webhooks/refunds/subscriptions, ledger triggers + race protection)
```

### 3. Web App
```bash
cd web
npm install
npm run dev        # http://localhost:3000 (proxies /api/* to backend:8000)
```
Build: `npm run build` (type-checked, compiles cleanly).

### 4. Verify end-to-end
- Backend health: `http://localhost:8000/api/health`
- Web app: `http://localhost:3000`
- Web `/api/health` proxies to the backend → confirms shared platform.

### 5. Docker (all services)
```bash
docker-compose up -d
# Postgres 16 · Redis 7 · Ollama · Backend:8000 · Web:3000
```

## Android APK (Flutter)

The Flutter project lives in `mobile/`. Because this sandbox has no Flutter/Android toolchain, the APK is built on GitHub Actions:

- `.github/workflows/nova-ai-apk.yml` — builds, signs (release keystore), verifies (`apksigner`), and publishes `NOVA-AI.apk` to a release + workflow artifact.
- Download: `gh run download` → `releases/NOVA-AI.apk`, or from the `nova-ai-apk-latest` release.

App features: registration/login, Google auth, AI chat + all 16 AI tools, credits, subscriptions, sandbox hosted checkout, profile, synced chat history, notifications, settings, dark/light themes, phone & tablet responsive, optimized for low/mid-range devices.

## Key Design Decisions (read before deploying)

- **Prices are never hardcoded.** Subscription/credit prices come from the database seed & admin-configurable plans; displayed in LKR (default) with multi-currency support where providers allow.
- **No raw card data is ever stored or exposed.** PCI guardrails block raw-card logging; only masked details (brand, last 4, expiry, provider reference) are viewable by admins. Secrets live in backend env only — never in the APK or frontend.
- **Never trust frontend payment success.** All payments require verified server-side webhooks; sandbox mode is default (`PAYMENT_SANDBOX_MODE=true`).
- **RS2011** is a one-time server-side env bootstrap credential. It is never hardcoded in the APK/frontend, requires strong password + MFA, auto-disables after bootstrap, rate-limits failures, and logs admin actions.
- **Credits are charged only on successful operations**, inside atomic PostgreSQL transactions with row locks — preventing duplicate deductions, negative balances, and race conditions (verified by a 10-thread concurrency test).
- **Immutable double-entry ledger** with PostgreSQL CHECK constraints, `idempotency_key` uniqueness, and `BEFORE UPDATE/DELETE` triggers that reject ledger mutation.

## External Provider Requirements & Costs (clearly identified)

| Feature | Default (free) | Paid / optional provider | Notes |
|---------|---------------|--------------------------|-------|
| Chat | Ollama / Qwen / Llama (self-hosted) | OpenAI, Anthropic, Cohere | Backend-only API keys; fallback chain |
| Image | Ollama / self-hosted SD | Stable Diffusion API, Midjourney, DALL-E | Requires GPU / provider key |
| Video | — | Runway, Pika, Stable Video | Premium; provider key required |
| Voice/TTS | local (piper / espeak fallback) | ElevenLabs, Azure TTS, Google TTS | Provider key required |
| STT | local Whisper / faster-whisper | OpenAI Whisper API, AssemblyAI | Provider key required |
| Web Search | — | Serper, Google Custom Search, Bing | Provider key required |
| PDF/Doc parsing | local (pdfminer, reportlab) | — | No external key needed |
| Payments | Sandbox (built-in) | PayHere (LKR), Stripe | Real payments need merchant account |

Server costs (estimate, small instance): ~$20–60/month (VPS 2–4 vCPU, 4–8 GB RAM) + PostgreSQL + Redis + Ollama GPU (optional) + AI provider usage (pay-per-call).

## Security
- HTTPS in production; backend-only API keys (Ollama, PayHere, Stripe, AI providers).
- Rate-limiting on auth/bootstrap; TOTP MFA; server-side RBAC.
- Audit logs + security logs for admin actions.
- File upload validation (15 MB cap, mime checks).

See `docs/` for detailed deployment, APK build, AI provider costs, and installation/maintenance guides.

## License
Internal / proprietary — NOVA AI platform.
