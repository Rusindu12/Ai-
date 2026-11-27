# Web App Deployment — NOVA AI

## Overview
Next.js 14 + React + TypeScript responsive web app (desktop/laptop/tablet/mobile) sharing the FastAPI backend.

## Files
- `web/` — Next.js app (`app/`, `components/`, `lib/`)
- `web/app/api/[[...path]]/route.ts` — server-side API proxy (forwards `/api/*` to backend, so the browser uses relative URLs and works on any host)
- `web/lib/api.ts` — API client (auth, billing, AI, admin, finance)
- `web/components/layout/` — `auth-provider.tsx`, `theme-provider.tsx`, `navbar.tsx`, `dashboard-shell.tsx`
- `web/app/globals.css` — NOVA AI design system (dark/light themes, cards, buttons, badges, chat messages)
- `web/app/page.tsx` — landing page
- `web/app/login`, `register`, `dashboard`, `chat`, `billing`, `assets`, `admin`, `profile`, `settings`

## Features
- Registration/login (+ Google auth via backend)
- AI chat (model selector: Qwen/Llama free, Claude/GPT premium), synced history
- All 16 AI services (image, video, voice, PDF, web search, coding, multi-model, image understanding, summarize, translate, document, TTS, STT, file analysis, research)
- Generated asset library with download
- Credits & subscription management, sandbox hosted checkout
- Payments history, notifications
- User profile, settings, dark/light theme
- Mobile-friendly Admin Dashboard (users, finance, quick actions)

## Run locally
```bash
cd web
npm install
npm run dev        # http://localhost:3000
```
The dev server binds `0.0.0.0:3000` and proxies `/api/*` to `http://localhost:8000` (set `NEXT_PUBLIC_BACKEND_URL`).

## Build & typecheck
```bash
cd web
npm run build      # compiles cleanly, type-checked
npm start          # production server on 0.0.0.0:3000
```

## Docker
```bash
docker-compose up -d web   # builds web/Dockerfile, serves on :3000
```

## Security notes
- No payment secrets or AI API credentials in the frontend — all keys are backend-only.
- The API proxy route runs server-side; the browser never calls `localhost:8000` directly, so it works on the Arena preview host and any domain.
- Prices are never hardcoded — fetched from `/api/billing/catalog` (admin-configurable, LKR default).
