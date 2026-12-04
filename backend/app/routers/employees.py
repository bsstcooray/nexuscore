"""Staff directory, skills and workload. Hourly rates are hidden from developers by a column-level GRANT, not by Python."""
from typing import Optional

from fastapi import APIRouter, Depends, HTTPException
from sqlalchemy import text

from backend.app.core.database import row, rows, scalar
from backend.app.core.deps import MANAGERS, STAFF, Ctx, user_db
from backend.app.schemas import EmployeeCreate, EmployeeSkillAssign, EmployeeUpdate

router = APIRouter(prefix="/api/employees", tags=["Employee Management"])
REDACTED = "[REDACTED - ROLE RESTRICTED]"


def _rate_sql(ctx: Ctx) -> str:
    return "e.hourly_rate" if ctx.user["role"] in MANAGERS else "NULL::numeric AS hourly_rate"


@router.get("")
def list_employees(department: Optional[str] = None, is_active: Optional[bool] = True, ctx: Ctx = Depends(user_db(*STAFF))):
    data = rows(ctx.db, f"""SELECT e.employee_id, e.full_name, e.work_email, e.designation, e.department, {_rate_sql(ctx)},
                                  e.weekly_capacity_hours, e.is_active,
                                  COALESCE((SELECT SUM(t.estimated_hours) FROM task t WHERE t.assigned_to = e.employee_id
                                             AND t.status IN ('todo','in_progress','review')), 0) AS allocated_hours,
                                  (SELECT COUNT(*) FROM employee_skill s WHERE s.employee_id = e.employee_id) AS skills_count
                             FROM employee e
                            WHERE (:a IS NULL OR e.is_active = :a) AND (:d IS NULL OR e.department = :d) ORDER BY e.employee_id""",
                a=is_active, d=department)
    for d in data:
        cap = float(d["weekly_capacity_hours"]) * 2          # one 2-week sprint
        d["sprint_capacity_hours"] = cap
        d["capacity_utilization_pct"] = round(float(d["allocated_hours"]) / cap * 100, 1) if cap else 0
        d["hourly_rate"] = float(d["hourly_rate"]) if d["hourly_rate"] is not None else REDACTED
    if ctx.user["role"] == "ceo_admin":
        accounts = {r["employee_id"]: r for r in rows(ctx.db, "SELECT employee_id, username, role::text AS role, is_locked FROM app_user WHERE employee_id IS NOT NULL")}
        for d in data:
            a = accounts.get(d["employee_id"])
            d["system_account"] = {"username": a["username"], "role": a["role"], "is_active": not a["is_locked"]} if a else None
    return data


@router.get("/skills")
def list_skills(ctx: Ctx = Depends(user_db(*STAFF))):
    return rows(ctx.db, "SELECT skill_id, name, category FROM skill ORDER BY category, name")


@router.get("/{employee_id}")
def employee_detail(employee_id: int, ctx: Ctx = Depends(user_db(*STAFF))):
    e = row(ctx.db, f"""SELECT e.employee_id, e.full_name, e.work_email, e.designation, e.department, {_rate_sql(ctx)},
                               e.weekly_capacity_hours, e.is_active FROM employee e WHERE e.employee_id = :id""", id=employee_id)
    if not e:
        raise HTTPException(404, "Employee not found.")
    e["hourly_rate"] = float(e["hourly_rate"]) if e["hourly_rate"] is not None else REDACTED
    e["skills"] = rows(ctx.db, """SELECT s.skill_id, s.name AS skill_name, s.category, es.proficiency_level AS competency_level, es.years_experience
                                    FROM employee_skill es JOIN skill s ON s.skill_id = es.skill_id WHERE es.employee_id = :id ORDER BY s.name""", id=employee_id)
    w = row(ctx.db, """SELECT COUNT(*) AS n, COALESCE(SUM(estimated_hours), 0) AS hrs FROM task
                        WHERE assigned_to = :id AND status IN ('todo','in_progress','review')""", id=employee_id)
    cap = float(e["weekly_capacity_hours"]) * 2
    e.update({"active_tasks_count": w["n"], "allocated_hours": float(w["hrs"]), "sprint_capacity_hours": cap,
              "available_hours": max(0.0, cap - float(w["hrs"]))})
    return e


@router.post("", status_code=201)
def create_employee(p: EmployeeCreate, ctx: Ctx = Depends(user_db("ceo_admin"))):
    eid = scalar(ctx.db, """INSERT INTO employee (full_name, work_email, designation, department, hourly_rate, weekly_capacity_hours)
                            VALUES (:full_name, :work_email, :designation, :department, :hourly_rate, :weekly_capacity_hours) RETURNING employee_id""",
                 **p.model_dump())
    ctx.commit()
    return {"status": "created", "employee_id": eid, "name": p.full_name}


@router.put("/{employee_id}")
def update_employee(employee_id: int, p: EmployeeUpdate, ctx: Ctx = Depends(user_db("ceo_admin"))):
    data = p.model_dump(exclude_unset=True)
    if not data:
        raise HTTPException(400, "Nothing to update.")
    sets = ", ".join(f"{k} = :{k}" for k in data)
    n = ctx.db.execute(text(f"UPDATE employee SET {sets} WHERE employee_id = :id"), {**data, "id": employee_id}).rowcount
    if not n:
        raise HTTPException(404, "Employee not found.")
    ctx.commit()
    return {"status": "success", "employee_id": employee_id, "message": "Employee updated."}


@router.post("/{employee_id}/skills")
def assign_skill(employee_id: int, p: EmployeeSkillAssign, ctx: Ctx = Depends(user_db(*MANAGERS))):
    ctx.db.execute(text("""INSERT INTO employee_skill (employee_id, skill_id, proficiency_level, years_experience)
                           VALUES (:e, :s, :l, :y)
                           ON CONFLICT (employee_id, skill_id) DO UPDATE SET proficiency_level = :l, years_experience = :y"""),
                   {"e": employee_id, "s": p.skill_id, "l": p.competency_level, "y": p.years_experience})
    ctx.commit()
    return {"status": "success", "employee_id": employee_id, "skill_id": p.skill_id}


@router.get("/{employee_id}/workload")
def workload(employee_id: int, ctx: Ctx = Depends(user_db(*STAFF))):
    e = row(ctx.db, "SELECT employee_id, full_name, weekly_capacity_hours FROM employee WHERE employee_id = :id", id=employee_id)
    if not e:
        raise HTTPException(404, "Employee not found.")
    tasks = rows(ctx.db, """SELECT task_id, title, priority::text AS priority, status::text AS status, estimated_hours FROM task
                             WHERE assigned_to = :id AND status IN ('todo','in_progress','review') ORDER BY deadline""", id=employee_id)
    total = sum(float(t["estimated_hours"]) for t in tasks)
    cap = float(e["weekly_capacity_hours"]) * 2
    return {"employee_id": employee_id, "name": e["full_name"], "sprint_capacity_hours": cap, "allocated_hours": total,
            "remaining_capacity_hours": max(0.0, cap - total), "utilization_pct": round(total / cap * 100, 1) if cap else 0,
            "is_overloaded": total > cap, "active_tasks_count": len(tasks), "tasks": tasks}
