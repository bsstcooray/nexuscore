"""Executive overview: every number comes from the database (nothing hard-coded)."""
import time

from fastapi import APIRouter, Depends
from sqlalchemy import text

from backend.app.core.database import row, rows, scalar
from backend.app.core.deps import STAFF, Ctx, user_db

router = APIRouter(prefix="/api/overview", tags=["Executive Overview"])


@router.get("/metrics")
def metrics(ctx: Ctx = Depends(user_db(*STAFF))):
    db = ctx.db
    t0 = time.perf_counter()
    db.execute(text("SELECT 1"))
    ping_ms = round((time.perf_counter() - t0) * 1000, 2)

    projects = row(db, "SELECT COUNT(*) AS total, COUNT(*) FILTER (WHERE status = 'active') AS active FROM project")
    bugs = row(db, "SELECT COUNT(*) FILTER (WHERE status NOT IN ('resolved','closed')) AS open_bugs, "
                   "COUNT(*) FILTER (WHERE status NOT IN ('resolved','closed') AND severity = 'critical') AS critical FROM bug")
    tasks = row(db, "SELECT COUNT(*) AS total, COUNT(*) FILTER (WHERE status = 'completed') AS completed, "
                    "COUNT(*) FILTER (WHERE status <> 'completed' AND deadline < now()) AS overdue FROM task")
    hours = row(db, "SELECT COALESCE(SUM(hours_spent), 0) AS total, COALESCE(SUM(hours_spent) FILTER (WHERE is_billable), 0) AS billable FROM time_log")
    cycle = scalar(db, "SELECT COALESCE(round(AVG(avg_cycle_time_days) FILTER (WHERE avg_cycle_time_days > 0), 1), 0) FROM mv_delivery_metrics") \
        if ctx.user["role"] != "client" else 0
    dbi = row(db, """SELECT version() AS version,
                            current_setting('archive_mode') AS archive_mode,
                            current_setting('wal_level') AS wal_level,
                            pg_database_size(current_database()) AS size_bytes,
                            (SELECT round(100.0 * blks_hit / NULLIF(blks_hit + blks_read, 0), 2)
                               FROM pg_stat_database WHERE datname = current_database()) AS cache_hit_ratio""")
    return {
        "active_projects": projects["active"], "total_projects": projects["total"],
        "cycle_time_days": float(cycle or 0), "queued_bugs": bugs["open_bugs"], "critical_bugs": bugs["critical"],
        "tasks_total": tasks["total"], "tasks_completed": tasks["completed"], "tasks_overdue": tasks["overdue"],
        "billable_hours": float(hours["billable"]), "total_hours": float(hours["total"]),
        "database_health": {
            "status": "OPERATIONAL", "version": dbi["version"].split(",")[0], "ping_ms": ping_ms,
            "cache_hit_ratio": float(dbi["cache_hit_ratio"] or 0), "wal_archiving": dbi["archive_mode"] in ("on", "always"),
            "archive_mode": dbi["archive_mode"], "wal_level": dbi["wal_level"], "size_mb": round(dbi["size_bytes"] / 1048576, 1),
        },
    }


@router.get("/burndown")
def burndown(project_id: int | None = None, ctx: Ctx = Depends(user_db(*STAFF))):
    """Burndown curve from the daily PROJECT_METRIC_SNAPSHOT rows written by sp_refresh_project_metrics."""
    pts = rows(ctx.db, """SELECT snapshot_date, round(AVG(burndown_percentage), 1) AS completed_pct,
                                 round(AVG(risk_score), 1) AS risk, SUM(open_bugs_count) AS open_bugs
                            FROM project_metric_snapshot
                           WHERE (:p IS NULL OR project_id = :p) AND snapshot_date >= CURRENT_DATE - 30
                           GROUP BY snapshot_date ORDER BY snapshot_date""", p=project_id)
    latest = pts[-1]["completed_pct"] if pts else 0
    return {
        "completed_percentage": float(latest),
        "burndown_points": [{"milestone": str(p["snapshot_date"]), "progress": float(p["completed_pct"]),
                             "risk": float(p["risk"]), "open_bugs": p["open_bugs"]} for p in pts],
    }


@router.get("/recent-audits")
def recent_audits(limit: int = 10, ctx: Ctx = Depends(user_db("ceo_admin"))):
    data = rows(ctx.db, """SELECT audit_id, table_name, record_id, action, changed_by, changed_at,
                                  left(prev_hash, 12) || '…' AS prev_hash, left(current_hash, 12) || '…' AS current_hash
                             FROM audit_log ORDER BY audit_id DESC LIMIT :n""", n=min(max(limit, 1), 100))
    for d in data:
        d["changed_at"] = d["changed_at"].isoformat()
    return data
