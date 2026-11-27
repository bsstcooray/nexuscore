"""
NexusCore Reports & Analytics Export Router
Weekly executive summaries, Materialized View query wrappers, and CSV/JSON data export.
Implements FR-56, FR-58, FR-59, FR-60.
"""

from datetime import datetime, timezone
import io
import csv
from typing import Optional
from fastapi import APIRouter, Depends, Query, Response, HTTPException
from sqlalchemy.orm import Session
from sqlalchemy import text, func, case
from backend.app.database import get_db, engine
from backend.app.models import Project, Task, Bug, Employee, Client, ProjectMetricSnapshot
from backend.app.security import get_current_user, require_role

router = APIRouter(prefix="/api/reports", tags=["Dashboards & Reports"])

@router.get("/weekly-progress")
def get_weekly_project_progress_report(
    project_id: Optional[int] = None,
    db: Session = Depends(get_db)
):
    """
    FR-58: Generate weekly project progress reports.
    Aggregates completed tasks, cycle times, open bugs, and calculated risk scores.
    """
    pq = db.query(Project)
    if project_id:
        pq = pq.filter(Project.project_id == project_id)
    projects = pq.all()

    report_items = []
    for p in projects:
        tasks = db.query(Task).filter(Task.project_id == p.project_id).all()
        total_tasks = len(tasks)
        completed_tasks = sum(1 for t in tasks if t.status == "completed")
        in_progress_tasks = sum(1 for t in tasks if t.status in ("in_progress", "review"))
        todo_tasks = sum(1 for t in tasks if t.status in ("todo", "backlog"))

        open_bugs = db.query(Bug).filter(Bug.project_id == p.project_id, Bug.status != "closed").count()
        critical_bugs = db.query(Bug).filter(Bug.project_id == p.project_id, Bug.severity == "critical", Bug.status != "closed").count()

        completion_pct = round((completed_tasks / total_tasks * 100.0) if total_tasks > 0 else 0.0, 1)

        report_items.append({
            "project_id": p.project_id,
            "project_code": p.code,
            "project_name": p.name,
            "client_name": p.client.company_name if p.client else "Internal",
            "health_score": p.health_score,
            "risk_level": p.risk_level,
            "total_tasks": total_tasks,
            "completed_tasks": completed_tasks,
            "in_progress_tasks": in_progress_tasks,
            "todo_tasks": todo_tasks,
            "completion_percentage": completion_pct,
            "open_bugs_count": open_bugs,
            "critical_defects": critical_bugs,
            "budget_spent": float(p.budget_spent),
            "budget_allocated": float(p.budget_allocated),
            "budget_utilization_pct": round((float(p.budget_spent) / float(p.budget_allocated) * 100.0) if float(p.budget_allocated) > 0 else 0.0, 1)
        })

    return {
        "report_generated_at": datetime.now(timezone.utc).isoformat(),
        "total_monitored_projects": len(report_items),
        "weekly_summaries": report_items
    }

@router.get("/materialized-views/sprint-burndown")
def query_mv_sprint_burndown(db: Session = Depends(get_db)):
    """
    FR-59: Query sprint burndown analytics generated via PostgreSQL Materialized View `mv_sprint_burndown`.
    Falls back gracefully to dynamic query on SQLite.
    """
    is_postgres = "postgres" in engine.dialect.name
    if is_postgres:
        try:
            result = db.execute(text("SELECT * FROM mv_sprint_burndown")).fetchall()
            return [dict(r._mapping) for r in result]
        except Exception:
            pass

    # Dynamic fallback aggregation simulating mv_sprint_burndown
    rows = db.query(
        Task.project_id,
        Task.sprint_number,
        func.count(Task.task_id).label("total_tasks"),
        func.sum(case((Task.status == "completed", 1), else_=0)).label("completed_tasks")
    ).group_by(Task.project_id, Task.sprint_number).all()

    return [
        {
            "project_id": r[0],
            "sprint_number": r[1] or 1,
            "total_tasks": r[2],
            "completed_tasks": r[3],
            "completion_pct": round((r[3] / r[2] * 100.0) if r[2] > 0 else 0.0, 2)
        }
        for r in rows
    ]

@router.get("/materialized-views/client-summary")
def query_mv_client_project_summary(db: Session = Depends(get_db)):
    """
    FR-59: Query client delivery snapshots generated via Materialized View `mv_client_project_summary`.
    """
    is_postgres = "postgres" in engine.dialect.name
    if is_postgres:
        try:
            result = db.execute(text("SELECT * FROM mv_client_project_summary")).fetchall()
            return [dict(r._mapping) for r in result]
        except Exception:
            pass

    # Dynamic fallback aggregation simulating mv_client_project_summary
    clients = db.query(Client).all()
    results = []
    for c in clients:
        projs = db.query(Project).filter(Project.client_id == c.client_id).all()
        avg_health = sum(p.health_score for p in projs) / len(projs) if projs else 100.0
        tot_budget = sum(float(p.budget_allocated) for p in projs)
        results.append({
            "client_id": c.client_id,
            "company_name": c.company_name,
            "total_projects": len(projs),
            "avg_health": round(avg_health, 1),
            "total_contract_value": tot_budget
        })
    return results

@router.get("/export")
def export_reports(
    report_type: str = Query("weekly-progress", description="Report type: weekly-progress, client-summary, sprint-burndown"),
    format: str = Query("json", description="Export format: json, csv"),
    current_user: Optional[dict] = Depends(require_role(["ceo_admin", "project_manager"])),
    db: Session = Depends(get_db)
):
    """
    FR-60: Allow authorized users to export reports in CSV or JSON format.
    """
    if report_type == "weekly-progress":
        data = get_weekly_project_progress_report(db=db)["weekly_summaries"]
    elif report_type == "client-summary":
        data = query_mv_client_project_summary(db=db)
    elif report_type == "sprint-burndown":
        data = query_mv_sprint_burndown(db=db)
    else:
        raise HTTPException(status_code=400, detail="Invalid report type.")

    if format.lower() == "json":
        return {"report_type": report_type, "export_format": "json", "data": data}

    elif format.lower() == "csv":
        if not data:
            return Response(content="No data available", media_type="text/csv")
        output = io.StringIO()
        fieldnames = list(data[0].keys())
        writer = csv.DictWriter(output, fieldnames=fieldnames)
        writer.writeheader()
        for row in data:
            writer.writerow(row)
        csv_data = output.getvalue()
        output.close()

        filename = f"nexuscore_{report_type}_{datetime.now().strftime('%Y%m%d')}.csv"
        return Response(
            content=csv_data,
            media_type="text/csv",
            headers={"Content-Disposition": f"attachment; filename={filename}"}
        )

    else:
        raise HTTPException(status_code=400, detail="Unsupported format. Choose 'json' or 'csv'.")
