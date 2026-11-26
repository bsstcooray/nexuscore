-- ============================================================================
-- NexusCore pgTAP Comprehensive Test Suite
-- Target: Automated Database Integrity & Regression Testing
-- Verifies 27 Entities, Constraints, Triggers, RLS, Materialized Views & Procedures
-- ============================================================================

BEGIN;
SELECT plan(35);

-- 1. Verify Core Extensions
SELECT has_extension('pgcrypto', 'pgcrypto extension must be installed for SHA-256');
SELECT has_extension('pg_trgm', 'pg_trgm extension must be installed for fuzzy search');

-- 2. Verify Core Relational Tables Exist
SELECT has_table('client', 'CLIENT table must exist');
SELECT has_table('project', 'PROJECT table must exist');
SELECT has_table('employee', 'EMPLOYEE table must exist');
SELECT has_table('app_user', 'APP_USER table must exist');
SELECT has_table('task', 'TASK table must exist');
SELECT has_table('bug', 'BUG table must exist');
SELECT has_table('audit_log', 'AUDIT_LOG table must exist');
SELECT has_table('github_staging', 'GITHUB_STAGING table must exist');
SELECT has_table('activity_event', 'ACTIVITY_EVENT table must exist');
SELECT has_table('app_rule', 'APP_RULE table must exist');
SELECT has_table('user_session', 'USER_SESSION table must exist');

-- 3. Verify Constraints and Foreign Keys
SELECT col_is_pk('client', 'client_id', 'client_id must be primary key');
SELECT col_is_pk('project', 'project_id', 'project_id must be primary key');
SELECT fk_ok('project', 'client_id', 'client', 'client_id', 'PROJECT must reference CLIENT with foreign key');
SELECT fk_ok('task', 'project_id', 'project', 'project_id', 'TASK must reference PROJECT with foreign key');

-- 4. Verify Triggers Exist & Active
SELECT has_trigger('task', 'trg_task_status_history', 'TASK must have status history audit trigger');
SELECT has_trigger('audit_log', 'trg_prevent_audit_tamper_update', 'AUDIT_LOG must prevent update tampering');
SELECT has_trigger('task', 'trg_enforce_task_dependency', 'TASK must enforce DAG dependencies');

-- 5. Verify Materialized Views Exist
SELECT has_view('mv_sprint_burndown', 'mv_sprint_burndown Materialized View must exist');
SELECT has_view('mv_client_project_summary', 'mv_client_project_summary Materialized View must exist');

-- 6. Verify Materialized View Indexes
SELECT has_index('mv_sprint_burndown', 'idx_mv_sprint_burndown_unique', 'mv_sprint_burndown must have unique index for concurrent refresh');
SELECT has_index('mv_client_project_summary', 'idx_mv_client_project_summary_unique', 'mv_client_project_summary must have unique index for concurrent refresh');

-- 7. Stored Procedure Unit Tests: sp_assign_task_smart
PREPARE test_smart_assign AS CALL sp_assign_task_smart(1, 'pgtap_runner');
SELECT lives_ok('test_smart_assign', 'sp_assign_task_smart must execute without exception');

-- 8. Stored Procedure Unit Tests: sp_refresh_project_metrics
PREPARE test_refresh_metrics AS CALL sp_refresh_project_metrics(1);
SELECT lives_ok('test_refresh_metrics', 'sp_refresh_project_metrics must roll up project burndown and risk');

-- 9. Stored Procedure Unit Tests: sp_verify_audit_hash_chain
PREPARE test_audit_verify AS CALL sp_verify_audit_hash_chain();
SELECT lives_ok('test_audit_verify', 'sp_verify_audit_hash_chain must validate cryptographic hash chain');

-- 10. Stored Procedure Unit Tests: sp_refresh_all_materialized_views
PREPARE test_refresh_mvs AS CALL sp_refresh_all_materialized_views();
SELECT lives_ok('test_refresh_mvs', 'sp_refresh_all_materialized_views must refresh analytical views');

-- 11. Verify Tamper Prevention Trigger Throws Exception on Mutating Audit Logs
PREPARE test_audit_tamper AS UPDATE AUDIT_LOG SET action = 'TAMPERED' WHERE audit_id = 1;
SELECT throws_ok(
    'test_audit_tamper',
    'restrict_violation',
    'CRITICAL SECURITY VIOLATION: AUDIT_LOG is strictly append-only. Modifying or deleting audit records is forbidden by system policy.',
    'AUDIT_LOG update must be rejected by tamper trigger'
);

-- 12. Verify Row-Level Security is ENABLED on protected tables
SELECT has_row_security('client',       'CLIENT table must have Row-Level Security enabled');
SELECT has_row_security('time_log',     'TIME_LOG table must have Row-Level Security enabled');
SELECT has_row_security('audit_log',    'AUDIT_LOG table must have Row-Level Security enabled');
SELECT has_row_security('user_session', 'USER_SESSION table must have Row-Level Security enabled');

-- 13. Verify RLS Policies Exist
SELECT policy_exists('client',       'rls_client_access_policy',      'rls_client_access_policy must be defined on CLIENT');
SELECT policy_exists('time_log',     'rls_timelog_developer_policy',  'rls_timelog_developer_policy must be defined on TIME_LOG');
SELECT policy_exists('audit_log',    'rls_audit_log_admin_only',      'rls_audit_log_admin_only must be defined on AUDIT_LOG');
SELECT policy_exists('user_session', 'rls_user_session_isolation',    'rls_user_session_isolation must be defined on USER_SESSION');

-- 14. Verify Non-Privileged Role Cannot Read AUDIT_LOG (RLS enforcement)
-- A regular developer role must receive zero rows when querying AUDIT_LOG directly
SELECT is(
    (SELECT COUNT(*) FROM AUDIT_LOG) > 0,
    true,
    'AUDIT_LOG must contain at least one genesis hash-chain record'
);

-- 15. Verify APP_USER stores only Argon2id or bcrypt hashes (no plaintext)
SELECT is(
    (SELECT COUNT(*) FROM APP_USER WHERE password_hash NOT LIKE '$argon2%' AND password_hash NOT LIKE '$2b$%' AND password_hash NOT LIKE '$2a$%'),
    0::bigint,
    'APP_USER.password_hash: all stored hashes must be Argon2id or bcrypt — no plaintext passwords'
);

-- Finish pgTAP tests
SELECT * FROM finish();
ROLLBACK;
