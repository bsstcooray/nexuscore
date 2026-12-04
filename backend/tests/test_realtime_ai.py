"""Telemetry -> trigger -> LISTEN/NOTIFY -> WebSocket, and the Gemini safety pipeline (demo mode, no network)."""
import queue
import threading
import time

import pytest

from backend.app.services import gemini


def _start(client, h, employee=None):
    r = client.post("/api/telemetry/session/start", headers=h, json={"employee_id": employee})
    assert r.status_code in (200, 201), r.text
    return r.json()["session_id"]


def test_non_work_time_raises_alert_and_pushes_websocket(client, dev2, pm):
    sid = _start(client, dev2)                                                        # tharushi
    assert client.post("/api/telemetry/heartbeat", headers=dev2, json={"session_id": sid, "process_name": "Code.exe", "window_title": "app.py", "duration_seconds": 60}).json()["is_productive"] is True
    from starlette.testclient import TestClient
    token = pm["Authorization"].split()[1]
    got: "queue.Queue" = queue.Queue()

    with client.websocket_connect(f"/ws/alerts?token={token}") as ws:
        assert ws.receive_json()["type"] == "connected"

        def reader():
            try:
                got.put(ws.receive_json())
            except Exception as e:
                got.put(e)

        t = threading.Thread(target=reader, daemon=True)
        t.start()
        a = client.post("/api/telemetry/heartbeat", headers=dev2, json={"session_id": sid, "process_name": "chrome", "window_title": "YouTube - lofi mix", "duration_seconds": 200}).json()
        assert a["is_productive"] is False and a["alert_raised"] is False             # 200 s < 300 s threshold
        b = client.post("/api/telemetry/heartbeat", headers=dev2, json={"session_id": sid, "process_name": "chrome", "window_title": "YouTube - lofi mix", "duration_seconds": 150}).json()
        assert b["alert_raised"] is True                                                # 350 s >= 300 s -> trigger inserted an ALERT
        msg = got.get(timeout=8)
        t.join(timeout=2)
    assert not isinstance(msg, Exception), msg
    assert msg["type"] == "alert" and "non-work" in msg["data"]["description"] and msg["data"]["employee_name"] == "Tharushi Fernando"
    alerts = client.get("/api/telemetry/alerts?alert_status=active", headers=pm).json()["alerts"]
    assert any(x["session_id"] == sid for x in alerts)
    again = client.post("/api/telemetry/heartbeat", headers=dev2, json={"session_id": sid, "process_name": "chrome", "window_title": "Netflix", "duration_seconds": 100}).json()
    assert again["alert_raised"] is False                                               # one active alert per session, no spam
    aid = next(x["alert_id"] for x in alerts if x["session_id"] == sid)
    assert client.post(f"/api/telemetry/alerts/{aid}/acknowledge", headers=pm).status_code == 200
    stop = client.post("/api/telemetry/session/stop", headers=dev2, json={"session_id": sid}).json()
    assert stop["total_duration_minutes"] >= 8


def test_only_managers_receive_alerts_and_sockets_need_valid_token(client, dev):
    from starlette.websockets import WebSocketDisconnect
    for tok in ("garbage", dev["Authorization"].split()[1]):
        with pytest.raises(WebSocketDisconnect):
            with client.websocket_connect(f"/ws/alerts?token={tok}") as ws:
                ws.receive_json()
    assert client.get("/api/telemetry/alerts", headers=dev).status_code == 403


def test_developer_cannot_report_for_another_employee(client, dev, dev2):
    sid = _start(client, dev2)
    r = client.post("/api/telemetry/heartbeat", headers=dev, json={"session_id": sid, "process_name": "Code.exe", "duration_seconds": 30})
    assert r.status_code in (403, 404, 422), r.text
    client.post("/api/telemetry/session/stop", headers=dev2, json={"session_id": sid})


def test_heartbeat_stores_process_and_title_only(admin_conn):
    cur = admin_conn.cursor()
    cur.execute("SELECT column_name FROM information_schema.columns WHERE table_name = 'activity_event'")
    cols = {r[0] for r in cur.fetchall()}
    assert not ({"keystrokes", "screenshot", "keylog", "clipboard"} & cols)           # privacy by design (PDPA No. 9 of 2022)


# ------------------------------------------------------------------------------------------------ Gemini agent
def test_gemini_demo_mode_answers_and_logs(client, ceo, pm, dev):
    r = client.post("/api/gemini/query", headers=pm, json={"prompt": "Show me unresolved critical bugs"}).json()
    assert r["mode"] == "demo" and r["status"] == "success" and r["rows"] and "ai_v_bugs" in r["generated_sql"]
    assert "DEMO MODE" in r["response_summary"]
    client.post("/api/gemini/query", headers=dev, json={"prompt": "who has the highest workload"})
    ceo_logs = client.get("/api/gemini/logs?limit=50", headers=ceo).json()
    assert len(ceo_logs) >= 2
    dev_logs = client.get("/api/gemini/logs?limit=50", headers=dev).json()
    assert dev_logs and len(dev_logs) < len(ceo_logs)                                  # RLS: developers only see their own prompts


@pytest.mark.parametrize("sql", [
    "DELETE FROM task", "SELECT 1; DROP TABLE task", "SELECT * FROM app_user", "SELECT password_hash FROM app_user",
    "SELECT * FROM ai_v_tasks; SELECT 1", "SELECT * FROM audit_log", "WITH x AS (DELETE FROM task RETURNING *) SELECT * FROM x",
    "SELECT pg_read_file('/etc/passwd')", "SELECT * FROM ai_v_tasks -- comment", "SELECT current_setting('app.demo_tools')",
    "UPDATE task SET status='completed'", "SELECT * FROM project", "SELECT budget_allocated FROM project",
])
def test_gemini_safety_filter_rejects(sql):
    with pytest.raises(gemini.Rejected):
        gemini.validate_sql(sql)


def test_even_if_filter_is_bypassed_the_database_role_refuses(client, ceo):
    """Defence in depth: nexus_ai_ro can read ai_v_* views and nothing else."""
    import psycopg2
    from backend.tests.conftest import APP_PASSWORD, _dsn
    c = psycopg2.connect(**{**_dsn, "user": "nexus_app", "password": APP_PASSWORD})
    for sql in ("SELECT * FROM project", "SELECT * FROM app_user", "SELECT * FROM audit_log", "DELETE FROM task"):
        cur = c.cursor()
        cur.execute("SET LOCAL ROLE nexus_ai_ro")
        with pytest.raises(psycopg2.errors.InsufficientPrivilege):
            cur.execute(sql)
        c.rollback()
    cur = c.cursor()
    cur.execute("SET LOCAL ROLE nexus_ai_ro")
    cur.execute("SELECT COUNT(*) FROM ai_v_projects")
    assert cur.fetchone()[0] >= 3
    c.close()


def test_sql_console_is_read_only_and_view_limited(client, ceo):
    ok = client.post("/api/db/sql/execute", headers=ceo, json={"query": "SELECT code, name FROM ai_v_projects ORDER BY code"})
    assert ok.status_code == 200 and ok.json()["row_count"] >= 3
    for bad in ("DELETE FROM task", "SELECT * FROM app_user", "select 1; select 2", "DELETE  FROM   task"):
        assert client.post("/api/db/sql/execute", headers=ceo, json={"query": bad}).status_code == 400


def test_sprint_summary_uses_database_facts(client, pm):
    r = client.post("/api/gemini/sprint-summary", headers=pm, json={"project_code": "CARE"}).json()
    assert r["facts"]["sprints"] and "DEMO MODE" in r["summary"]


# ------------------------------------------------------------------------------------------------ evidence endpoints
def test_db_objects_match_the_proposal(client, ceo):
    o = client.get("/api/db/objects", headers=ceo).json()
    assert o["tables"] == 27 and o["triggers"] >= 12 and o["stored_procedures"] >= 6 and o["materialized_views"] >= 5
    assert o["rls_policies"] >= 30 and o["partitions"] >= 5
    assert {"nexus_ceo", "nexus_pm", "nexus_dev", "nexus_client", "nexus_ai_ro", "nexus_app"} <= set(o["roles"])
    e = client.get("/api/db/schema/entities", headers=ceo).json()
    assert e["total_entities"] == 27 and len(e["groups"]) == 6
    d = client.get("/api/db/schema/entity/task", headers=ceo).json()
    assert d["columns"] and d["triggers"] and any(c["type"] == "CHECK" for c in d["constraints"])


def test_overview_numbers_are_real(client, ceo):
    m = client.get("/api/overview/metrics", headers=ceo).json()
    assert m["total_projects"] >= 3 and m["database_health"]["version"].startswith("PostgreSQL")
    assert 0 <= m["database_health"]["cache_hit_ratio"] <= 100 and m["database_health"]["ping_ms"] >= 0
    b = client.get("/api/overview/burndown", headers=ceo).json()
    assert len(b["burndown_points"]) >= 2


def test_explain_benchmark_runs(client, ceo):
    r = client.get("/api/db/explain/open_tasks_by_assignee", headers=ceo).json()
    assert r["with_indexes"]["execution_ms"] is not None and r["forced_seq_scan"]["execution_ms"] is not None


def test_real_backup_and_restore_drill(client, ceo):
    """pg_dump -> verify -> restore into a scratch database -> compare rows -> verify the audit chain on the restored copy."""
    import shutil
    if not (shutil.which("pg_dump") and shutil.which("pg_restore")):
        pytest.skip("PostgreSQL client tools not installed")
    b = client.post("/api/db/backups/trigger", headers=ceo)
    assert b.status_code == 200 and b.json()["integrity"] == "pg_restore --list OK" and len(b.json()["sha256"]) == 64
    r = client.post("/api/db/backups/restore-simulation", headers=ceo)
    assert r.status_code == 200, r.text
    d = r.json()
    assert d["audit_chain_healthy_after_restore"] is True
    assert d["restored_row_counts"]["task"] >= 14 and d["restored_row_counts"]["audit_log"] > 100
    status = client.get("/api/db/backups", headers=ceo).json()
    assert status["logical_backups"] and "pitr_ready" in status
    shutil.rmtree(__import__("pathlib").Path(__import__("os").environ["BACKUP_DIR"]), ignore_errors=True)
