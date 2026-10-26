-- ====================================================================
-- AI-Powered Conversational Refund & Claims Support System
-- Supabase / PostgreSQL Database Schema Migration & Seed Data
-- ====================================================================

-- 1. Enable UUID Extension if not enabled
CREATE EXTENSION IF NOT EXISTS "uuid-ossp";

-- 2. Table: claims
DROP TABLE IF EXISTS chat_sessions CASCADE;
DROP TABLE IF EXISTS claims CASCADE;
DROP TABLE IF EXISTS policies CASCADE;
DROP TABLE IF EXISTS agents CASCADE;

CREATE TABLE claims (
    id UUID PRIMARY KEY DEFAULT gen_random_uuid(),
    customer_id TEXT NOT NULL,
    customer_email TEXT NOT NULL,
    product_name TEXT NOT NULL,
    order_id TEXT NOT NULL,
    defect_description TEXT NOT NULL,
    image_url TEXT,
    exif_data JSONB,
    vision_analysis JSONB,
    fraud_score INTEGER DEFAULT 0,
    fraud_flags TEXT[],
    status TEXT DEFAULT 'pending',
    resolution TEXT,
    refund_amount NUMERIC(10,2),
    policy_check JSONB,
    created_at TIMESTAMPTZ DEFAULT now(),
    updated_at TIMESTAMPTZ DEFAULT now(),
    transferred_at TIMESTAMPTZ,
    agent_id TEXT,
    agent_notes TEXT
);

-- 3. Table: policies
CREATE TABLE policies (
    id SERIAL PRIMARY KEY,
    policy_key TEXT UNIQUE NOT NULL,
    policy_value TEXT NOT NULL,
    description TEXT
);

-- Seed policies table
INSERT INTO policies (policy_key, policy_value, description) VALUES
('max_refund_days', '30', 'Days after purchase eligible for refund'),
('max_refund_amount', '40000', 'Maximum refund in INR'),
('require_photo', 'true', 'Photo of defect required for claim'),
('auto_approve_threshold', '30', 'Fraud score below this = auto approve'),
('auto_reject_threshold', '80', 'Fraud score above this = auto reject'),
('eligible_defects', 'broken,damaged,missing,wrong,defective,cracked,leaked,faulty', 'Comma-separated valid defect keywords');

-- 4. Table: agents
CREATE TABLE agents (
    id UUID PRIMARY KEY DEFAULT gen_random_uuid(),
    email TEXT UNIQUE NOT NULL,
    name TEXT NOT NULL,
    created_at TIMESTAMPTZ DEFAULT now()
);

-- Seed agents table with test agent
INSERT INTO agents (email, name) VALUES
('agent@support.com', 'Sarah Jenkins'),
('support.agent@company.com', 'Alex Rivera');

-- 5. Table: chat_sessions
CREATE TABLE chat_sessions (
    session_id TEXT PRIMARY KEY,
    customer_id TEXT NOT NULL,
    claim_id UUID REFERENCES claims(id),
    status TEXT DEFAULT 'active',
    created_at TIMESTAMPTZ DEFAULT now()
);

-- 6. Insert Test Sample Claims for Immediate Testing in Agent Portal
INSERT INTO claims (
    id, customer_id, customer_email, product_name, order_id, defect_description,
    image_url, exif_data, vision_analysis, fraud_score, fraud_flags, status,
    resolution, refund_amount, policy_check, created_at, agent_notes
) VALUES
(
    'a1b2c3d4-e5f6-7890-abcd-ef1234567890',
    'cust_101',
    'john.doe@example.com',
    'Wireless Noise-Canceling Headphones',
    'ORD-98765',
    'Left ear cup is cracked and audio is distorted',
    'https://images.unsplash.com/photo-1505740420928-5e560c06d30e?auto=format&fit=crop&w=600&q=80',
    '{"Make": "Apple", "Model": "iPhone 13 Pro", "DateTime": "2026-09-01 14:22:10", "GPSInfo": {"GPSLatitude": "37.7749"}}'::jsonb,
    '{"lighting_score": 85, "texture_score": 90, "edge_score": 88, "background_score": 92, "overall_suspicion_score": 15, "is_likely_ai_generated": false, "confidence": "high", "flags": []}'::jsonb,
    18,
    ARRAY[]::TEXT[],
    'flagged',
    'Awaiting agent inspection for high value product',
    29999.00,
    '{"valid_defect": true, "within_refund_limit": true, "within_refund_window": true, "not_repeat_abuser": true, "all_passed": true}'::jsonb,
    now() - INTERVAL '2 hours',
    'Customer provided clear description and EXIF checks out clean.'
),
(
    'b2c3d4e5-f6a7-8901-bcde-f23456789012',
    'cust_102',
    'fake.user@suspicious.net',
    'Ultra 4K Gaming Monitor',
    'ORD-11223',
    'Screen is completely defective and blank',
    'https://images.unsplash.com/photo-1527443224154-c4a3942d3acf?auto=format&fit=crop&w=600&q=80',
    '{}'::jsonb,
    '{"lighting_score": 15, "texture_score": 10, "edge_score": 20, "background_score": 25, "overall_suspicion_score": 85, "is_likely_ai_generated": true, "confidence": "high", "flags": ["unnaturally smooth product surface", "background blur inconsistent with lens physics"]}'::jsonb,
    71,
    ARRAY['No EXIF metadata found (+50)', 'AI Forensics Suspicion Score: 85']::TEXT[],
    'flagged',
    'High fraud score flagged for human review',
    41999.00,
    '{"valid_defect": true, "within_refund_limit": true, "within_refund_window": true, "not_repeat_abuser": true, "all_passed": true}'::jsonb,
    now() - INTERVAL '45 minutes',
    'Requires manual inspection of image render artifacts.'
);

-- Sample Chat Session
INSERT INTO chat_sessions (session_id, customer_id, claim_id, status) VALUES
('sess_test_101', 'cust_101', 'a1b2c3d4-e5f6-7890-abcd-ef1234567890', 'active'),
('sess_test_102', 'cust_102', 'b2c3d4e5-f6a7-8901-bcde-f23456789012', 'active');

-- ============================================================
-- 9. Table: agent_ratings  (Customer satisfaction ratings)
-- ============================================================
CREATE TABLE IF NOT EXISTS agent_ratings (
    id          UUID PRIMARY KEY DEFAULT gen_random_uuid(),
    claim_id    UUID REFERENCES claims(id) ON DELETE SET NULL,
    agent_id    TEXT NOT NULL,
    customer_id TEXT NOT NULL,
    rating      SMALLINT NOT NULL CHECK (rating BETWEEN 1 AND 5),
    comment     TEXT,
    created_at  TIMESTAMPTZ DEFAULT now()
);

-- Disable RLS so backend can insert freely without user context
ALTER TABLE agent_ratings DISABLE ROW LEVEL SECURITY;
