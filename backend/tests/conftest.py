"""
Test harness. Needs a PostgreSQL SUPERUSER to build a throw-away database (nexuscore_test):

    TEST_ADMIN_DATABASE_URL=postgresql://postgres:postgres@localhost:5432/nexuscore_test   (default)

The suite re-creates the whole schema from database/*.sql + seed once per run, then drives the REAL API as the REAL restricted role.
"""
import os
import sys
from pathlib import Path

import psycopg2
import pytest

ROOT = Path(__file__).resolve().parents[2]
sys.path.insert(0, str(ROOT))

ADMIN_URL = os.getenv("TEST_ADMIN_DATABASE_URL", "postgresql://postgres:postgres@localhost:5432/nexuscore_test")
APP_PASSWORD = "nexus_app_test_password"
_dsn = psycopg2.extensions.parse_dsn(ADMIN_URL)
APP_URL = f"postgresql+psycopg2://nexus_app:{APP_PASSWORD}@{_dsn.get('host', 'localhost')}:{_dsn.get('port', '5432')}/{_dsn['dbname']}"

os.environ.update({
    "ENVIRONMENT": "test", "DEMO_TOOLS": "true", "DATABASE_URL": APP_URL, "ADMIN_DATABASE_URL": ADMIN_URL, "APP_DB_PASSWORD": APP_PASSWORD,
    "SECRET_KEY": "test-secret-key-test-secret-key-test-secret-key", "DATA_ENCRYPTION_KEY": "test-encryption-key-123456",
    "GEMINI_API_KEY": "", "GITHUB_WEBHOOK_SECRET": "",
    "BACKUP_DATABASE_URL": ADMIN_URL, "BACKUP_DIR": str(ROOT / "ops" / "backups" / "_test"),
})


def _create_database():
    maint = psycopg2.connect(**{**_dsn, "dbname": "postgres"})
    maint.autocommit = True
    with maint.cursor() as c:
        c.execute("SELECT 1 FROM pg_database WHERE datname = %s", (_dsn["dbname"],))
        if not c.fetchone():
            c.execute(f'CREATE DATABASE "{_dsn["dbname"]}"')
    maint.close()


@pytest.fixture(scope="session", autouse=True)
def database():
    _create_database()
    from database import setup_db
    setup_db.main(["--reset", "--seed", "--admin-url", ADMIN_URL, "--app-password", APP_PASSWORD])
    yield


@pytest.fixture(scope="session")
def client(database):
    from fastapi.testclient import TestClient
    from backend.app.main import app
    with TestClient(app, raise_server_exceptions=False) as c:
        yield c


@pytest.fixture(scope="session")
def admin_conn(database):
    conn = psycopg2.connect(ADMIN_URL)
    conn.autocommit = True
    yield conn
    conn.close()


_tokens: dict[str, str] = {}


def login(client, username: str, password: str = "Password123!") -> str:
    if username not in _tokens:
        r = client.post("/api/auth/login", json={"username": username, "password": password})
        assert r.status_code == 200, r.text
        _tokens[username] = r.json()["access_token"]
    return _tokens[username]


@pytest.fixture(scope="session")
def ceo(client):
    return {"Authorization": f"Bearer {login(client, 'kavindu')}"}


@pytest.fixture(scope="session")
def pm(client):
    return {"Authorization": f"Bearer {login(client, 'dilshan')}"}


@pytest.fixture(scope="session")
def dev(client):          # bimsari: database engineer, assigned to CARE, FINFLOW and LOGI
    return {"Authorization": f"Bearer {login(client, 'bimsari')}"}


@pytest.fixture(scope="session")
def dev2(client):         # tharushi: QA
    return {"Authorization": f"Bearer {login(client, 'tharushi')}"}


@pytest.fixture(scope="session")
def portal(client):       # external client user (CarePlus)
    return {"Authorization": f"Bearer {login(client, 'client')}"}
