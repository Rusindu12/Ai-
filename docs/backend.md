# Backend Deployment — NOVA AI

## Overview
Python FastAPI backend (REST + WebSockets), PostgreSQL 16, Redis 7, Alembic migrations, double-entry financial ledger, AI Gateway, credits, subscriptions, payments, Financial Dashboard, RS2011 admin security.

## Files
- `backend/app/main.py` — FastAPI app, lifespan (schema init + seed), CORS, `/api/health`, `/api/downloads/apk`
- `backend/app/api/` — `auth_routes.py`, `ai_routes.py`, `billing_routes.py`, `admin_routes.py`, `deps.py`
- `backend/app/services/` — `ledger.py`, `payments.py`, `ai_gateway.py`, `ai_features.py`, `finance.py`
- `backend/app/db/` — `session.py` (SQLAlchemy 2.0, `apply_schema_ddl`), `models.py` (25 ORM models), `seed.py`
- `backend/app/core/` — `config.py`, `security.py`, `cache.py`
- `backend/schema.sql` — PostgreSQL 16 DDL (25 tables, CHECK constraints, idempotency keys, immutability triggers, double-entry trigger)
- `backend/alembic/` — migration `0001_nova_ai_initial_schema`
- `backend/tests/test_nova_platform.py` — 6 end-to-end test modules

## Run locally
```bash
cd /home/user/Ai-
# .env is gitignored and already generated at backend/.env
PYTHONPATH=backend .venv/bin/uvicorn app.main:app --host 0.0.0.0 --port 8000
```
The lifespan boots embedded PostgreSQL 16 via `pgserver`, applies `schema.sql`, and seeds plans, credits, providers, models, ledger accounts.

## Tests
```bash
PYTHONPATH=backend .venv/bin/pytest backend/tests/test_nova_platform.py -v
```
Expected: **6 passed**.
- `test_01` health & catalog
- `test_02` registration/login/Google/sync
- `test_03` all 16 AI services end-to-end
- `test_04` RS2011 bootstrap + MFA + RBAC
- `test_05` payments/webhooks/idempotency/failures/refunds/subscriptions
- `test_06` ledger immutability triggers + 10-thread concurrent credit race

## Alembic migration
```bash
cd backend
DATABASE_URL=<pg_uri> .venv/bin/alembic upgrade head
```
Verified against PostgreSQL 16. `downgrade` drops triggers/functions/tables.

## Environment variables (`backend/.env`, gitignored)
See `.env.example`. Key secrets are generated automatically: `JWT_SECRET_KEY`, `ENCRYPTION_MASTER_KEY`, `SANDBOX_WEBHOOK_SECRET`, `ADMIN_BOOTSTRAP_CODE="RS2011"`.

## Production
Use `docker-compose.yml` (Postgres 16 + Redis 7 + Ollama + Backend + Web) or deploy the backend image (`backend/Dockerfile`) behind HTTPS with a managed Postgres/Redis. Set `PAYMENT_SANDBOX_MODE=false` and real PayHere/Stripe keys only after sandbox verification.
