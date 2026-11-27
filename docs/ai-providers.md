# AI Providers — Requirements & Costs

NOVA AI uses free/open-source models by default (self-hosted) and supports paid commercial providers as upgrades. All API credentials live on the **backend only** — never in the APK or frontend.

## AI Gateway
- `backend/app/services/ai_gateway.py` — multi-provider, primary/backup selection, automatic fallback, health/availability checks, usage & provider cost tracking, per-operation credit pricing.
- Admin-controlled: `POST /api/admin/ai/providers`, model switching, feature enable/disable.

## Default (free, self-hosted)
| Feature | Default provider | Credits | External key needed? |
|---------|-----------------|---------|----------------------|
| Chat | Ollama / Qwen / Llama | low | No |
| Image | self-hosted (SD) / placeholder | medium | No |
| Video | self-hosted / placeholder | high | No |
| Voice/TTS | local (piper / espeak fallback) | medium | No |
| STT | local Whisper / faster-whisper | medium | No |
| Web Search | — | — | No (returns curated fallback) |
| Coding | Ollama / Qwen / Llama | low | No |
| PDF / Document | local (pdfminer + reportlab) | low | No |
| Image Understanding | local vision heuristics | low | No |
| Summarize / Translate / Research | Ollama / Qwen | low | No |
| File Analysis | local | low | No |

## Optional paid providers (admin-configurable)
| Feature | Paid providers | Approx. cost | Backend key needed |
|---------|---------------|--------------|-------------------|
| Image | Stable Diffusion API, DALL-E, Midjourney | per image | Yes |
| Video | Runway, Pika, Stable Video | per second | Yes |
| Voice/TTS | ElevenLabs, Azure TTS, Google TTS | per char/min | Yes |
| STT | OpenAI Whisper API, AssemblyAI | per min | Yes |
| Web Search | Serper, Google CSE, Bing | per query | Yes |
| Coding | OpenAI GPT, Anthropic Claude | per token | Yes |

Set provider API keys in `backend/.env` (gitignored). The gateway falls back to the free default when a paid provider is unavailable or returns an error. Admin can view health via `/api/admin/ai/providers` and switch primary/backup models at runtime.

## Credit pricing
Per-operation credit prices are stored in `ai_feature_configs` (seed) and admin-editable. Credits are deducted **only on successful operations** inside atomic PostgreSQL transactions.

## Server cost estimate (small production instance)
- VPS: 2–4 vCPU, 4–8 GB RAM ≈ $20–60/month
- Managed PostgreSQL + Redis ≈ $15–40/month
- Ollama GPU (optional, for local AI) ≈ $40–100/month
- Paid AI provider usage: pay-per-call (variable)
