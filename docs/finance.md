# NOVA AI Centralized Financial Dashboard

## Overview
Single dashboard controlling all income, expenses, AI service costs, payments, refunds, subscriptions, and profits.

## Files
- `backend/app/services/finance.py` — dashboard KPIs, 8 chart series, transactions (search/filter/sort/paginate), CSV & ReportLab PDF exports, provider reconciliation.
- `backend/app/api/admin_routes.py` — `/api/admin/finance/*` endpoints (`dashboard`, `transactions`, `export/csv`, `export/pdf`, `ledger`, `expenses`, `other-income`, `ai-usage`).
- `backend/app/services/ledger.py` — immutable double-entry ledger.

## Income (tracked)
- Monthly & yearly subscription income
- Credit package purchases
- Premium AI service payments (image, video, voice, etc.)
- Other business income

## Expenses (tracked)
- Paid AI API / model provider costs
- GPU server, cloud hosting, database, storage
- Payment gateway fees
- Refunds
- Marketing & other operating expenses
- **Admins can manually record operating expenses.**

## AI Service Cost Tracker
Per AI request records: user, provider, model, feature, quantity, provider cost, credits charged, estimated revenue, actual provider cost, timestamp, status.

## Profit & Loss
- Total revenue, total expenses, gross profit, net profit, profit margin
- Profit per AI service / model / subscription
- Revenue per user, cost per user
- **Clearly distinguishes estimated vs actual reconciled figures.**

## Dashboard Overview
Today's income/expenses, monthly & yearly revenue/expenses, total revenue/expenses, net profit, pending payments, failed payments, refund totals, outstanding provider invoices, AI service costs.

## 8 Financial Charts
1. Revenue vs expenses
2. Daily income
3. Monthly profit
4. Yearly profit
5. AI provider cost comparison
6. Subscription revenue breakdown
7. AI feature profitability
8. Expense category breakdown

## Transactions
Searchable, filterable, sortable, paginated table with CSV export and PDF report.

## Atomic Accounting
Immutable double-entry ledger in PostgreSQL with constraints and idempotency keys across payments, credits, subscriptions, refunds, adjustments, cancellations. Enforced by DB CHECK constraints and immutability triggers.
