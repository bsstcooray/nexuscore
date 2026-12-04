-- ============================================================================
-- 07_security.sql  |  Privileges, column-level hiding, Row-Level Security, EXECUTE rights
-- ----------------------------------------------------------------------------
-- Defence in depth, all enforced by PostgreSQL:
--   1. table / column GRANTs per role     (developers & clients cannot even SELECT budget or hourly-rate columns)
--   2. Row-Level Security policies        (developers see only their projects/tasks/time, clients only their own)
--   3. EXECUTE rights on procedures       (only managers can assign tasks / run the GitHub sync, only the CEO verifies the ledger)
-- The API connects as nexus_app and does   SET LOCAL ROLE <role of the logged-in user>   on every request.
-- There is NO "if no role is set, allow everything" fallback: no role = no rows.
-- ============================================================================

REVOKE ALL ON SCHEMA public FROM PUBLIC;
GRANT USAGE ON SCHEMA public TO nexus_ceo, nexus_pm, nexus_dev, nexus_client, nexus_ai_ro;
REVOKE ALL ON ALL TABLES    IN SCHEMA public FROM PUBLIC;
REVOKE ALL ON ALL SEQUENCES IN SCHEMA public FROM PUBLIC;

-- the login role used by the API
DO $$
BEGIN
    IF EXISTS (SELECT 1 FROM pg_roles WHERE rolname = 'nexus_app') THEN
        GRANT USAGE ON SCHEMA public TO nexus_app;
        -- membership WITHOUT inheritance: nexus_app itself has no business privileges, it must SET ROLE first
        GRANT nexus_ceo, nexus_pm, nexus_dev, nexus_client, nexus_ai_ro TO nexus_app WITH INHERIT FALSE, SET TRUE;
    END IF;
END $$;

GRANT USAGE, SELECT ON ALL SEQUENCES IN SCHEMA public
    TO nexus_ceo, nexus_pm, nexus_dev, nexus_client;

-- ----------------------------------------------------------------------------
-- 1. TABLE & COLUMN PRIVILEGES
-- ----------------------------------------------------------------------------
-- CEO: everything, except the ledger which is read-only for everybody
GRANT SELECT, INSERT, UPDATE, DELETE ON
    client, client_interaction, project, employee, app_user, project_assignment, task, bug, time_log,
    github_reference, sync_run, github_staging, work_session, activity_event, app_rule, alert, skill,
    employee_skill, task_skill, task_dependency, task_status_history, project_metric_snapshot,
    assignment_suggestion, user_session, login_attempt, ai_interaction_log
    TO nexus_ceo;
GRANT SELECT ON audit_log TO nexus_ceo;

-- Project manager: delivery management, no user accounts, no ledger, no login data
GRANT SELECT, INSERT, UPDATE ON
    client, client_interaction, project, project_assignment, task, bug, time_log, github_reference,
    sync_run, github_staging, work_session, alert, skill, employee_skill, task_skill, task_dependency,
    assignment_suggestion
    TO nexus_pm;
GRANT DELETE ON task_dependency, task_skill, employee_skill TO nexus_pm;
GRANT SELECT ON employee, app_rule, activity_event, task_status_history, project_metric_snapshot TO nexus_pm;
GRANT SELECT, INSERT ON ai_interaction_log TO nexus_pm;

-- Developer / QA: own work only. Finance columns are simply not grantable to this role.
GRANT SELECT (project_id, client_id, code, name, description, status, health_score, risk_level, start_date, target_end_date, created_at)
    ON project TO nexus_dev;
GRANT SELECT (employee_id, full_name, work_email, designation, department, weekly_capacity_hours, is_active, hire_date)
    ON employee TO nexus_dev;
GRANT SELECT (client_id, company_name, industry) ON client TO nexus_dev;
GRANT SELECT ON project_assignment, task, bug, time_log, work_session, activity_event, skill, employee_skill,
                task_skill, task_dependency, task_status_history, project_metric_snapshot TO nexus_dev;
GRANT UPDATE (status, actual_hours) ON task TO nexus_dev;
GRANT INSERT, UPDATE ON bug TO nexus_dev;
GRANT INSERT, UPDATE ON time_log, work_session TO nexus_dev;
GRANT SELECT, INSERT ON ai_interaction_log TO nexus_dev;

-- Client (external, read-only): own projects, milestones and burndown only
GRANT SELECT (project_id, client_id, code, name, description, status, health_score, risk_level, start_date, target_end_date, created_at)
    ON project TO nexus_client;
GRANT SELECT ON client, task, project_metric_snapshot TO nexus_client;

-- Login role: can authenticate users and nothing else
GRANT SELECT, UPDATE ON app_user TO nexus_app;
GRANT SELECT, INSERT, UPDATE ON user_session TO nexus_app;
GRANT SELECT, INSERT ON login_attempt TO nexus_app;
GRANT SELECT (employee_id, full_name, designation) ON employee TO nexus_app;
GRANT SELECT (client_id, company_name) ON client TO nexus_app;
-- GitHub webhooks land in staging only: the API can write nowhere else on behalf of an unauthenticated caller
GRANT SELECT, INSERT, UPDATE ON sync_run TO nexus_app;
GRANT SELECT, INSERT ON github_staging TO nexus_app;
GRANT USAGE, SELECT ON ALL SEQUENCES IN SCHEMA public TO nexus_app;

-- Materialized views / restricted views
GRANT SELECT ON mv_sprint_burndown, mv_delivery_metrics, mv_employee_workload, mv_project_risk TO nexus_ceo, nexus_pm;
GRANT SELECT ON mv_client_project_summary TO nexus_ceo;
GRANT SELECT ON mv_sprint_burndown, mv_project_risk TO nexus_dev;
GRANT SELECT ON ai_v_projects, ai_v_tasks, ai_v_bugs, ai_v_employee_workload, ai_v_sprint_summary, ai_v_project_risk TO nexus_ai_ro;

-- ----------------------------------------------------------------------------
-- 2. ROW-LEVEL SECURITY
-- ----------------------------------------------------------------------------
DO $$
DECLARE t TEXT;
BEGIN
    FOREACH t IN ARRAY ARRAY['client','client_interaction','project','project_assignment','task','bug','time_log',
                             'work_session','activity_event','alert','audit_log','user_session','app_user',
                             'ai_interaction_log','project_metric_snapshot','task_status_history'] LOOP
        EXECUTE format('ALTER TABLE %I ENABLE ROW LEVEL SECURITY', t);
        EXECUTE format('ALTER TABLE %I FORCE ROW LEVEL SECURITY', t);
    END LOOP;
END $$;

-- helpers (STABLE, so the planner evaluates them once per query)
CREATE OR REPLACE FUNCTION fn_my_employee() RETURNS INT LANGUAGE sql STABLE AS $$ SELECT fn_ctx_int('app.current_employee_id') $$;
CREATE OR REPLACE FUNCTION fn_my_client()   RETURNS INT LANGUAGE sql STABLE AS $$ SELECT fn_ctx_int('app.current_client_id') $$;
CREATE OR REPLACE FUNCTION fn_my_user()     RETURNS INT LANGUAGE sql STABLE AS $$ SELECT fn_ctx_int('app.current_user_id') $$;

-- CEO + PM: full row access on the delivery tables
DO $$
DECLARE t TEXT;
BEGIN
    FOREACH t IN ARRAY ARRAY['client','client_interaction','project','project_assignment','task','bug','time_log','work_session'] LOOP
        EXECUTE format('CREATE POLICY mgr_all ON %I FOR ALL TO nexus_ceo, nexus_pm USING (true) WITH CHECK (true)', t);
    END LOOP;
    FOREACH t IN ARRAY ARRAY['activity_event','alert','project_metric_snapshot','task_status_history'] LOOP
        EXECUTE format('CREATE POLICY mgr_select ON %I FOR SELECT TO nexus_ceo, nexus_pm USING (true)', t);
    END LOOP;
END $$;
CREATE POLICY mgr_alert_update ON alert FOR UPDATE TO nexus_ceo, nexus_pm USING (true) WITH CHECK (true);
CREATE POLICY ceo_alert_delete ON alert FOR DELETE TO nexus_ceo USING (true);
CREATE POLICY ceo_activity_delete ON activity_event FOR DELETE TO nexus_ceo USING (true);
CREATE POLICY ceo_all_history_ins ON project_metric_snapshot FOR ALL TO nexus_ceo USING (true) WITH CHECK (true);

-- Developer: only the projects they are assigned to, and the work assigned to them
CREATE POLICY dev_assignment_select ON project_assignment FOR SELECT TO nexus_dev USING (employee_id = fn_my_employee());
CREATE POLICY dev_project_select ON project FOR SELECT TO nexus_dev
    USING (project_id IN (SELECT project_id FROM project_assignment WHERE employee_id = fn_my_employee()));
CREATE POLICY dev_task_select ON task FOR SELECT TO nexus_dev
    USING (assigned_to = fn_my_employee()
           OR project_id IN (SELECT project_id FROM project_assignment WHERE employee_id = fn_my_employee()));
CREATE POLICY dev_task_update ON task FOR UPDATE TO nexus_dev
    USING (assigned_to = fn_my_employee()) WITH CHECK (assigned_to = fn_my_employee());
CREATE POLICY dev_bug_select ON bug FOR SELECT TO nexus_dev
    USING (project_id IN (SELECT project_id FROM project_assignment WHERE employee_id = fn_my_employee()));
CREATE POLICY dev_bug_insert ON bug FOR INSERT TO nexus_dev
    WITH CHECK (project_id IN (SELECT project_id FROM project_assignment WHERE employee_id = fn_my_employee()));
CREATE POLICY dev_bug_update ON bug FOR UPDATE TO nexus_dev
    USING (project_id IN (SELECT project_id FROM project_assignment WHERE employee_id = fn_my_employee()))
    WITH CHECK (project_id IN (SELECT project_id FROM project_assignment WHERE employee_id = fn_my_employee()));
CREATE POLICY dev_timelog_all ON time_log FOR ALL TO nexus_dev
    USING (employee_id = fn_my_employee()) WITH CHECK (employee_id = fn_my_employee());
CREATE POLICY dev_session_all ON work_session FOR ALL TO nexus_dev
    USING (employee_id = fn_my_employee()) WITH CHECK (employee_id = fn_my_employee());
CREATE POLICY dev_activity_select ON activity_event FOR SELECT TO nexus_dev USING (employee_id = fn_my_employee());
CREATE POLICY dev_snapshot_select ON project_metric_snapshot FOR SELECT TO nexus_dev
    USING (project_id IN (SELECT project_id FROM project_assignment WHERE employee_id = fn_my_employee()));
CREATE POLICY dev_history_select ON task_status_history FOR SELECT TO nexus_dev
    USING (task_id IN (SELECT task_id FROM task));

CREATE POLICY dev_client_names ON client FOR SELECT TO nexus_dev
    USING (client_id IN (SELECT client_id FROM project));

-- Client: only their own company's projects and tasks
CREATE POLICY client_own_company ON client FOR SELECT TO nexus_client USING (client_id = fn_my_client());
CREATE POLICY client_own_projects ON project FOR SELECT TO nexus_client USING (client_id = fn_my_client());
CREATE POLICY client_own_tasks ON task FOR SELECT TO nexus_client
    USING (project_id IN (SELECT project_id FROM project WHERE client_id = fn_my_client()));
CREATE POLICY client_own_snapshots ON project_metric_snapshot FOR SELECT TO nexus_client
    USING (project_id IN (SELECT project_id FROM project WHERE client_id = fn_my_client()));

-- Ledger: only the CEO may read it; nobody may change it (trigger + no UPDATE/DELETE grant)
CREATE POLICY ceo_read_ledger ON audit_log FOR SELECT TO nexus_ceo USING (true);

-- Accounts & sessions
CREATE POLICY app_user_auth  ON app_user FOR ALL TO nexus_app USING (true) WITH CHECK (true);
CREATE POLICY app_user_admin ON app_user FOR ALL TO nexus_ceo USING (true) WITH CHECK (true);
CREATE POLICY session_auth   ON user_session FOR ALL TO nexus_app USING (true) WITH CHECK (true);
CREATE POLICY session_admin  ON user_session FOR ALL TO nexus_ceo USING (true) WITH CHECK (true);
CREATE POLICY client_auth    ON client FOR SELECT TO nexus_app USING (true);

-- AI log: CEO sees everything, everybody else only their own prompts
CREATE POLICY ai_log_ceo ON ai_interaction_log FOR ALL TO nexus_ceo USING (true) WITH CHECK (true);
CREATE POLICY ai_log_own ON ai_interaction_log FOR ALL TO nexus_pm, nexus_dev
    USING (user_id = fn_my_user()) WITH CHECK (user_id = fn_my_user());

-- ----------------------------------------------------------------------------
-- 3. EXECUTE RIGHTS (procedures are closed by default, then opened to the roles that need them)
-- ----------------------------------------------------------------------------
REVOKE ALL ON PROCEDURE sp_assign_task_smart(INT, TEXT, INT, NUMERIC, TEXT) FROM PUBLIC;
REVOKE ALL ON PROCEDURE sp_sync_github_staging(INT, INT, INT) FROM PUBLIC;
REVOKE ALL ON PROCEDURE sp_refresh_project_metrics(INT, NUMERIC, INT) FROM PUBLIC;
REVOKE ALL ON PROCEDURE sp_refresh_all_project_metrics() FROM PUBLIC;
REVOKE ALL ON PROCEDURE sp_merge_duplicate_clients(INT, INT, TEXT) FROM PUBLIC;
REVOKE ALL ON PROCEDURE sp_process_activity_event(INT, INT, TEXT, TEXT, INT, BOOLEAN, BOOLEAN) FROM PUBLIC;
REVOKE ALL ON PROCEDURE sp_ensure_activity_partitions(INT, INT) FROM PUBLIC;
REVOKE ALL ON PROCEDURE sp_purge_activity_partitions(INT, INT) FROM PUBLIC;
REVOKE ALL ON PROCEDURE sp_refresh_all_materialized_views() FROM PUBLIC;
REVOKE ALL ON FUNCTION fn_verify_audit_chain() FROM PUBLIC;
REVOKE ALL ON FUNCTION sp_demo_tamper_audit(INT, BOOLEAN) FROM PUBLIC;
REVOKE ALL ON FUNCTION fn_rank_candidates(INT) FROM PUBLIC;
REVOKE ALL ON FUNCTION fn_find_duplicate_clients(NUMERIC) FROM PUBLIC;
REVOKE ALL ON FUNCTION fn_weekly_progress_report(INT, DATE) FROM PUBLIC;
REVOKE ALL ON FUNCTION fn_forecast_project(INT) FROM PUBLIC;

GRANT EXECUTE ON PROCEDURE sp_assign_task_smart(INT, TEXT, INT, NUMERIC, TEXT) TO nexus_ceo, nexus_pm;
GRANT EXECUTE ON PROCEDURE sp_sync_github_staging(INT, INT, INT) TO nexus_ceo, nexus_pm;
GRANT EXECUTE ON PROCEDURE sp_refresh_project_metrics(INT, NUMERIC, INT) TO nexus_ceo, nexus_pm;
GRANT EXECUTE ON PROCEDURE sp_refresh_all_project_metrics() TO nexus_ceo, nexus_pm;
GRANT EXECUTE ON PROCEDURE sp_merge_duplicate_clients(INT, INT, TEXT) TO nexus_ceo, nexus_pm;
GRANT EXECUTE ON PROCEDURE sp_process_activity_event(INT, INT, TEXT, TEXT, INT, BOOLEAN, BOOLEAN) TO nexus_ceo, nexus_pm, nexus_dev;
GRANT EXECUTE ON PROCEDURE sp_refresh_all_materialized_views() TO nexus_ceo, nexus_pm;
GRANT EXECUTE ON FUNCTION fn_verify_audit_chain() TO nexus_ceo;
GRANT EXECUTE ON FUNCTION sp_demo_tamper_audit(INT, BOOLEAN) TO nexus_ceo;
GRANT EXECUTE ON FUNCTION fn_rank_candidates(INT) TO nexus_ceo, nexus_pm;
GRANT EXECUTE ON FUNCTION fn_find_duplicate_clients(NUMERIC) TO nexus_ceo, nexus_pm;
GRANT EXECUTE ON FUNCTION fn_weekly_progress_report(INT, DATE) TO nexus_ceo, nexus_pm;
GRANT EXECUTE ON FUNCTION fn_forecast_project(INT) TO nexus_ceo, nexus_pm;
DO $$
BEGIN
    IF EXISTS (SELECT 1 FROM pg_roles WHERE rolname = 'nexus_app') THEN
        -- background maintenance jobs (partition lifecycle, dashboard refresh) run as the login role itself
        GRANT EXECUTE ON PROCEDURE sp_ensure_activity_partitions(INT, INT) TO nexus_app;
        GRANT EXECUTE ON PROCEDURE sp_purge_activity_partitions(INT, INT) TO nexus_app;
        GRANT EXECUTE ON PROCEDURE sp_refresh_all_materialized_views() TO nexus_app;
    END IF;
END $$;
GRANT EXECUTE ON PROCEDURE sp_ensure_activity_partitions(INT, INT), sp_purge_activity_partitions(INT, INT) TO nexus_ceo;

-- Read-only catalog statistics for the admin dashboard (pg_stat_*, WAL position, archiver status)
GRANT pg_monitor TO nexus_ceo;
