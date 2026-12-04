-- ============================================================================
-- 03_triggers.sql  |  Business-rule triggers (rules live in the database, not in app code)
-- ----------------------------------------------------------------------------
--  trg_client_updated_at        keeps CLIENT.updated_at honest
--  trg_client_duplicate_guard   blocks near-duplicate client profiles (interview Q10)
--  trg_project_capacity_guard   one person can't be allocated >100% across projects
--  trg_task_status_history      every status change is recorded with who/when
--  trg_task_dependency_guard    a task can't be reviewed/completed before its prerequisites
--  trg_dependency_cycle_guard   task dependencies must stay a DAG (no cycles)
--  trg_timelog_rollup           time logs roll up into task.actual_hours + project.budget_spent
--  trg_bug_resolution           resolved_at is maintained automatically
--  trg_workload_limit           a task that would push someone past 2 sprints of open work is rejected
--  trg_workload_guard           reaching 80% of sprint capacity raises a manager alert
--  trg_activity_alert           non-work application time over the threshold raises an alert
--  trg_alert_notify             every new ALERT is pushed to the API via LISTEN/NOTIFY (WebSocket)
--  trg_project_health           task/bug changes refresh project health + metric snapshot
--  (plus the audit trigger + immutability triggers in 02_audit.sql)
-- ============================================================================

-- Who is making this change? The API sets app.current_username per request.
CREATE OR REPLACE FUNCTION fn_actor() RETURNS TEXT
LANGUAGE sql STABLE
AS $$ SELECT COALESCE(NULLIF(current_setting('app.current_username', true), ''), session_user)::TEXT $$;

-- Bulk loaders (synthetic data generator) can switch the heavy derived-data triggers off.
CREATE OR REPLACE FUNCTION fn_bulk_load() RETURNS BOOLEAN
LANGUAGE sql STABLE
AS $$ SELECT COALESCE(current_setting('nexuscore.bulk_load', true), 'off') = 'on' $$;

-- ----------------------------------------------------------------------------
-- updated_at
-- ----------------------------------------------------------------------------
CREATE OR REPLACE FUNCTION fn_set_updated_at() RETURNS TRIGGER
LANGUAGE plpgsql AS $$
BEGIN
    NEW.updated_at := now();
    RETURN NEW;
END $$;

CREATE TRIGGER trg_client_updated_at
    BEFORE UPDATE ON client FOR EACH ROW EXECUTE FUNCTION fn_set_updated_at();

-- ----------------------------------------------------------------------------
-- Duplicate-client guard (uses pg_trgm similarity on a normalised company name)
-- ----------------------------------------------------------------------------
CREATE OR REPLACE FUNCTION fn_normalize_company(p_name TEXT) RETURNS TEXT
LANGUAGE sql IMMUTABLE
AS $$
    SELECT btrim(regexp_replace(
        regexp_replace(lower(p_name), '\m(pvt|private|ltd|limited|inc|llc|plc|co|company|corp|corporation|\(pvt\))\M\.?', ' ', 'g'),
        '[^a-z0-9]+', ' ', 'g'))
$$;

CREATE OR REPLACE FUNCTION fn_client_duplicate_guard() RETURNS TRIGGER
LANGUAGE plpgsql
SECURITY DEFINER
SET search_path = public, pg_temp
AS $$
DECLARE v_match RECORD;
BEGIN
    IF COALESCE(current_setting('app.allow_duplicate_client', true), 'off') = 'on' THEN
        RETURN NEW;
    END IF;
    SELECT c.client_id, c.company_name,
           similarity(fn_normalize_company(c.company_name), fn_normalize_company(NEW.company_name)) AS sim
      INTO v_match
      FROM client c
     WHERE c.client_id IS DISTINCT FROM NEW.client_id
       AND similarity(fn_normalize_company(c.company_name), fn_normalize_company(NEW.company_name)) >= 0.80
     ORDER BY sim DESC LIMIT 1;
    IF FOUND THEN
        RAISE EXCEPTION 'DUPLICATE_CLIENT: "%" looks like existing client #% "%" (similarity %).',
            NEW.company_name, v_match.client_id, v_match.company_name, round(v_match.sim::NUMERIC, 2)
            USING ERRCODE = 'unique_violation';
    END IF;
    RETURN NEW;
END $$;

CREATE TRIGGER trg_client_duplicate_guard
    BEFORE INSERT OR UPDATE OF company_name ON client
    FOR EACH ROW EXECUTE FUNCTION fn_client_duplicate_guard();

-- ----------------------------------------------------------------------------
-- A person cannot be allocated more than 100% across active projects
-- ----------------------------------------------------------------------------
CREATE OR REPLACE FUNCTION fn_project_capacity_guard() RETURNS TRIGGER
LANGUAGE plpgsql
SECURITY DEFINER
SET search_path = public, pg_temp
AS $$
DECLARE v_total INT;
BEGIN
    SELECT COALESCE(SUM(allocation_percentage), 0) INTO v_total
      FROM project_assignment
     WHERE employee_id = NEW.employee_id
       AND assignment_id IS DISTINCT FROM NEW.assignment_id;
    IF v_total + NEW.allocation_percentage > 100 THEN
        RAISE EXCEPTION 'CAPACITY_EXCEEDED: employee #% would be allocated % %% across projects (max 100 %%).',
            NEW.employee_id, v_total + NEW.allocation_percentage
            USING ERRCODE = 'check_violation';
    END IF;
    RETURN NEW;
END $$;

CREATE TRIGGER trg_project_capacity_guard
    BEFORE INSERT OR UPDATE OF allocation_percentage, employee_id ON project_assignment
    FOR EACH ROW EXECUTE FUNCTION fn_project_capacity_guard();

-- ----------------------------------------------------------------------------
-- Task status history
-- ----------------------------------------------------------------------------
CREATE OR REPLACE FUNCTION fn_task_status_history() RETURNS TRIGGER
LANGUAGE plpgsql
SECURITY DEFINER
SET search_path = public, pg_temp
AS $$
BEGIN
    IF TG_OP = 'INSERT' THEN
        INSERT INTO task_status_history (task_id, old_status, new_status, changed_by, notes)
        VALUES (NEW.task_id, NULL, NEW.status, fn_actor(), 'Task created');
    ELSIF OLD.status IS DISTINCT FROM NEW.status THEN
        INSERT INTO task_status_history (task_id, old_status, new_status, changed_by, notes)
        VALUES (NEW.task_id, OLD.status, NEW.status, fn_actor(),
                'Status changed from ' || OLD.status || ' to ' || NEW.status);
    END IF;
    RETURN NULL;
END $$;

CREATE TRIGGER trg_task_status_history
    AFTER INSERT OR UPDATE OF status ON task
    FOR EACH ROW EXECUTE FUNCTION fn_task_status_history();

-- ----------------------------------------------------------------------------
-- Dependency enforcement (finish-to-start) + cycle prevention (DAG)
-- ----------------------------------------------------------------------------
CREATE OR REPLACE FUNCTION fn_task_dependency_guard() RETURNS TRIGGER
LANGUAGE plpgsql
SECURITY DEFINER
SET search_path = public, pg_temp
AS $$
DECLARE v_blocker RECORD;
BEGIN
    IF NEW.status IN ('review', 'completed') AND OLD.status IS DISTINCT FROM NEW.status THEN
        SELECT t.task_id, t.title, t.status INTO v_blocker
          FROM task_dependency td
          JOIN task t ON t.task_id = td.depends_on_task_id
         WHERE td.task_id = NEW.task_id
           AND td.dependency_type = 'finish_to_start'
           AND t.status <> 'completed'
         ORDER BY t.task_id LIMIT 1;
        IF FOUND THEN
            RAISE EXCEPTION 'DEPENDENCY_VIOLATION: task #% cannot move to "%" because prerequisite task #% "%" is still "%".',
                NEW.task_id, NEW.status, v_blocker.task_id, v_blocker.title, v_blocker.status
                USING ERRCODE = 'check_violation';
        END IF;
    END IF;
    RETURN NEW;
END $$;

CREATE TRIGGER trg_task_dependency_guard
    BEFORE UPDATE OF status ON task
    FOR EACH ROW EXECUTE FUNCTION fn_task_dependency_guard();

CREATE OR REPLACE FUNCTION fn_dependency_cycle_guard() RETURNS TRIGGER
LANGUAGE plpgsql
SECURITY DEFINER
SET search_path = public, pg_temp
AS $$
BEGIN
    -- Walk "depends on" edges upwards from the new prerequisite. If we reach NEW.task_id, the new edge closes a cycle.
    IF EXISTS (
        WITH RECURSIVE up(task_id) AS (
            SELECT NEW.depends_on_task_id
            UNION
            SELECT td.depends_on_task_id FROM task_dependency td JOIN up ON td.task_id = up.task_id
        )
        SELECT 1 FROM up WHERE task_id = NEW.task_id
    ) THEN
        RAISE EXCEPTION 'DEPENDENCY_CYCLE: task #% -> #% would create a circular dependency.',
            NEW.task_id, NEW.depends_on_task_id
            USING ERRCODE = 'check_violation';
    END IF;
    RETURN NEW;
END $$;

CREATE TRIGGER trg_dependency_cycle_guard
    BEFORE INSERT OR UPDATE ON task_dependency
    FOR EACH ROW EXECUTE FUNCTION fn_dependency_cycle_guard();

-- ----------------------------------------------------------------------------
-- Time-log roll-up: hours -> task.actual_hours, billable cost -> project.budget_spent
-- (removes the "unbilled hours / invoice mismatch" problem from the interview)
-- ----------------------------------------------------------------------------
CREATE OR REPLACE FUNCTION fn_timelog_rollup() RETURNS TRIGGER
LANGUAGE plpgsql
SECURITY DEFINER
SET search_path = public, pg_temp
AS $$
DECLARE
    v_task INT;
    v_proj INT;
BEGIN
    IF fn_bulk_load() THEN RETURN NULL; END IF;

    FOR v_task IN
        SELECT DISTINCT x FROM unnest(ARRAY[
            CASE WHEN TG_OP <> 'INSERT' THEN OLD.task_id END,
            CASE WHEN TG_OP <> 'DELETE' THEN NEW.task_id END]) AS x
        WHERE x IS NOT NULL
    LOOP
        UPDATE task
           SET actual_hours = LEAST(999.99, COALESCE((SELECT SUM(hours_spent) FROM time_log WHERE task_id = v_task), 0))
         WHERE task_id = v_task
         RETURNING project_id INTO v_proj;

        IF v_proj IS NOT NULL THEN
            UPDATE project p
               SET budget_spent = COALESCE((
                       SELECT SUM(tl.hours_spent * e.hourly_rate)
                         FROM time_log tl
                         JOIN task t     ON t.task_id = tl.task_id
                         JOIN employee e ON e.employee_id = tl.employee_id
                        WHERE t.project_id = p.project_id AND tl.is_billable), 0)
             WHERE p.project_id = v_proj;
        END IF;
    END LOOP;
    RETURN NULL;
END $$;

CREATE TRIGGER trg_timelog_rollup
    AFTER INSERT OR UPDATE OR DELETE ON time_log
    FOR EACH ROW EXECUTE FUNCTION fn_timelog_rollup();

-- ----------------------------------------------------------------------------
-- Bug resolution timestamp
-- ----------------------------------------------------------------------------
CREATE OR REPLACE FUNCTION fn_bug_resolution() RETURNS TRIGGER
LANGUAGE plpgsql AS $$
BEGIN
    IF NEW.status IN ('resolved', 'closed') AND NEW.resolved_at IS NULL THEN
        NEW.resolved_at := now();
    ELSIF NEW.status NOT IN ('resolved', 'closed') THEN
        NEW.resolved_at := NULL;
    END IF;
    RETURN NEW;
END $$;

CREATE TRIGGER trg_bug_resolution
    BEFORE INSERT OR UPDATE OF status ON bug
    FOR EACH ROW EXECUTE FUNCTION fn_bug_resolution();

-- ----------------------------------------------------------------------------
-- Workload limit (hard rule) + workload guard (early warning)
--   limit : open task hours may not exceed 2 x weekly capacity (one 2-week sprint)
--   guard : reaching 80% of that raises a manager alert
-- ----------------------------------------------------------------------------
CREATE OR REPLACE FUNCTION fn_workload_limit() RETURNS TRIGGER
LANGUAGE plpgsql
SECURITY DEFINER
SET search_path = public, pg_temp
AS $$
DECLARE
    v_others NUMERIC;
    v_cap    NUMERIC;
    v_name   TEXT;
BEGIN
    IF fn_bulk_load() THEN RETURN NEW; END IF;
    SELECT COALESCE(SUM(estimated_hours), 0) INTO v_others
      FROM task
     WHERE assigned_to = NEW.assigned_to AND status IN ('todo', 'in_progress', 'review')
       AND task_id IS DISTINCT FROM NEW.task_id;
    SELECT weekly_capacity_hours * 2, full_name INTO v_cap, v_name FROM employee WHERE employee_id = NEW.assigned_to;
    IF v_others + NEW.estimated_hours > v_cap THEN
        RAISE EXCEPTION 'WORKLOAD_LIMIT: % would carry % open hours against a sprint capacity of % h.',
            v_name, v_others + NEW.estimated_hours, v_cap
            USING ERRCODE = 'check_violation';
    END IF;
    RETURN NEW;
END $$;

CREATE TRIGGER trg_workload_limit
    BEFORE INSERT OR UPDATE OF assigned_to, estimated_hours, status ON task
    FOR EACH ROW WHEN (NEW.assigned_to IS NOT NULL AND NEW.status IN ('todo', 'in_progress', 'review'))
    EXECUTE FUNCTION fn_workload_limit();

CREATE OR REPLACE FUNCTION fn_workload_guard() RETURNS TRIGGER
LANGUAGE plpgsql
SECURITY DEFINER
SET search_path = public, pg_temp
AS $$
DECLARE
    v_open NUMERIC;
    v_cap  NUMERIC;
    v_name TEXT;
BEGIN
    IF fn_bulk_load() OR NEW.assigned_to IS NULL THEN RETURN NULL; END IF;

    SELECT COALESCE(SUM(estimated_hours), 0) INTO v_open
      FROM task WHERE assigned_to = NEW.assigned_to AND status IN ('todo', 'in_progress', 'review');
    SELECT weekly_capacity_hours * 2, full_name INTO v_cap, v_name FROM employee WHERE employee_id = NEW.assigned_to;

    IF v_open >= v_cap * 0.8 AND NOT EXISTS (
        SELECT 1 FROM alert WHERE employee_id = NEW.assigned_to AND alert_type = 'workload_overload'
           AND status = 'active')
    THEN
        INSERT INTO alert (employee_id, alert_type, severity, description)
        VALUES (NEW.assigned_to, 'workload_overload', 'medium',
                format('%s is at %s%% of sprint capacity (%s of %s open task hours).', v_name, round(100 * v_open / v_cap), v_open, v_cap));
    END IF;
    RETURN NULL;
END $$;

CREATE TRIGGER trg_workload_guard
    AFTER INSERT OR UPDATE OF assigned_to, estimated_hours, status ON task
    FOR EACH ROW EXECUTE FUNCTION fn_workload_guard();

-- ----------------------------------------------------------------------------
-- Telemetry: non-work application time over the rule's threshold -> manager alert
-- ----------------------------------------------------------------------------
CREATE OR REPLACE FUNCTION fn_activity_alert() RETURNS TRIGGER
LANGUAGE plpgsql
SECURITY DEFINER
SET search_path = public, pg_temp
AS $$
DECLARE
    v_rule_id   INT;
    v_threshold INT;
    v_non_work  INT;
BEGIN
    IF fn_bulk_load() THEN RETURN NULL; END IF;
    SELECT rule_id, alert_threshold_seconds INTO v_rule_id, v_threshold
      FROM app_rule
     WHERE NOT is_productive
       AND (NEW.process_name ILIKE '%' || pattern || '%' OR NEW.window_title ILIKE '%' || pattern || '%')
     ORDER BY alert_threshold_seconds LIMIT 1;
    v_threshold := COALESCE(v_threshold, 300);

    SELECT COALESCE(SUM(duration_seconds), 0) INTO v_non_work
      FROM activity_event
     WHERE session_id = NEW.session_id
       AND event_timestamp >= NEW.event_timestamp - INTERVAL '12 hours'
       AND NOT is_productive;

    IF v_non_work >= v_threshold AND NOT EXISTS (
        SELECT 1 FROM alert WHERE session_id = NEW.session_id
           AND alert_type = 'non_work_application' AND status = 'active')
    THEN
        INSERT INTO alert (session_id, employee_id, rule_id, alert_type, severity, description)
        VALUES (NEW.session_id, NEW.employee_id, v_rule_id, 'non_work_application', 'high',
                format('%s min of non-work application use during a logged work session (last app: %s).',
                       round(v_non_work / 60.0, 1), NEW.process_name));
    END IF;
    RETURN NULL;
END $$;

CREATE TRIGGER trg_activity_alert
    AFTER INSERT ON activity_event
    FOR EACH ROW WHEN (NOT NEW.is_productive)
    EXECUTE FUNCTION fn_activity_alert();

-- ----------------------------------------------------------------------------
-- Every new alert is pushed (LISTEN/NOTIFY) so the API can forward it over WebSocket instantly
-- ----------------------------------------------------------------------------
CREATE OR REPLACE FUNCTION fn_alert_notify() RETURNS TRIGGER
LANGUAGE plpgsql
SECURITY DEFINER
SET search_path = public, pg_temp
AS $$
BEGIN
    PERFORM pg_notify('nexus_alerts', json_build_object(
        'alert_id', NEW.alert_id,
        'employee_id', NEW.employee_id,
        'employee_name', (SELECT full_name FROM employee WHERE employee_id = NEW.employee_id),
        'alert_type', NEW.alert_type,
        'severity', NEW.severity,
        'description', NEW.description,
        'created_at', NEW.created_at)::TEXT);
    RETURN NULL;
END $$;

CREATE TRIGGER trg_alert_notify
    AFTER INSERT ON alert
    FOR EACH ROW EXECUTE FUNCTION fn_alert_notify();

-- ----------------------------------------------------------------------------
-- Project health follows task / bug changes automatically
-- ----------------------------------------------------------------------------
CREATE OR REPLACE FUNCTION fn_project_health() RETURNS TRIGGER
LANGUAGE plpgsql
SECURITY DEFINER
SET search_path = public, pg_temp
AS $$
DECLARE
    v_proj INT := CASE WHEN TG_OP = 'DELETE' THEN OLD.project_id ELSE NEW.project_id END;
    v_b NUMERIC;
    v_r INT;
BEGIN
    IF NOT fn_bulk_load() AND EXISTS (SELECT 1 FROM project WHERE project_id = v_proj) THEN
        CALL sp_refresh_project_metrics(v_proj, v_b, v_r);
    END IF;
    RETURN NULL;
END $$;

CREATE TRIGGER trg_project_health_task
    AFTER INSERT OR UPDATE OF status, estimated_hours OR DELETE ON task
    FOR EACH ROW EXECUTE FUNCTION fn_project_health();

CREATE TRIGGER trg_project_health_bug
    AFTER INSERT OR UPDATE OF status, severity OR DELETE ON bug
    FOR EACH ROW EXECUTE FUNCTION fn_project_health();
