from __future__ import annotations

import csv
import io
import uuid
from datetime import date, datetime, timedelta, timezone
from decimal import Decimal
from typing import Any, Dict, List, Optional
from xml.sax.saxutils import escape as xml_escape

from reportlab.lib import colors
from reportlab.lib.pagesizes import A4, landscape
from reportlab.lib.styles import getSampleStyleSheet
from reportlab.platypus import Paragraph, SimpleDocTemplate, Spacer, Table, TableStyle
from sqlalchemy import desc, func, or_, select
from sqlalchemy.orm import Session

from app.db.models import (
    AIUsageLog,
    LedgerAccount,
    LedgerJournalEntry,
    LedgerPosting,
    OperatingExpense,
    PaymentTransaction,
    SubscriptionPlan,
    User,
    utcnow,
)
from app.services.ledger import money, post_journal_entry
from app.services.payments import convert_lkr_to_currency

EXPENSE_CATEGORY_TO_ACCOUNT = {
    "paid_ai_api": "5010",
    "ai_model_provider": "5015",
    "payment_gateway_fee": "5020",
    "gpu_server": "5030",
    "cloud_hosting": "6010",
    "database_hosting": "6020",
    "storage": "6030",
    "marketing": "6040",
    "refund": "4900",
    "other_operating": "6090",
}


def record_operating_expense_atomic(
    db: Session,
    *,
    category: str,
    vendor_name: str,
    description: str,
    amount: Decimal,
    currency: str,
    payment_status: str,
    incurred_date: date,
    invoice_reference: Optional[str],
    admin_user_id: uuid.UUID,
    idempotency_key: str,
) -> OperatingExpense:
    if category not in EXPENSE_CATEGORY_TO_ACCOUNT:
        raise ValueError(f"Unsupported expense category: {category}")
    if payment_status not in ("paid", "pending_invoice", "overdue"):
        raise ValueError(f"Unsupported payment_status: {payment_status}")

    _, fx_to_lkr, curr = convert_lkr_to_currency(db, Decimal("100.00"), currency)
    amt = money(amount)
    amt_lkr = amt if curr.code == "LKR" else money(amt * fx_to_lkr)

    exp_acct = EXPENSE_CATEGORY_TO_ACCOUNT[category]
    credit_acct = "1020" if payment_status == "paid" else "2100"

    je = post_journal_entry(
        db,
        idempotency_key=f"je:opex:{idempotency_key}",
        entry_type="operating_expense",
        reference_type="operating_expense",
        reference_id=idempotency_key,
        description=f"Operating Expense ({category}) — {vendor_name}: {description}",
        lines=[
            {"account_code": exp_acct, "debit_lkr": amt_lkr, "memo": description},
            {
                "account_code": credit_acct,
                "credit_lkr": amt_lkr,
                "memo": "Paid from bank" if payment_status == "paid" else f"Vendor invoice {invoice_reference or ''}",
            },
        ],
        is_actual_reconciled=(payment_status == "paid"),
        actor_user_id=admin_user_id,
    )

    exp = OperatingExpense(
        category=category,
        vendor_name=vendor_name,
        description=description,
        amount=amt,
        currency=curr.code,
        amount_lkr=amt_lkr,
        payment_status=payment_status,
        invoice_reference=invoice_reference,
        incurred_date=incurred_date,
        journal_entry_id=je.id,
        recorded_by_admin_id=admin_user_id,
    )
    db.add(exp)
    db.commit()
    db.refresh(exp)
    return exp


def record_other_income_atomic(
    db: Session,
    *,
    source_name: str,
    description: str,
    amount_lkr: Decimal,
    admin_user_id: uuid.UUID,
    idempotency_key: str,
) -> LedgerJournalEntry:
    amt = money(amount_lkr)
    je = post_journal_entry(
        db,
        idempotency_key=f"je:other_inc:{idempotency_key}",
        entry_type="other_business_income",
        reference_type="manual_income",
        reference_id=idempotency_key,
        description=f"Other Business Income ({source_name}): {description}",
        lines=[
            {"account_code": "1020", "debit_lkr": amt, "memo": source_name},
            {"account_code": "4090", "credit_lkr": amt, "memo": description},
        ],
        is_actual_reconciled=True,
        actor_user_id=admin_user_id,
    )
    db.commit()
    return je


def _account_net_balances(
    db: Session,
    *,
    since: Optional[datetime] = None,
) -> Dict[str, Decimal]:
    stmt = (
        select(
            LedgerPosting.account_code,
            func.coalesce(func.sum(LedgerPosting.debit_lkr), 0),
            func.coalesce(func.sum(LedgerPosting.credit_lkr), 0),
        )
        .join(LedgerJournalEntry, LedgerJournalEntry.id == LedgerPosting.journal_entry_id)
        .group_by(LedgerPosting.account_code)
    )
    if since is not None:
        stmt = stmt.where(LedgerJournalEntry.posted_at >= since)

    accts = {a.code: a for a in db.scalars(select(LedgerAccount)).all()}
    balances: Dict[str, Decimal] = {code: Decimal("0.00") for code in accts}
    for code, deb_sum, cred_sum in db.execute(stmt).all():
        acct = accts.get(code)
        if not acct:
            continue
        if acct.normal_balance == "credit":
            balances[code] = money(Decimal(str(cred_sum)) - Decimal(str(deb_sum)))
        else:
            balances[code] = money(Decimal(str(deb_sum)) - Decimal(str(cred_sum)))
    return balances


def compute_financial_dashboard(db: Session) -> Dict[str, Any]:
    now = utcnow()
    start_today = datetime(now.year, now.month, now.day, tzinfo=timezone.utc)
    start_month = datetime(now.year, now.month, 1, tzinfo=timezone.utc)
    start_year = datetime(now.year, 1, 1, tzinfo=timezone.utc)

    all_bal = _account_net_balances(db)
    today_bal = _account_net_balances(db, since=start_today)
    month_bal = _account_net_balances(db, since=start_month)
    year_bal = _account_net_balances(db, since=start_year)

    rev_codes = ["4010", "4020", "4030", "4040", "4041", "4042", "4043", "4090"]
    cogs_codes = ["5010", "5015", "5020", "5030"]
    opex_codes = ["6010", "6020", "6030", "6040", "6090"]
    all_exp_codes = cogs_codes + opex_codes

    def _sum_codes(b: Dict[str, Decimal], codes: List[str]) -> Decimal:
        return money(sum((b.get(c, Decimal("0.00")) for c in codes), Decimal("0.00")))

    gross_revenue = _sum_codes(all_bal, rev_codes)
    refund_totals = all_bal.get("4900", Decimal("0.00"))
    net_revenue = money(gross_revenue - refund_totals)
    direct_cogs = _sum_codes(all_bal, cogs_codes)
    operating_exp = _sum_codes(all_bal, opex_codes)
    total_expenses = money(direct_cogs + operating_exp)
    gross_profit = money(net_revenue - direct_cogs)
    net_profit = money(net_revenue - total_expenses)
    profit_margin_pct = round(float((net_profit / net_revenue) * 100), 2) if net_revenue > 0 else 0.0

    # Estimated vs Actual Reconciled Breakdown
    reconciled_rev_lkr = money(
        db.scalar(
            select(func.coalesce(func.sum(PaymentTransaction.amount_lkr - PaymentTransaction.refunded_amount_lkr), 0)).where(
                PaymentTransaction.status.in_(["succeeded", "partially_refunded"]),
                PaymentTransaction.is_reconciled.is_(True),
            )
        )
        or 0
    )
    unreconciled_rev_lkr = money(max(Decimal("0.00"), net_revenue - reconciled_rev_lkr))

    est_ai_cost_lkr = Decimal(
        str(
            db.scalar(
                select(func.coalesce(func.sum(AIUsageLog.estimated_provider_cost_lkr), 0)).where(
                    AIUsageLog.status == "succeeded"
                )
            )
            or 0
        )
    )
    actual_ai_cost_lkr = Decimal(
        str(
            db.scalar(
                select(func.coalesce(func.sum(AIUsageLog.actual_provider_cost_lkr), 0)).where(
                    AIUsageLog.status == "succeeded",
                    AIUsageLog.actual_provider_cost_lkr.is_not(None),
                )
            )
            or 0
        )
    )

    # Payment statuses & outstanding vendor invoices
    pending_payments_lkr = money(
        db.scalar(
            select(func.coalesce(func.sum(PaymentTransaction.amount_lkr), 0)).where(
                PaymentTransaction.status == "pending"
            )
        )
        or 0
    )
    failed_payments_count = int(
        db.scalar(
            select(func.count(PaymentTransaction.id)).where(PaymentTransaction.status == "failed")
        )
        or 0
    )
    outstanding_invoices_lkr = money(
        db.scalar(
            select(func.coalesce(func.sum(OperatingExpense.amount_lkr), 0)).where(
                OperatingExpense.payment_status.in_(["pending_invoice", "overdue"])
            )
        )
        or 0
    )

    total_users = max(
        1,
        int(db.scalar(select(func.count(User.id)).where(User.deleted_at.is_(None))) or 1),
    )

    # Income Breakdown (Section 7A)
    income_breakdown = {
        "monthly_subscription_lkr": float(all_bal.get("4010", 0)),
        "yearly_subscription_lkr": float(all_bal.get("4020", 0)),
        "credit_package_lkr": float(all_bal.get("4030", 0)),
        "premium_ai_service_lkr": float(all_bal.get("4040", 0)),
        "image_generation_lkr": float(all_bal.get("4041", 0)),
        "video_generation_lkr": float(all_bal.get("4042", 0)),
        "voice_ai_lkr": float(all_bal.get("4043", 0)),
        "other_business_income_lkr": float(all_bal.get("4090", 0)),
    }

    # Expense Breakdown (Section 7B)
    expense_breakdown = {
        "paid_ai_api_lkr": float(all_bal.get("5010", 0)),
        "ai_model_provider_lkr": float(all_bal.get("5015", 0)),
        "payment_gateway_fees_lkr": float(all_bal.get("5020", 0)),
        "gpu_server_lkr": float(all_bal.get("5030", 0)),
        "cloud_hosting_lkr": float(all_bal.get("6010", 0)),
        "database_hosting_lkr": float(all_bal.get("6020", 0)),
        "storage_lkr": float(all_bal.get("6030", 0)),
        "marketing_lkr": float(all_bal.get("6040", 0)),
        "refunds_contra_lkr": float(refund_totals),
        "other_operating_lkr": float(all_bal.get("6090", 0)),
    }

    # AI Service Profitability (Section 7C & 7D)
    feat_rows = db.execute(
        select(
            AIUsageLog.feature_code,
            func.count(AIUsageLog.id),
            func.coalesce(func.sum(AIUsageLog.credits_charged), 0),
            func.coalesce(func.sum(AIUsageLog.estimated_revenue_lkr), 0),
            func.coalesce(func.sum(AIUsageLog.estimated_provider_cost_lkr), 0),
        )
        .where(AIUsageLog.status == "succeeded")
        .group_by(AIUsageLog.feature_code)
    ).all()
    profit_per_service = []
    for fcode, cnt, creds, rev, cost in feat_rows:
        r_f = float(rev)
        c_f = float(cost)
        profit_per_service.append(
            {
                "feature_code": fcode,
                "requests": int(cnt),
                "credits_charged": int(creds),
                "estimated_revenue_lkr": round(r_f, 2),
                "estimated_cost_lkr": round(c_f, 4),
                "estimated_profit_lkr": round(r_f - c_f, 2),
            }
        )

    model_rows = db.execute(
        select(
            AIUsageLog.executed_model_key,
            AIUsageLog.provider_slug,
            func.count(AIUsageLog.id),
            func.coalesce(func.sum(AIUsageLog.usage_quantity), 0),
            func.coalesce(func.sum(AIUsageLog.estimated_revenue_lkr), 0),
            func.coalesce(func.sum(AIUsageLog.estimated_provider_cost_lkr), 0),
        )
        .where(AIUsageLog.status == "succeeded")
        .group_by(AIUsageLog.executed_model_key, AIUsageLog.provider_slug)
    ).all()
    profit_per_model = [
        {
            "model_key": mkey,
            "provider": pslug,
            "requests": int(cnt),
            "usage_units": int(units),
            "estimated_revenue_lkr": round(float(rev), 2),
            "estimated_cost_lkr": round(float(cost), 4),
            "estimated_profit_lkr": round(float(rev) - float(cost), 2),
        }
        for mkey, pslug, cnt, units, rev, cost in model_rows
    ]

    provider_cost_comparison = {}
    for item in profit_per_model:
        p = item["provider"]
        provider_cost_comparison[p] = round(provider_cost_comparison.get(p, 0.0) + item["estimated_cost_lkr"], 4)

    # Subscription Revenue Breakdown
    sub_rev_rows = db.execute(
        select(
            SubscriptionPlan.name,
            SubscriptionPlan.billing_interval,
            func.count(PaymentTransaction.id),
            func.coalesce(func.sum(PaymentTransaction.amount_lkr - PaymentTransaction.refunded_amount_lkr), 0),
            func.coalesce(func.sum(PaymentTransaction.gateway_fee_lkr), 0),
        )
        .join(PaymentTransaction, PaymentTransaction.target_id == SubscriptionPlan.id)
        .where(
            PaymentTransaction.purpose.in_(["subscription_new", "subscription_renewal", "subscription_upgrade"]),
            PaymentTransaction.status.in_(["succeeded", "partially_refunded"]),
        )
        .group_by(SubscriptionPlan.name, SubscriptionPlan.billing_interval)
    ).all()
    subscription_breakdown = [
        {
            "plan_name": pname,
            "billing_interval": b_int,
            "payments_count": int(cnt),
            "net_revenue_lkr": round(float(rev), 2),
            "gateway_fees_lkr": round(float(fees), 2),
            "profit_lkr": round(float(rev) - float(fees), 2),
        }
        for pname, b_int, cnt, rev, fees in sub_rev_rows
    ]

    # Daily Income & Expense Time Series (Last 14 Days)
    daily_series = []
    for d_offset in range(13, -1, -1):
        day_start = start_today - timedelta(days=d_offset)
        day_end = day_start + timedelta(days=1)
        d_inc = db.scalar(
            select(func.coalesce(func.sum(LedgerPosting.credit_lkr - LedgerPosting.debit_lkr), 0))
            .join(LedgerJournalEntry, LedgerJournalEntry.id == LedgerPosting.journal_entry_id)
            .where(
                LedgerPosting.account_code.in_(rev_codes),
                LedgerJournalEntry.posted_at >= day_start,
                LedgerJournalEntry.posted_at < day_end,
            )
        ) or 0
        d_exp = db.scalar(
            select(func.coalesce(func.sum(LedgerPosting.debit_lkr - LedgerPosting.credit_lkr), 0))
            .join(LedgerJournalEntry, LedgerJournalEntry.id == LedgerPosting.journal_entry_id)
            .where(
                LedgerPosting.account_code.in_(all_exp_codes + ["4900"]),
                LedgerJournalEntry.posted_at >= day_start,
                LedgerJournalEntry.posted_at < day_end,
            )
        ) or 0
        daily_series.append(
            {
                "date": day_start.strftime("%Y-%m-%d"),
                "income_lkr": round(float(d_inc), 2),
                "expenses_lkr": round(float(d_exp), 2),
                "profit_lkr": round(float(d_inc) - float(d_exp), 2),
            }
        )

    # Monthly Profit Series (Current Year 12 Months)
    monthly_series = []
    for m_num in range(1, 13):
        m_start = datetime(now.year, m_num, 1, tzinfo=timezone.utc)
        m_end = datetime(now.year + 1, 1, 1, tzinfo=timezone.utc) if m_num == 12 else datetime(now.year, m_num + 1, 1, tzinfo=timezone.utc)
        m_inc = db.scalar(
            select(func.coalesce(func.sum(LedgerPosting.credit_lkr - LedgerPosting.debit_lkr), 0))
            .join(LedgerJournalEntry, LedgerJournalEntry.id == LedgerPosting.journal_entry_id)
            .where(
                LedgerPosting.account_code.in_(rev_codes),
                LedgerJournalEntry.posted_at >= m_start,
                LedgerJournalEntry.posted_at < m_end,
            )
        ) or 0
        m_exp = db.scalar(
            select(func.coalesce(func.sum(LedgerPosting.debit_lkr - LedgerPosting.credit_lkr), 0))
            .join(LedgerJournalEntry, LedgerJournalEntry.id == LedgerPosting.journal_entry_id)
            .where(
                LedgerPosting.account_code.in_(all_exp_codes + ["4900"]),
                LedgerJournalEntry.posted_at >= m_start,
                LedgerJournalEntry.posted_at < m_end,
            )
        ) or 0
        monthly_series.append(
            {
                "month": m_start.strftime("%b %Y"),
                "revenue_lkr": round(float(m_inc), 2),
                "expenses_lkr": round(float(m_exp), 2),
                "profit_lkr": round(float(m_inc) - float(m_exp), 2),
            }
        )

    yearly_series = [
        {
            "year": str(now.year),
            "revenue_lkr": float( money(_sum_codes(year_bal, rev_codes) - year_bal.get("4900", Decimal("0.00"))) ),
            "expenses_lkr": float(_sum_codes(year_bal, all_exp_codes)),
            "profit_lkr": float(
                money(_sum_codes(year_bal, rev_codes) - year_bal.get("4900", Decimal("0.00")) - _sum_codes(year_bal, all_exp_codes))
            ),
        }
    ]

    return {
        "currency": "LKR",
        "generated_at": now.isoformat(),
        "overview": {
            "today_income_lkr": float(money(_sum_codes(today_bal, rev_codes) - today_bal.get("4900", Decimal("0.00")))),
            "today_expenses_lkr": float(_sum_codes(today_bal, all_exp_codes)),
            "monthly_revenue_lkr": float(money(_sum_codes(month_bal, rev_codes) - month_bal.get("4900", Decimal("0.00")))),
            "monthly_expenses_lkr": float(_sum_codes(month_bal, all_exp_codes)),
            "yearly_revenue_lkr": yearly_series[0]["revenue_lkr"],
            "yearly_expenses_lkr": yearly_series[0]["expenses_lkr"],
            "gross_revenue_lkr": float(gross_revenue),
            "refund_totals_lkr": float(refund_totals),
            "total_revenue_lkr": float(net_revenue),
            "total_expenses_lkr": float(total_expenses),
            "gross_profit_lkr": float(gross_profit),
            "net_profit_lkr": float(net_profit),
            "profit_margin_percent": profit_margin_pct,
            "pending_payments_lkr": float(pending_payments_lkr),
            "failed_payments_count": failed_payments_count,
            "outstanding_provider_invoices_lkr": float(outstanding_invoices_lkr),
            "ai_service_costs_estimated_lkr": round(float(est_ai_cost_lkr), 4),
            "revenue_per_user_lkr": round(float(net_revenue) / total_users, 2),
            "cost_per_user_lkr": round(float(total_expenses) / total_users, 2),
        },
        "reconciliation_split": {
            "actual_reconciled_revenue_lkr": float(reconciled_rev_lkr),
            "estimated_unreconciled_revenue_lkr": float(unreconciled_rev_lkr),
            "actual_reconciled_ai_cost_lkr": round(float(actual_ai_cost_lkr), 4),
            "estimated_ai_cost_lkr": round(float(est_ai_cost_lkr), 4),
            "note": "Reconciled figures reflect bank-settled gateway statements and verified vendor invoices; estimated figures reflect real-time ledger & AI Gateway metering prior to statement settlement.",
        },
        "income_breakdown": income_breakdown,
        "expense_breakdown": expense_breakdown,
        "profit_per_service": profit_per_service,
        "profit_per_model": profit_per_model,
        "subscription_breakdown": subscription_breakdown,
        "charts": {
            "daily_revenue_vs_expenses": daily_series,
            "monthly_profit": monthly_series,
            "yearly_profit": yearly_series,
            "ai_provider_cost_comparison": [
                {"provider": k, "cost_lkr": v} for k, v in provider_cost_comparison.items()
            ],
            "subscription_revenue_breakdown": subscription_breakdown,
            "ai_feature_profitability": profit_per_service,
            "expense_category_breakdown": [
                {"category": k, "amount_lkr": v} for k, v in expense_breakdown.items()
            ],
        },
    }


def query_transactions(
    db: Session,
    *,
    search: Optional[str] = None,
    status: Optional[str] = None,
    tx_type: Optional[str] = None,
    sort_by: str = "created_at",
    sort_dir: str = "desc",
    page: int = 1,
    page_size: int = 25,
) -> Dict[str, Any]:
    stmt = select(PaymentTransaction)
    if status:
        stmt = stmt.where(PaymentTransaction.status == status)
    if tx_type:
        stmt = stmt.where(PaymentTransaction.purpose == tx_type)
    if search:
        q = f"%{search.strip()}%"
        stmt = stmt.where(
            or_(
                PaymentTransaction.provider_reference.ilike(q),
                PaymentTransaction.purpose.ilike(q),
                PaymentTransaction.currency.ilike(q),
                PaymentTransaction.card_brand.ilike(q),
            )
        )

    total = int(db.scalar(select(func.count()).select_from(stmt.subquery())) or 0)

    sort_col = {
        "amount": PaymentTransaction.amount_lkr,
        "status": PaymentTransaction.status,
        "created_at": PaymentTransaction.created_at,
    }.get(sort_by, PaymentTransaction.created_at)
    stmt = stmt.order_by(desc(sort_col) if sort_dir.lower() == "desc" else sort_col.asc())
    stmt = stmt.offset(max(0, (page - 1) * page_size)).limit(min(200, max(1, page_size)))

    rows = db.scalars(stmt).all()
    items = [
        {
            "transaction_id": str(r.id),
            "user_id": str(r.user_id),
            "transaction_type": r.purpose,
            "provider": r.provider,
            "amount": float(r.amount),
            "currency": r.currency,
            "amount_lkr": float(r.amount_lkr),
            "gateway_fee_lkr": float(r.gateway_fee_lkr),
            "refunded_amount_lkr": float(r.refunded_amount_lkr),
            "payment_reference": r.provider_reference or "",
            "card_brand": r.card_brand,
            "card_last4": r.card_last4,
            "card_exp_month": r.card_exp_month,
            "card_exp_year": r.card_exp_year,
            "status": r.status,
            "is_reconciled": r.is_reconciled,
            "created_at": r.created_at.isoformat(),
        }
        for r in rows
    ]
    return {"total": total, "page": page, "page_size": page_size, "items": items}


def export_transactions_csv(db: Session) -> str:
    data = query_transactions(db, page=1, page_size=200)["items"]
    buf = io.StringIO()
    writer = csv.writer(buf)
    writer.writerow(
        [
            "Transaction ID",
            "User ID",
            "Type",
            "Provider",
            "Amount",
            "Currency",
            "Amount (LKR)",
            "Gateway Fee (LKR)",
            "Refunded (LKR)",
            "Payment Reference",
            "Masked Card",
            "Status",
            "Reconciled",
            "Timestamp",
        ]
    )
    for item in data:
        masked = f"{item['card_brand']} •••• {item['card_last4']}" if item["card_last4"] else "N/A"
        writer.writerow(
            [
                item["transaction_id"],
                item["user_id"],
                item["transaction_type"],
                item["provider"],
                item["amount"],
                item["currency"],
                item["amount_lkr"],
                item["gateway_fee_lkr"],
                item["refunded_amount_lkr"],
                item["payment_reference"],
                masked,
                item["status"],
                "Yes" if item["is_reconciled"] else "No",
                item["created_at"],
            ]
        )
    return buf.getvalue()


def export_financial_report_pdf(db: Session) -> bytes:
    fin = compute_financial_dashboard(db)
    txs = query_transactions(db, page=1, page_size=50)["items"]
    ov = fin["overview"]

    buf = io.BytesIO()
    doc = SimpleDocTemplate(buf, pagesize=landscape(A4), leftMargin=36, rightMargin=36, topMargin=36, bottomMargin=36)
    styles = getSampleStyleSheet()
    story: List[Any] = [
        Paragraph("NOVA AI — Executive Financial & Profit/Loss Report", styles["Heading1"]),
        Paragraph(f"Generated UTC: {fin['generated_at']}  |  Reporting Currency: LKR", styles["Normal"]),
        Spacer(1, 14),
    ]

    summary_rows = [
        ["Metric", "Amount (LKR)", "Metric", "Value"],
        ["Gross Revenue", f"Rs. {ov['gross_revenue_lkr']:,.2f}", "Reconciled Actual Revenue", f"Rs. {fin['reconciliation_split']['actual_reconciled_revenue_lkr']:,.2f}"],
        ["Customer Refunds", f"Rs. {ov['refund_totals_lkr']:,.2f}", "Unreconciled Est. Revenue", f"Rs. {fin['reconciliation_split']['estimated_unreconciled_revenue_lkr']:,.2f}"],
        ["Net Total Revenue", f"Rs. {ov['total_revenue_lkr']:,.2f}", "Profit Margin", f"{ov['profit_margin_percent']}%"],
        ["Total Expenses", f"Rs. {ov['total_expenses_lkr']:,.2f}", "Revenue Per User (ARPU)", f"Rs. {ov['revenue_per_user_lkr']:,.2f}"],
        ["Net Profit / (Loss)", f"Rs. {ov['net_profit_lkr']:,.2f}", "AI Est. Provider Cost", f"Rs. {ov['ai_service_costs_estimated_lkr']:,.4f}"],
    ]
    t1 = Table(summary_rows, colWidths=[175, 160, 195, 160])
    t1.setStyle(
        TableStyle(
            [
                ("BACKGROUND", (0, 0), (-1, 0), colors.HexColor("#1E1B4B")),
                ("TEXTCOLOR", (0, 0), (-1, 0), colors.white),
                ("GRID", (0, 0), (-1, -1), 0.5, colors.HexColor("#CBD5E1")),
                ("PADDING", (0, 0), (-1, -1), 6),
            ]
        )
    )
    story.extend([t1, Spacer(1, 18), Paragraph("Recent Financial Transactions", styles["Heading2"]), Spacer(1, 6)])

    tx_rows = [["Tx ID", "Type", "Provider", "Amount", "LKR", "Status", "Reconciled", "Date"]]
    for item in txs[:25]:
        tx_rows.append(
            [
                item["transaction_id"][:8],
                xml_escape(item["transaction_type"]),
                item["provider"],
                f"{item['currency']} {item['amount']:,.2f}",
                f"Rs. {item['amount_lkr']:,.2f}",
                item["status"],
                "Yes" if item["is_reconciled"] else "Pending",
                item["created_at"][:19],
            ]
        )
    t2 = Table(tx_rows, colWidths=[70, 120, 70, 95, 95, 80, 70, 120])
    t2.setStyle(
        TableStyle(
            [
                ("BACKGROUND", (0, 0), (-1, 0), colors.HexColor("#334155")),
                ("TEXTCOLOR", (0, 0), (-1, 0), colors.white),
                ("FONTSIZE", (0, 0), (-1, -1), 8.5),
                ("GRID", (0, 0), (-1, -1), 0.4, colors.HexColor("#E2E8F0")),
                ("PADDING", (0, 0), (-1, -1), 4),
            ]
        )
    )
    story.append(t2)
    doc.build(story)
    return buf.getvalue()
