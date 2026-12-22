-- =====================================================================
-- PhishGuard Backend v4.6 — Postgres Row Level Security (RLS) setup
-- =====================================================================
-- WHAT THIS DOES
--   Creates a restricted database role (phishguard_app) that the
--   backend uses ONLY for user-scoped operations (scan token
--   deduction, payment orders, plan downgrade) when DATABASE_URL_APP
--   is set. RLS policies then make Postgres itself refuse to show or
--   change another user's rows, even if app code has a bug. Auth,
--   sessions, admin and migrations keep using the service
--   DATABASE_URL role.
--
-- HOW TO RUN (once, in the Neon SQL editor, as the database owner)
--   1. Replace CHANGE_ME_IN_NEON_ONLY below with a long random
--      password you invent. Do this ONLY inside Neon — never commit
--      the real password to GitHub or paste it in chat.
--   2. Run this whole file. It is idempotent: running it again is
--      safe (role creation is guarded, grants/policies re-apply).
--   3. Build DATABASE_URL_APP from your Neon connection string with
--      username phishguard_app and that password, and set it in
--      Render Environment variables (next to DATABASE_URL).
--   4. Restart/redeploy, then check GET /health: "rls_mode" must
--      read "database". Test: log in, scan once, list orders.
--
-- BEFORE YOU ENABLE IT — service role must bypass RLS
--   The service role (DATABASE_URL) runs auth/admin/migrations and
--   must see ALL rows. Check it in Neon:
--       SELECT rolname, rolbypassrls FROM pg_roles
--       WHERE rolname = current_user;
--   Neon's owner role normally has BYPASSRLS. If rolbypassrls is
--   false for your service role, fix it as the owner:
--       ALTER ROLE <your_service_role> BYPASSRLS;
--   (Replace <your_service_role> with the real role name. Without
--   this, FORCE ROW LEVEL SECURITY below would also restrict the
--   service role and login/admin would break.)
--
-- ROLLBACK (instant, no data loss)
--   Remove DATABASE_URL_APP from Render Environment and restart.
--   The backend falls back to app-level scoping immediately; the
--   role/policies below can stay in place harmlessly. To remove
--   them entirely later: DROP POLICY ... on each table, then
--   ALTER TABLE ... DISABLE ROW LEVEL SECURITY, then DROP ROLE
--   phishguard_app.
--
-- NOTE: admin_audit_log, auth_tokens and email_codes (v4.7)
-- deliberately get NO grant
-- for phishguard_app — user-scoped code never touches them.
-- =====================================================================

-- 1. Restricted role (created only if it does not exist yet).
DO $$
BEGIN
    IF NOT EXISTS (SELECT 1 FROM pg_roles WHERE rolname = 'phishguard_app') THEN
        CREATE ROLE phishguard_app
            LOGIN
            PASSWORD 'CHANGE_ME_IN_NEON_ONLY'
            NOSUPERUSER NOCREATEDB NOCREATEROLE NOBYPASSRLS;
    END IF;
END
$$;

-- If the role already existed from an earlier run, make sure it
-- still cannot bypass RLS or gain extra powers.
ALTER ROLE phishguard_app NOSUPERUSER NOCREATEDB NOCREATEROLE NOBYPASSRLS;

-- 2. Least-privilege grants: exactly what user-scoped code does.
--    users: read own row, update token balance / plan (no INSERT,
--    no DELETE — signup/admin stay on the service role).
GRANT SELECT, UPDATE ON users TO phishguard_app;
--    payments: create/list/submit own orders.
GRANT SELECT, INSERT, UPDATE ON payments TO phishguard_app;
--    usage: scan counter upsert.
GRANT SELECT, INSERT, UPDATE ON usage TO phishguard_app;
--    sessions: read-only (not used by app-role code today; granted
--    so a future scoped session check needs no new setup).
GRANT SELECT ON sessions TO phishguard_app;
--    Sequences for the SERIAL ids the app role inserts into.
GRANT USAGE, SELECT ON ALL SEQUENCES IN SCHEMA public TO phishguard_app;
--    No grants on admin_audit_log, auth_tokens or email_codes.

-- 3. Enable + force RLS. FORCE means even the table owner is
--    subject to policies unless its role has BYPASSRLS (the service
--    role check in the header) — phishguard_app has NOBYPASSRLS.
ALTER TABLE users    ENABLE ROW LEVEL SECURITY;
ALTER TABLE users    FORCE  ROW LEVEL SECURITY;
ALTER TABLE sessions ENABLE ROW LEVEL SECURITY;
ALTER TABLE sessions FORCE  ROW LEVEL SECURITY;
ALTER TABLE usage    ENABLE ROW LEVEL SECURITY;
ALTER TABLE usage    FORCE  ROW LEVEL SECURITY;
ALTER TABLE payments ENABLE ROW LEVEL SECURITY;
ALTER TABLE payments FORCE  ROW LEVEL SECURITY;

-- 4. Policies: a row is visible/writable only when it belongs to
--    the user id the backend put in the app.user_id session setting
--    (db.py get_app_connection). NULLIF(...,'') makes a missing
--    setting match NO rows instead of erroring or matching all.
DROP POLICY IF EXISTS phishguard_app_own_row ON users;
CREATE POLICY phishguard_app_own_row ON users
    FOR ALL TO phishguard_app
    USING      (id = NULLIF(current_setting('app.user_id', true), '')::bigint)
    WITH CHECK (id = NULLIF(current_setting('app.user_id', true), '')::bigint);

DROP POLICY IF EXISTS phishguard_app_own_rows ON sessions;
CREATE POLICY phishguard_app_own_rows ON sessions
    FOR ALL TO phishguard_app
    USING      (user_id = NULLIF(current_setting('app.user_id', true), '')::bigint)
    WITH CHECK (user_id = NULLIF(current_setting('app.user_id', true), '')::bigint);

DROP POLICY IF EXISTS phishguard_app_own_rows ON usage;
CREATE POLICY phishguard_app_own_rows ON usage
    FOR ALL TO phishguard_app
    USING      (user_id = NULLIF(current_setting('app.user_id', true), '')::bigint)
    WITH CHECK (user_id = NULLIF(current_setting('app.user_id', true), '')::bigint);

DROP POLICY IF EXISTS phishguard_app_own_rows ON payments;
CREATE POLICY phishguard_app_own_rows ON payments
    FOR ALL TO phishguard_app
    USING      (user_id = NULLIF(current_setting('app.user_id', true), '')::bigint)
    WITH CHECK (user_id = NULLIF(current_setting('app.user_id', true), '')::bigint);

-- 5. Quick self-check queries (run manually in Neon if you want):
--    SELECT rolname, rolbypassrls FROM pg_roles
--    WHERE rolname IN ('phishguard_app', current_user);
--    -- phishguard_app must show rolbypassrls = false.
--    SELECT tablename, rowsecurity, forcerowsecurity
--    FROM pg_tables
--    WHERE tablename IN ('users', 'sessions', 'usage', 'payments');
--    -- all four must show true / true.
