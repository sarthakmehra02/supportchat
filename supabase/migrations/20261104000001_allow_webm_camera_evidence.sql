-- Browser camera recordings commonly use WebM in Chromium-based browsers.
-- Keep all existing claim-evidence MIME types and add WebM for direct capture.
UPDATE storage.buckets
SET allowed_mime_types = CASE
    WHEN allowed_mime_types IS NULL THEN ARRAY['video/webm']::text[]
    WHEN 'video/webm' = ANY(allowed_mime_types) THEN allowed_mime_types
    ELSE array_append(allowed_mime_types, 'video/webm')
END
WHERE id = 'claim-evidence';
