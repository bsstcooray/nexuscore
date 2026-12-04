"""Authentication, sessions, lock-out, MFA, role matrix, row-level security."""
import pyotp
import pytest

from backend.tests.conftest import login

PUBLIC = {"/api/health"}


def test_every_api_route_requires_authentication(client):
    """Walks the OpenAPI document (every route the app really exposes) and calls each one with no token."""
    from backend.app.main import app
    checked = 0
    for path, ops in app.openapi()["paths"].items():
        if path in PUBLIC or path in ("/api/auth/login", "/api/github/webhook"):
            continue
        concrete = path.replace("{task_id}", "1").replace("{project_id}", "1").replace("{client_id}", "1").replace("{employee_id}", "1") \
                       .replace("{bug_id}", "1").replace("{user_id}", "1").replace("{alert_id}", "1").replace("{depends_on}", "1") \
                       .replace("{proc_name}", "sp_refresh_all_materialized_views").replace("{name}", "sprint-burndown") \
                       .replace("{key}", "client_fuzzy_search").replace("{entity_name}", "task")
        for method in ops:
            m = method.upper()
            if m not in ("GET", "POST", "PUT", "DELETE"):
                continue
            resp = client.request(m, concrete, json={} if m in ("POST", "PUT") else None)
            assert resp.status_code in (401, 422), f"{m} {path} answered {resp.status_code} without a token"
            assert client.request(m, concrete, headers={"Authorization": "Bearer x.y.z"}, json={} if m in ("POST", "PUT") else None).status_code in (401, 422)
            checked += 1
    assert checked > 60, checked


def test_bad_token_rejected(client):
    assert client.get("/api/projects", headers={"Authorization": "Bearer not.a.jwt"}).status_code == 401


def test_wrong_password_and_unknown_user_same_message(client):
    a = client.post("/api/auth/login", json={"username": "kavindu", "password": "nope"})
    b = client.post("/api/auth/login", json={"username": "ghost", "password": "nope"})
    assert a.status_code == b.status_code == 401 and a.json() == b.json()


def test_lockout_then_admin_unlock(client, ceo):
    for _ in range(5):
        client.post("/api/auth/login", json={"username": "chamath", "password": "wrong"})
    r = client.post("/api/auth/login", json={"username": "chamath", "password": "Password123!"})
    assert r.status_code == 403 and "locked" in r.json()["detail"].lower()
    users = client.get("/api/auth/users", headers=ceo).json()
    uid = next(u["user_id"] for u in users if u["username"] == "chamath")
    assert client.post(f"/api/auth/users/{uid}/unlock", headers=ceo).status_code == 200
    assert client.post("/api/auth/login", json={"username": "chamath", "password": "Password123!"}).status_code == 200


def test_logout_revokes_token_server_side(client):
    r = client.post("/api/auth/login", json={"username": "nimna", "password": "Password123!"})
    h = {"Authorization": f"Bearer {r.json()['access_token']}"}
    assert client.get("/api/auth/me", headers=h).status_code == 200
    assert client.post("/api/auth/logout", headers=h).status_code == 200
    assert client.get("/api/auth/me", headers=h).status_code == 401          # signature still valid, session revoked


def test_password_hash_is_argon2_and_token_not_stored(client, admin_conn):
    cur = admin_conn.cursor()
    cur.execute("SELECT password_hash FROM app_user WHERE username = 'kavindu'")
    assert cur.fetchone()[0].startswith("$argon2id$")
    tok = login(client, "kavindu")
    cur.execute("SELECT COUNT(*) FROM user_session WHERE token_hash = %s", (tok,))
    assert cur.fetchone()[0] == 0                                              # only the SHA-256 is stored, never the token


def test_mfa_secret_encrypted_and_enforced(client, admin_conn):
    r = client.post("/api/auth/login", json={"username": "tharushi", "password": "Password123!"})
    h = {"Authorization": f"Bearer {r.json()['access_token']}"}
    secret = client.post("/api/auth/mfa/setup", headers=h).json()["secret"]
    cur = admin_conn.cursor()
    cur.execute("SELECT mfa_secret FROM app_user WHERE username = 'tharushi'")
    stored = cur.fetchone()[0]
    assert secret not in stored and len(stored) > len(secret)                  # ciphertext (pgcrypto), not the TOTP secret
    assert client.post("/api/auth/mfa/verify", headers=h, json={"code": "000000"}).status_code == 400
    assert client.post("/api/auth/mfa/verify", headers=h, json={"code": pyotp.TOTP(secret).now()}).status_code == 200
    need = client.post("/api/auth/login", json={"username": "tharushi", "password": "Password123!"}).json()
    assert need["mfa_required"] is True and need["access_token"] == ""
    ok = client.post("/api/auth/login", json={"username": "tharushi", "password": "Password123!", "totp_code": pyotp.TOTP(secret).now()})
    assert ok.status_code == 200 and ok.json()["access_token"]
    cur.execute("UPDATE app_user SET mfa_enabled = false, mfa_secret = NULL WHERE username = 'tharushi'")   # leave the seed account usable


# ------------------------------------------------------------------------------------------------- role matrix
@pytest.mark.parametrize("who,method,path,expected", [
    ("dev", "GET", "/api/audit/logs", 403), ("dev", "GET", "/api/audit/verify-chain", 403), ("dev", "GET", "/api/db/objects", 403),
    ("dev", "GET", "/api/clients", 403), ("dev", "GET", "/api/auth/users", 403), ("dev", "POST", "/api/db/sql/execute", 403),
    ("dev", "GET", "/api/reports/materialized-views/client-summary", 403), ("dev", "GET", "/api/telemetry/alerts", 403),
    ("dev", "GET", "/api/github/staging-queue", 403), ("dev", "POST", "/api/github/process-staging", 403),
    ("dev", "POST", "/api/smart-assign/allocate", 403), ("dev", "GET", "/api/smart-assign/candidates?task_id=7", 403),
    ("pm", "GET", "/api/audit/verify-chain", 403), ("pm", "GET", "/api/audit/logs", 403), ("pm", "GET", "/api/auth/users", 403),
    ("pm", "GET", "/api/reports/materialized-views/client-summary", 403), ("pm", "POST", "/api/db/sql/execute", 403),
    ("pm", "GET", "/api/db/schema/entities", 403), ("pm", "POST", "/api/employees", 403),
    ("portal", "GET", "/api/bugs", 403), ("portal", "GET", "/api/time-logs", 403), ("portal", "GET", "/api/employees", 403),
    ("portal", "GET", "/api/clients", 403), ("portal", "GET", "/api/overview/metrics", 403), ("portal", "GET", "/api/gemini/status", 403),
    ("ceo", "GET", "/api/audit/verify-chain", 200), ("pm", "GET", "/api/clients", 200), ("pm", "GET", "/api/telemetry/alerts", 200),
    ("dev", "GET", "/api/projects", 200), ("portal", "GET", "/api/projects", 200),
])
def test_role_matrix(client, request, who, method, path, expected):
    h = request.getfixturevalue(who)
    r = client.request(method, path, headers=h, json={} if method == "POST" else None)
    assert r.status_code == expected, f"{who} {method} {path} -> {r.status_code} {r.text[:120]}"


def test_developer_never_sees_finance(client, dev, pm):
    for p in client.get("/api/projects", headers=dev).json():
        assert p["budget_allocated"].startswith("[REDACTED") and p["budget_spent"].startswith("[REDACTED")
    for e in client.get("/api/employees", headers=dev).json():
        assert isinstance(e["hourly_rate"], str) and e["hourly_rate"].startswith("[REDACTED")
    for p in client.get("/api/projects", headers=pm).json():
        assert isinstance(p["budget_allocated"], float)
    assert isinstance(client.get("/api/employees", headers=pm).json()[0]["hourly_rate"], float)


def test_database_itself_hides_finance_columns(admin_conn):
    """Not Python: even a hand-written query as the developer role is refused by PostgreSQL."""
    import psycopg2
    from backend.tests.conftest import APP_PASSWORD, _dsn
    conn = psycopg2.connect(**{**_dsn, "user": "nexus_app", "password": APP_PASSWORD})
    cur = conn.cursor()
    cur.execute("SET LOCAL ROLE nexus_dev")
    with pytest.raises(psycopg2.errors.InsufficientPrivilege):
        cur.execute("SELECT budget_allocated FROM project")
    conn.rollback()
    cur = conn.cursor()
    cur.execute("SET LOCAL ROLE nexus_dev")
    with pytest.raises(psycopg2.errors.InsufficientPrivilege):
        cur.execute("SELECT * FROM audit_log")
    conn.rollback()
    cur = conn.cursor()                                           # no role at all -> no rows, not "everything"
    with pytest.raises(psycopg2.errors.InsufficientPrivilege):
        cur.execute("SELECT * FROM task")
    conn.close()


def test_developer_rls_own_time_logs_only(client, dev):
    logs = client.get("/api/time-logs?page_size=100", headers=dev).json()["time_logs"]
    assert logs and {l["employee_name"] for l in logs} == {"Bimsari Perera"}


def test_developer_cannot_touch_someone_elses_task(client, dev, ceo):
    tasks = client.get("/api/projects/tasks?assigned_to=2", headers=ceo).json()      # dilshan's tasks
    assert tasks
    r = client.put(f"/api/projects/tasks/{tasks[0]['task_id']}/status", headers=dev, json={"status": "review"})
    assert r.status_code == 404                                                      # RLS makes the row invisible


def test_developer_cannot_log_time_for_someone_else(client, dev, ceo):
    t = client.get("/api/projects/tasks?assigned_to=3", headers=ceo).json()[0]["task_id"]
    r = client.post("/api/time-logs", headers=dev, json={"task_id": t, "employee_id": 2, "hours_spent": 1})
    assert r.status_code == 201
    mine = client.get("/api/time-logs?page_size=100", headers=dev).json()["time_logs"]
    assert all(l["employee_name"] == "Bimsari Perera" for l in mine)                 # employee_id in the body was ignored


def test_client_portal_sees_only_own_company(client, portal):
    projects = client.get("/api/projects", headers=portal).json()
    codes = [p["code"] for p in projects]
    assert "CARE" in codes and "FINFLOW" not in codes and "LOGI" not in codes
    assert client.get("/api/projects/2", headers=portal).status_code == 404          # FINFLOW belongs to another client
    tasks = client.get("/api/projects/tasks", headers=portal).json()
    assert tasks and all(t["project_code"] in codes for t in tasks) and "FINFLOW" not in {t["project_code"] for t in tasks}
    assert client.post("/api/projects/tasks", headers=portal, json={"project_id": 1, "title": "x", "deadline": "2030-01-01T00:00:00Z"}).status_code == 403


def test_sql_injection_attempts_are_inert(client, ceo):
    r = client.get("/api/search", params={"q": "'; DROP TABLE client; --"}, headers=ceo)
    assert r.status_code == 200
    assert client.get("/api/clients", headers=ceo).json()["total_count"] >= 3
    assert client.post("/api/auth/login", json={"username": "' OR 1=1 --", "password": "x"}).status_code == 401


def test_dotenv_inline_comments_do_not_leak_into_values(tmp_path, monkeypatch):
    """Regression: 'KEY=value   # comment' once produced a database name containing the comment."""
    from backend.app.core.config import _load_dotenv
    f = tmp_path / ".env"
    f.write_text("X_URL=postgresql://u:p%23w@h:5432/db   # restricted role\n# whole-line comment\nX_QUOTED=\"a b\"  # note\nX_HASH=pa#ss\n")
    for k in ("X_URL", "X_QUOTED", "X_HASH"):
        monkeypatch.delenv(k, raising=False)
    _load_dotenv(f)
    import os
    assert os.environ["X_URL"] == "postgresql://u:p%23w@h:5432/db"
    assert os.environ["X_QUOTED"] == "a b"
    assert os.environ["X_HASH"] == "pa#ss"                      # a '#' without preceding whitespace is part of the value
    for k in ("X_URL", "X_QUOTED", "X_HASH"):
        os.environ.pop(k, None)


def test_production_mode_refuses_placeholder_secrets_and_disables_demo_tools():
    from backend.app.core.config import Settings
    s = Settings()
    s.ENVIRONMENT, s.SECRET_KEY, s.DATA_ENCRYPTION_KEY = "production", "change-me", "short"
    with pytest.raises(RuntimeError, match="SECRET_KEY"):
        s.validate()
    s.SECRET_KEY, s.DATA_ENCRYPTION_KEY = "x" * 48, "y" * 32
    s.validate()                                                    # strong keys are accepted
    import os, subprocess, sys
    out = subprocess.run([sys.executable, "-c", "from backend.app.core.config import settings; print(settings.DEMO_TOOLS)"],
                         env={**os.environ, "ENVIRONMENT": "production", "DEMO_TOOLS": "true"}, capture_output=True, text=True, cwd=str(__import__("pathlib").Path(__file__).resolve().parents[2]))
    assert out.stdout.strip() == "False"                            # DEMO_TOOLS=true is ignored in production


def test_health_reports_demo_mode_for_the_login_page(client):
    h = client.get("/api/health").json()
    assert h["status"] == "healthy" and h["demo_tools"] is True
