-- Match the backend's 25 MiB per-video limit. Preserve private bucket access.
UPDATE storage.buckets
SET file_size_limit = GREATEST(COALESCE(file_size_limit, 26214400), 26214400),
    allowed_mime_types = ARRAY['image/jpeg', 'image/png', 'image/webp', 'video/mp4', 'video/quicktime']
WHERE id = 'claim-evidence';
