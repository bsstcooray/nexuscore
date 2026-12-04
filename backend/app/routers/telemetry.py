"""Work sessions + desktop-agent telemetry. Classification is a stored procedure; alerts are raised by a trigger and pushed over WebSocket."""
from fastapi import APIRouter, Depends, HTTPException
from sqlalchemy import text

from backend.app.core.database import row, rows, scalar
from backend.app.core.deps import MANAGERS, STAFF, Ctx, user_db
from backend.app.schemas import Heartbeat, WorkSessionStart, WorkSessionStop

router = APIRouter(prefix="/api/telemetry", tags=["Work Sessions & Telemetry"])


def _employee(ctx: Ctx, requested: int | None) -> int:
    if ctx.user["role"] == "developer_qa":
        requested = ctx.user["employee_id"]                  # a developer can only act on their own session
    elif requested is None:
        requested = ctx.user.get("employee_id")
    if requested is None:
        raise HTTPException(422, "employee_id is required.")
    return requested


@router.post("/session/start", status_code=201)
def start_session(p: WorkSessionStart, ctx: Ctx = Depends(user_db(*STAFF))):
    emp = _employee(ctx, p.employee_id)
    open_id = scalar(ctx.db, "SELECT session_id FROM work_session WHERE employee_id = :e AND status = 'active'", e=emp)
    if open_id:
        return {"status": "already_active", "session_id": open_id}
    sid = scalar(ctx.db, "INSERT INTO work_session (employee_id, task_id, status) VALUES (:e, :t, 'active') RETURNING session_id", e=emp, t=p.task_id)
    ctx.commit()
    return {"status": "started", "session_id": sid, "employee_id": emp}


@router.post("/session/stop")
def stop_session(p: WorkSessionStop, ctx: Ctx = Depends(user_db(*STAFF))):
    r = row(ctx.db, """UPDATE work_session SET end_time = now(), status = 'completed' WHERE session_id = :id AND status = 'active'
                       RETURNING session_id, total_duration_minutes, productive_duration_minutes, idle_duration_minutes""", id=p.session_id)
    if not r:
        raise HTTPException(404, "Active session not found.")
    ctx.commit()
    return {"status": "stopped", **r}


@router.post("/heartbeat")
def heartbeat(p: Heartbeat, ctx: Ctx = Depends(user_db(*STAFF))):
    """Stores the ACTIVE WINDOW / PROCESS NAME only: no keystrokes, no screenshots (PDPA No. 9 of 2022)."""
    emp = _employee(ctx, p.employee_id)
    r = row(ctx.db, "CALL sp_process_activity_event(:s, :e, :p, :w, :d, NULL::boolean, NULL::boolean)",
            s=p.session_id, e=emp, p=p.process_name, w=p.window_title, d=p.duration_seconds)
    ctx.commit()
    return {"session_id": p.session_id, "is_productive": r["p_is_productive"], "alert_raised": r["p_alert_raised"]}


@router.get("/sessions/active")
def active_sessions(ctx: Ctx = Depends(user_db(*MANAGERS))):
    return rows(ctx.db, """SELECT s.session_id, s.employee_id, e.full_name, s.start_time, s.total_duration_minutes, s.productive_duration_minutes,
                                  s.idle_duration_minutes, t.title AS task_title
                             FROM work_session s JOIN employee e ON e.employee_id = s.employee_id LEFT JOIN task t ON t.task_id = s.task_id
                            WHERE s.status = 'active' ORDER BY s.start_time""")


@router.get("/my-session")
def my_session(ctx: Ctx = Depends(user_db(*STAFF))):
    r = row(ctx.db, """SELECT session_id, start_time, total_duration_minutes, productive_duration_minutes, idle_duration_minutes
                         FROM work_session WHERE employee_id = :e AND status = 'active'""", e=ctx.user.get("employee_id"))
    return {"active": bool(r), "session": r}


@router.get("/alerts")
def alerts(alert_status: str | None = None, limit: int = 50, ctx: Ctx = Depends(user_db(*MANAGERS))):
    data = rows(ctx.db, """SELECT a.alert_id, a.employee_id, e.full_name AS employee_name, a.session_id, a.alert_type, a.severity::text AS severity,
                                  a.description, a.status, a.created_at, a.acknowledged_by, a.acknowledged_at
                             FROM alert a JOIN employee e ON e.employee_id = a.employee_id
                            WHERE (:s IS NULL OR a.status = :s) ORDER BY a.alert_id DESC LIMIT :n""", s=alert_status, n=min(limit, 200))
    return {"total": len(data), "active": sum(1 for a in data if a["status"] == "active"), "alerts": data}


@router.post("/alerts/{alert_id}/acknowledge")
def acknowledge(alert_id: int, ctx: Ctx = Depends(user_db(*MANAGERS))):
    n = ctx.db.execute(text(
        "UPDATE alert SET status = 'acknowledged', acknowledged_by = :u, acknowledged_at = now() WHERE alert_id = :id AND status = 'active'"),
        {"u": ctx.user["username"], "id": alert_id}).rowcount
    if not n:
        raise HTTPException(404, "Active alert not found.")
    ctx.commit()
    return {"status": "acknowledged", "alert_id": alert_id}


@router.get("/rules")
def rules_list(ctx: Ctx = Depends(user_db(*MANAGERS))):
    return rows(ctx.db, "SELECT rule_id, pattern, rule_category, is_productive, alert_threshold_seconds FROM app_rule ORDER BY is_productive DESC, pattern")
