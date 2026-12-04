"""Time logs. Hours roll up into task.actual_hours and project.budget_spent through trg_timelog_rollup."""
from datetime import date, datetime
from typing import Optional

from fastapi import APIRouter, Depends, HTTPException, Query

from backend.app.core.database import row, rows, scalar
from backend.app.core.deps import MANAGERS, STAFF, Ctx, user_db
from backend.app.schemas import TimeLogCreate

router = APIRouter(prefix="/api/time-logs", tags=["Time Tracking"])


@router.get("")
def list_time_logs(employee_id: Optional[int] = None, task_id: Optional[int] = None, project_id: Optional[int] = None,
                   is_billable: Optional[bool] = None, start_date: Optional[date] = None, end_date: Optional[date] = None,
                   page: int = Query(1, ge=1), page_size: int = Query(25, ge=1, le=100), ctx: Ctx = Depends(user_db(*STAFF))):
    """Developers only ever receive their own rows - Row-Level Security filters the rest."""
    where = """WHERE (:e IS NULL OR l.employee_id = :e) AND (:t IS NULL OR l.task_id = :t) AND (:p IS NULL OR t.project_id = :p)
                 AND (:b IS NULL OR l.is_billable = :b) AND (:s IS NULL OR l.logged_date >= :s) AND (:en IS NULL OR l.logged_date <= :en)"""
    prm = {"e": employee_id, "t": task_id, "p": project_id, "b": is_billable, "s": start_date, "en": end_date}
    frm = "FROM time_log l JOIN task t ON t.task_id = l.task_id JOIN project pr ON pr.project_id = t.project_id JOIN employee e ON e.employee_id = l.employee_id"
    total = scalar(ctx.db, f"SELECT COUNT(*) {frm} {where}", **prm)
    data = rows(ctx.db, f"""SELECT l.log_id, l.task_id, t.title AS task_title, pr.name AS project_name, l.employee_id, e.full_name AS employee_name,
                                   l.logged_date AS log_date, l.hours_spent, l.work_summary AS description, l.is_billable, l.created_at AS logged_at
                            {frm} {where} ORDER BY l.logged_date DESC, l.log_id DESC LIMIT :lim OFFSET :off""", **prm, lim=page_size, off=(page - 1) * page_size)
    return {"page": page, "page_size": page_size, "total_count": total, "time_logs": data}


@router.post("", status_code=201)
def record_time_log(p: TimeLogCreate, ctx: Ctx = Depends(user_db(*STAFF))):
    emp = p.employee_id
    if ctx.user["role"] == "developer_qa":
        emp = ctx.user["employee_id"]                       # developers can only log their own time (RLS enforces it again)
    elif emp is None:
        emp = ctx.user.get("employee_id")
    if emp is None:
        raise HTTPException(422, "employee_id is required.")
    lid = scalar(ctx.db, """INSERT INTO time_log (task_id, employee_id, logged_date, hours_spent, work_summary, is_billable)
                            VALUES (:t, :e, COALESCE(:d, CURRENT_DATE), :h, COALESCE(:s, 'Work on task #' || :t), :b) RETURNING log_id""",
                 t=p.task_id, e=emp, d=p.log_date or p.logged_date, h=p.hours_spent, s=p.description or p.work_summary, b=p.is_billable)
    ctx.commit()
    total = scalar(ctx.db, "SELECT actual_hours FROM task WHERE task_id = :t", t=p.task_id)
    return {"status": "created", "log_id": lid, "hours_logged": p.hours_spent, "task_total_actual_hours": float(total or 0)}


@router.get("/summary")
def summary(project_id: Optional[int] = None, employee_id: Optional[int] = None, ctx: Ctx = Depends(user_db(*STAFF))):
    r = row(ctx.db, """SELECT COALESCE(SUM(l.hours_spent), 0) AS total, COALESCE(SUM(l.hours_spent) FILTER (WHERE l.is_billable), 0) AS billable
                         FROM time_log l JOIN task t ON t.task_id = l.task_id
                        WHERE (:e IS NULL OR l.employee_id = :e) AND (:p IS NULL OR t.project_id = :p)""", e=employee_id, p=project_id)
    total, bill = float(r["total"]), float(r["billable"])
    return {"total_hours": round(total, 2), "billable_hours": round(bill, 2), "non_billable_hours": round(total - bill, 2),
            "billable_percentage": round(bill / total * 100, 1) if total else 0.0}
