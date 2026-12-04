-- ============================================================================
-- 06_indexes.sql  |  Indexing strategy (every index exists for a named query)
-- ============================================================================

-- B-tree on foreign keys: joins + cascades
CREATE INDEX idx_project_client            ON project (client_id);
CREATE INDEX idx_task_project_sprint       ON task (project_id, sprint_number);
CREATE INDEX idx_task_assigned             ON task (assigned_to);
CREATE INDEX idx_bug_project               ON bug (project_id);
CREATE INDEX idx_bug_assigned              ON bug (assigned_to);
CREATE INDEX idx_timelog_employee_date     ON time_log (employee_id, logged_date);
CREATE INDEX idx_timelog_task              ON time_log (task_id);
CREATE INDEX idx_work_session_employee     ON work_session (employee_id, start_time DESC);
CREATE INDEX idx_project_assignment_emp    ON project_assignment (employee_id);
CREATE INDEX idx_client_interaction_client ON client_interaction (client_id, interaction_date DESC);
CREATE INDEX idx_task_history_task         ON task_status_history (task_id, changed_at);
CREATE INDEX idx_task_dependency_dep       ON task_dependency (depends_on_task_id);
CREATE INDEX idx_user_session_user         ON user_session (user_id) WHERE NOT is_revoked;
CREATE INDEX idx_login_attempt_user_time   ON login_attempt (username, attempted_at DESC);
CREATE INDEX idx_audit_table_record        ON audit_log (table_name, record_id);
CREATE INDEX idx_activity_session_time     ON activity_event (session_id, event_timestamp);

-- Partial indexes: the "working set" is small compared with history
CREATE INDEX idx_task_open_by_assignee ON task (assigned_to, deadline) WHERE status IN ('todo', 'in_progress', 'review');
CREATE INDEX idx_bug_open_triage       ON bug (project_id, severity)   WHERE status NOT IN ('resolved', 'closed');
CREATE INDEX idx_alert_active          ON alert (created_at DESC)      WHERE status = 'active';
CREATE INDEX idx_staging_pending       ON github_staging (run_id)      WHERE staging_status = 'pending';

-- GIN on JSONB: payload / audit search
CREATE INDEX idx_staging_payload_gin ON github_staging USING gin (raw_payload jsonb_path_ops);
CREATE INDEX idx_audit_new_data_gin  ON audit_log      USING gin (new_data jsonb_path_ops);

-- Trigram GIN: fuzzy / substring search (client search, global search, duplicate detection)
CREATE INDEX idx_client_name_trgm      ON client   USING gin (company_name gin_trgm_ops);
CREATE INDEX idx_client_norm_trgm      ON client   USING gin (fn_normalize_company(company_name) gin_trgm_ops);
CREATE INDEX idx_task_title_trgm       ON task     USING gin (title gin_trgm_ops);
CREATE INDEX idx_bug_title_trgm        ON bug      USING gin (title gin_trgm_ops);
CREATE INDEX idx_employee_name_trgm    ON employee USING gin (full_name gin_trgm_ops);
CREATE INDEX idx_project_name_trgm     ON project  USING gin (name gin_trgm_ops);

-- BRIN: tiny indexes for huge append-only, time-ordered tables
CREATE INDEX idx_audit_changed_brin    ON audit_log      USING brin (changed_at);
CREATE INDEX idx_activity_time_brin    ON activity_event USING brin (event_timestamp);
