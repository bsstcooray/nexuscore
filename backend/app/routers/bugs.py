"""Bug & defect management. resolved_at and project health are maintained by triggers."""
from typing import Optional

from fastapi import APIRouter, Depends, HTTPException, Query
from sqlalchemy import text

from backend.app.core.database import row, rows, scalar
from backend.app.core.deps import STAFF, Ctx, user_db
from backend.app.schemas import BugCreate, BugStatusUpdate, BugUpdate

router = APIRouter(prefix="/api/bugs", tags=["Bug & Defect Management"])

_SELECT = """SELECT b.bug_id, b.project_id, p.name AS project_name, p.code AS project_code, b.task_id, b.title, b.severity::text AS severity,
                    b.status::text AS status, b.steps_to_reproduce, b.resolution_notes, b.assigned_to,
                    COALESCE(e.full_name, 'Unassigned') AS assignee_name, b.github_issue_id, b.reported_by, b.created_at, b.resolved_at
               FROM bug b JOIN project p ON p.project_id = b.project_id LEFT JOIN employee e ON e.employee_id = b.assigned_to"""


@router.get("")
def list_bugs(project_id: Optional[int] = None, severity: Optional[str] = None, bug_status: Optional[str] = Query(None, alias="status"),
              assigned_to: Optional[int] = None, page: int = Query(1, ge=1), page_size: int = Query(20, ge=1, le=100),
              ctx: Ctx = Depends(user_db(*STAFF))):
    where = """WHERE (:p IS NULL OR b.project_id = :p) AND (:sev IS NULL OR b.severity = CAST(:sev AS bug_severity_enum))
                 AND (:st IS NULL OR b.status = CAST(:st AS bug_status_enum)) AND (:a IS NULL OR b.assigned_to = :a)"""
    prm = {"p": project_id, "sev": severity, "st": bug_status, "a": assigned_to}
    total = scalar(ctx.db, f"SELECT COUNT(*) FROM bug b {where}", **prm)
    data = rows(ctx.db, f"{_SELECT} {where} ORDER BY b.bug_id DESC LIMIT :lim OFFSET :off", **prm, lim=page_size, off=(page - 1) * page_size)
    return {"page": page, "page_size": page_size, "total_count": total, "bugs": data}


@router.get("/{bug_id}")
def bug_detail(bug_id: int, ctx: Ctx = Depends(user_db(*STAFF))):
    b = row(ctx.db, f"{_SELECT} WHERE b.bug_id = :id", id=bug_id)
    if not b:
        raise HTTPException(404, "Bug not found.")
    b["github_references"] = rows(ctx.db, "SELECT github_repo, github_pull_or_issue_num AS number, html_url, last_synced_at FROM github_reference "
                                          "WHERE reference_type = 'bug' AND item_id = :id", id=bug_id) if ctx.user["role"] != "developer_qa" else []
    return b


@router.post("", status_code=201)
def report_bug(p: BugCreate, ctx: Ctx = Depends(user_db(*STAFF))):
    bid = scalar(ctx.db, """INSERT INTO bug (project_id, task_id, title, severity, status, steps_to_reproduce, assigned_to, github_issue_id, reported_by)
                            VALUES (:project_id, :task_id, :title, :severity, :status, :steps, :assigned_to, :github_issue_id, :by) RETURNING bug_id""",
                 **p.model_dump(exclude={"steps_to_reproduce"}), steps=p.steps_to_reproduce, by=ctx.user["username"])
    ctx.commit()
    return {"status": "created", "bug_id": bid, "title": p.title}


_FIELDS = {"title", "severity", "status", "steps_to_reproduce", "resolution_notes", "assigned_to"}


@router.put("/{bug_id}")
def update_bug(bug_id: int, p: BugUpdate, ctx: Ctx = Depends(user_db(*STAFF))):
    data = {k: v for k, v in p.model_dump(exclude_unset=True).items() if k in _FIELDS}
    if not data:
        raise HTTPException(400, "Nothing to update.")
    sets = ", ".join(f"{k} = :{k}" for k in data)
    n = ctx.db.execute(text(f"UPDATE bug SET {sets} WHERE bug_id = :id"), {**data, "id": bug_id}).rowcount
    if not n:
        raise HTTPException(404, "Bug not found.")
    ctx.commit()
    return {"status": "success", "bug_id": bug_id}


@router.put("/{bug_id}/status")
def update_bug_status(bug_id: int, p: BugStatusUpdate, ctx: Ctx = Depends(user_db(*STAFF))):
    n = ctx.db.execute(text("UPDATE bug SET status = :s, resolution_notes = COALESCE(:n, resolution_notes) WHERE bug_id = :id"),
                       {"s": p.status, "n": p.resolution_notes, "id": bug_id}).rowcount
    if not n:
        raise HTTPException(404, "Bug not found.")
    ctx.commit()
    return {"status": "success", "bug_id": bug_id, "new_status": p.status}
