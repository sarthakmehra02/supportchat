-- Repair AI telemetry writes.
--
-- The backend writes through Supabase's service-role client. Service-role
-- requests bypass RLS, but this policy also makes the insert behavior explicit
-- for environments where the backend key is presented as an authenticated
-- database role. Reads remain restricted to administrators.

ALTER TABLE public.ai_call_logs ENABLE ROW LEVEL SECURITY;

DROP POLICY IF EXISTS "ai_call_logs_insert_backend" ON public.ai_call_logs;
CREATE POLICY "ai_call_logs_insert_backend"
    ON public.ai_call_logs
    FOR INSERT
    WITH CHECK (true);

DROP POLICY IF EXISTS "ai_call_logs_select_admin" ON public.ai_call_logs;
CREATE POLICY "ai_call_logs_select_admin"
    ON public.ai_call_logs
    FOR SELECT
    USING (public.current_user_role() = 'admin');

GRANT INSERT ON TABLE public.ai_call_logs TO service_role;
GRANT SELECT ON TABLE public.ai_call_logs TO service_role;
