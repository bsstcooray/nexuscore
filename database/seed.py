"""
Demo + benchmark data for NexusCore (ALL DATA IS SYNTHETIC - see proposal section 7.3).

    python -m database.seed            demo data (3 clients, 7 staff, 14 tasks, bugs, time logs ...)
    python -m database.seed --bulk     + 10,000+ synthetic rows for the EXPLAIN ANALYZE benchmark

Every demo account uses the password  Password123!   (development only - change it for any real deployment).
Everything is written through the normal tables, so the audit triggers record it like any other change.
"""
import os
import re
import sys
from pathlib import Path

import psycopg2
from argon2 import PasswordHasher

DEMO_PASSWORD = "Password123!"

EMPLOYEES = [  # key, name, email, designation, department, hourly_rate, capacity
    ("kavindu", "Kavindu Kaveesha", "kavindu@helanexus.com", "Founder & CEO", "leadership", 120, 40),
    ("dilshan", "Dilshan Gamage", "dilshan@helanexus.com", "Lead Backend Architect", "engineering", 85, 40),
    ("bimsari", "Bimsari Perera", "bimsari@helanexus.com", "Database Administrator", "engineering", 80, 40),
    ("nimna", "Nimna Jayawardhana", "nimna@helanexus.com", "Senior Full-Stack Engineer", "engineering", 78, 40),
    ("tharushi", "Tharushi Fernando", "tharushi@helanexus.com", "QA Engineer", "qa", 55, 40),
    ("chamath", "Chamath Silva", "chamath@helanexus.com", "DevOps Engineer", "devops", 70, 40),
    ("ishara", "Ishara Wijesinghe", "ishara@helanexus.com", "UI/UX Designer", "design", 60, 40),
]
USERS = [  # username, employee key, role
    ("kavindu", "kavindu", "ceo_admin"), ("dilshan", "dilshan", "project_manager"),
    ("bimsari", "bimsari", "developer_qa"), ("nimna", "nimna", "developer_qa"),
    ("tharushi", "tharushi", "developer_qa"), ("chamath", "chamath", "developer_qa"),
]
SKILLS = [
    ("PostgreSQL 16 Architecture", "database"), ("pg_trgm Fuzzy Search", "database"),
    ("FastAPI & Async Python", "backend"), ("React & TypeScript", "frontend"),
    ("Docker & WAL PITR", "devops"), ("CI/CD with GitHub Actions", "devops"),
    ("Test Automation (Playwright)", "testing"), ("pgTAP Database Testing", "testing"),
    ("LLM Integration (Gemini)", "ai_ml"), ("UI/UX Design", "design"),
]
EMP_SKILLS = {  # employee -> [(skill, level, years)]
    "dilshan": [("PostgreSQL 16 Architecture", 5, 4.0), ("FastAPI & Async Python", 4, 3.5), ("LLM Integration (Gemini)", 3, 1.0)],
    "bimsari": [("PostgreSQL 16 Architecture", 5, 4.5), ("pg_trgm Fuzzy Search", 4, 3.0), ("pgTAP Database Testing", 3, 2.0)],
    "nimna": [("React & TypeScript", 4, 3.0), ("FastAPI & Async Python", 4, 3.0), ("UI/UX Design", 3, 2.0)],
    "tharushi": [("Test Automation (Playwright)", 4, 3.0), ("pgTAP Database Testing", 3, 1.5), ("React & TypeScript", 2, 1.0)],
    "chamath": [("Docker & WAL PITR", 5, 4.0), ("CI/CD with GitHub Actions", 4, 3.0), ("PostgreSQL 16 Architecture", 3, 2.0)],
}
CLIENTS = [  # key, name, industry, email, tier, sla
    ("care", "CarePlus Telehealth Systems", "Healthcare SaaS", "billing@careplus.io", "enterprise", 4),
    ("fin", "FinFlow Global Singapore", "Fintech & Banking", "accounts@finflow.sg", "enterprise", 8),
    ("logi", "LogiTrack Logistics IoT", "Supply Chain & IoT", "ops@logitrack.de", "premium", 24),
]
PROJECTS = [  # code, client, name, description, status, budget, start_days, end_days
    ("CARE", "care", "CarePlus Telehealth SaaS", "HIPAA-compliant video telemedicine platform.", "active", 45000, -60, 45),
    ("FINFLOW", "fin", "FinFlow ERP Gateway", "Multi-currency ledger and reconciliation gateway.", "active", 24000, -40, 70),
    ("LOGI", "logi", "LogiTrack Fleet IoT Dashboard", "Real-time fleet telemetry dashboard.", "planning", 18000, 10, 120),
]
ASSIGNMENTS = [  # project, employee, role, % (each person totals <= 100)
    ("CARE", "dilshan", "Lead Architect", 60), ("FINFLOW", "dilshan", "Technical Lead", 40),
    ("CARE", "bimsari", "Database Engineer", 50), ("FINFLOW", "bimsari", "Database Engineer", 30), ("LOGI", "bimsari", "Data Modeller", 20),
    ("CARE", "nimna", "Full-Stack Engineer", 40), ("FINFLOW", "nimna", "Backend Engineer", 60),
    ("CARE", "tharushi", "QA Engineer", 50), ("FINFLOW", "tharushi", "QA Engineer", 30),
    ("CARE", "chamath", "DevOps", 40), ("FINFLOW", "chamath", "DevOps", 40),
    ("CARE", "ishara", "UI/UX Designer", 60),
]
TASKS = [  # key, project, title, assignee, priority, status, est_h, sprint, deadline_days, skills[(name, level)], depends_on
    ("t1", "CARE", "Design normalized schema for patient scheduling", "dilshan", "high", "completed", 12, 1, -30, [("PostgreSQL 16 Architecture", 4)], None),
    ("t2", "CARE", "Implement pg_trgm fuzzy matching for client search", "dilshan", "high", "in_progress", 16, 2, 5, [("pg_trgm Fuzzy Search", 4), ("PostgreSQL 16 Architecture", 3)], "t1"),
    ("t3", "CARE", "Configure WAL archiving and PITR restore drill", "chamath", "critical", "in_progress", 10, 2, 7, [("Docker & WAL PITR", 4)], None),
    ("t4", "CARE", "Row-level security for clinician access", "bimsari", "high", "todo", 14, 3, 14, [("PostgreSQL 16 Architecture", 4)], None),
    ("t5", "CARE", "Telehealth video session UI", "nimna", "medium", "in_progress", 20, 3, 12, [("React & TypeScript", 4)], None),
    ("t6", "CARE", "End-to-end tests for the booking flow", "tharushi", "medium", "todo", 8, 3, 16, [("Test Automation (Playwright)", 3)], "t5"),
    ("t7", "CARE", "HIPAA audit export endpoint", None, "high", "backlog", 10, 4, 25, [("FastAPI & Async Python", 3), ("PostgreSQL 16 Architecture", 3)], None),
    ("t8", "FINFLOW", "Multi-currency ledger tables and constraints", "bimsari", "high", "completed", 16, 1, -20, [("PostgreSQL 16 Architecture", 4)], None),
    ("t9", "FINFLOW", "Build SELECT FOR UPDATE allocation procedure", "dilshan", "high", "completed", 12, 2, -6, [("PostgreSQL 16 Architecture", 5)], None),
    ("t10", "FINFLOW", "Reconciliation API (FastAPI)", "nimna", "high", "in_progress", 18, 3, 9, [("FastAPI & Async Python", 4)], "t9"),
    ("t11", "FINFLOW", "Invoice generation job and schedule", None, "medium", "backlog", 12, 4, 30, [("PostgreSQL 16 Architecture", 3), ("FastAPI & Async Python", 3)], None),
    ("t12", "FINFLOW", "CI pipeline with pgTAP and pytest", "chamath", "medium", "todo", 8, 3, 10, [("CI/CD with GitHub Actions", 4), ("pgTAP Database Testing", 3)], None),
    ("t13", "FINFLOW", "Dashboard charts for ledger KPIs", None, "low", "backlog", 14, 4, 40, [("React & TypeScript", 3)], None),
    ("t14", "LOGI", "Requirements and IoT telemetry data model", "bimsari", "medium", "todo", 10, 1, 20, [("PostgreSQL 16 Architecture", 3)], None),
]
TIME_LOGS = [  # employee, task, hours, summary, billable, days_ago
    ("dilshan", "t1", 6.0, "Entity design and normalisation review.", True, 40),
    ("dilshan", "t1", 6.0, "Constraints, keys and migration script.", True, 38),
    ("dilshan", "t2", 4.5, "GIN trigram index and similarity thresholds.", True, 3),
    ("dilshan", "t2", 2.0, "Code review and unit test additions.", True, 2),
    ("bimsari", "t8", 9.0, "Ledger schema with CHECK constraints.", True, 25),
    ("bimsari", "t8", 7.5, "Foreign keys, indexes and test data.", True, 23),
    ("dilshan", "t9", 8.0, "FOR UPDATE allocation procedure.", True, 12),
    ("dilshan", "t9", 4.5, "Concurrency test with two sessions.", True, 9),
    ("chamath", "t3", 5.0, "WAL archive_command and base backup.", True, 4),
    ("chamath", "t3", 3.5, "Restore drill to a chosen timestamp.", True, 1),
    ("nimna", "t5", 7.0, "Video session component and state handling.", True, 5),
    ("nimna", "t5", 6.0, "Responsive layout and accessibility pass.", True, 2),
    ("nimna", "t10", 5.5, "Reconciliation endpoints and Pydantic models.", True, 3),
    ("nimna", "t10", 2.0, "Internal sync meeting (non-billable).", False, 1),
]
BUGS = [  # project, title, severity, status, assignee, github, reporter, steps
    ("CARE", "Deadlock detected during concurrent task allocation", "critical", "reported", "dilshan", 101, "qa_engineer", "Run two sprint managers allocating the same task at once."),
    ("CARE", "pg_trgm GIN scan latency too high on large client datasets", "high", "in_progress", "bimsari", 102, "db_benchmark_runner", "Run similarity search across 50,000 synthetic company records."),
    ("CARE", "Video session drops on Safari 17", "medium", "triaged", "nimna", 103, "tharushi", "Join a session from Safari 17 and wait 5 minutes."),
    ("CARE", "Typo in appointment confirmation e-mail", "low", "reported", None, 104, "client_user", "Book an appointment and read the confirmation."),
    ("FINFLOW", "Rounding error in multi-currency conversion", "critical", "in_progress", "nimna", 105, "tharushi", "Convert 0.005 LKR to SGD with 4-decimal rounding."),
    ("FINFLOW", "Login throttle does not reset after a successful login", "medium", "resolved", "dilshan", 106, "tharushi", "Fail login 4 times, succeed once, fail again."),
]
APP_RULES = [  # pattern, category, productive, threshold seconds
    ("Code.exe", "ide", True, 300), ("pycharm", "ide", True, 300), ("intellij", "ide", True, 300),
    ("powershell", "terminal", True, 300), ("terminal", "terminal", True, 300),
    ("github", "documentation", True, 300), ("stackoverflow", "documentation", True, 300),
    ("figma", "documentation", True, 300), ("postman", "ide", True, 300), ("docker", "ide", True, 300),
    ("slack", "communication", True, 300), ("zoom", "communication", True, 300), ("teams", "communication", True, 300),
    ("youtube", "entertainment", False, 300), ("netflix", "entertainment", False, 300),
    ("facebook", "non_work", False, 300), ("instagram", "non_work", False, 300), ("tiktok", "non_work", False, 300),
    ("spotify", "entertainment", False, 600), ("steam", "entertainment", False, 300), ("twitch", "entertainment", False, 300),
]
STAGING = [
    (201, "Checkout page crashes on Safari", "open", ["bug", "high", "project:care"], "Reproduced on Safari 17.2 when applying a coupon.", "tharushi"),
    (202, "Typo in invoice PDF footer", "open", ["bug", "low", "project:finflow"], "Footer says 'Invoce'.", "nimna"),
]


def _admin_url():
    url = os.getenv("ADMIN_DATABASE_URL")
    if url:
        return url
    env = Path(__file__).resolve().parent.parent / ".env"
    if env.exists():
        for line in env.read_text().splitlines():
            if line.startswith("ADMIN_DATABASE_URL="):
                return re.split(r"\s+#", line.split("=", 1)[1], maxsplit=1)[0].strip()
    return "postgresql://postgres:postgres@localhost:5432/nexuscore"


def seed_demo(cur):
    import json
    ph = PasswordHasher(time_cost=3, memory_cost=65536, parallelism=4, hash_len=32, salt_len=16)
    pw = ph.hash(DEMO_PASSWORD)
    cur.execute("SELECT set_config('app.current_username', 'seed-script', false)")

    emp, sk, cl, pr, tk = {}, {}, {}, {}, {}
    for key, name, email, desig, dept, rate, cap in EMPLOYEES:
        cur.execute("INSERT INTO employee (full_name, work_email, designation, department, hourly_rate, weekly_capacity_hours)"
                    " VALUES (%s,%s,%s,%s,%s,%s) RETURNING employee_id", (name, email, desig, dept, rate, cap))
        emp[key] = cur.fetchone()[0]
    for uname, ekey, role in USERS:
        cur.execute("INSERT INTO app_user (employee_id, username, password_hash, role) VALUES (%s,%s,%s,%s)", (emp[ekey], uname, pw, role))
    for name, cat in SKILLS:
        cur.execute("INSERT INTO skill (name, category) VALUES (%s,%s) RETURNING skill_id", (name, cat))
        sk[name] = cur.fetchone()[0]
    for ekey, items in EMP_SKILLS.items():
        for name, lvl, yrs in items:
            cur.execute("INSERT INTO employee_skill (employee_id, skill_id, proficiency_level, years_experience) VALUES (%s,%s,%s,%s)",
                        (emp[ekey], sk[name], lvl, yrs))

    for key, name, industry, email, tier, sla in CLIENTS:
        cur.execute("INSERT INTO client (company_name, industry, contact_email, billing_tier, sla_response_hours)"
                    " VALUES (%s,%s,%s,%s,%s) RETURNING client_id", (name, industry, email, tier, sla))
        cl[key] = cur.fetchone()[0]
    # A deliberate near-duplicate (typed twice by two people) so the merge feature has something to show.
    cur.execute("SELECT set_config('app.allow_duplicate_client', 'on', false)")
    cur.execute("INSERT INTO client (company_name, industry, contact_email, billing_tier) VALUES (%s,%s,%s,%s)",
                ("Care Plus Telehealth Systems Pvt Ltd", "Healthcare SaaS", "accounts@careplus-telehealth.example", "standard"))
    cur.execute("SELECT set_config('app.allow_duplicate_client', 'off', false)")
    cur.execute("INSERT INTO app_user (client_id, username, password_hash, role) VALUES (%s,'client',%s,'client')", (cl["care"], pw))

    for code, ckey, name, desc, status, budget, sd, ed in PROJECTS:
        cur.execute("INSERT INTO project (client_id, code, name, description, status, budget_allocated, start_date, target_end_date)"
                    " VALUES (%s,%s,%s,%s,%s,%s, CURRENT_DATE + %s, CURRENT_DATE + %s) RETURNING project_id",
                    (cl[ckey], code, name, desc, status, budget, sd, ed))
        pr[code] = cur.fetchone()[0]
    for code, ekey, role, pct in ASSIGNMENTS:
        cur.execute("INSERT INTO project_assignment (project_id, employee_id, assigned_role, allocation_percentage) VALUES (%s,%s,%s,%s)",
                    (pr[code], emp[ekey], role, pct))

    for key, code, title, who, prio, status, est, sprint, dl, skills, dep in TASKS:
        initial = "in_progress" if status == "completed" else status
        cur.execute("INSERT INTO task (project_id, assigned_to, title, priority, status, estimated_hours, sprint_number, deadline)"
                    " VALUES (%s,%s,%s,%s,%s,%s,%s, now() + make_interval(days => %s)) RETURNING task_id",
                    (pr[code], emp[who] if who else None, title, prio, initial, est, sprint, dl))
        tk[key] = cur.fetchone()[0]
        for sname, lvl in skills:
            cur.execute("INSERT INTO task_skill (task_id, skill_id, required_level) VALUES (%s,%s,%s)", (tk[key], sk[sname], lvl))
    for key, code, title, who, prio, status, est, sprint, dl, skills, dep in TASKS:
        if dep:
            cur.execute("INSERT INTO task_dependency (task_id, depends_on_task_id) VALUES (%s,%s)", (tk[key], tk[dep]))
    for key, *_rest in TASKS:                      # finish the completed ones through the normal status trigger path
        if _rest[4] == "completed":
            cur.execute("UPDATE task SET status = 'completed' WHERE task_id = %s", (tk[key],))

    for ekey, tkey, hrs, summ, bill, ago in TIME_LOGS:
        cur.execute("INSERT INTO time_log (employee_id, task_id, hours_spent, work_summary, is_billable, logged_date)"
                    " VALUES (%s,%s,%s,%s,%s, CURRENT_DATE - %s)", (emp[ekey], tk[tkey], hrs, summ, bill, ago))

    for code, title, sev, status, who, gh, rep, steps in BUGS:
        cur.execute("INSERT INTO bug (project_id, title, severity, status, assigned_to, github_issue_id, reported_by, steps_to_reproduce)"
                    " VALUES (%s,%s,%s,%s,%s,%s,%s,%s)", (pr[code], title, sev, status, emp[who] if who else None, gh, rep, steps))
    cur.execute("UPDATE bug SET resolution_notes = 'Counter is now reset inside the same transaction as the successful login.' WHERE status = 'resolved'")

    for pat, cat, prod, thr in APP_RULES:
        cur.execute("INSERT INTO app_rule (pattern, match_type, rule_category, is_productive, alert_threshold_seconds) VALUES (%s,'process',%s,%s,%s)",
                    (pat, cat, prod, thr))

    cur.execute("INSERT INTO client_interaction (client_id, interaction_type, summary, details, sentiment_score, logged_by) VALUES"
                " (%s,'email','Sprint 4 delivery milestone and HIPAA sign-off','Client approved the milestone with minor wording changes.',0.70,'kavindu'),"
                " (%s,'meeting','Quarterly architecture review','Reviewed ledger design and reconciliation roadmap.',0.55,'dilshan')",
                (cl["care"], cl["fin"]))

    cur.execute("INSERT INTO sync_run (source, status, items_fetched) VALUES ('github-webhook', 'processing', %s) RETURNING run_id", (len(STAGING),))
    run_id = cur.fetchone()[0]
    for num, title, state, labels, body, who in STAGING:
        payload = {"number": num, "title": title, "state": state, "body": body, "labels": [{"name": l} for l in labels],
                   "user": {"login": who}, "html_url": f"https://github.com/HelaNexus/nexus-core-mono/issues/{num}",
                   "repository": {"full_name": "HelaNexus/nexus-core-mono"}}
        cur.execute("INSERT INTO github_staging (run_id, issue_number, title, state, raw_payload) VALUES (%s,%s,%s,%s,%s)",
                    (run_id, num, title, state, json.dumps(payload)))

    cur.execute("CALL sp_refresh_all_project_metrics()")
    # Synthetic 10-day history so the burndown chart has a curve on day one (real snapshots are written daily by sp_refresh_project_metrics).
    cur.execute("""
        INSERT INTO project_metric_snapshot (project_id, snapshot_date, burndown_percentage, cycle_time_days, open_bugs_count, velocity_points, risk_score)
        SELECT s.project_id, CURRENT_DATE - g, GREATEST(0, s.burndown_percentage - g * 2.5), s.cycle_time_days,
               s.open_bugs_count + (g % 3), GREATEST(0, s.velocity_points - g * 2), LEAST(100, s.risk_score + g)
          FROM project_metric_snapshot s, generate_series(1, 10) g WHERE s.snapshot_date = CURRENT_DATE
        ON CONFLICT (project_id, snapshot_date) DO NOTHING""")
    cur.execute("CALL sp_refresh_all_materialized_views()")


def _q(sql: str) -> str:
    """Escape literal % signs (modulo operators, LIKE patterns) so psycopg2 only sees the real %s placeholders."""
    sql = sql.replace("%%", "\0")
    sql = re.sub(r"%(?!s)", "%%", sql)
    return sql.replace("\0", "%%")


def seed_bulk(cur, tasks=10000, logs=12000, bugs=1500, events=30000):
    """Fast set-based synthetic data for the indexing / EXPLAIN ANALYZE benchmark. Derived-data triggers are skipped
    (nexuscore.bulk_load) and recomputed once at the end; the audit trigger stays ON (the ledger sees everything)."""
    cur.execute("SELECT set_config('app.current_username', 'bulk-generator', false)")
    cur.execute("SELECT set_config('nexuscore.bulk_load', 'on', false)")
    cur.execute("SELECT set_config('app.allow_duplicate_client', 'on', false)")

    cur.execute("""
        INSERT INTO client (company_name, industry, contact_email, billing_tier)
        SELECT 'Synthetic ' || (ARRAY['Aurora','Zenith','Nimbus','Quantum','Lotus','Vertex','Orchid','Pioneer'])[1 + g % 8]
               || ' ' || md5(g::text) , (ARRAY['Fintech','Healthcare','Retail','Logistics','Education'])[1 + g % 5],
               'bulk' || g || '@synthetic.example', (ARRAY['standard','premium','enterprise'])[1 + g % 3]::client_tier_enum
          FROM generate_series(1, 300) g""")
    cur.execute("""
        INSERT INTO project (client_id, code, name, status, budget_allocated, start_date, target_end_date)
        SELECT c.client_id, 'SYN' || c.client_id, 'Synthetic Project ' || c.client_id, 'active', 20000 + (c.client_id % 10) * 1000,
               CURRENT_DATE - 90, CURRENT_DATE + 90
          FROM client c WHERE c.company_name LIKE 'Synthetic %'""")
    cur.execute("SELECT array_agg(project_id) FROM project WHERE code LIKE 'SYN%'")
    cur.execute(_q("""
        INSERT INTO task (project_id, assigned_to, title, status, priority, estimated_hours, sprint_number, deadline, created_at)
        SELECT p.project_id,
               (SELECT employee_id FROM employee WHERE department IN ('engineering','qa','devops') ORDER BY employee_id OFFSET (g % 5) LIMIT 1),
               'Synthetic task ' || g || ' ' || md5(g::text),
               (ARRAY['backlog','todo','in_progress','review','completed','completed'])[1 + g % 6]::task_status_enum,
               (ARRAY['low','medium','high','critical'])[1 + g % 4]::task_priority_enum,
               2 + (g % 14), 1 + g % 6, now() + make_interval(days => (g % 90) - 30), now() - make_interval(days => g % 120)
          FROM generate_series(1, %s) g
          JOIN LATERAL (SELECT project_id FROM project WHERE code LIKE 'SYN%%' ORDER BY project_id OFFSET (g %% 300) LIMIT 1) p ON TRUE"""), (tasks,))
    cur.execute(_q("""
        INSERT INTO time_log (employee_id, task_id, hours_spent, work_summary, is_billable, logged_date)
        SELECT (SELECT employee_id FROM employee WHERE department IN ('engineering','qa','devops') ORDER BY employee_id OFFSET (g % 5) LIMIT 1),
               t.task_id, 1 + (g % 7), 'Synthetic work log ' || g, g % 5 <> 0, CURRENT_DATE - (g % 120)
          FROM generate_series(1, %s) g
          JOIN LATERAL (SELECT task_id FROM task WHERE title LIKE 'Synthetic task %%' ORDER BY task_id OFFSET (g %% %s) LIMIT 1) t ON TRUE"""), (logs, tasks))
    cur.execute(_q("""
        INSERT INTO bug (project_id, title, severity, status, reported_by, github_issue_id)
        SELECT p.project_id, 'Synthetic bug ' || g || ' ' || md5(g::text),
               (ARRAY['low','medium','high','critical'])[1 + g % 4]::bug_severity_enum,
               (ARRAY['reported','triaged','in_progress','resolved','closed'])[1 + g % 5]::bug_status_enum, 'bulk-generator', 100000 + g
          FROM generate_series(1, %s) g
          JOIN LATERAL (SELECT project_id FROM project WHERE code LIKE 'SYN%%' ORDER BY project_id OFFSET (g %% 300) LIMIT 1) p ON TRUE"""), (bugs,))
    # telemetry: 150 closed sessions + events spread over the current and previous month partitions
    cur.execute("""
        INSERT INTO work_session (employee_id, start_time, end_time, status)
        SELECT (SELECT employee_id FROM employee WHERE department IN ('engineering','qa','devops') ORDER BY employee_id OFFSET (g % 5) LIMIT 1),
               now() - make_interval(hours => g), now() - make_interval(hours => g) + INTERVAL '2 hours', 'completed'
          FROM generate_series(1, 150) g""")
    cur.execute(_q("""
        INSERT INTO activity_event (session_id, employee_id, event_timestamp, window_title, process_name, is_productive, duration_seconds)
        SELECT s.session_id, s.employee_id, s.start_time + make_interval(secs => (g % 7000)),
               'Synthetic window ' || g, (ARRAY['Code.exe','chrome','slack','youtube'])[1 + g % 4], g % 9 <> 0, 20 + g % 60
          FROM generate_series(1, %s) g
          JOIN LATERAL (SELECT session_id, employee_id, start_time FROM work_session WHERE status = 'completed'
                         ORDER BY session_id OFFSET (g %% 150) LIMIT 1) s ON TRUE"""), (events,))
    cur.execute("SELECT set_config('nexuscore.bulk_load', 'off', false)")
    cur.execute("SELECT set_config('app.allow_duplicate_client', 'off', false)")
    cur.execute("CALL sp_refresh_all_project_metrics()")
    cur.execute("CALL sp_refresh_all_materialized_views()")


def run(admin_url=None, bulk=False, demo=True):
    conn = psycopg2.connect(admin_url or _admin_url())
    try:
        with conn.cursor() as cur:
            if demo:
                print("[seed] demo data ...")
                seed_demo(cur)
            if bulk:
                print("[seed] bulk synthetic data (this takes a moment) ...")
                seed_bulk(cur)
        conn.commit()
        conn.autocommit = True
        with conn.cursor() as cur:
            cur.execute("ANALYZE")
        print("[seed] done.")
    except Exception:
        conn.rollback()
        raise
    finally:
        conn.close()


if __name__ == "__main__":
    run(bulk="--bulk" in sys.argv)
