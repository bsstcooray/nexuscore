"""Dashboards & exports. The heavy lifting is pre-computed by materialized views (05_views.sql)."""
import csv
import io
from datetime import datetime, timezone
from typing import Optional

from fastapi import APIRouter, Depends, HTTPException, Query, Response

from backend.app.core.database import rows
from backend.app.core.deps import MANAGERS, STAFF, Ctx, user_db

router = APIRouter(prefix="/api/reports", tags=["Dashboards & Reports"])

_MV = {  # name -> (sql, roles allowed). Roles mirror the GRANTs in 07_security.sql.
    "sprint-burndown": ("SELECT * FROM mv_sprint_burndown ORDER BY project_id, sprint_number", STAFF),
    "client-summary": ("SELECT * FROM mv_client_project_summary ORDER BY client_id", ("ceo_admin",)),
    "delivery-metrics": ("SELECT * FROM mv_delivery_metrics ORDER BY project_id", MANAGERS),
    "employee-workload": ("SELECT * FROM mv_employee_workload ORDER BY utilization_percentage DESC", MANAGERS),
    "project-risk": ("SELECT * FROM mv_project_risk ORDER BY risk_score DESC", MANAGERS),
}


def _mv(name: str, ctx: Ctx) -> dict:
    sql, allowed = _MV[name]
    if ctx.user["role"] not in allowed:
        raise HTTPException(403, "Your role is not allowed to read this view.")
    data = rows(ctx.db, sql)
    refreshed = data[0]["last_refreshed_at"] if data else None
    for d in data:
        d.pop("last_refreshed_at", None)
    return {"view": name, "records": data, "view_refreshed_at": refreshed.isoformat() if refreshed else None}


@router.get("/materialized-views/{name}")
def materialized_view(name: str, ctx: Ctx = Depends(user_db(*STAFF))):
    if name not in _MV:
        raise HTTPException(404, f"Unknown view. Available: {', '.join(_MV)}")
    return _mv(name, ctx)


@router.get("/weekly-progress")
def weekly_progress(project_id: Optional[int] = None, ctx: Ctx = Depends(user_db(*MANAGERS))):
    data = rows(ctx.db, """SELECT p.project_id, p.code AS project_code, p.name AS project_name, c.company_name AS client_name, p.health_score, p.risk_level,
                                  COUNT(t.task_id) AS total_tasks, COUNT(*) FILTER (WHERE t.status = 'completed') AS completed_tasks,
                                  COUNT(*) FILTER (WHERE t.status IN ('in_progress','review')) AS in_progress_tasks,
                                  COUNT(*) FILTER (WHERE t.status IN ('todo','backlog')) AS todo_tasks,
                                  round(100.0 * COUNT(*) FILTER (WHERE t.status = 'completed') / NULLIF(COUNT(t.task_id), 0), 1) AS completion_percentage,
                                  (SELECT COUNT(*) FROM bug b WHERE b.project_id = p.project_id AND b.status NOT IN ('resolved','closed')) AS open_bugs_count,
                                  (SELECT COUNT(*) FROM bug b WHERE b.project_id = p.project_id AND b.severity = 'critical' AND b.status NOT IN ('resolved','closed')) AS critical_defects,
                                  p.budget_spent, p.budget_allocated,
                                  round(100.0 * p.budget_spent / NULLIF(p.budget_allocated, 0), 1) AS budget_utilization_pct
                             FROM project p JOIN client c ON c.client_id = p.client_id LEFT JOIN task t ON t.project_id = p.project_id
                            WHERE (:p IS NULL OR p.project_id = :p) GROUP BY p.project_id, c.company_name ORDER BY p.project_id""", p=project_id)
    return {"report_generated_at": datetime.now(timezone.utc).isoformat(), "total_monitored_projects": len(data), "weekly_summaries": data}


@router.get("/export")
def export_report(report_type: str = Query("weekly-progress"), format: str = Query("json"), ctx: Ctx = Depends(user_db(*MANAGERS))):
    if report_type == "weekly-progress":
        data = weekly_progress(None, ctx)["weekly_summaries"]
    elif report_type in _MV:
        data = _mv(report_type, ctx)["records"]
    else:
        raise HTTPException(400, f"Invalid report type. Choose one of: weekly-progress, {', '.join(_MV)}")
    fmt = format.lower()
    if fmt == "json":
        return {"report_type": report_type, "export_format": "json", "data": data}
    if fmt != "csv":
        raise HTTPException(400, "Unsupported format. Choose 'json' or 'csv'.")
    if not data:
        return Response("No data available", media_type="text/csv")
    out = io.StringIO()
    w = csv.DictWriter(out, fieldnames=list(data[0].keys()))
    w.writeheader()
    for r in data:
        w.writerow({k: ("" if v is None else v) for k, v in r.items()})
    name = f"nexuscore_{report_type}_{datetime.now().strftime('%Y%m%d')}.csv"
    return Response(out.getvalue(), media_type="text/csv", headers={"Content-Disposition": f'attachment; filename="{name}"'})
