-- Migration: Add agent_ratings table for customer satisfaction ratings
-- Run this in the Supabase SQL Editor or via supabase db push

CREATE TABLE IF NOT EXISTS agent_ratings (
    id          UUID PRIMARY KEY DEFAULT gen_random_uuid(),
    claim_id    UUID REFERENCES claims(id) ON DELETE SET NULL,
    agent_id    TEXT NOT NULL,
    customer_id TEXT NOT NULL,
    rating      SMALLINT NOT NULL CHECK (rating BETWEEN 1 AND 5),
    comment     TEXT,
    created_at  TIMESTAMPTZ DEFAULT now()
);

-- Disable RLS so backend service role can insert without policy conflicts
ALTER TABLE agent_ratings DISABLE ROW LEVEL SECURITY;

-- Index for fast per-agent lookups
CREATE INDEX IF NOT EXISTS idx_agent_ratings_agent_id ON agent_ratings (agent_id);
