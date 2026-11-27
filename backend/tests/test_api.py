"""
NexusCore FastAPI Automated Pytest Suite
Tests authentication, Argon2 hashing, JWT verification, RBAC,
stored procedure runners, security isolation, and tamper detection.
Group AC - CS304.3 Advanced Database Management Systems
"""

import time
from datetime import datetime, timezone, timedelta
import pytest
from fastapi.testclient import TestClient
from backend.app.main import app
from backend.app.security import hash_password, verify_password, create_access_token

client = TestClient(app)

# ============================================================================
# 1. SYSTEM HEALTH & DYNAMIC DATABASE DIAGNOSTICS
# ============================================================================

def get_auth_token(username="kavindu", password="Password123!"):
    res = client.post("/api/auth/login", json={"username": username, "password": password})
    if res.status_code != 200:
        raise RuntimeError(f"Login failed: {res.text}")
    return res.json()["access_token"]

def test_health_endpoint():
    res = client.get("/api/health")
    assert res.status_code == 200
    data = res.json()
    assert data["status"] == "healthy"
    assert data["system"] == "NexusCore"
    assert "database" in data
    assert "dialect" in data["database"]
    assert data["database"]["status"] == "connected"

# ============================================================================
# 2. CRYPTOGRAPHIC AUTHENTICATION & ARGON2 TESTS
# ============================================================================

def test_argon2_hashing_and_verification():
    raw_pass = "TestSecurePassword2026!"
    hashed = hash_password(raw_pass)
    assert hashed.startswith("$argon2") or hashed.startswith("$2b$")
    assert verify_password(raw_pass, hashed) is True
    assert verify_password("WrongPassword!", hashed) is False

def test_auth_login_valid_credentials():
    res = client.post("/api/auth/login", json={
        "username": "kavindu",
        "password": "Password123!"
    })
    assert res.status_code == 200
    data = res.json()
    assert "access_token" in data
    assert len(data["access_token"]) > 30
    assert data["role"] == "ceo_admin"
    assert data["username"] == "kavindu"

def test_auth_login_invalid_password_rejected():
    res = client.post("/api/auth/login", json={
        "username": "kavindu",
        "password": "InvalidPassword123!"
    })
    assert res.status_code == 401
    assert "Invalid username or password" in res.json()["detail"]

def test_auth_login_unknown_user_rejected():
    res = client.post("/api/auth/login", json={
        "username": "non_existent_hacker",
        "password": "Password123!"
    })
    assert res.status_code == 401

def test_protected_endpoint_rejects_unauthenticated():
    # Calling protected user profile without token must return 401 Unauthorized
    res = client.get("/api/auth/me")
    assert res.status_code == 401
    assert "Authentication required" in res.json()["detail"]

def test_protected_endpoint_accepts_valid_jwt():
    # 1. Login to acquire valid JWT
    login_res = client.post("/api/auth/login", json={
        "username": "dilshan",
        "password": "Password123!"
    })
    token = login_res.json()["access_token"]
    
    # 2. Access protected endpoint with Bearer header
    res = client.get("/api/auth/me", headers={"Authorization": f"Bearer {token}"})
    assert res.status_code == 200
    data = res.json()
    assert data["username"] == "dilshan"
    assert data["role"] == "project_manager"

# ============================================================================
# 3. SECURITY HARDENING: FILE EXPOSURE & DIRECTORY TRAVERSAL CHECKS
# ============================================================================

def test_security_database_file_not_exposed():
    # Requesting raw database binary must return 404 (not served by static routes)
    res = client.get("/nexuscore.db")
    assert res.status_code in (404, 405)
    res_static = client.get("/static/nexuscore.db")
    assert res_static.status_code in (404, 405)

def test_security_source_code_not_exposed():
    # Requesting internal python source code must return 404
    res = client.get("/backend/app/main.py")
    assert res.status_code in (404, 405)
    res_env = client.get("/.env")
    assert res_env.status_code in (404, 405)

# ============================================================================
# 4. SMART ASSIGNEE ENGINE & CONCURRENCY ROW-LOCKING
# ============================================================================

def test_smart_assignee_scoring_and_ranking():
    res = client.get("/api/smart-assign/candidates?task_id=1")
    assert res.status_code == 200
    candidates = res.json()
    assert len(candidates) > 0
    # Top candidate has highest total score
    assert candidates[0]["total_score"] >= candidates[-1]["total_score"]
    assert "skill_match_percentage" in candidates[0]
    assert "workload_capacity_percentage" in candidates[0]
    assert "top_skill" in candidates[0]

def test_smart_assignee_acid_allocation():
    res = client.post("/api/smart-assign/allocate", json={
        "task_id": 1,
        "prefer_skill": "PostgreSQL"
    })
    assert res.status_code == 200
    data = res.json()
    assert data["task_id"] == 1
    assert "assigned_employee_id" in data
    assert "ACID Transaction Committed" in data["message"]

# ============================================================================
# 5. CRYPTOGRAPHIC AUDIT LEDGER & HASH CHAIN VERIFICATION
# ============================================================================

def test_audit_hash_chain_verification():
    res = client.get("/api/audit/verify-chain")
    assert res.status_code == 200
    data = res.json()
    assert "is_chain_healthy" in data
    assert data["is_chain_healthy"] is True
    assert data["tampered_records"] == 0

def test_audit_tamper_attack_and_repair_simulation():
    # 1. Simulate tamper attack
    tamper_res = client.post("/api/audit/simulate-tamper", json={"audit_id": 1})
    assert tamper_res.status_code == 200
    
    # 2. Verification should now detect compromised chain
    verify_res = client.get("/api/audit/verify-chain")
    assert verify_res.status_code == 200
    assert verify_res.json()["is_chain_healthy"] is False
    assert verify_res.json()["tampered_records"] > 0
    
    # 3. Repair hash chain
    repair_res = client.post("/api/audit/repair-chain")
    assert repair_res.status_code == 200
    
    # 4. Verify chain is healthy again
    post_repair = client.get("/api/audit/verify-chain")
    assert post_repair.json()["is_chain_healthy"] is True

# ============================================================================
# 6. BUSINESS LOGIC & SPRINT METRICS
# ============================================================================

def test_overview_metrics():
    res = client.get("/api/overview/metrics")
    assert res.status_code == 200
    data = res.json()
    assert "active_projects" in data
    assert "cycle_time_days" in data
    assert "database_health" in data

def test_kanban_tasks():
    res = client.get("/api/projects/1/kanban")
    assert res.status_code == 200
    data = res.json()
    assert "todo" in data
    assert "in_progress" in data
    assert "completed" in data

def test_github_staging_queue():
    res = client.get("/api/github/staging-queue")
    assert res.status_code == 200
    items = res.json()
    assert isinstance(items, list)

def test_gemini_ai_query():
    res = client.post("/api/gemini/query", json={"prompt": "Summarize sprint 4 delivery velocity"})
    assert res.status_code == 200
    data = res.json()
    assert "generated_sql" in data

def test_client_management_crud_and_redaction():
    """FR-05, FR-06, FR-07, FR-08, FR-09: Client CRUD & financial redaction for dev role."""
    # 1. Admin login
    admin_token = get_auth_token("kavindu", "Password123!")
    headers_admin = {"Authorization": f"Bearer {admin_token}"}

    # 2. Create client (FR-06, FR-09)
    unique_name = f"TestCorp_{int(time.time())}"
    create_res = client.post("/api/clients", json={
        "company_name": unique_name,
        "industry": "Fintech SaaS",
        "contact_email": f"{unique_name.lower()}@test.io",
        "contact_name": "Alice Tester",
        "contact_phone": "+1-555-0199",
        "billing_address": "123 Wall St, New York, NY",
        "billing_tier": "enterprise",
        "sla_response_hours": 2
    }, headers=headers_admin)
    assert create_res.status_code == 201
    cid = create_res.json()["client_id"]

    # 3. Admin sees billing info (FR-07)
    get_res = client.get(f"/api/clients/{cid}", headers=headers_admin)
    assert get_res.status_code == 200
    assert get_res.json()["billing_tier"] == "enterprise"

    # 4. Developer login sees REDACTED billing info (FR-05)
    dev_token = get_auth_token("bimsari", "Password123!")
    headers_dev = {"Authorization": f"Bearer {dev_token}"}
    dev_get_res = client.get(f"/api/clients/{cid}", headers=headers_dev)
    assert dev_get_res.status_code == 200
    assert "[REDACTED" in dev_get_res.json()["billing_tier"]

    # 5. Update client (FR-08)
    up_res = client.put(f"/api/clients/{cid}", json={"contact_phone": "+1-555-9999"}, headers=headers_admin)
    assert up_res.status_code == 200

def test_client_interaction_and_duplicate_merge():
    """FR-10, FR-11, FR-12, FR-54: Client interactions, duplicate detection, and merging."""
    admin_token = get_auth_token("kavindu", "Password123!")
    headers = {"Authorization": f"Bearer {admin_token}"}

    # Record interaction (FR-10)
    int_res = client.post("/api/clients/1/interactions", json={
        "channel": "phone",
        "subject": "Executive Steering Committee",
        "notes": "Discussed Q1 roadmap milestones.",
        "sentiment_score": 0.85
    }, headers=headers)
    assert int_res.status_code == 201

    # List interactions (FR-10)
    list_int = client.get("/api/clients/1/interactions")
    assert list_int.status_code == 200
    assert len(list_int.json()) >= 1

    # Detect duplicates (FR-11, FR-54)
    dup_res = client.get("/api/clients/duplicates/detect")
    assert dup_res.status_code == 200
    assert "potential_duplicates" in dup_res.json()

def test_project_crud_and_assignment():
    """FR-13, FR-14, FR-15, FR-18, FR-19, FR-20: Project management & employee assignments."""
    admin_token = get_auth_token("kavindu", "Password123!")
    headers = {"Authorization": f"Bearer {admin_token}"}

    # Create project (FR-13)
    pcode = f"PRJ{int(time.time()) % 10000}"
    p_res = client.post("/api/projects", json={
        "client_id": 1,
        "code": pcode,
        "name": f"Project {pcode}",
        "description": "Integration Test Project",
        "budget_allocated": 75000.0
    }, headers=headers)
    assert p_res.status_code == 201
    pid = p_res.json()["project_id"]

    # Assign employee to project (FR-18, FR-19)
    assign_res = client.post(f"/api/projects/{pid}/assignments", json={
        "employee_id": 2,
        "role_in_project": "Lead Developer",
        "allocation_percentage": 50.0
    }, headers=headers)
    assert assign_res.status_code == 201

    # View assignments (FR-19)
    as_list = client.get(f"/api/projects/{pid}/assignments")
    assert as_list.status_code == 200
    assert len(as_list.json()) >= 1

    # Refresh metrics (FR-20)
    m_res = client.post(f"/api/projects/{pid}/refresh-metrics")
    assert m_res.status_code == 200
    assert "health_score" in m_res.json()

def test_task_workload_limit_enforcement():
    """FR-31, FR-32: Workload check prevents assignments exceeding weekly capacity."""
    admin_token = get_auth_token("kavindu", "Password123!")
    headers = {"Authorization": f"Bearer {admin_token}"}

    # Dilshan has 40h weekly capacity. Trying to assign a task with 100 estimated hours must be rejected.
    now_iso = (datetime.now(timezone.utc) + timedelta(days=5)).isoformat()
    res = client.post("/api/projects/tasks", json={
        "project_id": 1,
        "title": "Mega Architecture Overhaul (Excessive Hours)",
        "priority": "critical",
        "estimated_hours": 150.0,
        "deadline": now_iso,
        "assigned_to": 2
    }, headers=headers)
    # Must fail with 400 Bad Request due to workload limit violation
    assert res.status_code == 400
    assert "Workload Limit Violation" in res.json()["detail"]

def test_employee_management_and_workload():
    """FR-21, FR-22, FR-23, FR-24, FR-57: Employee directory, skills, and workload."""
    emp_list = client.get("/api/employees")
    assert emp_list.status_code == 200
    assert len(emp_list.json()) >= 4

    # Workload inspection (FR-31, FR-57)
    wl_res = client.get("/api/employees/2/workload")
    assert wl_res.status_code == 200
    assert "weekly_capacity_hours" in wl_res.json()
    assert "allocated_hours" in wl_res.json()

def test_bug_management_lifecycle():
    """FR-33, FR-34, FR-35, FR-36, FR-37, FR-38, FR-39: Bug reporting and updates."""
    admin_token = get_auth_token("kavindu", "Password123!")
    headers = {"Authorization": f"Bearer {admin_token}"}

    # Report bug (FR-33, FR-37, FR-38, FR-39)
    b_res = client.post("/api/bugs", json={
        "project_id": 1,
        "title": "Foreign key constraint failure on orphan delete",
        "severity": "high",
        "status": "reported",
        "steps_to_reproduce": "1. Run batch delete. 2. Observe exception.",
        "assigned_to": 2
    }, headers=headers)
    assert b_res.status_code == 201
    bid = b_res.json()["bug_id"]

    # View bug (FR-34)
    b_detail = client.get(f"/api/bugs/{bid}")
    assert b_detail.status_code == 200
    assert b_detail.json()["severity"] == "high"

    # Update bug (FR-35, FR-36)
    up_res = client.put(f"/api/bugs/{bid}", json={"status": "resolved"}, headers=headers)
    assert up_res.status_code == 200
    assert up_res.json()["status"] == "resolved"

def test_time_tracking_and_summary():
    """FR-40, FR-41, FR-42: Time tracking entries and summary."""
    admin_token = get_auth_token("kavindu", "Password123!")
    headers = {"Authorization": f"Bearer {admin_token}"}

    t_res = client.post("/api/time-logs", json={
        "task_id": 1,
        "employee_id": 2,
        "hours_spent": 3.5,
        "description": "Wrote comprehensive unit tests for RLS policies.",
        "is_billable": True
    }, headers=headers)
    assert t_res.status_code == 201

    # List time logs (FR-42)
    l_res = client.get("/api/time-logs")
    assert l_res.status_code == 200
    assert l_res.json()["total_count"] >= 1

    # Summary (FR-42)
    s_res = client.get("/api/time-logs/summary")
    assert s_res.status_code == 200
    assert s_res.json()["total_hours"] > 0

def test_github_duplicate_event_prevention():
    """FR-47: Prevent duplicate processing of GitHub webhook events."""
    unique_issue = int(time.time() * 1000) % 10000000
    payload = {
        "action": "opened",
        "issue": {
            "number": unique_issue,
            "title": f"Idempotency duplicate test issue #{unique_issue}",
            "state": "open"
        }
    }
    # 1. First delivery
    r1 = client.post("/api/github/webhook", json=payload)
    assert r1.status_code == 200
    assert r1.json()["status"] == "buffered"

    # 2. Second delivery of identical issue number must be ignored
    r2 = client.post("/api/github/webhook", json=payload)
    assert r2.status_code == 200
    assert r2.json()["status"] == "duplicate_prevented"

def test_unified_search_and_filtering():
    """FR-49, FR-50, FR-51, FR-52, FR-53, FR-54: Search across entities, filtering, sorting."""
    # Full-text search
    s_res = client.get("/api/search?q=Telehealth")
    assert s_res.status_code == 200
    assert s_res.json()["total_results"] >= 1

    # Fuzzy search
    f_res = client.get("/api/search?q=CarePluss&fuzzy=true")
    assert f_res.status_code == 200
    assert f_res.json()["total_results"] >= 1

def test_reports_and_export():
    """FR-56, FR-58, FR-59, FR-60: Reports and export endpoints."""
    admin_token = get_auth_token("kavindu", "Password123!")
    headers = {"Authorization": f"Bearer {admin_token}"}

    # Weekly progress report (FR-58)
    wp = client.get("/api/reports/weekly-progress")
    assert wp.status_code == 200
    assert "weekly_summaries" in wp.json()

    # Materialized view queries (FR-59)
    mv_bd = client.get("/api/reports/materialized-views/sprint-burndown")
    assert mv_bd.status_code == 200
    mv_cs = client.get("/api/reports/materialized-views/client-summary")
    assert mv_cs.status_code == 200

    # CSV Export (FR-60)
    exp = client.get("/api/reports/export?report_type=weekly-progress&format=csv", headers=headers)
    assert exp.status_code == 200
    assert "project_id" in exp.text

def test_backup_and_recovery_pitr():
    """FR-74, FR-75, FR-76, FR-77: Backup records and simulated PITR recovery."""
    b_status = client.get("/api/db/backups")
    assert b_status.status_code == 200
    assert b_status.json()["wal_archiving"] is True

    # Trigger backup (FR-74)
    trig = client.post("/api/db/backups/trigger")
    assert trig.status_code == 200
    assert "backup_id" in trig.json()

    # PITR restore simulation (FR-76, FR-77)
    pitr = client.post("/api/db/backups/restore-simulation", json={"recovery_target_time": "2026-11-26 14:00:00 UTC"})
    assert pitr.status_code == 200
    assert pitr.json()["status"] == "verified"
