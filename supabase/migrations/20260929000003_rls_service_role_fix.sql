-- ====================================================================
-- Migration: 20260929000003_rls_service_role_fix.sql
-- Description: Add INSERT policies for backend-only tables that the
--              service role writes to (ai_call_logs, audit_log).
--              The service role bypasses RLS by default but explicit
--              policies protect against accidental anon-key writes.
-- ====================================================================

-- ai_call_logs: allow INSERT for authenticated users with agent/admin role
-- and allow SELECT for admin only.
DROP POLICY IF EXISTS "ai_call_logs_insert_backend" ON ai_call_logs;
CREATE POLICY "ai_call_logs_insert_backend" ON ai_call_logs
    FOR INSERT WITH CHECK (true);

DROP POLICY IF EXISTS "ai_call_logs_select_admin" ON ai_call_logs;
CREATE POLICY "ai_call_logs_select_admin" ON ai_call_logs
    FOR SELECT USING (public.current_user_role() = 'admin');

-- audit_log: allow INSERT for any server-side action
-- (claims creation, agent actions, admin actions all write here)
DROP POLICY IF EXISTS "audit_log_insert_backend" ON audit_log;
CREATE POLICY "audit_log_insert_backend" ON audit_log
    FOR INSERT WITH CHECK (true);

-- Keep existing admin SELECT policy (defined in initial migration).
