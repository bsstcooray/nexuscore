"""Business rules enforced by database triggers / procedures, observed through the API."""
import json
import threading
import uuid
from datetime import datetime, timedelta, timezone

import psycopg2
import pytest

from backend.tests.conftest import ADMIN_URL

FUTURE = (datetime.now(timezone.utc) + timedelta(days=30)).isoformat()


def _task(client, ceo, project=1, hours=4, assigned=None, status="todo", title=None):
    r = client.post("/api/projects/tasks", headers=ceo, json={
        "project_id": project, "title": title or f"test task {uuid.uuid4().hex[:6]}", "estimated_hours": hours, "deadline": FUTURE,
        "assigned_to": assigned, "status": status})
    assert r.status_code == 201, r.text
    return r.json()["task_id"]


# ------------------------------------------------------------------------------------------------ regression of old crashes
def test_project_detail_and_bug_list_do_not_crash(client, ceo):
    d = client.get("/api/projects/1", headers=ceo)
    assert d.status_code == 200 and d.json()["assigned_staff"] and d.json()["total_tasks"] >= 7
    b = client.get("/api/bugs", headers=ceo)
    assert b.status_code == 200 and "resolution_notes" in b.json()["bugs"][0]


def test_every_read_endpoint_works_for_every_role(client, ceo, pm, dev, portal):
    """Regression: each role can open the pages meant for it (no 500 / privilege errors hidden behind the UI)."""
    allowed = {
        "ceo": ["/api/overview/metrics", "/api/projects/1", "/api/projects/1/kanban", "/api/projects/tasks", "/api/employees", "/api/bugs", "/api/time-logs", "/api/db/backups"],
        "pm": ["/api/overview/metrics", "/api/projects/1", "/api/projects/1/kanban", "/api/projects/tasks", "/api/employees", "/api/bugs", "/api/time-logs", "/api/clients"],
        "dev": ["/api/overview/metrics", "/api/projects/1", "/api/projects/1/kanban", "/api/projects/tasks?mine=true", "/api/employees", "/api/bugs", "/api/time-logs", "/api/time-logs/summary", "/api/projects/tasks/2", "/api/search?q=task"],
        "portal": ["/api/projects/1", "/api/projects/1/kanban", "/api/projects/tasks", "/api/projects/tasks/2"],
    }
    heads = {"ceo": ceo, "pm": pm, "dev": dev, "portal": portal}
    for who, paths in allowed.items():
        for p in paths:
            r = client.get(p, headers=heads[who])
            assert r.status_code in (200, 403), f"{who} {p} -> {r.status_code} {r.text[:150]}"
            if who == "portal" or (who == "dev" and p in ("/api/projects/1", "/api/projects/tasks?mine=true")):
                assert r.status_code == 200, f"{who} {p} -> {r.status_code} {r.text[:150]}"


# ------------------------------------------------------------------------------------------------ clients
def test_duplicate_client_blocked_by_trigger(client, ceo):
    r = client.post("/api/clients", headers=ceo, json={"company_name": "CarePlus Telehealth Systems Ltd", "industry": "x y", "contact_email": f"{uuid.uuid4().hex[:6]}@dup.test"})
    assert r.status_code == 409 and r.json()["code"] == "DUPLICATE_CLIENT"


def test_fuzzy_duplicate_detection_and_atomic_merge(client, ceo, pm):
    found = client.get("/api/clients/duplicates/detect?threshold=0.6", headers=pm).json()
    assert found["total_duplicate_pairs"] >= 1
    pair = found["potential_duplicates"][0]
    primary, dup = pair["client_a"]["client_id"], pair["client_b"]["client_id"]
    before = client.get(f"/api/clients/{primary}", headers=ceo).json()
    # give the duplicate a project so we can prove re-pointing
    pid = client.post("/api/projects", headers=ceo, json={"client_id": dup, "code": "MERGE" + uuid.uuid4().hex[:3], "name": "Merge test project"}).json()["project_id"]
    m = client.post("/api/clients/merge", headers=pm, json={"primary_client_id": primary, "duplicate_client_id": dup})
    assert m.status_code == 200, m.text
    after = client.get(f"/api/clients/{primary}", headers=ceo).json()
    assert pid in [p["project_id"] for p in after["associated_projects"]]
    assert client.get(f"/api/clients/{dup}", headers=ceo).status_code == 404
    assert client.post("/api/clients/merge", headers=pm, json={"primary_client_id": primary, "duplicate_client_id": primary}).status_code == 422


def test_client_soft_delete_keeps_history(client, ceo):
    cid = client.post("/api/clients", headers=ceo, json={"company_name": f"Zebra Mining {uuid.uuid4().hex[:6]}", "industry": "Mining", "contact_email": f"{uuid.uuid4().hex[:8]}@z.test"}).json()["client_id"]
    assert client.delete(f"/api/clients/{cid}", headers=ceo).status_code == 200
    ids = [c["client_id"] for c in client.get("/api/clients?include_archived=true&page_size=100", headers=ceo).json()["clients"]]
    assert cid in ids
    assert cid not in [c["client_id"] for c in client.get("/api/clients?page_size=100", headers=ceo).json()["clients"]]


# ------------------------------------------------------------------------------------------------ tasks: dependencies / workload / history
def test_dependency_must_finish_first_and_cycles_rejected(client, ceo):
    a, b = _task(client, ceo), _task(client, ceo)
    assert client.post(f"/api/projects/tasks/{b}/dependencies", headers=ceo, json={"depends_on_task_id": a}).status_code == 201
    r = client.put(f"/api/projects/tasks/{b}/status", headers=ceo, json={"status": "completed"})
    assert r.status_code == 422 and r.json()["code"] == "DEPENDENCY_VIOLATION"
    cyc = client.post(f"/api/projects/tasks/{a}/dependencies", headers=ceo, json={"depends_on_task_id": b})
    assert cyc.status_code == 422 and cyc.json()["code"] == "DEPENDENCY_CYCLE"
    assert client.put(f"/api/projects/tasks/{a}/status", headers=ceo, json={"status": "completed"}).status_code == 200
    assert client.put(f"/api/projects/tasks/{b}/status", headers=ceo, json={"status": "completed"}).status_code == 200


def test_status_history_written_by_trigger_with_real_actor(client, ceo, pm):
    t = _task(client, ceo)
    client.put(f"/api/projects/tasks/{t}/status", headers=pm, json={"status": "in_progress"})
    hist = client.get(f"/api/projects/tasks/{t}", headers=ceo).json()["status_history"]
    assert [h["new_status"] for h in hist] == ["todo", "in_progress"]
    assert hist[-1]["changed_by"] == "dilshan"


def test_workload_limit_blocks_overallocation(client, ceo):
    r = client.post("/api/projects/tasks", headers=ceo, json={"project_id": 1, "title": "impossible", "estimated_hours": 500, "deadline": FUTURE, "assigned_to": 5})
    assert r.status_code == 422 and r.json()["code"] == "WORKLOAD_LIMIT"


def test_project_assignment_capacity_cap_100(client, ceo):
    r = client.post("/api/projects/3/assignments", headers=ceo, json={"employee_id": 2, "allocation_percentage": 30})        # dilshan already at 100
    assert r.status_code == 422 and r.json()["code"] == "CAPACITY_EXCEEDED"


def test_time_log_rolls_up_hours_and_budget(client, ceo, admin_conn):
    t = _task(client, ceo, project=2, assigned=4, hours=6)
    cur = admin_conn.cursor()
    cur.execute("SELECT budget_spent FROM project WHERE project_id = 2")
    spent0 = float(cur.fetchone()[0])
    r = client.post("/api/time-logs", headers=ceo, json={"task_id": t, "employee_id": 4, "hours_spent": 3, "is_billable": True})
    assert r.status_code == 201 and r.json()["task_total_actual_hours"] == 3.0
    cur.execute("SELECT budget_spent FROM project WHERE project_id = 2")
    assert float(cur.fetchone()[0]) == pytest.approx(spent0 + 3 * 78)                                                     # nimna: 78 / h
    client.post("/api/time-logs", headers=ceo, json={"task_id": t, "employee_id": 4, "hours_spent": 1, "is_billable": False})
    cur.execute("SELECT budget_spent FROM project WHERE project_id = 2")
    assert float(cur.fetchone()[0]) == pytest.approx(spent0 + 3 * 78)                                                     # non-billable adds no cost
    assert client.post("/api/time-logs", headers=ceo, json={"task_id": t, "employee_id": 4, "hours_spent": 0}).status_code == 422


def test_bug_resolution_timestamp_and_health(client, ceo):
    bid = client.post("/api/bugs", headers=ceo, json={"project_id": 1, "title": "Trigger test bug", "severity": "critical"}).json()["bug_id"]
    assert client.get(f"/api/bugs/{bid}", headers=ceo).json()["resolved_at"] is None
    risk_open = client.get("/api/projects/1", headers=ceo).json()["health_score"]
    assert client.put(f"/api/bugs/{bid}/status", headers=ceo, json={"status": "resolved", "resolution_notes": "fixed"}).status_code == 200
    b = client.get(f"/api/bugs/{bid}", headers=ceo).json()
    assert b["resolved_at"] is not None and b["resolution_notes"] == "fixed"
    assert client.get("/api/projects/1", headers=ceo).json()["health_score"] >= risk_open          # critical bug resolved -> health recovers
    assert client.put(f"/api/bugs/{bid}/status", headers=ceo, json={"status": "bogus"}).status_code == 422


# ------------------------------------------------------------------------------------------------ smart assignment
def test_ranking_is_transparent_and_sorted(client, pm, ceo):
    t = _task(client, ceo, hours=8, title="ranking probe")
    c = client.get(f"/api/smart-assign/candidates?task_id={t}", headers=pm).json()["candidates"]
    scores = [x["total_score"] for x in c]
    assert scores == sorted(scores, reverse=True) and c[0]["rank"] == 1
    for x in c:
        assert x["total_score"] == pytest.approx(0.5 * x["skill_match_percentage"] + 0.3 * x["workload_capacity_percentage"] + 0.2 * x["deadline_fit_percentage"], abs=0.2)


def test_skill_requirement_drives_the_ranking(client, ceo, pm, admin_conn):
    cur = admin_conn.cursor()
    t = _task(client, ceo, hours=6, title="needs playwright")
    cur.execute("INSERT INTO task_skill SELECT %s, skill_id, 4 FROM skill WHERE name = 'Test Automation (Playwright)'", (t,))
    top = client.get(f"/api/smart-assign/candidates?task_id={t}", headers=pm).json()["candidates"][0]
    assert top["name"] == "Tharushi Fernando"                                                      # the only Playwright-skilled engineer


def test_allocation_is_idempotent_and_logged(client, ceo, pm):
    t = _task(client, ceo, hours=6, title="allocate me")
    a = client.post("/api/smart-assign/allocate", headers=pm, json={"task_id": t}).json()
    b = client.post("/api/smart-assign/allocate", headers=pm, json={"task_id": t}).json()
    assert a["assigned_employee_id"] and not a["already_assigned"]
    assert b["already_assigned"] and b["assigned_employee_id"] == a["assigned_employee_id"]
    assert len(client.get(f"/api/smart-assign/suggestions/{t}", headers=pm).json()) == 3


def test_parallel_allocation_never_double_allocates(admin_conn):
    """8 managers click 'allocate' on the SAME task at the same moment -> exactly one assignment is made."""
    cur = admin_conn.cursor()
    cur.execute("INSERT INTO task (project_id, title, estimated_hours, deadline, status) VALUES (1, 'race: same task', 5, now() + interval '20 days', 'backlog') RETURNING task_id")
    task_id = cur.fetchone()[0]
    out, errors = [], []

    def worker(i):
        try:
            c = psycopg2.connect(ADMIN_URL)
            c.autocommit = True
            cc = c.cursor()
            cc.execute("CALL sp_assign_task_smart(%s, %s, NULL::int, NULL::numeric, NULL::text)", (task_id, f"manager-{i}"))
            out.append(cc.fetchone())
            c.close()
        except Exception as e:                       # pragma: no cover
            errors.append(e)

    threads = [threading.Thread(target=worker, args=(i,)) for i in range(8)]
    [t.start() for t in threads]
    [t.join() for t in threads]
    assert not errors, errors
    assert sum(1 for r in out if r[2].startswith("ASSIGNED")) == 1
    assert sum(1 for r in out if r[2].startswith("ALREADY_ASSIGNED")) == 7
    assert len({r[0] for r in out}) == 1
    cur.execute("SELECT COUNT(*) FROM task_status_history WHERE task_id = %s AND new_status = 'todo'", (task_id,))
    assert cur.fetchone()[0] == 1                                                              # one status transition, not eight


def test_parallel_allocation_of_many_tasks_respects_capacity_without_deadlock(admin_conn):
    cur = admin_conn.cursor()
    ids = []
    for i in range(12):
        cur.execute("INSERT INTO task (project_id, title, estimated_hours, deadline, status) VALUES (2, %s, 12, now() + interval '25 days', 'backlog') RETURNING task_id", (f"race many {i}",))
        ids.append(cur.fetchone()[0])
    errors = []

    def worker(tid):
        try:
            c = psycopg2.connect(ADMIN_URL)
            c.autocommit = True
            c.cursor().execute("CALL sp_assign_task_smart(%s, 'parallel', NULL::int, NULL::numeric, NULL::text)", (tid,))
            c.close()
        except Exception as e:
            errors.append(str(e))

    threads = [threading.Thread(target=worker, args=(t,)) for t in ids]
    [t.start() for t in threads]
    [t.join() for t in threads]
    assert not any("deadlock" in e.lower() for e in errors), errors
    cur.execute("""SELECT e.full_name, SUM(t.estimated_hours), e.weekly_capacity_hours * 2 FROM task t JOIN employee e ON e.employee_id = t.assigned_to
                    WHERE t.status IN ('todo','in_progress','review') GROUP BY e.employee_id HAVING SUM(t.estimated_hours) > e.weekly_capacity_hours * 2""")
    assert cur.fetchall() == []                                                                # nobody pushed past sprint capacity


# ------------------------------------------------------------------------------------------------ audit ledger
def test_audit_chain_verifies_and_detects_tampering(client, ceo):
    client.post("/api/bugs", headers=ceo, json={"project_id": 1, "title": "audit probe"})
    v = client.get("/api/audit/verify-chain", headers=ceo).json()
    assert v["is_chain_healthy"] and v["total_records"] == v["valid_records"] > 100
    victim = client.get("/api/audit/logs?limit=40", headers=ceo).json()[20]["audit_id"]
    assert client.post("/api/audit/simulate-tamper", headers=ceo, json={"audit_id": victim}).json()["result"] == "tampered"
    bad = client.get("/api/audit/verify-chain", headers=ceo).json()
    assert not bad["is_chain_healthy"] and victim in bad["broken_audit_ids"] and "TAMPERING" in bad["message"]
    assert client.post("/api/audit/restore-demo", headers=ceo, json={"audit_id": victim}).json()["result"] == "restored"
    assert client.get("/api/audit/verify-chain", headers=ceo).json()["is_chain_healthy"]


def test_ledger_is_append_only(admin_conn):
    cur = admin_conn.cursor()
    for sql in ("UPDATE audit_log SET action = 'INSERT' WHERE audit_id = 1", "DELETE FROM audit_log WHERE audit_id = 1", "TRUNCATE audit_log"):
        with pytest.raises(psycopg2.errors.RestrictViolation):
            cur.execute(sql)


def test_password_hash_never_enters_the_ledger(admin_conn):
    cur = admin_conn.cursor()
    cur.execute("SELECT COUNT(*) FROM audit_log WHERE new_data::text ILIKE '%argon2%' OR new_data ? 'password_hash'")
    assert cur.fetchone()[0] == 0


def test_concurrent_writes_never_fork_the_chain(client, ceo):
    def make(i):
        client.post("/api/bugs", headers=ceo, json={"project_id": 1, "title": f"concurrent audit {i}"})
    ts = [threading.Thread(target=make, args=(i,)) for i in range(10)]
    [t.start() for t in ts]
    [t.join() for t in ts]
    assert client.get("/api/audit/verify-chain", headers=ceo).json()["is_chain_healthy"]


# ------------------------------------------------------------------------------------------------ GitHub staging
def _issue(n, title="Crash on login", state="open", labels=("bug", "high"), **extra):
    return {"action": "opened", "issue": {"number": n, "title": title, "state": state, "labels": [{"name": l} for l in labels],
                                          "user": {"login": "octocat"}, "html_url": f"https://github.com/HelaNexus/nexus-core-mono/issues/{n}", **extra},
            "repository": {"full_name": "HelaNexus/nexus-core-mono"}}


def test_github_pipeline_staging_validation_upsert_and_duplicates(client, pm, ceo):
    n = 5000 + uuid.uuid4().int % 4000
    assert client.post("/api/github/webhook", json=_issue(n, labels=("bug", "critical", "project:finflow"))).status_code == 202
    assert client.post("/api/github/webhook", json=_issue(n, labels=("bug", "critical", "project:finflow"))).json()["status"] == "duplicate_ignored"
    assert client.post("/api/github/webhook", json={"nonsense": True}).status_code == 422
    n_pr = n + 1
    client.post("/api/github/webhook", json=_issue(n_pr, pull_request={"url": "x"}))
    n_bad = n + 2
    client.post("/api/github/webhook", json=_issue(n_bad, title="   "))
    res = client.post("/api/github/process-staging", headers=pm).json()
    assert res["synced"] >= 1 and res["rejected"] >= 2
    bugs = client.get("/api/bugs?page_size=100", headers=ceo).json()["bugs"]
    imported = next(b for b in bugs if b["github_issue_id"] == n)
    assert imported["severity"] == "critical" and imported["project_code"] == "FINFLOW"
    assert not any(b["github_issue_id"] in (n_pr, n_bad) for b in bugs)
    q = client.get("/api/github/staging-queue", headers=pm).json()["items"]
    assert any("Pull request" in (i["validation_error"] or "") for i in q if i["issue_number"] == n_pr)
    # re-delivery with changed content updates the same bug (no double entry)
    client.post("/api/github/webhook", json=_issue(n, state="closed", labels=("bug", "critical", "project:finflow")))
    client.post("/api/github/process-staging", headers=pm)
    again = [b for b in client.get("/api/bugs?page_size=100", headers=ceo).json()["bugs"] if b["github_issue_id"] == n]
    assert len(again) == 1 and again[0]["status"] == "closed"
    # identical payload processed twice -> rejected as duplicate
    client.post("/api/github/webhook", json=_issue(n, state="closed", labels=("bug", "critical", "project:finflow")))
    r2 = client.post("/api/github/process-staging", headers=pm).json()
    assert r2["rejected"] >= 1


def test_webhook_signature_enforced_when_secret_set(client, monkeypatch):
    import hashlib, hmac
    from backend.app.core.config import settings
    monkeypatch.setattr(settings, "GITHUB_WEBHOOK_SECRET", "s3cret")
    body = json.dumps(_issue(9100 + uuid.uuid4().int % 800)).encode()
    assert client.post("/api/github/webhook", content=body, headers={"Content-Type": "application/json"}).status_code == 401
    assert client.post("/api/github/webhook", content=body, headers={"Content-Type": "application/json", "X-Hub-Signature-256": "sha256=bad"}).status_code == 401
    sig = "sha256=" + hmac.new(b"s3cret", body, hashlib.sha256).hexdigest()
    assert client.post("/api/github/webhook", content=body, headers={"Content-Type": "application/json", "X-Hub-Signature-256": sig}).status_code == 202


def test_webhook_role_cannot_write_bug_table_directly(admin_conn):
    """The only door for unauthenticated GitHub data is the staging table (privileges of the login role)."""
    import psycopg2
    from backend.tests.conftest import APP_PASSWORD, _dsn
    c = psycopg2.connect(**{**_dsn, "user": "nexus_app", "password": APP_PASSWORD})
    cur = c.cursor()
    with pytest.raises(psycopg2.errors.InsufficientPrivilege):
        cur.execute("INSERT INTO bug (project_id, title) VALUES (1, 'sneaky')")
    c.close()


# ------------------------------------------------------------------------------------------------ reports
def test_weekly_report_forecast_and_exports(client, pm, ceo):
    rep = client.get("/api/projects/1/weekly-report", headers=pm).json()
    assert rep["project_code"] == "CARE" and "tasks_completed_this_week" in rep and "upcoming_deadlines" in rep
    f = client.get("/api/projects/1/forecast", headers=pm).json()
    assert {"remaining_hours", "daily_velocity_hours", "projected_completion", "on_track"} <= set(f)
    csv = client.get("/api/reports/export?report_type=sprint-burndown&format=csv", headers=pm)
    assert csv.status_code == 200 and csv.text.startswith("project_id,") and "attachment" in csv.headers["content-disposition"]
    mv = client.get("/api/reports/materialized-views/sprint-burndown", headers=pm).json()
    assert mv["records"] and mv["view_refreshed_at"]
    ran = client.post("/api/db/procedures/run/sp_refresh_all_materialized_views", headers=pm).json()
    assert ran["status"] == "executed" and ran["duration_ms"] >= 0
    assert client.post("/api/db/procedures/run/sp_purge_activity_partitions", headers=pm).status_code == 403
    assert client.post("/api/db/procedures/run/drop_everything", headers=pm).status_code == 404


def test_search_uses_trigram_matching(client, ceo):
    exact = client.get("/api/search?q=careplus&entity=clients", headers=ceo).json()
    assert exact["total_results"] >= 1
    fuzzy = client.get("/api/search?q=carepls telehelth&entity=clients&fuzzy=true", headers=ceo).json()
    assert fuzzy["total_results"] >= 1


def test_partition_lifecycle(admin_conn):
    cur = admin_conn.cursor()
    cur.execute("CALL sp_ensure_activity_partitions(1, 5)")
    cur.execute("CALL sp_ensure_activity_partitions(1, 5)")                                    # idempotent
    cur.execute("SELECT COUNT(*) FROM pg_inherits i JOIN pg_class p ON p.oid = i.inhparent WHERE p.relname = 'activity_event'")
    assert cur.fetchone()[0] >= 8
    cur.execute("CREATE TABLE activity_event_2020_01 PARTITION OF activity_event FOR VALUES FROM ('2020-01-01+00') TO ('2020-02-01+00')")
    cur.execute("CALL sp_purge_activity_partitions(6, NULL::int)")
    assert cur.fetchone()[0] >= 1
    cur.execute("SELECT to_regclass('activity_event_2020_01')")
    assert cur.fetchone()[0] is None
