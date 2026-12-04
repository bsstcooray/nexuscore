"""
Database administration & evidence (everything here reads the REAL catalog / runs REAL operations):
schema inspector, object counts, stored-procedure runner, EXPLAIN ANALYZE benchmark, read-only SQL console, backup status + restore drill.
"""
import hashlib
import re
import shutil
import subprocess
import time
from datetime import datetime
from pathlib import Path

import psycopg2
from fastapi import APIRouter, Depends, HTTPException
from sqlalchemy import text

from backend.app.core.config import ROOT, settings
from backend.app.core.database import engine, row, rows, scalar
from backend.app.core.deps import MANAGERS, Ctx, user_db
from backend.app.schemas import SqlConsoleRequest
from backend.app.services import gemini

router = APIRouter(prefix="/api/db", tags=["Database Architecture & Administration"])

GROUPS = {
    "Core business": ["client", "client_interaction", "project", "employee", "app_user", "project_assignment", "task", "bug", "time_log", "github_reference", "audit_log"],
    "GitHub integration": ["sync_run", "github_staging"],
    "Work monitoring": ["work_session", "activity_event", "app_rule", "alert"],
    "Intelligence & analytics": ["skill", "employee_skill", "task_skill", "task_dependency", "task_status_history", "project_metric_snapshot", "assignment_suggestion"],
    "Security & sessions": ["user_session", "login_attempt"],
    "AI": ["ai_interaction_log"],
}
GROUP_OF = {t: g for g, ts in GROUPS.items() for t in ts}


@router.get("/schema/entities")
def entities(ctx: Ctx = Depends(user_db("ceo_admin"))):
    out = []
    for t in sorted(GROUP_OF):
        out.append({"name": t.upper(), "group": GROUP_OF[t],
                    "rows": scalar(ctx.db, f"SELECT COUNT(*) FROM {t}"),                      # t comes from the fixed GROUP_OF whitelist
                    "columns": scalar(ctx.db, "SELECT COUNT(*) FROM information_schema.columns WHERE table_schema='public' AND table_name=:t", t=t),
                    "indexes": scalar(ctx.db, "SELECT COUNT(*) FROM pg_indexes WHERE schemaname='public' AND tablename=:t", t=t),
                    "partitioned": t == "activity_event", "rls": bool(scalar(ctx.db, "SELECT relrowsecurity FROM pg_class WHERE oid = to_regclass(:t)", t="public." + t))})
    return {"total_entities": len(out), "groups": GROUPS, "entities": out}


@router.get("/schema/entity/{entity_name}")
def entity_detail(entity_name: str, ctx: Ctx = Depends(user_db("ceo_admin"))):
    t = entity_name.lower()
    if t not in GROUP_OF:
        raise HTTPException(404, "Entity not found.")
    cols = rows(ctx.db, """SELECT column_name AS name, CASE WHEN data_type = 'USER-DEFINED' THEN udt_name ELSE data_type END AS type,
                                  is_nullable = 'YES' AS nullable, column_default AS "default"
                             FROM information_schema.columns WHERE table_schema='public' AND table_name = :t ORDER BY ordinal_position""", t=t)
    cons = rows(ctx.db, """SELECT conname AS name, CASE contype WHEN 'p' THEN 'PRIMARY KEY' WHEN 'f' THEN 'FOREIGN KEY' WHEN 'u' THEN 'UNIQUE' WHEN 'c' THEN 'CHECK' ELSE contype::text END AS type,
                                  pg_get_constraintdef(oid) AS definition FROM pg_constraint WHERE conrelid = to_regclass(:t) ORDER BY contype, conname""", t="public." + t)
    idx = rows(ctx.db, "SELECT indexname AS name, indexdef AS definition FROM pg_indexes WHERE schemaname='public' AND tablename = :t ORDER BY indexname", t=t)
    trg = rows(ctx.db, "SELECT tgname AS name, pg_get_triggerdef(oid) AS definition FROM pg_trigger WHERE tgrelid = to_regclass(:t) AND NOT tgisinternal ORDER BY tgname", t="public." + t)
    pol = rows(ctx.db, "SELECT policyname AS name, cmd, roles::text AS roles FROM pg_policies WHERE schemaname='public' AND tablename = :t ORDER BY policyname", t=t)
    return {"name": t.upper(), "group": GROUP_OF[t], "columns": cols, "constraints": cons, "indexes": idx, "triggers": trg, "policies": pol}


@router.get("/objects")
def objects(ctx: Ctx = Depends(user_db("ceo_admin"))):
    """Live counts of every advanced database object - this is the evidence for proposal objectives 1, 2, 3, 5 and 6."""
    q = lambda sql: scalar(ctx.db, sql)
    return {
        "tables": q("SELECT COUNT(*) FROM pg_class c JOIN pg_namespace n ON n.oid=c.relnamespace WHERE n.nspname='public' AND c.relkind IN ('r','p') AND NOT c.relispartition"),
        "partitions": q("SELECT COUNT(*) FROM pg_inherits i JOIN pg_class p ON p.oid=i.inhparent WHERE p.relname='activity_event'"),
        "triggers": q("SELECT COUNT(*) FROM pg_trigger t JOIN pg_class c ON c.oid=t.tgrelid WHERE NOT t.tgisinternal AND c.relnamespace='public'::regnamespace AND NOT c.relispartition"),
        "stored_procedures": q("SELECT COUNT(*) FROM pg_proc p WHERE pronamespace='public'::regnamespace AND prokind='p' AND NOT EXISTS (SELECT 1 FROM pg_depend d WHERE d.objid = p.oid AND d.deptype = 'e')"),
        "functions": q("SELECT COUNT(*) FROM pg_proc p WHERE pronamespace='public'::regnamespace AND prokind='f' AND prorettype <> 'trigger'::regtype AND NOT EXISTS (SELECT 1 FROM pg_depend d WHERE d.objid = p.oid AND d.deptype = 'e')"),
        "trigger_functions": q("SELECT COUNT(*) FROM pg_proc p WHERE pronamespace='public'::regnamespace AND prorettype = 'trigger'::regtype AND NOT EXISTS (SELECT 1 FROM pg_depend d WHERE d.objid = p.oid AND d.deptype = 'e')"),
        "indexes": q("SELECT COUNT(*) FROM pg_indexes WHERE schemaname='public'"),
        "materialized_views": q("SELECT COUNT(*) FROM pg_matviews WHERE schemaname='public'"),
        "views": q("SELECT COUNT(*) FROM pg_views WHERE schemaname='public'"),
        "rls_policies": q("SELECT COUNT(*) FROM pg_policies WHERE schemaname='public'"),
        "tables_with_rls": q("SELECT COUNT(*) FROM pg_class WHERE relnamespace='public'::regnamespace AND relkind='r' AND relrowsecurity"),
        "audit_records": q("SELECT COUNT(*) FROM audit_log"),
        "roles": [r["rolname"] for r in rows(ctx.db, "SELECT rolname FROM pg_roles WHERE rolname LIKE 'nexus\\_%' ORDER BY 1")],
        "trigger_list": [r["tgname"] for r in rows(ctx.db, "SELECT DISTINCT tgname FROM pg_trigger WHERE NOT tgisinternal AND tgrelid::regclass::text NOT LIKE 'activity_event_%' ORDER BY 1")],
        "procedure_list": [r["proname"] for r in rows(ctx.db, "SELECT proname FROM pg_proc p WHERE pronamespace='public'::regnamespace AND prokind IN ('p','f') AND prorettype <> 'trigger'::regtype AND proname ~ '^(sp_|fn_)' AND NOT EXISTS (SELECT 1 FROM pg_depend d WHERE d.objid = p.oid AND d.deptype = 'e') ORDER BY 1")],
    }


# ---- stored procedure runner ------------------------------------------------------------------------------
PROCS = {  # name -> (SQL, allowed roles)
    "sp_refresh_all_materialized_views": ("CALL sp_refresh_all_materialized_views()", MANAGERS),
    "sp_refresh_all_project_metrics": ("CALL sp_refresh_all_project_metrics()", MANAGERS),
    "sp_ensure_activity_partitions": ("CALL sp_ensure_activity_partitions(1, 3)", ("ceo_admin",)),
    "sp_purge_activity_partitions": ("CALL sp_purge_activity_partitions(6, NULL::int)", ("ceo_admin",)),
}


@router.post("/procedures/run/{proc_name}")
def run_procedure(proc_name: str, ctx: Ctx = Depends(user_db(*MANAGERS))):
    """Executes the REAL stored procedure and reports the measured duration."""
    if proc_name not in PROCS:
        raise HTTPException(404, f"Unknown procedure. Runnable here: {', '.join(PROCS)}")
    sql, allowed = PROCS[proc_name]
    if ctx.user["role"] not in allowed:
        raise HTTPException(403, "Your role may not run this procedure.")
    t0 = time.perf_counter()
    res = ctx.db.execute(text(sql))
    result = res.mappings().first() if res.returns_rows else None
    ctx.commit()
    return {"procedure": proc_name, "status": "executed", "duration_ms": round((time.perf_counter() - t0) * 1000, 1),
            "result": dict(result) if result else None, "executed_at": datetime.now().isoformat()}


# ---- indexing evidence ------------------------------------------------------------------------------------
BENCH = {
    "client_fuzzy_search": ("Trigram GIN index on client.company_name", "SELECT client_id, company_name FROM client WHERE company_name ILIKE '%tele%'"),
    "task_title_search": ("Trigram GIN index on task.title", "SELECT task_id FROM task WHERE title ILIKE '%reconcil%'"),
    "open_tasks_by_assignee": ("Partial B-tree index on open tasks", "SELECT task_id, title FROM task WHERE assigned_to = 2 AND status IN ('todo','in_progress','review') ORDER BY deadline"),
    "open_bugs_by_project": ("Partial B-tree index on unresolved bugs", "SELECT bug_id FROM bug WHERE project_id = 1 AND status NOT IN ('resolved','closed') ORDER BY severity"),
    "github_payload_search": ("GIN (jsonb_path_ops) on raw_payload", "SELECT staging_id FROM github_staging WHERE raw_payload @> '{\"state\": \"open\"}'"),
    "audit_time_range": ("BRIN index on audit_log.changed_at", "SELECT COUNT(*) FROM audit_log WHERE changed_at >= now() - interval '1 hour'"),
    "timelog_by_employee": ("B-tree (employee_id, logged_date)", "SELECT SUM(hours_spent) FROM time_log WHERE employee_id = 2 AND logged_date >= CURRENT_DATE - 30"),
}


def _explain(db, sql: str, indexes: bool) -> dict:
    if not indexes:
        db.execute(text("SET LOCAL enable_indexscan = off"))
        db.execute(text("SET LOCAL enable_bitmapscan = off"))
        db.execute(text("SET LOCAL enable_indexonlyscan = off"))
    lines = [r[0] for r in db.execute(text("EXPLAIN (ANALYZE, BUFFERS) " + sql))]
    ms = next((float(m.group(1)) for l in lines if (m := re.search(r"Execution Time: ([\d.]+) ms", l))), None)
    db.rollback()
    return {"execution_ms": ms, "plan": lines}


@router.get("/explain/{key}")
def explain(key: str, ctx: Ctx = Depends(user_db("ceo_admin"))):
    """Runs EXPLAIN (ANALYZE, BUFFERS) twice - indexes allowed vs forced sequential scan - so the speed-up is measured, not claimed."""
    if key not in BENCH:
        raise HTTPException(404, f"Unknown benchmark. Available: {', '.join(BENCH)}")
    label, sql = BENCH[key]
    with_idx = _explain(ctx.db, sql, True)
    without = _explain(ctx.db, sql, False)
    speed = round(100 * (1 - with_idx["execution_ms"] / without["execution_ms"]), 1) if with_idx["execution_ms"] and without["execution_ms"] else None
    return {"benchmark": key, "index": label, "query": sql, "with_indexes": with_idx, "forced_seq_scan": without, "improvement_percent": speed,
            "rows_in_main_tables": {t: scalar(ctx.db, f"SELECT COUNT(*) FROM {t}") for t in ("client", "task", "bug", "time_log", "audit_log")}}


@router.get("/explain")
def explain_list(ctx: Ctx = Depends(user_db("ceo_admin"))):
    return [{"key": k, "index": v[0], "query": v[1]} for k, v in BENCH.items()]


# ---- read-only SQL console ------------------------------------------------------------------------------------
@router.post("/sql/execute")
def sql_console(p: SqlConsoleRequest, ctx: Ctx = Depends(user_db("ceo_admin"))):
    """Ad-hoc queries over the approved ai_v_* views ONLY. Runs as role nexus_ai_ro in a read-only transaction with a timeout."""
    t0 = time.perf_counter()
    try:
        cols, data = gemini.run_readonly(p.query, limit=200)
    except gemini.Rejected as e:
        raise HTTPException(400, f"Rejected: {e}")
    except Exception as e:
        code = getattr(getattr(e, "orig", None), "pgcode", None)
        raise HTTPException(400, "Query failed." if code != "42501" else "Access denied: this console may only read the ai_v_* views.")
    return {"columns": cols, "rows": [{k: (v.isoformat() if hasattr(v, "isoformat") else v) for k, v in r.items()} for r in data],
            "row_count": len(data), "duration_ms": round((time.perf_counter() - t0) * 1000, 1), "allowed_views": gemini.load_schema().splitlines()}


# ---- backups ---------------------------------------------------------------------------------------------------
def _backup_dir() -> Path:
    d = Path(settings.BACKUP_DIR)
    d.mkdir(parents=True, exist_ok=True)
    return d


def _dumps() -> list[dict]:
    out = []
    for f in sorted(_backup_dir().glob("*.dump"), key=lambda x: x.stat().st_mtime, reverse=True):
        s = f.stat()
        out.append({"file": f.name, "size_mb": round(s.st_size / 1048576, 2), "created_at": datetime.fromtimestamp(s.st_mtime).isoformat()})
    return out


def _admin_url() -> str:
    import os
    url = os.getenv("BACKUP_DATABASE_URL") or os.getenv("ADMIN_DATABASE_URL")
    if not url:
        raise HTTPException(501, "No backup role configured. Set BACKUP_DATABASE_URL (a dedicated backup role - never the application role).")
    return url


def _tool(name: str) -> str:
    path = shutil.which(name)
    if not path:
        raise HTTPException(501, f"'{name}' is not installed on the API host. Install the PostgreSQL client tools.")
    return path


@router.get("/backups")
def backups(ctx: Ctx = Depends(user_db("ceo_admin"))):
    arch = row(ctx.db, "SELECT archived_count, failed_count, last_archived_wal, last_archived_time, last_failed_wal, last_failed_time FROM pg_stat_archiver")
    cfg = row(ctx.db, "SELECT current_setting('archive_mode') AS archive_mode, current_setting('wal_level') AS wal_level, current_setting('archive_command') AS archive_command")
    try:
        lsn = scalar(ctx.db, "SELECT pg_current_wal_lsn()::text")
    except Exception:
        ctx.db.rollback()
        lsn = None
    return {"wal_archiving": {**cfg, "current_lsn": lsn, **{k: (v.isoformat() if hasattr(v, 'isoformat') else v) for k, v in arch.items()}},
            "pitr_ready": cfg["archive_mode"] in ("on", "always") and cfg["wal_level"] in ("replica", "logical"),
            "logical_backups": _dumps(), "backup_dir": str(_backup_dir())}


@router.post("/backups/trigger")
def trigger_backup(ctx: Ctx = Depends(user_db("ceo_admin"))):
    """Takes a REAL logical backup (pg_dump custom format) and verifies it can be listed by pg_restore."""
    url, pg_dump, pg_restore = _admin_url(), _tool("pg_dump"), _tool("pg_restore")
    target = _backup_dir() / f"nexuscore_{datetime.now().strftime('%Y%m%d_%H%M%S')}.dump"
    t0 = time.perf_counter()
    r = subprocess.run([pg_dump, "--format=custom", "--no-owner", f"--file={target}", url], capture_output=True, text=True, timeout=300)
    if r.returncode != 0:
        raise HTTPException(500, f"pg_dump failed: {r.stderr.strip()[:300]}")
    check = subprocess.run([pg_restore, "--list", str(target)], capture_output=True, text=True, timeout=60)
    sha = hashlib.sha256(target.read_bytes()).hexdigest()
    return {"status": "completed", "file": target.name, "size_mb": round(target.stat().st_size / 1048576, 2), "duration_s": round(time.perf_counter() - t0, 2),
            "sha256": sha, "archive_entries": max(0, len(check.stdout.splitlines()) - 10), "integrity": "pg_restore --list OK" if check.returncode == 0 else "FAILED"}


@router.post("/backups/restore-simulation")
def restore_drill(ctx: Ctx = Depends(user_db("ceo_admin"))):
    """Restore drill: load the latest dump into a scratch database, compare row counts, verify the audit hash chain, drop the scratch DB."""
    url, pg_restore = _admin_url(), _tool("pg_restore")
    dumps = sorted(_backup_dir().glob("*.dump"), key=lambda x: x.stat().st_mtime, reverse=True)
    if not dumps:
        raise HTTPException(409, "No backup exists yet. Run 'Trigger backup' first.")
    latest = dumps[0]
    dsn = psycopg2.extensions.parse_dsn(url)
    scratch = "nexuscore_restore_drill"
    admin = psycopg2.connect(**{**dsn, "dbname": "postgres"})
    admin.autocommit = True
    t0 = time.perf_counter()
    try:
        with admin.cursor() as c:
            c.execute(f'DROP DATABASE IF EXISTS "{scratch}"')
            c.execute(f'CREATE DATABASE "{scratch}"')
        r = subprocess.run([pg_restore, "--no-owner", f"--dbname={psycopg2.extensions.make_dsn(**{**dsn, 'dbname': scratch})}", str(latest)],
                           capture_output=True, text=True, timeout=300)
        restored = psycopg2.connect(**{**dsn, "dbname": scratch})
        with restored, restored.cursor() as c:
            counts = {}
            for t in ("client", "project", "task", "bug", "time_log", "audit_log"):
                c.execute(f"SELECT COUNT(*) FROM {t}")
                counts[t] = c.fetchone()[0]
            c.execute("SELECT is_chain_healthy, total_records FROM fn_verify_audit_chain()")
            healthy, total = c.fetchone()
        restored.close()
        live = {t: scalar(ctx.db, f"SELECT COUNT(*) FROM {t}") for t in counts}
    finally:
        with admin.cursor() as c:
            c.execute(f'DROP DATABASE IF EXISTS "{scratch}"')
        admin.close()
    return {"status": "completed", "backup_file": latest.name, "duration_s": round(time.perf_counter() - t0, 2),
            "restored_row_counts": counts, "live_row_counts": live, "audit_chain_healthy_after_restore": healthy, "audit_records_restored": total,
            "note": "Rows created after the backup are expected to differ. For point-in-time recovery to an exact timestamp use ops/restore_pitr.sh (WAL archive).",
            "pg_restore_warnings": len([l for l in r.stderr.splitlines() if l.strip()])}
