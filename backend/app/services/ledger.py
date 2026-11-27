from __future__ import annotations

import uuid
from datetime import datetime, timedelta, timezone
from decimal import Decimal, ROUND_HALF_UP
from typing import Any, Dict, List, Optional, Tuple

from sqlalchemy import case, select
from sqlalchemy.orm import Session

from app.db.models import (
    CreditLot,
    CreditTransaction,
    CreditWallet,
    LedgerJournalEntry,
    LedgerPosting,
    utcnow,
)

TWOPLACES = Decimal("0.01")

BUCKET_COLUMN_MAP = {
    "free": "free_credits",
    "paid": "paid_credits",
    "monthly_sub": "monthly_sub_credits",
    "yearly_sub": "yearly_sub_credits",
    "bonus": "bonus_credits",
    "promo": "promo_credits",
}


class InsufficientCreditsError(Exception):
    def __init__(self, required: int, available: int) -> None:
        self.required = required
        self.available = available
        super().__init__(f"Insufficient credits: required {required}, available {available}.")


class LedgerIntegrityError(Exception):
    pass


def money(value: Any) -> Decimal:
    return Decimal(str(value)).quantize(TWOPLACES, rounding=ROUND_HALF_UP)


def post_journal_entry(
    db: Session,
    *,
    idempotency_key: str,
    entry_type: str,
    reference_type: str,
    reference_id: str,
    description: str,
    lines: List[Dict[str, Any]],
    is_actual_reconciled: bool = False,
    actor_user_id: Optional[uuid.UUID] = None,
) -> LedgerJournalEntry:
    """
    Posts an immutable double-entry accounting journal entry inside the current DB transaction.
    Idempotent by `idempotency_key`.
    Each line in `lines` must contain: `account_code`, `debit_lkr` or `credit_lkr`, and optional `memo`.
    """
    existing = db.scalar(
        select(LedgerJournalEntry).where(LedgerJournalEntry.idempotency_key == idempotency_key)
    )
    if existing is not None:
        return existing

    if len(lines) < 2:
        raise LedgerIntegrityError("Double-entry journal requires at least two posting lines.")

    total_debit = Decimal("0.00")
    total_credit = Decimal("0.00")
    normalized_lines: List[Tuple[str, Decimal, Decimal, Optional[str]]] = []

    for ln in lines:
        d = money(ln.get("debit_lkr", 0))
        c = money(ln.get("credit_lkr", 0))
        if d < 0 or c < 0 or (d > 0 and c > 0) or (d == 0 and c == 0):
            raise LedgerIntegrityError(f"Invalid posting amounts debit={d}, credit={c} for {ln.get('account_code')}")
        total_debit += d
        total_credit += c
        normalized_lines.append((str(ln["account_code"]), d, c, ln.get("memo")))

    if total_debit <= 0 or total_debit != total_credit:
        raise LedgerIntegrityError(
            f"Unbalanced journal entry '{idempotency_key}': debits={total_debit}, credits={total_credit}"
        )

    entry = LedgerJournalEntry(
        idempotency_key=idempotency_key,
        entry_type=entry_type,
        reference_type=reference_type,
        reference_id=str(reference_id),
        description=description,
        currency="LKR",
        total_debit_lkr=total_debit,
        total_credit_lkr=total_credit,
        is_actual_reconciled=is_actual_reconciled,
        actor_user_id=actor_user_id,
    )
    db.add(entry)
    db.flush()

    for acct_code, debit_amt, credit_amt, memo in normalized_lines:
        db.add(
            LedgerPosting(
                journal_entry_id=entry.id,
                account_code=acct_code,
                debit_lkr=debit_amt,
                credit_lkr=credit_amt,
                memo=memo,
            )
        )
    db.flush()
    return entry


def get_or_lock_wallet(db: Session, user_id: uuid.UUID) -> CreditWallet:
    wallet = db.scalar(
        select(CreditWallet).where(CreditWallet.user_id == user_id).with_for_update()
    )
    if wallet is None:
        wallet = CreditWallet(
            user_id=user_id,
            free_credits=0,
            paid_credits=0,
            monthly_sub_credits=0,
            yearly_sub_credits=0,
            bonus_credits=0,
            promo_credits=0,
            total_credits=0,
            version=1,
        )
        db.add(wallet)
        db.flush()
        wallet = db.scalar(
            select(CreditWallet).where(CreditWallet.user_id == user_id).with_for_update()
        )
        assert wallet is not None
    return wallet


def _sync_wallet_totals_from_lots(db: Session, wallet: CreditWallet) -> None:
    active_lots = db.scalars(
        select(CreditLot).where(
            CreditLot.user_id == wallet.user_id,
            CreditLot.is_expired.is_(False),
            CreditLot.remaining_credits > 0,
        )
    ).all()
    buckets = {k: 0 for k in BUCKET_COLUMN_MAP}
    for lot in active_lots:
        buckets[lot.bucket_type] = buckets.get(lot.bucket_type, 0) + int(lot.remaining_credits)

    wallet.free_credits = buckets["free"]
    wallet.paid_credits = buckets["paid"]
    wallet.monthly_sub_credits = buckets["monthly_sub"]
    wallet.yearly_sub_credits = buckets["yearly_sub"]
    wallet.bonus_credits = buckets["bonus"]
    wallet.promo_credits = buckets["promo"]
    wallet.total_credits = sum(buckets.values())
    wallet.version = int(wallet.version or 0) + 1
    wallet.updated_at = utcnow()


def expire_stale_credit_lots(db: Session, wallet: CreditWallet) -> int:
    """Expires any credit lots past `expires_at` while holding the wallet lock."""
    now = utcnow()
    stale_lots = db.scalars(
        select(CreditLot)
        .where(
            CreditLot.user_id == wallet.user_id,
            CreditLot.is_expired.is_(False),
            CreditLot.remaining_credits > 0,
            CreditLot.expires_at.is_not(None),
            CreditLot.expires_at <= now,
        )
        .with_for_update()
    ).all()
    if not stale_lots:
        return 0

    expired_total = 0
    breakdown: Dict[str, int] = {}
    for lot in stale_lots:
        amt = int(lot.remaining_credits)
        expired_total += amt
        breakdown[lot.bucket_type] = breakdown.get(lot.bucket_type, 0) - amt
        lot.remaining_credits = 0
        lot.is_expired = True

    _sync_wallet_totals_from_lots(db, wallet)
    db.add(
        CreditTransaction(
            user_id=wallet.user_id,
            idempotency_key=f"expire:{wallet.user_id}:{int(now.timestamp() * 1000000)}:{uuid.uuid4().hex[:8]}",
            tx_type="expiration",
            delta=-expired_total,
            balance_after=wallet.total_credits,
            bucket_breakdown=breakdown,
            description=f"Expired {expired_total} time-limited credits.",
        )
    )
    db.flush()
    return expired_total


def allocate_credits_atomic(
    db: Session,
    *,
    user_id: uuid.UUID,
    amount: int,
    bucket_type: str,
    tx_type: str,
    idempotency_key: str,
    description: str,
    expires_in_days: Optional[int] = None,
    expires_at: Optional[datetime] = None,
    unit_value_lkr: Decimal = Decimal("0"),
    source_ref: Optional[str] = None,
    payment_id: Optional[uuid.UUID] = None,
    created_by_admin_id: Optional[uuid.UUID] = None,
) -> Tuple[CreditWallet, CreditTransaction, bool]:
    """
    Atomically allocates credits to a specific bucket.
    Returns (wallet, transaction, newly_created_bool).
    """
    if amount <= 0:
        raise ValueError("Credit allocation amount must be positive.")
    if bucket_type not in BUCKET_COLUMN_MAP:
        raise ValueError(f"Unsupported credit bucket: {bucket_type}")

    wallet = get_or_lock_wallet(db, user_id)
    existing_tx = db.scalar(
        select(CreditTransaction).where(CreditTransaction.idempotency_key == idempotency_key)
    )
    if existing_tx is not None:
        return wallet, existing_tx, False

    expire_stale_credit_lots(db, wallet)

    lot_expiry = expires_at
    if lot_expiry is None and expires_in_days:
        lot_expiry = utcnow() + timedelta(days=expires_in_days)

    lot = CreditLot(
        user_id=user_id,
        bucket_type=bucket_type,
        initial_credits=amount,
        remaining_credits=amount,
        unit_value_lkr=unit_value_lkr,
        source_ref=source_ref,
        expires_at=lot_expiry,
        is_expired=False,
    )
    db.add(lot)
    db.flush()

    _sync_wallet_totals_from_lots(db, wallet)
    tx = CreditTransaction(
        user_id=user_id,
        idempotency_key=idempotency_key,
        tx_type=tx_type,
        delta=amount,
        balance_after=wallet.total_credits,
        bucket_breakdown={bucket_type: amount},
        payment_id=payment_id,
        description=description,
        created_by_admin_id=created_by_admin_id,
    )
    db.add(tx)
    db.flush()
    return wallet, tx, True


def deduct_credits_atomic(
    db: Session,
    *,
    user_id: uuid.UUID,
    amount: int,
    idempotency_key: str,
    description: str,
    tx_type: str = "ai_usage_deduct",
    feature_code: Optional[str] = None,
    ai_request_id: Optional[uuid.UUID] = None,
    payment_id: Optional[uuid.UUID] = None,
    created_by_admin_id: Optional[uuid.UUID] = None,
) -> Tuple[CreditWallet, CreditTransaction, bool]:
    """
    Atomically deducts credits using PostgreSQL row-level locking (`SELECT ... FOR UPDATE`).
    Consumes expiring/promotional/free credits before permanent paid credits.
    Prevents duplicate deductions and negative balances under concurrency.
    """
    if amount < 0:
        raise ValueError("Deduction amount cannot be negative.")

    wallet = get_or_lock_wallet(db, user_id)
    existing_tx = db.scalar(
        select(CreditTransaction).where(CreditTransaction.idempotency_key == idempotency_key)
    )
    if existing_tx is not None:
        return wallet, existing_tx, False

    expire_stale_credit_lots(db, wallet)

    if amount == 0:
        tx = CreditTransaction(
            user_id=user_id,
            idempotency_key=idempotency_key,
            tx_type=tx_type,
            delta=0,
            balance_after=wallet.total_credits,
            bucket_breakdown={},
            feature_code=feature_code,
            ai_request_id=ai_request_id,
            payment_id=payment_id,
            description=description,
            created_by_admin_id=created_by_admin_id,
        )
        db.add(tx)
        db.flush()
        return wallet, tx, True

    if wallet.total_credits < amount:
        raise InsufficientCreditsError(required=amount, available=wallet.total_credits)

    priority_order = case(
        (CreditLot.bucket_type == "promo", 1),
        (CreditLot.bucket_type == "free", 2),
        (CreditLot.bucket_type == "monthly_sub", 3),
        (CreditLot.bucket_type == "yearly_sub", 4),
        (CreditLot.bucket_type == "bonus", 5),
        (CreditLot.bucket_type == "paid", 6),
        else_=7,
    )

    lots = db.scalars(
        select(CreditLot)
        .where(
            CreditLot.user_id == user_id,
            CreditLot.is_expired.is_(False),
            CreditLot.remaining_credits > 0,
        )
        .order_by(priority_order, CreditLot.expires_at.asc().nulls_last(), CreditLot.created_at.asc())
        .with_for_update()
    ).all()

    remaining_to_deduct = amount
    breakdown: Dict[str, int] = {}
    for lot in lots:
        if remaining_to_deduct <= 0:
            break
        take = min(int(lot.remaining_credits), remaining_to_deduct)
        lot.remaining_credits -= take
        remaining_to_deduct -= take
        breakdown[lot.bucket_type] = breakdown.get(lot.bucket_type, 0) - take

    if remaining_to_deduct > 0:
        raise InsufficientCreditsError(required=amount, available=amount - remaining_to_deduct)

    _sync_wallet_totals_from_lots(db, wallet)
    tx = CreditTransaction(
        user_id=user_id,
        idempotency_key=idempotency_key,
        tx_type=tx_type,
        delta=-amount,
        balance_after=wallet.total_credits,
        bucket_breakdown=breakdown,
        feature_code=feature_code,
        ai_request_id=ai_request_id,
        payment_id=payment_id,
        description=description,
        created_by_admin_id=created_by_admin_id,
    )
    db.add(tx)
    db.flush()
    return wallet, tx, True
