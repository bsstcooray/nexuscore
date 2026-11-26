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
# Numbered Canvas (header / footer)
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
            self.drawString(32, 815, "NexusCore — GitHub Work Breakdown & File Allocation (Group AC)")
            self.setStrokeColor(colors.HexColor("#cbd5e1"))
            self.setLineWidth(0.4)
            self.line(32, 810, 563, 810)
        self.drawRightString(563, 18, f"Page {self._pageNumber} of {total}")
        self.drawString(32, 18, "HelaNexus Software Solutions  |  CS304.3 Advanced Database Management Systems")
        self.setStrokeColor(colors.HexColor("#cbd5e1"))
        self.setLineWidth(0.4)
        self.line(32, 27, 563, 27)
        self.restoreState()


# ---------------------------------------------------------------------------
# Colour palette
# ---------------------------------------------------------------------------
C_DARK   = colors.HexColor("#0f172a")
C_ACCENT = colors.HexColor("#0284c7")
C_SUB    = colors.HexColor("#334155")
C_BORDER = colors.HexColor("#e2e8f0")
C_LIGHT  = colors.HexColor("#f8fafc")
C_DB     = colors.HexColor("#14532d")   # green
C_BE     = colors.HexColor("#1e3a5f")   # blue-navy
C_FE     = colors.HexColor("#4c1d95")   # purple
C_DBLT   = colors.HexColor("#dcfce7")
C_BELT   = colors.HexColor("#dbeafe")
C_FELT   = colors.HexColor("#ede9fe")
WHITE    = colors.white


# ---------------------------------------------------------------------------
# Style factory
# ---------------------------------------------------------------------------
def make_styles():
    base = getSampleStyleSheet()

    def ps(name, parent="Normal", **kw):
        return ParagraphStyle(name, parent=base[parent], **kw)

    return {
        "title":    ps("T",  "Heading1", fontName="Helvetica-Bold",  fontSize=17, leading=21, textColor=C_DARK,   spaceAfter=2),
        "sub":      ps("S",  fontName="Helvetica",       fontSize=9,  leading=12, textColor=C_ACCENT, spaceAfter=5),
        "meta":     ps("M",  fontName="Helvetica",       fontSize=7.8,leading=10.5, textColor=C_SUB),
        "h2":       ps("H2", "Heading2", fontName="Helvetica-Bold",  fontSize=11.5,leading=14.5, textColor=C_DARK,   spaceBefore=6, spaceAfter=4),
        "h3":       ps("H3", "Heading3", fontName="Helvetica-Bold",  fontSize=9.5, leading=12.5, textColor=C_ACCENT, spaceBefore=6, spaceAfter=3),
        "body":     ps("B",  fontName="Helvetica",       fontSize=8,  leading=11, textColor=C_SUB),
        "code":     ps("C",  fontName="Courier",         fontSize=6.5,leading=8.5, textColor=colors.HexColor("#0369a1")),
        "th":       ps("TH", fontName="Helvetica-Bold",  fontSize=7.5,leading=10, textColor=WHITE),
        "td":       ps("TD", fontName="Helvetica",       fontSize=7,  leading=9.2, textColor=C_SUB),
        "tdb":      ps("TDB",fontName="Helvetica-Bold",  fontSize=7,  leading=9.2, textColor=C_DARK),
        "tdcode":   ps("TDC",fontName="Courier",         fontSize=6.3,leading=8.2, textColor=colors.HexColor("#0369a1")),
        "badge_db": ps("BDB",fontName="Helvetica-Bold",  fontSize=6.5,leading=8,  textColor=C_DB),
        "badge_be": ps("BBE",fontName="Helvetica-Bold",  fontSize=6.5,leading=8,  textColor=C_BE),
        "badge_fe": ps("BFE",fontName="Helvetica-Bold",  fontSize=6.5,leading=8,  textColor=C_FE),
    }


# ---------------------------------------------------------------------------
# Member data  (each member: frontend + backend + database)
# ---------------------------------------------------------------------------
MEMBERS = [
    {
        "id": "1", "name": "W.G.B.D. Gamage", "sid": "35273",
        "role": "Backend Lead, FastAPI Core & GitHub Integration",
        "branch": "feature/35273-backend-github-gamage",
        "db_files":  ["database/02_stored_procedures.sql  → sp_sync_github_staging() upsert procedure"],
        "be_files":  ["backend/app/main.py  — FastAPI entry point, lifespan, CORS, WebSocket, /api/health",
                      "backend/app/routers/github_sync.py  — webhook ingestion, staging queue, process-staging",
                      "requirements.txt  — all Python dependencies"],
        "fe_files":  ["app.js : Lines 710–792  — GitHub staging queue panel (live sync controls)",
                      "index.html : Lines 760–783  — <section id='view-github-sync'>"],
        "bullets": [
            "FastAPI lifespan, CORS middleware, WebSocket /ws/alerts broadcast manager.",
            "Decoupled GitHub webhook receiver that writes payloads into GITHUB_STAGING before validation.",
            "sp_sync_github_staging() promotes validated staging rows into the BUG table atomically.",
        ]
    },
    {
        "id": "2", "name": "G.J.B.I. Perera", "sid": "36626",
        "role": "Schema Design, Migrations & 10,000+ Synthetic Data",
        "branch": "feature/36626-schema-data-perera",
        "db_files":  ["database/01_schema_27_entities.sql  → Tables 1–11 (Core Business domain)",
                      "database/05_seed_synthetic_data.sql  — 11,000+ synthetic seed rows",
                      "database/generate_data.py  — synthetic data generator script"],
        "be_files":  ["backend/app/models.py  — 27 SQLAlchemy ORM models",
                      "backend/app/schemas.py  — Pydantic request/response schemas"],
        "fe_files":  ["app.js : Lines 1089–1180  — Entity Schema Inspector (27-table browser)",
                      "index.html : Lines 876–1004  — <section id='view-database'>"],
        "bullets": [
            "27-entity schema normalised to 3NF/BCNF across 6 architectural domains.",
            "Foreign-key cascades, CHECK constraints, UNIQUE candidate keys on all 27 tables.",
            "Python generator producing 11,000+ SQL INSERT statements for load/stress testing.",
        ]
    },
    {
        "id": "3", "name": "R.G.M.N. Jayawardhana", "sid": "36909",
        "role": "Stored Procedures, ACID Transactions & Smart Assignment Engine",
        "branch": "feature/36909-stored-procedures-smart-assign-jayawardhana",
        "db_files":  ["database/02_stored_procedures.sql  → sp_assign_task_smart() with SELECT FOR UPDATE",
                      "database/02_stored_procedures.sql  → sp_refresh_project_metrics() weekly burndown rollup"],
        "be_files":  ["backend/app/routers/smart_assign.py  — /candidates scoring + /allocate ACID endpoint"],
        "fe_files":  ["app.js : Lines 644–709  — Smart Assignee panel (ranked candidate cards + scoring)",
                      "index.html : Lines 712–759  — <section id='view-smart-assign'>"],
        "bullets": [
            "sp_assign_task_smart(): weighted formula — Skill×0.45 + Capacity×0.35 + Dept×0.20.",
            "SELECT FOR UPDATE row lock on TASK and EMPLOYEE prevents double-allocation race conditions.",
            "sp_refresh_project_metrics() aggregates cycle time, burndown % and open bugs per project.",
        ]
    },
    {
        "id": "4", "name": "N.H.M. Sivmini", "sid": "37097",
        "role": "Database Triggers, Hash-Chain Audit Ledger & Telemetry Alerts",
        "branch": "feature/37097-triggers-audit-chain-sivmini",
        "db_files":  ["database/03_triggers_and_audit.sql  — All 6 BEFORE/AFTER triggers:",
                      "  trg_audit_chain_insert_update_delete  (SHA-256 hash chain)",
                      "  trg_prevent_audit_tamper  (append-only guard)",
                      "  trg_task_status_history  |  trg_telemetry_app_rule_alert",
                      "  trg_enforce_task_dependency  |  trg_update_project_health"],
        "be_files":  ["backend/app/routers/telemetry.py  — session start/stop, heartbeat, alert endpoints",
                      "services/desktop_activity_agent.py  — PDPA foreground process monitor"],
        "fe_files":  ["app.js : Lines 596–643  — Work Session Timer & Telemetry panel",
                      "index.html : Lines 784–849  — <section id='view-telemetry'>"],
        "bullets": [
            "trg_audit_chain_insert_update_delete appends SHA-256(prev_hash ∥ table ∥ id ∥ action ∥ payload).",
            "trg_prevent_audit_tamper raises RESTRICT exception on any UPDATE/DELETE against AUDIT_LOG.",
            "Telemetry agent streams active window process names to /api/telemetry/heartbeat (PDPA 2022).",
        ]
    },
    {
        "id": "5", "name": "K.P.C.J. Bimsari", "sid": "37054",
        "role": "Database Security — RBAC, Row-Level Security, Argon2 & TOTP MFA",
        "branch": "feature/37054-security-rbac-rls-bimsari",
        "db_files":  ["database/01_schema_27_entities.sql  → Lines 444–490:",
                      "  ALTER TABLE CLIENT/TIME_LOG/AUDIT_LOG/USER_SESSION ENABLE ROW LEVEL SECURITY",
                      "  CREATE POLICY rls_client_access_policy  (clients see only their own row)",
                      "  CREATE POLICY rls_timelog_developer_policy  (devs see own time logs)",
                      "  CREATE POLICY rls_audit_log_admin_only  (CEO only)",
                      "  CREATE POLICY rls_user_session_isolation  (session owner only)",
                      "database/06_pgtap_tests.sql  — 35 pgTAP assertions (RLS, Argon2, triggers, MV)"],
        "be_files":  ["backend/app/security.py  — Argon2id hashing, RFC 7519 JWT, TOTP, 401 guard",
                      "backend/app/routers/auth.py  — /login, /mfa/setup, /mfa/verify, /me"],
        "fe_files":  ["app.js : Lines 389–595  — Auth flow: JWT storage, role-based routing",
                      "index.html : Lines 36–172  — Login screen (glassmorphism panel, quick-role buttons)"],
        "bullets": [
            "Argon2id (time=3, mem=64 MB, p=4) — no SHA-256, no plaintext bypass passwords.",
            "PyJWT tokens contain sub, role, user_id, iat, iss, exp — 401 returned if absent or expired.",
            "4 RLS policies restrict row visibility at the PostgreSQL engine level, not application code.",
        ]
    },
    {
        "id": "6", "name": "H.K. Dinura", "sid": "37210",
        "role": "B-tree / GIN / Trigram / BRIN Indexing & Query Performance",
        "branch": "feature/37210-indexes-perf-dinura",
        "db_files":  ["database/04_indexes_and_perf.sql  — B-tree, GIN, pg_trgm, BRIN, partial indexes",
                      "  + EXPLAIN (ANALYZE, BUFFERS) benchmarks demonstrating 50%+ speedup"],
        "be_files":  ["backend/app/database.py  — SQLAlchemy engine, session factory, get_db()",
                      "backend/app/routers/database_admin.py  — /db/schema, /db/procedures/run, /db/sql/execute"],
        "fe_files":  ["app.js : Lines 995–1088  — Stored Procedure Runner Console",
                      "app.js : Lines 1181–1254  — pg_trgm Fuzzy Client Search Simulator",
                      "index.html : database console + procedure runner modal HTML"],
        "bullets": [
            "B-tree indexes on all FK columns; partial index on TASK(status) for active-task fast scans.",
            "GIN index on AUDIT_LOG.new_data JSONB; BRIN on ACTIVITY_EVENT.event_time (partitioned).",
            "pg_trgm GIN index on CLIENT.company_name enables similarity() fuzzy deduplication.",
        ]
    },
    {
        "id": "7", "name": "H.I. Nirmal", "sid": "35172",
        "role": "Analytics, Materialized Views & Metric Forecasting",
        "branch": "feature/35172-analytics-materialized-views-nirmal",
        "db_files":  ["database/02_stored_procedures.sql  → Materialized Views section:",
                      "  CREATE MATERIALIZED VIEW mv_sprint_burndown (sprint velocity + completion %)",
                      "  CREATE MATERIALIZED VIEW mv_client_project_summary (executive delivery snapshot)",
                      "  UNIQUE indexes enabling REFRESH MATERIALIZED VIEW CONCURRENTLY",
                      "  sp_refresh_all_materialized_views() — lock-free concurrent refresh proc"],
        "be_files":  ["backend/app/routers/overview.py  — /metrics, /burndown, /recent-audits"],
        "fe_files":  ["app.js : overview data-fetch and KPI render functions",
                      "index.html : Lines 341–582  — <section id='view-overview'> full CEO dashboard"],
        "bullets": [
            "mv_sprint_burndown aggregates total_tasks, completed_tasks, completion_pct per sprint.",
            "mv_client_project_summary gives CEO avg health score and total contract value per client.",
            "REFRESH CONCURRENTLY uses unique indexes so reads continue without table lock during refresh.",
        ]
    },
    {
        "id": "8", "name": "M.F.S. Zainab", "sid": "36484",
        "role": "Database Architecture Documentation, Schema (Domains 2–6) & Projects Backend",
        "branch": "feature/36484-architecture-docs-projects-zainab",
        "db_files":  ["database/01_schema_27_entities.sql  → Tables 12–27:",
                      "  Domain 2: SYNC_RUN, GITHUB_STAGING",
                      "  Domain 3: WORK_SESSION, ACTIVITY_EVENT (partitioned), APP_RULE, ALERT",
                      "  Domain 4: SKILL, EMPLOYEE_SKILL, TASK_SKILL, TASK_DEPENDENCY,",
                      "            TASK_STATUS_HISTORY, PROJECT_METRIC_SNAPSHOT, ASSIGNMENT_SUGGESTION",
                      "  Domain 5: USER_SESSION, LOGIN_ATTEMPT",
                      "  Domain 6: AI_INTERACTION_LOG",
                      "database/seed_users.py  — user seed utility"],
        "be_files":  ["backend/app/routers/projects.py  — /projects, /kanban, /tasks/{id}/status",
                      "backend/app/config.py  — Settings class (SECRET_KEY, DATABASE_URL, JWT config)"],
        "fe_files":  ["app.js : Lines 941–994  — Task Modal Handlers (Kanban task detail + status update)",
                      "index.html : Lines 587–711  — <section id='view-projects'> Kanban sprint board",
                      "README.md  — full project documentation (architecture, security, setup, team)"],
        "bullets": [
            "13 remaining schema entities across 5 domains (GitHub, Telemetry, Analytics, Security, AI).",
            "ACTIVITY_EVENT uses RANGE partitioning by month for PDPA 2022 retention-purge compliance.",
            "README covers Argon2 security, RLS policies, materialized views, and PostgreSQL setup guide.",
        ]
    },
    {
        "id": "9", "name": "B.S.S.T. Cooray", "sid": "37226",
        "role": "Frontend UI/UX, Particle Switcher, Web Audio SFX, Mascot AI & Guided Tour",
        "branch": "feature/37226-frontend-ui-mascot-ai-cooray",
        "db_files":  ["database/02_stored_procedures.sql  → sp_process_activity_event() (alert scoring)",
                      "database/02_stored_procedures.sql  → sp_merge_duplicate_clients() (pg_trgm dedup)"],
        "be_files":  ["backend/app/routers/gemini_ai.py  — /api/gemini/query, /api/gemini/logs",
                      "services/gemini_service.py  — Google Generative AI client wrapper"],
        "fe_files":  ["styles.css  — 2,514-line glassmorphism stylesheet (RGB animations, Kanban, particles)",
                      "mascot.js  — AI mascot bot controller (animated chatbot overlay)",
                      "app.js : Lines 1–340  — SoundEngine class, particle switcher, swipe animations",
                      "app.js : Lines 835–940  — 3-page Guided Tour (system architecture walkthrough)",
                      "index.html : Lines 1–35  (head/meta) + Lines 1135–end  (tour modal)",
                      "particlesjs-config.json / -nasa.json / -snow.json  — 3 particle theme configs"],
        "bullets": [
            "SoundEngine: Web Audio API synthesiser — click, alert, success FX (no MP3 files needed).",
            "3-variant particle switcher (Mesh, NASA Nebula, Christmas Snow) with swipe-up/down CSS.",
            "Mascot AI widget integrates Gemini API for natural-language SQL assistance.",
        ]
    },
    {
        "id": "10", "name": "H.C.S. Dilruk", "sid": "35408",
        "role": "DevOps, Docker Compose, CI Pipeline, WAL Archiving & PITR Recovery",
        "branch": "feature/35408-devops-docker-testing-dilruk",
        "db_files":  ["database/02_stored_procedures.sql  → sp_verify_audit_hash_chain() (SHA-256 recompute)",
                      "devops/scripts/backup_wal.sh  — pg_basebackup + WAL continuous archiving",
                      "devops/scripts/restore_pitr.sh  — Point-in-Time Recovery restore drill"],
        "be_files":  ["backend/tests/test_api.py  — 17 pytest tests (Argon2, JWT, 401, ACID, audit chain)",
                      "services/github_sync_service.py  — background GitHub polling worker",
                      "verify_login_and_tour.py  — end-to-end browser verification script"],
        "fe_files":  ["app.js : Lines 1255–1301  — Tamper-Proof Audit Attack Simulator UI",
                      "app.js : Lines 1302–end    — DOMContentLoaded initialisation & event binding",
                      "index.html : Lines 173–340  — Sidebar navigation (role-aware links + particle buttons)",
                      "devops/docker-compose.yml  — PostgreSQL 16 + FastAPI + sync worker",
                      "devops/Dockerfile.backend  — FastAPI container build",
                      "devops/.github/workflows/ci.yml  — GitHub Actions CI (pytest + Docker build)"],
        "bullets": [
            "Docker Compose spins up PostgreSQL 16 (pg_trgm, pgcrypto), FastAPI, and sync worker.",
            "WAL archiving + PITR scripts tested with pg_basebackup and recovery_target_time.",
            "17 pytest tests: auth, Argon2 hash format, 401 guard, DB file exposure, ACID allocation.",
        ]
    },
]

# ---------------------------------------------------------------------------
# Badge helper
# ---------------------------------------------------------------------------
def layer_badge_table(st, db, be, fe):
    rows = []
    for label, style, bg in [("🗄 DATABASE", st["badge_db"], C_DBLT),
                               ("⚙ BACKEND",  st["badge_be"], C_BELT),
                               ("🖥 FRONTEND", st["badge_fe"], C_FELT)]:
        rows.append(Paragraph(label, ParagraphStyle("lbl", fontName="Helvetica-Bold",
            fontSize=6, leading=7.5, textColor=bg.clone() if hasattr(bg,'clone') else WHITE)))
    # Return as text tags only (simple approach)
    return (
        f'<font color="#14532d"><b>🗄 DATABASE</b></font>  '
        f'<font color="#1e3a5f"><b>⚙ BACKEND</b></font>  '
        f'<font color="#4c1d95"><b>🖥 FRONTEND</b></font>'
    )


# ---------------------------------------------------------------------------
# Main build
# ---------------------------------------------------------------------------
def build_pdf(filename="NexusCore_GitHub_File_Allocation_Group_AC.pdf"):
    doc = SimpleDocTemplate(filename, pagesize=A4,
                            leftMargin=32, rightMargin=32,
                            topMargin=32, bottomMargin=38)
    st = make_styles()
    story = []

    # ── COVER ───────────────────────────────────────────────────────────────
    story.append(Paragraph("NexusCore — Repository File Allocation", st["title"]))
    story.append(Paragraph(
        "GitHub Distribution &amp; Work Breakdown Matrix  •  Every Member: Frontend + Backend + Database  |  Group AC",
        st["sub"]))

    meta_rows = [[
        Paragraph("<b>Organization:</b> HelaNexus Software Solutions<br/>"
                  "<b>Module:</b> CS304.3 Advanced DBMS | Batch 25.1/24.2", st["meta"]),
        Paragraph("<b>Group:</b> Group AC<br/>"
                  "<b>Lecturers:</b> Mr. Saravanapavan Nasiketha, Mr. Savindu Dhamsara", st["meta"]),
        Paragraph("<b>Stack:</b> PostgreSQL 16+ / FastAPI / Vanilla JS<br/>"
                  "<b>Members:</b> 10 — each contributes DB + Backend + Frontend", st["meta"])
    ]]
    t = Table(meta_rows, colWidths=[185, 185, 161])
    t.setStyle(TableStyle([
        ('BACKGROUND', (0,0),(-1,-1), colors.HexColor("#f1f5f9")),
        ('BOX',(0,0),(-1,-1),1,colors.HexColor("#cbd5e1")),
        ('INNERGRID',(0,0),(-1,-1),0.5,colors.HexColor("#e2e8f0")),
        ('TOPPADDING',(0,0),(-1,-1),4), ('BOTTOMPADDING',(0,0),(-1,-1),4),
        ('LEFTPADDING',(0,0),(-1,-1),7), ('RIGHTPADDING',(0,0),(-1,-1),7),
    ]))
    story.append(t)
    story.append(Spacer(1, 5))
    story.append(Paragraph(
        "This matrix defines the official file distribution for <b>Group AC</b>, directly matching the roles in "
        "Section 1 and Section 6 of the approved <i>NexusCore Project Proposal</i>. "
        "<b>Every member contributes at least one database script, one backend file, and one frontend section</b>, "
        "ensuring a balanced, verifiable contribution visible in <code>git log --author</code>.",
        st["body"]))
    story.append(Spacer(1, 6))

    # ── MASTER SUMMARY TABLE ─────────────────────────────────────────────────
    story.append(Paragraph("Master Allocation Summary (10 Members × 3 Layers)", st["h2"]))

    hdr = [Paragraph(h, st["th"]) for h in ["#", "Member / ID", "Proposal Role",
                                              "🗄 Database Layer", "⚙ Backend Layer", "🖥 Frontend Layer"]]
    rows = [hdr]
    for m in MEMBERS:
        rows.append([
            Paragraph(m["id"], st["tdb"]),
            Paragraph(f"{m['name']}<br/><b>{m['sid']}</b>", st["td"]),
            Paragraph(m["role"], st["tdb"]),
            Paragraph("<br/>".join(m["db_files"][:2]).replace("→","→"), st["tdcode"]),
            Paragraph("<br/>".join(m["be_files"][:2]), st["tdcode"]),
            Paragraph("<br/>".join(m["fe_files"][:2]), st["tdcode"]),
        ])

    tbl = Table(rows, colWidths=[14, 88, 100, 108, 108, 113], repeatRows=1)
    ts = [
        ('BACKGROUND',(0,0),(-1,0), C_DARK),
        ('ALIGN',(0,0),(0,-1),'CENTER'),
        ('VALIGN',(0,0),(-1,-1),'TOP'),
        ('GRID',(0,0),(-1,-1),0.4, C_BORDER),
        ('TOPPADDING',(0,0),(-1,-1),2), ('BOTTOMPADDING',(0,0),(-1,-1),2),
        ('LEFTPADDING',(0,0),(-1,-1),3), ('RIGHTPADDING',(0,0),(-1,-1),3),
        # colour bands per layer
        ('BACKGROUND',(3,1),(3,-1), C_DBLT),
        ('BACKGROUND',(4,1),(4,-1), C_BELT),
        ('BACKGROUND',(5,1),(5,-1), C_FELT),
    ]
    for i in range(1, len(rows)):
        if i % 2 == 0:
            ts.append(('BACKGROUND',(0,i),(2,i), colors.HexColor("#f1f5f9")))
    tbl.setStyle(TableStyle(ts))
    story.append(tbl)

    # ── UPLOAD ORDER NOTE ────────────────────────────────────────────────────
    story.append(Spacer(1, 6))
    order_data = [[
        Paragraph("<b>Recommended upload order per member:</b><br/>"
                  "① Database SQL scripts first  →  "
                  "② Backend Python files second  →  "
                  "③ Frontend HTML/JS/CSS sections third<br/>"
                  "Branch naming: <code>feature/&lt;student-id&gt;-&lt;role&gt;-&lt;lastname&gt;</code>  "
                  "→ PR into <code>main</code>", st["body"])
    ]]
    t_order = Table(order_data, colWidths=[531])
    t_order.setStyle(TableStyle([
        ('BACKGROUND',(0,0),(-1,-1), colors.HexColor("#fefce8")),
        ('BOX',(0,0),(-1,-1),1,colors.HexColor("#fde047")),
        ('TOPPADDING',(0,0),(-1,-1),5),('BOTTOMPADDING',(0,0),(-1,-1),5),
        ('LEFTPADDING',(0,0),(-1,-1),8),('RIGHTPADDING',(0,0),(-1,-1),8),
    ]))
    story.append(t_order)

    # ── INDIVIDUAL DETAIL PAGES ───────────────────────────────────────────────
    for idx, m in enumerate(MEMBERS):
        story.append(PageBreak())

        # Header card
        story.append(Paragraph(
            f"Member {m['id']} of 10  —  {m['name']}  <font color='#64748b'>({m['sid']})</font>",
            st["h2"]))
        story.append(Paragraph(f"<b>Role:</b> {m['role']}", st["h3"]))
        story.append(Paragraph(f"<b>Git Branch:</b> <code>{m['branch']}</code>", st["body"]))
        story.append(Spacer(1, 4))

        # 3-column layer table
        def layer_col(label, files, bg, fg):
            content = [Paragraph(f"<b>{label}</b>", ParagraphStyle(
                "lhdr", fontName="Helvetica-Bold", fontSize=7.5, leading=10, textColor=fg))]
            content.append(Spacer(1, 2))
            for f in files:
                content.append(Paragraph(f"• {f}", ParagraphStyle(
                    "lbody", fontName="Courier", fontSize=6.3, leading=8.5,
                    textColor=colors.HexColor("#0369a1"))))
            return content

        db_col  = layer_col("🗄  DATABASE FILES",  m["db_files"], C_DBLT, C_DB)
        be_col  = layer_col("⚙  BACKEND FILES",   m["be_files"], C_BELT, C_BE)
        fe_col  = layer_col("🖥  FRONTEND FILES",  m["fe_files"], C_FELT, C_FE)

        # Wrap each column in a Table cell
        def wrap(content, bg):
            inner = Table([[c] for c in content], colWidths=[164])
            inner.setStyle(TableStyle([
                ('BACKGROUND',(0,0),(-1,-1),bg),
                ('TOPPADDING',(0,0),(-1,-1),2), ('BOTTOMPADDING',(0,0),(-1,-1),1),
                ('LEFTPADDING',(0,0),(-1,-1),2), ('RIGHTPADDING',(0,0),(-1,-1),2),
            ]))
            return inner

        layer_tbl = Table([[wrap(db_col, C_DBLT), wrap(be_col, C_BELT), wrap(fe_col, C_FELT)]],
                          colWidths=[172, 172, 172])
        layer_tbl.setStyle(TableStyle([
            ('BOX',(0,0),(-1,-1),0.8,C_BORDER),
            ('INNERGRID',(0,0),(-1,-1),0.5,C_BORDER),
            ('VALIGN',(0,0),(-1,-1),'TOP'),
            ('TOPPADDING',(0,0),(-1,-1),5),('BOTTOMPADDING',(0,0),(-1,-1),5),
            ('LEFTPADDING',(0,0),(-1,-1),4),('RIGHTPADDING',(0,0),(-1,-1),4),
        ]))
        story.append(layer_tbl)
        story.append(Spacer(1, 7))

        # Key responsibilities
        story.append(Paragraph("<b>Key Technical Responsibilities:</b>", st["body"]))
        story.append(Spacer(1, 2))
        for b in m["bullets"]:
            story.append(Paragraph(f"  •  {b}", st["body"]))
        story.append(Spacer(1, 6))

        # Git quick-ref
        branch = m["branch"]
        git_text = (
            f"<b>① Create branch:</b>  <code>git checkout -b {branch}</code><br/>"
            f"<b>② Stage DB files:</b>  <code>git add database/...</code><br/>"
            f"<b>③ Stage Backend:</b>   <code>git add backend/...</code><br/>"
            f"<b>④ Stage Frontend:</b>  <code>git add app.js index.html styles.css ...</code><br/>"
            f"<b>⑤ Commit:</b>          <code>git commit -m \"feat({m['sid']}): implement {m['role'].split(',')[0].lower()}\"</code><br/>"
            f"<b>⑥ Push &amp; PR:</b>       <code>git push -u origin {branch}</code>"
        )
        t_git = Table([[Paragraph(git_text, st["code"])]], colWidths=[531])
        t_git.setStyle(TableStyle([
            ('BACKGROUND',(0,0),(-1,-1), colors.HexColor("#0f172a")),
            ('BOX',(0,0),(-1,-1),1,colors.HexColor("#334155")),
            ('TOPPADDING',(0,0),(-1,-1),7),('BOTTOMPADDING',(0,0),(-1,-1),7),
            ('LEFTPADDING',(0,0),(-1,-1),10),('RIGHTPADDING',(0,0),(-1,-1),10),
        ]))
        story.append(t_git)
        story.append(HRFlowable(width="100%", thickness=0.4, color=C_BORDER, spaceBefore=8, spaceAfter=0))

    # ── GIT RULES PAGE ───────────────────────────────────────────────────────
    story.append(PageBreak())
    story.append(Paragraph("Git Collaboration, Workflow &amp; Commit Standards", st["h2"]))

    rules = [
        ("<b>1. Feature Branch Isolation:</b>",
         "Never commit directly to <code>main</code>. Each member works exclusively in their designated branch "
         "<code>feature/&lt;student-id&gt;-&lt;role&gt;-&lt;lastname&gt;</code>."),
        ("<b>2. Strict .gitignore Enforcement:</b>",
         "Never commit <code>.venv/</code>, <code>__pycache__/</code>, <code>node_modules/</code>, "
         "<code>*.db</code> SQLite files, or any <code>.env</code> secrets."),
        ("<b>3. Layered Commit Order:</b>",
         "Always commit database SQL scripts first, Python backend files second, and frontend "
         "HTML/JS/CSS sections third. This creates clean, reviewable commits."),
        ("<b>4. Semantic Commit Messages:</b>",
         "<code>feat:</code> new features  •  <code>fix:</code> bug fixes  •  <code>db:</code> SQL changes  "
         "•  <code>test:</code> tests  •  <code>devops:</code> Docker/CI changes"),
        ("<b>5. Pre-PR Verification:</b>",
         "Run <code>py -3.14 -m pytest backend/tests/test_api.py -v</code> (all 17 must pass) and confirm "
         "<code>http://127.0.0.1:8080/</code> loads correctly before opening your Pull Request."),
        ("<b>6. Shared SQL File Coordination:</b>",
         "<code>database/01_schema_27_entities.sql</code> is split between Member 2 (tables 1–11) and Member 8 "
         "(tables 12–27). Coordinate merge order. <code>database/02_stored_procedures.sql</code> is split across "
         "Members 1, 3, 7, 9, and 10 — each owns their procedure section."),
    ]
    for title, detail in rules:
        story.append(KeepTogether([
            Paragraph(title, st["body"]),
            Paragraph(detail, st["body"]),
            Spacer(1, 5),
        ]))

    story.append(Spacer(1, 6))
    story.append(Paragraph("Quick Test &amp; Run Commands", st["h3"]))
    cmds = (
        "<b>Start backend server:</b><br/>"
        "<code>py -3.14 -m uvicorn backend.app.main:app --host 127.0.0.1 --port 8080 --log-level info</code><br/><br/>"
        "<b>Run full pytest suite (17 tests):</b><br/>"
        "<code>py -3.14 -m pytest backend/tests/test_api.py -v</code><br/><br/>"
        "<b>Run with PostgreSQL (Docker):</b><br/>"
        "<code>docker-compose -f devops/docker-compose.yml up --build</code>"
    )
    t_cmds = Table([[Paragraph(cmds, st["code"])]], colWidths=[531])
    t_cmds.setStyle(TableStyle([
        ('BACKGROUND',(0,0),(-1,-1), colors.HexColor("#0f172a")),
        ('BOX',(0,0),(-1,-1),1,colors.HexColor("#334155")),
        ('TOPPADDING',(0,0),(-1,-1),8),('BOTTOMPADDING',(0,0),(-1,-1),8),
        ('LEFTPADDING',(0,0),(-1,-1),10),('RIGHTPADDING',(0,0),(-1,-1),10),
    ]))
    story.append(t_cmds)

    # ── BUILD ────────────────────────────────────────────────────────────────
    doc.build(story, canvasmaker=NumberedCanvas)
    print(f"[+] PDF generated: {filename}")


if __name__ == "__main__":
    build_pdf()
