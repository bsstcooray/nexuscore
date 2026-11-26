"""
NexusCore FastAPI Automated Pytest Suite
Tests authentication, Argon2 hashing, JWT verification, RBAC,
stored procedure runners, security isolation, and tamper detection.
Group AC - CS304.3 Advanced Database Management Systems
"""

import pytest
from fastapi.testclient import TestClient
from backend.app.main import app
from backend.app.security import hash_password, verify_password, create_access_token

client = TestClient(app)

# ============================================================================
# 1. SYSTEM HEALTH & DYNAMIC DATABASE DIAGNOSTICS
# ============================================================================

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
