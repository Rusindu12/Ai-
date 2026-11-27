from __future__ import annotations

from contextlib import asynccontextmanager
from pathlib import Path
from typing import AsyncGenerator, Dict, Any

from fastapi import FastAPI, HTTPException, Request, Response
from fastapi.middleware.cors import CORSMiddleware
from fastapi.responses import FileResponse

from app.api.admin_routes import router as admin_router
from app.api.ai_routes import router as ai_router
from app.api.auth_routes import router as auth_router
from app.api.billing_routes import router as billing_router
from app.core.cache import redis_runtime
from app.core.config import BACKEND_ROOT, settings
from app.db.seed import seed_initial_data
from app.db.session import apply_schema_ddl, database_health, get_session_factory


def initialize_platform_database() -> None:
    apply_schema_ddl()
    session_factory = get_session_factory()
    with session_factory() as db:
        seed_initial_data(db)


@asynccontextmanager
async def lifespan(_app: FastAPI) -> AsyncGenerator[None, None]:
    initialize_platform_database()
    yield


app = FastAPI(
    title="NOVA AI Unified Platform API",
    description="Production Backend, Secure AI Gateway, Credit Engine, Payment Gateway & Double-Entry Financial System for NOVA AI (Web + Android APK).",
    version="1.0.0",
    lifespan=lifespan,
)

app.add_middleware(
    CORSMiddleware,
    allow_origins=settings.cors_origins_list,
    allow_credentials=True,
    allow_methods=["*"],
    allow_headers=["*"],
)


@app.middleware("http")
async def security_headers_middleware(request: Request, call_next: Any) -> Response:
    response: Response = await call_next(request)
    response.headers["X-Content-Type-Options"] = "nosniff"
    response.headers["Referrer-Policy"] = "strict-origin-when-cross-origin"
    return response


@app.get("/api/health")
def health_endpoint() -> Dict[str, Any]:
    apk_path = BACKEND_ROOT.parent / "releases" / "NOVA-AI.apk"
    return {
        "platform": "NOVA AI",
        "status": "healthy",
        "database": database_health(),
        "redis": redis_runtime.health(),
        "apk_available": apk_path.exists(),
        "apk_size_bytes": apk_path.stat().st_size if apk_path.exists() else 0,
    }


@app.get("/api/downloads/apk")
def download_android_apk() -> FileResponse:
    apk_path = BACKEND_ROOT.parent / "releases" / "NOVA-AI.apk"
    if not apk_path.exists():
        raise HTTPException(status_code=404, detail="NOVA-AI.apk is currently being built. Check releases/NOVA-AI.apk.")
    return FileResponse(
        path=str(apk_path),
        media_type="application/vnd.android.package-archive",
        filename="NOVA-AI.apk",
    )


app.include_router(auth_router)
app.include_router(ai_router)
app.include_router(billing_router)
app.include_router(admin_router)
