-- ====================================================================
-- Migration: 20261030_video_evidence.sql
-- Description: Multi-video evidence tables, frames metadata, verification results,
-- storage MIME types update, and Row Level Security (RLS) policies.
-- ====================================================================

-- 1. Extend storage bucket allowed MIME types to include MP4 and MOV
UPDATE storage.buckets
SET allowed_mime_types = ARRAY['image/jpeg', 'image/png', 'image/webp', 'video/mp4', 'video/quicktime']
WHERE id = 'claim-evidence';

-- 2. Table: claim_videos
CREATE TABLE IF NOT EXISTS claim_videos (
    id TEXT PRIMARY KEY,
    claim_id UUID REFERENCES claims(id) ON DELETE CASCADE,
    customer_id TEXT NOT NULL,
    storage_path TEXT,
    original_filename TEXT NOT NULL,
    file_size BIGINT NOT NULL,
    duration NUMERIC(6,2) NOT NULL,
    mime_type TEXT NOT NULL,
    width INTEGER,
    height INTEGER,
    fps NUMERIC(6,2),
    status TEXT NOT NULL DEFAULT 'UPLOADED',
    error_message TEXT,
    created_at TIMESTAMPTZ NOT NULL DEFAULT now(),
    updated_at TIMESTAMPTZ NOT NULL DEFAULT now()
);

CREATE INDEX IF NOT EXISTS idx_claim_videos_claim_id ON claim_videos(claim_id);
CREATE INDEX IF NOT EXISTS idx_claim_videos_customer_id ON claim_videos(customer_id);

-- 3. Table: claim_video_frames
CREATE TABLE IF NOT EXISTS claim_video_frames (
    id TEXT PRIMARY KEY,
    video_id TEXT NOT NULL REFERENCES claim_videos(id) ON DELETE CASCADE,
    claim_id UUID REFERENCES claims(id) ON DELETE CASCADE,
    frame_index INTEGER NOT NULL,
    timestamp_seconds NUMERIC(6,2) NOT NULL,
    storage_path TEXT,
    blur_score NUMERIC(10,2),
    brightness NUMERIC(6,2),
    quality_score NUMERIC(4,3),
    phash TEXT,
    selected_for_identity BOOLEAN DEFAULT false,
    selected_for_ai BOOLEAN DEFAULT false,
    analysis_type TEXT,
    created_at TIMESTAMPTZ NOT NULL DEFAULT now()
);

CREATE INDEX IF NOT EXISTS idx_claim_video_frames_video_id ON claim_video_frames(video_id);
CREATE INDEX IF NOT EXISTS idx_claim_video_frames_claim_id ON claim_video_frames(claim_id);

-- 4. Table: claim_video_verifications
CREATE TABLE IF NOT EXISTS claim_video_verifications (
    id UUID PRIMARY KEY DEFAULT gen_random_uuid(),
    claim_id UUID UNIQUE REFERENCES claims(id) ON DELETE CASCADE,
    product_identity_assessment JSONB DEFAULT '{}'::jsonb,
    ai_detection_assessment JSONB DEFAULT '{}'::jsonb,
    video_consistency_assessment JSONB DEFAULT '{}'::jsonb,
    overall_fraud_score INTEGER DEFAULT 0,
    evidence_confidence TEXT DEFAULT 'medium',
    decision TEXT NOT NULL,
    summary TEXT,
    processing_errors TEXT[] DEFAULT '{}',
    created_at TIMESTAMPTZ NOT NULL DEFAULT now()
);

CREATE INDEX IF NOT EXISTS idx_claim_video_verifications_claim_id ON claim_video_verifications(claim_id);

-- 5. Row Level Security Policies
ALTER TABLE claim_videos ENABLE ROW LEVEL SECURITY;
ALTER TABLE claim_video_frames ENABLE ROW LEVEL SECURITY;
ALTER TABLE claim_video_verifications ENABLE ROW LEVEL SECURITY;

-- Customers can view only their own uploaded videos
DROP POLICY IF EXISTS "customers_view_own_videos" ON claim_videos;
CREATE POLICY "customers_view_own_videos" ON claim_videos
    FOR SELECT USING (
        auth.role() = 'service_role'
        OR auth.uid()::text = customer_id
        OR (public.current_user_role() IN ('agent', 'admin'))
    );

-- Customers can insert video records for their own claims
DROP POLICY IF EXISTS "customers_insert_own_videos" ON claim_videos;
CREATE POLICY "customers_insert_own_videos" ON claim_videos
    FOR INSERT WITH CHECK (
        auth.role() = 'service_role'
        OR auth.uid()::text = customer_id
    );

-- Staff and owners can view frames
DROP POLICY IF EXISTS "staff_and_owners_view_frames" ON claim_video_frames;
CREATE POLICY "staff_and_owners_view_frames" ON claim_video_frames
    FOR SELECT USING (
        auth.role() = 'service_role'
        OR public.current_user_role() IN ('agent', 'admin')
        OR EXISTS (
            SELECT 1 FROM claim_videos cv
            WHERE cv.id = claim_video_frames.video_id
            AND cv.customer_id = auth.uid()::text
        )
    );

-- Verifications viewable by staff or owning customer
DROP POLICY IF EXISTS "staff_and_owners_view_verifications" ON claim_video_verifications;
CREATE POLICY "staff_and_owners_view_verifications" ON claim_video_verifications
    FOR SELECT USING (
        auth.role() = 'service_role'
        OR public.current_user_role() IN ('agent', 'admin')
        OR EXISTS (
            SELECT 1 FROM claims c
            WHERE c.id = claim_video_verifications.claim_id
            AND (c.customer_id = auth.uid()::text OR auth.uid()::text = c.customer_id)
        )
    );

