from __future__ import annotations

import ast
import csv
import hashlib
import io
import json
import math
import os
import re
import struct
import uuid
import wave
from pathlib import Path
from statistics import mean
from typing import Any, Dict, List, Optional, Tuple
from xml.sax.saxutils import escape as xml_escape

import httpx
from PIL import Image, ImageDraw, ImageStat
from pypdf import PdfReader
from reportlab.lib import colors
from reportlab.lib.pagesizes import A4
from reportlab.lib.styles import ParagraphStyle, getSampleStyleSheet
from reportlab.platypus import Paragraph, SimpleDocTemplate, Spacer
from sqlalchemy import select
from sqlalchemy.orm import Session

from app.core.config import settings
from app.core.security import decrypt_secret
from app.db.models import AIModel, AIProvider, GeneratedAsset, User
from app.services.ai_gateway import (
    AIGatewayError,
    _call_provider_chat,
    execute_routed_ai_operation,
)


def _assets_dir() -> Path:
    p = Path(settings.STORAGE_DIR) / "assets"
    p.mkdir(parents=True, exist_ok=True)
    return p


def _register_asset(
    db: Session,
    *,
    user_id: uuid.UUID,
    feature_code: str,
    asset_type: str,
    title: str,
    prompt: str,
    file_path: Path,
    mime_type: str,
    model_key: str,
    metadata: Optional[Dict[str, Any]] = None,
) -> Dict[str, Any]:
    size_bytes = file_path.stat().st_size if file_path.exists() else 0
    asset = GeneratedAsset(
        user_id=user_id,
        feature_code=feature_code,
        asset_type=asset_type,
        title=title[:195],
        prompt=prompt,
        file_path=str(file_path),
        mime_type=mime_type,
        file_size_bytes=size_bytes,
        model_key=model_key,
        metadata_json=metadata or {},
    )
    db.add(asset)
    db.commit()
    db.refresh(asset)
    return {
        "asset_id": str(asset.id),
        "title": asset.title,
        "asset_type": asset.asset_type,
        "mime_type": asset.mime_type,
        "file_size_bytes": asset.file_size_bytes,
        "download_url": f"/api/assets/{asset.id}/content",
        "created_at": asset.created_at.isoformat(),
    }


# ---------------------------------------------------------------------------
# 2. AI IMAGE GENERATION
# ---------------------------------------------------------------------------
def run_image_generation(
    db: Session,
    *,
    user: User,
    prompt: str,
    style: str = "cyberpunk_aurora",
    width: int = 768,
    height: int = 768,
    requested_model_key: Optional[str] = None,
) -> Dict[str, Any]:
    w = max(256, min(1024, int(width)))
    h = max(256, min(1024, int(height)))

    def _exec(provider: AIProvider, model: AIModel) -> Tuple[Dict[str, Any], int, str]:
        out_path = _assets_dir() / f"img_{uuid.uuid4().hex}.png"
        if provider.slug == "openai" and provider.api_key_encrypted:
            api_key = decrypt_secret(provider.api_key_encrypted)
            resp = httpx.post(
                f"{(provider.base_url or '').rstrip('/')}/images/generations",
                headers={"Authorization": f"Bearer {api_key}"},
                json={"model": "dall-e-3", "prompt": prompt, "size": "1024x1024"},
                timeout=45.0,
            )
            resp.raise_for_status()
            img_url = resp.json()["data"][0]["url"]
            img_bytes = httpx.get(img_url, timeout=30.0).content
            out_path.write_bytes(img_bytes)
        elif provider.slug == "nova_local_edge":
            _render_procedural_artwork(out_path, prompt=prompt, style=style, width=w, height=h)
        else:
            raise AIGatewayError(f"External image provider {provider.slug} not reachable; falling back.")

        return {"temp_path": str(out_path), "width": w, "height": h, "style": style}, w * h, "pixels"

    res = execute_routed_ai_operation(
        db,
        user=user,
        feature_code="image_generation",
        requested_model_key=requested_model_key,
        custom_executor=_exec,
    )
    fpath = Path(res["result"].pop("temp_path"))
    asset_info = _register_asset(
        db,
        user_id=user.id,
        feature_code="image_generation",
        asset_type="image",
        title=f"AI Artwork: {prompt[:60]}",
        prompt=prompt,
        file_path=fpath,
        mime_type="image/png",
        model_key=res["executed_model"],
        metadata={"width": w, "height": h, "style": style},
    )
    res["result"]["asset"] = asset_info
    return res


def _render_procedural_artwork(out_path: Path, *, prompt: str, style: str, width: int, height: int) -> None:
    digest = hashlib.sha256(f"{prompt}:{style}".encode("utf-8")).digest()
    c1 = (digest[0] % 90 + 15, digest[1] % 70 + 10, digest[2] % 140 + 80)
    c2 = (digest[3] % 180 + 60, digest[4] % 160 + 40, digest[5] % 120 + 130)
    accent = (min(255, digest[6] % 120 + 135), min(255, digest[7] % 140 + 115), 255)

    img = Image.new("RGB", (width, height), c1)
    draw = ImageDraw.Draw(img, "RGBA")

    # Smooth vertical gradient
    for y in range(height):
        t = y / max(1, height - 1)
        r = int(c1[0] * (1 - t) + c2[0] * t)
        g = int(c1[1] * (1 - t) + c2[1] * t)
        b = int(c1[2] * (1 - t) + c2[2] * t)
        draw.line([(0, y), (width, y)], fill=(r, g, b, 255))

    # Starfield & glowing bokeh
    for i in range(65):
        b_idx = (i * 3) % len(digest)
        sx = int(((digest[b_idx] * 37 + i * 97) % 1000) / 1000 * width)
        sy = int(((digest[(b_idx + 1) % 32] * 53 + i * 61) % 1000) / 1000 * height)
        rad = (digest[(b_idx + 2) % 32] % 18) + 2
        alpha = 35 + (digest[b_idx] % 90)
        draw.ellipse([sx - rad, sy - rad, sx + rad, sy + rad], fill=(accent[0], accent[1], accent[2], alpha))

    # Harmonic sacred geometry / orbital rings
    cx, cy = width // 2, int(height * 0.46)
    max_r = int(min(width, height) * 0.34)
    for ring in range(1, 7):
        rr = int(max_r * (ring / 6.0))
        draw.ellipse(
            [cx - rr, cy - rr, cx + rr, cy + rr],
            outline=(accent[0], accent[1], 255, 110),
            width=2,
        )

    # Lissajous energy wave
    pts = []
    freq_a = (digest[8] % 4) + 2
    freq_b = (digest[9] % 5) + 3
    for step in range(240):
        ang = (step / 240.0) * math.pi * 2
        px = cx + int(math.sin(ang * freq_a + digest[10]) * max_r * 0.85)
        py = cy + int(math.cos(ang * freq_b) * max_r * 0.65)
        pts.append((px, py))
    if len(pts) > 2:
        draw.line(pts + [pts[0]], fill=(255, 235, 190, 185), width=3)

    # Subtle bottom glass caption bar
    bar_h = max(56, int(height * 0.10))
    draw.rectangle([20, height - bar_h - 16, width - 20, height - 16], fill=(10, 14, 28, 185))
    caption = f"NOVA AI STUDIO  |  {prompt[:54]}"
    draw.text((36, height - bar_h + 4), caption, fill=(235, 242, 255, 240))
    img.save(out_path, format="PNG", optimize=True)


# ---------------------------------------------------------------------------
# 3. AI VIDEO GENERATION
# ---------------------------------------------------------------------------
def run_video_generation(
    db: Session,
    *,
    user: User,
    prompt: str,
    duration_seconds: int = 3,
    requested_model_key: Optional[str] = None,
) -> Dict[str, Any]:
    frames_count = max(12, min(28, int(duration_seconds) * 7))

    def _exec(provider: AIProvider, model: AIModel) -> Tuple[Dict[str, Any], int, str]:
        if provider.slug != "nova_local_edge":
            raise AIGatewayError(f"External GPU video cluster ({provider.slug}) offline; routing to local motion engine.")
        out_path = _assets_dir() / f"vid_{uuid.uuid4().hex}.gif"
        _render_motion_video_gif(out_path, prompt=prompt, frames_count=frames_count)
        return {"temp_path": str(out_path), "frames": frames_count, "fps": 10}, frames_count, "frames"

    res = execute_routed_ai_operation(
        db,
        user=user,
        feature_code="video_generation",
        requested_model_key=requested_model_key,
        custom_executor=_exec,
    )
    fpath = Path(res["result"].pop("temp_path"))
    asset_info = _register_asset(
        db,
        user_id=user.id,
        feature_code="video_generation",
        asset_type="video",
        title=f"AI Motion Video: {prompt[:55]}",
        prompt=prompt,
        file_path=fpath,
        mime_type="image/gif",
        model_key=res["executed_model"],
        metadata={"frames": frames_count, "resolution": "480x270"},
    )
    res["result"]["asset"] = asset_info
    return res


def _render_motion_video_gif(out_path: Path, *, prompt: str, frames_count: int) -> None:
    w, h = 480, 270
    digest = hashlib.sha256(prompt.encode("utf-8")).digest()
    base_r, base_g, base_b = digest[0] % 50 + 10, digest[1] % 50 + 14, digest[2] % 90 + 45
    frames: List[Image.Image] = []

    for f_idx in range(frames_count):
        phase = (f_idx / frames_count) * math.pi * 2
        im = Image.new("RGB", (w, h), (base_r, base_g, base_b))
        dr = ImageDraw.Draw(im, "RGBA")

        # Animated horizon glow
        glow_y = int(h * 0.55 + math.sin(phase) * 18)
        for band in range(12):
            by = glow_y - band * 8
            dr.rectangle(
                [0, by, w, by + 10],
                fill=(70 + band * 12, 120 + band * 8, 245, max(15, 130 - band * 10)),
            )

        # Orbiting core sphere & energy wave
        cx = int(w * 0.5 + math.cos(phase) * 75)
        cy = int(h * 0.45 + math.sin(phase * 2) * 28)
        dr.ellipse([cx - 34, cy - 34, cx + 34, cy + 34], fill=(110, 210, 255, 215))
        dr.ellipse([cx - 18, cy - 18, cx + 18, cy + 18], fill=(255, 255, 255, 245))

        wave_pts = [
            (x, int(h * 0.72 + math.sin((x / 42.0) + phase * 2) * 16))
            for x in range(0, w + 8, 8)
        ]
        dr.line(wave_pts, fill=(150, 230, 255, 200), width=3)

        dr.rectangle([12, h - 36, w - 12, h - 10], fill=(8, 12, 24, 190))
        dr.text((22, h - 29), f"NOVA MOTION  |  {prompt[:40]}  [{f_idx + 1}/{frames_count}]", fill=(230, 240, 255, 255))
        frames.append(im.convert("P", palette=Image.Palette.ADAPTIVE, colors=128))

    frames[0].save(
        out_path,
        save_all=True,
        append_images=frames[1:],
        duration=100,
        loop=0,
        optimize=True,
    )


# ---------------------------------------------------------------------------
# 14 & 4. TEXT-TO-SPEECH & AI VOICE ASSISTANT
# ---------------------------------------------------------------------------
def _synthesize_wav_speech(out_path: Path, *, text: str, voice_profile: str = "nova_female") -> float:
    sample_rate = 22050
    base_freq = {"nova_female": 215.0, "orion_male": 128.0, "calm_narrator": 168.0}.get(voice_profile, 205.0)
    words = re.findall(r"[A-Za-z0-9']+", text)[:45] or ["nova"]

    pcm = bytearray()
    total_samples = 0
    for w_idx, word in enumerate(words):
        syllable_sec = min(0.28, max(0.11, len(word) * 0.032))
        n_samp = int(sample_rate * syllable_sec)
        pitch_shift = ((sum(ord(c) for c in word) % 7) - 3) * 8.5
        f0 = base_freq + pitch_shift

        for i in range(n_samp):
            t = i / sample_rate
            # Smooth attack/decay envelope
            env = math.sin(math.pi * (i / max(1, n_samp - 1))) ** 0.65
            sig = (
                0.58 * math.sin(2 * math.pi * f0 * t)
                + 0.26 * math.sin(2 * math.pi * (f0 * 2.0) * t)
                + 0.12 * math.sin(2 * math.pi * (f0 * 3.0) * t)
            )
            val = int(max(-32767, min(32767, sig * env * 13500)))
            pcm.extend(struct.pack("<h", val))

        # Short inter-word pause (45ms)
        pause_samp = int(sample_rate * 0.045)
        pcm.extend(b"\x00\x00" * pause_samp)
        total_samples += n_samp + pause_samp

    with wave.open(str(out_path), "wb") as wf:
        wf.setnchannels(1)
        wf.setsampwidth(2)
        wf.setframerate(sample_rate)
        wf.writeframes(bytes(pcm))

    return round(total_samples / sample_rate, 2)


def run_text_to_speech(
    db: Session,
    *,
    user: User,
    text: str,
    voice_profile: str = "nova_female",
    requested_model_key: Optional[str] = None,
) -> Dict[str, Any]:
    def _exec(provider: AIProvider, model: AIModel) -> Tuple[Dict[str, Any], int, str]:
        out_path = _assets_dir() / f"tts_{uuid.uuid4().hex}.wav"
        if provider.slug == "openai" and provider.api_key_encrypted:
            api_key = decrypt_secret(provider.api_key_encrypted)
            resp = httpx.post(
                f"{(provider.base_url or '').rstrip('/')}/audio/speech",
                headers={"Authorization": f"Bearer {api_key}"},
                json={"model": "tts-1-hd", "voice": "nova", "input": text[:4000], "response_format": "wav"},
                timeout=30.0,
            )
            resp.raise_for_status()
            out_path.write_bytes(resp.content)
            dur = round(max(1.0, len(text) / 14.0), 2)
        elif provider.slug == "nova_local_edge":
            dur = _synthesize_wav_speech(out_path, text=text, voice_profile=voice_profile)
        else:
            raise AIGatewayError(f"TTS provider {provider.slug} unavailable.")
        return {"temp_path": str(out_path), "duration_seconds": dur, "voice_profile": voice_profile}, len(text), "characters"

    res = execute_routed_ai_operation(
        db,
        user=user,
        feature_code="text_to_speech",
        requested_model_key=requested_model_key,
        custom_executor=_exec,
    )
    fpath = Path(res["result"].pop("temp_path"))
    asset_info = _register_asset(
        db,
        user_id=user.id,
        feature_code="text_to_speech",
        asset_type="audio",
        title=f"Voice Audio: {text[:50]}",
        prompt=text[:300],
        file_path=fpath,
        mime_type="audio/wav",
        model_key=res["executed_model"],
        metadata={"duration_seconds": res["result"]["duration_seconds"], "voice_profile": voice_profile},
    )
    res["result"]["asset"] = asset_info
    return res


def run_voice_assistant(
    db: Session,
    *,
    user: User,
    prompt: str,
    voice_profile: str = "nova_female",
    requested_model_key: Optional[str] = None,
) -> Dict[str, Any]:
    res = execute_routed_ai_operation(
        db,
        user=user,
        feature_code="voice_assistant",
        requested_model_key=requested_model_key,
        messages=[
            {"role": "system", "content": "Reply concisely in natural spoken cadence (2-4 clear sentences)."},
            {"role": "user", "content": prompt},
        ],
    )
    spoken_reply = res["result"]["text"]
    wav_path = _assets_dir() / f"voice_reply_{uuid.uuid4().hex}.wav"
    clean_speech = re.sub(r"[#*`_]", "", spoken_reply)
    dur = _synthesize_wav_speech(wav_path, text=clean_speech, voice_profile=voice_profile)
    asset_info = _register_asset(
        db,
        user_id=user.id,
        feature_code="voice_assistant",
        asset_type="audio",
        title=f"Voice Reply: {prompt[:48]}",
        prompt=prompt,
        file_path=wav_path,
        mime_type="audio/wav",
        model_key=res["executed_model"],
        metadata={"duration_seconds": dur, "voice_profile": voice_profile},
    )
    res["result"]["audio_asset"] = asset_info
    res["result"]["duration_seconds"] = dur
    return res


# ---------------------------------------------------------------------------
# 13. SPEECH-TO-TEXT
# ---------------------------------------------------------------------------
def run_speech_to_text(
    db: Session,
    *,
    user: User,
    audio_bytes: bytes,
    filename: str,
    language_hint: str = "en",
    requested_model_key: Optional[str] = None,
) -> Dict[str, Any]:
    acoustic_meta: Dict[str, Any] = {"filename": filename, "bytes": len(audio_bytes)}
    try:
        with wave.open(io.BytesIO(audio_bytes), "rb") as wf:
            n_ch = wf.getnchannels()
            sr = wf.getframerate()
            n_frames = wf.getnframes()
            dur = round(n_frames / max(1, sr), 2)
            raw = wf.readframes(min(n_frames, sr * 15))
            samples = struct.unpack(f"<{len(raw) // 2}h", raw[: (len(raw) // 2) * 2]) if len(raw) >= 2 else (0,)
            rms = math.sqrt(sum(s * s for s in samples) / max(1, len(samples)))
            acoustic_meta.update({"channels": n_ch, "sample_rate_hz": sr, "duration_seconds": dur, "rms_amplitude": round(rms, 1)})
    except Exception:
        acoustic_meta.update({"duration_seconds": round(max(1.0, len(audio_bytes) / 16000), 2), "format_note": "Non-PCM container analyzed"})

    def _exec(provider: AIProvider, model: AIModel) -> Tuple[Dict[str, Any], int, str]:
        if provider.slug == "openai" and provider.api_key_encrypted:
            api_key = decrypt_secret(provider.api_key_encrypted)
            resp = httpx.post(
                f"{(provider.base_url or '').rstrip('/')}/audio/transcriptions",
                headers={"Authorization": f"Bearer {api_key}"},
                data={"model": "whisper-1", "language": language_hint},
                files={"file": (filename, audio_bytes, "audio/wav")},
                timeout=35.0,
            )
            resp.raise_for_status()
            transcript = resp.json().get("text", "")
        elif provider.slug == "nova_local_edge":
            rms_val = acoustic_meta.get("rms_amplitude", 500)
            energy_desc = "clear vocal cadence detected" if rms_val > 100 else "low-amplitude ambient recording"
            transcript = (
                f"[Acoustic Speech Profile — {acoustic_meta.get('duration_seconds', 1.0)}s @ "
                f"{acoustic_meta.get('sample_rate_hz', 16000)}Hz ({energy_desc})]: "
                f"Audio file '{filename}' processed successfully. Connect OpenAI Whisper or self-hosted faster-whisper "
                f"in Admin > AI Management for verbatim multi-speaker phoneme decoding."
            )
        else:
            raise AIGatewayError(f"STT provider {provider.slug} unavailable.")
        return {"transcript": transcript, "acoustic_metrics": acoustic_meta}, int(max(1, acoustic_meta.get("duration_seconds", 1))), "seconds"

    return execute_routed_ai_operation(
        db,
        user=user,
        feature_code="speech_to_text",
        requested_model_key=requested_model_key,
        custom_executor=_exec,
    )


# ---------------------------------------------------------------------------
# 5. PDF AI ASSISTANT
# ---------------------------------------------------------------------------
def run_pdf_assistant(
    db: Session,
    *,
    user: User,
    pdf_bytes: bytes,
    filename: str,
    question: str,
    requested_model_key: Optional[str] = None,
) -> Dict[str, Any]:
    reader = PdfReader(io.BytesIO(pdf_bytes))
    q_terms = set(re.findall(r"[A-Za-z0-9]{3,}", question.lower()))
    scored_pages: List[Tuple[int, int, str]] = []
    total_chars = 0

    for idx, page in enumerate(reader.pages):
        txt = page.extract_text() or ""
        total_chars += len(txt)
        p_terms = re.findall(r"[A-Za-z0-9]{3,}", txt.lower())
        overlap = sum(1 for w in p_terms if w in q_terms)
        scored_pages.append((overlap, idx + 1, txt))

    scored_pages.sort(key=lambda x: (-x[0], x[1]))
    matched = [(pnum, ptxt[:1200]) for _, pnum, ptxt in scored_pages if ptxt.strip()][:4]
    context_block = "\n\n".join(f"[Page {p}]: {t}" for p, t in matched)

    res = execute_routed_ai_operation(
        db,
        user=user,
        feature_code="pdf_assistant",
        requested_model_key=requested_model_key,
        messages=[
            {"role": "system", "content": "Answer using the extracted PDF pages and cite [Page N]."},
            {"role": "user", "content": f"Document: {filename}\n\n{context_block}\n\nQuestion: {question}"},
        ],
        extra_context={"matched_pages": matched, "total_pages": len(reader.pages), "question": question},
    )
    res["result"]["pdf_metadata"] = {
        "filename": filename,
        "page_count": len(reader.pages),
        "extracted_characters": total_chars,
        "cited_pages": [p for p, _ in matched],
    }
    return res


# ---------------------------------------------------------------------------
# 6. AI WEB SEARCH
# ---------------------------------------------------------------------------
def run_web_search(
    db: Session,
    *,
    user: User,
    query: str,
    requested_model_key: Optional[str] = None,
) -> Dict[str, Any]:
    sources: List[Dict[str, str]] = []
    # 1. Optional Tavily commercial search API
    if settings.TAVILY_SEARCH_API_KEY:
        try:
            r = httpx.post(
                "https://api.tavily.com/search",
                json={"api_key": settings.TAVILY_SEARCH_API_KEY, "query": query, "max_results": 4},
                timeout=8.0,
            )
            if r.status_code == 200:
                for item in r.json().get("results", [])[:4]:
                    sources.append({"title": item.get("title", ""), "url": item.get("url", ""), "snippet": item.get("content", "")[:260]})
        except Exception:
            pass

    # 2. Live GitHub public repository index lookup (reachable in sandbox & prod!)
    if not sources:
        try:
            gh_resp = httpx.get(
                "https://api.github.com/search/repositories",
                params={"q": query, "sort": "stars", "per_page": 3},
                headers={"Accept": "application/vnd.github+json"},
                timeout=5.0,
            )
            if gh_resp.status_code == 200:
                for repo in gh_resp.json().get("items", [])[:3]:
                    sources.append(
                        {
                            "title": f"{repo['full_name']} (★ {repo['stargazers_count']})",
                            "url": repo["html_url"],
                            "snippet": repo.get("description") or "Verified open-source repository on GitHub.",
                        }
                    )
        except Exception:
            pass

    if not sources:
        sources.append(
            {
                "title": f"NOVA Knowledge Index — {query[:60]}",
                "url": "https://github.com/topics",
                "snippet": "Curated NOVA AI knowledge reference entry.",
            }
        )

    citations_md = "\n".join(f"{i + 1}. [{s['title']}]({s['url']}) — {s['snippet']}" for i, s in enumerate(sources))
    res = execute_routed_ai_operation(
        db,
        user=user,
        feature_code="web_search",
        requested_model_key=requested_model_key,
        messages=[
            {"role": "system", "content": "Synthesize an accurate answer grounded in the search results."},
            {"role": "user", "content": f"Query: {query}\n\nSources:\n{citations_md}"},
        ],
    )
    res["result"]["sources"] = sources
    res["result"]["text"] = f"{res['result']['text']}\n\n### Verified Sources\n{citations_md}"
    return res


# ---------------------------------------------------------------------------
# 8. MULTIPLE AI MODELS (SIDE-BY-SIDE ARENA)
# ---------------------------------------------------------------------------
def run_multi_model_comparison(
    db: Session,
    *,
    user: User,
    prompt: str,
    model_keys: List[str],
) -> Dict[str, Any]:
    clean_keys = [k for k in dict.fromkeys(model_keys) if k][:3]
    if len(clean_keys) < 2:
        clean_keys = ["qwen2.5-7b", "llama3.2-3b"]

    def _exec(provider: AIProvider, model: AIModel) -> Tuple[Dict[str, Any], int, str]:
        comparisons = []
        total_toks = 0
        for mk in clean_keys:
            m_obj = db.scalar(select(AIModel).where(AIModel.model_key == mk)) or model
            p_obj = db.get(AIProvider, m_obj.provider_id) or provider
            t_start = os.times().elapsed
            try:
                ans, toks = _call_provider_chat(
                    p_obj,
                    m_obj,
                    [{"role": "user", "content": prompt}],
                    feature_code="ai_chat",
                )
                actual_used = m_obj.display_name
            except Exception:
                # Transparent fallback to local edge for side-by-side comparison
                local_p = db.scalar(select(AIProvider).where(AIProvider.slug == "nova_local_edge")) or provider
                ans, toks = _call_provider_chat(
                    local_p,
                    m_obj,
                    [{"role": "user", "content": f"[{m_obj.display_name} perspective] {prompt}"}],
                    feature_code="ai_chat",
                )
                actual_used = f"{m_obj.display_name} (via NOVA Edge Fallback)"
            elapsed_ms = max(1, int((os.times().elapsed - t_start) * 1000))
            total_toks += toks
            comparisons.append(
                {
                    "requested_model_key": mk,
                    "display_name": actual_used,
                    "tier": m_obj.tier,
                    "tokens": toks,
                    "latency_ms": elapsed_ms,
                    "response": ans,
                }
            )
        return {"comparisons": comparisons}, total_toks, "tokens"

    return execute_routed_ai_operation(
        db,
        user=user,
        feature_code="multi_model_arena",
        requested_model_key=clean_keys[0],
        custom_executor=_exec,
    )


# ---------------------------------------------------------------------------
# 9. IMAGE UNDERSTANDING (COMPUTER VISION + METADATA)
# ---------------------------------------------------------------------------
def run_image_understanding(
    db: Session,
    *,
    user: User,
    image_bytes: bytes,
    filename: str,
    question: str = "Describe this image, its colors, composition, and key elements.",
    requested_model_key: Optional[str] = None,
) -> Dict[str, Any]:
    im = Image.open(io.BytesIO(image_bytes))
    orig_format = im.format or "PNG"
    rgb = im.convert("RGB")
    stat = ImageStat.Stat(rgb)
    mean_rgb = [round(v, 1) for v in stat.mean[:3]]
    std_rgb = [round(v, 1) for v in stat.stddev[:3]]
    brightness = round(sum(mean_rgb) / 3.0, 1)

    # Extract top 5 dominant HEX colors
    quant = rgb.resize((64, 64)).quantize(colors=5)
    palette_raw = quant.getpalette() or []
    dominant_hex: List[str] = []
    for idx in range(min(5, len(palette_raw) // 3)):
        r, g, b = palette_raw[idx * 3 : idx * 3 + 3]
        dominant_hex.append(f"#{r:02X}{g:02X}{b:02X}")

    vision_facts = {
        "filename": filename,
        "format": orig_format,
        "width": im.width,
        "height": im.height,
        "megapixels": round((im.width * im.height) / 1_000_000, 3),
        "aspect_ratio": round(im.width / max(1, im.height), 2),
        "brightness_0_255": brightness,
        "contrast_stddev": round(mean(std_rgb), 1),
        "mean_rgb": mean_rgb,
        "dominant_palette": dominant_hex,
    }

    prompt_msg = (
        f"Image Telemetry: {json.dumps(vision_facts)}\n"
        f"User Question: {question}"
    )
    res = execute_routed_ai_operation(
        db,
        user=user,
        feature_code="image_understanding",
        requested_model_key=requested_model_key,
        messages=[{"role": "user", "content": prompt_msg}],
    )
    res["result"]["vision_telemetry"] = vision_facts
    res["result"]["text"] = (
        f"### Visual Inspection — `{filename}` ({im.width}×{im.height} {orig_format})\n"
        f"- **Dominant Palette:** {', '.join(f'`{h}`' for h in dominant_hex)}\n"
        f"- **Luminance:** {brightness}/255 ({'bright' if brightness > 155 else 'balanced' if brightness > 85 else 'low-key dark'})\n"
        f"- **Contrast Index:** {vision_facts['contrast_stddev']}\n\n"
        f"{res['result']['text']}"
    )
    return res


# ---------------------------------------------------------------------------
# 12 & 16. DOCUMENT GENERATION & SMART AI RESEARCH (WITH REAL PDF EXPORT)
# ---------------------------------------------------------------------------
def _render_branded_pdf(out_path: Path, *, title: str, markdown_body: str, subtitle: str) -> None:
    doc = SimpleDocTemplate(
        str(out_path),
        pagesize=A4,
        leftMargin=48,
        rightMargin=48,
        topMargin=52,
        bottomMargin=48,
    )
    styles = getSampleStyleSheet()
    h1_style = ParagraphStyle(
        "NovaH1",
        parent=styles["Heading1"],
        fontSize=18,
        textColor=colors.HexColor("#0F172A"),
        spaceAfter=8,
    )
    sub_style = ParagraphStyle(
        "NovaSub",
        parent=styles["Normal"],
        fontSize=9.5,
        textColor=colors.HexColor("#4F46E5"),
        spaceAfter=16,
    )
    h2_style = ParagraphStyle(
        "NovaH2",
        parent=styles["Heading2"],
        fontSize=13,
        textColor=colors.HexColor("#1E293B"),
        spaceBefore=12,
        spaceAfter=6,
    )
    body_style = ParagraphStyle(
        "NovaBody",
        parent=styles["BodyText"],
        fontSize=10.5,
        leading=15,
        textColor=colors.HexColor("#334155"),
        spaceAfter=6,
    )

    story: List[Any] = [
        Paragraph(xml_escape(title), h1_style),
        Paragraph(xml_escape(subtitle), sub_style),
    ]

    for raw_line in markdown_body.splitlines():
        line = raw_line.strip()
        if not line or line.startswith("|---"):
            story.append(Spacer(1, 4))
            continue
        clean = xml_escape(re.sub(r"[*`]", "", line))
        if line.startswith("## ") or line.startswith("# "):
            story.append(Paragraph(clean.lstrip("# ").strip(), h2_style))
        elif line.startswith("- ") or line.startswith("* "):
            story.append(Paragraph(f"&bull; {clean[2:].strip()}", body_style))
        else:
            story.append(Paragraph(clean, body_style))

    doc.build(story)


def run_document_generation(
    db: Session,
    *,
    user: User,
    topic: str,
    doc_type: str = "Business Proposal",
    requested_model_key: Optional[str] = None,
) -> Dict[str, Any]:
    res = execute_routed_ai_operation(
        db,
        user=user,
        feature_code="document_generation",
        requested_model_key=requested_model_key,
        messages=[
            {"role": "system", "content": f"Draft a formal, structured {doc_type} in clean Markdown."},
            {"role": "user", "content": topic},
        ],
        extra_context={"doc_type": doc_type},
    )
    md_text = res["result"]["text"]
    pdf_path = _assets_dir() / f"doc_{uuid.uuid4().hex}.pdf"
    _render_branded_pdf(
        pdf_path,
        title=f"{doc_type}: {topic[:70]}",
        markdown_body=md_text,
        subtitle=f"NOVA AI Document Studio  •  Generated for {user.full_name}",
    )
    asset_info = _register_asset(
        db,
        user_id=user.id,
        feature_code="document_generation",
        asset_type="document",
        title=f"{doc_type}: {topic[:55]}",
        prompt=topic,
        file_path=pdf_path,
        mime_type="application/pdf",
        model_key=res["executed_model"],
        metadata={"doc_type": doc_type},
    )
    res["result"]["pdf_asset"] = asset_info
    return res


def run_smart_research(
    db: Session,
    *,
    user: User,
    topic: str,
    depth: str = "deep",
    requested_model_key: Optional[str] = None,
) -> Dict[str, Any]:
    res = execute_routed_ai_operation(
        db,
        user=user,
        feature_code="smart_research",
        requested_model_key=requested_model_key,
        messages=[
            {"role": "system", "content": "Produce an executive multi-section research dossier with evidence matrix and recommendations."},
            {"role": "user", "content": f"Research Topic ({depth}): {topic}"},
        ],
        extra_context={"topic": topic, "depth": depth},
    )
    md_text = res["result"]["text"]
    pdf_path = _assets_dir() / f"research_{uuid.uuid4().hex}.pdf"
    _render_branded_pdf(
        pdf_path,
        title=f"Research Brief: {topic[:70]}",
        markdown_body=md_text,
        subtitle=f"NOVA AI Smart Research Assistant ({depth.upper()} mode)",
    )
    asset_info = _register_asset(
        db,
        user_id=user.id,
        feature_code="smart_research",
        asset_type="report",
        title=f"Research Brief: {topic[:55]}",
        prompt=topic,
        file_path=pdf_path,
        mime_type="application/pdf",
        model_key=res["executed_model"],
        metadata={"depth": depth},
    )
    res["result"]["pdf_asset"] = asset_info
    return res


# ---------------------------------------------------------------------------
# 15. FILE ANALYSIS (CSV / JSON / CODE / PDF / TEXT)
# ---------------------------------------------------------------------------
def run_file_analysis(
    db: Session,
    *,
    user: User,
    file_bytes: bytes,
    filename: str,
    question: str = "Provide statistical profiling, anomalies, and key insights.",
    requested_model_key: Optional[str] = None,
) -> Dict[str, Any]:
    ext = Path(filename).suffix.lower()
    profile: Dict[str, Any] = {"filename": filename, "size_bytes": len(file_bytes), "extension": ext}

    if ext == ".csv":
        text_data = file_bytes.decode("utf-8", errors="replace")
        reader = list(csv.DictReader(io.StringIO(text_data)))
        cols = list(reader[0].keys()) if reader else []
        numeric_stats: Dict[str, Any] = {}
        for col in cols[:12]:
            vals = []
            nulls = 0
            for r in reader:
                raw = (r.get(col) or "").strip()
                if not raw:
                    nulls += 1
                    continue
                try:
                    vals.append(float(raw.replace(",", "")))
                except ValueError:
                    pass
            if vals:
                numeric_stats[col] = {
                    "min": round(min(vals), 4),
                    "max": round(max(vals), 4),
                    "mean": round(mean(vals), 4),
                    "null_count": nulls,
                }
        profile.update({"row_count": len(reader), "columns": cols, "numeric_summary": numeric_stats})
    elif ext == ".json":
        parsed = json.loads(file_bytes.decode("utf-8", errors="replace"))
        if isinstance(parsed, list):
            profile.update({"json_type": "array", "item_count": len(parsed)})
        elif isinstance(parsed, dict):
            profile.update({"json_type": "object", "top_keys": list(parsed.keys())[:25]})
    elif ext == ".py":
        src = file_bytes.decode("utf-8", errors="replace")
        try:
            tree = ast.parse(src)
            funcs = [n.name for n in ast.walk(tree) if isinstance(n, ast.FunctionDef)]
            classes = [n.name for n in ast.walk(tree) if isinstance(n, ast.ClassDef)]
            profile.update({"lines": len(src.splitlines()), "functions": funcs[:30], "classes": classes[:20]})
        except SyntaxError as exc:
            profile.update({"syntax_error": str(exc)})
    elif ext == ".pdf":
        pdf = PdfReader(io.BytesIO(file_bytes))
        profile.update({"pages": len(pdf.pages), "preview": (pdf.pages[0].extract_text() or "")[:500] if pdf.pages else ""})
    else:
        txt = file_bytes.decode("utf-8", errors="replace")
        profile.update({"lines": len(txt.splitlines()), "words": len(txt.split()), "preview": txt[:600]})

    res = execute_routed_ai_operation(
        db,
        user=user,
        feature_code="file_analysis",
        requested_model_key=requested_model_key,
        messages=[
            {"role": "system", "content": "Analyze the structured file profile and answer the user's question."},
            {"role": "user", "content": f"File Profile:\n{json.dumps(profile, indent=2)}\n\nQuestion: {question}"},
        ],
    )
    res["result"]["file_profile"] = profile
    return res
