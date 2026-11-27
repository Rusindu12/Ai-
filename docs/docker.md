# Docker — NOVA AI

## Overview
`docker-compose.yml` orchestrates: Backend (FastAPI) + Web (Next.js) + PostgreSQL 16 + Redis 7 + Ollama.

## Services
| Service | Image | Port | Purpose |
|---------|-------|------|---------|
| postgres | postgres:16 | 5432 | Database (schema + seed) |
| redis | redis:7-alpine | 6379 | Cache, rate-limit, sessions |
| ollama | ollama/ollama:latest | 11434 | Local AI models (Qwen, Llama) |
| backend | backend/Dockerfile | 8000 | FastAPI API |
| web | web/Dockerfile | 3000 | Next.js app |

## Run
```bash
docker-compose up -d
docker-compose logs -f backend web
```

## Volumes
- `nova_pgdata` — PostgreSQL data
- `nova_redisdata` — Redis data
- `nova_ollama` — Ollama models

## Notes
- Backend uses `DATABASE_URL=postgresql+psycopg://nova:nova@postgres:5432/nova_ai` and `REDIS_URL=redis://redis:6379/0`.
- `PAYMENT_SANDBOX_MODE=true` by default; flip to `false` with real PayHere/Stripe keys for production.
- Ollama is optional — the backend falls back gracefully if unreachable.
- `backend/.env` (gitignored) supplies JWT/Fernet/webhook secrets and `ADMIN_BOOTSTRAP_CODE`.

## Maintenance
- Backups: `docker exec nova-postgres pg_dump -U nova nova_ai > backup.sql`
- Restore: `cat backup.sql | docker exec -i nova-postgres psql -U nova nova_ai`
- Migrations: `docker exec nova-backend alembic upgrade head`
