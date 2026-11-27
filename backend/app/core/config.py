from __future__ import annotations

import base64
import hashlib
from pathlib import Path
from typing import List

from pydantic_settings import BaseSettings, SettingsConfigDict

BACKEND_ROOT = Path(__file__).resolve().parents[2]
ENV_FILE = BACKEND_ROOT / ".env"


class Settings(BaseSettings):
    model_config = SettingsConfigDict(
        env_file=str(ENV_FILE) if ENV_FILE.exists() else None,
        env_file_encoding="utf-8",
        extra="ignore",
    )

    APP_NAME: str = "NOVA AI"
    APP_ENV: str = "development"
    BACKEND_HOST: str = "0.0.0.0"
    BACKEND_PORT: int = 8000
    WEB_ORIGIN: str = "http://localhost:3000"
    CORS_ALLOW_ORIGINS: str = "*"

    JWT_SECRET_KEY: str = "dev-insecure-change-in-production-immediately-64chars"
    JWT_ACCESS_TOKEN_EXPIRE_MINUTES: int = 120
    JWT_REFRESH_TOKEN_EXPIRE_DAYS: int = 30
    ENCRYPTION_MASTER_KEY: str = ""

    # Strictly server-side one-time bootstrap credential; never hardcoded in code.
    ADMIN_BOOTSTRAP_CODE: str = ""
    ADMIN_BOOTSTRAP_MAX_ATTEMPTS: int = 5
    ADMIN_BOOTSTRAP_LOCKOUT_MINUTES: int = 30

    DATABASE_URL: str = ""
    EMBEDDED_PG_DATA_DIR: str = "/tmp/nova_ai_pgdata"
    REDIS_URL: str = "redis://localhost:6379/0"

    GOOGLE_OAUTH_CLIENT_ID: str = ""
    FIREBASE_PROJECT_ID: str = ""
    ALLOW_DEV_GOOGLE_AUTH: bool = True

    OLLAMA_BASE_URL: str = "http://localhost:11434"
    SELF_HOSTED_VLLM_BASE_URL: str = ""
    SELF_HOSTED_VLLM_API_KEY: str = ""
    OPENAI_API_KEY: str = ""
    OPENAI_BASE_URL: str = "https://api.openai.com/v1"
    ANTHROPIC_API_KEY: str = ""
    OPENROUTER_API_KEY: str = ""
    REPLICATE_API_TOKEN: str = ""
    ELEVENLABS_API_KEY: str = ""
    TAVILY_SEARCH_API_KEY: str = ""

    PAYMENT_DEFAULT_CURRENCY: str = "LKR"
    PAYMENT_SANDBOX_MODE: bool = True
    SANDBOX_WEBHOOK_SECRET: str = "sandbox-webhook-signing-secret"
    PAYHERE_MERCHANT_ID: str = ""
    PAYHERE_MERCHANT_SECRET: str = ""
    PAYHERE_CHECKOUT_URL: str = "https://sandbox.payhere.lk/pay/checkout"
    STRIPE_SECRET_KEY: str = ""
    STRIPE_WEBHOOK_SECRET: str = ""

    STORAGE_DIR: str = str(BACKEND_ROOT / "storage")

    @property
    def cors_origins_list(self) -> List[str]:
        if self.CORS_ALLOW_ORIGINS.strip() == "*":
            return ["*"]
        return [o.strip() for o in self.CORS_ALLOW_ORIGINS.split(",") if o.strip()]

    @property
    def fernet_key(self) -> bytes:
        if self.ENCRYPTION_MASTER_KEY and len(self.ENCRYPTION_MASTER_KEY) == 44:
            return self.ENCRYPTION_MASTER_KEY.encode("utf-8")
        digest = hashlib.sha256(self.JWT_SECRET_KEY.encode("utf-8")).digest()
        return base64.urlsafe_b64encode(digest)


settings = Settings()
