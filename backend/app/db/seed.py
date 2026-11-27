from __future__ import annotations

from decimal import Decimal
from sqlalchemy import select
from sqlalchemy.orm import Session

from app.core.config import settings
from app.core.security import encrypt_secret
from app.db.models import (
    AIFeatureConfig,
    AIModel,
    AIProvider,
    AdminBootstrapState,
    CreditPackage,
    Currency,
    LedgerAccount,
    Promotion,
    SubscriptionPlan,
    SystemSetting,
)


def seed_initial_data(db: Session) -> None:
    # 1. Singleton Admin Bootstrap State
    if db.get(AdminBootstrapState, 1) is None:
        db.add(AdminBootstrapState(id=1, is_bootstrapped=False, failed_attempts=0))

    # 2. Currencies (LKR default + multi-currency)
    currencies = [
        ("LKR", "Sri Lankan Rupee", "Rs.", Decimal("1.00000000"), ["payhere", "sandbox"], True),
        ("USD", "US Dollar", "$", Decimal("0.00333333"), ["payhere", "stripe", "sandbox"], False),
        ("EUR", "Euro", "€", Decimal("0.00307692"), ["stripe", "sandbox"], False),
        ("GBP", "British Pound", "£", Decimal("0.00263158"), ["stripe", "sandbox"], False),
        ("INR", "Indian Rupee", "₹", Decimal("0.28000000"), ["stripe", "sandbox"], False),
    ]
    for code, name, symbol, rate, gateways, is_def in currencies:
        if db.get(Currency, code) is None:
            db.add(
                Currency(
                    code=code,
                    name=name,
                    symbol=symbol,
                    rate_from_lkr=rate,
                    supported_gateways=gateways,
                    is_default=is_def,
                    is_active=True,
                )
            )

    # 3. Double-Entry Chart of Accounts
    accounts = [
        ("1010", "Payment Gateway Clearing", "asset", "debit", "cash_clearing"),
        ("1020", "Operating Bank Account (LKR)", "asset", "debit", "bank"),
        ("1100", "Accounts Receivable", "asset", "debit", "receivable"),
        ("2010", "Deferred Credit Liability", "liability", "credit", "deferred_revenue"),
        ("2100", "Accounts Payable - AI & Cloud Vendors", "liability", "credit", "payable"),
        ("3010", "Retained Earnings & Platform Equity", "equity", "credit", "equity"),
        ("4010", "Monthly Subscription Income", "revenue", "credit", "monthly_subscription"),
        ("4020", "Yearly Subscription Income", "revenue", "credit", "yearly_subscription"),
        ("4030", "Credit Package Purchases Income", "revenue", "credit", "credit_package"),
        ("4040", "Premium AI Service Income", "revenue", "credit", "premium_ai_service"),
        ("4041", "Image Generation Income", "revenue", "credit", "image_generation"),
        ("4042", "Video Generation Income", "revenue", "credit", "video_generation"),
        ("4043", "Voice AI Income", "revenue", "credit", "voice_ai"),
        ("4090", "Other Business Income", "revenue", "credit", "other_income"),
        ("4900", "Customer Refunds & Contra-Revenue", "contra_revenue", "debit", "refund"),
        ("5010", "Paid AI API Costs", "expense", "debit", "paid_ai_api"),
        ("5015", "AI Model Provider Expenses", "expense", "debit", "ai_model_provider"),
        ("5020", "Payment Gateway Fees", "expense", "debit", "payment_gateway_fee"),
        ("5030", "GPU Server Costs", "expense", "debit", "gpu_server"),
        ("6010", "Cloud Hosting Expenses", "expense", "debit", "cloud_hosting"),
        ("6020", "Database Hosting Expenses", "expense", "debit", "database_hosting"),
        ("6030", "Storage & Media CDN Expenses", "expense", "debit", "storage"),
        ("6040", "Marketing & Growth Expenses", "expense", "debit", "marketing"),
        ("6090", "Other Operating Expenses", "expense", "debit", "other_operating"),
    ]
    for code, name, acct_type, norm_bal, cat in accounts:
        if db.get(LedgerAccount, code) is None:
            db.add(
                LedgerAccount(
                    code=code,
                    name=name,
                    account_type=acct_type,
                    normal_balance=norm_bal,
                    category=cat,
                    is_system=True,
                )
            )

    # 4. Monthly & Yearly Subscription Plans (Basic, Standard, Premium, Ultimate)
    plans = [
        (
            "basic-monthly",
            "Basic Monthly",
            "basic",
            "monthly",
            30,
            Decimal("1490.00"),
            Decimal("0.00"),
            600,
            50,
            150,
            ["free", "standard"],
            "Essential AI chat, PDF assistant, translation, summarization & standard tools.",
            1,
        ),
        (
            "standard-monthly",
            "Standard Monthly",
            "standard",
            "monthly",
            30,
            Decimal("3490.00"),
            Decimal("0.00"),
            1800,
            200,
            400,
            ["free", "standard", "premium"],
            "Full creative suite: HD image generation, voice AI, coding assistant & research.",
            2,
        ),
        (
            "premium-monthly",
            "Premium Monthly",
            "premium",
            "monthly",
            30,
            Decimal("6990.00"),
            Decimal("0.00"),
            4500,
            500,
            1000,
            ["free", "standard", "premium"],
            "Priority AI Gateway routing, video generation, commercial models & deep file analytics.",
            3,
        ),
        (
            "ultimate-monthly",
            "Ultimate Monthly",
            "ultimate",
            "monthly",
            30,
            Decimal("13990.00"),
            Decimal("0.00"),
            12000,
            1500,
            5000,
            ["free", "standard", "premium", "ultimate"],
            "Unrestricted access to all open-source & flagship commercial models, video & voice studios.",
            4,
        ),
        (
            "basic-yearly",
            "Basic Yearly",
            "basic",
            "yearly",
            365,
            Decimal("14900.00"),
            Decimal("16.67"),
            8000,
            500,
            150,
            ["free", "standard"],
            "Annual Basic membership — 2 months free + 8,500 total annual credits.",
            5,
        ),
        (
            "standard-yearly",
            "Standard Yearly",
            "standard",
            "yearly",
            365,
            Decimal("34900.00"),
            Decimal("16.67"),
            24000,
            2000,
            400,
            ["free", "standard", "premium"],
            "Annual Standard membership — save 17% with 26,000 total annual credits.",
            6,
        ),
        (
            "premium-yearly",
            "Premium Yearly",
            "premium",
            "yearly",
            365,
            Decimal("69900.00"),
            Decimal("16.67"),
            58000,
            6000,
            1000,
            ["free", "standard", "premium"],
            "Annual Premium membership — priority inference & 64,000 total annual credits.",
            7,
        ),
        (
            "ultimate-yearly",
            "Ultimate Yearly",
            "ultimate",
            "yearly",
            365,
            Decimal("139900.00"),
            Decimal("16.67"),
            155000,
            20000,
            5000,
            ["free", "standard", "premium", "ultimate"],
            "Annual Ultimate power package — all flagship AI models & 175,000 total annual credits.",
            8,
        ),
    ]
    for (
        code,
        name,
        tier,
        interval,
        days,
        price,
        disc,
        creds,
        bonus,
        daily_lim,
        tiers,
        desc,
        order,
    ) in plans:
        existing = db.scalar(select(SubscriptionPlan).where(SubscriptionPlan.code == code))
        if existing is None:
            db.add(
                SubscriptionPlan(
                    code=code,
                    name=name,
                    tier=tier,
                    billing_interval=interval,
                    duration_days=days,
                    price_lkr=price,
                    discount_percent=disc,
                    included_credits=creds,
                    bonus_credits=bonus,
                    daily_request_limit=daily_lim,
                    allowed_model_tiers=tiers,
                    allowed_features=["*"],
                    auto_renew_default=True,
                    description=desc,
                    is_active=True,
                    sort_order=order,
                )
            )

    # 5. One-Time Credit Packages
    packs = [
        ("pack-starter", "Starter 250 Pack", "Ideal quick top-up for chat, PDF & code tasks.", 250, 0, Decimal("690.00"), 365, 1),
        ("pack-creator", "Creator 1,000 Pack", "Includes +100 bonus credits for images, audio & docs.", 1000, 100, Decimal("2290.00"), 365, 2),
        ("pack-studio", "Studio 3,000 Pack", "Includes +450 bonus credits for video & multi-model runs.", 3000, 450, Decimal("5990.00"), 365, 3),
        ("pack-enterprise", "Enterprise 10,000 Pack", "Includes +2,000 bonus credits for heavy team workloads.", 10000, 2000, Decimal("17900.00"), None, 4),
    ]
    for code, name, desc, creds, bonus, price, val_days, order in packs:
        if db.scalar(select(CreditPackage).where(CreditPackage.code == code)) is None:
            db.add(
                CreditPackage(
                    code=code,
                    name=name,
                    description=desc,
                    credits=creds,
                    bonus_credits=bonus,
                    price_lkr=price,
                    validity_days=val_days,
                    is_active=True,
                    sort_order=order,
                )
            )

    # 6. Promotions
    promos = [
        ("NOVA20", "Launch promotion: 20% discount + 100 promotional credits", Decimal("20.00"), 100),
        ("LANKA15", "Sri Lanka creator promo: 15% off + 75 promotional credits", Decimal("15.00"), 75),
    ]
    for code, desc, disc, bonus in promos:
        if db.scalar(select(Promotion).where(Promotion.code == code)) is None:
            db.add(
                Promotion(
                    code=code,
                    description=desc,
                    discount_percent=disc,
                    bonus_credits=bonus,
                    is_active=True,
                )
            )

    # 7. AI Providers & Models (Free Open-Source Default + Self-Hosted + Commercial Paid + Embedded Edge Fallback)
    providers_spec = [
        (
            "ollama",
            "Ollama Open-Source Inference",
            "free_opensource",
            settings.OLLAMA_BASE_URL,
            None,
            "Self-hosted open-source LLM server (Qwen 2.5, Llama 3.2, LLaVA). Requires 8GB-24GB RAM/VRAM GPU host; $0 per-token API fee.",
        ),
        (
            "self_hosted_vllm",
            "OpenAI-Compatible Self-Hosted vLLM",
            "self_hosted",
            settings.SELF_HOSTED_VLLM_BASE_URL or "http://localhost:8001/v1",
            settings.SELF_HOSTED_VLLM_API_KEY or None,
            "High-throughput OpenAI-compatible inference server (vLLM / TGI / LocalAI). Requires dedicated GPU node (e.g., NVIDIA L4/A10G ~$0.60-$1.20/hr).",
        ),
        (
            "openai",
            "OpenAI Commercial Cloud",
            "paid_commercial",
            settings.OPENAI_BASE_URL,
            settings.OPENAI_API_KEY or None,
            "Commercial paid API for GPT-4o, DALL-E 3, Whisper & TTS-1-HD. Requires OPENAI_API_KEY (~$2.50-$10/1M tokens, ~$0.04/image).",
        ),
        (
            "anthropic",
            "Anthropic Claude Cloud",
            "paid_commercial",
            "https://api.anthropic.com",
            settings.ANTHROPIC_API_KEY or None,
            "Commercial paid API for Claude Sonnet coding & deep analysis. Requires ANTHROPIC_API_KEY (~$3-$15/1M tokens).",
        ),
        (
            "replicate_media",
            "Replicate / Cloud GPU Media",
            "paid_commercial",
            "https://api.replicate.com/v1",
            settings.REPLICATE_API_TOKEN or None,
            "Commercial GPU API for Flux Pro images & Wan2.1 / Runway video generation. Requires REPLICATE_API_TOKEN (~$0.03/image, ~$0.20-$0.50/video).",
        ),
        (
            "nova_local_edge",
            "NOVA Embedded Local Engine",
            "embedded_local",
            "local://embedded",
            None,
            "Built-in zero-dependency CPU engine bundled inside NOVA AI backend for guaranteed high-availability fallback, local media synthesis, PDF/CSV/AST processing.",
        ),
    ]
    provider_map = {}
    for slug, name, ptype, url, raw_key, note in providers_spec:
        prov = db.scalar(select(AIProvider).where(AIProvider.slug == slug))
        if prov is None:
            prov = AIProvider(
                slug=slug,
                name=name,
                provider_type=ptype,
                base_url=url,
                api_key_encrypted=encrypt_secret(raw_key) if raw_key else None,
                is_enabled=True,
                health_status="online" if slug == "nova_local_edge" else ("online" if raw_key else "unconfigured"),
                external_requirements_note=note,
            )
            db.add(prov)
            db.flush()
        provider_map[slug] = prov

    models_spec = [
        # Free Open-Source Primary & Backup Models (Ollama)
        ("qwen2.5-7b", "ollama", "qwen2.5:7b", "Qwen 2.5 7B Instruct (Free OS)", "chat", "free", True, True, False, "llama3.2-3b", 1, Decimal("0.0500"), Decimal("0.0000"), 32768),
        ("llama3.2-3b", "ollama", "llama3.2:3b", "Llama 3.2 3B Fast (Free OS)", "chat", "free", True, False, True, "nova-local-core", 1, Decimal("0.0300"), Decimal("0.0000"), 32768),
        ("qwen2.5-coder-7b", "ollama", "qwen2.5-coder:7b", "Qwen 2.5 Coder 7B (Free OS)", "coding", "free", True, True, False, "nova-local-coder", 2, Decimal("0.0600"), Decimal("0.0000"), 32768),
        ("llava-7b-vision", "ollama", "llava:7b", "LLaVA 7B Vision (Free OS)", "vision", "free", True, True, False, "nova-local-vision", 2, Decimal("0.0800"), Decimal("0.0000"), 8192),
        # Self-Hosted OpenAI-Compatible Server
        ("vllm-llama3.1-70b", "self_hosted_vllm", "meta-llama/Llama-3.1-70B-Instruct", "Llama 3.1 70B (Self-Hosted GPU)", "chat", "standard", True, False, False, "qwen2.5-7b", 3, Decimal("0.2200"), Decimal("0.0000"), 65536),
        # Commercial Paid Premium Models
        ("gpt-4o", "openai", "gpt-4o", "OpenAI GPT-4o (Premium)", "multimodal", "premium", False, False, False, "qwen2.5-7b", 6, Decimal("2.4500"), Decimal("0.0000"), 128000),
        ("claude-sonnet-3.7", "anthropic", "claude-3-7-sonnet-latest", "Claude 3.7 Sonnet (Premium Code)", "coding", "premium", False, False, False, "qwen2.5-coder-7b", 7, Decimal("3.1000"), Decimal("0.0000"), 200000),
        ("flux-pro-image", "replicate_media", "black-forest-labs/flux-1.1-pro", "Flux 1.1 Pro HD Image (Paid)", "image", "premium", False, False, False, "nova-local-art", 10, Decimal("0.0000"), Decimal("12.0000"), 4096),
        ("wan2.1-cinema-video", "replicate_media", "wan-video/wan-2.1-t2v-480p", "Wan 2.1 Cinema Video (Premium)", "video", "premium", False, False, False, "nova-local-motion", 20, Decimal("0.0000"), Decimal("45.0000"), 4096),
        ("openai-tts-hd", "openai", "tts-1-hd", "OpenAI Neural TTS HD (Paid)", "voice_tts", "standard", False, False, False, "nova-local-voice", 4, Decimal("0.0000"), Decimal("4.5000"), 4096),
        ("whisper-large-v3", "openai", "whisper-1", "Whisper Large v3 STT (Paid)", "voice_stt", "standard", False, False, False, "nova-local-stt", 3, Decimal("0.0000"), Decimal("3.0000"), 4096),
        # Guaranteed Local Embedded Fallback Models (Always Online)
        ("nova-local-core", "nova_local_edge", "nova-edge-instruct-v1", "NOVA Edge Core (Embedded Free)", "chat", "free", True, False, True, None, 1, Decimal("0.0100"), Decimal("0.0000"), 32768),
        ("nova-local-coder", "nova_local_edge", "nova-edge-coder-v1", "NOVA Edge Coder (Embedded Free)", "coding", "free", True, False, True, None, 1, Decimal("0.0100"), Decimal("0.0000"), 32768),
        ("nova-local-vision", "nova_local_edge", "nova-edge-vision-v1", "NOVA Edge Vision Inspector", "vision", "free", True, False, True, None, 2, Decimal("0.0150"), Decimal("0.0000"), 16384),
        ("nova-local-art", "nova_local_edge", "nova-edge-art-v1", "NOVA Studio Procedural Canvas", "image", "free", True, True, False, None, 4, Decimal("0.0000"), Decimal("0.2000"), 4096),
        ("nova-local-motion", "nova_local_edge", "nova-edge-motion-v1", "NOVA Motion Video Synthesizer", "video", "free", True, True, False, None, 12, Decimal("0.0000"), Decimal("0.6500"), 4096),
        ("nova-local-voice", "nova_local_edge", "nova-edge-tts-v1", "NOVA Formant Voice Synthesizer", "voice_tts", "free", True, True, False, None, 2, Decimal("0.0000"), Decimal("0.1000"), 4096),
        ("nova-local-stt", "nova_local_edge", "nova-edge-stt-v1", "NOVA Acoustic Speech Analyzer", "voice_stt", "free", True, True, False, None, 2, Decimal("0.0000"), Decimal("0.1000"), 4096),
    ]
    for (
        mkey,
        pslug,
        pmodel,
        dname,
        cat,
        tier,
        is_free,
        is_prim,
        is_bak,
        fb_key,
        cred_cost,
        tok_cost,
        call_cost,
        ctx,
    ) in models_spec:
        if db.scalar(select(AIModel).where(AIModel.model_key == mkey)) is None:
            db.add(
                AIModel(
                    provider_id=provider_map[pslug].id,
                    model_key=mkey,
                    provider_model_name=pmodel,
                    display_name=dname,
                    category=cat,
                    tier=tier,
                    is_free_opensource=is_free,
                    is_primary=is_prim,
                    is_backup=is_bak,
                    fallback_model_key=fb_key,
                    credit_cost_per_unit=cred_cost,
                    provider_cost_per_1k_tokens_lkr=tok_cost,
                    provider_cost_per_call_lkr=call_cost,
                    context_window=ctx,
                    is_enabled=True,
                    health_status="online" if pslug == "nova_local_edge" else "standby",
                )
            )

    # 8. All 16 Required AI Services
    features_spec = [
        ("ai_chat", "AI Chat Assistant", "Multi-turn conversational intelligence synchronized across Web & Android.", "qwen2.5-7b", "llama3.2-3b", 1, "free", "Default free Ollama Qwen 2.5 / Llama 3.2; falls back to NOVA Edge Core or routes to GPT-4o / Claude when selected."),
        ("image_generation", "AI Image Generation", "Generate high-resolution visual artwork, brand graphics & illustrations (.PNG).", "nova-local-art", "flux-pro-image", 4, "free", "Local Procedural Canvas included free; connect Replicate/OpenAI API key for photorealistic Flux 1.1 Pro / DALL-E 3 (~$0.03-$0.04/image)."),
        ("video_generation", "AI Video Generation", "Generate animated motion clips & storyboards (.GIF / motion frames).", "nova-local-motion", "wan2.1-cinema-video", 12, "free", "Local Motion Video Synthesizer included; connect Replicate / self-hosted Wan 2.1 GPU server (24GB+ VRAM or ~$0.25/clip) for diffusion cinema."),
        ("voice_assistant", "AI Voice Assistant", "Spoken conversational assistant returning both intelligent text and playable voice audio.", "qwen2.5-7b", "nova-local-voice", 3, "free", "Combines LLM reasoning + TTS audio synthesis; optional ElevenLabs / OpenAI Realtime voice upgrade."),
        ("pdf_assistant", "PDF AI Assistant", "Upload real PDF documents for page-indexed extraction, citation Q&A & executive insights.", "qwen2.5-7b", "nova-local-core", 2, "free", "Uses pypdf server-side extraction + AI Gateway synthesis; zero external PDF SaaS fees."),
        ("web_search", "AI Web Search", "Live search grounding with verified source citations and synthesis.", "qwen2.5-7b", "nova-local-core", 2, "free", "Supports Tavily Search API (~$0.005/search) + live GitHub/PyPI/NPM & curated technical index."),
        ("coding_assistant", "AI Coding Assistant", "Architecture design, code generation, AST syntax validation, debugging & unit tests.", "qwen2.5-coder-7b", "nova-local-coder", 2, "free", "Default Qwen 2.5 Coder 7B + Python AST verifier; optional Claude 3.7 Sonnet / GPT-4o."),
        ("multi_model_arena", "Multiple AI Models", "Compare responses and benchmarks across multiple AI models on the same prompt.", "qwen2.5-7b", "llama3.2-3b", 3, "free", "Executes side-by-side comparison across selected primary and secondary models."),
        ("image_understanding", "Image Understanding", "Upload images for computer-vision metadata, color/composition & visual scene analysis.", "llava-7b-vision", "nova-local-vision", 2, "free", "Pillow image inspection + Ollama LLaVA 7B or GPT-4o Vision API."),
        ("text_summarization", "Text Summarization", "Condense long articles, transcripts & reports into executive briefs and action items.", "qwen2.5-7b", "llama3.2-3b", 1, "free", "Supports executive paragraph, bullet points & compression metrics."),
        ("translation", "Translation", "Context-aware multilingual translation including English, Sinhala (සිංහල), Tamil (தமிழ்) & global languages.", "qwen2.5-7b", "nova-local-core", 1, "free", "LLM neural translation + built-in Sinhala/Tamil/global terminology support."),
        ("document_generation", "Document Generation", "Generate formatted proposals, technical specs & contracts exported as real downloadable PDF & Markdown.", "qwen2.5-7b", "nova-local-core", 3, "free", "Server-side ReportLab PDF typesetting engine included at $0 external cost."),
        ("speech_to_text", "Speech-to-Text", "Transcribe uploaded WAV/audio recordings with acoustic signal metrics & timestamps.", "nova-local-stt", "whisper-large-v3", 2, "free", "Supports OpenAI Whisper / local faster-whisper + built-in WAV PCM acoustic analyzer."),
        ("text_to_speech", "Text-to-Speech", "Convert text scripts into downloadable playable WAV speech audio.", "nova-local-voice", "openai-tts-hd", 2, "free", "Built-in multi-profile WAV synthesizer + optional OpenAI TTS-1-HD / ElevenLabs."),
        ("file_analysis", "File Analysis", "Upload CSV, JSON, code, logs, or PDF files for statistical profiling, anomalies & AI recommendations.", "qwen2.5-7b", "nova-local-core", 2, "free", "Server-side statistical parser + AI Gateway narrative synthesis."),
        ("smart_research", "Smart AI Research Assistant", "Multi-stage topic decomposition, evidence matrix, risk analysis & downloadable research brief PDF.", "qwen2.5-7b", "nova-local-core", 4, "free", "Autonomous multi-section research compiler with PDF deliverable generation."),
    ]
    for fcode, dname, desc, prim, bak, ccost, min_tier, ext_note in features_spec:
        if db.get(AIFeatureConfig, fcode) is None:
            db.add(
                AIFeatureConfig(
                    feature_code=fcode,
                    display_name=dname,
                    description=desc,
                    primary_model_key=prim,
                    backup_model_key=bak,
                    credit_cost=ccost,
                    min_plan_tier=min_tier,
                    is_enabled=True,
                    external_provider_note=ext_note,
                )
            )

    # 9. System Settings
    default_settings = [
        ("signup_free_credits", {"credits": 50, "expiry_days": 90}, "Free welcome credits granted automatically to new users."),
        ("credit_accounting_value_lkr", {"lkr_per_credit": 2.50}, "Estimated LKR value per credit used for AI feature profitability attribution."),
        ("platform_config", {"maintenance_mode": False, "registration_enabled": True, "sandbox_payments_banner": True}, "Global application runtime flags."),
    ]
    for key, val, desc in default_settings:
        if db.get(SystemSetting, key) is None:
            db.add(SystemSetting(key=key, value_json=val, description=desc))

    db.commit()
