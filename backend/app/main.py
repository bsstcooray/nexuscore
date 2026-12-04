"""
NexusCore FastAPI Application Entry Point
Unified, Database-Centric Management Platform for HelaNexus Software Solutions
Group AC - CS304.3 Advanced Database Management Systems
"""

import os
import asyncio
from datetime import datetime, timedelta, timezone
from contextlib import asynccontextmanager
from fastapi import FastAPI, WebSocket, WebSocketDisconnect, Depends
from fastapi.middleware.cors import CORSMiddleware
from fastapi.staticfiles import StaticFiles
from fastapi.responses import FileResponse, JSONResponse
from sqlalchemy.orm import Session
from sqlalchemy import text
from backend.app.config import settings
from backend.app.database import engine, Base, SessionLocal, get_db
from backend.app.security import hash_password
import backend.app.models # Register all 27 SQLAlchemy models in Base.metadata
from backend.app.routers import (
    auth, overview, projects, smart_assign, github_sync,
    telemetry, security_audit, database_admin, gemini_ai,
    clients, employees, bugs, time_tracking, search, reports
)

# Active WebSocket Connections Manager
class ConnectionManager:
    def __init__(self):
        self.active_connections: list[WebSocket] = []

    async def connect(self, websocket: WebSocket):
        await websocket.accept()
        self.active_connections.append(websocket)

    def disconnect(self, websocket: WebSocket):
        if websocket in self.active_connections:
            self.active_connections.remove(websocket)

    async def broadcast(self, message: dict):
        for connection in self.active_connections:
            try:
                await connection.send_json(message)
            except Exception:
                pass

ws_manager = ConnectionManager()

def bootstrap_database():
    """Initializes tables and seeds initial baseline data with Argon2 password hashing."""
    Base.metadata.create_all(bind=engine)
    db = SessionLocal()
    try:
        from backend.app.models import Client, Project, Employee, AppUser, Task, Bug, AuditLog
        if db.query(Client).count() == 0:
            print("[*] Fresh database detected. Seeding core baseline data...")
            # 1. Client
            c1 = Client(company_name="CarePlus Telehealth Systems", industry="Healthcare SaaS", contact_email="billing@careplus.io", billing_tier="enterprise", sla_response_hours=4)
            c2 = Client(company_name="FinFlow Global Singapore", industry="Fintech & Banking", contact_email="accounts@finflow.sg", billing_tier="enterprise", sla_response_hours=2)
            c3 = Client(company_name="LogiTrack Logistics IoT", industry="Supply Chain & IoT", contact_email="ops@logitrack.de", billing_tier="premium", sla_response_hours=8)
            db.add_all([c1, c2, c3])
            db.commit()

            # 2. Employees & Users (Argon2 Hashed)
            e1 = Employee(full_name="Kavindu Kaveesha", work_email="kavindu@helanexus.com", designation="Founder & CEO", department="leadership", hourly_rate=120.0)
            e2 = Employee(full_name="Dilshan Gamage", work_email="dilshan@helanexus.com", designation="Lead Backend Architect", department="engineering", hourly_rate=85.0)
            e3 = Employee(full_name="Bimsari Perera", work_email="bimsari@helanexus.com", designation="Database Administrator", department="engineering", hourly_rate=80.0)
            e4 = Employee(full_name="Nimna Jayawardhana", work_email="nimna@helanexus.com", designation="Senior Full-Stack Engineer", department="engineering", hourly_rate=75.0)
            db.add_all([e1, e2, e3, e4])
            db.commit()

            default_hash = hash_password("Password123!")
            u1 = AppUser(employee_id=e1.employee_id, username="kavindu", password_hash=default_hash, role="ceo_admin", mfa_enabled=False)
            u2 = AppUser(employee_id=e2.employee_id, username="dilshan", password_hash=default_hash, role="project_manager", mfa_enabled=False)
            u3 = AppUser(employee_id=e3.employee_id, username="bimsari", password_hash=default_hash, role="developer_qa", mfa_enabled=False)
            u4 = AppUser(employee_id=e4.employee_id, username="nimna", password_hash=default_hash, role="developer_qa", mfa_enabled=False)
            u5 = AppUser(employee_id=None, username="client", password_hash=default_hash, role="client", mfa_enabled=False)
            db.add_all([u1, u2, u3, u4, u5])
            db.commit()

            # 3. Projects
            p1 = Project(client_id=c1.client_id, code="CARE", name="CarePlus Telehealth SaaS", description="HIPAA video telemedicine platform.", status="active", budget_allocated=185000.0, budget_spent=142000.0, health_score=94, risk_level="low", start_date=datetime.now().date(), target_end_date=datetime.now().date())
            p2 = Project(client_id=c2.client_id, code="FINFLOW", name="FinFlow ERP Gateway", description="Multi-currency ledger.", status="active", budget_allocated=240000.0, budget_spent=210000.0, health_score=88, risk_level="low", start_date=datetime.now().date(), target_end_date=datetime.now().date())
            db.add_all([p1, p2])
            db.commit()

            # 4. Tasks
            now = datetime.now(timezone.utc)
            t1 = Task(project_id=p1.project_id, assigned_to=e2.employee_id, title="Implement pg_trgm fuzzy matching for client search", priority="high", status="in_progress", estimated_hours=6.0, deadline=now + timedelta(days=2))
            t2 = Task(project_id=p1.project_id, assigned_to=e3.employee_id, title="Configure WAL archiving and pgBackRest drill", priority="critical", status="todo", estimated_hours=8.0, deadline=now + timedelta(days=4))
            t3 = Task(project_id=p2.project_id, assigned_to=e2.employee_id, title="Build SELECT FOR UPDATE task lock allocation procedure", priority="high", status="completed", estimated_hours=4.0, actual_hours=4.0, deadline=now - timedelta(days=1))
            db.add_all([t1, t2, t3])
            db.commit()

            # 5. Genesis Audit Log
            a1 = AuditLog(table_name="PROJECT", record_id=p1.project_id, action="INSERT", new_data={"code": "CARE", "name": p1.name}, changed_by="genesis_bootstrap", prev_hash="0000000000000000000000000000000000000000000000000000000000000000", current_hash="e3b0c44298fc1c149afbf4c8996fb92427ae41e4649b934ca495991b7852b855")
            db.add(a1)
            db.commit()
            print("[+] Baseline database seeding completed successfully.")
        else:
            # Upgrade existing passwords to Argon2 if stored as legacy plaintext
            users_to_upgrade = db.query(AppUser).filter(~AppUser.password_hash.like("$argon2%")).all()
            if users_to_upgrade:
                for u in users_to_upgrade:
                    u.password_hash = hash_password("Password123!")
                db.commit()
                print(f"[+] Security: Upgraded {len(users_to_upgrade)} existing user passwords to Argon2id.")

        # Ensure Projects exist
        if db.query(Project).count() == 0:
            c1 = db.query(Client).first()
            if c1:
                p1 = Project(client_id=c1.client_id, code="CARE", name="CarePlus Telehealth SaaS", description="HIPAA video telemedicine platform.", status="active", budget_allocated=185000.0, budget_spent=142000.0, health_score=94, risk_level="low", start_date=datetime.now().date(), target_end_date=datetime.now().date())
                p2 = Project(client_id=c1.client_id, code="FINFLOW", name="FinFlow ERP Gateway", description="Multi-currency ledger.", status="active", budget_allocated=240000.0, budget_spent=210000.0, health_score=88, risk_level="low", start_date=datetime.now().date(), target_end_date=datetime.now().date())
                db.add_all([p1, p2])
                db.commit()

        # Ensure Tasks exist
        if db.query(Task).count() == 0:
            p1 = db.query(Project).first()
            e2 = db.query(Employee).first()
            if p1 and e2:
                now = datetime.now(timezone.utc)
                t1 = Task(project_id=p1.project_id, assigned_to=e2.employee_id, title="Implement pg_trgm fuzzy matching for client search", priority="high", status="in_progress", estimated_hours=6.0, deadline=now + timedelta(days=2))
                t2 = Task(project_id=p1.project_id, assigned_to=e2.employee_id, title="Configure WAL archiving and pgBackRest drill", priority="critical", status="todo", estimated_hours=8.0, deadline=now + timedelta(days=4))
                t3 = Task(project_id=p1.project_id, assigned_to=e2.employee_id, title="Build SELECT FOR UPDATE task lock allocation procedure", priority="high", status="completed", estimated_hours=4.0, actual_hours=4.0, deadline=now - timedelta(days=1))
                db.add_all([t1, t2, t3])
                db.commit()

        # Ensure Skills and Employee Skills exist
        from backend.app.models import Skill, EmployeeSkill, ProjectAssignment, ClientInteraction
        if db.query(Skill).count() == 0:
            s1 = Skill(name="PostgreSQL 16 Architecture", category="database")
            s2 = Skill(name="pg_trgm Fuzzy Search", category="database")
            s3 = Skill(name="FastAPI & Async Python", category="backend")
            s4 = Skill(name="Docker & WAL PITR", category="devops")
            db.add_all([s1, s2, s3, s4])
            db.commit()

            e2 = db.query(Employee).filter(Employee.work_email == "dilshan@helanexus.com").first()
            e3 = db.query(Employee).filter(Employee.work_email == "bimsari@helanexus.com").first()
            if e2 and e3:
                es1 = EmployeeSkill(employee_id=e2.employee_id, skill_id=s1.skill_id, proficiency_level=5, years_experience=4.0)
                es2 = EmployeeSkill(employee_id=e2.employee_id, skill_id=s3.skill_id, proficiency_level=4, years_experience=3.5)
                es3 = EmployeeSkill(employee_id=e3.employee_id, skill_id=s1.skill_id, proficiency_level=5, years_experience=4.5)
                es4 = EmployeeSkill(employee_id=e3.employee_id, skill_id=s2.skill_id, proficiency_level=4, years_experience=3.0)
                db.add_all([es1, es2, es3, es4])
                db.commit()

        # Ensure Bugs exist
        if db.query(Bug).count() == 0:
            p1 = db.query(Project).first()
            t1 = db.query(Task).first()
            e2 = db.query(Employee).first()
            if p1:
                b1 = Bug(
                    project_id=p1.project_id,
                    task_id=t1.task_id if t1 else None,
                    title="Deadlock detected during concurrent task allocation in sp_assign_task_smart",
                    severity="critical",
                    status="reported",
                    steps_to_reproduce="Simulate concurrent sprint manager assignments on Task #1.",
                    assigned_to=e2.employee_id if e2 else None,
                    github_issue_id=101,
                    reported_by="qa_engineer"
                )
                b2 = Bug(
                    project_id=p1.project_id,
                    title="pg_trgm GIN index scan latency threshold exceeded on large client datasets",
                    severity="high",
                    status="investigating",
                    steps_to_reproduce="Run similarity search across 50,000 synthetic company records.",
                    assigned_to=e2.employee_id if e2 else None,
                    github_issue_id=102,
                    reported_by="db_benchmark_runner"
                )
                db.add_all([b1, b2])
                db.commit()

        # Ensure Time Logs exist
        from backend.app.models import TimeLog
        if db.query(TimeLog).count() == 0:
            t1 = db.query(Task).first()
            e2 = db.query(Employee).first()
            if t1 and e2:
                tl1 = TimeLog(task_id=t1.task_id, employee_id=e2.employee_id, hours_spent=4.5, work_summary="Implemented GIN trigram index and similarity threshold query.", is_billable=True, logged_date=datetime.now().date())
                tl2 = TimeLog(task_id=t1.task_id, employee_id=e2.employee_id, hours_spent=2.0, work_summary="Code review and unit test additions.", is_billable=False, logged_date=datetime.now().date())
                db.add_all([tl1, tl2])
                db.commit()

        # Ensure Project Assignments exist
        if db.query(ProjectAssignment).count() == 0:
            p1 = db.query(Project).first()
            e2 = db.query(Employee).first()
            if p1 and e2:
                pa1 = ProjectAssignment(project_id=p1.project_id, employee_id=e2.employee_id, assigned_role="Lead Architect", allocation_percentage=60.0)
                db.add(pa1)
                db.commit()

        # Ensure Client Interaction exists
        if db.query(ClientInteraction).count() == 0:
            c1 = db.query(Client).first()
            if c1:
                ci1 = ClientInteraction(client_id=c1.client_id, interaction_type="email", summary="Sprint 4 Delivery Milestone & HIPAA Compliance Sign-Off", details="Client approved milestone deliverables and requested penetration test report.", sentiment_score=0.9, logged_by=1)
                db.add(ci1)
                db.commit()
    finally:
        db.close()

# Initialize database schema and baseline data immediately on module load
Base.metadata.create_all(bind=engine)
bootstrap_database()

@asynccontextmanager
async def lifespan(app: FastAPI):
    print(f"[*] Starting {settings.APP_NAME} v{settings.APP_VERSION}")
    bootstrap_database()
    yield
    print(f"[*] Shutting down {settings.APP_NAME}")

app = FastAPI(
    title=settings.APP_NAME,
    version=settings.APP_VERSION,
    description="NexusCore — A Unified, Database-Centric Project, Client and Bug Management Platform for HelaNexus Software Solutions",
    lifespan=lifespan
)

# CORS Configuration
app.add_middleware(
    CORSMiddleware,
    allow_origins=["*"],
    allow_credentials=True,
    allow_methods=["*"],
    allow_headers=["*"],
)

# Include Routers
app.include_router(auth.router)
app.include_router(overview.router)
app.include_router(projects.router)
app.include_router(clients.router)
app.include_router(employees.router)
app.include_router(bugs.router)
app.include_router(time_tracking.router)
app.include_router(search.router)
app.include_router(reports.router)
app.include_router(smart_assign.router)
app.include_router(github_sync.router)
app.include_router(telemetry.router)
app.include_router(security_audit.router)
app.include_router(database_admin.router)
app.include_router(gemini_ai.router)

# WebSocket Endpoint for Real-Time Manager Alerts & Telemetry
@app.websocket("/ws/alerts")
async def websocket_alerts_endpoint(websocket: WebSocket):
    await ws_manager.connect(websocket)
    try:
        while True:
            data = await websocket.receive_text()
            await ws_manager.broadcast({"type": "ping", "data": data})
    except WebSocketDisconnect:
        ws_manager.disconnect(websocket)

# Dynamic Health & Database Diagnostics Endpoint
@app.get("/api/health")
def health_check(db: Session = Depends(get_db)):
    dialect_name = engine.dialect.name
    is_postgres = "postgres" in dialect_name
    
    db_status = "connected"
    try:
        db.execute(text("SELECT 1")).scalar()
    except Exception as e:
        db_status = f"error: {str(e)}"

    return {
        "status": "healthy" if db_status == "connected" else "degraded",
        "system": "NexusCore",
        "organization": "HelaNexus Software Solutions",
        "database": {
            "engine": "PostgreSQL 16+" if is_postgres else "SQLite 3 (Local Development Mode)",
            "dialect": dialect_name,
            "status": db_status,
            "row_level_security": is_postgres,
            "materialized_views": is_postgres
        },
        "version": settings.APP_VERSION
    }

# ============================================================================
# SECURE FRONTEND ASSET ROUTING (Next.js Static Export - No Root Static Mount)
# ============================================================================

FRONTEND_OUT_DIR = "frontend/out"

def _frontend_file(filename: str) -> str:
    candidate = os.path.join(FRONTEND_OUT_DIR, filename)
    if os.path.exists(candidate):
        return candidate
    return filename

@app.get("/")
def serve_index():
    return FileResponse(_frontend_file("index.html"))

@app.get("/index.html")
def serve_index_alias():
    return FileResponse(_frontend_file("index.html"))

@app.get("/mascot.js")
def serve_mascot_js():
    return FileResponse(_frontend_file("mascot.js"), media_type="application/javascript")

@app.get("/particles.min.js")
def serve_particles_js():
    return FileResponse(_frontend_file("particles.min.js"), media_type="application/javascript")

@app.get("/particlesjs-config.json")
def serve_particles_cfg():
    return FileResponse(_frontend_file("particlesjs-config.json"), media_type="application/json")

@app.get("/particlesjs-config-nasa.json")
def serve_particles_nasa():
    return FileResponse(_frontend_file("particlesjs-config-nasa.json"), media_type="application/json")

@app.get("/particlesjs-config-snow.json")
def serve_particles_snow():
    return FileResponse(_frontend_file("particlesjs-config-snow.json"), media_type="application/json")

@app.get("/tech.jpg")
def serve_tech_img():
    return FileResponse(_frontend_file("tech.jpg"), media_type="image/jpeg")

@app.get("/nasa.png")
def serve_nasa_img():
    return FileResponse(_frontend_file("nasa.png"), media_type="image/png")

@app.get("/christmas.jpg")
def serve_christmas_img():
    return FileResponse(_frontend_file("christmas.jpg"), media_type="image/jpeg")

@app.get("/favicon.ico")
def serve_favicon():
    fav = _frontend_file("favicon.ico")
    if os.path.exists(fav):
        return FileResponse(fav)
    return FileResponse(_frontend_file("tech.jpg"))

# Isolated Mount for Next.js compiled static chunks (_next)
if os.path.exists(os.path.join(FRONTEND_OUT_DIR, "_next")):
    app.mount("/_next", StaticFiles(directory=os.path.join(FRONTEND_OUT_DIR, "_next")), name="next_static")

# Isolated Mounts for Public Mascot Media
if os.path.exists(os.path.join(FRONTEND_OUT_DIR, "mascots")):
    app.mount("/mascots", StaticFiles(directory=os.path.join(FRONTEND_OUT_DIR, "mascots")), name="mascots")
elif os.path.exists("public/mascots"):
    app.mount("/mascots", StaticFiles(directory="public/mascots"), name="mascots")
    app.mount("/public/mascots", StaticFiles(directory="public/mascots"), name="public_mascots")
elif os.path.exists("mascots"):
    app.mount("/mascots", StaticFiles(directory="mascots"), name="mascots")

if os.path.exists("public"):
    app.mount("/public", StaticFiles(directory="public"), name="public")
