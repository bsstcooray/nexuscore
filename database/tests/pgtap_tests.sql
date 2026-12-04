-- ============================================================================
-- pgTAP database test-suite (objective 2-5, 10-12 of the proposal)
--   python database/setup_db.py --reset --seed        # build a database first
--   psql "$ADMIN_DATABASE_URL" -f database/tests/pgtap_tests.sql
--   (or:  pg_prove -d nexuscore database/tests/pgtap_tests.sql)
-- Everything runs inside a transaction that is rolled back: the database is left unchanged.
-- ============================================================================
\set ON_ERROR_STOP off
BEGIN;
CREATE EXTENSION IF NOT EXISTS pgtap;
SELECT plan(57);

-- ---------------------------------------------------------------- structure
SELECT is((SELECT COUNT(*)::INT FROM pg_class c WHERE c.relnamespace = 'public'::regnamespace AND c.relkind IN ('r','p') AND NOT c.relispartition), 27, '27 entities exist');
SELECT has_table('audit_log'); SELECT has_table('github_staging'); SELECT has_table('activity_event');
SELECT is((SELECT relkind::TEXT FROM pg_class WHERE oid = 'activity_event'::regclass), 'p', 'ACTIVITY_EVENT is partitioned');
SELECT cmp_ok((SELECT COUNT(*)::INT FROM pg_inherits WHERE inhparent = 'activity_event'::regclass), '>=', 5, 'monthly partitions + default exist');
SELECT col_is_pk('client', 'client_id'); SELECT col_is_pk('task', 'task_id');
SELECT col_is_fk('task', 'project_id'); SELECT col_is_fk('bug', 'project_id');
SELECT col_is_unique('app_user', 'username'); SELECT col_is_unique('bug', 'github_issue_id');
SELECT has_column('bug', 'resolution_notes'); SELECT has_column('app_user', 'client_id');
SELECT col_has_check('task', 'estimated_hours', 'estimated_hours has a CHECK');
SELECT is((SELECT COUNT(*)::INT FROM pg_type WHERE typname IN ('task_status_enum','bug_severity_enum','app_user_role_enum')), 3, 'ENUM types exist');

-- ---------------------------------------------------------------- triggers / procedures exist
SELECT has_trigger('task', 'trg_task_status_history'); SELECT has_trigger('task', 'trg_task_dependency_guard');
SELECT has_trigger('task', 'trg_workload_limit'); SELECT has_trigger('task_dependency', 'trg_dependency_cycle_guard');
SELECT has_trigger('time_log', 'trg_timelog_rollup'); SELECT has_trigger('client', 'trg_client_duplicate_guard');
SELECT has_trigger('activity_event', 'trg_activity_alert'); SELECT has_trigger('alert', 'trg_alert_notify');
SELECT has_trigger('audit_log', 'trg_audit_immutable_row'); SELECT has_trigger('task', 'trg_audit_task');
SELECT has_function('sp_assign_task_smart'); SELECT has_function('sp_sync_github_staging'); SELECT has_function('sp_merge_duplicate_clients');
SELECT has_function('fn_rank_candidates'); SELECT has_function('fn_verify_audit_chain');
SELECT cmp_ok((SELECT COUNT(*)::INT FROM pg_proc p WHERE pronamespace = 'public'::regnamespace AND prokind = 'p'), '>=', 6, 'at least 6 stored procedures');
SELECT cmp_ok((SELECT COUNT(DISTINCT tgname)::INT FROM pg_trigger WHERE NOT tgisinternal AND tgrelid::regclass::TEXT NOT LIKE 'activity_event_%'), '>=', 6, 'at least 6 triggers');

-- ---------------------------------------------------------------- audit chain
SELECT ok((SELECT is_chain_healthy FROM fn_verify_audit_chain()), 'seeded audit chain verifies');
SELECT throws_ok($$UPDATE audit_log SET action = 'DELETE' WHERE audit_id = 1$$, '23001', NULL, 'ledger rows cannot be updated');
SELECT throws_ok($$DELETE FROM audit_log WHERE audit_id = 1$$, '23001', NULL, 'ledger rows cannot be deleted');
SELECT throws_ok($$TRUNCATE audit_log$$, '23001', NULL, 'ledger cannot be truncated');
SELECT set_config('app.demo_tools', 'on', true);
SELECT is(sp_demo_tamper_audit(5), 'tampered', 'demo tamper edits one record');
SELECT is((SELECT is_chain_healthy FROM fn_verify_audit_chain()), FALSE, 'tampering is detected');
SELECT is((SELECT broken_audit_ids FROM fn_verify_audit_chain()), ARRAY[5], 'the exact tampered record is identified');

-- ---------------------------------------------------------------- business rules
SELECT throws_ok($$INSERT INTO client (company_name, industry, contact_email) VALUES ('CarePlus Telehealth Systems Ltd', 'x', 'dup@x.test')$$, '23505', NULL, 'near-duplicate client rejected');
SELECT throws_ok($$INSERT INTO task_dependency (task_id, depends_on_task_id) VALUES (1, 2)$$, '23514', NULL, 'dependency cycle rejected');
SELECT throws_ok($$UPDATE task SET status = 'completed' WHERE task_id = 6$$, '23514', NULL, 'task cannot finish before its prerequisite');
SELECT throws_ok($$UPDATE task SET estimated_hours = 500 WHERE task_id = 2$$, '23514', NULL, 'workload limit enforced');
SELECT throws_ok($$INSERT INTO project_assignment (project_id, employee_id, allocation_percentage) VALUES (3, 2, 50)$$, '23514', NULL, 'allocation above 100% rejected');
SELECT is((SELECT COUNT(*)::INT FROM task_status_history WHERE task_id = 1), 2, 'status history written by trigger');

-- ---------------------------------------------------------------- procedures
SELECT lives_ok($$CALL sp_assign_task_smart(7, 'pgtap', NULL::int, NULL::numeric, NULL::text)$$, 'smart assignment procedure runs');
SELECT isnt((SELECT assigned_to FROM task WHERE task_id = 7), NULL, 'the task now has an owner');
CREATE TEMP TABLE pgtap_owner AS SELECT assigned_to FROM task WHERE task_id = 7;
SELECT lives_ok($$CALL sp_assign_task_smart(7, 'pgtap', NULL::int, NULL::numeric, NULL::text)$$, 'second allocation does not fail');
SELECT is((SELECT assigned_to FROM task WHERE task_id = 7), (SELECT assigned_to FROM pgtap_owner), 'second allocation does not change the owner');
SELECT is((SELECT rank FROM fn_rank_candidates(7) ORDER BY rank LIMIT 1), 1, 'ranking starts at 1');
SELECT cmp_ok((SELECT COUNT(*)::INT FROM fn_find_duplicate_clients(0.6)), '>=', 1, 'duplicate detection finds the seeded pair');

-- ---------------------------------------------------------------- security
SELECT is((SELECT relrowsecurity FROM pg_class WHERE oid = 'task'::regclass), TRUE, 'RLS enabled on TASK');
SELECT cmp_ok((SELECT COUNT(*)::INT FROM pg_policies WHERE schemaname = 'public'), '>=', 30, 'RLS policies present');
SELECT set_config('app.current_employee_id', '3', true);
SET LOCAL ROLE nexus_dev;
SELECT throws_ok($$SELECT budget_allocated FROM project$$, '42501', NULL, 'developer role cannot read budget columns');
SELECT throws_ok($$SELECT * FROM audit_log$$, '42501', NULL, 'developer role cannot read the ledger');
SELECT is((SELECT COUNT(DISTINCT employee_id)::INT FROM time_log), 1, 'developer sees only own time logs (RLS)');
RESET ROLE;

SELECT * FROM finish();
ROLLBACK;
