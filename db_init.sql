-- =============================================================================
-- AlloyDB Schema Migration for macro_news_agent_api
-- Run once: psql -h <ALLOYDB_IP> -U macro_agent -d macro_intelligence -f db_init.sql
-- =============================================================================

-- Enable pgvector for future TACO Theory rule embeddings
CREATE EXTENSION IF NOT EXISTS vector;

-- =====================================================================
-- Trump behavior patterns observed from macro news analysis
-- =====================================================================
CREATE TABLE IF NOT EXISTS trump_behavior_patterns (
    id              SERIAL PRIMARY KEY,
    session_id      VARCHAR(36) NOT NULL,
    pattern_type    VARCHAR(100) NOT NULL,
    description     TEXT NOT NULL,
    affected_sectors JSONB DEFAULT '[]'::jsonb,
    confidence_score FLOAT DEFAULT 0.0,
    source_news     JSONB DEFAULT '[]'::jsonb,
    metadata_extra  JSONB DEFAULT '{}'::jsonb,
    created_at      TIMESTAMPTZ DEFAULT NOW()
);

CREATE INDEX IF NOT EXISTS idx_behavior_session
    ON trump_behavior_patterns (session_id);
CREATE INDEX IF NOT EXISTS idx_behavior_type
    ON trump_behavior_patterns (pattern_type);
CREATE INDEX IF NOT EXISTS idx_behavior_created
    ON trump_behavior_patterns (created_at DESC);

-- =====================================================================
-- Analysis sessions linking questions to agent outputs
-- =====================================================================
CREATE TABLE IF NOT EXISTS analysis_sessions (
    id                  VARCHAR(36) PRIMARY KEY,
    question            TEXT NOT NULL,
    macro_news_summary  TEXT DEFAULT '',
    trump_analysis      TEXT DEFAULT '',
    synthesized_report  TEXT DEFAULT '',
    sources             JSONB DEFAULT '[]'::jsonb,
    created_at          TIMESTAMPTZ DEFAULT NOW()
);

CREATE INDEX IF NOT EXISTS idx_sessions_created
    ON analysis_sessions (created_at DESC);

-- =====================================================================
-- TACO Macro Metrics: VIX, WTI Crude, US 10-Year Treasury Yield
--
-- TACO = "Trump Always Chickens Out"
-- Theory: When all three metrics hit extreme thresholds simultaneously,
-- the system reaches a "breaking point" and Trump de-escalates
-- geopolitical tensions to save domestic equity markets.
--
-- Thresholds derived from Q1 2026 crisis data (see trump/ folder):
--   VIX >= 30    → Extreme fear / risk-off
--   WTI >= 110   → Oil supply shock / energy crisis
--   US10Y >= 4.40 → Capital flight to safety / hawkish hold
-- =====================================================================
CREATE TABLE IF NOT EXISTS taco_macro_metrics (
    id                      SERIAL PRIMARY KEY,
    timestamp               TIMESTAMPTZ NOT NULL DEFAULT NOW(),
    vix_value               NUMERIC(10,4),
    wti_value               NUMERIC(10,4),
    us10y_value             NUMERIC(10,4),

    -- Auto-computed threshold columns (GENERATED ALWAYS)
    is_vix_extreme          BOOLEAN GENERATED ALWAYS AS (vix_value >= 30) STORED,
    is_wti_extreme          BOOLEAN GENERATED ALWAYS AS (wti_value >= 110) STORED,
    is_us10y_extreme        BOOLEAN GENERATED ALWAYS AS (us10y_value >= 4.40) STORED,
    system_breaking_point   BOOLEAN GENERATED ALWAYS AS (
        vix_value >= 30 AND wti_value >= 110 AND us10y_value >= 4.40
    ) STORED
);

CREATE INDEX IF NOT EXISTS idx_taco_timestamp
    ON taco_macro_metrics (timestamp DESC);
CREATE INDEX IF NOT EXISTS idx_taco_breaking_point
    ON taco_macro_metrics (system_breaking_point)
    WHERE system_breaking_point = true;

-- =====================================================================
-- Future: TACO Theory rule embeddings
-- Ready for pgvector storage once we vectorize the theory rules
-- =====================================================================
-- CREATE TABLE IF NOT EXISTS taco_theory_rules (
--     id          SERIAL PRIMARY KEY,
--     rule_name   VARCHAR(200) NOT NULL,
--     description TEXT NOT NULL,
--     phase       VARCHAR(50) NOT NULL,  -- escalation, panic, shadow_deal, deescalation
--     embedding   vector(768),           -- Gemini text-embedding-005 dimension
--     created_at  TIMESTAMPTZ DEFAULT NOW()
-- );

-- =====================================================================
-- Comments
-- =====================================================================
COMMENT ON TABLE trump_behavior_patterns IS
    'Stores AI-detected behavioral patterns from Trump trade/tariff policy analysis.';

COMMENT ON COLUMN trump_behavior_patterns.pattern_type IS
    'One of: tariff_escalation, trade_negotiation, market_threat, policy_reversal, bilateral_pressure, sanctions_action, deregulation_signal';

COMMENT ON TABLE taco_macro_metrics IS
    'TACO Theory (Trump Always Chickens Out) — tracks VIX, WTI, US10Y with auto-computed extreme thresholds.';

COMMENT ON COLUMN taco_macro_metrics.system_breaking_point IS
    'TRUE when all three metrics (VIX >= 30, WTI >= $110, US10Y >= 4.40%) are simultaneously extreme — signals imminent de-escalation per TACO Theory.';
