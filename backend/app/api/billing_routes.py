from __future__ import annotations

import uuid
from decimal import Decimal
from typing import Any, Dict, Optional

from fastapi import APIRouter, Depends, Header, HTTPException, Query, Request
from pydantic import BaseModel, Field
from sqlalchemy import desc, select
from sqlalchemy.orm import Session

from app.api.deps import get_client_ip, get_current_user
from app.core.config import settings
from app.core.security import detect_forbidden_card_data
from app.db.models import (
    CreditLot,
    CreditPackage,
    CreditTransaction,
    Currency,
    Notification,
    PaymentTransaction,
    Promotion,
    SecurityLog,
    SubscriptionPlan,
    User,
    UserSubscription,
    utcnow,
)
from app.db.session import get_db
from app.services.ledger import expire_stale_credit_lots, get_or_lock_wallet, money
from app.services.payments import (
    PaymentOperationError,
    PaymentSecurityError,
    build_signed_sandbox_webhook,
    convert_lkr_to_currency,
    create_checkout_session,
    process_verified_webhook,
)

router = APIRouter(tags=["Credits, Subscriptions, Payments & Webhooks"])


class CreateCheckoutRequest(BaseModel):
    model_config = {"extra": "allow"}

    purpose: str = Field(..., description="credit_package | subscription_new | subscription_upgrade | subscription_renewal | direct_ai_service")
    target_id: Optional[str] = None
    provider: str = Field(default="sandbox")
    currency: str = Field(default="LKR")
    promo_code: Optional[str] = None
    idempotency_key: Optional[str] = None
    direct_amount_lkr: Optional[float] = None
    feature_category: Optional[str] = None


class SandboxHostedCompleteRequest(BaseModel):
    model_config = {"extra": "allow"}

    checkout_token: str
    outcome: str = Field(default="succeeded", description="succeeded | failed | cancelled")
    payment_method_type: str = Field(default="credit_card")
    card_brand: str = Field(default="Visa")
    tokenized_method_id: str = Field(default="tok_visa_4242")
    failure_reason: Optional[str] = None


class CancelSubscriptionRequest(BaseModel):
    immediate: bool = False


class ChangeSubscriptionPlanRequest(BaseModel):
    new_plan_id: str
    currency: str = Field(default="LKR")
    provider: str = Field(default="sandbox")


@router.get("/api/billing/catalog")
def get_billing_catalog(
    currency: str = Query(default="LKR"),
    db: Session = Depends(get_db),
) -> Dict[str, Any]:
    currencies = db.scalars(select(Currency).where(Currency.is_active.is_(True)).order_by(Currency.is_default.desc(), Currency.code)).all()
    plans = db.scalars(
        select(SubscriptionPlan).where(SubscriptionPlan.is_active.is_(True)).order_by(SubscriptionPlan.sort_order)
    ).all()
    packs = db.scalars(
        select(CreditPackage).where(CreditPackage.is_active.is_(True)).order_by(CreditPackage.sort_order)
    ).all()
    promos = db.scalars(select(Promotion).where(Promotion.is_active.is_(True))).all()

    _, _, selected_curr = convert_lkr_to_currency(db, Decimal("100.00"), currency)

    def _fmt_price(price_lkr: Decimal, disc_pct: Decimal = Decimal("0")) -> Dict[str, Any]:
        net_lkr = money(Decimal(str(price_lkr)) * (Decimal("100") - Decimal(str(disc_pct or 0))) / Decimal("100"))
        conv, _, c_obj = convert_lkr_to_currency(db, net_lkr, selected_curr.code)
        return {
            "base_price_lkr": float(price_lkr),
            "effective_price_lkr": float(net_lkr),
            "display_currency": c_obj.code,
            "display_symbol": c_obj.symbol,
            "display_amount": float(conv),
        }

    return {
        "selected_currency": selected_curr.code,
        "sandbox_mode": settings.PAYMENT_SANDBOX_MODE,
        "currencies": [
            {
                "code": c.code,
                "name": c.name,
                "symbol": c.symbol,
                "rate_from_lkr": float(c.rate_from_lkr),
                "supported_gateways": c.supported_gateways,
                "is_default": c.is_default,
            }
            for c in currencies
        ],
        "subscription_plans": [
            {
                "id": str(p.id),
                "code": p.code,
                "name": p.name,
                "tier": p.tier,
                "billing_interval": p.billing_interval,
                "duration_days": p.duration_days,
                "discount_percent": float(p.discount_percent),
                "included_credits": p.included_credits,
                "bonus_credits": p.bonus_credits,
                "daily_request_limit": p.daily_request_limit,
                "allowed_model_tiers": p.allowed_model_tiers,
                "auto_renew_default": p.auto_renew_default,
                "description": p.description,
                "pricing": _fmt_price(p.price_lkr, p.discount_percent),
            }
            for p in plans
        ],
        "credit_packages": [
            {
                "id": str(pk.id),
                "code": pk.code,
                "name": pk.name,
                "description": pk.description,
                "credits": pk.credits,
                "bonus_credits": pk.bonus_credits,
                "validity_days": pk.validity_days,
                "pricing": _fmt_price(pk.price_lkr),
            }
            for pk in packs
        ],
        "promotions": [
            {
                "code": pr.code,
                "description": pr.description,
                "discount_percent": float(pr.discount_percent),
                "bonus_credits": pr.bonus_credits,
            }
            for pr in promos
        ],
    }


@router.get("/api/billing/wallet")
def get_wallet_details(
    current_user: User = Depends(get_current_user),
    db: Session = Depends(get_db),
) -> Dict[str, Any]:
    wallet = get_or_lock_wallet(db, current_user.id)
    expire_stale_credit_lots(db, wallet)
    db.commit()

    lots = db.scalars(
        select(CreditLot)
        .where(CreditLot.user_id == current_user.id, CreditLot.remaining_credits > 0, CreditLot.is_expired.is_(False))
        .order_by(CreditLot.expires_at.asc().nulls_last())
    ).all()
    txs = db.scalars(
        select(CreditTransaction)
        .where(CreditTransaction.user_id == current_user.id)
        .order_by(desc(CreditTransaction.created_at))
        .limit(60)
    ).all()

    return {
        "wallet": {
            "total_credits": wallet.total_credits,
            "free_credits": wallet.free_credits,
            "paid_credits": wallet.paid_credits,
            "monthly_sub_credits": wallet.monthly_sub_credits,
            "yearly_sub_credits": wallet.yearly_sub_credits,
            "bonus_credits": wallet.bonus_credits,
            "promo_credits": wallet.promo_credits,
            "updated_at": wallet.updated_at.isoformat(),
        },
        "active_lots": [
            {
                "id": str(l.id),
                "bucket_type": l.bucket_type,
                "initial_credits": l.initial_credits,
                "remaining_credits": l.remaining_credits,
                "expires_at": l.expires_at.isoformat() if l.expires_at else None,
            }
            for l in lots
        ],
        "transactions": [
            {
                "id": str(t.id),
                "tx_type": t.tx_type,
                "delta": t.delta,
                "balance_after": t.balance_after,
                "bucket_breakdown": t.bucket_breakdown,
                "feature_code": t.feature_code,
                "description": t.description,
                "created_at": t.created_at.isoformat(),
            }
            for t in txs
        ],
    }


@router.get("/api/billing/subscription")
def get_user_subscriptions(
    current_user: User = Depends(get_current_user),
    db: Session = Depends(get_db),
) -> Dict[str, Any]:
    subs = db.scalars(
        select(UserSubscription)
        .where(UserSubscription.user_id == current_user.id)
        .order_by(desc(UserSubscription.created_at))
    ).all()
    plans_map = {p.id: p for p in db.scalars(select(SubscriptionPlan)).all()}

    items = []
    for s in subs:
        pl = plans_map.get(s.plan_id)
        next_pl = plans_map.get(s.scheduled_next_plan_id) if s.scheduled_next_plan_id else None
        items.append(
            {
                "id": str(s.id),
                "plan_id": str(s.plan_id),
                "plan_code": pl.code if pl else "",
                "plan_name": pl.name if pl else "",
                "tier": pl.tier if pl else "basic",
                "billing_interval": pl.billing_interval if pl else "monthly",
                "status": s.status,
                "auto_renew": s.auto_renew,
                "cancel_at_period_end": s.cancel_at_period_end,
                "scheduled_next_plan_name": next_pl.name if next_pl else None,
                "current_period_start": s.current_period_start.isoformat(),
                "current_period_end": s.current_period_end.isoformat(),
            }
        )
    active = next((i for i in items if i["status"] == "active"), None)
    return {"active": active, "history": items}


@router.post("/api/billing/subscription/cancel")
def cancel_user_subscription(
    body: CancelSubscriptionRequest,
    current_user: User = Depends(get_current_user),
    db: Session = Depends(get_db),
) -> Dict[str, Any]:
    sub = db.scalar(
        select(UserSubscription)
        .where(UserSubscription.user_id == current_user.id, UserSubscription.status == "active")
        .with_for_update()
    )
    if sub is None:
        raise HTTPException(status_code=404, detail="No active subscription found.")

    now = utcnow()
    sub.auto_renew = False
    sub.cancelled_at = now
    if body.immediate:
        sub.status = "cancelled"
        sub.current_period_end = now
    else:
        sub.cancel_at_period_end = True
    sub.updated_at = now
    db.add(
        Notification(
            user_id=current_user.id,
            category="subscription",
            title="Subscription Cancellation Updated",
            body="Immediate cancellation applied." if body.immediate else "Auto-renewal disabled; access continues until period end.",
            action_url="/dashboard/subscriptions",
        )
    )
    db.commit()
    return {"status": sub.status, "cancel_at_period_end": sub.cancel_at_period_end}


@router.post("/api/billing/subscription/change-plan")
def change_subscription_plan(
    body: ChangeSubscriptionPlanRequest,
    request: Request,
    current_user: User = Depends(get_current_user),
    db: Session = Depends(get_db),
) -> Dict[str, Any]:
    target_plan = db.get(SubscriptionPlan, uuid.UUID(body.new_plan_id))
    if target_plan is None or not target_plan.is_active:
        raise HTTPException(status_code=404, detail="Target subscription plan not found.")

    active_sub = db.scalar(
        select(UserSubscription)
        .where(UserSubscription.user_id == current_user.id, UserSubscription.status == "active")
        .with_for_update()
    )
    tier_order = {"basic": 1, "standard": 2, "premium": 3, "ultimate": 4}
    if active_sub:
        current_plan = db.get(SubscriptionPlan, active_sub.plan_id)
        if current_plan and tier_order.get(target_plan.tier, 0) < tier_order.get(current_plan.tier, 0):
            # Downgrade scheduled cleanly for next renewal cycle without losing current paid period
            active_sub.scheduled_next_plan_id = target_plan.id
            active_sub.updated_at = utcnow()
            db.commit()
            return {
                "mode": "downgrade_scheduled",
                "message": f"Downgrade to {target_plan.name} scheduled for {active_sub.current_period_end.strftime('%Y-%m-%d')}.",
            }

    # Immediate upgrade or new subscription goes through secure checkout
    chk = create_checkout_session(
        db,
        user=current_user,
        purpose="subscription_upgrade" if active_sub else "subscription_new",
        target_id=target_plan.id,
        provider=body.provider,
        currency=body.currency,
        idempotency_key=f"sub_change:{current_user.id}:{target_plan.id}:{uuid.uuid4().hex[:10]}",
        client_ip=get_client_ip(request),
    )
    return {"mode": "checkout_required", "checkout": chk}


@router.post("/api/billing/checkout")
def api_create_checkout(
    body: CreateCheckoutRequest,
    request: Request,
    current_user: User = Depends(get_current_user),
    db: Session = Depends(get_db),
) -> Dict[str, Any]:
    raw_dump = body.model_dump()
    pci_violation = detect_forbidden_card_data(raw_dump)
    if pci_violation:
        db.add(
            SecurityLog(
                event_type="pci_raw_card_rejected",
                severity="critical",
                user_id=current_user.id,
                ip_address=get_client_ip(request),
                description=pci_violation,
            )
        )
        db.commit()
        raise HTTPException(status_code=400, detail=pci_violation)

    try:
        return create_checkout_session(
            db,
            user=current_user,
            purpose=body.purpose,
            target_id=uuid.UUID(body.target_id) if body.target_id else None,
            provider=body.provider,
            currency=body.currency,
            idempotency_key=body.idempotency_key or f"chk_req_{uuid.uuid4().hex}",
            promo_code=body.promo_code,
            direct_amount_lkr=Decimal(str(body.direct_amount_lkr)) if body.direct_amount_lkr else None,
            feature_category=body.feature_category,
            client_ip=get_client_ip(request),
        )
    except PaymentOperationError as exc:
        raise HTTPException(status_code=400, detail=str(exc)) from exc


@router.get("/api/billing/checkout/{checkout_token}")
def get_checkout_by_token(
    checkout_token: str,
    current_user: User = Depends(get_current_user),
    db: Session = Depends(get_db),
) -> Dict[str, Any]:
    tx = db.scalar(select(PaymentTransaction).where(PaymentTransaction.checkout_token == checkout_token))
    if tx is None or tx.user_id != current_user.id:
        raise HTTPException(status_code=404, detail="Checkout session not found.")
    return {
        "payment_id": str(tx.id),
        "status": tx.status,
        "provider": tx.provider,
        "purpose": tx.purpose,
        "amount": float(tx.amount),
        "currency": tx.currency,
        "amount_lkr": float(tx.amount_lkr),
        "item_title": tx.metadata_json.get("item_title", "NOVA AI Purchase"),
        "promo_code": tx.promo_code,
        "sandbox_mode": settings.PAYMENT_SANDBOX_MODE,
    }


@router.post("/api/billing/sandbox/complete-hosted")
def complete_sandbox_hosted_checkout(
    body: SandboxHostedCompleteRequest,
    request: Request,
    current_user: User = Depends(get_current_user),
    db: Session = Depends(get_db),
) -> Dict[str, Any]:
    """
    PCI-Safe Sandbox Hosted Checkout Simulator:
    Accepts ONLY a tokenized payment method identifier (e.g., `tok_visa_4242`, `tok_mc_5555`, `tok_lankaqr_8811`)
    — NEVER raw card numbers, CVVs, or PINs — and dispatches a cryptographically signed webhook
    through the exact same server-side webhook verification pipeline used in production.
    """
    if not settings.PAYMENT_SANDBOX_MODE:
        raise HTTPException(status_code=403, detail="Sandbox hosted checkout is disabled.")

    pci_violation = detect_forbidden_card_data(body.model_dump())
    if pci_violation:
        db.add(
            SecurityLog(
                event_type="pci_raw_card_rejected",
                severity="critical",
                user_id=current_user.id,
                ip_address=get_client_ip(request),
                description=pci_violation,
            )
        )
        db.commit()
        raise HTTPException(status_code=400, detail=pci_violation)

    tx = db.scalar(select(PaymentTransaction).where(PaymentTransaction.checkout_token == body.checkout_token))
    if tx is None or tx.user_id != current_user.id:
        raise HTTPException(status_code=404, detail="Checkout session not found.")

    token_digits = "".join(ch for ch in body.tokenized_method_id if ch.isdigit())[-4:] or "4242"
    raw_wh_body, sig = build_signed_sandbox_webhook(
        payment_id=str(tx.id),
        outcome=body.outcome,
        payment_method_type=body.payment_method_type,
        card_brand=body.card_brand,
        card_last4=token_digits,
        failure_reason=body.failure_reason,
    )
    return process_verified_webhook(
        db,
        provider="sandbox",
        raw_body=raw_wh_body,
        signature_header=sig,
        client_ip=get_client_ip(request),
    )


@router.post("/api/webhooks/{provider}")
async def receive_payment_webhook(
    provider: str,
    request: Request,
    x_nova_webhook_signature: Optional[str] = Header(default=None),
    stripe_signature: Optional[str] = Header(default=None),
    db: Session = Depends(get_db),
) -> Dict[str, Any]:
    raw_body = await request.body()
    sig = x_nova_webhook_signature or stripe_signature or ""
    try:
        return process_verified_webhook(
            db,
            provider=provider.lower().strip(),
            raw_body=raw_body,
            signature_header=sig,
            client_ip=get_client_ip(request),
        )
    except PaymentSecurityError as exc:
        raise HTTPException(status_code=401, detail=str(exc)) from exc
    except PaymentOperationError as exc:
        raise HTTPException(status_code=400, detail=str(exc)) from exc


@router.get("/api/billing/payments")
def get_my_payments(
    current_user: User = Depends(get_current_user),
    db: Session = Depends(get_db),
) -> Dict[str, Any]:
    txs = db.scalars(
        select(PaymentTransaction)
        .where(PaymentTransaction.user_id == current_user.id)
        .order_by(desc(PaymentTransaction.created_at))
        .limit(50)
    ).all()
    return {
        "payments": [
            {
                "id": str(t.id),
                "purpose": t.purpose,
                "provider": t.provider,
                "item_title": t.metadata_json.get("item_title", t.purpose),
                "amount": float(t.amount),
                "currency": t.currency,
                "amount_lkr": float(t.amount_lkr),
                "refunded_amount_lkr": float(t.refunded_amount_lkr),
                "status": t.status,
                "card_brand": t.card_brand,
                "card_last4": t.card_last4,
                "provider_reference": t.provider_reference,
                "created_at": t.created_at.isoformat(),
            }
            for t in txs
        ]
    }


@router.get("/api/notifications")
def list_notifications(
    current_user: User = Depends(get_current_user),
    db: Session = Depends(get_db),
) -> Dict[str, Any]:
    rows = db.scalars(
        select(Notification)
        .where(Notification.user_id == current_user.id)
        .order_by(desc(Notification.created_at))
        .limit(50)
    ).all()
    return {
        "notifications": [
            {
                "id": str(n.id),
                "category": n.category,
                "title": n.title,
                "body": n.body,
                "is_read": n.is_read,
                "action_url": n.action_url,
                "created_at": n.created_at.isoformat(),
            }
            for n in rows
        ]
    }


@router.post("/api/notifications/read-all")
def mark_all_notifications_read(
    current_user: User = Depends(get_current_user),
    db: Session = Depends(get_db),
) -> Dict[str, Any]:
    rows = db.scalars(
        select(Notification).where(Notification.user_id == current_user.id, Notification.is_read.is_(False))
    ).all()
    for n in rows:
        n.is_read = True
    db.commit()
    return {"marked_read": len(rows)}
