-- ====================================================================
-- Migration: 20260929000002_storage_setup.sql
-- Description: Setup storage buckets and RLS for product-images and claim-evidence
-- ====================================================================

-- 1. Create Storage Buckets if they don't exist
INSERT INTO storage.buckets (id, name, public, file_size_limit, allowed_mime_types)
VALUES 
    ('product-images', 'product-images', true, 10485760, ARRAY['image/jpeg', 'image/png', 'image/webp']),
    ('claim-evidence', 'claim-evidence', false, 10485760, ARRAY['image/jpeg', 'image/png', 'image/webp'])
ON CONFLICT (id) DO UPDATE
SET public = EXCLUDED.public,
    file_size_limit = EXCLUDED.file_size_limit,
    allowed_mime_types = EXCLUDED.allowed_mime_types;

-- 2. Storage Policies for product-images (Public read, admin write)
DROP POLICY IF EXISTS "product_images_public_read" ON storage.objects;
CREATE POLICY "product_images_public_read" ON storage.objects
    FOR SELECT USING (bucket_id = 'product-images');

DROP POLICY IF EXISTS "product_images_admin_insert" ON storage.objects;
CREATE POLICY "product_images_admin_insert" ON storage.objects
    FOR INSERT WITH CHECK (
        bucket_id = 'product-images' 
        AND (auth.role() = 'service_role' OR public.current_user_role() = 'admin')
    );

DROP POLICY IF EXISTS "product_images_admin_delete" ON storage.objects;
CREATE POLICY "product_images_admin_delete" ON storage.objects
    FOR DELETE USING (
        bucket_id = 'product-images'
        AND (auth.role() = 'service_role' OR public.current_user_role() = 'admin')
    );

-- 3. Storage Policies for claim-evidence (Authenticated customers write own folder, staff read)
DROP POLICY IF EXISTS "claim_evidence_customer_upload" ON storage.objects;
CREATE POLICY "claim_evidence_customer_upload" ON storage.objects
    FOR INSERT WITH CHECK (
        bucket_id = 'claim-evidence'
        AND (auth.role() = 'service_role' OR auth.uid()::text = (storage.foldername(name))[1])
    );

DROP POLICY IF EXISTS "claim_evidence_staff_or_owner_read" ON storage.objects;
CREATE POLICY "claim_evidence_staff_or_owner_read" ON storage.objects
    FOR SELECT USING (
        bucket_id = 'claim-evidence'
        AND (
            auth.role() = 'service_role'
            OR public.current_user_role() IN ('agent', 'admin')
            OR auth.uid()::text = (storage.foldername(name))[1]
        )
    );
