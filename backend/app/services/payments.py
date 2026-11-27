from __future__ import annotations

import hashlib
import hmac
import json
import secrets
import uuid
from datetime import datetime, timedelta, timezone
from decimal import Decimal
from typing import Any, Dict, List, Optional, Tuple

from sqlalchemy import select
from sqlalchemy.orm import Session

from app.core.config import settings
from app.core.security import compute_hmac_sha256, detect_forbidden_card_data
from app.db.models import (
    CreditPackage,
    Currency,
    Notification,
    PaymentTransaction,
    PaymentWebhookEvent,
    Promotion,
    ReconciliationRecord,
    SecurityLog,
    SubscriptionPlan,
    User,
    UserSubscription,
    utcnow,
)
from app.services.ledger import (
    allocate_credits_atomic,
    deduct_credits_atomic,
    get_or_lock_wallet,
    money,
    post_journal_entry,
)

REVENUE_ACCOUNT_BY_PURPOSE = {
    "monthly_subscription": "4010",
    "yearly_subscription": "4020",
    "credit_package": "4030",
    "premium_ai_service": "4040",
    "image_generation": "4041",
    "video_generation": "4042",
    "voice_ai": "4043",
    "other": "4090",
}


class PaymentSecurityError(Exception):
    pass


class PaymentOperationError(Exception):
    pass


def convert_lkr_to_currency(db: Session, amount_lkr: Decimal, currency_code: str) -> Tuple[Decimal, Decimal, Currency]:
    curr = db.get(Currency, currency_code.upper())
    if curr is None or not curr.is_active:
        curr = db.get(Currency, "LKR")
    assert curr is not None
    converted = money(Decimal(str(amount_lkr)) * Decimal(str(curr.rate_from_lkr)))
    if converted <= Decimal("0.00"):
        converted = Decimal("0.01")
    fx_to_lkr = (Decimal("1") / Decimal(str(curr.rate_from_lkr))).quantize(Decimal("0.00000001"))
    return converted, fx_to_lkr, curr


def resolve_revenue_account(tx: PaymentTransaction, db: Session) -> str:
    if tx.purpose == "credit_package":
        return "4030"
    if tx.purpose in ("subscription_new", "subscription_renewal", "subscription_upgrade"):
        plan = db.get(SubscriptionPlan, tx.target_id) if tx.target_id else None
        if plan and plan.billing_interval == "yearly":
            return "4020"
        return "4010"
    if tx.purpose == "direct_ai_service":
        cat = (tx.feature_category or "").lower()
        if "image" in cat:
            return "4041"
        if "video" in cat:
            return "4042"
        if "voice" in cat or "tts" in cat or "stt" in cat:
            return "4043"
        return "4040"
    return "4090"


def create_checkout_session(
    db: Session,
    *,
    user: User,
    purpose: str,
    target_id: Optional[uuid.UUID],
    provider: str,
    currency: str,
    idempotency_key: str,
    promo_code: Optional[str] = None,
    direct_amount_lkr: Optional[Decimal] = None,
    feature_category: Optional[str] = None,
    client_ip: Optional[str] = None,
) -> Dict[str, Any]:
    existing = db.scalar(
        select(PaymentTransaction).where(PaymentTransaction.idempotency_key == idempotency_key)
    )
    if existing is not None:
        return _build_checkout_response(existing)

    provider_norm = provider.lower().strip()
    if provider_norm not in ("payhere", "stripe", "sandbox"):
        raise PaymentOperationError(f"Unsupported payment provider: {provider}")
    if provider_norm == "sandbox" and not settings.PAYMENT_SANDBOX_MODE:
        raise PaymentOperationError("Sandbox payment gateway is disabled in live production mode.")

    base_lkr = Decimal("0.00")
    item_title = "NOVA AI Purchase"
    extra_meta: Dict[str, Any] = {}

    if purpose == "credit_package":
        pkg = db.get(CreditPackage, target_id) if target_id else None
        if pkg is None or not pkg.is_active:
            raise PaymentOperationError("Selected credit package is unavailable.")
        base_lkr = Decimal(str(pkg.price_lkr))
        item_title = f"NOVA AI {pkg.name}"
        extra_meta = {
            "package_code": pkg.code,
            "credits": pkg.credits,
            "bonus_credits": pkg.bonus_credits,
            "validity_days": pkg.validity_days,
        }
    elif purpose in ("subscription_new", "subscription_renewal", "subscription_upgrade"):
        plan = db.get(SubscriptionPlan, target_id) if target_id else None
        if plan is None or not plan.is_active:
            raise PaymentOperationError("Selected subscription plan is unavailable.")
        disc_factor = (Decimal("100") - Decimal(str(plan.discount_percent or 0))) / Decimal("100")
        base_lkr = money(Decimal(str(plan.price_lkr)) * disc_factor)
        item_title = f"NOVA AI {plan.name} Subscription"
        extra_meta = {
            "plan_code": plan.code,
            "billing_interval": plan.billing_interval,
            "included_credits": plan.included_credits,
            "bonus_credits": plan.bonus_credits,
            "duration_days": plan.duration_days,
        }
    elif purpose == "direct_ai_service":
        if not direct_amount_lkr or Decimal(str(direct_amount_lkr)) <= 0:
            raise PaymentOperationError("Valid positive amount required for direct AI service payment.")
        base_lkr = money(direct_amount_lkr)
        item_title = f"NOVA AI Premium Service ({feature_category or 'AI Studio'})"
        extra_meta = {"direct_credits": max(10, int(base_lkr / Decimal("3.0")))}
    else:
        raise PaymentOperationError(f"Unsupported payment purpose: {purpose}")

    promo_bonus = 0
    applied_promo_code: Optional[str] = None
    if promo_code:
        promo = db.scalar(
            select(Promotion).where(
                Promotion.code == promo_code.strip().upper(),
                Promotion.is_active.is_(True),
            )
        )
        if promo is None:
            raise PaymentOperationError(f"Promotion code '{promo_code}' is invalid or inactive.")
        if promo.valid_until and promo.valid_until <= utcnow():
            raise PaymentOperationError(f"Promotion code '{promo_code}' has expired.")
        if promo.max_redemptions and promo.redemptions_count >= promo.max_redemptions:
            raise PaymentOperationError(f"Promotion code '{promo_code}' reached maximum redemptions.")

        if promo.discount_percent and promo.discount_percent > 0:
            base_lkr = money(base_lkr * (Decimal("100") - Decimal(str(promo.discount_percent))) / Decimal("100"))
        promo_bonus = int(promo.bonus_credits or 0)
        applied_promo_code = promo.code
        extra_meta["promo_bonus_credits"] = promo_bonus

    if base_lkr <= Decimal("0.00"):
        base_lkr = Decimal("1.00")

    converted_amount, fx_to_lkr, curr_obj = convert_lkr_to_currency(db, base_lkr, currency)
    if provider_norm not in curr_obj.supported_gateways:
        raise PaymentOperationError(
            f"Currency {curr_obj.code} is not supported by {provider_norm}. Supported: {curr_obj.supported_gateways}"
        )

    checkout_token = f"chk_{secrets.token_urlsafe(24)}"
    tx = PaymentTransaction(
        user_id=user.id,
        idempotency_key=idempotency_key,
        provider=provider_norm,
        purpose=purpose,
        target_id=target_id,
        promo_code=applied_promo_code,
        feature_category=feature_category,
        amount=converted_amount,
        currency=curr_obj.code,
        fx_rate_to_lkr=fx_to_lkr,
        amount_lkr=base_lkr,
        gateway_fee_lkr=Decimal("0.00"),
        refunded_amount_lkr=Decimal("0.00"),
        status="pending",
        checkout_token=checkout_token,
        metadata_json={"item_title": item_title, "client_ip": client_ip, **extra_meta},
    )
    db.add(tx)
    db.commit()
    db.refresh(tx)
    return _build_checkout_response(tx)


def _build_checkout_response(tx: PaymentTransaction) -> Dict[str, Any]:
    payhere_payload: Optional[Dict[str, Any]] = None
    if tx.provider == "payhere" and settings.PAYHERE_MERCHANT_ID and settings.PAYHERE_MERCHANT_SECRET:
        secret_md5 = hashlib.md5(settings.PAYHERE_MERCHANT_SECRET.encode("utf-8")).hexdigest().upper()
        amt_str = f"{Decimal(str(tx.amount)):.2f}"
        raw_sig = f"{settings.PAYHERE_MERCHANT_ID}{tx.id}{amt_str}{tx.currency}{secret_md5}"
        payhere_hash = hashlib.md5(raw_sig.encode("utf-8")).hexdigest().upper()
        payhere_payload = {
            "checkout_url": settings.PAYHERE_CHECKOUT_URL,
            "merchant_id": settings.PAYHERE_MERCHANT_ID,
            "order_id": str(tx.id),
            "amount": amt_str,
            "currency": tx.currency,
            "hash": payhere_hash,
        }

    return {
        "payment_id": str(tx.id),
        "status": tx.status,
        "provider": tx.provider,
        "purpose": tx.purpose,
        "amount": float(tx.amount),
        "currency": tx.currency,
        "amount_lkr": float(tx.amount_lkr),
        "checkout_token": tx.checkout_token,
        "hosted_checkout_path": f"/dashboard/checkout?token={tx.checkout_token}",
        "payhere_form": payhere_payload,
        "item_title": tx.metadata_json.get("item_title", "NOVA AI Purchase"),
    }


def build_signed_sandbox_webhook(
    *,
    payment_id: str,
    outcome: str,
    payment_method_type: str = "credit_card",
    card_brand: str = "Visa",
    card_last4: str = "4242",
    card_exp_month: Optional[int] = 12,
    card_exp_year: Optional[int] = 2029,
    event_id: Optional[str] = None,
    failure_reason: Optional[str] = None,
) -> Tuple[bytes, str]:
    payload = {
        "event_id": event_id or f"evt_sbx_{uuid.uuid4().hex}",
        "event_type": "payment.succeeded" if outcome == "succeeded" else f"payment.{outcome}",
        "payment_id": payment_id,
        "provider_reference": f"sbx_ref_{uuid.uuid4().hex[:14]}",
        "outcome": outcome,
        "payment_method_type": payment_method_type,
        "card_brand": card_brand,
        "card_last4": (card_last4 or "0000")[-4:],
        "card_exp_month": card_exp_month,
        "card_exp_year": card_exp_year,
        "failure_reason": failure_reason,
    }
    body = json.dumps(payload, separators=(",", ":"), sort_keys=True).encode("utf-8")
    sig = compute_hmac_sha256(settings.SANDBOX_WEBHOOK_SECRET, body)
    return body, sig


def verify_webhook_signature(
    provider: str,
    raw_body: bytes,
    signature_header: str,
    parsed_payload: Dict[str, Any],
) -> bool:
    if provider == "sandbox":
        if not settings.PAYMENT_SANDBOX_MODE:
            return False
        expected = compute_hmac_sha256(settings.SANDBOX_WEBHOOK_SECRET, raw_body)
        return bool(signature_header) and hmac.compare_digest(signature_header.strip(), expected)

    if provider == "payhere":
        if not settings.PAYHERE_MERCHANT_SECRET:
            return False
        merchant_id = str(parsed_payload.get("merchant_id", ""))
        order_id = str(parsed_payload.get("order_id", ""))
        payhere_amount = str(parsed_payload.get("payhere_amount", ""))
        payhere_currency = str(parsed_payload.get("payhere_currency", ""))
        status_code = str(parsed_payload.get("status_code", ""))
        md5sig = str(parsed_payload.get("md5sig", "")).upper()
        secret_md5 = hashlib.md5(settings.PAYHERE_MERCHANT_SECRET.encode("utf-8")).hexdigest().upper()
        local_md5 = hashlib.md5(
            f"{merchant_id}{order_id}{payhere_amount}{payhere_currency}{status_code}{secret_md5}".encode("utf-8")
        ).hexdigest().upper()
        return hmac.compare_digest(md5sig, local_md5)

    if provider == "stripe":
        if not settings.STRIPE_WEBHOOK_SECRET or not signature_header:
            return False
        parts = dict(item.split("=", 1) for item in signature_header.split(",") if "=" in item)
        ts = parts.get("t", "")
        v1 = parts.get("v1", "")
        signed_payload = f"{ts}.{raw_body.decode('utf-8')}".encode("utf-8")
        expected = compute_hmac_sha256(settings.STRIPE_WEBHOOK_SECRET, signed_payload)
        return bool(v1) and hmac.compare_digest(v1, expected)

    return False


def process_verified_webhook(
    db: Session,
    *,
    provider: str,
    raw_body: bytes,
    signature_header: str,
    client_ip: Optional[str] = None,
) -> Dict[str, Any]:
    """
    Atomically processes a cryptographically verified payment webhook.
    Protects against raw card data, forged signatures, duplicate replays, and partial failures.
    """
    try:
        payload = json.loads(raw_body.decode("utf-8"))
    except Exception as exc:
        raise PaymentOperationError("Malformed JSON webhook body.") from exc

    pci_violation = detect_forbidden_card_data(payload)
    if pci_violation:
        db.add(
            SecurityLog(
                event_type="pci_raw_card_rejected",
                severity="critical",
                ip_address=client_ip,
                description=pci_violation,
                metadata_json={"provider": provider},
            )
        )
        db.commit()
        raise PaymentSecurityError(pci_violation)

    if not verify_webhook_signature(provider, raw_body, signature_header, payload):
        db.add(
            SecurityLog(
                event_type="webhook_signature_invalid",
                severity="high",
                ip_address=client_ip,
                description=f"Invalid {provider} webhook signature rejected.",
                metadata_json={"provider": provider},
            )
        )
        db.commit()
        raise PaymentSecurityError("Invalid payment webhook cryptographic signature.")

    event_id = str(payload.get("event_id") or payload.get("payment_id_ref") or "")
    payment_id_str = str(payload.get("payment_id") or payload.get("order_id") or "")
    if not event_id or not payment_id_str:
        raise PaymentOperationError("Webhook missing event_id or payment_id.")

    # Check webhook idempotency first
    already_seen = db.scalar(
        select(PaymentWebhookEvent).where(
            PaymentWebhookEvent.provider == provider,
            PaymentWebhookEvent.event_id == event_id,
        )
    )
    if already_seen is not None:
        return {"status": "duplicate_ignored", "event_id": event_id, "payment_id": payment_id_str}

    payment_uuid = uuid.UUID(payment_id_str)
    tx = db.scalar(
        select(PaymentTransaction).where(PaymentTransaction.id == payment_uuid).with_for_update()
    )
    if tx is None:
        raise PaymentOperationError(f"Payment transaction {payment_id_str} not found.")

    payload_hash = hashlib.sha256(raw_body).hexdigest()
    outcome = str(payload.get("outcome", "")).lower()
    if provider == "payhere":
        outcome = "succeeded" if str(payload.get("status_code")) == "2" else "failed"

    event_type = str(payload.get("event_type") or f"payment.{outcome}")
    wh_record = PaymentWebhookEvent(
        provider=provider,
        event_id=event_id,
        event_type=event_type,
        payment_id=tx.id,
        signature_verified=True,
        payload_hash=payload_hash,
        status="processed",
    )
    db.add(wh_record)

    # Guard against re-confirming an already finalized payment from a different event_id
    if tx.status in ("succeeded", "refunded", "partially_refunded"):
        db.commit()
        return {"status": "already_finalized", "payment_id": str(tx.id), "payment_status": tx.status}

    tx.payment_method_type = str(payload.get("payment_method_type") or "credit_card")[:32]
    tx.card_brand = str(payload.get("card_brand") or "Card")[:32]
    last4_raw = str(payload.get("card_last4") or "")
    tx.card_last4 = last4_raw[-4:] if last4_raw else None
    tx.card_exp_month = int(payload["card_exp_month"]) if payload.get("card_exp_month") else None
    tx.card_exp_year = int(payload["card_exp_year"]) if payload.get("card_exp_year") else None
    tx.provider_reference = str(payload.get("provider_reference") or f"{provider}_{event_id}")[:160]
    tx.updated_at = utcnow()

    if outcome != "succeeded":
        tx.status = "cancelled" if outcome == "cancelled" else "failed"
        tx.failure_reason = str(payload.get("failure_reason") or "Payment declined by issuer or cancelled.")
        db.add(
            Notification(
                user_id=tx.user_id,
                category="billing",
                title="Payment Unsuccessful",
                body=f"Your payment of {tx.currency} {tx.amount} did not complete ({tx.failure_reason}). No credits or charges were applied.",
                action_url="/dashboard/subscriptions",
            )
        )
        db.commit()
        return {"status": tx.status, "payment_id": str(tx.id), "failure_reason": tx.failure_reason}

    # --- ATOMIC PAYMENT CONFIRMATION + DOUBLE-ENTRY LEDGER + ENTITLEMENT ALLOCATION ---
    tx.status = "succeeded"
    gateway_fee_lkr = money(Decimal(str(tx.amount_lkr)) * Decimal("0.0295"))
    tx.gateway_fee_lkr = gateway_fee_lkr

    rev_account = resolve_revenue_account(tx, db)
    post_journal_entry(
        db,
        idempotency_key=f"je:pay_rev:{tx.id}",
        entry_type="payment_revenue",
        reference_type="payment_transaction",
        reference_id=str(tx.id),
        description=f"Payment confirmed ({tx.provider}) for {tx.purpose} — {tx.currency} {tx.amount}",
        lines=[
            {"account_code": "1010", "debit_lkr": tx.amount_lkr, "memo": "Gateway settlement clearing"},
            {"account_code": rev_account, "credit_lkr": tx.amount_lkr, "memo": f"Revenue: {tx.purpose}"},
        ],
        is_actual_reconciled=False,
        actor_user_id=tx.user_id,
    )

    if gateway_fee_lkr > Decimal("0.00"):
        post_journal_entry(
            db,
            idempotency_key=f"je:pay_fee:{tx.id}",
            entry_type="gateway_fee",
            reference_type="payment_transaction",
            reference_id=str(tx.id),
            description=f"Payment gateway processing fee ({tx.provider}) for payment {tx.id}",
            lines=[
                {"account_code": "5020", "debit_lkr": gateway_fee_lkr, "memo": "Gateway fee"},
                {"account_code": "1010", "credit_lkr": gateway_fee_lkr, "memo": "Deducted from settlement clearing"},
            ],
            is_actual_reconciled=False,
            actor_user_id=tx.user_id,
        )

    # Increment promo redemption if used
    if tx.promo_code:
        promo = db.scalar(
            select(Promotion).where(Promotion.code == tx.promo_code).with_for_update()
        )
        if promo is not None:
            promo.redemptions_count += 1

    promo_bonus = int(tx.metadata_json.get("promo_bonus_credits", 0))

    if tx.purpose == "credit_package":
        pkg = db.get(CreditPackage, tx.target_id) if tx.target_id else None
        paid_creds = int(pkg.credits if pkg else tx.metadata_json.get("credits", 0))
        bonus_creds = int(pkg.bonus_credits if pkg else tx.metadata_json.get("bonus_credits", 0))
        val_days = pkg.validity_days if pkg else tx.metadata_json.get("validity_days")
        unit_val = money(Decimal(str(tx.amount_lkr)) / Decimal(max(1, paid_creds)))

        allocate_credits_atomic(
            db,
            user_id=tx.user_id,
            amount=paid_creds,
            bucket_type="paid",
            tx_type="purchase",
            idempotency_key=f"cred:pay_main:{tx.id}",
            description=f"Purchased {paid_creds} paid credits ({tx.metadata_json.get('item_title')})",
            expires_in_days=val_days,
            unit_value_lkr=unit_val,
            source_ref=str(tx.id),
            payment_id=tx.id,
        )
        if bonus_creds > 0:
            allocate_credits_atomic(
                db,
                user_id=tx.user_id,
                amount=bonus_creds,
                bucket_type="bonus",
                tx_type="bonus_grant",
                idempotency_key=f"cred:pay_bonus:{tx.id}",
                description=f"Package bonus credits (+{bonus_creds})",
                expires_in_days=val_days or 180,
                source_ref=str(tx.id),
                payment_id=tx.id,
            )

    elif tx.purpose in ("subscription_new", "subscription_renewal", "subscription_upgrade"):
        plan = db.get(SubscriptionPlan, tx.target_id) if tx.target_id else None
        if plan is None:
            raise PaymentOperationError("Subscription plan missing during activation.")
        _activate_subscription_atomic(db, tx=tx, plan=plan)

    elif tx.purpose == "direct_ai_service":
        direct_creds = int(tx.metadata_json.get("direct_credits", 25))
        allocate_credits_atomic(
            db,
            user_id=tx.user_id,
            amount=direct_creds,
            bucket_type="paid",
            tx_type="purchase",
            idempotency_key=f"cred:direct:{tx.id}",
            description=f"Direct AI Studio service credits (+{direct_creds})",
            expires_in_days=365,
            source_ref=str(tx.id),
            payment_id=tx.id,
        )

    if promo_bonus > 0:
        allocate_credits_atomic(
            db,
            user_id=tx.user_id,
            amount=promo_bonus,
            bucket_type="promo",
            tx_type="promo_grant",
            idempotency_key=f"cred:promo:{tx.id}",
            description=f"Promotional code {tx.promo_code} bonus (+{promo_bonus} credits)",
            expires_in_days=30,
            source_ref=str(tx.id),
            payment_id=tx.id,
        )

    db.add(
        Notification(
            user_id=tx.user_id,
            category="billing",
            title="Payment Confirmed",
            body=f"Payment of {tx.currency} {tx.amount} succeeded for {tx.metadata_json.get('item_title')}. Your wallet and plan are synchronized across Web and Android.",
            action_url="/dashboard/credits",
        )
    )
    db.commit()
    return {"status": "succeeded", "payment_id": str(tx.id), "provider_reference": tx.provider_reference}


def _activate_subscription_atomic(db: Session, *, tx: PaymentTransaction, plan: SubscriptionPlan) -> UserSubscription:
    now = utcnow()
    existing_subs = db.scalars(
        select(UserSubscription)
        .where(UserSubscription.user_id == tx.user_id, UserSubscription.status == "active")
        .with_for_update()
    ).all()
    for old_sub in existing_subs:
        old_sub.status = "upgraded" if tx.purpose == "subscription_upgrade" else "expired"
        old_sub.auto_renew = False
        old_sub.updated_at = now

    period_end = now + timedelta(days=int(plan.duration_days))
    sub = UserSubscription(
        user_id=tx.user_id,
        plan_id=plan.id,
        status="active",
        auto_renew=plan.auto_renew_default,
        cancel_at_period_end=False,
        current_period_start=now,
        current_period_end=period_end,
        payment_provider=tx.provider,
        provider_subscription_ref=tx.provider_reference,
    )
    db.add(sub)
    db.flush()

    bucket = "yearly_sub" if plan.billing_interval == "yearly" else "monthly_sub"
    if plan.included_credits > 0:
        allocate_credits_atomic(
            db,
            user_id=tx.user_id,
            amount=int(plan.included_credits),
            bucket_type=bucket,
            tx_type="subscription_grant",
            idempotency_key=f"cred:sub_main:{tx.id}",
            description=f"{plan.name} subscription allocation (+{plan.included_credits} credits)",
            expires_at=period_end,
            source_ref=str(sub.id),
            payment_id=tx.id,
        )
    if plan.bonus_credits > 0:
        allocate_credits_atomic(
            db,
            user_id=tx.user_id,
            amount=int(plan.bonus_credits),
            bucket_type="bonus",
            tx_type="bonus_grant",
            idempotency_key=f"cred:sub_bonus:{tx.id}",
            description=f"{plan.name} bonus credits (+{plan.bonus_credits})",
            expires_at=period_end,
            source_ref=str(sub.id),
            payment_id=tx.id,
        )
    return sub


def process_refund_atomic(
    db: Session,
    *,
    payment_id: uuid.UUID,
    refund_amount_lkr: Optional[Decimal],
    reason: str,
    idempotency_key: str,
    admin_user_id: uuid.UUID,
) -> Dict[str, Any]:
    """
    Atomically processes full or partial refunds with double-refund protection,
    reversing ledger entries, proportional credit clawback, and subscription state update.
    """
    tx = db.scalar(
        select(PaymentTransaction).where(PaymentTransaction.id == payment_id).with_for_update()
    )
    if tx is None:
        raise PaymentOperationError("Payment transaction not found.")
    if tx.status not in ("succeeded", "partially_refunded"):
        raise PaymentOperationError(f"Cannot refund transaction in status '{tx.status}'.")

    refundable_remaining = money(Decimal(str(tx.amount_lkr)) - Decimal(str(tx.refunded_amount_lkr)))
    if refundable_remaining <= Decimal("0.00"):
        raise PaymentOperationError("Payment has already been completely refunded.")

    req_refund = money(refund_amount_lkr) if refund_amount_lkr is not None else refundable_remaining
    if req_refund <= Decimal("0.00") or req_refund > refundable_remaining:
        raise PaymentOperationError(
            f"Invalid refund amount {req_refund} LKR; maximum refundable is {refundable_remaining} LKR."
        )

    tx.refunded_amount_lkr = money(Decimal(str(tx.refunded_amount_lkr)) + req_refund)
    is_full_refund = tx.refunded_amount_lkr >= money(tx.amount_lkr)
    tx.status = "refunded" if is_full_refund else "partially_refunded"
    tx.updated_at = utcnow()

    post_journal_entry(
        db,
        idempotency_key=f"je:refund:{idempotency_key}",
        entry_type="payment_refund",
        reference_type="payment_transaction",
        reference_id=str(tx.id),
        description=f"Refund ({'full' if is_full_refund else 'partial'}) for payment {tx.id}: {reason}",
        lines=[
            {"account_code": "4900", "debit_lkr": req_refund, "memo": f"Customer refund: {reason}"},
            {"account_code": "1010", "credit_lkr": req_refund, "memo": "Refund disbursed via payment gateway"},
        ],
        is_actual_reconciled=tx.is_reconciled,
        actor_user_id=admin_user_id,
    )

    # Clawback proportional available credits without letting wallet go negative
    wallet = get_or_lock_wallet(db, tx.user_id)
    ratio = Decimal(str(req_refund)) / Decimal(str(tx.amount_lkr))
    granted_estimate = int(
        tx.metadata_json.get("credits", 0)
        + tx.metadata_json.get("included_credits", 0)
        + tx.metadata_json.get("bonus_credits", 0)
        + tx.metadata_json.get("direct_credits", 0)
    )
    clawback_target = min(int(wallet.total_credits), int(round(Decimal(granted_estimate) * ratio)))
    clawed_back = 0
    if clawback_target > 0:
        deduct_credits_atomic(
            db,
            user_id=tx.user_id,
            amount=clawback_target,
            idempotency_key=f"cred:refund_clawback:{idempotency_key}",
            description=f"Credit adjustment following refund of LKR {req_refund} ({reason})",
            tx_type="refund_clawback",
            payment_id=tx.id,
            created_by_admin_id=admin_user_id,
        )
        clawed_back = clawback_target

    if is_full_refund and tx.purpose in ("subscription_new", "subscription_renewal", "subscription_upgrade"):
        active_sub = db.scalar(
            select(UserSubscription)
            .where(UserSubscription.user_id == tx.user_id, UserSubscription.status == "active")
            .with_for_update()
        )
        if active_sub:
            active_sub.status = "cancelled"
            active_sub.auto_renew = False
            active_sub.cancelled_at = utcnow()

    db.add(
        Notification(
            user_id=tx.user_id,
            category="billing",
            title="Refund Processed",
            body=f"A refund of LKR {req_refund} has been processed for payment {str(tx.id)[:8]}.",
            action_url="/dashboard/credits",
        )
    )
    db.commit()
    return {
        "payment_id": str(tx.id),
        "status": tx.status,
        "refunded_amount_lkr": float(tx.refunded_amount_lkr),
        "credits_clawed_back": clawed_back,
    }


def reconcile_payment_with_statement(
    db: Session,
    *,
    payment_id: uuid.UUID,
    statement_reference: str,
    settled_amount_lkr: Decimal,
    actual_fee_lkr: Decimal,
    admin_user_id: uuid.UUID,
) -> Dict[str, Any]:
    """
    Reconciles an internal payment record against an external payment gateway settlement statement.
    Transfers funds from `1010 Gateway Clearing` to `1020 Operating Bank Account` and records any fee delta.
    """
    tx = db.scalar(
        select(PaymentTransaction).where(PaymentTransaction.id == payment_id).with_for_update()
    )
    if tx is None:
        raise PaymentOperationError("Payment transaction not found.")
    if tx.status not in ("succeeded", "partially_refunded", "refunded"):
        raise PaymentOperationError("Only completed/refunded transactions can be reconciled.")
    if tx.is_reconciled:
        existing_rec = db.scalar(
            select(ReconciliationRecord).where(ReconciliationRecord.payment_id == tx.id)
        )
        return {
            "payment_id": str(tx.id),
            "already_reconciled": True,
            "status": existing_rec.status if existing_rec else "matched",
        }

    settled = money(settled_amount_lkr)
    actual_fee = money(actual_fee_lkr)
    expected_net = money(
        Decimal(str(tx.amount_lkr))
        - Decimal(str(tx.refunded_amount_lkr))
        - actual_fee
    )
    discrepancy = money(settled - expected_net)

    fee_diff = money(actual_fee - Decimal(str(tx.gateway_fee_lkr)))
    if fee_diff > Decimal("0.00"):
        post_journal_entry(
            db,
            idempotency_key=f"je:recon_fee_up:{tx.id}",
            entry_type="reconciled_fee_adjustment",
            reference_type="payment_transaction",
            reference_id=str(tx.id),
            description=f"Gateway statement fee adjustment for {tx.id}",
            lines=[
                {"account_code": "5020", "debit_lkr": fee_diff, "memo": "Additional actual gateway fee"},
                {"account_code": "1010", "credit_lkr": fee_diff, "memo": "Clearing adjustment"},
            ],
            is_actual_reconciled=True,
            actor_user_id=admin_user_id,
        )
    elif fee_diff < Decimal("0.00"):
        abs_diff = abs(fee_diff)
        post_journal_entry(
            db,
            idempotency_key=f"je:recon_fee_down:{tx.id}",
            entry_type="reconciled_fee_adjustment",
            reference_type="payment_transaction",
            reference_id=str(tx.id),
            description=f"Gateway statement fee reduction for {tx.id}",
            lines=[
                {"account_code": "1010", "debit_lkr": abs_diff, "memo": "Clearing adjustment"},
                {"account_code": "5020", "credit_lkr": abs_diff, "memo": "Reduced actual gateway fee"},
            ],
            is_actual_reconciled=True,
            actor_user_id=admin_user_id,
        )

    if settled > Decimal("0.00"):
        post_journal_entry(
            db,
            idempotency_key=f"je:recon_bank:{tx.id}",
            entry_type="bank_settlement",
            reference_type="payment_transaction",
            reference_id=str(tx.id),
            description=f"Bank settlement reconciled against statement {statement_reference}",
            lines=[
                {"account_code": "1020", "debit_lkr": settled, "memo": f"Bank deposit ({statement_reference})"},
                {"account_code": "1010", "credit_lkr": settled, "memo": "Cleared from gateway"},
            ],
            is_actual_reconciled=True,
            actor_user_id=admin_user_id,
        )

    tx.gateway_fee_lkr = actual_fee
    tx.is_reconciled = True
    tx.reconciled_at = utcnow()
    tx.provider_statement_ref = statement_reference

    rec_status = "matched" if discrepancy == Decimal("0.00") else "discrepancy_adjusted"
    rec = ReconciliationRecord(
        payment_id=tx.id,
        provider=tx.provider,
        statement_reference=statement_reference,
        settled_amount_lkr=settled,
        actual_fee_lkr=actual_fee,
        discrepancy_lkr=discrepancy,
        status=rec_status,
        reconciled_by_admin_id=admin_user_id,
    )
    db.add(rec)
    db.commit()
    return {
        "payment_id": str(tx.id),
        "status": rec_status,
        "settled_amount_lkr": float(settled),
        "actual_fee_lkr": float(actual_fee),
        "discrepancy_lkr": float(discrepancy),
        "statement_reference": statement_reference,
    }


def run_due_subscription_renewals(db: Session) -> Dict[str, Any]:
    """
    Processes subscriptions reaching `current_period_end`:
    - If `cancel_at_period_end` or `not auto_renew`: transitions to `expired` / `cancelled`.
    - If `auto_renew` and `scheduled_next_plan_id` (downgrade) or current plan: renews atomically in sandbox/tokenized mode or marks renewal notification.
    """
    now = utcnow()
    due_subs = db.scalars(
        select(UserSubscription)
        .where(UserSubscription.status == "active", UserSubscription.current_period_end <= now)
        .with_for_update()
    ).all()

    renewed = 0
    expired = 0
    for sub in due_subs:
        if sub.cancel_at_period_end or not sub.auto_renew:
            sub.status = "cancelled" if sub.cancel_at_period_end else "expired"
            sub.updated_at = now
            expired += 1
            db.add(
                Notification(
                    user_id=sub.user_id,
                    category="subscription",
                    title="Subscription Ended",
                    body="Your subscription period has ended. Renew anytime from Subscriptions.",
                    action_url="/dashboard/subscriptions",
                )
            )
            continue

        next_plan_id = sub.scheduled_next_plan_id or sub.plan_id
        plan = db.get(SubscriptionPlan, next_plan_id)
        if plan is None or not plan.is_active:
            sub.status = "expired"
            expired += 1
            continue

        # Create & process atomic renewal transaction
        renewal_key = f"auto_renew:{sub.id}:{int(sub.current_period_end.timestamp())}"
        user = db.get(User, sub.user_id)
        if user is None:
            continue
        chk = create_checkout_session(
            db,
            user=user,
            purpose="subscription_renewal",
            target_id=plan.id,
            provider=sub.payment_provider or "sandbox",
            currency=user.preferred_currency or "LKR",
            idempotency_key=renewal_key,
        )
        if settings.PAYMENT_SANDBOX_MODE and (sub.payment_provider or "sandbox") == "sandbox":
            body, sig = build_signed_sandbox_webhook(
                payment_id=chk["payment_id"],
                outcome="succeeded",
                card_brand="Visa",
                card_last4="4242",
                event_id=f"evt_renew_{sub.id.hex}_{int(now.timestamp())}",
            )
            process_verified_webhook(db, provider="sandbox", raw_body=body, signature_header=sig)
            db.add(
                Notification(
                    user_id=user.id,
                    category="subscription",
                    title="Subscription Auto-Renewed",
                    body=f"Your {plan.name} plan renewed automatically and {plan.included_credits} fresh credits are ready.",
                    action_url="/dashboard/subscriptions",
                )
            )
            renewed += 1

    db.commit()
    return {"renewed": renewed, "expired": expired}
