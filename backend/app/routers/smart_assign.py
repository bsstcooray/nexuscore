"""Smart assignment. The scoring function and the locking transaction are both stored in PostgreSQL."""
from fastapi import APIRouter, Depends, HTTPException, Query

from backend.app.core.database import row, rows, scalar
from backend.app.core.deps import MANAGERS, Ctx, user_db
from backend.app.schemas import SmartAssignRequest

router = APIRouter(prefix="/api/smart-assign", tags=["Smart Assignment"])


@router.get("/candidates")
def candidates(task_id: int = Query(...), ctx: Ctx = Depends(user_db(*MANAGERS))):
    task = row(ctx.db, "SELECT task_id, title, estimated_hours, deadline, assigned_to, status::text AS status FROM task WHERE task_id = :id", id=task_id)
    if not task:
        raise HTTPException(404, "Task not found.")
    ranked = rows(ctx.db, """SELECT employee_id, full_name AS name, designation, department, allocated_hours, weekly_capacity,
                                    skill_score AS skill_match_percentage, capacity_score AS workload_capacity_percentage,
                                    deadline_score AS deadline_fit_percentage, total_score, top_skill, rank
                               FROM fn_rank_candidates(:id) ORDER BY rank""", id=task_id)
    return {"task": task, "formula": "total = 0.50 x skill fit + 0.30 x free capacity + 0.20 x deadline fit", "candidates": ranked}


@router.post("/allocate")
def allocate(p: SmartAssignRequest, ctx: Ctx = Depends(user_db(*MANAGERS))):
    """sp_assign_task_smart locks the task row and the candidate pool (SELECT ... FOR UPDATE), ranks, assigns and logs - atomically."""
    r = row(ctx.db, "CALL sp_assign_task_smart(:t, :by, NULL::int, NULL::numeric, NULL::text)", t=p.task_id, by=ctx.user["username"])
    ctx.commit()
    name = scalar(ctx.db, "SELECT full_name FROM employee WHERE employee_id = :id", id=r["p_assigned_employee_id"]) if r["p_assigned_employee_id"] else None
    return {"task_id": p.task_id, "assigned_employee_id": r["p_assigned_employee_id"], "assigned_employee_name": name,
            "match_score": float(r["p_match_score"]) if r["p_match_score"] is not None else None, "message": r["p_status_message"],
            "already_assigned": (r["p_status_message"] or "").startswith("ALREADY_ASSIGNED")}


@router.get("/suggestions/{task_id}")
def stored_suggestions(task_id: int, ctx: Ctx = Depends(user_db(*MANAGERS))):
    return rows(ctx.db, """SELECT s.ranking, e.full_name, s.match_score, s.skill_fit_score, s.workload_score, s.recommendation_reason, s.generated_at
                             FROM assignment_suggestion s JOIN employee e ON e.employee_id = s.employee_id WHERE s.task_id = :id ORDER BY s.ranking""", id=task_id)
