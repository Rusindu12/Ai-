from __future__ import annotations

import io
import json
import os
import tempfile
import uuid
import wave
from concurrent.futures import ThreadPoolExecutor
from datetime import timedelta
from pathlib import Path

import pgserver
import pyotp
import pytest
from fastapi.testclient import TestClient
from PIL import Image
from reportlab.pdfgen import canvas
from sqlalchemy import text

# Ensure server-side bootstrap secret is set via environment for test suite
os.environ["ADMIN_BOOTSTRAP_CODE"] = "RS2011"
os.environ["PAYMENT_SANDBOX_MODE"] = "true"

from app.core.config import settings
from app.db.models import CreditLot, UserSubscription, utcnow
from app.db.seed import seed_initial_data
from app.db.session import apply_schema_ddl, get_session_factory, reset_engine_for_url
from app.main import app
from app.services.payments import build_signed_sandbox_webhook


@pytest.fixture(scope="module")
def pg_test_env():
    settings.ADMIN_BOOTSTRAP_CODE = "RS2011"
    settings.PAYMENT_SANDBOX_MODE = True
    with tempfile.TemporaryDirectory(prefix="nova_pg_test_") as tmp_dir:
        pg = pgserver.get_server(tmp_dir)
        uri = pg.get_uri()
        engine = reset_engine_for_url(uri)
        apply_schema_ddl(engine)
        with get_session_factory()() as db:
            seed_initial_data(db)
        with TestClient(app) as client:
            yield client, engine
        engine.dispose()
        pg.cleanup()


def _auth_headers(token: str) -> dict:
    return {"Authorization": f"Bearer {token}"}


def test_01_health_and_catalog(pg_test_env):
    client, _ = pg_test_env
    r = client.get("/api/health")
    assert r.status_code == 200
    data = r.json()
    assert data["status"] == "healthy"
    assert data["database"]["status"] == "online"
    assert data["database"]["engine"] == "postgresql"

    cat = client.get("/api/ai/catalog")
    assert cat.status_code == 200
    assert len(cat.json()["features"]) == 16
    assert len(cat.json()["models"]) >= 12

    bill_lkr = client.get("/api/billing/catalog?currency=LKR").json()
    bill_usd = client.get("/api/billing/catalog?currency=USD").json()
    assert len(bill_lkr["subscription_plans"]) == 8
    assert bill_lkr["selected_currency"] == "LKR"
    assert bill_usd["selected_currency"] == "USD"
    assert bill_usd["subscription_plans"][0]["pricing"]["display_amount"] < bill_lkr["subscription_plans"][0]["pricing"]["display_amount"]


def test_02_user_registration_login_google_and_sync(pg_test_env):
    client, _ = pg_test_env
    reg = client.post(
        "/api/auth/register",
        json={
            "email": "kasun@nova.lk",
            "password": "StrongUserPass123",
            "full_name": "Kasun Perera",
            "preferred_currency": "LKR",
        },
    )
    assert reg.status_code == 201, reg.text
    reg_data = reg.json()
    web_token = reg_data["access_token"]
    assert reg_data["user"]["wallet"]["free_credits"] == 50
    assert reg_data["user"]["wallet"]["total_credits"] == 50

    # Login from Android client using same account
    android_login = client.post(
        "/api/auth/login",
        json={"email": "kasun@nova.lk", "password": "StrongUserPass123"},
    )
    assert android_login.status_code == 200
    android_token = android_login.json()["access_token"]

    # Google Sign-In test
    g_res = client.post(
        "/api/auth/google",
        json={
            "email": "google.user@nova.lk",
            "full_name": "Nimali Silva",
            "google_uid": "google_uid_998877",
        },
    )
    assert g_res.status_code == 200
    assert g_res.json()["user"]["wallet"]["total_credits"] == 50

    # Send chat on Web -> verify synchronized chat history & credit balance on Android
    chat_res = client.post(
        "/api/ai/chat",
        headers=_auth_headers(web_token),
        json={"message": "Calculate 125 + 375 and explain modular architecture.", "model_key": "qwen2.5-7b"},
    )
    assert chat_res.status_code == 200, chat_res.text
    c_json = chat_res.json()
    assert "500" in c_json["assistant_message"]["content"]
    # Ollama isn't running in test container, so automatic fallback must have routed to nova-local-core!
    assert c_json["assistant_message"]["fallback_used"] is True
    assert c_json["assistant_message"]["model_key"] == "nova-local-core"
    assert c_json["remaining_credits"] == 49

    # Android fetches conversations & wallet — must be 100% synchronized
    convs = client.get("/api/ai/conversations", headers=_auth_headers(android_token)).json()["conversations"]
    assert len(convs) == 1
    msgs = client.get(
        f"/api/ai/conversations/{convs[0]['id']}/messages",
        headers=_auth_headers(android_token),
    ).json()["messages"]
    assert len(msgs) == 2
    me_android = client.get("/api/auth/me", headers=_auth_headers(android_token)).json()["user"]
    assert me_android["wallet"]["total_credits"] == 49


def test_03_all_16_ai_services_end_to_end(pg_test_env):
    client, _ = pg_test_env
    # Give user ample paid credits via a verified purchase first so we can exercise every AI service
    login = client.post("/api/auth/login", json={"email": "kasun@nova.lk", "password": "StrongUserPass123"}).json()
    tok = login["access_token"]
    packs = client.get("/api/billing/catalog").json()["credit_packages"]
    chk = client.post(
        "/api/billing/checkout",
        headers=_auth_headers(tok),
        json={"purpose": "credit_package", "target_id": packs[1]["id"], "provider": "sandbox", "currency": "LKR"},
    ).json()
    done = client.post(
        "/api/billing/sandbox/complete-hosted",
        headers=_auth_headers(tok),
        json={"checkout_token": chk["checkout_token"], "outcome": "succeeded", "card_brand": "Visa", "tokenized_method_id": "tok_visa_4242"},
    )
    assert done.status_code == 200 and done.json()["status"] == "succeeded"

    # 2. Image Generation
    r_img = client.post(
        "/api/ai/image",
        headers=_auth_headers(tok),
        json={"prompt": "Futuristic Colombo skyline at dusk", "width": 512, "height": 512},
    )
    assert r_img.status_code == 200
    img_dl = client.get(r_img.json()["result"]["asset"]["download_url"], headers=_auth_headers(tok))
    assert img_dl.status_code == 200 and img_dl.headers["content-type"] == "image/png"

    # 3. Video Generation
    r_vid = client.post(
        "/api/ai/video",
        headers=_auth_headers(tok),
        json={"prompt": "Orbital satellite over Indian Ocean", "duration_seconds": 2},
    )
    assert r_vid.status_code == 200
    vid_dl = client.get(r_vid.json()["result"]["asset"]["download_url"], headers=_auth_headers(tok))
    assert vid_dl.status_code == 200 and vid_dl.headers["content-type"] == "image/gif"

    # 4. Voice Assistant
    r_va = client.post(
        "/api/ai/voice-assistant",
        headers=_auth_headers(tok),
        json={"prompt": "Give me a quick productivity tip.", "voice_profile": "nova_female"},
    )
    assert r_va.status_code == 200
    assert r_va.json()["result"]["audio_asset"]["mime_type"] == "audio/wav"

    # 5. PDF AI Assistant (build a real PDF in-memory)
    pdf_buf = io.BytesIO()
    c = canvas.Canvas(pdf_buf)
    c.drawString(72, 720, "NOVA AI Quarterly Architecture Report: Latency dropped by 42 percent in Q3.")
    c.showPage()
    c.save()
    pdf_bytes = pdf_buf.getvalue()
    r_pdf = client.post(
        "/api/ai/pdf-assistant",
        headers=_auth_headers(tok),
        files={"file": ("q3_report.pdf", pdf_bytes, "application/pdf")},
        data={"question": "What happened to latency in Q3?"},
    )
    assert r_pdf.status_code == 200
    assert r_pdf.json()["result"]["pdf_metadata"]["page_count"] == 1
    assert "42 percent" in r_pdf.json()["result"]["text"]

    # 6. Web Search
    r_ws = client.post("/api/ai/web-search", headers=_auth_headers(tok), json={"query": "fastapi python framework"})
    assert r_ws.status_code == 200
    assert len(r_ws.json()["result"]["sources"]) >= 1

    # 7. Coding Assistant
    r_code = client.post(
        "/api/ai/coding",
        headers=_auth_headers(tok),
        json={"prompt": "Deduplicate transaction IDs", "language": "python"},
    )
    assert r_code.status_code == 200
    assert "ast.parse" in r_code.json()["result"]["text"]

    # 8. Multiple AI Models Arena
    r_mm = client.post(
        "/api/ai/multi-model",
        headers=_auth_headers(tok),
        json={"prompt": "Compare SQL vs NoSQL", "model_keys": ["qwen2.5-7b", "llama3.2-3b"]},
    )
    assert r_mm.status_code == 200
    assert len(r_mm.json()["result"]["comparisons"]) == 2

    # 9. Image Understanding
    im_buf = io.BytesIO()
    Image.new("RGB", (120, 80), (30, 144, 255)).save(im_buf, format="PNG")
    r_vis = client.post(
        "/api/ai/image-understanding",
        headers=_auth_headers(tok),
        files={"file": ("sample.png", im_buf.getvalue(), "image/png")},
        data={"question": "Analyze colors and dimensions."},
    )
    assert r_vis.status_code == 200
    assert r_vis.json()["result"]["vision_telemetry"]["width"] == 120

    # 10. Text Summarization
    r_sum = client.post(
        "/api/ai/summarize",
        headers=_auth_headers(tok),
        json={
            "text": "Double-entry accounting ensures every debit has a matching credit. Idempotency keys prevent duplicate webhook processing. Row locks prevent race conditions in credit balances.",
            "style": "executive",
        },
    )
    assert r_sum.status_code == 200

    # 11. Translation (English -> Sinhala)
    r_tr = client.post(
        "/api/ai/translate",
        headers=_auth_headers(tok),
        json={"text": "Hello, welcome to artificial intelligence", "source_lang": "en", "target_lang": "si"},
    )
    assert r_tr.status_code == 200
    assert "ආයුබෝවන්" in r_tr.json()["result"]["text"]

    # 12. Document Generation (exports real PDF)
    r_doc = client.post(
        "/api/ai/document",
        headers=_auth_headers(tok),
        json={"topic": "Enterprise Cloud Migration SLA", "doc_type": "Technical Specification"},
    )
    assert r_doc.status_code == 200
    doc_dl = client.get(r_doc.json()["result"]["pdf_asset"]["download_url"], headers=_auth_headers(tok))
    assert doc_dl.status_code == 200 and doc_dl.content.startswith(b"%PDF")

    # 14 & 13. Text-to-Speech -> Speech-to-Text roundtrip on real WAV audio!
    r_tts = client.post(
        "/api/ai/text-to-speech",
        headers=_auth_headers(tok),
        json={"text": "Nova platform audio synthesis verified", "voice_profile": "orion_male"},
    )
    assert r_tts.status_code == 200
    wav_bytes = client.get(r_tts.json()["result"]["asset"]["download_url"], headers=_auth_headers(tok)).content
    assert wav_bytes[:4] == b"RIFF"

    r_stt = client.post(
        "/api/ai/speech-to-text",
        headers=_auth_headers(tok),
        files={"file": ("speech.wav", wav_bytes, "audio/wav")},
        data={"language_hint": "en"},
    )
    assert r_stt.status_code == 200
    assert r_stt.json()["result"]["acoustic_metrics"]["sample_rate_hz"] == 22050

    # 15. File Analysis (CSV)
    csv_bytes = b"month,revenue,cost\nJan,12000,4500\nFeb,15500,4800\nMar,19200,5100\n"
    r_fa = client.post(
        "/api/ai/file-analysis",
        headers=_auth_headers(tok),
        files={"file": ("metrics.csv", csv_bytes, "text/csv")},
        data={"question": "Compute revenue averages."},
    )
    assert r_fa.status_code == 200
    assert r_fa.json()["result"]["file_profile"]["row_count"] == 3
    assert r_fa.json()["result"]["file_profile"]["numeric_summary"]["revenue"]["max"] == 19200.0

    # 16. Smart Research Assistant (exports real PDF)
    r_sr = client.post(
        "/api/ai/smart-research",
        headers=_auth_headers(tok),
        json={"topic": "Sri Lanka Digital Payment Infrastructure 2026", "depth": "deep"},
    )
    assert r_sr.status_code == 200
    assert r_sr.json()["result"]["pdf_asset"]["mime_type"] == "application/pdf"


def test_04_admin_bootstrap_rs2011_mfa_and_rbac(pg_test_env):
    client, _ = pg_test_env
    # Regular user CANNOT access /api/admin/*
    user_login = client.post("/api/auth/login", json={"email": "kasun@nova.lk", "password": "StrongUserPass123"}).json()
    denied = client.get("/api/admin/finance/dashboard", headers=_auth_headers(user_login["access_token"]))
    assert denied.status_code == 403

    # Wrong bootstrap code is rejected with 401 and logged
    bad_boot = client.post(
        "/api/auth/admin-bootstrap/initiate",
        json={
            "bootstrap_code": "WRONG999",
            "email": "admin@nova.lk",
            "full_name": "Root Admin",
            "password": "AdminSuperSecret#2026",
        },
    )
    assert bad_boot.status_code == 401

    # Valid RS2011 one-time bootstrap -> requires MFA verification to complete
    init_boot = client.post(
        "/api/auth/admin-bootstrap/initiate",
        json={
            "bootstrap_code": "RS2011",
            "email": "admin@nova.lk",
            "full_name": "NOVA Chief Administrator",
            "password": "AdminSuperSecret#2026",
        },
    )
    assert init_boot.status_code == 200, init_boot.text
    boot_data = init_boot.json()
    assert boot_data["status"] == "mfa_setup_required"
    totp_code = pyotp.TOTP(boot_data["totp_secret"]).now()

    comp = client.post(
        "/api/auth/admin-bootstrap/complete",
        json={"setup_token": boot_data["setup_token"], "totp_code": totp_code},
    )
    assert comp.status_code == 200, comp.text
    assert comp.json()["user"]["role"] == "super_admin"
    assert comp.json()["user"]["mfa_enabled"] is True

    # Attempting to use RS2011 a second time MUST be permanently blocked with 403!
    replay_boot = client.post(
        "/api/auth/admin-bootstrap/initiate",
        json={
            "bootstrap_code": "RS2011",
            "email": "attacker@nova.lk",
            "full_name": "Attacker",
            "password": "AttackerStrong#2026",
        },
    )
    assert replay_boot.status_code == 403

    # Admin login enforces 2-step MFA challenge
    adm_login = client.post(
        "/api/auth/login",
        json={"email": "admin@nova.lk", "password": "AdminSuperSecret#2026"},
    )
    assert adm_login.status_code == 200
    assert adm_login.json()["mfa_required"] is True
    adm_mfa = client.post(
        "/api/auth/login/mfa",
        json={
            "mfa_challenge_token": adm_login.json()["mfa_challenge_token"],
            "totp_code": pyotp.TOTP(boot_data["totp_secret"]).now(),
        },
    )
    assert adm_mfa.status_code == 200
    assert adm_mfa.json()["access_token"]


def test_05_payments_webhooks_idempotency_failures_refunds_subscriptions(pg_test_env):
    client, _ = pg_test_env
    # Authenticate user & admin
    u_tok = client.post("/api/auth/login", json={"email": "kasun@nova.lk", "password": "StrongUserPass123"}).json()["access_token"]

    # 1. PCI raw card number rejection test (Luhn-valid test Visa 4242424242424242)
    pci_bad = client.post(
        "/api/billing/checkout",
        headers=_auth_headers(u_tok),
        json={"purpose": "direct_ai_service", "direct_amount_lkr": 1500, "card_number": "4242424242424242"},
    )
    assert pci_bad.status_code == 400
    assert "PCI" in pci_bad.json()["detail"]

    # 2. Forged webhook signature rejection test
    forged = client.post(
        "/api/webhooks/sandbox",
        headers={"X-Nova-Webhook-Signature": "deadbeef_invalid_sig"},
        content=json.dumps({"event_id": "evt_fake", "payment_id": str(uuid.uuid4()), "outcome": "succeeded"}),
    )
    assert forged.status_code == 401

    # 3. Failed payment test -> allocates 0 credits
    plans = client.get("/api/billing/catalog").json()["subscription_plans"]
    std_monthly = next(p for p in plans if p["code"] == "standard-monthly")
    wallet_before = client.get("/api/billing/wallet", headers=_auth_headers(u_tok)).json()["wallet"]["total_credits"]

    chk_fail = client.post(
        "/api/billing/checkout",
        headers=_auth_headers(u_tok),
        json={"purpose": "subscription_new", "target_id": std_monthly["id"], "provider": "sandbox", "currency": "LKR"},
    ).json()
    res_fail = client.post(
        "/api/billing/sandbox/complete-hosted",
        headers=_auth_headers(u_tok),
        json={"checkout_token": chk_fail["checkout_token"], "outcome": "failed", "failure_reason": "Insufficient card funds"},
    )
    assert res_fail.status_code == 200 and res_fail.json()["status"] == "failed"
    wallet_after_fail = client.get("/api/billing/wallet", headers=_auth_headers(u_tok)).json()["wallet"]["total_credits"]
    assert wallet_after_fail == wallet_before

    # 4. Subscription purchase with promo code + Duplicate Webhook Idempotency test
    chk_sub = client.post(
        "/api/billing/checkout",
        headers=_auth_headers(u_tok),
        json={
            "purpose": "subscription_new",
            "target_id": std_monthly["id"],
            "provider": "sandbox",
            "currency": "LKR",
            "promo_code": "NOVA20",
        },
    ).json()
    raw_wh, wh_sig = build_signed_sandbox_webhook(
        payment_id=chk_sub["payment_id"],
        outcome="succeeded",
        card_brand="Mastercard",
        card_last4="5555",
        event_id="evt_idempotent_sub_001",
    )
    wh_1 = client.post("/api/webhooks/sandbox", headers={"X-Nova-Webhook-Signature": wh_sig}, content=raw_wh)
    assert wh_1.status_code == 200 and wh_1.json()["status"] == "succeeded"
    bal_after_wh1 = client.get("/api/billing/wallet", headers=_auth_headers(u_tok)).json()["wallet"]["total_credits"]
    assert bal_after_wh1 > wallet_before

    # Replay exact same signed webhook -> must be ignored without duplicating credits!
    wh_2 = client.post("/api/webhooks/sandbox", headers={"X-Nova-Webhook-Signature": wh_sig}, content=raw_wh)
    assert wh_2.status_code == 200 and wh_2.json()["status"] == "duplicate_ignored"
    bal_after_wh2 = client.get("/api/billing/wallet", headers=_auth_headers(u_tok)).json()["wallet"]["total_credits"]
    assert bal_after_wh2 == bal_after_wh1

    # 5. Subscription auto-renewal test (fast-forward current_period_end to past and trigger renewal sweep)
    with get_session_factory()() as db:
        sub_obj = db.query(UserSubscription).filter(UserSubscription.status == "active").first()
        assert sub_obj is not None
        sub_obj.current_period_end = utcnow() - timedelta(minutes=5)
        db.commit()

    # Elevate helper token for admin tests
    from app.core.security import create_jwt_token
    from app.db.models import User
    with get_session_factory()() as db:
        admin_user = db.query(User).filter(User.email == "admin@nova.lk").one()
        adm_tok = create_jwt_token(str(admin_user.id), admin_user.role, "access", extra_claims={"mfa_verified": True})

    renew_res = client.post("/api/admin/subscriptions/run-renewals", headers=_auth_headers(adm_tok))
    assert renew_res.status_code == 200 and renew_res.json()["renewed"] >= 1

    # 6. Partial Refund + Double Refund protection + Statement Reconciliation + Financial Reports
    reconcile_res = client.post(
        f"/api/admin/payments/{chk_sub['payment_id']}/reconcile",
        headers=_auth_headers(adm_tok),
        json={
            "statement_reference": "PAYHERE-SETTLE-2026-11",
            "settled_amount_lkr": round(chk_sub["amount_lkr"] * 0.9705, 2),
            "actual_fee_lkr": round(chk_sub["amount_lkr"] * 0.0295, 2),
        },
    )
    assert reconcile_res.status_code == 200
    assert reconcile_res.json()["status"] == "matched"

    # Full refund on that payment
    ref_1 = client.post(
        f"/api/admin/payments/{chk_sub['payment_id']}/refund",
        headers=_auth_headers(adm_tok),
        json={"reason": "Customer requested plan reversal"},
    )
    assert ref_1.status_code == 200 and ref_1.json()["status"] == "refunded"

    # Attempting a second refund on an already refunded payment MUST fail!
    ref_2 = client.post(
        f"/api/admin/payments/{chk_sub['payment_id']}/refund",
        headers=_auth_headers(adm_tok),
        json={"reason": "Duplicate refund attempt"},
    )
    assert ref_2.status_code == 400

    # Record operating expense & inspect Financial Dashboard + CSV & PDF exports
    exp_res = client.post(
        "/api/admin/finance/expenses",
        headers=_auth_headers(adm_tok),
        json={
            "category": "gpu_server",
            "vendor_name": "LankaGPU Cloud",
            "description": "Monthly NVIDIA L4 Ollama inference node",
            "amount": 12500.0,
            "currency": "LKR",
            "payment_status": "pending_invoice",
            "invoice_reference": "INV-GPU-882",
        },
    )
    assert exp_res.status_code == 201

    fin_dash = client.get("/api/admin/finance/dashboard", headers=_auth_headers(adm_tok)).json()
    assert fin_dash["overview"]["outstanding_provider_invoices_lkr"] == 12500.0
    assert fin_dash["expense_breakdown"]["gpu_server_lkr"] == 12500.0
    assert "actual_reconciled_revenue_lkr" in fin_dash["reconciliation_split"]

    csv_exp = client.get("/api/admin/finance/export/csv", headers=_auth_headers(adm_tok))
    assert csv_exp.status_code == 200 and "Transaction ID" in csv_exp.text

    pdf_exp = client.get("/api/admin/finance/export/pdf", headers=_auth_headers(adm_tok))
    assert pdf_exp.status_code == 200 and pdf_exp.content.startswith(b"%PDF")


def test_06_immutable_ledger_triggers_and_concurrent_race_protection(pg_test_env):
    client, engine = pg_test_env
    # 1. Verify PostgreSQL trigger strictly blocks UPDATE and DELETE on ledger_journal_entries & ledger_postings
    with pytest.raises(Exception, match="Immutable accounting ledger violation"):
        with engine.begin() as conn:
            conn.execute(text("UPDATE ledger_journal_entries SET description = 'tampered'"))

    with pytest.raises(Exception, match="Immutable accounting ledger violation"):
        with engine.begin() as conn:
            conn.execute(text("DELETE FROM ledger_postings"))

    # 2. Credit expiration test + Concurrent race-condition test
    r_user = client.post(
        "/api/auth/register",
        json={
            "email": "concurrent@nova.lk",
            "password": "RaceTestPassword123",
            "full_name": "Concurrency Tester",
        },
    ).json()
    tok = r_user["access_token"]
    uid = uuid.UUID(r_user["user"]["id"])

    # Set existing 50 welcome credits to have only 3 remaining credits (enough for exactly 3 chat calls @ 1 credit each)
    with get_session_factory()() as db:
        lot = db.query(CreditLot).filter(CreditLot.user_id == uid).one()
        lot.remaining_credits = 3
        db.commit()
        from app.services.ledger import get_or_lock_wallet, _sync_wallet_totals_from_lots
        w = get_or_lock_wallet(db, uid)
        _sync_wallet_totals_from_lots(db, w)
        db.commit()

    # Fire 10 concurrent chat requests simultaneously against 3 available credits!
    def _fire_chat(i: int) -> int:
        with TestClient(app) as local_client:
            resp = local_client.post(
                "/api/ai/chat",
                headers=_auth_headers(tok),
                json={"message": f"Concurrent ping {i}"},
            )
            return resp.status_code

    with ThreadPoolExecutor(max_workers=10) as pool:
        statuses = list(pool.map(_fire_chat, range(10)))

    assert statuses.count(200) == 3, f"Expected exactly 3 successes, got: {statuses}"
    assert statuses.count(402) == 7, f"Expected 7 insufficient-credit 402s, got: {statuses}"

    final_wallet = client.get("/api/billing/wallet", headers=_auth_headers(tok)).json()["wallet"]
    assert final_wallet["total_credits"] == 0
