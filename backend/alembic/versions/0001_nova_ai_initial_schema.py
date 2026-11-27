"""NOVA AI initial production PostgreSQL schema, double-entry triggers & constraints.

Revision ID: 0001_nova_ai_initial
Revises:
Create Date: 2026-11-26 00:00:00
"""
from pathlib import Path
from typing import Sequence, Union

from alembic import op

revision: str = "0001_nova_ai_initial"
down_revision: Union[str, None] = None
branch_labels: Union[str, Sequence[str], None] = None
depends_on: Union[str, Sequence[str], None] = None


def upgrade() -> None:
    schema_sql = (Path(__file__).resolve().parents[2] / "schema.sql").read_text(encoding="utf-8")
    conn = op.get_bind()
    raw_dbapi = conn.connection.dbapi_connection
    with raw_dbapi.cursor() as cur:
        cur.execute(schema_sql)


def downgrade() -> None:
    conn = op.get_bind()
    raw_dbapi = conn.connection.dbapi_connection
    with raw_dbapi.cursor() as cur:
        cur.execute(
            """
            DROP TRIGGER IF EXISTS trg_verify_journal_double_entry ON ledger_postings;
            DROP TRIGGER IF EXISTS trg_immutable_ledger_postings ON ledger_postings;
            DROP TRIGGER IF EXISTS trg_immutable_journal_entries ON ledger_journal_entries;
            DROP FUNCTION IF EXISTS fn_verify_journal_double_entry();
            DROP FUNCTION IF EXISTS fn_prevent_ledger_mutation();
            DROP TABLE IF EXISTS system_settings, security_logs, audit_logs, notifications,
                generated_assets, messages, conversations, ai_usage_logs, ai_feature_configs,
                ai_models, ai_providers, reconciliation_records, operating_expenses,
                ledger_postings, ledger_journal_entries, ledger_accounts,
                payment_webhook_events, payment_transactions, user_subscriptions,
                promotions, subscription_plans, credit_transactions, credit_packages,
                credit_lots, credit_wallets, currencies, admin_bootstrap_state, users CASCADE;
            """
        )
