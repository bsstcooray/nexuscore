-- ============================================================================
-- 04_procedures.sql  |  Stored procedures & functions (business logic inside the database)
-- ----------------------------------------------------------------------------
--  fn_rank_candidates          transparent assignment scoring (skill 50% / capacity 30% / deadline 20%)
--  sp_assign_task_smart        ACID assignment with SELECT ... FOR UPDATE (no double allocation)
--  sp_sync_github_staging      validate staged GitHub issues + upsert BUG + GITHUB_REFERENCE, one transaction
--  sp_refresh_project_metrics  burndown, cycle time, risk score -> snapshot + project health
--  sp_refresh_all_project_metrics, sp_refresh_all_materialized_views
--  fn_find_duplicate_clients / sp_merge_duplicate_clients   fuzzy duplicate detection + atomic merge
--  sp_process_activity_event   classify a desktop-agent heartbeat, store it, update the session
--  fn_weekly_progress_report   the weekly client report in one query (was 3-4 hours by hand)
--  fn_forecast_project         SQL completion-date forecast
--  sp_ensure_activity_partitions / sp_purge_activity_partitions    partition lifecycle + PDPA retention
-- ============================================================================

CREATE OR REPLACE FUNCTION fn_ctx_int(p_key TEXT) RETURNS INT
LANGUAGE sql STABLE
AS $$ SELECT NULLIF(current_setting(p_key, true), '')::INT $$;

CREATE OR REPLACE FUNCTION fn_ctx_role() RETURNS TEXT
LANGUAGE sql STABLE
AS $$ SELECT NULLIF(current_setting('app.current_role', true), '') $$;

-- ----------------------------------------------------------------------------
-- Partition lifecycle for ACTIVITY_EVENT (monthly range partitions)
-- ----------------------------------------------------------------------------
CREATE OR REPLACE PROCEDURE sp_ensure_activity_partitions(p_months_back INT DEFAULT 1, p_months_ahead INT DEFAULT 3)
LANGUAGE plpgsql
SECURITY DEFINER
SET search_path = public, pg_temp
AS $$
DECLARE
    v_month DATE;
    v_part  TEXT;
BEGIN
    FOR i IN -p_months_back .. p_months_ahead LOOP
        v_month := (date_trunc('month', now() AT TIME ZONE 'UTC') + make_interval(months => i))::DATE;
        v_part  := 'activity_event_' || to_char(v_month, 'YYYY_MM');
        IF to_regclass('public.' || v_part) IS NULL THEN
            BEGIN
                EXECUTE format(
                    'CREATE TABLE public.%I PARTITION OF public.activity_event FOR VALUES FROM (%L) TO (%L)',
                    v_part,
                    v_month::TEXT || ' 00:00:00+00',
                    (v_month + INTERVAL '1 month')::DATE::TEXT || ' 00:00:00+00');
            EXCEPTION WHEN check_violation THEN
                RAISE NOTICE 'Partition % skipped: rows already sit in the default partition for that range.', v_part;
            END;
        END IF;
    END LOOP;
END $$;

-- PDPA 2022 retention: monitoring data is dropped by detaching whole partitions (instant, no DELETE bloat).
CREATE OR REPLACE PROCEDURE sp_purge_activity_partitions(p_retention_months INT DEFAULT 6, INOUT p_dropped INT DEFAULT 0)
LANGUAGE plpgsql
SECURITY DEFINER
SET search_path = public, pg_temp
AS $$
DECLARE
    v_cutoff DATE := (date_trunc('month', now() AT TIME ZONE 'UTC') - make_interval(months => p_retention_months))::DATE;
    r RECORD;
BEGIN
    p_dropped := 0;
    FOR r IN
        SELECT c.relname
          FROM pg_inherits i
          JOIN pg_class c ON c.oid = i.inhrelid
          JOIN pg_class p ON p.oid = i.inhparent
         WHERE p.relname = 'activity_event' AND c.relname ~ '^activity_event_[0-9]{4}_[0-9]{2}$'
    LOOP
        IF to_date(substr(r.relname, 16), 'YYYY_MM') < v_cutoff THEN
            EXECUTE format('DROP TABLE public.%I', r.relname);
            p_dropped := p_dropped + 1;
        END IF;
    END LOOP;
END $$;

-- ----------------------------------------------------------------------------
-- Smart assignment: transparent scoring function
--   total = 0.50 * skill fit + 0.30 * free capacity + 0.20 * deadline fit
-- ----------------------------------------------------------------------------
CREATE OR REPLACE FUNCTION fn_rank_candidates(p_task_id INT)
RETURNS TABLE (
    employee_id      INT,
    full_name        TEXT,
    designation      TEXT,
    department       TEXT,
    allocated_hours  NUMERIC,
    weekly_capacity  NUMERIC,
    skill_score      NUMERIC,
    capacity_score   NUMERIC,
    deadline_score   NUMERIC,
    total_score      NUMERIC,
    top_skill        TEXT,
    rank             INT
)
LANGUAGE sql STABLE
AS $$
    WITH t AS (
        SELECT task_id, estimated_hours, deadline FROM task WHERE task_id = p_task_id
    ),
    req AS (
        SELECT skill_id, required_level FROM task_skill WHERE task_id = p_task_id
    ),
    cand AS (
        SELECT e.employee_id, e.full_name, e.designation, e.department, e.weekly_capacity_hours,
               COALESCE((SELECT SUM(x.estimated_hours) FROM task x
                          WHERE x.assigned_to = e.employee_id
                            AND x.status IN ('todo', 'in_progress', 'review')
                            AND x.task_id <> p_task_id), 0) AS allocated
          FROM employee e
         WHERE e.is_active AND e.department IN ('engineering', 'qa', 'devops')
    ),
    scored AS (
        SELECT c.*,
               CASE
                   WHEN EXISTS (SELECT 1 FROM req) THEN
                        100.0 * COALESCE((
                            SELECT AVG(LEAST(1.0, COALESCE(es.proficiency_level, 0)::NUMERIC / r.required_level))
                              FROM req r
                              LEFT JOIN employee_skill es ON es.skill_id = r.skill_id AND es.employee_id = c.employee_id), 0)
                   ELSE LEAST(100.0, 40.0 + 12.0 * (SELECT COUNT(*) FROM employee_skill es WHERE es.employee_id = c.employee_id))
               END AS skill_score,
               GREATEST(0.0, 100.0 - c.allocated / NULLIF(c.weekly_capacity_hours * 2, 0) * 100.0) AS capacity_score,
               100.0 * LEAST(1.0, GREATEST(0.0,
                   (c.weekly_capacity_hours * GREATEST(extract(epoch FROM (t.deadline - now())) / 86400.0, 0) / 7.0 - c.allocated)
                   / NULLIF(t.estimated_hours, 0))) AS deadline_score
          FROM cand c CROSS JOIN t
    )
    SELECT s.employee_id,
           s.full_name::TEXT, s.designation::TEXT, s.department::TEXT,
           round(s.allocated, 1),
           s.weekly_capacity_hours::NUMERIC,
           round(s.skill_score, 1),
           round(s.capacity_score, 1),
           round(s.deadline_score, 1),
           round(0.50 * s.skill_score + 0.30 * s.capacity_score + 0.20 * s.deadline_score, 1) AS total_score,
           COALESCE((SELECT sk.name FROM employee_skill es JOIN skill sk ON sk.skill_id = es.skill_id
                      WHERE es.employee_id = s.employee_id
                      ORDER BY es.proficiency_level DESC, sk.name LIMIT 1), s.designation)::TEXT,
           (ROW_NUMBER() OVER (ORDER BY 0.50 * s.skill_score + 0.30 * s.capacity_score + 0.20 * s.deadline_score DESC, s.employee_id))::INT
      FROM scored s
     ORDER BY 12;
$$;

-- ----------------------------------------------------------------------------
-- ACID task allocation. The task row and the whole candidate pool are locked
-- (always in employee_id order, so concurrent managers queue up instead of deadlocking),
-- the ranking is computed AFTER the locks are held, so it always sees the latest workload.
-- ----------------------------------------------------------------------------
CREATE OR REPLACE PROCEDURE sp_assign_task_smart(
    p_task_id INT,
    p_assigned_by TEXT,
    INOUT p_assigned_employee_id INT DEFAULT NULL,
    INOUT p_match_score NUMERIC DEFAULT NULL,
    INOUT p_status_message TEXT DEFAULT NULL
)
LANGUAGE plpgsql
SECURITY DEFINER
SET search_path = public, pg_temp
AS $$
DECLARE
    v_task task%ROWTYPE;
    v_best RECORD;
BEGIN
    PERFORM set_config('app.current_username', COALESCE(p_assigned_by, fn_actor()), true);

    SELECT * INTO v_task FROM task WHERE task_id = p_task_id FOR UPDATE;
    IF NOT FOUND THEN
        RAISE EXCEPTION 'TASK_NOT_FOUND: task #% does not exist.', p_task_id USING ERRCODE = 'no_data_found';
    END IF;

    IF v_task.assigned_to IS NOT NULL THEN
        p_assigned_employee_id := v_task.assigned_to;
        p_status_message := format('ALREADY_ASSIGNED: task #%s is already allocated to employee #%s.', p_task_id, v_task.assigned_to);
        RETURN;
    END IF;

    PERFORM 1 FROM employee
     WHERE is_active AND department IN ('engineering', 'qa', 'devops')
     ORDER BY employee_id
       FOR UPDATE;

    SELECT * INTO v_best FROM fn_rank_candidates(p_task_id) ORDER BY rank LIMIT 1;
    IF NOT FOUND THEN
        p_status_message := 'NO_CANDIDATE: no active engineer is available.';
        RETURN;
    END IF;

    UPDATE task
       SET assigned_to = v_best.employee_id,
           status = CASE WHEN status = 'backlog' THEN 'todo'::task_status_enum ELSE status END
     WHERE task_id = p_task_id;

    -- Keep the top-3 ranking so the decision stays explainable.
    INSERT INTO assignment_suggestion (task_id, employee_id, match_score, skill_fit_score, workload_score, ranking, recommendation_reason)
    SELECT p_task_id, r.employee_id, r.total_score, r.skill_score, r.capacity_score, r.rank,
           format('Skill %s%% | free capacity %s%% | deadline fit %s%%', r.skill_score, r.capacity_score, r.deadline_score)
      FROM fn_rank_candidates(p_task_id) r
     WHERE r.rank <= 3
    ON CONFLICT (task_id, employee_id) DO UPDATE
        SET match_score = EXCLUDED.match_score, skill_fit_score = EXCLUDED.skill_fit_score,
            workload_score = EXCLUDED.workload_score, ranking = EXCLUDED.ranking,
            recommendation_reason = EXCLUDED.recommendation_reason, generated_at = now();

    p_assigned_employee_id := v_best.employee_id;
    p_match_score := v_best.total_score;
    p_status_message := format('ASSIGNED: task #%s -> %s (%s%% match).', p_task_id, v_best.full_name, v_best.total_score);
END $$;

-- ----------------------------------------------------------------------------
-- Project metrics (burndown, cycle time, risk) -> daily snapshot + project health
-- ----------------------------------------------------------------------------
CREATE OR REPLACE PROCEDURE sp_refresh_project_metrics(
    p_project_id INT,
    INOUT p_burndown NUMERIC DEFAULT NULL,
    INOUT p_risk_score INT DEFAULT NULL
)
LANGUAGE plpgsql
SECURITY DEFINER
SET search_path = public, pg_temp
AS $$
DECLARE
    v_total NUMERIC; v_done NUMERIC; v_open_bugs INT; v_crit_bugs INT; v_overdue INT; v_cycle NUMERIC;
BEGIN
    SELECT COALESCE(SUM(estimated_hours), 0),
           COALESCE(SUM(estimated_hours) FILTER (WHERE status = 'completed'), 0),
           COUNT(*) FILTER (WHERE status <> 'completed' AND deadline < now())
      INTO v_total, v_done, v_overdue
      FROM task WHERE project_id = p_project_id;

    p_burndown := CASE WHEN v_total > 0 THEN round(100.0 * v_done / v_total, 2) ELSE 0 END;

    SELECT COUNT(*), COUNT(*) FILTER (WHERE severity = 'critical')
      INTO v_open_bugs, v_crit_bugs
      FROM bug WHERE project_id = p_project_id AND status NOT IN ('resolved', 'closed');

    SELECT COALESCE(LEAST(99.99, round(AVG(extract(epoch FROM (h.changed_at - t.created_at)) / 86400.0)::NUMERIC, 2)), 0)
      INTO v_cycle
      FROM task t
      JOIN task_status_history h ON h.task_id = t.task_id AND h.new_status = 'completed'
     WHERE t.project_id = p_project_id;

    p_risk_score := LEAST(100, GREATEST(0,
        v_crit_bugs * 25 + v_open_bugs * 5 + v_overdue * 5 + round((100 - p_burndown) * 0.20)::INT));

    INSERT INTO project_metric_snapshot (project_id, snapshot_date, burndown_percentage, cycle_time_days, open_bugs_count, velocity_points, risk_score)
    VALUES (p_project_id, CURRENT_DATE, p_burndown, v_cycle, v_open_bugs, round(v_done * 1.2)::INT, p_risk_score)
    ON CONFLICT (project_id, snapshot_date) DO UPDATE
        SET burndown_percentage = EXCLUDED.burndown_percentage, cycle_time_days = EXCLUDED.cycle_time_days,
            open_bugs_count = EXCLUDED.open_bugs_count, velocity_points = EXCLUDED.velocity_points,
            risk_score = EXCLUDED.risk_score;

    UPDATE project
       SET health_score = 100 - p_risk_score,
           risk_level = CASE WHEN p_risk_score >= 70 THEN 'critical' WHEN p_risk_score >= 40 THEN 'high'
                             WHEN p_risk_score >= 20 THEN 'moderate' ELSE 'low' END
     WHERE project_id = p_project_id
       AND (health_score, risk_level) IS DISTINCT FROM (
            100 - p_risk_score,
            CASE WHEN p_risk_score >= 70 THEN 'critical' WHEN p_risk_score >= 40 THEN 'high'
                 WHEN p_risk_score >= 20 THEN 'moderate' ELSE 'low' END);
END $$;

CREATE OR REPLACE PROCEDURE sp_refresh_all_project_metrics()
LANGUAGE plpgsql
SECURITY DEFINER
SET search_path = public, pg_temp
AS $$
DECLARE r RECORD; b NUMERIC; k INT;
BEGIN
    FOR r IN SELECT project_id FROM project ORDER BY project_id LOOP
        CALL sp_refresh_project_metrics(r.project_id, b, k);
    END LOOP;
END $$;

-- ----------------------------------------------------------------------------
-- GitHub staging -> BUG. External payloads never touch the main tables directly.
-- Whole procedure = one transaction; a crash leaves staging rows untouched ('pending').
-- ----------------------------------------------------------------------------
CREATE OR REPLACE PROCEDURE sp_sync_github_staging(
    p_run_id INT DEFAULT NULL,
    INOUT p_synced_count INT DEFAULT 0,
    INOUT p_failed_count INT DEFAULT 0
)
LANGUAGE plpgsql
SECURITY DEFINER
SET search_path = public, pg_temp
AS $$
DECLARE
    s RECORD;
    v_project INT;
    v_label_text TEXT;
    v_severity bug_severity_enum;
    v_bug_id INT;
    v_repo TEXT;
    v_runs INT[] := ARRAY[]::INT[];
    v_prev JSONB;
BEGIN
    p_synced_count := 0;
    p_failed_count := 0;

    FOR s IN
        SELECT * FROM github_staging
         WHERE staging_status = 'pending' AND (p_run_id IS NULL OR run_id = p_run_id)
         ORDER BY staging_id
           FOR UPDATE SKIP LOCKED
    LOOP
        v_runs := array_append(v_runs, s.run_id);

        -- ---- validation ----
        IF s.issue_number IS NULL OR s.issue_number <= 0 THEN
            UPDATE github_staging SET staging_status = 'rejected', validation_error = 'Invalid issue number.' WHERE staging_id = s.staging_id;
            p_failed_count := p_failed_count + 1; CONTINUE;
        END IF;
        IF s.title IS NULL OR length(btrim(s.title)) = 0 THEN
            UPDATE github_staging SET staging_status = 'rejected', validation_error = 'Issue title is empty.' WHERE staging_id = s.staging_id;
            p_failed_count := p_failed_count + 1; CONTINUE;
        END IF;
        IF lower(s.state) NOT IN ('open', 'closed') THEN
            UPDATE github_staging SET staging_status = 'rejected', validation_error = 'Unknown issue state: ' || s.state WHERE staging_id = s.staging_id;
            p_failed_count := p_failed_count + 1; CONTINUE;
        END IF;
        IF s.raw_payload ? 'pull_request' THEN
            UPDATE github_staging SET staging_status = 'rejected', validation_error = 'Pull request, not an issue.' WHERE staging_id = s.staging_id;
            p_failed_count := p_failed_count + 1; CONTINUE;
        END IF;

        -- identical payload already processed -> duplicate delivery
        SELECT raw_payload INTO v_prev FROM github_staging
         WHERE issue_number = s.issue_number AND staging_status = 'upserted' AND staging_id < s.staging_id
         ORDER BY staging_id DESC LIMIT 1;
        IF v_prev IS NOT NULL AND v_prev = s.raw_payload THEN
            UPDATE github_staging SET staging_status = 'rejected', validation_error = 'Duplicate payload (already processed).' WHERE staging_id = s.staging_id;
            p_failed_count := p_failed_count + 1; CONTINUE;
        END IF;

        -- ---- mapping ----
        SELECT COALESCE(string_agg(lower(l->>'name'), ' '), '') INTO v_label_text
          FROM jsonb_array_elements(CASE WHEN jsonb_typeof(s.raw_payload->'labels') = 'array' THEN s.raw_payload->'labels' ELSE '[]'::JSONB END) l;

        v_severity := CASE
            WHEN v_label_text ~ '(critical|blocker|p0)' THEN 'critical'
            WHEN v_label_text ~ '(high|severe|urgent|p1)' THEN 'high'
            WHEN v_label_text ~ '(low|minor|trivial|p3)' THEN 'low'
            ELSE 'medium' END;

        SELECT p.project_id INTO v_project
          FROM project p
         WHERE v_label_text ~ ('project:' || lower(p.code))
         LIMIT 1;
        IF v_project IS NULL THEN
            SELECT project_id INTO v_project FROM project ORDER BY (status = 'active') DESC, project_id LIMIT 1;
        END IF;
        IF v_project IS NULL THEN
            UPDATE github_staging SET staging_status = 'rejected', validation_error = 'No project exists to attach the bug to.' WHERE staging_id = s.staging_id;
            p_failed_count := p_failed_count + 1; CONTINUE;
        END IF;

        -- ---- upsert ----
        INSERT INTO bug (project_id, title, severity, status, steps_to_reproduce, github_issue_id, reported_by)
        VALUES (v_project, left(s.title, 255), v_severity,
                CASE WHEN lower(s.state) = 'closed' THEN 'closed'::bug_status_enum ELSE 'reported'::bug_status_enum END,
                COALESCE(NULLIF(left(s.raw_payload->>'body', 2000), ''), 'Imported from GitHub issue #' || s.issue_number),
                s.issue_number,
                COALESCE(s.raw_payload->'user'->>'login', 'github'))
        ON CONFLICT (github_issue_id) DO UPDATE
            SET title = EXCLUDED.title,
                severity = EXCLUDED.severity,
                status = CASE WHEN EXCLUDED.status = 'closed' THEN 'closed'::bug_status_enum
                              WHEN bug.status = 'closed' THEN 'reported'::bug_status_enum   -- re-opened upstream
                              ELSE bug.status END
        RETURNING bug_id INTO v_bug_id;

        v_repo := COALESCE(s.raw_payload->'repository'->>'full_name',
                           substring(s.raw_payload->>'html_url' FROM 'github\.com/([^/]+/[^/]+)/'), 'unknown/repo');
        INSERT INTO github_reference (reference_type, item_id, github_repo, github_pull_or_issue_num, html_url)
        VALUES ('bug', v_bug_id, v_repo, s.issue_number,
                COALESCE(s.raw_payload->>'html_url', 'https://github.com/' || v_repo || '/issues/' || s.issue_number))
        ON CONFLICT (reference_type, item_id, github_repo, github_pull_or_issue_num)
            DO UPDATE SET last_synced_at = now();

        UPDATE github_staging SET staging_status = 'upserted', validation_error = NULL WHERE staging_id = s.staging_id;
        p_synced_count := p_synced_count + 1;
    END LOOP;

    UPDATE sync_run r
       SET items_fetched = c.total, items_synced = c.ok, items_failed = c.bad,
           status = 'completed', completed_at = now()
      FROM (SELECT run_id, COUNT(*) AS total,
                   COUNT(*) FILTER (WHERE staging_status = 'upserted') AS ok,
                   COUNT(*) FILTER (WHERE staging_status = 'rejected') AS bad
              FROM github_staging WHERE run_id = ANY (v_runs) GROUP BY run_id) c
     WHERE r.run_id = c.run_id
       AND NOT EXISTS (SELECT 1 FROM github_staging g WHERE g.run_id = r.run_id AND g.staging_status = 'pending');
END $$;

-- ----------------------------------------------------------------------------
-- Duplicate clients: fuzzy detection (pg_trgm) + atomic merge
-- ----------------------------------------------------------------------------
CREATE OR REPLACE FUNCTION fn_find_duplicate_clients(p_threshold NUMERIC DEFAULT 0.5)
RETURNS TABLE (client_a_id INT, client_a_name TEXT, client_b_id INT, client_b_name TEXT, similarity_score NUMERIC)
LANGUAGE sql STABLE
AS $$
    SELECT a.client_id, a.company_name::TEXT, b.client_id, b.company_name::TEXT,
           round(similarity(fn_normalize_company(a.company_name), fn_normalize_company(b.company_name))::NUMERIC, 2)
      FROM client a
      JOIN client b ON a.client_id < b.client_id
       AND similarity(fn_normalize_company(a.company_name), fn_normalize_company(b.company_name)) >= p_threshold
     ORDER BY 5 DESC, 1, 3;
$$;

CREATE OR REPLACE PROCEDURE sp_merge_duplicate_clients(
    p_primary_client_id INT,
    p_duplicate_client_id INT,
    INOUT p_result_message TEXT DEFAULT NULL
)
LANGUAGE plpgsql
SECURITY DEFINER
SET search_path = public, pg_temp
AS $$
DECLARE
    v_primary TEXT; v_dup TEXT; v_projects INT; v_interactions INT;
BEGIN
    IF p_primary_client_id = p_duplicate_client_id THEN
        RAISE EXCEPTION 'MERGE_INVALID: a client cannot be merged into itself.' USING ERRCODE = 'check_violation';
    END IF;

    -- lock both rows in id order
    PERFORM 1 FROM client WHERE client_id IN (p_primary_client_id, p_duplicate_client_id) ORDER BY client_id FOR UPDATE;
    SELECT company_name INTO v_primary FROM client WHERE client_id = p_primary_client_id;
    SELECT company_name INTO v_dup     FROM client WHERE client_id = p_duplicate_client_id;
    IF v_primary IS NULL OR v_dup IS NULL THEN
        RAISE EXCEPTION 'CLIENT_NOT_FOUND: invalid client id.' USING ERRCODE = 'no_data_found';
    END IF;

    UPDATE project            SET client_id = p_primary_client_id WHERE client_id = p_duplicate_client_id;
    GET DIAGNOSTICS v_projects = ROW_COUNT;
    UPDATE client_interaction SET client_id = p_primary_client_id WHERE client_id = p_duplicate_client_id;
    GET DIAGNOSTICS v_interactions = ROW_COUNT;
    UPDATE app_user           SET client_id = p_primary_client_id WHERE client_id = p_duplicate_client_id;

    INSERT INTO client_interaction (client_id, interaction_type, summary, details, logged_by)
    VALUES (p_primary_client_id, 'review', 'Duplicate profile merged',
            format('Profile "%s" (#%s) merged into this client: %s project(s), %s interaction(s) moved.',
                   v_dup, p_duplicate_client_id, v_projects, v_interactions), fn_actor());

    DELETE FROM client WHERE client_id = p_duplicate_client_id;

    p_result_message := format('Merged "%s" into "%s": %s project(s) and %s interaction(s) moved.',
                               v_dup, v_primary, v_projects, v_interactions);
END $$;

-- ----------------------------------------------------------------------------
-- Desktop-agent heartbeat: classify -> store -> update the work session.
-- (Alerts are raised by trg_activity_alert, not here.)
-- ----------------------------------------------------------------------------
CREATE OR REPLACE PROCEDURE sp_process_activity_event(
    p_session_id INT,
    p_employee_id INT,
    p_process_name TEXT,
    p_window_title TEXT,
    p_duration_seconds INT,
    INOUT p_is_productive BOOLEAN DEFAULT NULL,
    INOUT p_alert_raised BOOLEAN DEFAULT NULL
)
LANGUAGE plpgsql
SECURITY DEFINER
SET search_path = public, pg_temp
AS $$
DECLARE
    v_ws work_session%ROWTYPE;
    v_alerts_before INT;
    v_alerts_after INT;
BEGIN
    -- a developer may only report for their own session; managers/admins may report for anyone (agent testing)
    IF COALESCE(fn_ctx_role(), 'ceo_admin') NOT IN ('ceo_admin', 'project_manager')
       AND p_employee_id IS DISTINCT FROM fn_ctx_int('app.current_employee_id') THEN
        RAISE EXCEPTION 'FORBIDDEN: you can only record telemetry for your own work session.' USING ERRCODE = 'insufficient_privilege';
    END IF;

    SELECT * INTO v_ws FROM work_session WHERE session_id = p_session_id FOR UPDATE;
    IF NOT FOUND OR v_ws.employee_id <> p_employee_id THEN
        RAISE EXCEPTION 'SESSION_NOT_FOUND: no such work session for this employee.' USING ERRCODE = 'no_data_found';
    END IF;
    IF v_ws.status <> 'active' THEN
        RAISE EXCEPTION 'SESSION_CLOSED: work session #% is %.', p_session_id, v_ws.status USING ERRCODE = 'check_violation';
    END IF;

    -- Most specific rule wins (longest pattern); no rule = productive (privacy-friendly default).
    SELECT r.is_productive INTO p_is_productive
      FROM app_rule r
     WHERE p_process_name ILIKE '%' || r.pattern || '%' OR p_window_title ILIKE '%' || r.pattern || '%'
     ORDER BY length(r.pattern) DESC LIMIT 1;
    p_is_productive := COALESCE(p_is_productive, TRUE);

    SELECT COUNT(*) INTO v_alerts_before FROM alert WHERE session_id = p_session_id;

    INSERT INTO activity_event (session_id, employee_id, event_timestamp, window_title, process_name, is_productive, duration_seconds)
    VALUES (p_session_id, p_employee_id, now(), left(p_window_title, 255), left(p_process_name, 120), p_is_productive, GREATEST(1, p_duration_seconds));

    UPDATE work_session ws
       SET total_duration_minutes      = x.total / 60,
           productive_duration_minutes = x.productive / 60,
           idle_duration_minutes       = (x.total - x.productive) / 60
      FROM (SELECT COALESCE(SUM(duration_seconds), 0)::INT AS total,
                   COALESCE(SUM(duration_seconds) FILTER (WHERE is_productive), 0)::INT AS productive
              FROM activity_event
             WHERE session_id = p_session_id AND event_timestamp >= v_ws.start_time) x
     WHERE ws.session_id = p_session_id;

    SELECT COUNT(*) INTO v_alerts_after FROM alert WHERE session_id = p_session_id;
    p_alert_raised := v_alerts_after > v_alerts_before;
END $$;

-- ----------------------------------------------------------------------------
-- Weekly client progress report in a single query
-- ----------------------------------------------------------------------------
CREATE OR REPLACE FUNCTION fn_weekly_progress_report(
    p_project_id INT,
    p_week_start DATE DEFAULT date_trunc('week', CURRENT_DATE)::DATE
) RETURNS JSONB
LANGUAGE sql STABLE
AS $$
    SELECT jsonb_build_object(
        'project_id', p.project_id,
        'project_code', p.code,
        'project_name', p.name,
        'week_start', p_week_start,
        'week_end', p_week_start + 6,
        'status', p.status,
        'health_score', p.health_score,
        'risk_level', p.risk_level,
        'tasks_completed_this_week', (
            SELECT COUNT(DISTINCT h.task_id) FROM task_status_history h JOIN task t ON t.task_id = h.task_id
             WHERE t.project_id = p.project_id AND h.new_status = 'completed'
               AND h.changed_at >= p_week_start AND h.changed_at < p_week_start + 7),
        'hours_logged_this_week', COALESCE((
            SELECT SUM(tl.hours_spent) FROM time_log tl JOIN task t ON t.task_id = tl.task_id
             WHERE t.project_id = p.project_id AND tl.logged_date >= p_week_start AND tl.logged_date < p_week_start + 7), 0),
        'open_tasks', (SELECT COUNT(*) FROM task t WHERE t.project_id = p.project_id AND t.status <> 'completed'),
        'open_bugs', (SELECT COUNT(*) FROM bug b WHERE b.project_id = p.project_id AND b.status NOT IN ('resolved', 'closed')),
        'critical_bugs', (SELECT COUNT(*) FROM bug b WHERE b.project_id = p.project_id AND b.severity = 'critical' AND b.status NOT IN ('resolved', 'closed')),
        'burndown_percentage', COALESCE((SELECT burndown_percentage FROM project_metric_snapshot s WHERE s.project_id = p.project_id ORDER BY snapshot_date DESC LIMIT 1), 0),
        'upcoming_deadlines', COALESCE((
            SELECT jsonb_agg(jsonb_build_object('task_id', t.task_id, 'title', t.title, 'deadline', t.deadline) ORDER BY t.deadline)
              FROM task t WHERE t.project_id = p.project_id AND t.status <> 'completed'
               AND t.deadline >= now() AND t.deadline < now() + INTERVAL '7 days'), '[]'::JSONB)
    )
    FROM project p WHERE p.project_id = p_project_id;
$$;

-- ----------------------------------------------------------------------------
-- SQL forecast: remaining work / recent velocity -> projected completion date
-- ----------------------------------------------------------------------------
CREATE OR REPLACE FUNCTION fn_forecast_project(p_project_id INT)
RETURNS TABLE (
    burndown_percentage NUMERIC,
    remaining_hours NUMERIC,
    daily_velocity_hours NUMERIC,
    projected_completion DATE,
    target_end_date DATE,
    days_late INT,
    on_track BOOLEAN
)
LANGUAGE sql STABLE
AS $$
    WITH base AS (
        SELECT p.target_end_date,
               COALESCE(SUM(t.estimated_hours) FILTER (WHERE t.status <> 'completed'), 0) AS remaining,
               COALESCE(SUM(t.estimated_hours), 0) AS total
          FROM project p LEFT JOIN task t ON t.project_id = p.project_id
         WHERE p.project_id = p_project_id
         GROUP BY p.project_id
    ),
    vel AS (
        SELECT COALESCE(SUM(tl.hours_spent), 0) / 14.0 AS per_day
          FROM time_log tl JOIN task t ON t.task_id = tl.task_id
         WHERE t.project_id = p_project_id AND tl.logged_date >= CURRENT_DATE - 14
    )
    SELECT CASE WHEN b.total > 0 THEN round(100.0 * (b.total - b.remaining) / b.total, 1) ELSE 0 END,
           round(b.remaining, 1),
           round(v.per_day, 2),
           CASE WHEN b.remaining = 0 THEN CURRENT_DATE
                WHEN v.per_day > 0 THEN (CURRENT_DATE + ceil(b.remaining / v.per_day)::INT) END,
           b.target_end_date,
           CASE WHEN b.remaining = 0 THEN 0
                WHEN v.per_day > 0 THEN GREATEST(0, (CURRENT_DATE + ceil(b.remaining / v.per_day)::INT) - b.target_end_date) END,
           CASE WHEN b.remaining = 0 THEN TRUE
                WHEN v.per_day > 0 THEN (CURRENT_DATE + ceil(b.remaining / v.per_day)::INT) <= b.target_end_date END
      FROM base b CROSS JOIN vel v;
$$;
