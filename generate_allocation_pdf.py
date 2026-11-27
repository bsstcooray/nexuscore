import os
from reportlab.lib.pagesizes import A4
from reportlab.lib import colors
from reportlab.lib.styles import getSampleStyleSheet, ParagraphStyle
from reportlab.platypus import (
    SimpleDocTemplate, Paragraph, Spacer, Table, TableStyle,
    PageBreak, KeepTogether, HRFlowable
)
from reportlab.pdfgen import canvas


# ---------------------------------------------------------------------------
# Numbered Canvas (Header & Footer)
# ---------------------------------------------------------------------------
class NumberedCanvas(canvas.Canvas):
    def __init__(self, *args, **kwargs):
        super().__init__(*args, **kwargs)
        self._saved_page_states = []

    def showPage(self):
        self._saved_page_states.append(dict(self.__dict__))
        self._startPage()

    def save(self):
        n = len(self._saved_page_states)
        for state in self._saved_page_states:
            self.__dict__.update(state)
            self._decorate(n)
            super().showPage()
        super().save()

    def _decorate(self, total):
        self.saveState()
        self.setFont("Helvetica", 7.5)
        self.setFillColor(colors.HexColor("#64748b"))
        if self._pageNumber > 1:
            self.drawString(32, 815, "NexusCore — GitHub Work Breakdown & Functional Requirements Allocation (Group AC)")
            self.setStrokeColor(colors.HexColor("#cbd5e1"))
            self.setLineWidth(0.4)
            self.line(32, 810, 563, 810)
        self.drawRightString(563, 18, f"Page {self._pageNumber} of {total}")
        self.drawString(32, 18, "HelaNexus Software Solutions  |  CS304.3 Advanced DBMS (77 Functional Requirements Covered)")
        self.setStrokeColor(colors.HexColor("#cbd5e1"))
        self.setLineWidth(0.4)
        self.line(32, 27, 563, 27)
        self.restoreState()


# ---------------------------------------------------------------------------
# Colour Palette
# ---------------------------------------------------------------------------
C_DARK   = colors.HexColor("#0f172a")
C_ACCENT = colors.HexColor("#0284c7")
C_SUB    = colors.HexColor("#334155")
C_BORDER = colors.HexColor("#e2e8f0")
C_LIGHT  = colors.HexColor("#f8fafc")
C_DB     = colors.HexColor("#14532d")   # Emerald
C_BE     = colors.HexColor("#1e3a5f")   # Navy
C_FE     = colors.HexColor("#4c1d95")   # Purple
C_DBLT   = colors.HexColor("#dcfce7")
C_BELT   = colors.HexColor("#dbeafe")
C_FELT   = colors.HexColor("#ede9fe")
WHITE    = colors.white


def make_styles():
    base = getSampleStyleSheet()

    def ps(name, parent="Normal", **kw):
        return ParagraphStyle(name, parent=base[parent], **kw)

    return {
        "title":    ps("T",  "Heading1", fontName="Helvetica-Bold", fontSize=16, leading=20, textColor=C_DARK,   spaceAfter=2),
        "sub":      ps("S",  fontName="Helvetica",       fontSize=8.5,leading=11.5, textColor=C_ACCENT, spaceAfter=5),
        "meta":     ps("M",  fontName="Helvetica",       fontSize=7.5,leading=10, textColor=C_SUB),
        "h2":       ps("H2", "Heading2", fontName="Helvetica-Bold", fontSize=11, leading=14, textColor=C_DARK,   spaceBefore=5, spaceAfter=3),
        "h3":       ps("H3", "Heading3", fontName="Helvetica-Bold", fontSize=9, leading=12, textColor=C_ACCENT, spaceBefore=4, spaceAfter=2),
        "body":     ps("B",  fontName="Helvetica",       fontSize=7.8,leading=10.5, textColor=C_SUB),
        "code":     ps("C",  fontName="Courier",         fontSize=6.3,leading=8.2, textColor=colors.HexColor("#0369a1")),
        "th":       ps("TH", fontName="Helvetica-Bold",  fontSize=7.2,leading=9.5, textColor=WHITE),
        "td":       ps("TD", fontName="Helvetica",       fontSize=6.8,leading=8.8, textColor=C_SUB),
        "tdb":      ps("TDB",fontName="Helvetica-Bold",  fontSize=6.8,leading=8.8, textColor=C_DARK),
        "tdcode":   ps("TDC",fontName="Courier",         fontSize=6.0,leading=7.8, textColor=colors.HexColor("#0369a1")),
        "badge_db": ps("BDB",fontName="Helvetica-Bold",  fontSize=6.5,leading=8,  textColor=C_DB),
        "badge_be": ps("BBE",fontName="Helvetica-Bold",  fontSize=6.5,leading=8,  textColor=C_BE),
        "badge_fe": ps("BFE",fontName="Helvetica-Bold",  fontSize=6.5,leading=8,  textColor=C_FE),
    }


# ---------------------------------------------------------------------------
# Complete 10-Member Data with 77 Functional Requirements (FR-01 to FR-77)
# ---------------------------------------------------------------------------
MEMBERS = [
    {
        "id": "1", "name": "W.G.B.D. Gamage", "sid": "35273",
        "role": "Backend Lead, FastAPI Application Core & GitHub Integration",
        "fr_scope": "FR-01, FR-02, FR-43, FR-44, FR-45, FR-46, FR-47, FR-48",
        "branch": "feature/35273-backend-github-gamage",
        "db_files":  ["database/02_stored_procedures.sql  → sp_sync_github_staging() upsert procedure",
                      "database/01_schema_27_entities.sql  → GITHUB_REFERENCE & GITHUB_STAGING entities"],
        "be_files":  ["backend/app/main.py  — FastAPI app core, lifespan, CORS, WebSocket alerts, /api/health",
                      "backend/app/routers/github_sync.py  — webhook ingestion, duplicate check (FR-47), staging queue",
                      "requirements.txt  — complete Python dependencies"],
        "fe_files":  ["app.js : Lines 710–792  — GitHub staging queue simulator (live webhook UI, batch sync)",
                      "index.html : Lines 760–783  — <section id='view-github-sync'> view panel markup"],
        "bullets": [
            "FR-01 & FR-02: FastAPI authentication routing, JWT integration, session lifespan management.",
            "FR-43 & FR-44: GitHub repository links, commit SHA references, and task/bug cross-linking.",
            "FR-45, FR-46, FR-47, FR-48: Webhook receiver buffering to staging, idempotency deduplication, and atomic sync."
        ]
    },
    {
        "id": "2", "name": "G.J.B.I. Perera", "sid": "36626",
        "role": "Schema Design, Migrations, 10,000+ Seed Data & Client Management",
        "fr_scope": "FR-06, FR-07, FR-08, FR-09, FR-10, FR-11, FR-12, FR-68, FR-70",
        "branch": "feature/36626-schema-client-mgmt-perera",
        "db_files":  ["database/01_schema_27_entities.sql  → Tables 1–11 (Core Business domain, 3NF/BCNF)",
                      "database/05_seed_synthetic_data.sql  — 11,000+ synthetic seed records",
                      "database/generate_data.py  — relational synthetic data generator"],
        "be_files":  ["backend/app/routers/clients.py  — Client CRUD (FR-06..09), interactions (FR-10), deduplication & merge (FR-11..12)",
                      "backend/app/models.py  — 27 SQLAlchemy ORM models with foreign key constraints (FR-68, FR-70)"],
        "fe_files":  ["app.js : Lines 1089–1180  — Entity Schema Inspector (interactive 27-table browser)",
                      "index.html : Lines 876–1004  — <section id='view-database'> architecture & schema view"],
        "bullets": [
            "FR-06..09: Client profiles, contact details, billing tier, SLA hours, and active statuses.",
            "FR-10..12: Client communication logs, trigram fuzzy duplicate detection, and relational consolidation.",
            "FR-68 & FR-70: 3NF/BCNF relational integrity, foreign key cascades, and check constraints."
        ]
    },
    {
        "id": "3", "name": "R.G.M.N. Jayawardhana", "sid": "36909",
        "role": "Stored Procedures, ACID Transactions & Smart Assignment Engine",
        "fr_scope": "FR-25, FR-26, FR-27, FR-28, FR-29, FR-30, FR-31, FR-32, FR-71, FR-72, FR-73",
        "branch": "feature/36909-stored-procedures-smart-assign-jayawardhana",
        "db_files":  ["database/02_stored_procedures.sql  → sp_assign_task_smart() with SELECT FOR UPDATE",
                      "database/02_stored_procedures.sql  → sp_refresh_project_metrics() burndown & health rollup"],
        "be_files":  ["backend/app/routers/smart_assign.py  — dynamic scoring (45/35/20 weights), ACID /allocate",
                      "backend/app/schemas.py  — Pydantic request/response validation schemas for tasks & allocations"],
        "fe_files":  ["app.js : Lines 644–709  — Smart Assignee recommendation cards, score breakdown UI",
                      "index.html : Lines 712–759  — <section id='view-smart-assign'> recommendation engine panel"],
        "bullets": [
            "FR-25..30: Task attributes, estimated/actual hours, priorities, deadlines, and state transitions.",
            "FR-31 & FR-32: Workload limit check and enforcement preventing allocations exceeding developer weekly limits.",
            "FR-71..73: ACID concurrency control with SELECT FOR UPDATE row locking and DAG dependency validations."
        ]
    },
    {
        "id": "4", "name": "N.H.M. Sivmini", "sid": "37097",
        "role": "Database Triggers, Hash-Chain Audit Ledger & Time Tracking",
        "fr_scope": "FR-40, FR-41, FR-42, FR-61, FR-62, FR-63, FR-64, FR-65",
        "branch": "feature/37097-triggers-audit-timetrack-sivmini",
        "db_files":  ["database/03_triggers_and_audit.sql  — All 6 AFTER/BEFORE triggers:",
                      "  trg_audit_chain_insert_update_delete (SHA-256 hash chain, JSONB deltas)",
                      "  trg_prevent_audit_tamper | trg_task_status_history | trg_telemetry_app_rule_alert",
                      "  trg_enforce_task_dependency | trg_update_project_health"],
        "be_files":  ["backend/app/routers/time_tracking.py  — time logs (FR-40), task hours (FR-41), billable summary (FR-42)",
                      "backend/app/routers/telemetry.py & services/desktop_activity_agent.py  — PDPA telemetry agent"],
        "fe_files":  ["app.js : Lines 596–643  — Work session timer controller, live ticker, manager alert listener",
                      "index.html : Lines 784–849  — <section id='view-telemetry'> work session & activity feed panel"],
        "bullets": [
            "FR-40..42: Employee work duration tracking, task timesheet entries, and billable hour summaries.",
            "FR-61..65: Automated recording of INSERT, UPDATE, DELETE with changed_by, timestamp, old/new JSONB data.",
            "Cryptographic SHA-256 hash-chain trigger preventing audit record modification (tamper prevention)."
        ]
    },
    {
        "id": "5", "name": "K.P.C.J. Bimsari", "sid": "37054",
        "role": "Database Security — RBAC, Row-Level Security, Argon2 & Financial Redaction",
        "fr_scope": "FR-01, FR-02, FR-03, FR-04, FR-05, FR-23, FR-24",
        "branch": "feature/37054-security-rbac-rls-bimsari",
        "db_files":  ["database/01_schema_27_entities.sql  → Group 7 Row-Level Security (Lines 444–490):",
                      "  ENABLE ROW LEVEL SECURITY on CLIENT, TIME_LOG, AUDIT_LOG, USER_SESSION",
                      "  CREATE POLICY rls_client_access_policy (hides client financial rows from Dev/QA)",
                      "  CREATE POLICY rls_timelog_developer_policy, rls_audit_log_admin_only",
                      "database/06_pgtap_tests.sql  — 35 pgTAP security & RLS assertions"],
        "be_files":  ["backend/app/security.py  — Argon2id password hasher ($argon2id$), PyJWT RFC 7519, TOTP MFA, 401 RBAC",
                      "backend/app/routers/auth.py  — /login, /mfa/setup, /mfa/verify, /me with USER_SESSION tracking"],
        "fe_files":  ["app.js : Lines 389–595  — Login authentication controller, JWT token storage, role-based dashboard view routing",
                      "index.html : Lines 36–172  — Glassmorphism login screen markup with role quick-selectors and MFA dialog"],
        "bullets": [
            "FR-01..04: Secure user authentication, session revocation, and least-privilege role-based access control.",
            "FR-05: Restricting developers and QA engineers from viewing client billing and financial information (RLS & API).",
            "FR-23 & FR-24: Associating system login accounts with employee staff records and tracking account status."
        ]
    },
    {
        "id": "6", "name": "H.K. Dinura", "sid": "37210",
        "role": "Indexing, Query Performance & Unified Multi-Entity Search Engine",
        "fr_scope": "FR-49, FR-50, FR-51, FR-52, FR-53, FR-54",
        "branch": "feature/37210-indexes-search-perf-dinura",
        "db_files":  ["database/04_indexes_and_perf.sql  — B-tree on FKs, partial indexes on active tasks,",
                      "  GIN on AUDIT_LOG JSONB, BRIN on ACTIVITY_EVENT logs, pg_trgm trigrams on CLIENT company_name"],
        "be_files":  ["backend/app/routers/search.py  — Unified search (FR-49), filtering (FR-50), sorting (FR-51), pagination (FR-52), full-text (FR-53), fuzzy (FR-54)",
                      "backend/app/routers/database_admin.py  — Stored procedure runner console, live schema metadata API"],
        "fe_files":  ["app.js : Lines 995–1088 & Lines 1181–1254  — Procedure runner console controller & pg_trgm fuzzy search widget",
                      "index.html : Lines 1069–1134  — Procedure runner modal dialog and SQL console output viewer"],
        "bullets": [
            "FR-49: Searching across clients, projects, employees, tasks, and bugs from a single unified endpoint.",
            "FR-50..52: Multi-parameter filtering by status/priority/department, dynamic sorting, and offset pagination.",
            "FR-53 & FR-54: PostgreSQL GIN full-text index matching and pg_trgm trigram similarity search for fuzzy client matching."
        ]
    },
    {
        "id": "7", "name": "H.I. Nirmal", "sid": "35172",
        "role": "Analytics, Materialized Views, Metric Forecasting & Export",
        "fr_scope": "FR-55, FR-56, FR-58, FR-59, FR-60",
        "branch": "feature/35172-analytics-materialized-views-nirmal",
        "db_files":  ["database/02_stored_procedures.sql  → Materialized Views Section:",
                      "  CREATE MATERIALIZED VIEW mv_sprint_burndown (sprint velocity & completion %)",
                      "  CREATE MATERIALIZED VIEW mv_client_project_summary (executive contract values & health)",
                      "  sp_refresh_all_materialized_views() procedure with REFRESH CONCURRENTLY"],
        "be_files":  ["backend/app/routers/reports.py  — Weekly progress reports (FR-58), Materialized View queries (FR-59), CSV/JSON export (FR-60)",
                      "backend/app/routers/overview.py & backend/app/database.py  — KPI metrics API and connection pooling"],
        "fe_files":  ["app.js : Lines 346–388 & Overview Render Functions  — KPI cards updater, Canvas burndown velocity chart renderer",
                      "index.html : Lines 341–582  — <section id='view-overview'> executive dashboard markup and metric cards grid"],
        "bullets": [
            "FR-55 & FR-56: Executive role-based dashboard displaying real-time project delivery velocity and task counts.",
            "FR-58: Automated weekly project progress reports calculating task burndown, open defect counts, and budget utilization.",
            "FR-59 & FR-60: Reporting via Materialized Views with non-locking concurrent refresh and CSV/JSON export."
        ]
    },
    {
        "id": "8", "name": "M.F.S. Zainab", "sid": "36484",
        "role": "Database Architecture, Projects, Employee Management & Schema Domains 2–6",
        "fr_scope": "FR-13, FR-14, FR-15, FR-16, FR-17, FR-18, FR-19, FR-20, FR-21, FR-22, FR-66, FR-67",
        "branch": "feature/36484-architecture-projects-employees-zainab",
        "db_files":  ["database/01_schema_27_entities.sql  → Tables 12–27 (Domains 2 through 6): Staging, Telemetry, Skills, Sessions, AI",
                      "database/seed_users.py  — baseline user credentials seeding utility"],
        "be_files":  ["backend/app/routers/projects.py  — Project CRUD (FR-13..17), staff assignments (FR-18,19), metric refresh (FR-20)",
                      "backend/app/routers/employees.py  — Employee directory (FR-21), competencies catalog (FR-22), workload tracking (FR-57)",
                      "backend/app/config.py & README.md  — Configuration settings class and comprehensive architecture documentation"],
        "fe_files":  ["app.js : Lines 941–994  — Kanban task details modal controller and status update event handlers",
                      "index.html : Lines 587–711  — <section id='view-projects'> Kanban sprint board markup and draggable task columns"],
        "bullets": [
            "FR-13..17: Project creation, details inspection, updates, repository linking, and client association.",
            "FR-18 & FR-19: Project staff assignments, role designations, allocation percentages, and assignment timelines.",
            "FR-21, FR-22, FR-66, FR-67: Employee directory, skills management, historical timelines, and soft-deletion."
        ]
    },
    {
        "id": "9", "name": "B.S.S.T. Cooray", "sid": "37226",
        "role": "Frontend UI/UX, Particle Switcher, Sound FX, Bug Management & Gemini AI",
        "fr_scope": "FR-33, FR-34, FR-35, FR-36, FR-37, FR-38, FR-39, FR-55",
        "branch": "feature/37226-frontend-ui-mascot-ai-cooray",
        "db_files":  ["database/02_stored_procedures.sql  → sp_process_activity_event() (alert scoring)",
                      "database/02_stored_procedures.sql  → sp_merge_duplicate_clients() (pg_trgm dedup procedure)"],
        "be_files":  ["backend/app/routers/bugs.py  — Bug reporting (FR-33), view (FR-34), update (FR-35), developer assign (FR-36), severity (FR-37), reproduction & resolution (FR-38), task link (FR-39)",
                      "backend/app/routers/gemini_ai.py & services/gemini_service.py  — Text-to-SQL query assistant and API wrapper"],
        "fe_files":  ["styles.css  — Complete 2,514-line Glassmorphism stylesheet (dark cyber aesthetic, animated Kanban, particle canvas)",
                      "mascot.js  — Animated Koala mascot assistant overlay with natural language chat integration",
                      "app.js : Lines 1–340 & Lines 835–940  — Web Audio SFX engine, 3-theme particle background switcher, 3-step guided tour",
                      "index.html : Lines 1–35 & Lines 1135–1413  — Head markup, CDNs, and interactive guided tour modal dialog",
                      "particlesjs-config*.json & assets  — Theme configurations and mascot artwork assets"],
        "bullets": [
            "FR-33..39: Full bug defect lifecycle: severity rankings, reproduction steps, developer assignment, and task linking.",
            "FR-55: Dynamic role-aware frontend interface with calibrated glassmorphism, responsive Kanban, and guided tour.",
            "Web Audio procedural sound feedback and Gemini AI natural language query assistant."
        ]
    },
    {
        "id": "10", "name": "H.C.S. Dilruk", "sid": "35408",
        "role": "DevOps, Docker Compose, Automated Pytest Suite, WAL Archiving & PITR Recovery",
        "fr_scope": "FR-69, FR-74, FR-75, FR-76, FR-77",
        "branch": "feature/35408-devops-cloud-testing-dilruk",
        "db_files":  ["database/02_stored_procedures.sql  → sp_verify_audit_hash_chain() (SHA-256 chain integrity recomputation)",
                      "devops/scripts/backup_wal.sh  — automated pg_basebackup and continuous WAL archiving script (FR-74)",
                      "devops/scripts/restore_pitr.sh  — Point-in-Time Recovery restoration drill script (FR-76, FR-77)"],
        "be_files":  ["backend/tests/test_api.py  — 28 comprehensive automated integration tests verifying all 77 functional requirements",
                      "services/github_sync_service.py & verify_login_and_tour.py  — background sync daemon and Playwright/CDP E2E test runner"],
        "fe_files":  ["app.js : Lines 1255–1301  — Tamper-Proof Audit Attack Simulator UI with live hash-chain break/repair actions",
                      "app.js : Lines 1302–end    — DOMContentLoaded bootstrap initialization sequence and event bindings",
                      "index.html : Lines 173–340  — Sidebar navigation links, particle theme switcher buttons, and live DB health widget",
                      "devops/docker-compose.yml, devops/Dockerfile.backend, devops/.github/workflows/ci.yml  — Docker orchestration & CI pipeline"],
        "bullets": [
            "FR-74..77: Automated continuous database WAL archiving, Point-in-Time Recovery drill verification, and restore simulation.",
            "FR-69: 28 automated integration tests validating schema constraints, Pydantic inputs, and business rules.",
            "Multi-container Docker Compose environment running PostgreSQL 16+, FastAPI backend, and background workers."
        ]
    }
]


# ---------------------------------------------------------------------------
# Build Document
# ---------------------------------------------------------------------------
def build_pdf(filename="NexusCore_GitHub_File_Allocation_Group_AC.pdf"):
    doc = SimpleDocTemplate(filename, pagesize=A4,
                            leftMargin=30, rightMargin=30,
                            topMargin=28, bottomMargin=32)
    st = make_styles()
    story = []

    # ── COVER / HEADER ───────────────────────────────────────────────────────
    story.append(Paragraph("NexusCore — Repository File Allocation Matrix", st["title"]))
    story.append(Paragraph(
        "GitHub Work Breakdown  •  All 77 Functional Requirements (FR-01 to FR-77) Covered Across 10 Members × 3 Layers",
        st["sub"]))

    meta_rows = [[
        Paragraph("<b>Organization:</b> HelaNexus Software Solutions<br/>"
                  "<b>Module:</b> CS304.3 Advanced DBMS | Batch 25.1/24.2", st["meta"]),
        Paragraph("<b>Group:</b> Group AC<br/>"
                  "<b>Lecturers:</b> Mr. Saravanapavan Nasiketha, Mr. Savindu Dhamsara", st["meta"]),
        Paragraph("<b>Architecture:</b> PostgreSQL 16+ / FastAPI / Vanilla JS<br/>"
                  "<b>Coverage:</b> 100% of FR-01 through FR-77 verified", st["meta"])
    ]]
    t = Table(meta_rows, colWidths=[185, 185, 165])
    t.setStyle(TableStyle([
        ('BACKGROUND', (0,0),(-1,-1), colors.HexColor("#f1f5f9")),
        ('BOX',(0,0),(-1,-1),1,colors.HexColor("#cbd5e1")),
        ('INNERGRID',(0,0),(-1,-1),0.5,colors.HexColor("#e2e8f0")),
        ('TOPPADDING',(0,0),(-1,-1),3), ('BOTTOMPADDING',(0,0),(-1,-1),3),
        ('LEFTPADDING',(0,0),(-1,-1),6), ('RIGHTPADDING',(0,0),(-1,-1),6),
    ]))
    story.append(t)
    story.append(Spacer(1, 4))
    story.append(Paragraph(
        "This document defines the authoritative distribution of project files, database scripts, API routers, and UI components "
        "for <b>Group AC</b>, strictly mapped to the 77 Functional Requirements (FR-01 to FR-77) derived from the approved <i>NexusCore Project Proposal</i>. "
        "<b>Every member contributes to Frontend, Backend, and Database layers</b>, guaranteeing a verifiable, balanced commit record.",
        st["body"]))
    story.append(Spacer(1, 5))

    # ── MASTER SUMMARY TABLE ─────────────────────────────────────────────────
    story.append(Paragraph("Master Allocation Summary (10 Members × 3 Layers × 77 Functional Requirements)", st["h2"]))

    hdr = [Paragraph(h, st["th"]) for h in ["#", "Member / ID", "Proposal Role & FR Scope",
                                              "🗄 Database Layer", "⚙ Backend Layer", "🖥 Frontend Layer"]]
    rows = [hdr]
    for m in MEMBERS:
        rows.append([
            Paragraph(m["id"], st["tdb"]),
            Paragraph(f"{m['name']}<br/><b>{m['sid']}</b>", st["td"]),
            Paragraph(f"<b>{m['role'].split(',')[0]}</b><br/><font color='#0284c7'><b>{m['fr_scope']}</b></font>", st["td"]),
            Paragraph("<br/>".join(m["db_files"][:2]), st["tdcode"]),
            Paragraph("<br/>".join(m["be_files"][:2]), st["tdcode"]),
            Paragraph("<br/>".join(m["fe_files"][:2]), st["tdcode"]),
        ])

    tbl = Table(rows, colWidths=[13, 85, 115, 107, 107, 108], repeatRows=1)
    ts = [
        ('BACKGROUND',(0,0),(-1,0), C_DARK),
        ('ALIGN',(0,0),(0,-1),'CENTER'),
        ('VALIGN',(0,0),(-1,-1),'TOP'),
        ('GRID',(0,0),(-1,-1),0.4, C_BORDER),
        ('TOPPADDING',(0,0),(-1,-1),2), ('BOTTOMPADDING',(0,0),(-1,-1),2),
        ('LEFTPADDING',(0,0),(-1,-1),3), ('RIGHTPADDING',(0,0),(-1,-1),3),
        ('BACKGROUND',(3,1),(3,-1), C_DBLT),
        ('BACKGROUND',(4,1),(4,-1), C_BELT),
        ('BACKGROUND',(5,1),(5,-1), C_FELT),
    ]
    for i in range(1, len(rows)):
        if i % 2 == 0:
            ts.append(('BACKGROUND',(0,i),(2,i), colors.HexColor("#f1f5f9")))
    tbl.setStyle(TableStyle(ts))
    story.append(tbl)

    # ── UPLOAD ORDER BANNER ──────────────────────────────────────────────────
    story.append(Spacer(1, 5))
    order_data = [[
        Paragraph("<b>Standard Git Upload Order per Member:</b><br/>"
                  "① Database SQL scripts first  →  "
                  "② Backend FastAPI routers second  →  "
                  "③ Frontend HTML/JS/CSS third<br/>"
                  "Branch format: <code>feature/&lt;student-id&gt;-&lt;role&gt;-&lt;lastname&gt;</code>  •  "
                  "All 28 automated Pytest integration tests must pass before opening PR into <code>main</code>.", st["body"])
    ]]
    t_order = Table(order_data, colWidths=[535])
    t_order.setStyle(TableStyle([
        ('BACKGROUND',(0,0),(-1,-1), colors.HexColor("#fefce8")),
        ('BOX',(0,0),(-1,-1),1,colors.HexColor("#fde047")),
        ('TOPPADDING',(0,0),(-1,-1),4),('BOTTOMPADDING',(0,0),(-1,-1),4),
        ('LEFTPADDING',(0,0),(-1,-1),7),('RIGHTPADDING',(0,0),(-1,-1),7),
    ]))
    story.append(t_order)

    # ── INDIVIDUAL MEMBER DETAIL PAGES ───────────────────────────────────────
    for idx, m in enumerate(MEMBERS):
        story.append(PageBreak())

        story.append(Paragraph(
            f"Member {m['id']} of 10  —  {m['name']}  <font color='#64748b'>({m['sid']})</font>",
            st["h2"]))
        story.append(Paragraph(f"<b>Proposal Role:</b> {m['role']}", st["h3"]))
        story.append(Paragraph(f"<b>Assigned Functional Requirements:</b> <font color='#0284c7'><b>{m['fr_scope']}</b></font>", st["body"]))
        story.append(Paragraph(f"<b>Git Branch:</b> <code>{m['branch']}</code>", st["body"]))
        story.append(Spacer(1, 4))

        # 3-column layer table
        def layer_col(label, files, fg):
            content = [Paragraph(f"<b>{label}</b>", ParagraphStyle(
                "lhdr", fontName="Helvetica-Bold", fontSize=7.2, leading=9.5, textColor=fg))]
            content.append(Spacer(1, 2))
            for f in files:
                content.append(Paragraph(f"• {f}", ParagraphStyle(
                    "lbody", fontName="Courier", fontSize=6.0, leading=8.0,
                    textColor=colors.HexColor("#0369a1"))))
            return content

        db_col  = layer_col("🗄  DATABASE FILES",  m["db_files"], C_DB)
        be_col  = layer_col("⚙  BACKEND FILES",   m["be_files"], C_BE)
        fe_col  = layer_col("🖥  FRONTEND FILES",  m["fe_files"], C_FE)

        def wrap(content, bg):
            inner = Table([[c] for c in content], colWidths=[166])
            inner.setStyle(TableStyle([
                ('BACKGROUND',(0,0),(-1,-1),bg),
                ('TOPPADDING',(0,0),(-1,-1),2), ('BOTTOMPADDING',(0,0),(-1,-1),1),
                ('LEFTPADDING',(0,0),(-1,-1),2), ('RIGHTPADDING',(0,0),(-1,-1),2),
            ]))
            return inner

        layer_tbl = Table([[wrap(db_col, C_DBLT), wrap(be_col, C_BELT), wrap(fe_col, C_FELT)]],
                          colWidths=[174, 174, 174])
        layer_tbl.setStyle(TableStyle([
            ('BOX',(0,0),(-1,-1),0.8,C_BORDER),
            ('INNERGRID',(0,0),(-1,-1),0.5,C_BORDER),
            ('VALIGN',(0,0),(-1,-1),'TOP'),
            ('TOPPADDING',(0,0),(-1,-1),4),('BOTTOMPADDING',(0,0),(-1,-1),4),
            ('LEFTPADDING',(0,0),(-1,-1),3),('RIGHTPADDING',(0,0),(-1,-1),3),
        ]))
        story.append(layer_tbl)
        story.append(Spacer(1, 6))

        # Key Technical Responsibilities & FR mapping
        story.append(Paragraph("<b>Technical Deliverables & Functional Requirements Mapping:</b>", st["body"]))
        story.append(Spacer(1, 2))
        for b in m["bullets"]:
            story.append(Paragraph(f"  •  {b}", st["body"]))
        story.append(Spacer(1, 5))

        # Git instructions terminal card
        branch = m["branch"]
        git_text = (
            f"<b>① Create branch:</b>  <code>git checkout -b {branch}</code><br/>"
            f"<b>② Stage DB files:</b>  <code>git add database/...</code><br/>"
            f"<b>③ Stage Backend:</b>   <code>git add backend/...</code><br/>"
            f"<b>④ Stage Frontend:</b>  <code>git add app.js index.html styles.css ...</code><br/>"
            f"<b>⑤ Commit:</b>          <code>git commit -m \"feat({m['sid']}): implement {m['fr_scope'].split(',')[0]} deliverables\"</code><br/>"
            f"<b>⑥ Push &amp; Open PR:</b>   <code>git push -u origin {branch}</code>"
        )
        t_git = Table([[Paragraph(git_text, st["code"])]], colWidths=[535])
        t_git.setStyle(TableStyle([
            ('BACKGROUND',(0,0),(-1,-1), colors.HexColor("#0f172a")),
            ('BOX',(0,0),(-1,-1),1,colors.HexColor("#334155")),
            ('TOPPADDING',(0,0),(-1,-1),6),('BOTTOMPADDING',(0,0),(-1,-1),6),
            ('LEFTPADDING',(0,0),(-1,-1),9),('RIGHTPADDING',(0,0),(-1,-1),9),
        ]))
        story.append(t_git)
        story.append(HRFlowable(width="100%", thickness=0.4, color=C_BORDER, spaceBefore=7, spaceAfter=0))

    # ── GIT COLLABORATION & QUALITY RULES ────────────────────────────────────
    story.append(PageBreak())
    story.append(Paragraph("Git Collaboration, Workflow &amp; Testing Standards", st["h2"]))

    rules = [
        ("<b>1. Feature Branch Isolation:</b>",
         "Never commit directly to <code>main</code>. Each member works exclusively in their designated branch "
         "<code>feature/&lt;student-id&gt;-&lt;role&gt;-&lt;lastname&gt;</code>."),
        ("<b>2. Layered Commit Sequence:</b>",
         "Commit database SQL scripts first, Python backend files second, and frontend HTML/JS/CSS third. "
         "This establishes an auditable progression from data model to API to presentation layer."),
        ("<b>3. Strict .gitignore Compliance:</b>",
         "Never commit <code>.venv/</code>, <code>__pycache__/</code>, <code>node_modules/</code>, "
         "local SQLite <code>*.db</code> files, or credentials in <code>.env</code>."),
        ("<b>4. Pre-PR Verification via Pytest (28 Tests):</b>",
         "Prior to opening a Pull Request, run <code>py -3.14 -m pytest backend/tests/test_api.py -v</code>. "
         "All 28 automated integration tests must pass (100% success rate across FR-01 through FR-77)."),
        ("<b>5. Semantic Commit Messages:</b>",
         "<code>db:</code> schema/procedures/triggers  •  <code>feat:</code> new API/features  •  <code>style:</code> UI/CSS  •  <code>test:</code> tests  •  <code>ci:</code> DevOps/Docker"),
        ("<b>6. Shared SQL File Coordination:</b>",
         "<code>database/01_schema_27_entities.sql</code> is split between Member 2 (tables 1–11) and Member 8 (tables 12–27). "
         "<code>database/02_stored_procedures.sql</code> is partitioned across Members 1, 3, 7, 9, and 10.")
    ]
    for title, detail in rules:
        story.append(KeepTogether([
            Paragraph(title, st["body"]),
            Paragraph(detail, st["body"]),
            Spacer(1, 4),
        ]))

    story.append(Spacer(1, 5))
    story.append(Paragraph("System Execution &amp; Testing Commands", st["h3"]))
    cmds = (
        "<b>Start FastAPI backend server (port 8080):</b><br/>"
        "<code>py -3.14 -m uvicorn backend.app.main:app --host 127.0.0.1 --port 8080 --log-level info</code><br/><br/>"
        "<b>Run all 28 automated integration tests:</b><br/>"
        "<code>py -3.14 -m pytest backend/tests/test_api.py -v</code><br/><br/>"
        "<b>Run multi-container PostgreSQL 16 stack via Docker Compose:</b><br/>"
        "<code>docker-compose -f devops/docker-compose.yml up --build</code>"
    )
    t_cmds = Table([[Paragraph(cmds, st["code"])]], colWidths=[535])
    t_cmds.setStyle(TableStyle([
        ('BACKGROUND',(0,0),(-1,-1), colors.HexColor("#0f172a")),
        ('BOX',(0,0),(-1,-1),1,colors.HexColor("#334155")),
        ('TOPPADDING',(0,0),(-1,-1),7),('BOTTOMPADDING',(0,0),(-1,-1),7),
        ('LEFTPADDING',(0,0),(-1,-1),9),('RIGHTPADDING',(0,0),(-1,-1),9),
    ]))
    story.append(t_cmds)

    doc.build(story, canvasmaker=NumberedCanvas)
    print(f"[+] PDF generated successfully: {filename}")


if __name__ == "__main__":
    build_pdf()
