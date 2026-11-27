from __future__ import annotations

import asyncio
import json
import uuid
from pathlib import Path
from typing import Any, Dict, List, Optional

from fastapi import (
    APIRouter,
    Depends,
    File,
    Form,
    HTTPException,
    Query,
    UploadFile,
    WebSocket,
    WebSocketDisconnect,
)
from fastapi.responses import FileResponse
from pydantic import BaseModel, Field
from sqlalchemy import desc, func, select
from sqlalchemy.orm import Session

from app.api.deps import get_current_user
from app.core.security import decode_jwt_token
from app.db.models import (
    AIFeatureConfig,
    AIModel,
    AIProvider,
    AIUsageLog,
    Conversation,
    GeneratedAsset,
    Message,
    User,
    utcnow,
)
from app.db.session import get_db, get_session_factory
from app.services.ai_features import (
    run_document_generation,
    run_file_analysis,
    run_image_generation,
    run_image_understanding,
    run_multi_model_comparison,
    run_pdf_assistant,
    run_smart_research,
    run_speech_to_text,
    run_text_to_speech,
    run_video_generation,
    run_voice_assistant,
    run_web_search,
)
from app.services.ai_gateway import (
    AIGatewayError,
    PlanTierAccessError,
    execute_routed_ai_operation,
)
from app.services.ledger import InsufficientCreditsError

router = APIRouter(tags=["AI Gateway, Chat & 16 AI Services"])

MAX_UPLOAD_BYTES = 15 * 1024 * 1024  # 15 MB upload guardrail


class ChatRequest(BaseModel):
    message: str = Field(..., min_length=1, max_length=16000)
    conversation_id: Optional[str] = None
    model_key: Optional[str] = None
    idempotency_key: Optional[str] = None


class ConversationCreateRequest(BaseModel):
    title: str = Field(default="New NOVA Chat", max_length=180)
    model_key: str = Field(default="qwen2.5-7b", max_length=96)


class ImageGenRequest(BaseModel):
    prompt: str = Field(..., min_length=2, max_length=2000)
    style: str = Field(default="cyberpunk_aurora", max_length=64)
    width: int = Field(default=768, ge=256, le=1024)
    height: int = Field(default=768, ge=256, le=1024)
    model_key: Optional[str] = None


class VideoGenRequest(BaseModel):
    prompt: str = Field(..., min_length=2, max_length=2000)
    duration_seconds: int = Field(default=3, ge=2, le=4)
    model_key: Optional[str] = None


class VoiceAssistantRequest(BaseModel):
    prompt: str = Field(..., min_length=1, max_length=4000)
    voice_profile: str = Field(default="nova_female")
    model_key: Optional[str] = None


class WebSearchRequest(BaseModel):
    query: str = Field(..., min_length=2, max_length=600)
    model_key: Optional[str] = None


class CodingRequest(BaseModel):
    prompt: str = Field(..., min_length=2, max_length=8000)
    language: str = Field(default="python", max_length=32)
    model_key: Optional[str] = None


class MultiModelRequest(BaseModel):
    prompt: str = Field(..., min_length=2, max_length=4000)
    model_keys: List[str] = Field(default_factory=lambda: ["qwen2.5-7b", "llama3.2-3b"])


class SummarizeRequest(BaseModel):
    text: str = Field(..., min_length=10, max_length=30000)
    style: str = Field(default="executive")
    model_key: Optional[str] = None


class TranslateRequest(BaseModel):
    text: str = Field(..., min_length=1, max_length=15000)
    source_lang: str = Field(default="auto", max_length=16)
    target_lang: str = Field(default="si", max_length=16)
    model_key: Optional[str] = None


class DocumentGenRequest(BaseModel):
    topic: str = Field(..., min_length=3, max_length=2000)
    doc_type: str = Field(default="Business Proposal", max_length=96)
    model_key: Optional[str] = None


class TtsRequest(BaseModel):
    text: str = Field(..., min_length=1, max_length=3000)
    voice_profile: str = Field(default="nova_female")
    model_key: Optional[str] = None


class SmartResearchRequest(BaseModel):
    topic: str = Field(..., min_length=3, max_length=2000)
    depth: str = Field(default="deep")
    model_key: Optional[str] = None


def _handle_ai_exceptions(exc: Exception) -> HTTPException:
    if isinstance(exc, InsufficientCreditsError):
        return HTTPException(
            status_code=402,
            detail={
                "error": "insufficient_credits",
                "message": str(exc),
                "required": exc.required,
                "available": exc.available,
            },
        )
    if isinstance(exc, PlanTierAccessError):
        return HTTPException(status_code=403, detail=str(exc))
    if isinstance(exc, AIGatewayError):
        return HTTPException(status_code=503, detail=str(exc))
    return HTTPException(status_code=400, detail=str(exc))


@router.get("/api/ai/catalog")
def get_ai_catalog(db: Session = Depends(get_db)) -> Dict[str, Any]:
    providers = {p.id: p for p in db.scalars(select(AIProvider)).all()}
    models = db.scalars(select(AIModel).where(AIModel.is_enabled.is_(True)).order_by(AIModel.tier, AIModel.display_name)).all()
    features = db.scalars(select(AIFeatureConfig).order_by(AIFeatureConfig.feature_code)).all()

    return {
        "models": [
            {
                "model_key": m.model_key,
                "display_name": m.display_name,
                "category": m.category,
                "tier": m.tier,
                "is_free_opensource": m.is_free_opensource,
                "is_primary": m.is_primary,
                "is_backup": m.is_backup,
                "fallback_model_key": m.fallback_model_key,
                "credit_cost_per_unit": m.credit_cost_per_unit,
                "context_window": m.context_window,
                "health_status": m.health_status,
                "provider_slug": providers[m.provider_id].slug if m.provider_id in providers else "unknown",
                "provider_name": providers[m.provider_id].name if m.provider_id in providers else "Unknown",
                "provider_type": providers[m.provider_id].provider_type if m.provider_id in providers else "unknown",
            }
            for m in models
        ],
        "features": [
            {
                "feature_code": f.feature_code,
                "display_name": f.display_name,
                "description": f.description,
                "primary_model_key": f.primary_model_key,
                "backup_model_key": f.backup_model_key,
                "credit_cost": f.credit_cost,
                "min_plan_tier": f.min_plan_tier,
                "is_enabled": f.is_enabled,
                "external_provider_note": f.external_provider_note,
            }
            for f in features
        ],
    }


@router.get("/api/ai/conversations")
def list_conversations(
    current_user: User = Depends(get_current_user),
    db: Session = Depends(get_db),
) -> Dict[str, Any]:
    convs = db.scalars(
        select(Conversation)
        .where(Conversation.user_id == current_user.id)
        .order_by(desc(Conversation.is_pinned), desc(Conversation.updated_at))
        .limit(100)
    ).all()
    return {
        "conversations": [
            {
                "id": str(c.id),
                "title": c.title,
                "model_key": c.model_key,
                "is_pinned": c.is_pinned,
                "created_at": c.created_at.isoformat(),
                "updated_at": c.updated_at.isoformat(),
            }
            for c in convs
        ]
    }


@router.post("/api/ai/conversations", status_code=201)
def create_conversation(
    body: ConversationCreateRequest,
    current_user: User = Depends(get_current_user),
    db: Session = Depends(get_db),
) -> Dict[str, Any]:
    conv = Conversation(
        user_id=current_user.id,
        title=body.title.strip() or "New NOVA Chat",
        model_key=body.model_key,
    )
    db.add(conv)
    db.commit()
    db.refresh(conv)
    return {
        "id": str(conv.id),
        "title": conv.title,
        "model_key": conv.model_key,
        "created_at": conv.created_at.isoformat(),
    }


@router.get("/api/ai/conversations/{conversation_id}/messages")
def get_conversation_messages(
    conversation_id: uuid.UUID,
    current_user: User = Depends(get_current_user),
    db: Session = Depends(get_db),
) -> Dict[str, Any]:
    conv = db.get(Conversation, conversation_id)
    if conv is None or conv.user_id != current_user.id:
        raise HTTPException(status_code=404, detail="Conversation not found.")
    msgs = db.scalars(
        select(Message)
        .where(Message.conversation_id == conv.id)
        .order_by(Message.created_at.asc())
    ).all()
    return {
        "conversation": {
            "id": str(conv.id),
            "title": conv.title,
            "model_key": conv.model_key,
        },
        "messages": [
            {
                "id": str(m.id),
                "role": m.role,
                "content": m.content,
                "model_key": m.model_key,
                "provider_slug": m.provider_slug,
                "credits_charged": m.credits_charged,
                "created_at": m.created_at.isoformat(),
            }
            for m in msgs
        ],
    }


@router.delete("/api/ai/conversations/{conversation_id}")
def delete_conversation(
    conversation_id: uuid.UUID,
    current_user: User = Depends(get_current_user),
    db: Session = Depends(get_db),
) -> Dict[str, Any]:
    conv = db.get(Conversation, conversation_id)
    if conv is None or conv.user_id != current_user.id:
        raise HTTPException(status_code=404, detail="Conversation not found.")
    db.delete(conv)
    db.commit()
    return {"status": "deleted"}


# 1. AI CHAT ASSISTANT
@router.post("/api/ai/chat")
def send_chat_message(
    body: ChatRequest,
    current_user: User = Depends(get_current_user),
    db: Session = Depends(get_db),
) -> Dict[str, Any]:
    conv: Optional[Conversation] = None
    if body.conversation_id:
        conv = db.get(Conversation, uuid.UUID(body.conversation_id))
        if conv is None or conv.user_id != current_user.id:
            raise HTTPException(status_code=404, detail="Conversation not found.")
    else:
        auto_title = body.message.strip().splitlines()[0][:65] or "NOVA AI Chat"
        conv = Conversation(
            user_id=current_user.id,
            title=auto_title,
            model_key=body.model_key or "qwen2.5-7b",
        )
        db.add(conv)
        db.commit()
        db.refresh(conv)

    past_msgs = db.scalars(
        select(Message)
        .where(Message.conversation_id == conv.id)
        .order_by(Message.created_at.asc())
        .limit(20)
    ).all()
    history_payload = [{"role": m.role, "content": m.content} for m in past_msgs]
    history_payload.append({"role": "user", "content": body.message})

    try:
        res = execute_routed_ai_operation(
            db,
            user=current_user,
            feature_code="ai_chat",
            requested_model_key=body.model_key or conv.model_key,
            messages=history_payload,
            idempotency_key=body.idempotency_key,
            conversation_id=conv.id,
        )
    except Exception as exc:
        raise _handle_ai_exceptions(exc) from exc

    reply_text = res["result"]["text"]
    user_msg = Message(
        conversation_id=conv.id,
        user_id=current_user.id,
        role="user",
        content=body.message,
        credits_charged=0,
    )
    asst_msg = Message(
        conversation_id=conv.id,
        user_id=current_user.id,
        role="assistant",
        content=reply_text,
        model_key=res["executed_model"],
        provider_slug=res["provider"],
        credits_charged=res["credits_charged"],
    )
    conv.model_key = body.model_key or conv.model_key
    conv.updated_at = utcnow()
    db.add_all([user_msg, asst_msg])
    db.commit()

    return {
        "conversation_id": str(conv.id),
        "conversation_title": conv.title,
        "user_message_id": str(user_msg.id),
        "assistant_message": {
            "id": str(asst_msg.id),
            "role": "assistant",
            "content": reply_text,
            "model_key": res["executed_model"],
            "model_name": res["executed_model_name"],
            "provider": res["provider"],
            "fallback_used": res["fallback_used"],
            "attempted_models": res["attempted_models"],
            "credits_charged": res["credits_charged"],
            "created_at": asst_msg.created_at.isoformat(),
        },
        "remaining_credits": res["remaining_credits"],
        "latency_ms": res["latency_ms"],
    }


# WEBSOCKET STREAMING CHAT SYNC
@router.websocket("/api/ws/chat")
async def websocket_chat_endpoint(websocket: WebSocket, token: str = Query(...)) -> None:
    await websocket.accept()
    session_factory = get_session_factory()
    db = session_factory()
    try:
        claims = decode_jwt_token(token, expected_type="access")
        user = db.get(User, uuid.UUID(claims["sub"]))
        if user is None or user.is_suspended or user.deleted_at is not None:
            await websocket.send_json({"type": "error", "message": "Unauthorized"})
            await websocket.close()
            return

        while True:
            raw = await websocket.receive_text()
            data = json.loads(raw)
            prompt = str(data.get("message", "")).strip()
            model_key = data.get("model_key") or "qwen2.5-7b"
            if not prompt:
                continue
            try:
                res = execute_routed_ai_operation(
                    db,
                    user=user,
                    feature_code="ai_chat",
                    requested_model_key=model_key,
                    messages=[{"role": "user", "content": prompt}],
                )
                full_text = res["result"]["text"]
                words = full_text.split(" ")
                for i in range(0, len(words), 4):
                    chunk = " ".join(words[i : i + 4]) + (" " if i + 4 < len(words) else "")
                    await websocket.send_json({"type": "delta", "content": chunk})
                    await asyncio.sleep(0.015)
                await websocket.send_json(
                    {
                        "type": "done",
                        "executed_model": res["executed_model"],
                        "fallback_used": res["fallback_used"],
                        "credits_charged": res["credits_charged"],
                        "remaining_credits": res["remaining_credits"],
                    }
                )
            except Exception as exc:
                await websocket.send_json({"type": "error", "message": str(exc)})
    except WebSocketDisconnect:
        pass
    finally:
        db.close()


# 2. AI IMAGE GENERATION
@router.post("/api/ai/image")
def api_image_generation(
    body: ImageGenRequest,
    current_user: User = Depends(get_current_user),
    db: Session = Depends(get_db),
) -> Dict[str, Any]:
    try:
        return run_image_generation(
            db,
            user=current_user,
            prompt=body.prompt,
            style=body.style,
            width=body.width,
            height=body.height,
            requested_model_key=body.model_key,
        )
    except Exception as exc:
        raise _handle_ai_exceptions(exc) from exc


# 3. AI VIDEO GENERATION
@router.post("/api/ai/video")
def api_video_generation(
    body: VideoGenRequest,
    current_user: User = Depends(get_current_user),
    db: Session = Depends(get_db),
) -> Dict[str, Any]:
    try:
        return run_video_generation(
            db,
            user=current_user,
            prompt=body.prompt,
            duration_seconds=body.duration_seconds,
            requested_model_key=body.model_key,
        )
    except Exception as exc:
        raise _handle_ai_exceptions(exc) from exc


# 4. AI VOICE ASSISTANT
@router.post("/api/ai/voice-assistant")
def api_voice_assistant(
    body: VoiceAssistantRequest,
    current_user: User = Depends(get_current_user),
    db: Session = Depends(get_db),
) -> Dict[str, Any]:
    try:
        return run_voice_assistant(
            db,
            user=current_user,
            prompt=body.prompt,
            voice_profile=body.voice_profile,
            requested_model_key=body.model_key,
        )
    except Exception as exc:
        raise _handle_ai_exceptions(exc) from exc


# 5. PDF AI ASSISTANT
@router.post("/api/ai/pdf-assistant")
async def api_pdf_assistant(
    file: UploadFile = File(...),
    question: str = Form("Summarize the key points and conclusions of this PDF."),
    model_key: Optional[str] = Form(None),
    current_user: User = Depends(get_current_user),
    db: Session = Depends(get_db),
) -> Dict[str, Any]:
    fname = file.filename or "document.pdf"
    if not fname.lower().endswith(".pdf"):
        raise HTTPException(status_code=400, detail="Only .pdf files are accepted by PDF AI Assistant.")
    raw = await file.read()
    if not raw or len(raw) > MAX_UPLOAD_BYTES:
        raise HTTPException(status_code=400, detail="PDF file must be non-empty and under 15 MB.")
    try:
        return run_pdf_assistant(
            db,
            user=current_user,
            pdf_bytes=raw,
            filename=fname,
            question=question,
            requested_model_key=model_key,
        )
    except Exception as exc:
        raise _handle_ai_exceptions(exc) from exc


# 6. AI WEB SEARCH
@router.post("/api/ai/web-search")
def api_web_search(
    body: WebSearchRequest,
    current_user: User = Depends(get_current_user),
    db: Session = Depends(get_db),
) -> Dict[str, Any]:
    try:
        return run_web_search(
            db,
            user=current_user,
            query=body.query,
            requested_model_key=body.model_key,
        )
    except Exception as exc:
        raise _handle_ai_exceptions(exc) from exc


# 7. AI CODING ASSISTANT
@router.post("/api/ai/coding")
def api_coding_assistant(
    body: CodingRequest,
    current_user: User = Depends(get_current_user),
    db: Session = Depends(get_db),
) -> Dict[str, Any]:
    try:
        return execute_routed_ai_operation(
            db,
            user=current_user,
            feature_code="coding_assistant",
            requested_model_key=body.model_key,
            messages=[
                {"role": "system", "content": f"Write clean, production-grade {body.language} code with explanation."},
                {"role": "user", "content": body.prompt},
            ],
            extra_context={"language": body.language},
        )
    except Exception as exc:
        raise _handle_ai_exceptions(exc) from exc


# 8. MULTIPLE AI MODELS
@router.post("/api/ai/multi-model")
def api_multi_model(
    body: MultiModelRequest,
    current_user: User = Depends(get_current_user),
    db: Session = Depends(get_db),
) -> Dict[str, Any]:
    try:
        return run_multi_model_comparison(
            db,
            user=current_user,
            prompt=body.prompt,
            model_keys=body.model_keys,
        )
    except Exception as exc:
        raise _handle_ai_exceptions(exc) from exc


# 9. IMAGE UNDERSTANDING
@router.post("/api/ai/image-understanding")
async def api_image_understanding(
    file: UploadFile = File(...),
    question: str = Form("Describe this image, its visual composition, and color palette."),
    model_key: Optional[str] = Form(None),
    current_user: User = Depends(get_current_user),
    db: Session = Depends(get_db),
) -> Dict[str, Any]:
    fname = file.filename or "image.png"
    ext = Path(fname).suffix.lower()
    if ext not in (".png", ".jpg", ".jpeg", ".webp", ".gif", ".bmp"):
        raise HTTPException(status_code=400, detail="Unsupported image format. Upload PNG, JPG, WEBP, or GIF.")
    raw = await file.read()
    if not raw or len(raw) > MAX_UPLOAD_BYTES:
        raise HTTPException(status_code=400, detail="Image must be non-empty and under 15 MB.")
    try:
        return run_image_understanding(
            db,
            user=current_user,
            image_bytes=raw,
            filename=fname,
            question=question,
            requested_model_key=model_key,
        )
    except Exception as exc:
        raise _handle_ai_exceptions(exc) from exc


# 10. TEXT SUMMARIZATION
@router.post("/api/ai/summarize")
def api_summarize(
    body: SummarizeRequest,
    current_user: User = Depends(get_current_user),
    db: Session = Depends(get_db),
) -> Dict[str, Any]:
    try:
        return execute_routed_ai_operation(
            db,
            user=current_user,
            feature_code="text_summarization",
            requested_model_key=body.model_key,
            messages=[
                {"role": "system", "content": f"Summarize the text in {body.style} style with key takeaways."},
                {"role": "user", "content": body.text},
            ],
            extra_context={"style": body.style},
        )
    except Exception as exc:
        raise _handle_ai_exceptions(exc) from exc


# 11. TRANSLATION
@router.post("/api/ai/translate")
def api_translate(
    body: TranslateRequest,
    current_user: User = Depends(get_current_user),
    db: Session = Depends(get_db),
) -> Dict[str, Any]:
    try:
        return execute_routed_ai_operation(
            db,
            user=current_user,
            feature_code="translation",
            requested_model_key=body.model_key,
            messages=[
                {
                    "role": "system",
                    "content": f"Translate accurately from {body.source_lang} to {body.target_lang}.",
                },
                {"role": "user", "content": body.text},
            ],
            extra_context={"source_lang": body.source_lang, "target_lang": body.target_lang},
        )
    except Exception as exc:
        raise _handle_ai_exceptions(exc) from exc


# 12. DOCUMENT GENERATION
@router.post("/api/ai/document")
def api_document_generation(
    body: DocumentGenRequest,
    current_user: User = Depends(get_current_user),
    db: Session = Depends(get_db),
) -> Dict[str, Any]:
    try:
        return run_document_generation(
            db,
            user=current_user,
            topic=body.topic,
            doc_type=body.doc_type,
            requested_model_key=body.model_key,
        )
    except Exception as exc:
        raise _handle_ai_exceptions(exc) from exc


# 13. SPEECH-TO-TEXT
@router.post("/api/ai/speech-to-text")
async def api_speech_to_text(
    file: UploadFile = File(...),
    language_hint: str = Form("en"),
    model_key: Optional[str] = Form(None),
    current_user: User = Depends(get_current_user),
    db: Session = Depends(get_db),
) -> Dict[str, Any]:
    fname = file.filename or "recording.wav"
    ext = Path(fname).suffix.lower()
    if ext not in (".wav", ".mp3", ".m4a", ".ogg", ".webm", ".flac"):
        raise HTTPException(status_code=400, detail="Unsupported audio file extension.")
    raw = await file.read()
    if not raw or len(raw) > MAX_UPLOAD_BYTES:
        raise HTTPException(status_code=400, detail="Audio file must be non-empty and under 15 MB.")
    try:
        return run_speech_to_text(
            db,
            user=current_user,
            audio_bytes=raw,
            filename=fname,
            language_hint=language_hint,
            requested_model_key=model_key,
        )
    except Exception as exc:
        raise _handle_ai_exceptions(exc) from exc


# 14. TEXT-TO-SPEECH
@router.post("/api/ai/text-to-speech")
def api_text_to_speech(
    body: TtsRequest,
    current_user: User = Depends(get_current_user),
    db: Session = Depends(get_db),
) -> Dict[str, Any]:
    try:
        return run_text_to_speech(
            db,
            user=current_user,
            text=body.text,
            voice_profile=body.voice_profile,
            requested_model_key=body.model_key,
        )
    except Exception as exc:
        raise _handle_ai_exceptions(exc) from exc


# 15. FILE ANALYSIS
@router.post("/api/ai/file-analysis")
async def api_file_analysis(
    file: UploadFile = File(...),
    question: str = Form("Analyze structure, statistics, anomalies, and actionable recommendations."),
    model_key: Optional[str] = Form(None),
    current_user: User = Depends(get_current_user),
    db: Session = Depends(get_db),
) -> Dict[str, Any]:
    fname = file.filename or "dataset.csv"
    raw = await file.read()
    if not raw or len(raw) > MAX_UPLOAD_BYTES:
        raise HTTPException(status_code=400, detail="Uploaded file must be non-empty and under 15 MB.")
    try:
        return run_file_analysis(
            db,
            user=current_user,
            file_bytes=raw,
            filename=fname,
            question=question,
            requested_model_key=model_key,
        )
    except Exception as exc:
        raise _handle_ai_exceptions(exc) from exc


# 16. SMART AI RESEARCH ASSISTANT
@router.post("/api/ai/smart-research")
def api_smart_research(
    body: SmartResearchRequest,
    current_user: User = Depends(get_current_user),
    db: Session = Depends(get_db),
) -> Dict[str, Any]:
    try:
        return run_smart_research(
            db,
            user=current_user,
            topic=body.topic,
            depth=body.depth,
            requested_model_key=body.model_key,
        )
    except Exception as exc:
        raise _handle_ai_exceptions(exc) from exc


# GENERATED ASSETS & USER TELEMETRY
@router.get("/api/assets")
def list_user_assets(
    current_user: User = Depends(get_current_user),
    db: Session = Depends(get_db),
) -> Dict[str, Any]:
    assets = db.scalars(
        select(GeneratedAsset)
        .where(GeneratedAsset.user_id == current_user.id)
        .order_by(desc(GeneratedAsset.created_at))
        .limit(100)
    ).all()
    return {
        "assets": [
            {
                "id": str(a.id),
                "feature_code": a.feature_code,
                "asset_type": a.asset_type,
                "title": a.title,
                "prompt": a.prompt,
                "mime_type": a.mime_type,
                "file_size_bytes": a.file_size_bytes,
                "model_key": a.model_key,
                "download_url": f"/api/assets/{a.id}/content",
                "metadata": a.metadata_json,
                "created_at": a.created_at.isoformat(),
            }
            for a in assets
        ]
    }


@router.get("/api/assets/{asset_id}/content")
def download_asset_content(
    asset_id: uuid.UUID,
    current_user: User = Depends(get_current_user),
    db: Session = Depends(get_db),
) -> FileResponse:
    asset = db.get(GeneratedAsset, asset_id)
    if asset is None or (asset.user_id != current_user.id and current_user.role not in ("admin", "super_admin")):
        raise HTTPException(status_code=404, detail="Asset not found.")
    path = Path(asset.file_path)
    if not path.exists():
        raise HTTPException(status_code=404, detail="Asset file missing from storage.")
    return FileResponse(path=str(path), media_type=asset.mime_type, filename=path.name)


@router.delete("/api/assets/{asset_id}")
def delete_user_asset(
    asset_id: uuid.UUID,
    current_user: User = Depends(get_current_user),
    db: Session = Depends(get_db),
) -> Dict[str, Any]:
    asset = db.get(GeneratedAsset, asset_id)
    if asset is None or asset.user_id != current_user.id:
        raise HTTPException(status_code=404, detail="Asset not found.")
    path = Path(asset.file_path)
    if path.exists():
        try:
            path.unlink()
        except OSError:
            pass
    db.delete(asset)
    db.commit()
    return {"status": "deleted"}


@router.get("/api/ai/usage")
def get_user_usage_dashboard(
    current_user: User = Depends(get_current_user),
    db: Session = Depends(get_db),
) -> Dict[str, Any]:
    logs = db.scalars(
        select(AIUsageLog)
        .where(AIUsageLog.user_id == current_user.id)
        .order_by(desc(AIUsageLog.created_at))
        .limit(50)
    ).all()
    by_feature = db.execute(
        select(
            AIUsageLog.feature_code,
            func.count(AIUsageLog.id),
            func.coalesce(func.sum(AIUsageLog.credits_charged), 0),
        )
        .where(AIUsageLog.user_id == current_user.id, AIUsageLog.status == "succeeded")
        .group_by(AIUsageLog.feature_code)
    ).all()

    return {
        "feature_summary": [
            {"feature_code": f, "requests": int(c), "credits_used": int(cr)} for f, c, cr in by_feature
        ],
        "recent_requests": [
            {
                "id": str(l.id),
                "feature_code": l.feature_code,
                "executed_model_key": l.executed_model_key,
                "provider_slug": l.provider_slug,
                "fallback_used": l.fallback_used,
                "credits_charged": l.credits_charged,
                "latency_ms": l.latency_ms,
                "status": l.status,
                "created_at": l.created_at.isoformat(),
            }
            for l in logs
        ],
    }
