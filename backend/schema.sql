-- ============================================================================
-- NOVA AI — PRODUCTION POSTGRESQL 16 DATABASE SCHEMA
-- Unified Android + Web + AI Gateway + Credit + Subscription + Payment +
-- Immutable Double-Entry Financial Accounting Ledger
-- ============================================================================

-- Note: gen_random_uuid() is built into PostgreSQL 13+ core without contrib extensions.

-- 1. USERS & ADMIN BOOTSTRAP SECURITY
CREATE TABLE IF NOT EXISTS users (
    id UUID PRIMARY KEY DEFAULT gen_random_uuid(),
    email VARCHAR(255) NOT NULL UNIQUE,
    password_hash VARCHAR(255),
    full_name VARCHAR(160) NOT NULL,
    avatar_url TEXT,
    role VARCHAR(32) NOT NULL DEFAULT 'user'
        CHECK (role IN ('user', 'admin', 'super_admin')),
    auth_provider VARCHAR(32) NOT NULL DEFAULT 'local'
        CHECK (auth_provider IN ('local', 'google', 'firebase')),
    external_auth_uid VARCHAR(255) UNIQUE,
    preferred_currency VARCHAR(8) NOT NULL DEFAULT 'LKR',
    preferred_theme VARCHAR(16) NOT NULL DEFAULT 'dark'
        CHECK (preferred_theme IN ('dark', 'light', 'system')),
    preferred_language VARCHAR(16) NOT NULL DEFAULT 'en',
    mfa_enabled BOOLEAN NOT NULL DEFAULT FALSE,
    mfa_totp_secret_enc TEXT,
    mfa_pending_secret_enc TEXT,
    is_suspended BOOLEAN NOT NULL DEFAULT FALSE,
    suspended_reason TEXT,
    deleted_at TIMESTAMPTZ,
    last_login_at TIMESTAMPTZ,
    created_at TIMESTAMPTZ NOT NULL DEFAULT NOW(),
    updated_at TIMESTAMPTZ NOT NULL DEFAULT NOW()
);

CREATE INDEX IF NOT EXISTS idx_users_role ON users(role);

CREATE TABLE IF NOT EXISTS admin_bootstrap_state (
    id INTEGER PRIMARY KEY DEFAULT 1 CHECK (id = 1),
    is_bootstrapped BOOLEAN NOT NULL DEFAULT FALSE,
    bootstrapped_by_user_id UUID REFERENCES users(id),
    bootstrapped_at TIMESTAMPTZ,
    failed_attempts INTEGER NOT NULL DEFAULT 0 CHECK (failed_attempts >= 0),
    locked_until TIMESTAMPTZ,
    updated_at TIMESTAMPTZ NOT NULL DEFAULT NOW()
);

-- 2. CURRENCIES & FX
CREATE TABLE IF NOT EXISTS currencies (
    code VARCHAR(8) PRIMARY KEY,
    name VARCHAR(64) NOT NULL,
    symbol VARCHAR(12) NOT NULL,
    rate_from_lkr NUMERIC(18, 8) NOT NULL CHECK (rate_from_lkr > 0),
    supported_gateways JSONB NOT NULL DEFAULT '["sandbox"]'::jsonb,
    is_default BOOLEAN NOT NULL DEFAULT FALSE,
    is_active BOOLEAN NOT NULL DEFAULT TRUE,
    updated_at TIMESTAMPTZ NOT NULL DEFAULT NOW()
);

-- 3. ATOMIC CREDIT WALLETS, LOTS & TRANSACTIONS
CREATE TABLE IF NOT EXISTS credit_wallets (
    user_id UUID PRIMARY KEY REFERENCES users(id) ON DELETE CASCADE,
    free_credits INTEGER NOT NULL DEFAULT 0 CHECK (free_credits >= 0),
    paid_credits INTEGER NOT NULL DEFAULT 0 CHECK (paid_credits >= 0),
    monthly_sub_credits INTEGER NOT NULL DEFAULT 0 CHECK (monthly_sub_credits >= 0),
    yearly_sub_credits INTEGER NOT NULL DEFAULT 0 CHECK (yearly_sub_credits >= 0),
    bonus_credits INTEGER NOT NULL DEFAULT 0 CHECK (bonus_credits >= 0),
    promo_credits INTEGER NOT NULL DEFAULT 0 CHECK (promo_credits >= 0),
    total_credits INTEGER NOT NULL DEFAULT 0 CHECK (
        total_credits >= 0 AND
        total_credits = (
            free_credits + paid_credits + monthly_sub_credits +
            yearly_sub_credits + bonus_credits + promo_credits
        )
    ),
    version BIGINT NOT NULL DEFAULT 1,
    updated_at TIMESTAMPTZ NOT NULL DEFAULT NOW()
);

CREATE TABLE IF NOT EXISTS credit_lots (
    id UUID PRIMARY KEY DEFAULT gen_random_uuid(),
    user_id UUID NOT NULL REFERENCES users(id) ON DELETE CASCADE,
    bucket_type VARCHAR(32) NOT NULL CHECK (
        bucket_type IN ('free', 'paid', 'monthly_sub', 'yearly_sub', 'bonus', 'promo')
    ),
    initial_credits INTEGER NOT NULL CHECK (initial_credits > 0),
    remaining_credits INTEGER NOT NULL CHECK (
        remaining_credits >= 0 AND remaining_credits <= initial_credits
    ),
    unit_value_lkr NUMERIC(12, 4) NOT NULL DEFAULT 0 CHECK (unit_value_lkr >= 0),
    source_ref VARCHAR(128),
    expires_at TIMESTAMPTZ,
    is_expired BOOLEAN NOT NULL DEFAULT FALSE,
    created_at TIMESTAMPTZ NOT NULL DEFAULT NOW()
);

CREATE INDEX IF NOT EXISTS idx_credit_lots_user_active
    ON credit_lots(user_id, is_expired, expires_at);

CREATE TABLE IF NOT EXISTS credit_packages (
    id UUID PRIMARY KEY DEFAULT gen_random_uuid(),
    code VARCHAR(64) NOT NULL UNIQUE,
    name VARCHAR(120) NOT NULL,
    description TEXT,
    credits INTEGER NOT NULL CHECK (credits > 0),
    bonus_credits INTEGER NOT NULL DEFAULT 0 CHECK (bonus_credits >= 0),
    price_lkr NUMERIC(14, 2) NOT NULL CHECK (price_lkr > 0),
    validity_days INTEGER CHECK (validity_days IS NULL OR validity_days > 0),
    is_active BOOLEAN NOT NULL DEFAULT TRUE,
    sort_order INTEGER NOT NULL DEFAULT 0,
    created_at TIMESTAMPTZ NOT NULL DEFAULT NOW(),
    updated_at TIMESTAMPTZ NOT NULL DEFAULT NOW()
);

CREATE TABLE IF NOT EXISTS credit_transactions (
    id UUID PRIMARY KEY DEFAULT gen_random_uuid(),
    user_id UUID NOT NULL REFERENCES users(id) ON DELETE CASCADE,
    idempotency_key VARCHAR(160) NOT NULL UNIQUE,
    tx_type VARCHAR(40) NOT NULL CHECK (
        tx_type IN (
            'signup_free', 'purchase', 'subscription_grant', 'ai_usage_deduct',
            'bonus_grant', 'promo_grant', 'expiration', 'refund_clawback',
            'usage_refund', 'admin_adjustment'
        )
    ),
    delta INTEGER NOT NULL,
    balance_after INTEGER NOT NULL CHECK (balance_after >= 0),
    bucket_breakdown JSONB NOT NULL DEFAULT '{}'::jsonb,
    feature_code VARCHAR(64),
    ai_request_id UUID,
    payment_id UUID,
    description TEXT NOT NULL,
    created_by_admin_id UUID REFERENCES users(id),
    created_at TIMESTAMPTZ NOT NULL DEFAULT NOW()
);

CREATE INDEX IF NOT EXISTS idx_credit_tx_user_created
    ON credit_transactions(user_id, created_at DESC);

-- 4. SUBSCRIPTION PLANS, PROMOTIONS & USER SUBSCRIPTIONS
CREATE TABLE IF NOT EXISTS subscription_plans (
    id UUID PRIMARY KEY DEFAULT gen_random_uuid(),
    code VARCHAR(64) NOT NULL UNIQUE,
    name VARCHAR(120) NOT NULL,
    tier VARCHAR(32) NOT NULL CHECK (tier IN ('basic', 'standard', 'premium', 'ultimate')),
    billing_interval VARCHAR(16) NOT NULL CHECK (billing_interval IN ('monthly', 'yearly')),
    duration_days INTEGER NOT NULL CHECK (duration_days > 0),
    price_lkr NUMERIC(14, 2) NOT NULL CHECK (price_lkr >= 0),
    discount_percent NUMERIC(5, 2) NOT NULL DEFAULT 0 CHECK (discount_percent >= 0 AND discount_percent < 100),
    included_credits INTEGER NOT NULL CHECK (included_credits >= 0),
    bonus_credits INTEGER NOT NULL DEFAULT 0 CHECK (bonus_credits >= 0),
    daily_request_limit INTEGER NOT NULL DEFAULT 100 CHECK (daily_request_limit > 0),
    allowed_model_tiers JSONB NOT NULL DEFAULT '["free", "standard"]'::jsonb,
    allowed_features JSONB NOT NULL DEFAULT '["*"]'::jsonb,
    auto_renew_default BOOLEAN NOT NULL DEFAULT TRUE,
    description TEXT,
    is_active BOOLEAN NOT NULL DEFAULT TRUE,
    sort_order INTEGER NOT NULL DEFAULT 0,
    created_at TIMESTAMPTZ NOT NULL DEFAULT NOW(),
    updated_at TIMESTAMPTZ NOT NULL DEFAULT NOW()
);

CREATE TABLE IF NOT EXISTS promotions (
    id UUID PRIMARY KEY DEFAULT gen_random_uuid(),
    code VARCHAR(48) NOT NULL UNIQUE,
    description TEXT,
    discount_percent NUMERIC(5, 2) NOT NULL DEFAULT 0 CHECK (discount_percent >= 0 AND discount_percent <= 100),
    bonus_credits INTEGER NOT NULL DEFAULT 0 CHECK (bonus_credits >= 0),
    max_redemptions INTEGER,
    redemptions_count INTEGER NOT NULL DEFAULT 0 CHECK (redemptions_count >= 0),
    valid_until TIMESTAMPTZ,
    is_active BOOLEAN NOT NULL DEFAULT TRUE,
    created_at TIMESTAMPTZ NOT NULL DEFAULT NOW()
);

CREATE TABLE IF NOT EXISTS user_subscriptions (
    id UUID PRIMARY KEY DEFAULT gen_random_uuid(),
    user_id UUID NOT NULL REFERENCES users(id) ON DELETE CASCADE,
    plan_id UUID NOT NULL REFERENCES subscription_plans(id),
    status VARCHAR(32) NOT NULL CHECK (
        status IN ('pending', 'active', 'past_due', 'cancelled', 'expired', 'upgraded', 'downgraded')
    ),
    auto_renew BOOLEAN NOT NULL DEFAULT TRUE,
    cancel_at_period_end BOOLEAN NOT NULL DEFAULT FALSE,
    current_period_start TIMESTAMPTZ NOT NULL,
    current_period_end TIMESTAMPTZ NOT NULL,
    scheduled_next_plan_id UUID REFERENCES subscription_plans(id),
    payment_provider VARCHAR(32),
    provider_subscription_ref VARCHAR(128),
    cancelled_at TIMESTAMPTZ,
    created_at TIMESTAMPTZ NOT NULL DEFAULT NOW(),
    updated_at TIMESTAMPTZ NOT NULL DEFAULT NOW()
);

CREATE INDEX IF NOT EXISTS idx_user_subs_user_status
    ON user_subscriptions(user_id, status);

-- 5. SECURE PAYMENT TRANSACTIONS, WEBHOOKS & RECONCILIATION
CREATE TABLE IF NOT EXISTS payment_transactions (
    id UUID PRIMARY KEY DEFAULT gen_random_uuid(),
    user_id UUID NOT NULL REFERENCES users(id),
    idempotency_key VARCHAR(160) NOT NULL UNIQUE,
    provider VARCHAR(32) NOT NULL CHECK (provider IN ('payhere', 'stripe', 'sandbox')),
    purpose VARCHAR(48) NOT NULL CHECK (
        purpose IN (
            'credit_package', 'subscription_new', 'subscription_renewal',
            'subscription_upgrade', 'direct_ai_service'
        )
    ),
    target_id UUID,
    promo_code VARCHAR(48),
    feature_category VARCHAR(48),
    amount NUMERIC(14, 2) NOT NULL CHECK (amount > 0),
    currency VARCHAR(8) NOT NULL,
    fx_rate_to_lkr NUMERIC(18, 8) NOT NULL CHECK (fx_rate_to_lkr > 0),
    amount_lkr NUMERIC(14, 2) NOT NULL CHECK (amount_lkr > 0),
    gateway_fee_lkr NUMERIC(14, 2) NOT NULL DEFAULT 0 CHECK (gateway_fee_lkr >= 0),
    refunded_amount_lkr NUMERIC(14, 2) NOT NULL DEFAULT 0 CHECK (
        refunded_amount_lkr >= 0 AND refunded_amount_lkr <= amount_lkr
    ),
    status VARCHAR(32) NOT NULL DEFAULT 'pending' CHECK (
        status IN ('pending', 'succeeded', 'failed', 'cancelled', 'refunded', 'partially_refunded')
    ),
    payment_method_type VARCHAR(32),
    card_brand VARCHAR(32),
    card_last4 VARCHAR(4),
    card_exp_month SMALLINT CHECK (card_exp_month IS NULL OR (card_exp_month BETWEEN 1 AND 12)),
    card_exp_year SMALLINT,
    provider_reference VARCHAR(160),
    checkout_token VARCHAR(160) UNIQUE,
    failure_reason TEXT,
    is_reconciled BOOLEAN NOT NULL DEFAULT FALSE,
    reconciled_at TIMESTAMPTZ,
    provider_statement_ref VARCHAR(160),
    metadata_json JSONB NOT NULL DEFAULT '{}'::jsonb,
    created_at TIMESTAMPTZ NOT NULL DEFAULT NOW(),
    updated_at TIMESTAMPTZ NOT NULL DEFAULT NOW()
);

CREATE INDEX IF NOT EXISTS idx_payments_user_created ON payment_transactions(user_id, created_at DESC);
CREATE INDEX IF NOT EXISTS idx_payments_status ON payment_transactions(status);

CREATE TABLE IF NOT EXISTS payment_webhook_events (
    id UUID PRIMARY KEY DEFAULT gen_random_uuid(),
    provider VARCHAR(32) NOT NULL,
    event_id VARCHAR(160) NOT NULL,
    event_type VARCHAR(64) NOT NULL,
    payment_id UUID REFERENCES payment_transactions(id),
    signature_verified BOOLEAN NOT NULL DEFAULT FALSE,
    payload_hash VARCHAR(128) NOT NULL,
    status VARCHAR(32) NOT NULL DEFAULT 'processed',
    processed_at TIMESTAMPTZ NOT NULL DEFAULT NOW(),
    UNIQUE(provider, event_id)
);

-- 6. IMMUTABLE DOUBLE-ENTRY FINANCIAL ACCOUNTING LEDGER
CREATE TABLE IF NOT EXISTS ledger_accounts (
    code VARCHAR(16) PRIMARY KEY,
    name VARCHAR(128) NOT NULL,
    account_type VARCHAR(32) NOT NULL CHECK (
        account_type IN ('asset', 'liability', 'equity', 'revenue', 'contra_revenue', 'expense')
    ),
    normal_balance VARCHAR(8) NOT NULL CHECK (normal_balance IN ('debit', 'credit')),
    category VARCHAR(64) NOT NULL,
    is_system BOOLEAN NOT NULL DEFAULT TRUE,
    created_at TIMESTAMPTZ NOT NULL DEFAULT NOW()
);

CREATE TABLE IF NOT EXISTS ledger_journal_entries (
    id UUID PRIMARY KEY DEFAULT gen_random_uuid(),
    entry_number BIGSERIAL UNIQUE NOT NULL,
    idempotency_key VARCHAR(160) NOT NULL UNIQUE,
    entry_type VARCHAR(48) NOT NULL,
    reference_type VARCHAR(48) NOT NULL,
    reference_id VARCHAR(128) NOT NULL,
    description TEXT NOT NULL,
    currency VARCHAR(8) NOT NULL DEFAULT 'LKR',
    total_debit_lkr NUMERIC(16, 2) NOT NULL CHECK (total_debit_lkr > 0),
    total_credit_lkr NUMERIC(16, 2) NOT NULL CHECK (total_credit_lkr = total_debit_lkr),
    is_actual_reconciled BOOLEAN NOT NULL DEFAULT FALSE,
    actor_user_id UUID REFERENCES users(id),
    posted_at TIMESTAMPTZ NOT NULL DEFAULT NOW()
);

CREATE TABLE IF NOT EXISTS ledger_postings (
    id UUID PRIMARY KEY DEFAULT gen_random_uuid(),
    journal_entry_id UUID NOT NULL REFERENCES ledger_journal_entries(id) ON DELETE RESTRICT,
    account_code VARCHAR(16) NOT NULL REFERENCES ledger_accounts(code) ON DELETE RESTRICT,
    debit_lkr NUMERIC(16, 2) NOT NULL DEFAULT 0 CHECK (debit_lkr >= 0),
    credit_lkr NUMERIC(16, 2) NOT NULL DEFAULT 0 CHECK (credit_lkr >= 0),
    memo TEXT,
    created_at TIMESTAMPTZ NOT NULL DEFAULT NOW(),
    CHECK ((debit_lkr > 0 AND credit_lkr = 0) OR (credit_lkr > 0 AND debit_lkr = 0))
);

CREATE INDEX IF NOT EXISTS idx_ledger_postings_entry ON ledger_postings(journal_entry_id);
CREATE INDEX IF NOT EXISTS idx_ledger_postings_account ON ledger_postings(account_code, created_at);

-- IMMUTABILITY TRIGGER: Prevent ANY UPDATE or DELETE on Journal Entries & Postings
CREATE OR REPLACE FUNCTION fn_prevent_ledger_mutation()
RETURNS TRIGGER AS $$
BEGIN
    RAISE EXCEPTION 'Immutable accounting ledger violation: % on % is strictly prohibited. Post a reversing journal entry instead.', TG_OP, TG_TABLE_NAME;
END;
$$ LANGUAGE plpgsql;

DROP TRIGGER IF EXISTS trg_immutable_journal_entries ON ledger_journal_entries;
CREATE TRIGGER trg_immutable_journal_entries
BEFORE UPDATE OR DELETE ON ledger_journal_entries
FOR EACH ROW EXECUTE FUNCTION fn_prevent_ledger_mutation();

DROP TRIGGER IF EXISTS trg_immutable_ledger_postings ON ledger_postings;
CREATE TRIGGER trg_immutable_ledger_postings
BEFORE UPDATE OR DELETE ON ledger_postings
FOR EACH ROW EXECUTE FUNCTION fn_prevent_ledger_mutation();

-- DEFERRED DOUBLE-ENTRY VERIFICATION TRIGGER AT COMMIT TIME
CREATE OR REPLACE FUNCTION fn_verify_journal_double_entry()
RETURNS TRIGGER AS $$
DECLARE
    v_debit NUMERIC(16, 2);
    v_credit NUMERIC(16, 2);
    v_expected NUMERIC(16, 2);
    v_count INTEGER;
BEGIN
    SELECT COALESCE(SUM(debit_lkr), 0), COALESCE(SUM(credit_lkr), 0), COUNT(*)
    INTO v_debit, v_credit, v_count
    FROM ledger_postings
    WHERE journal_entry_id = NEW.journal_entry_id;

    SELECT total_debit_lkr INTO v_expected
    FROM ledger_journal_entries
    WHERE id = NEW.journal_entry_id;

    IF v_count < 2 OR v_debit <> v_credit OR v_debit <> v_expected THEN
        RAISE EXCEPTION 'Double-entry balance violation for journal %: debits=%, credits=%, expected=%, lines=%',
            NEW.journal_entry_id, v_debit, v_credit, v_expected, v_count;
    END IF;
    RETURN NEW;
END;
$$ LANGUAGE plpgsql;

DROP TRIGGER IF EXISTS trg_verify_journal_double_entry ON ledger_postings;
CREATE CONSTRAINT TRIGGER trg_verify_journal_double_entry
AFTER INSERT ON ledger_postings
DEFERRABLE INITIALLY DEFERRED
FOR EACH ROW EXECUTE FUNCTION fn_verify_journal_double_entry();

CREATE TABLE IF NOT EXISTS operating_expenses (
    id UUID PRIMARY KEY DEFAULT gen_random_uuid(),
    category VARCHAR(48) NOT NULL CHECK (
        category IN (
            'paid_ai_api', 'ai_model_provider', 'gpu_server', 'cloud_hosting',
            'database_hosting', 'storage', 'payment_gateway_fee', 'refund',
            'marketing', 'other_operating'
        )
    ),
    vendor_name VARCHAR(160) NOT NULL,
    description TEXT NOT NULL,
    amount NUMERIC(14, 2) NOT NULL CHECK (amount > 0),
    currency VARCHAR(8) NOT NULL DEFAULT 'LKR',
    amount_lkr NUMERIC(14, 2) NOT NULL CHECK (amount_lkr > 0),
    payment_status VARCHAR(32) NOT NULL DEFAULT 'paid'
        CHECK (payment_status IN ('paid', 'pending_invoice', 'overdue')),
    invoice_reference VARCHAR(128),
    incurred_date DATE NOT NULL DEFAULT CURRENT_DATE,
    journal_entry_id UUID REFERENCES ledger_journal_entries(id),
    recorded_by_admin_id UUID REFERENCES users(id),
    created_at TIMESTAMPTZ NOT NULL DEFAULT NOW()
);

CREATE TABLE IF NOT EXISTS reconciliation_records (
    id UUID PRIMARY KEY DEFAULT gen_random_uuid(),
    payment_id UUID NOT NULL UNIQUE REFERENCES payment_transactions(id),
    provider VARCHAR(32) NOT NULL,
    statement_reference VARCHAR(160) NOT NULL,
    settled_amount_lkr NUMERIC(14, 2) NOT NULL,
    actual_fee_lkr NUMERIC(14, 2) NOT NULL DEFAULT 0,
    discrepancy_lkr NUMERIC(14, 2) NOT NULL DEFAULT 0,
    status VARCHAR(32) NOT NULL CHECK (status IN ('matched', 'discrepancy_adjusted')),
    reconciled_by_admin_id UUID REFERENCES users(id),
    reconciled_at TIMESTAMPTZ NOT NULL DEFAULT NOW()
);

-- 7. SECURE AI GATEWAY, MODELS, FEATURES & AI SERVICE COST TRACKER
CREATE TABLE IF NOT EXISTS ai_providers (
    id UUID PRIMARY KEY DEFAULT gen_random_uuid(),
    slug VARCHAR(48) NOT NULL UNIQUE,
    name VARCHAR(120) NOT NULL,
    provider_type VARCHAR(32) NOT NULL CHECK (
        provider_type IN ('free_opensource', 'self_hosted', 'paid_commercial', 'embedded_local')
    ),
    base_url TEXT,
    api_key_encrypted TEXT,
    is_enabled BOOLEAN NOT NULL DEFAULT TRUE,
    health_status VARCHAR(24) NOT NULL DEFAULT 'online'
        CHECK (health_status IN ('online', 'degraded', 'offline', 'unconfigured')),
    last_health_check_at TIMESTAMPTZ,
    avg_latency_ms INTEGER NOT NULL DEFAULT 0,
    external_requirements_note TEXT,
    created_at TIMESTAMPTZ NOT NULL DEFAULT NOW(),
    updated_at TIMESTAMPTZ NOT NULL DEFAULT NOW()
);

CREATE TABLE IF NOT EXISTS ai_models (
    id UUID PRIMARY KEY DEFAULT gen_random_uuid(),
    provider_id UUID NOT NULL REFERENCES ai_providers(id) ON DELETE CASCADE,
    model_key VARCHAR(96) NOT NULL UNIQUE,
    provider_model_name VARCHAR(128) NOT NULL,
    display_name VARCHAR(120) NOT NULL,
    category VARCHAR(32) NOT NULL CHECK (
        category IN ('chat', 'coding', 'vision', 'image', 'video', 'voice_tts', 'voice_stt', 'multimodal')
    ),
    tier VARCHAR(32) NOT NULL DEFAULT 'free'
        CHECK (tier IN ('free', 'standard', 'premium', 'ultimate')),
    is_free_opensource BOOLEAN NOT NULL DEFAULT TRUE,
    is_primary BOOLEAN NOT NULL DEFAULT FALSE,
    is_backup BOOLEAN NOT NULL DEFAULT FALSE,
    fallback_model_key VARCHAR(96),
    credit_cost_per_unit INTEGER NOT NULL DEFAULT 1 CHECK (credit_cost_per_unit >= 0),
    provider_cost_per_1k_tokens_lkr NUMERIC(12, 4) NOT NULL DEFAULT 0 CHECK (provider_cost_per_1k_tokens_lkr >= 0),
    provider_cost_per_call_lkr NUMERIC(12, 4) NOT NULL DEFAULT 0 CHECK (provider_cost_per_call_lkr >= 0),
    context_window INTEGER NOT NULL DEFAULT 32768,
    is_enabled BOOLEAN NOT NULL DEFAULT TRUE,
    health_status VARCHAR(24) NOT NULL DEFAULT 'online',
    created_at TIMESTAMPTZ NOT NULL DEFAULT NOW(),
    updated_at TIMESTAMPTZ NOT NULL DEFAULT NOW()
);

CREATE TABLE IF NOT EXISTS ai_feature_configs (
    feature_code VARCHAR(64) PRIMARY KEY,
    display_name VARCHAR(120) NOT NULL,
    description TEXT NOT NULL,
    primary_model_key VARCHAR(96) NOT NULL,
    backup_model_key VARCHAR(96),
    credit_cost INTEGER NOT NULL CHECK (credit_cost >= 0),
    min_plan_tier VARCHAR(32) NOT NULL DEFAULT 'free',
    is_enabled BOOLEAN NOT NULL DEFAULT TRUE,
    external_provider_note TEXT,
    updated_at TIMESTAMPTZ NOT NULL DEFAULT NOW()
);

CREATE TABLE IF NOT EXISTS ai_usage_logs (
    id UUID PRIMARY KEY DEFAULT gen_random_uuid(),
    user_id UUID NOT NULL REFERENCES users(id),
    conversation_id UUID,
    feature_code VARCHAR(64) NOT NULL,
    requested_model_key VARCHAR(96) NOT NULL,
    executed_model_key VARCHAR(96) NOT NULL,
    provider_slug VARCHAR(48) NOT NULL,
    fallback_used BOOLEAN NOT NULL DEFAULT FALSE,
    attempted_models JSONB NOT NULL DEFAULT '[]'::jsonb,
    usage_quantity INTEGER NOT NULL DEFAULT 1,
    usage_unit VARCHAR(24) NOT NULL DEFAULT 'tokens',
    credits_charged INTEGER NOT NULL DEFAULT 0 CHECK (credits_charged >= 0),
    estimated_revenue_lkr NUMERIC(14, 4) NOT NULL DEFAULT 0,
    estimated_provider_cost_lkr NUMERIC(14, 4) NOT NULL DEFAULT 0,
    actual_provider_cost_lkr NUMERIC(14, 4),
    latency_ms INTEGER NOT NULL DEFAULT 0,
    status VARCHAR(32) NOT NULL CHECK (status IN ('succeeded', 'failed', 'insufficient_credits')),
    error_message TEXT,
    created_at TIMESTAMPTZ NOT NULL DEFAULT NOW()
);

CREATE INDEX IF NOT EXISTS idx_ai_usage_created ON ai_usage_logs(created_at DESC);
CREATE INDEX IF NOT EXISTS idx_ai_usage_feature ON ai_usage_logs(feature_code);
CREATE INDEX IF NOT EXISTS idx_ai_usage_user ON ai_usage_logs(user_id, created_at DESC);

-- 8. SYNCHRONIZED CHAT, GENERATED ASSETS, NOTIFICATIONS, AUDIT & SECURITY LOGS
CREATE TABLE IF NOT EXISTS conversations (
    id UUID PRIMARY KEY DEFAULT gen_random_uuid(),
    user_id UUID NOT NULL REFERENCES users(id) ON DELETE CASCADE,
    title VARCHAR(200) NOT NULL,
    model_key VARCHAR(96) NOT NULL,
    is_pinned BOOLEAN NOT NULL DEFAULT FALSE,
    created_at TIMESTAMPTZ NOT NULL DEFAULT NOW(),
    updated_at TIMESTAMPTZ NOT NULL DEFAULT NOW()
);

CREATE INDEX IF NOT EXISTS idx_conversations_user ON conversations(user_id, updated_at DESC);

CREATE TABLE IF NOT EXISTS messages (
    id UUID PRIMARY KEY DEFAULT gen_random_uuid(),
    conversation_id UUID NOT NULL REFERENCES conversations(id) ON DELETE CASCADE,
    user_id UUID NOT NULL REFERENCES users(id) ON DELETE CASCADE,
    role VARCHAR(24) NOT NULL CHECK (role IN ('user', 'assistant', 'system')),
    content TEXT NOT NULL,
    model_key VARCHAR(96),
    provider_slug VARCHAR(48),
    credits_charged INTEGER NOT NULL DEFAULT 0,
    attachments_json JSONB NOT NULL DEFAULT '[]'::jsonb,
    created_at TIMESTAMPTZ NOT NULL DEFAULT NOW()
);

CREATE INDEX IF NOT EXISTS idx_messages_conv ON messages(conversation_id, created_at ASC);

CREATE TABLE IF NOT EXISTS generated_assets (
    id UUID PRIMARY KEY DEFAULT gen_random_uuid(),
    user_id UUID NOT NULL REFERENCES users(id) ON DELETE CASCADE,
    feature_code VARCHAR(64) NOT NULL,
    asset_type VARCHAR(32) NOT NULL CHECK (
        asset_type IN ('image', 'video', 'audio', 'document', 'report')
    ),
    title VARCHAR(200) NOT NULL,
    prompt TEXT,
    file_path TEXT NOT NULL,
    mime_type VARCHAR(96) NOT NULL,
    file_size_bytes BIGINT NOT NULL DEFAULT 0,
    model_key VARCHAR(96) NOT NULL,
    metadata_json JSONB NOT NULL DEFAULT '{}'::jsonb,
    created_at TIMESTAMPTZ NOT NULL DEFAULT NOW()
);

CREATE INDEX IF NOT EXISTS idx_assets_user ON generated_assets(user_id, created_at DESC);

CREATE TABLE IF NOT EXISTS notifications (
    id UUID PRIMARY KEY DEFAULT gen_random_uuid(),
    user_id UUID NOT NULL REFERENCES users(id) ON DELETE CASCADE,
    category VARCHAR(32) NOT NULL DEFAULT 'system',
    title VARCHAR(180) NOT NULL,
    body TEXT NOT NULL,
    is_read BOOLEAN NOT NULL DEFAULT FALSE,
    action_url VARCHAR(255),
    created_at TIMESTAMPTZ NOT NULL DEFAULT NOW()
);

CREATE INDEX IF NOT EXISTS idx_notifications_user ON notifications(user_id, is_read, created_at DESC);

CREATE TABLE IF NOT EXISTS audit_logs (
    id UUID PRIMARY KEY DEFAULT gen_random_uuid(),
    actor_user_id UUID REFERENCES users(id),
    action VARCHAR(96) NOT NULL,
    target_type VARCHAR(64) NOT NULL,
    target_id VARCHAR(128),
    details_json JSONB NOT NULL DEFAULT '{}'::jsonb,
    ip_address VARCHAR(64),
    created_at TIMESTAMPTZ NOT NULL DEFAULT NOW()
);

CREATE TABLE IF NOT EXISTS security_logs (
    id UUID PRIMARY KEY DEFAULT gen_random_uuid(),
    event_type VARCHAR(64) NOT NULL,
    severity VARCHAR(24) NOT NULL CHECK (severity IN ('info', 'warning', 'high', 'critical')),
    user_id UUID REFERENCES users(id),
    ip_address VARCHAR(64),
    description TEXT NOT NULL,
    metadata_json JSONB NOT NULL DEFAULT '{}'::jsonb,
    created_at TIMESTAMPTZ NOT NULL DEFAULT NOW()
);

CREATE TABLE IF NOT EXISTS system_settings (
    key VARCHAR(96) PRIMARY KEY,
    value_json JSONB NOT NULL,
    description TEXT,
    updated_by_admin_id UUID REFERENCES users(id),
    updated_at TIMESTAMPTZ NOT NULL DEFAULT NOW()
);
