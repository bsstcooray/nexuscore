-- ============================================================================
-- 00_extensions_roles.sql  |  Extensions + PostgreSQL ROLE hierarchy
-- ----------------------------------------------------------------------------
-- The API maps every authenticated user to one of these NOLOGIN group roles with
--   SET LOCAL ROLE <group role>
-- so PostgreSQL itself (not the Python code) decides what each person may see.
--
--   nexus_ceo     -> Administrator / CEO         (everything incl. audit + finance)
--   nexus_pm      -> Project Manager             (projects, sprints, GitHub sync, alerts)
--   nexus_dev     -> Developer / QA Engineer     (own tasks, own time, own sessions)
--   nexus_client  -> Client (read-only)          (own projects, milestones, burndown)
--   nexus_ai_ro   -> Gemini AI agent             (SELECT on ai_v_* views only)
--   nexus_app     -> the single LOGIN role the API connects with (created by setup)
-- ============================================================================

CREATE EXTENSION IF NOT EXISTS pgcrypto;   -- digest() for the audit hash chain, crypt/gen_random_bytes
CREATE EXTENSION IF NOT EXISTS pg_trgm;    -- fuzzy duplicate-client detection + fast LIKE search

DO $$
DECLARE r TEXT;
BEGIN
    FOREACH r IN ARRAY ARRAY['nexus_ceo', 'nexus_pm', 'nexus_dev', 'nexus_client', 'nexus_ai_ro'] LOOP
        IF NOT EXISTS (SELECT 1 FROM pg_roles WHERE rolname = r) THEN
            EXECUTE format('CREATE ROLE %I NOLOGIN', r);
        END IF;
    END LOOP;
END $$;
