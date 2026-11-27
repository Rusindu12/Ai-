from __future__ import annotations

import uuid
from datetime import date
from decimal import Decimal
from typing import Any, Dict, List, Optional

import psutil
from fastapi import APIRouter, Depends, HTTPException, Query, Request, Response
from pydantic import BaseModel, Field
from sqlalchemy import desc, func, or_, select
from sqlalchemy.orm import Session

from app.api.deps import get_client_ip, log_admin_audit, require_admin
from app.core.cache import redis_runtime
from app.core.security import encrypt_secret
from app.db.models import (
    AIFeatureConfig,
    AIModel,
    AIProvider,
    AIUsageLog,
    AuditLog,
    CreditPackage,
    CreditTransaction,
    CreditWallet,
    LedgerJournalEntry,
    LedgerPosting,
    OperatingExpense,
    PaymentTransaction,
    Promotion,
    SecurityLog,
    SubscriptionPlan,
    SystemSetting,
    User,
    UserSubscription,
    utcnow,
)
from app.db.session import database_health, get_db
from app.services.ai_gateway import check_all_providers_health
from app.services.finance import (
    compute_financial_dashboard,
    export_financial_report_pdf,
    export_transactions_csv,
    query_transactions,
    record_operating_expense_atomic,
    record_other_income_atomic,
)
from app.services.ledger import (
    InsufficientCreditsError,
    allocate_credits_atomic,
    deduct_credits_atomic,
    money,
)
from app.services.payments import (
    PaymentOperationError,
    process_refund_atomic,
    reconcile_payment_with_statement,
    run_due_subscription_renewals,
)

router = APIRouter(prefix="/api/admin", tags=["Admin Dashboard & Financial System"])


class UserStatusUpdate(BaseModel):
    is_suspended: bool
    suspended_reason: Optional[str] = None


class AdminCreditAdjustRequest(BaseModel):
    delta: int = Field(..., description="Positive to grant credits, negative to deduct credits")
    bucket_type: str = Field(default="bonus")
    reason: str = Field(..., min_length=3, max_length=255)
    expires_in_days: Optional[int] = None
    idempotency_key: Optional[str] = None


class ProviderConfigUpdate(BaseModel):
    base_url: Optional[str] = None
    api_key: Optional[str] = None
    is_enabled: Optional[bool] = None


class AIModelCreateRequest(BaseModel):
    provider_slug: str
    model_key: str = Field(..., min_length=2, max_length=96)
    provider_model_name: str = Field(..., min_length=2, max_length=128)
    display_name: str = Field(..., min_length=2, max_length=120)
    category: str = Field(default="chat")
    tier: str = Field(default="free")
    is_free_opensource: bool = True
    is_primary: bool = False
    is_backup: bool = False
    fallback_model_key: Optional[str] = "nova-local-core"
    credit_cost_per_unit: int = Field(default=1, ge=0)
    provider_cost_per_1k_tokens_lkr: float = Field(default=0.0, ge=0.0)
    provider_cost_per_call_lkr: float = Field(default=0.0, ge=0.0)
    context_window: int = Field(default=32768, ge=512)


class AIModelPatchRequest(BaseModel):
    display_name: Optional[str] = None
    tier: Optional[str] = None
    is_primary: Optional[bool] = None
    is_backup: Optional[bool] = None
    fallback_model_key: Optional[str] = None
    credit_cost_per_unit: Optional[int] = Field(default=None, ge=0)
    provider_cost_per_1k_tokens_lkr: Optional[float] = Field(default=None, ge=0.0)
    provider_cost_per_call_lkr: Optional[float] = Field(default=None, ge=0.0)
    is_enabled: Optional[bool] = None


class AIFeaturePatchRequest(BaseModel):
    primary_model_key: Optional[str] = None
    backup_model_key: Optional[str] = None
    credit_cost: Optional[int] = Field(default=None, ge=0)
    min_plan_tier: Optional[str] = None
    is_enabled: Optional[bool] = None


class SubscriptionPlanUpsertRequest(BaseModel):
    code: str
    name: str
    tier: str = "standard"
    billing_interval: str = "monthly"
    duration_days: int = 30
    price_lkr: float = Field(..., ge=0)
    discount_percent: float = Field(default=0.0, ge=0, lt=100)
    included_credits: int = Field(..., ge=0)
    bonus_credits: int = Field(default=0, ge=0)
    daily_request_limit: int = Field(default=200, ge=1)
    allowed_model_tiers: List[str] = Field(default_factory=lambda: ["free", "standard"])
    auto_renew_default: bool = True
    description: Optional[str] = None
    is_active: bool = True


class SubscriptionPlanPatchRequest(BaseModel):
    name: Optional[str] = None
    price_lkr: Optional[float] = Field(default=None, ge=0)
    discount_percent: Optional[float] = Field(default=None, ge=0, lt=100)
    included_credits: Optional[int] = Field(default=None, ge=0)
    bonus_credits: Optional[int] = Field(default=None, ge=0)
    daily_request_limit: Optional[int] = Field(default=None, ge=1)
    is_active: Optional[bool] = None


class CreditPackCreateRequest(BaseModel):
    code: str
    name: str
    description: Optional[str] = None
    credits: int = Field(..., gt=0)
    bonus_credits: int = Field(default=0, ge=0)
    price_lkr: float = Field(..., gt=0)
    validity_days: Optional[int] = None


class PromotionCreateRequest(BaseModel):
    code: str
    description: Optional[str] = None
    discount_percent: float = Field(default=0.0, ge=0, le=100)
    bonus_credits: int = Field(default=0, ge=0)
    max_redemptions: Optional[int] = None


class RefundRequest(BaseModel):
    refund_amount_lkr: Optional[float] = None
    reason: str = Field(..., min_length=3, max_length=255)
    idempotency_key: Optional[str] = None


class ReconcileStatementRequest(BaseModel):
    statement_reference: str = Field(..., min_length=3, max_length=160)
    settled_amount_lkr: float = Field(..., ge=0)
    actual_fee_lkr: float = Field(default=0.0, ge=0)


class OperatingExpenseCreateRequest(BaseModel):
    category: str
    vendor_name: str = Field(..., min_length=2, max_length=160)
    description: str = Field(..., min_length=3, max_length=500)
    amount: float = Field(..., gt=0)
    currency: str = Field(default="LKR")
    payment_status: str = Field(default="paid")
    incurred_date: Optional[date] = None
    invoice_reference: Optional[str] = None
    idempotency_key: Optional[str] = None


class OtherIncomeCreateRequest(BaseModel):
    source_name: str = Field(..., min_length=2, max_length=160)
    description: str = Field(..., min_length=3, max_length=500)
    amount_lkr: float = Field(..., gt=0)
    idempotency_key: Optional[str] = None


class ActualProviderCostPatch(BaseModel):
    actual_provider_cost_lkr: float = Field(..., ge=0)


# ---------------------------------------------------------------------------
# 1. USER MANAGEMENT
# ---------------------------------------------------------------------------
@router.get("/users")
def admin_list_users(
    search: Optional[str] = Query(default=None),
    admin: User = Depends(require_admin),
    db: Session = Depends(get_db),
) -> Dict[str, Any]:
    stmt = select(User).where(User.deleted_at.is_(None)).order_by(desc(User.created_at))
    if search:
        q = f"%{search.strip()}%"
        stmt = stmt.where(or_(User.email.ilike(q), User.full_name.ilike(q)))
    users = db.scalars(stmt.limit(100)).all()

    wallets = {w.user_id: w for w in db.scalars(select(CreditWallet)).all()}
    active_subs = {
        s.user_id: s
        for s in db.scalars(select(UserSubscription).where(UserSubscription.status == "active")).all()
    }
    plans = {p.id: p for p in db.scalars(select(SubscriptionPlan)).all()}

    return {
        "users": [
            {
                "id": str(u.id),
                "email": u.email,
                "full_name": u.full_name,
                "role": u.role,
                "auth_provider": u.auth_provider,
                "is_suspended": u.is_suspended,
                "suspended_reason": u.suspended_reason,
                "mfa_enabled": u.mfa_enabled,
                "total_credits": wallets[u.id].total_credits if u.id in wallets else 0,
                "active_plan": plans[active_subs[u.id].plan_id].name if u.id in active_subs and active_subs[u.id].plan_id in plans else "Free",
                "created_at": u.created_at.isoformat(),
                "last_login_at": u.last_login_at.isoformat() if u.last_login_at else None,
            }
            for u in users
        ]
    }


@router.patch("/users/{user_id}/status")
def admin_update_user_status(
    user_id: uuid.UUID,
    body: UserStatusUpdate,
    request: Request,
    admin: User = Depends(require_admin),
    db: Session = Depends(get_db),
) -> Dict[str, Any]:
    target = db.get(User, user_id)
    if target is None:
        raise HTTPException(status_code=404, detail="User not found.")
    if target.id == admin.id and body.is_suspended:
        raise HTTPException(status_code=400, detail="Administrators cannot suspend their own account.")

    target.is_suspended = body.is_suspended
    target.suspended_reason = body.suspended_reason
    log_admin_audit(
        db,
        admin=admin,
        action="user_suspended" if body.is_suspended else "user_reactivated",
        target_type="user",
        target_id=str(target.id),
        details={"reason": body.suspended_reason},
        ip_address=get_client_ip(request),
    )
    db.commit()
    return {"id": str(target.id), "is_suspended": target.is_suspended}


@router.post("/users/{user_id}/credits")
def admin_adjust_user_credits(
    user_id: uuid.UUID,
    body: AdminCreditAdjustRequest,
    request: Request,
    admin: User = Depends(require_admin),
    db: Session = Depends(get_db),
) -> Dict[str, Any]:
    target = db.get(User, user_id)
    if target is None:
        raise HTTPException(status_code=404, detail="User not found.")
    if body.delta == 0:
        raise HTTPException(status_code=400, detail="Delta must be non-zero.")

    idem = body.idempotency_key or f"adm_cred:{uuid.uuid4().hex}"
    try:
        if body.delta > 0:
            wallet, tx, _ = allocate_credits_atomic(
                db,
                user_id=target.id,
                amount=body.delta,
                bucket_type=body.bucket_type,
                tx_type="admin_adjustment",
                idempotency_key=idem,
                description=f"Admin grant ({admin.email}): {body.reason}",
                expires_in_days=body.expires_in_days,
                created_by_admin_id=admin.id,
            )
        else:
            wallet, tx, _ = deduct_credits_atomic(
                db,
                user_id=target.id,
                amount=abs(body.delta),
                idempotency_key=idem,
                description=f"Admin deduction ({admin.email}): {body.reason}",
                tx_type="admin_adjustment",
                created_by_admin_id=admin.id,
            )
    except InsufficientCreditsError as exc:
        raise HTTPException(status_code=400, detail=str(exc)) from exc

    log_admin_audit(
        db,
        admin=admin,
        action="admin_credit_adjustment",
        target_type="user",
        target_id=str(target.id),
        details={"delta": body.delta, "bucket": body.bucket_type, "reason": body.reason},
        ip_address=get_client_ip(request),
    )
    db.commit()
    return {"user_id": str(target.id), "total_credits": wallet.total_credits, "transaction_id": str(tx.id)}


@router.get("/users/{user_id}/activity")
def admin_get_user_activity(
    user_id: uuid.UUID,
    admin: User = Depends(require_admin),
    db: Session = Depends(get_db),
) -> Dict[str, Any]:
    user = db.get(User, user_id)
    if user is None:
        raise HTTPException(status_code=404, detail="User not found.")
    ai_logs = db.scalars(
        select(AIUsageLog).where(AIUsageLog.user_id == user_id).order_by(desc(AIUsageLog.created_at)).limit(30)
    ).all()
    cred_txs = db.scalars(
        select(CreditTransaction).where(CreditTransaction.user_id == user_id).order_by(desc(CreditTransaction.created_at)).limit(30)
    ).all()
    return {
        "ai_requests": [
            {
                "id": str(l.id),
                "feature_code": l.feature_code,
                "model": l.executed_model_key,
                "credits_charged": l.credits_charged,
                "status": l.status,
                "created_at": l.created_at.isoformat(),
            }
            for l in ai_logs
        ],
        "credit_transactions": [
            {
                "id": str(t.id),
                "tx_type": t.tx_type,
                "delta": t.delta,
                "balance_after": t.balance_after,
                "description": t.description,
                "created_at": t.created_at.isoformat(),
            }
            for t in cred_txs
        ],
    }


# ---------------------------------------------------------------------------
# 2. AI GATEWAY & MODEL MANAGEMENT
# ---------------------------------------------------------------------------
@router.get("/ai/providers")
def admin_list_ai_providers(
    admin: User = Depends(require_admin),
    db: Session = Depends(get_db),
) -> Dict[str, Any]:
    providers = db.scalars(select(AIProvider).order_by(AIProvider.slug)).all()
    models = db.scalars(select(AIModel).order_by(AIModel.category, AIModel.display_name)).all()
    features = db.scalars(select(AIFeatureConfig).order_by(AIFeatureConfig.feature_code)).all()
    prov_by_id = {p.id: p.slug for p in providers}

    return {
        "providers": [
            {
                "id": str(p.id),
                "slug": p.slug,
                "name": p.name,
                "provider_type": p.provider_type,
                "base_url": p.base_url,
                "has_api_key": bool(p.api_key_encrypted),
                "is_enabled": p.is_enabled,
                "health_status": p.health_status,
                "avg_latency_ms": p.avg_latency_ms,
                "external_requirements_note": p.external_requirements_note,
            }
            for p in providers
        ],
        "models": [
            {
                "id": str(m.id),
                "provider_slug": prov_by_id.get(m.provider_id, ""),
                "model_key": m.model_key,
                "provider_model_name": m.provider_model_name,
                "display_name": m.display_name,
                "category": m.category,
                "tier": m.tier,
                "is_free_opensource": m.is_free_opensource,
                "is_primary": m.is_primary,
                "is_backup": m.is_backup,
                "fallback_model_key": m.fallback_model_key,
                "credit_cost_per_unit": m.credit_cost_per_unit,
                "provider_cost_per_1k_tokens_lkr": float(m.provider_cost_per_1k_tokens_lkr),
                "provider_cost_per_call_lkr": float(m.provider_cost_per_call_lkr),
                "is_enabled": m.is_enabled,
                "health_status": m.health_status,
            }
            for m in models
        ],
        "features": [
            {
                "feature_code": f.feature_code,
                "display_name": f.display_name,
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


@router.patch("/ai/providers/{provider_id}")
def admin_update_ai_provider(
    provider_id: uuid.UUID,
    body: ProviderConfigUpdate,
    request: Request,
    admin: User = Depends(require_admin),
    db: Session = Depends(get_db),
) -> Dict[str, Any]:
    prov = db.get(AIProvider, provider_id)
    if prov is None:
        raise HTTPException(status_code=404, detail="AI provider not found.")
    if body.base_url is not None:
        prov.base_url = body.base_url.strip()
    if body.api_key is not None:
        prov.api_key_encrypted = encrypt_secret(body.api_key.strip()) if body.api_key.strip() else None
    if body.is_enabled is not None:
        prov.is_enabled = body.is_enabled
    prov.updated_at = utcnow()

    log_admin_audit(
        db,
        admin=admin,
        action="ai_provider_updated",
        target_type="ai_provider",
        target_id=prov.slug,
        details={"is_enabled": prov.is_enabled, "api_key_updated": body.api_key is not None},
        ip_address=get_client_ip(request),
    )
    db.commit()
    return {"id": str(prov.id), "slug": prov.slug, "has_api_key": bool(prov.api_key_encrypted), "is_enabled": prov.is_enabled}


@router.post("/ai/health-check")
def admin_trigger_ai_health_check(
    admin: User = Depends(require_admin),
    db: Session = Depends(get_db),
) -> Dict[str, Any]:
    return {"providers": check_all_providers_health(db)}


@router.post("/ai/models", status_code=201)
def admin_add_ai_model(
    body: AIModelCreateRequest,
    request: Request,
    admin: User = Depends(require_admin),
    db: Session = Depends(get_db),
) -> Dict[str, Any]:
    prov = db.scalar(select(AIProvider).where(AIProvider.slug == body.provider_slug))
    if prov is None:
        raise HTTPException(status_code=404, detail=f"Provider '{body.provider_slug}' not found.")
    if db.scalar(select(AIModel).where(AIModel.model_key == body.model_key)) is not None:
        raise HTTPException(status_code=409, detail="Model key already exists.")

    m = AIModel(
        provider_id=prov.id,
        model_key=body.model_key.strip(),
        provider_model_name=body.provider_model_name.strip(),
        display_name=body.display_name.strip(),
        category=body.category,
        tier=body.tier,
        is_free_opensource=body.is_free_opensource,
        is_primary=body.is_primary,
        is_backup=body.is_backup,
        fallback_model_key=body.fallback_model_key,
        credit_cost_per_unit=body.credit_cost_per_unit,
        provider_cost_per_1k_tokens_lkr=Decimal(str(body.provider_cost_per_1k_tokens_lkr)),
        provider_cost_per_call_lkr=Decimal(str(body.provider_cost_per_call_lkr)),
        context_window=body.context_window,
        is_enabled=True,
    )
    db.add(m)
    log_admin_audit(
        db,
        admin=admin,
        action="ai_model_added",
        target_type="ai_model",
        target_id=m.model_key,
        details={"provider": prov.slug, "credit_cost": m.credit_cost_per_unit},
        ip_address=get_client_ip(request),
    )
    db.commit()
    db.refresh(m)
    return {"id": str(m.id), "model_key": m.model_key}


@router.patch("/ai/models/{model_id}")
def admin_update_ai_model(
    model_id: uuid.UUID,
    body: AIModelPatchRequest,
    request: Request,
    admin: User = Depends(require_admin),
    db: Session = Depends(get_db),
) -> Dict[str, Any]:
    m = db.get(AIModel, model_id)
    if m is None:
        raise HTTPException(status_code=404, detail="AI model not found.")
    for field, val in body.model_dump(exclude_unset=True).items():
        if field in ("provider_cost_per_1k_tokens_lkr", "provider_cost_per_call_lkr") and val is not None:
            setattr(m, field, Decimal(str(val)))
        else:
            setattr(m, field, val)
    m.updated_at = utcnow()
    log_admin_audit(
        db,
        admin=admin,
        action="ai_model_updated",
        target_type="ai_model",
        target_id=m.model_key,
        details=body.model_dump(exclude_unset=True),
        ip_address=get_client_ip(request),
    )
    db.commit()
    return {"id": str(m.id), "model_key": m.model_key, "is_enabled": m.is_enabled}


@router.delete("/ai/models/{model_id}")
def admin_delete_ai_model(
    model_id: uuid.UUID,
    request: Request,
    admin: User = Depends(require_admin),
    db: Session = Depends(get_db),
) -> Dict[str, Any]:
    m = db.get(AIModel, model_id)
    if m is None:
        raise HTTPException(status_code=404, detail="AI model not found.")
    if m.model_key.startswith("nova-local-"):
        raise HTTPException(status_code=400, detail="Core embedded fallback models cannot be deleted; disable if needed.")
    mkey = m.model_key
    db.delete(m)
    log_admin_audit(
        db,
        admin=admin,
        action="ai_model_deleted",
        target_type="ai_model",
        target_id=mkey,
        ip_address=get_client_ip(request),
    )
    db.commit()
    return {"status": "deleted", "model_key": mkey}


@router.patch("/ai/features/{feature_code}")
def admin_update_ai_feature(
    feature_code: str,
    body: AIFeaturePatchRequest,
    request: Request,
    admin: User = Depends(require_admin),
    db: Session = Depends(get_db),
) -> Dict[str, Any]:
    feat = db.get(AIFeatureConfig, feature_code)
    if feat is None:
        raise HTTPException(status_code=404, detail="AI feature not found.")
    for field, val in body.model_dump(exclude_unset=True).items():
        setattr(feat, field, val)
    feat.updated_at = utcnow()
    log_admin_audit(
        db,
        admin=admin,
        action="ai_feature_updated",
        target_type="ai_feature",
        target_id=feature_code,
        details=body.model_dump(exclude_unset=True),
        ip_address=get_client_ip(request),
    )
    db.commit()
    return {"feature_code": feat.feature_code, "primary_model_key": feat.primary_model_key, "credit_cost": feat.credit_cost}


# ---------------------------------------------------------------------------
# 3. PACKAGE & PROMOTION MANAGEMENT
# ---------------------------------------------------------------------------
@router.post("/packages/plans", status_code=201)
def admin_create_subscription_plan(
    body: SubscriptionPlanUpsertRequest,
    request: Request,
    admin: User = Depends(require_admin),
    db: Session = Depends(get_db),
) -> Dict[str, Any]:
    if db.scalar(select(SubscriptionPlan).where(SubscriptionPlan.code == body.code)) is not None:
        raise HTTPException(status_code=409, detail="Subscription plan code already exists.")
    plan = SubscriptionPlan(
        code=body.code.strip(),
        name=body.name.strip(),
        tier=body.tier,
        billing_interval=body.billing_interval,
        duration_days=body.duration_days,
        price_lkr=money(body.price_lkr),
        discount_percent=Decimal(str(body.discount_percent)),
        included_credits=body.included_credits,
        bonus_credits=body.bonus_credits,
        daily_request_limit=body.daily_request_limit,
        allowed_model_tiers=body.allowed_model_tiers,
        allowed_features=["*"],
        auto_renew_default=body.auto_renew_default,
        description=body.description,
        is_active=body.is_active,
    )
    db.add(plan)
    log_admin_audit(
        db,
        admin=admin,
        action="subscription_plan_created",
        target_type="subscription_plan",
        target_id=plan.code,
        details={"price_lkr": float(plan.price_lkr), "credits": plan.included_credits},
        ip_address=get_client_ip(request),
    )
    db.commit()
    db.refresh(plan)
    return {"id": str(plan.id), "code": plan.code}


@router.patch("/packages/plans/{plan_id}")
def admin_update_subscription_plan(
    plan_id: uuid.UUID,
    body: SubscriptionPlanPatchRequest,
    request: Request,
    admin: User = Depends(require_admin),
    db: Session = Depends(get_db),
) -> Dict[str, Any]:
    plan = db.get(SubscriptionPlan, plan_id)
    if plan is None:
        raise HTTPException(status_code=404, detail="Subscription plan not found.")
    updates = body.model_dump(exclude_unset=True)
    for k, v in updates.items():
        if k in ("price_lkr", "discount_percent") and v is not None:
            setattr(plan, k, Decimal(str(v)))
        else:
            setattr(plan, k, v)
    plan.updated_at = utcnow()
    log_admin_audit(
        db,
        admin=admin,
        action="subscription_plan_updated",
        target_type="subscription_plan",
        target_id=plan.code,
        details=updates,
        ip_address=get_client_ip(request),
    )
    db.commit()
    return {"id": str(plan.id), "code": plan.code, "price_lkr": float(plan.price_lkr), "is_active": plan.is_active}


@router.post("/packages/credit-packs", status_code=201)
def admin_create_credit_pack(
    body: CreditPackCreateRequest,
    request: Request,
    admin: User = Depends(require_admin),
    db: Session = Depends(get_db),
) -> Dict[str, Any]:
    pack = CreditPackage(
        code=body.code.strip(),
        name=body.name.strip(),
        description=body.description,
        credits=body.credits,
        bonus_credits=body.bonus_credits,
        price_lkr=money(body.price_lkr),
        validity_days=body.validity_days,
        is_active=True,
    )
    db.add(pack)
    log_admin_audit(
        db,
        admin=admin,
        action="credit_package_created",
        target_type="credit_package",
        target_id=pack.code,
        ip_address=get_client_ip(request),
    )
    db.commit()
    db.refresh(pack)
    return {"id": str(pack.id), "code": pack.code}


@router.post("/packages/promotions", status_code=201)
def admin_create_promotion(
    body: PromotionCreateRequest,
    request: Request,
    admin: User = Depends(require_admin),
    db: Session = Depends(get_db),
) -> Dict[str, Any]:
    promo = Promotion(
        code=body.code.strip().upper(),
        description=body.description,
        discount_percent=Decimal(str(body.discount_percent)),
        bonus_credits=body.bonus_credits,
        max_redemptions=body.max_redemptions,
        is_active=True,
    )
    db.add(promo)
    log_admin_audit(
        db,
        admin=admin,
        action="promotion_created",
        target_type="promotion",
        target_id=promo.code,
        ip_address=get_client_ip(request),
    )
    db.commit()
    db.refresh(promo)
    return {"id": str(promo.id), "code": promo.code}


# ---------------------------------------------------------------------------
# 4. PAYMENT MANAGEMENT, REFUNDS & STATEMENT RECONCILIATION
# ---------------------------------------------------------------------------
@router.post("/payments/{payment_id}/refund")
def admin_refund_payment(
    payment_id: uuid.UUID,
    body: RefundRequest,
    request: Request,
    admin: User = Depends(require_admin),
    db: Session = Depends(get_db),
) -> Dict[str, Any]:
    try:
        res = process_refund_atomic(
            db,
            payment_id=payment_id,
            refund_amount_lkr=Decimal(str(body.refund_amount_lkr)) if body.refund_amount_lkr is not None else None,
            reason=body.reason,
            idempotency_key=body.idempotency_key or f"ref_{uuid.uuid4().hex}",
            admin_user_id=admin.id,
        )
    except PaymentOperationError as exc:
        raise HTTPException(status_code=400, detail=str(exc)) from exc

    log_admin_audit(
        db,
        admin=admin,
        action="payment_refunded",
        target_type="payment_transaction",
        target_id=str(payment_id),
        details=res,
        ip_address=get_client_ip(request),
    )
    db.commit()
    return res


@router.post("/payments/{payment_id}/reconcile")
def admin_reconcile_payment(
    payment_id: uuid.UUID,
    body: ReconcileStatementRequest,
    request: Request,
    admin: User = Depends(require_admin),
    db: Session = Depends(get_db),
) -> Dict[str, Any]:
    try:
        res = reconcile_payment_with_statement(
            db,
            payment_id=payment_id,
            statement_reference=body.statement_reference,
            settled_amount_lkr=Decimal(str(body.settled_amount_lkr)),
            actual_fee_lkr=Decimal(str(body.actual_fee_lkr)),
            admin_user_id=admin.id,
        )
    except PaymentOperationError as exc:
        raise HTTPException(status_code=400, detail=str(exc)) from exc

    log_admin_audit(
        db,
        admin=admin,
        action="payment_reconciled",
        target_type="payment_transaction",
        target_id=str(payment_id),
        details=res,
        ip_address=get_client_ip(request),
    )
    db.commit()
    return res


@router.post("/subscriptions/run-renewals")
def admin_run_subscription_renewals(
    admin: User = Depends(require_admin),
    db: Session = Depends(get_db),
) -> Dict[str, Any]:
    return run_due_subscription_renewals(db)


# ---------------------------------------------------------------------------
# 5. CENTRALIZED NOVA AI FINANCIAL DASHBOARD, LEDGER & REPORTS
# ---------------------------------------------------------------------------
@router.get("/finance/dashboard")
def admin_get_financial_dashboard(
    admin: User = Depends(require_admin),
    db: Session = Depends(get_db),
) -> Dict[str, Any]:
    return compute_financial_dashboard(db)


@router.get("/finance/transactions")
def admin_search_transactions(
    search: Optional[str] = Query(default=None),
    status: Optional[str] = Query(default=None),
    tx_type: Optional[str] = Query(default=None),
    sort_by: str = Query(default="created_at"),
    sort_dir: str = Query(default="desc"),
    page: int = Query(default=1, ge=1),
    page_size: int = Query(default=25, ge=1, le=200),
    admin: User = Depends(require_admin),
    db: Session = Depends(get_db),
) -> Dict[str, Any]:
    return query_transactions(
        db,
        search=search,
        status=status,
        tx_type=tx_type,
        sort_by=sort_by,
        sort_dir=sort_dir,
        page=page,
        page_size=page_size,
    )


@router.get("/finance/export/csv")
def admin_export_csv(
    admin: User = Depends(require_admin),
    db: Session = Depends(get_db),
) -> Response:
    csv_data = export_transactions_csv(db)
    return Response(
        content=csv_data,
        media_type="text/csv",
        headers={"Content-Disposition": 'attachment; filename="nova-ai-transactions.csv"'},
    )


@router.get("/finance/export/pdf")
def admin_export_pdf(
    admin: User = Depends(require_admin),
    db: Session = Depends(get_db),
) -> Response:
    pdf_bytes = export_financial_report_pdf(db)
    return Response(
        content=pdf_bytes,
        media_type="application/pdf",
        headers={"Content-Disposition": 'attachment; filename="nova-ai-financial-report.pdf"'},
    )


@router.get("/finance/ledger")
def admin_list_ledger_entries(
    limit: int = Query(default=50, ge=1, le=200),
    admin: User = Depends(require_admin),
    db: Session = Depends(get_db),
) -> Dict[str, Any]:
    entries = db.scalars(
        select(LedgerJournalEntry).order_by(desc(LedgerJournalEntry.posted_at)).limit(limit)
    ).all()
    entry_ids = [e.id for e in entries]
    postings_by_entry: Dict[uuid.UUID, List[Dict[str, Any]]] = {eid: [] for eid in entry_ids}
    if entry_ids:
        postings = db.scalars(
            select(LedgerPosting).where(LedgerPosting.journal_entry_id.in_(entry_ids))
        ).all()
        for p in postings:
            postings_by_entry[p.journal_entry_id].append(
                {
                    "account_code": p.account_code,
                    "debit_lkr": float(p.debit_lkr),
                    "credit_lkr": float(p.credit_lkr),
                    "memo": p.memo,
                }
            )

    return {
        "journal_entries": [
            {
                "id": str(e.id),
                "entry_number": e.entry_number,
                "entry_type": e.entry_type,
                "reference_type": e.reference_type,
                "reference_id": e.reference_id,
                "description": e.description,
                "total_debit_lkr": float(e.total_debit_lkr),
                "total_credit_lkr": float(e.total_credit_lkr),
                "is_actual_reconciled": e.is_actual_reconciled,
                "posted_at": e.posted_at.isoformat(),
                "postings": postings_by_entry.get(e.id, []),
            }
            for e in entries
        ]
    }


@router.get("/finance/expenses")
def admin_list_operating_expenses(
    admin: User = Depends(require_admin),
    db: Session = Depends(get_db),
) -> Dict[str, Any]:
    exps = db.scalars(select(OperatingExpense).order_by(desc(OperatingExpense.created_at)).limit(100)).all()
    return {
        "expenses": [
            {
                "id": str(x.id),
                "category": x.category,
                "vendor_name": x.vendor_name,
                "description": x.description,
                "amount": float(x.amount),
                "currency": x.currency,
                "amount_lkr": float(x.amount_lkr),
                "payment_status": x.payment_status,
                "invoice_reference": x.invoice_reference,
                "incurred_date": x.incurred_date.isoformat(),
                "created_at": x.created_at.isoformat(),
            }
            for x in exps
        ]
    }


@router.post("/finance/expenses", status_code=201)
def admin_record_operating_expense(
    body: OperatingExpenseCreateRequest,
    request: Request,
    admin: User = Depends(require_admin),
    db: Session = Depends(get_db),
) -> Dict[str, Any]:
    try:
        exp = record_operating_expense_atomic(
            db,
            category=body.category,
            vendor_name=body.vendor_name,
            description=body.description,
            amount=Decimal(str(body.amount)),
            currency=body.currency,
            payment_status=body.payment_status,
            incurred_date=body.incurred_date or date.today(),
            invoice_reference=body.invoice_reference,
            admin_user_id=admin.id,
            idempotency_key=body.idempotency_key or f"exp_{uuid.uuid4().hex}",
        )
    except ValueError as exc:
        raise HTTPException(status_code=400, detail=str(exc)) from exc

    log_admin_audit(
        db,
        admin=admin,
        action="operating_expense_recorded",
        target_type="operating_expense",
        target_id=str(exp.id),
        details={"category": exp.category, "amount_lkr": float(exp.amount_lkr)},
        ip_address=get_client_ip(request),
    )
    db.commit()
    return {"id": str(exp.id), "amount_lkr": float(exp.amount_lkr), "payment_status": exp.payment_status}


@router.post("/finance/other-income", status_code=201)
def admin_record_other_income(
    body: OtherIncomeCreateRequest,
    request: Request,
    admin: User = Depends(require_admin),
    db: Session = Depends(get_db),
) -> Dict[str, Any]:
    je = record_other_income_atomic(
        db,
        source_name=body.source_name,
        description=body.description,
        amount_lkr=Decimal(str(body.amount_lkr)),
        admin_user_id=admin.id,
        idempotency_key=body.idempotency_key or f"oinc_{uuid.uuid4().hex}",
    )
    log_admin_audit(
        db,
        admin=admin,
        action="other_income_recorded",
        target_type="ledger_journal",
        target_id=str(je.id),
        details={"source": body.source_name, "amount_lkr": body.amount_lkr},
        ip_address=get_client_ip(request),
    )
    db.commit()
    return {"journal_entry_id": str(je.id), "amount_lkr": float(je.total_credit_lkr)}


@router.get("/finance/ai-usage")
def admin_list_ai_service_cost_logs(
    limit: int = Query(default=60, ge=1, le=200),
    admin: User = Depends(require_admin),
    db: Session = Depends(get_db),
) -> Dict[str, Any]:
    logs = db.scalars(select(AIUsageLog).order_by(desc(AIUsageLog.created_at)).limit(limit)).all()
    return {
        "ai_usage_logs": [
            {
                "id": str(l.id),
                "user_id": str(l.user_id),
                "provider": l.provider_slug,
                "requested_model": l.requested_model_key,
                "executed_model": l.executed_model_key,
                "feature_code": l.feature_code,
                "fallback_used": l.fallback_used,
                "usage_quantity": l.usage_quantity,
                "usage_unit": l.usage_unit,
                "credits_charged": l.credits_charged,
                "estimated_revenue_lkr": float(l.estimated_revenue_lkr),
                "estimated_provider_cost_lkr": float(l.estimated_provider_cost_lkr),
                "actual_provider_cost_lkr": float(l.actual_provider_cost_lkr) if l.actual_provider_cost_lkr is not None else None,
                "latency_ms": l.latency_ms,
                "status": l.status,
                "created_at": l.created_at.isoformat(),
            }
            for l in logs
        ]
    }


@router.patch("/finance/ai-usage/{log_id}/actual-cost")
def admin_reconcile_ai_actual_cost(
    log_id: uuid.UUID,
    body: ActualProviderCostPatch,
    admin: User = Depends(require_admin),
    db: Session = Depends(get_db),
) -> Dict[str, Any]:
    log = db.get(AIUsageLog, log_id)
    if log is None:
        raise HTTPException(status_code=404, detail="AI usage log not found.")
    log.actual_provider_cost_lkr = Decimal(str(body.actual_provider_cost_lkr))
    db.commit()
    return {"id": str(log.id), "actual_provider_cost_lkr": float(log.actual_provider_cost_lkr)}


# ---------------------------------------------------------------------------
# 6. SYSTEM MANAGEMENT, LOGS & RUNTIME SETTINGS
# ---------------------------------------------------------------------------
@router.get("/system/status")
def admin_get_system_status(
    admin: User = Depends(require_admin),
    db: Session = Depends(get_db),
) -> Dict[str, Any]:
    mem = psutil.virtual_memory()
    disk = psutil.disk_usage("/")
    providers = db.scalars(select(AIProvider).order_by(AIProvider.slug)).all()
    failed_reqs = int(
        db.scalar(select(func.count(AIUsageLog.id)).where(AIUsageLog.status == "failed")) or 0
    )

    return {
        "server": {
            "status": "online",
            "cpu_percent": psutil.cpu_percent(interval=0.05),
            "memory_used_mb": round(mem.used / (1024 * 1024), 1),
            "memory_total_mb": round(mem.total / (1024 * 1024), 1),
            "memory_percent": mem.percent,
            "disk_used_gb": round(disk.used / (1024 ** 3), 2),
            "disk_total_gb": round(disk.total / (1024 ** 3), 2),
            "disk_percent": disk.percent,
        },
        "database": database_health(),
        "redis": redis_runtime.health(),
        "ai_providers": [
            {"slug": p.slug, "name": p.name, "status": p.health_status, "latency_ms": p.avg_latency_ms}
            for p in providers
        ],
        "ai_failed_requests_count": failed_reqs,
    }


@router.get("/system/audit-logs")
def admin_get_audit_logs(
    admin: User = Depends(require_admin),
    db: Session = Depends(get_db),
) -> Dict[str, Any]:
    logs = db.scalars(select(AuditLog).order_by(desc(AuditLog.created_at)).limit(100)).all()
    return {
        "audit_logs": [
            {
                "id": str(l.id),
                "actor_user_id": str(l.actor_user_id) if l.actor_user_id else None,
                "action": l.action,
                "target_type": l.target_type,
                "target_id": l.target_id,
                "details": l.details_json,
                "ip_address": l.ip_address,
                "created_at": l.created_at.isoformat(),
            }
            for l in logs
        ]
    }


@router.get("/system/security-logs")
def admin_get_security_logs(
    admin: User = Depends(require_admin),
    db: Session = Depends(get_db),
) -> Dict[str, Any]:
    logs = db.scalars(select(SecurityLog).order_by(desc(SecurityLog.created_at)).limit(100)).all()
    return {
        "security_logs": [
            {
                "id": str(l.id),
                "event_type": l.event_type,
                "severity": l.severity,
                "user_id": str(l.user_id) if l.user_id else None,
                "ip_address": l.ip_address,
                "description": l.description,
                "created_at": l.created_at.isoformat(),
            }
            for l in logs
        ]
    }


@router.get("/system/settings")
def admin_get_system_settings(
    admin: User = Depends(require_admin),
    db: Session = Depends(get_db),
) -> Dict[str, Any]:
    rows = db.scalars(select(SystemSetting)).all()
    return {
        "settings": [
            {"key": r.key, "value": r.value_json, "description": r.description, "updated_at": r.updated_at.isoformat()}
            for r in rows
        ]
    }


@router.patch("/system/settings/{key}")
def admin_update_system_setting(
    key: str,
    value_json: Dict[str, Any],
    request: Request,
    admin: User = Depends(require_admin),
    db: Session = Depends(get_db),
) -> Dict[str, Any]:
    setting = db.get(SystemSetting, key)
    if setting is None:
        setting = SystemSetting(key=key, value_json=value_json, updated_by_admin_id=admin.id)
        db.add(setting)
    else:
        setting.value_json = value_json
        setting.updated_by_admin_id = admin.id
        setting.updated_at = utcnow()

    log_admin_audit(
        db,
        admin=admin,
        action="system_setting_updated",
        target_type="system_setting",
        target_id=key,
        details=value_json,
        ip_address=get_client_ip(request),
    )
    db.commit()
    return {"key": setting.key, "value": setting.value_json}
