-- ============================================================================
-- 05_views.sql  |  Materialized views (dashboards) + restricted views for the AI agent
-- ============================================================================

-- Sprint burndown per project / sprint
CREATE MATERIALIZED VIEW mv_sprint_burndown AS
SELECT t.project_id,
       p.code AS project_code,
       p.name AS project_name,
       t.sprint_number,
       COUNT(t.task_id)                                        AS total_tasks,
       COUNT(*) FILTER (WHERE t.status = 'completed')           AS completed_tasks,
       round(SUM(t.estimated_hours), 2)                         AS total_estimated_hours,
       round(SUM(t.actual_hours), 2)                            AS total_actual_hours,
       round(100.0 * COUNT(*) FILTER (WHERE t.status = 'completed') / NULLIF(COUNT(t.task_id), 0), 1) AS completion_percentage,
       now()                                                    AS last_refreshed_at
  FROM task t JOIN project p ON p.project_id = t.project_id
 GROUP BY t.project_id, p.code, p.name, t.sprint_number;
CREATE UNIQUE INDEX uq_mv_sprint_burndown ON mv_sprint_burndown (project_id, sprint_number);

-- Executive delivery + finance snapshot per client
CREATE MATERIALIZED VIEW mv_client_project_summary AS
SELECT c.client_id,
       c.company_name,
       c.billing_tier,
       COUNT(p.project_id)                                  AS total_projects,
       COUNT(*) FILTER (WHERE p.status = 'active')          AS active_projects,
       round(COALESCE(SUM(p.budget_allocated), 0), 2)       AS total_allocated_budget,
       round(COALESCE(SUM(p.budget_spent), 0), 2)           AS total_spent_budget,
       round(COALESCE(AVG(p.health_score), 0), 1)           AS avg_health_score,
       now()                                                AS last_refreshed_at
  FROM client c LEFT JOIN project p ON p.client_id = c.client_id
 GROUP BY c.client_id, c.company_name, c.billing_tier;
CREATE UNIQUE INDEX uq_mv_client_project_summary ON mv_client_project_summary (client_id);

-- Cycle time and bug-resolution speed per project
CREATE MATERIALIZED VIEW mv_delivery_metrics AS
SELECT p.project_id,
       p.code AS project_code,
       COALESCE(round((SELECT AVG(extract(epoch FROM (h.changed_at - t.created_at)) / 86400.0)
                         FROM task t JOIN task_status_history h ON h.task_id = t.task_id AND h.new_status = 'completed'
                        WHERE t.project_id = p.project_id)::NUMERIC, 2), 0) AS avg_cycle_time_days,
       COALESCE(round((SELECT AVG(extract(epoch FROM (b.resolved_at - b.created_at)) / 3600.0)
                         FROM bug b WHERE b.project_id = p.project_id AND b.resolved_at IS NOT NULL)::NUMERIC, 1), 0) AS avg_bug_resolution_hours,
       (SELECT COUNT(*) FROM bug b WHERE b.project_id = p.project_id AND b.status NOT IN ('resolved', 'closed')) AS open_bugs,
       (SELECT COUNT(*) FROM bug b WHERE b.project_id = p.project_id AND b.resolved_at IS NOT NULL)              AS resolved_bugs,
       now() AS last_refreshed_at
  FROM project p;
CREATE UNIQUE INDEX uq_mv_delivery_metrics ON mv_delivery_metrics (project_id);

-- Who is loaded how heavily (2-week sprint capacity)
CREATE MATERIALIZED VIEW mv_employee_workload AS
SELECT e.employee_id,
       e.full_name,
       e.department,
       COUNT(t.task_id) FILTER (WHERE t.status IN ('todo', 'in_progress', 'review'))                       AS open_tasks,
       COALESCE(SUM(t.estimated_hours) FILTER (WHERE t.status IN ('todo', 'in_progress', 'review')), 0)    AS allocated_hours,
       e.weekly_capacity_hours * 2                                                                         AS sprint_capacity_hours,
       round(100.0 * COALESCE(SUM(t.estimated_hours) FILTER (WHERE t.status IN ('todo', 'in_progress', 'review')), 0)
             / NULLIF(e.weekly_capacity_hours * 2, 0), 1)                                                  AS utilization_percentage,
       now() AS last_refreshed_at
  FROM employee e LEFT JOIN task t ON t.assigned_to = e.employee_id
 WHERE e.is_active
 GROUP BY e.employee_id, e.full_name, e.department, e.weekly_capacity_hours;
CREATE UNIQUE INDEX uq_mv_employee_workload ON mv_employee_workload (employee_id);

-- Latest risk picture per project
CREATE MATERIALIZED VIEW mv_project_risk AS
SELECT p.project_id, p.code AS project_code, p.name AS project_name, p.status, p.health_score, p.risk_level,
       COALESCE(s.risk_score, 0)          AS risk_score,
       COALESCE(s.burndown_percentage, 0) AS burndown_percentage,
       COALESCE(s.open_bugs_count, 0)     AS open_bugs_count,
       p.target_end_date,
       now() AS last_refreshed_at
  FROM project p
  LEFT JOIN LATERAL (SELECT * FROM project_metric_snapshot m WHERE m.project_id = p.project_id
                      ORDER BY snapshot_date DESC LIMIT 1) s ON TRUE;
CREATE UNIQUE INDEX uq_mv_project_risk ON mv_project_risk (project_id);

-- Concurrent refresh = dashboards stay readable while they rebuild.
CREATE OR REPLACE PROCEDURE sp_refresh_all_materialized_views()
LANGUAGE plpgsql
SECURITY DEFINER
SET search_path = public, pg_temp
AS $$
BEGIN
    REFRESH MATERIALIZED VIEW CONCURRENTLY mv_sprint_burndown;
    REFRESH MATERIALIZED VIEW CONCURRENTLY mv_client_project_summary;
    REFRESH MATERIALIZED VIEW CONCURRENTLY mv_delivery_metrics;
    REFRESH MATERIALIZED VIEW CONCURRENTLY mv_employee_workload;
    REFRESH MATERIALIZED VIEW CONCURRENTLY mv_project_risk;
END $$;

-- ----------------------------------------------------------------------------
-- Views the Gemini agent is allowed to query (role nexus_ai_ro can read ONLY these).
-- No budgets, no hourly rates, no e-mails, no credentials, no audit data.
-- ----------------------------------------------------------------------------
CREATE VIEW ai_v_projects AS
SELECT p.project_id, p.code, p.name, c.company_name AS client, p.status, p.health_score, p.risk_level,
       p.start_date, p.target_end_date
  FROM project p JOIN client c ON c.client_id = p.client_id;

CREATE VIEW ai_v_tasks AS
SELECT t.task_id, p.code AS project_code, t.title, t.priority, t.status, t.estimated_hours, t.actual_hours,
       t.sprint_number, t.deadline, e.full_name AS assignee
  FROM task t JOIN project p ON p.project_id = t.project_id LEFT JOIN employee e ON e.employee_id = t.assigned_to;

CREATE VIEW ai_v_bugs AS
SELECT b.bug_id, p.code AS project_code, b.title, b.severity, b.status, b.github_issue_id, b.created_at, b.resolved_at,
       e.full_name AS assignee
  FROM bug b JOIN project p ON p.project_id = b.project_id LEFT JOIN employee e ON e.employee_id = b.assigned_to;

CREATE VIEW ai_v_employee_workload AS
SELECT employee_id, full_name, department, open_tasks, allocated_hours, sprint_capacity_hours, utilization_percentage
  FROM mv_employee_workload;

CREATE VIEW ai_v_sprint_summary AS
SELECT project_code, project_name, sprint_number, total_tasks, completed_tasks, completion_percentage
  FROM mv_sprint_burndown;

CREATE VIEW ai_v_project_risk AS
SELECT project_code, project_name, status, health_score, risk_level, risk_score, burndown_percentage, open_bugs_count, target_end_date
  FROM mv_project_risk;
