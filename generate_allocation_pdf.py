import os
import sys
from reportlab.lib.pagesizes import A4
from reportlab.lib import colors
from reportlab.lib.styles import getSampleStyleSheet, ParagraphStyle
from reportlab.platypus import (
    SimpleDocTemplate, Paragraph, Spacer, Table, TableStyle, PageBreak, KeepTogether, HRFlowable
)
from reportlab.pdfgen import canvas

class NumberedCanvas(canvas.Canvas):
    def __init__(self, *args, **kwargs):
        super(NumberedCanvas, self).__init__(*args, **kwargs)
        self._saved_page_states = []

    def showPage(self):
        self._saved_page_states.append(dict(self.__dict__))
        self._startPage()

    def save(self):
        num_pages = len(self._saved_page_states)
        for state in self._saved_page_states:
            self.__dict__.update(state)
            self.draw_page_decorations(num_pages)
            super(NumberedCanvas, self).showPage()
        super(NumberedCanvas, self).save()

    def draw_page_decorations(self, page_count):
        self.saveState()
        self.setFont("Helvetica", 8)
        self.setFillColor(colors.HexColor("#64748b"))
        
        # Header (pages > 1)
        if self._pageNumber > 1:
            self.drawString(32, 815, "NexusCore — GitHub Work Breakdown & File Allocation (Group AC)")
            self.setStrokeColor(colors.HexColor("#cbd5e1"))
            self.setLineWidth(0.5)
            self.line(32, 809, 563, 809)

        # Footer (all pages)
        footer_text = f"Page {self._pageNumber} of {page_count}"
        self.drawRightString(563, 18, footer_text)
        self.drawString(32, 18, "HelaNexus Software Solutions | CS304.3 Advanced Database Management Systems")
        self.setStrokeColor(colors.HexColor("#cbd5e1"))
        self.setLineWidth(0.5)
        self.line(32, 27, 563, 27)
        self.restoreState()

def build_pdf(filename="NexusCore_GitHub_File_Allocation_Group_AC.pdf"):
    doc = SimpleDocTemplate(
        filename,
        pagesize=A4,
        leftMargin=32,
        rightMargin=32,
        topMargin=32,
        bottomMargin=32
    )

    styles = getSampleStyleSheet()
    
    # Custom Palette
    c_primary = colors.HexColor("#0f172a")     # Slate 900
    c_accent = colors.HexColor("#0284c7")      # Sky 600
    c_sub = colors.HexColor("#334155")         # Slate 700
    c_border = colors.HexColor("#e2e8f0")      # Slate 200
    c_bg_light = colors.HexColor("#f8fafc")    # Slate 50
    c_bg_head = colors.HexColor("#0f172a")

    title_style = ParagraphStyle(
        'DocTitle',
        parent=styles['Heading1'],
        fontName='Helvetica-Bold',
        fontSize=17,
        leading=21,
        textColor=c_primary,
        spaceAfter=2
    )

    subtitle_style = ParagraphStyle(
        'DocSub',
        parent=styles['Normal'],
        fontName='Helvetica',
        fontSize=9,
        leading=12,
        textColor=c_accent,
        spaceAfter=6
    )

    meta_style = ParagraphStyle(
        'DocMeta',
        parent=styles['Normal'],
        fontName='Helvetica',
        fontSize=7.8,
        leading=10.5,
        textColor=c_sub
    )

    h2_style = ParagraphStyle(
        'SectionH2',
        parent=styles['Heading2'],
        fontName='Helvetica-Bold',
        fontSize=11.5,
        leading=14.5,
        textColor=c_primary,
        spaceBefore=6,
        spaceAfter=4
    )

    h3_style = ParagraphStyle(
        'SectionH3',
        parent=styles['Heading3'],
        fontName='Helvetica-Bold',
        fontSize=9.5,
        leading=12.5,
        textColor=c_accent,
        spaceBefore=6,
        spaceAfter=3
    )

    body_style = ParagraphStyle(
        'BodyDark',
        parent=styles['Normal'],
        fontName='Helvetica',
        fontSize=8,
        leading=11,
        textColor=c_sub
    )

    code_style = ParagraphStyle(
        'CodeSnippet',
        parent=styles['Normal'],
        fontName='Courier',
        fontSize=6.8,
        leading=8.8,
        textColor=colors.HexColor("#0369a1")
    )

    th_style = ParagraphStyle(
        'TableHead',
        parent=styles['Normal'],
        fontName='Helvetica-Bold',
        fontSize=7.5,
        leading=10,
        textColor=colors.white
    )

    td_style = ParagraphStyle(
        'TableText',
        parent=styles['Normal'],
        fontName='Helvetica',
        fontSize=7,
        leading=9.2,
        textColor=c_sub
    )

    td_bold = ParagraphStyle(
        'TableTextBold',
        parent=styles['Normal'],
        fontName='Helvetica-Bold',
        fontSize=7,
        leading=9.2,
        textColor=c_primary
    )

    story = []

    # Title & Banner
    story.append(Paragraph("NexusCore — Repository File Allocation", title_style))
    story.append(Paragraph("GitHub Distribution & Work Breakdown Matrix Based on Proposal Roles | Group AC", subtitle_style))
    
    # Meta Box
    meta_data = [
        [
            Paragraph("<b>Target Organization:</b> HelaNexus Software Solutions<br/><b>Module Code:</b> CS304.3 Advanced DBMS | Batch 25.1/24.2", meta_style),
            Paragraph("<b>Group:</b> Group - AC<br/><b>Lecturers:</b> Mr. Saravanapavan Nasiketha, Mr. Savindu Dhamsara", meta_style),
            Paragraph("<b>Architecture:</b> PostgreSQL 16+ / FastAPI / Web UI<br/><b>Repository:</b> 10 Member Sprints Ready for GitHub", meta_style)
        ]
    ]
    t_meta = Table(meta_data, colWidths=[185, 185, 161])
    t_meta.setStyle(TableStyle([
        ('BACKGROUND', (0,0), (-1,-1), colors.HexColor("#f1f5f9")),
        ('BOX', (0,0), (-1,-1), 1, colors.HexColor("#cbd5e1")),
        ('INNERGRID', (0,0), (-1,-1), 0.5, colors.HexColor("#e2e8f0")),
        ('TOPPADDING', (0,0), (-1,-1), 4),
        ('BOTTOMPADDING', (0,0), (-1,-1), 4),
        ('LEFTPADDING', (0,0), (-1,-1), 7),
        ('RIGHTPADDING', (0,0), (-1,-1), 7),
    ]))
    story.append(t_meta)
    story.append(Spacer(1, 4))

    # Executive Summary Paragraph
    summary_text = (
        "This matrix defines the official distribution of project files, database scripts, and services to be uploaded to GitHub for <b>Group AC</b>, directly mapping to the roles defined in Section 1 and Section 6 of the approved <i>NexusCore Project Proposal</i>."
    )
    story.append(Paragraph(summary_text, body_style))
    story.append(Spacer(1, 5))

    # Master Table
    story.append(Paragraph("Master Allocation Table (10 Members)", h2_style))
    
    headers = [
        Paragraph("#", th_style),
        Paragraph("Member & Student ID", th_style),
        Paragraph("Proposal Role", th_style),
        Paragraph("Core Feature Modules", th_style),
        Paragraph("Allocated Files to Commit / Upload", th_style)
    ]

    members_data = [
        (
            "1",
            "W.G.B.D. Gamage<br/><b>35273</b>",
            "Backend, FastAPI, GitHub Integration",
            "FastAPI async application setup, decoupled GitHub webhook ingestion, and core entity routing.",
            "backend/app/main.py<br/>backend/app/routers/github_sync.py<br/>backend/app/routers/projects.py<br/>backend/app/routers/auth.py<br/>services/github_sync_service.py<br/>requirements.txt"
        ),
        (
            "2",
            "G.J.B.I. Perera<br/><b>36626</b>",
            "Schema, Migrations, Data",
            "27-entity relational schema (3NF/BCNF), constraints, foreign key cascades, and synthetic data generator.",
            "database/01_schema_27_entities.sql<br/>database/05_seed_synthetic_data.sql<br/>database/generate_data.py<br/>database/updated_database.sql"
        ),
        (
            "3",
            "R.G.M.N. Jayawardhana<br/><b>36909</b>",
            "Stored Procedures, Transactions, Smart Assignment",
            "SQL business logic (suggest_assignee, weekly rollups), ACID concurrency, and row-level locking (SELECT FOR UPDATE).",
            "database/02_stored_procedures.sql<br/>backend/app/routers/smart_assign.py"
        ),
        (
            "4",
            "N.H.M. Sivmini<br/><b>37097</b>",
            "Triggers, Audit Chain, Activity Alerts",
            "BEFORE/AFTER triggers, cryptographic SHA-256 hash-chain ledger, and manager activity alert triggers.",
            "database/03_triggers_and_audit.sql<br/>backend/app/routers/security_audit.py"
        ),
        (
            "5",
            "K.P.C.J. Bimsari<br/><b>37054</b>",
            "Database Security (RBAC, RLS, MFA, Sessions)",
            "Argon2 hashing, revocable JWT user sessions, Row-Level Security (RLS) policies, and user credentials.",
            "backend/app/security.py<br/>backend/app/models.py<br/>backend/app/schemas.py<br/>database/seed_users.py"
        ),
        (
            "6",
            "H.K. Dinura<br/><b>37210</b>",
            "Indexing, Search, Performance",
            "B-tree, Partial, GIN & BRIN indexing, pg_trgm fuzzy similarity search, and query optimization benchmarks.",
            "database/04_indexes_and_perf.sql<br/>backend/app/routers/database_admin.py"
        ),
        (
            "7",
            "H.I. Nirmal<br/><b>35172</b>",
            "Analytics, Metrics, SQL Forecasting",
            "Materialized views (mv_sprint_burndown), executive KPI rollups, cycle time forecasting, and connection pooling.",
            "backend/app/routers/overview.py<br/>backend/app/database.py"
        ),
        (
            "8",
            "M.F.S. Zainab<br/><b>36484</b>",
            "Database Architect, Documentation, Backend",
            "EER relational architecture documentation, project proposal, app config, package definitions, and .gitignore.",
            "README.md<br/>NexusCore_Final Group Project Proposal-Group AC.pdf<br/>backend/app/config.py<br/>package.json<br/>.gitignore"
        ),
        (
            "9",
            "B.S.S.T. Cooray<br/><b>37226</b>",
            "Frontend, UI/UX, Sound FX, Desktop Agent, QA, Gemini AI Agent, Onboarding Guide",
            "Animated dark UI, 3-variant particle switcher, Koala Mascot AI widget, Gemini API service, telemetry agent, and tour.",
            "index.html, styles.css, app.js<br/>mascot.js, components/Mascot.jsx<br/>gemini_ai.py, gemini_service.py<br/>desktop_activity_agent.py, telemetry.py<br/>particles configs & media (tech, nasa, snow)<br/>mascot assets (koala-directions, reactions)"
        ),
        (
            "10",
            "H.C.S. Dilruk<br/><b>35408</b>",
            "DevOps, Cloud, Backup/Recovery",
            "Docker orchestration, WAL continuous archiving & PITR restore scripts, pgTAP test suite, and API unit testing.",
            "devops/Dockerfile.backend<br/>devops/docker-compose.yml<br/>devops/scripts/backup_wal.sh<br/>devops/scripts/restore_pitr.sh<br/>database/06_pgtap_tests.sql<br/>backend/tests/test_api.py<br/>verify_login_and_tour.py"
        )
    ]

    table_rows = [headers]
    for row in members_data:
        table_rows.append([
            Paragraph(row[0], td_bold),
            Paragraph(row[1], td_style),
            Paragraph(row[2], td_bold),
            Paragraph(row[3], td_style),
            Paragraph(row[4], code_style)
        ])

    col_widths = [18, 106, 112, 142, 153]
    t_master = Table(table_rows, colWidths=col_widths, repeatRows=1)
    
    t_style = [
        ('BACKGROUND', (0,0), (-1,0), c_bg_head),
        ('ALIGN', (0,0), (0,-1), 'CENTER'),
        ('VALIGN', (0,0), (-1,-1), 'TOP'),
        ('GRID', (0,0), (-1,-1), 0.5, c_border),
        ('TOPPADDING', (0,0), (-1,-1), 2.2),
        ('BOTTOMPADDING', (0,0), (-1,-1), 2.2),
        ('LEFTPADDING', (0,0), (-1,-1), 4),
        ('RIGHTPADDING', (0,0), (-1,-1), 4),
    ]

    for i in range(1, len(table_rows)):
        if i % 2 == 0:
            t_style.append(('BACKGROUND', (0, i), (-1, i), c_bg_light))

    t_master.setStyle(TableStyle(t_style))
    story.append(t_master)

    # Page Break for Detailed Breakdowns (Members 1 to 5)
    story.append(PageBreak())
    story.append(Paragraph("Individual Member Deliverables & Git Instructions (Part I)", h2_style))
    story.append(Paragraph("Each member must commit their assigned files to their designated feature branch before opening a Pull Request into <code>main</code>:", body_style))
    story.append(Spacer(1, 6))

    members_part1 = [
        {
            "name": "1. W.G.B.D. Gamage (ID: 35273)",
            "role": "Backend, FastAPI, GitHub Integration",
            "branch": "feature/backend-github-sync-gamage",
            "bullets": [
                "Responsible for the FastAPI main application setup, middleware configuration, and REST route mounting.",
                "Implements the decoupled GitHub staging queue consumer and staging table promotion stored procedure invocations.",
                "Manages dependency specifications via requirements.txt."
            ],
            "files": [
                "backend/app/main.py",
                "backend/app/routers/github_sync.py",
                "backend/app/routers/projects.py",
                "backend/app/routers/auth.py",
                "services/github_sync_service.py",
                "requirements.txt"
            ]
        },
        {
            "name": "2. G.J.B.I. Perera (ID: 36626)",
            "role": "Schema, Migrations, Data",
            "branch": "feature/database-schema-data-perera",
            "bullets": [
                "Authors the 27-entity relational schema adhering to 3NF/BCNF normalization principles.",
                "Defines foreign key constraints with explicit ON DELETE rules, domain checks, and candidate keys.",
                "Implements synthetic data generator script creating 10,000+ benchmark records for stress testing."
            ],
            "files": [
                "database/01_schema_27_entities.sql",
                "database/05_seed_synthetic_data.sql",
                "database/generate_data.py",
                "database/updated_database.sql"
            ]
        },
        {
            "name": "3. R.G.M.N. Jayawardhana (ID: 36909)",
            "role": "Stored Procedures, Transactions, Smart Assignment",
            "branch": "feature/stored-procedures-smart-assign-jayawardhana",
            "bullets": [
                "Implements core database stored procedures: suggest_assignee(), generate_weekly_rollup(), and promote_staging_bug().",
                "Enforces ACID transaction boundaries and concurrency control with SELECT FOR UPDATE row-level locks.",
                "Builds the backend API router connecting client requests to database scoring functions."
            ],
            "files": [
                "database/02_stored_procedures.sql",
                "backend/app/routers/smart_assign.py"
            ]
        },
        {
            "name": "4. N.H.M. Sivmini (ID: 37097)",
            "role": "Triggers, Audit Chain, Activity Alerts",
            "branch": "feature/triggers-audit-chain-sivmini",
            "bullets": [
                "Authors BEFORE and AFTER triggers capturing old and new JSONB record deltas on critical tables.",
                "Implements the cryptographic SHA-256 hash-chain trigger (trg_audit_hash_chain) ensuring tamper detection.",
                "Builds the trigger logic detecting non-work applications during active work sessions (trg_check_app_activity)."
            ],
            "files": [
                "database/03_triggers_and_audit.sql",
                "backend/app/routers/security_audit.py"
            ]
        },
        {
            "name": "5. K.P.C.J. Bimsari (ID: 37054)",
            "role": "Database Security (RBAC, RLS, MFA, Sessions)",
            "branch": "feature/security-rbac-rls-bimsari",
            "bullets": [
                "Implements Argon2 password hashing algorithms and revocable JWT session token tracking in USER_SESSION.",
                "Defines Row-Level Security (RLS) policies restricting developers and client representatives from sensitive billing data.",
                "Maintains user credentials seed script and Pydantic authentication validation schemas."
            ],
            "files": [
                "backend/app/security.py",
                "backend/app/models.py",
                "backend/app/schemas.py",
                "database/seed_users.py"
            ]
        }
    ]

    for m in members_part1:
        card_content = [
            Paragraph(f"<b>{m['name']}</b> — <i>{m['role']}</i>", h3_style),
            Paragraph(f"<b>Git Branch:</b> <code>{m['branch']}</code>", body_style),
            Spacer(1, 2),
            Paragraph("<b>Key Responsibilities:</b>", body_style)
        ]
        for b in m['bullets']:
            card_content.append(Paragraph(f"• {b}", body_style))
        card_content.append(Spacer(1, 2))
        card_content.append(Paragraph(f"<b>Files to Commit:</b> <code>{', '.join(m['files'])}</code>", code_style))
        card_content.append(Spacer(1, 4))
        card_content.append(HRFlowable(width="100%", thickness=0.5, color=c_border, spaceBefore=2, spaceAfter=5))
        story.append(KeepTogether(card_content))

    # Page Break for Detailed Breakdowns (Members 6 to 10)
    story.append(PageBreak())
    story.append(Paragraph("Individual Member Deliverables & Git Instructions (Part II)", h2_style))
    story.append(Spacer(1, 6))

    members_part2 = [
        {
            "name": "6. H.K. Dinura (ID: 37210)",
            "role": "Indexing, Search, Performance",
            "branch": "feature/indexes-search-perf-dinura",
            "bullets": [
                "Engineers advanced PostgreSQL indexing: B-trees on foreign keys, Partial indexes, GIN JSONB, and BRIN on logs.",
                "Integrates pg_trgm trigram fuzzy search extension on the CLIENT table to eliminate duplicate records.",
                "Conducts EXPLAIN (ANALYZE, BUFFERS) benchmarking demonstrating 50%+ query execution time reductions."
            ],
            "files": [
                "database/04_indexes_and_perf.sql",
                "backend/app/routers/database_admin.py"
            ]
        },
        {
            "name": "7. H.I. Nirmal (ID: 35172)",
            "role": "Analytics, Metrics, SQL Forecasting",
            "branch": "feature/analytics-metrics-nirmal",
            "bullets": [
                "Designs and schedules concurrent refreshes for Materialized Views: mv_sprint_burndown and mv_client_summary.",
                "Develops executive KPI aggregation endpoints for CEO overview dashboards (delivery velocity, active projects).",
                "Configures database connection pooling and query monitoring engines."
            ],
            "files": [
                "backend/app/routers/overview.py",
                "backend/app/database.py"
            ]
        },
        {
            "name": "8. M.F.S. Zainab (ID: 36484)",
            "role": "Database Architect, Documentation, Backend",
            "branch": "feature/docs-architecture-zainab",
            "bullets": [
                "Coordinates relational schema design, 27-entity relational mapping, and data dictionary compilation.",
                "Maintains comprehensive project documentation, Git README, API references, and project proposal PDF.",
                "Manages application configuration (config.py), environment specifications, and repository .gitignore."
            ],
            "files": [
                "README.md",
                "NexusCore_Final Group Project Proposal-Group AC.pdf",
                "backend/app/config.py",
                "package.json",
                ".gitignore"
            ]
        },
        {
            "name": "9. B.S.S.T. Cooray (ID: 37226)",
            "role": "Frontend, UI/UX, Sound FX, Desktop Agent, QA, Gemini AI Agent, Onboarding Guide",
            "branch": "feature/frontend-mascot-ai-cooray",
            "bullets": [
                "Develops responsive animated interface with glassmorphism, Mirage serif typography, and 3-variant particle switchers.",
                "Integrates Koala Mascot AI Assistant widget (page-mascot) with Gemini 1.5/3.8 API service and SQL context injection.",
                "Builds Desktop Activity Telemetry Agent (services/desktop_activity_agent.py) complying with PDPA Act No. 9 of 2022.",
                "Implements multi-role guided onboarding tour with Web Audio sound feedback."
            ],
            "files": [
                "index.html, styles.css, app.js",
                "mascot.js, components/Mascot.jsx",
                "services/gemini_service.py, backend/app/routers/gemini_ai.py",
                "services/desktop_activity_agent.py, backend/app/routers/telemetry.py",
                "particles.min.js, particlesjs-config*.json",
                "tech.jpg, nasa.png, christmas.jpg, public/mascots/"
            ]
        },
        {
            "name": "10. H.C.S. Dilruk (ID: 35408)",
            "role": "DevOps, Cloud, Backup/Recovery",
            "branch": "feature/devops-cloud-testing-dilruk",
            "bullets": [
                "Authors Dockerfile and docker-compose.yml orchestrating PostgreSQL, FastAPI backend, and services.",
                "Creates WAL continuous archiving and Point-in-Time Recovery (PITR) drill shell scripts (backup_wal.sh, restore_pitr.sh).",
                "Implements automated database testing with pgTAP (06_pgtap_tests.sql) and API test suite (backend/tests/test_api.py)."
            ],
            "files": [
                "devops/Dockerfile.backend",
                "devops/docker-compose.yml",
                "devops/scripts/backup_wal.sh",
                "devops/scripts/restore_pitr.sh",
                "database/06_pgtap_tests.sql",
                "backend/tests/test_api.py",
                "verify_login_and_tour.py"
            ]
        }
    ]

    for m in members_part2:
        card_content = [
            Paragraph(f"<b>{m['name']}</b> — <i>{m['role']}</i>", h3_style),
            Paragraph(f"<b>Git Branch:</b> <code>{m['branch']}</code>", body_style),
            Spacer(1, 2),
            Paragraph("<b>Key Responsibilities:</b>", body_style)
        ]
        for b in m['bullets']:
            card_content.append(Paragraph(f"• {b}", body_style))
        card_content.append(Spacer(1, 2))
        card_content.append(Paragraph(f"<b>Files to Commit:</b> <code>{', '.join(m['files'])}</code>", code_style))
        card_content.append(Spacer(1, 4))
        card_content.append(HRFlowable(width="100%", thickness=0.5, color=c_border, spaceBefore=2, spaceAfter=5))
        story.append(KeepTogether(card_content))

    # Page Break for Git Guidelines
    story.append(PageBreak())
    story.append(Paragraph("Git Collaboration, Workflow & Commit Standards", h2_style))
    
    rules = [
        "<b>1. Feature Branch Isolation:</b> Never commit directly to <code>main</code>. Each member works exclusively in their designated branch: <code>feature/&lt;role-descriptor&gt;-&lt;lastname&gt;</code>.",
        "<b>2. Strict <code>.gitignore</code> Enforcement:</b> Ensure that <code>.venv/</code>, <code>__pycache__/</code>, <code>node_modules/</code>, and local database files (<code>*.db</code>) are never committed.",
        "<b>3. Semantic Commit Messages:</b> Use Conventional Commit standards: <code>feat:</code> (new features), <code>fix:</code> (bug fixes), <code>docs:</code> (documentation), <code>test:</code> (unit/integration tests), and <code>ci/cd:</code> (DevOps/Docker).",
        "<b>4. Staged Integration Verification:</b> Prior to opening a Pull Request, run <code>pytest backend/tests/test_api.py</code> and <code>python verify_login_and_tour.py</code> to ensure zero regressions across shared services."
    ]
    for r in rules:
        story.append(Paragraph(r, body_style))
        story.append(Spacer(1, 4))

    story.append(Spacer(1, 8))
    story.append(Paragraph("GitHub Terminal Quick Reference by Member", h3_style))
    
    terminal_snippet = (
        "<b>Step 1: Clone Repository & Create Feature Branch:</b><br/>"
        "<code>git clone https://github.com/HelaNexus/NexusCore.git</code><br/>"
        "<code>cd NexusCore</code><br/>"
        "<code>git checkout -b feature/&lt;your-assigned-branch-name&gt;</code><br/><br/>"
        "<b>Step 2: Stage & Commit Your Assigned Files:</b><br/>"
        "<code>git add &lt;your-allocated-files&gt;</code><br/>"
        "<code>git commit -m \"feat(&lt;module&gt;): implement assigned features per proposal deliverables\"</code><br/><br/>"
        "<b>Step 3: Push to GitHub & Open Pull Request:</b><br/>"
        "<code>git push -u origin feature/&lt;your-assigned-branch-name&gt;</code>"
    )
    
    t_terminal = Table([[Paragraph(terminal_snippet, code_style)]], colWidths=[531])
    t_terminal.setStyle(TableStyle([
        ('BACKGROUND', (0,0), (-1,-1), colors.HexColor("#0f172a")),
        ('BOX', (0,0), (-1,-1), 1, colors.HexColor("#334155")),
        ('TOPPADDING', (0,0), (-1,-1), 8),
        ('BOTTOMPADDING', (0,0), (-1,-1), 8),
        ('LEFTPADDING', (0,0), (-1,-1), 10),
        ('RIGHTPADDING', (0,0), (-1,-1), 10),
    ]))
    story.append(t_terminal)

    # Build Document
    doc.build(story, canvasmaker=NumberedCanvas)
    print(f"Generated PDF: {filename}")

if __name__ == "__main__":
    build_pdf()
