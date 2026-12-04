"""Projects, sprints, Kanban and tasks. Business rules (dependencies, workload, status history) live in DB triggers."""
from typing import Optional

from fastapi import APIRouter, Depends, HTTPException, status
from sqlalchemy import text

from backend.app.core.database import row, rows, scalar
from backend.app.core.deps import MANAGERS, STAFF, Ctx, user_db
from backend.app.schemas import (
    DependencyCreate, ProjectAssignmentCreate, ProjectCreate, ProjectUpdate, TaskCreate, TaskStatusUpdate, TaskUpdate)

router = APIRouter(prefix="/api/projects", tags=["Projects, Sprints & Kanban"])
REDACTED = "[REDACTED - ROLE RESTRICTED]"


def _is_mgr(ctx: Ctx) -> bool:
    return ctx.user["role"] in MANAGERS


def _assignee(ctx: Ctx) -> tuple[str, str]:
    """(join, name expression). External clients are not even GRANTed the employee table, so they see 'Delivery team'."""
    if ctx.user["role"] == "client":
        return "", "'Delivery team'"
    return "LEFT JOIN employee e ON e.employee_id = t.assigned_to", "COALESCE(e.full_name, 'Unassigned')"


def _client_name_sql(ctx: Ctx) -> str:
    return "(SELECT c.company_name FROM client c WHERE c.client_id = p.client_id)"


def _fin(item: dict, ctx: Ctx) -> dict:
    if not _is_mgr(ctx):
        item["budget_allocated"] = REDACTED
        item["budget_spent"] = REDACTED
    else:
        item["budget_allocated"] = float(item["budget_allocated"])
        item["budget_spent"] = float(item["budget_spent"])
    return item


def _fin_cols(ctx: Ctx) -> str:
    # Developers/clients are not even GRANTed these columns, so the SQL must not mention them.
    return ("p.budget_allocated, p.budget_spent" if _is_mgr(ctx) else "NULL::numeric AS budget_allocated, NULL::numeric AS budget_spent")


@router.get("")
def list_projects(project_status: Optional[str] = None, client_id: Optional[int] = None,
                  ctx: Ctx = Depends(user_db())):
    data = rows(ctx.db, f"""SELECT p.project_id, p.code, p.name, p.description, p.status::text AS status, p.health_score, p.risk_level,
                                  p.client_id, {_client_name_sql(ctx)} AS client_name, p.start_date, p.target_end_date, {_fin_cols(ctx)}
                             FROM project p
                            WHERE (:s IS NULL OR p.status = CAST(:s AS project_status_enum)) AND (:c IS NULL OR p.client_id = :c)
                            ORDER BY p.project_id""", s=project_status, c=client_id)
    return [_fin(d, ctx) for d in data]


@router.get("/tasks")
def list_tasks(project_id: Optional[int] = None, task_status: Optional[str] = None, assigned_to: Optional[int] = None,
               mine: bool = False, limit: int = 200, ctx: Ctx = Depends(user_db())):
    me = ctx.user.get("employee_id")
    join, name = _assignee(ctx)
    return rows(ctx.db, f"""SELECT t.task_id, t.project_id, p.code AS project_code, t.title, t.priority::text AS priority, t.status::text AS status,
                                  t.estimated_hours, t.actual_hours, t.sprint_number, t.deadline, t.assigned_to,
                                  {name} AS assignee_name
                             FROM task t JOIN project p ON p.project_id = t.project_id
                             {join}
                            WHERE (:p IS NULL OR t.project_id = :p)
                              AND (:s IS NULL OR t.status = CAST(:s AS task_status_enum))
                              AND (:a IS NULL OR t.assigned_to = :a)
                              AND (NOT :mine OR t.assigned_to = :me)
                            ORDER BY t.deadline LIMIT :lim""", p=project_id, s=task_status, a=assigned_to, mine=mine, me=me, lim=min(limit, 500))


@router.get("/tasks/{task_id}")
def task_detail(task_id: int, ctx: Ctx = Depends(user_db())):
    join, name = _assignee(ctx)
    t = row(ctx.db, f"""SELECT t.task_id, t.project_id, p.name AS project_name, t.title, t.description, t.priority::text AS priority,
                              t.status::text AS status, t.estimated_hours, t.actual_hours, t.sprint_number, t.deadline, t.assigned_to,
                              {name} AS assignee_name
                         FROM task t JOIN project p ON p.project_id = t.project_id {join}
                        WHERE t.task_id = :id""", id=task_id)
    if not t:
        raise HTTPException(404, "Task not found.")
    if ctx.user["role"] == "client":
        t["prerequisites"], t["prerequisite_details"], t["status_history"] = [], [], []
        return t
    deps = rows(ctx.db, """SELECT d.depends_on_task_id AS task_id, x.title, x.status::text AS status FROM task_dependency d
                             JOIN task x ON x.task_id = d.depends_on_task_id WHERE d.task_id = :id ORDER BY 1""", id=task_id)
    t["prerequisites"] = [d["task_id"] for d in deps]
    t["prerequisite_details"] = deps
    t["status_history"] = rows(ctx.db, """SELECT old_status::text AS old_status, new_status::text AS new_status, changed_by, notes, changed_at
                                           FROM task_status_history WHERE task_id = :id ORDER BY history_id""", id=task_id)
    return t


@router.post("/tasks", status_code=201)
def create_task(p: TaskCreate, ctx: Ctx = Depends(user_db(*MANAGERS))):
    tid = scalar(ctx.db, """INSERT INTO task (project_id, assigned_to, title, description, priority, status, estimated_hours, sprint_number, deadline)
                            VALUES (:project_id, :assigned_to, :title, :description, :priority, :status, :estimated_hours, :sprint_number, :deadline)
                            RETURNING task_id""", **p.model_dump())
    ctx.commit()
    return {"status": "created", "task_id": tid}


_TASK_FIELDS = {"title", "description", "priority", "status", "assigned_to", "estimated_hours", "sprint_number", "deadline"}


@router.put("/tasks/{task_id}")
def update_task(task_id: int, p: TaskUpdate, ctx: Ctx = Depends(user_db(*MANAGERS))):
    data = {k: v for k, v in p.model_dump(exclude_unset=True).items() if k in _TASK_FIELDS}
    if not data:
        raise HTTPException(400, "Nothing to update.")
    sets = ", ".join(f"{k} = :{k}" for k in data)           # keys come from the fixed whitelist above
    n = ctx.db.execute(text(f"UPDATE task SET {sets} WHERE task_id = :id"), {**data, "id": task_id}).rowcount
    if not n:
        raise HTTPException(404, "Task not found.")
    ctx.commit()
    return {"status": "success", "task_id": task_id, "message": "Task updated."}


@router.put("/tasks/{task_id}/status")
def update_task_status(task_id: int, p: TaskStatusUpdate, ctx: Ctx = Depends(user_db(*STAFF))):
    """Dependency rules, status history and project-health refresh are all done by triggers."""
    n = ctx.db.execute(text("UPDATE task SET status = :s WHERE task_id = :id"), {"s": p.status, "id": task_id}).rowcount
    if not n:
        raise HTTPException(404, "Task not found (or it is not assigned to you).")
    ctx.commit()
    return {"status": "success", "task_id": task_id, "new_status": p.status}


@router.post("/tasks/{task_id}/dependencies", status_code=201)
def add_dependency(task_id: int, p: DependencyCreate, ctx: Ctx = Depends(user_db(*MANAGERS))):
    ctx.db.execute(text("INSERT INTO task_dependency (task_id, depends_on_task_id) VALUES (:t, :d)"), {"t": task_id, "d": p.depends_on_task_id})
    ctx.commit()
    return {"status": "created", "task_id": task_id, "depends_on_task_id": p.depends_on_task_id}


@router.delete("/tasks/{task_id}/dependencies/{depends_on}")
def remove_dependency(task_id: int, depends_on: int, ctx: Ctx = Depends(user_db(*MANAGERS))):
    n = ctx.db.execute(text("DELETE FROM task_dependency WHERE task_id = :t AND depends_on_task_id = :d"), {"t": task_id, "d": depends_on}).rowcount
    if not n:
        raise HTTPException(404, "Dependency not found.")
    ctx.commit()
    return {"status": "deleted"}


@router.get("/dependency-graph")
def dependency_graph(project_id: Optional[int] = None, ctx: Ctx = Depends(user_db(*STAFF))):
    nodes = rows(ctx.db, """SELECT t.task_id AS id, t.title, t.status::text AS status, t.project_id, COALESCE(e.full_name, 'Unassigned') AS assignee
                              FROM task t LEFT JOIN employee e ON e.employee_id = t.assigned_to
                             WHERE (:p IS NULL OR t.project_id = :p) ORDER BY t.task_id""", p=project_id)
    ids = [n["id"] for n in nodes] or [0]
    edges = rows(ctx.db, "SELECT task_id AS source_task, depends_on_task_id AS prerequisite FROM task_dependency WHERE task_id = ANY(:ids)", ids=ids)
    return {"nodes": nodes, "edges": edges}


@router.get("/{project_id}")
def project_detail(project_id: int, ctx: Ctx = Depends(user_db())):
    p = row(ctx.db, f"""SELECT p.project_id, p.code, p.name, p.description, p.status::text AS status, p.health_score, p.risk_level,
                              p.client_id, {_client_name_sql(ctx)} AS client_name, p.start_date, p.target_end_date, {_fin_cols(ctx)}
                         FROM project p WHERE p.project_id = :id""", id=project_id)
    if not p:
        raise HTTPException(404, "Project not found.")
    p = _fin(p, ctx)
    p["total_tasks"] = scalar(ctx.db, "SELECT COUNT(*) FROM task WHERE project_id = :id", id=project_id)
    p["completed_tasks"] = scalar(ctx.db, "SELECT COUNT(*) FROM task WHERE project_id = :id AND status = 'completed'", id=project_id)
    if ctx.user["role"] != "client":
        p["open_bugs"] = scalar(ctx.db, "SELECT COUNT(*) FROM bug WHERE project_id = :id AND status NOT IN ('resolved','closed')", id=project_id)
    if _is_mgr(ctx):
        p["github_repos"] = [r["github_repo"] for r in rows(ctx.db, """SELECT DISTINCT r.github_repo FROM github_reference r
                                                                         JOIN bug b ON b.bug_id = r.item_id AND r.reference_type = 'bug'
                                                                        WHERE b.project_id = :id""", id=project_id)]
    if ctx.user["role"] != "client":
        p["assigned_staff"] = rows(ctx.db, """SELECT a.assignment_id, a.employee_id, e.full_name AS employee_name, a.assigned_role AS role_in_project,
                                                     a.allocation_percentage FROM project_assignment a JOIN employee e ON e.employee_id = a.employee_id
                                               WHERE a.project_id = :id ORDER BY a.assignment_id""", id=project_id)
    return p


@router.post("", status_code=201)
def create_project(p: ProjectCreate, ctx: Ctx = Depends(user_db(*MANAGERS))):
    pid = scalar(ctx.db, """INSERT INTO project (client_id, code, name, description, status, budget_allocated, start_date, target_end_date)
                            VALUES (:client_id, upper(:code), :name, :description, :status, :budget_allocated,
                                    COALESCE(:start_date, CURRENT_DATE), COALESCE(:target_end_date, CURRENT_DATE + 90)) RETURNING project_id""",
                 **p.model_dump())
    ctx.commit()
    return {"status": "created", "project_id": pid, "code": p.code.upper()}


@router.put("/{project_id}")
def update_project(project_id: int, p: ProjectUpdate, ctx: Ctx = Depends(user_db(*MANAGERS))):
    data = p.model_dump(exclude_unset=True)
    if not data:
        raise HTTPException(400, "Nothing to update.")
    sets = ", ".join(f"{k} = :{k}" for k in data)           # pydantic model fields only
    n = ctx.db.execute(text(f"UPDATE project SET {sets} WHERE project_id = :id"), {**data, "id": project_id}).rowcount
    if not n:
        raise HTTPException(404, "Project not found.")
    ctx.commit()
    return {"status": "success", "project_id": project_id, "message": "Project updated."}


@router.get("/{project_id}/assignments")
def project_assignments(project_id: int, ctx: Ctx = Depends(user_db(*STAFF))):
    return rows(ctx.db, """SELECT a.assignment_id, a.employee_id, e.full_name AS name, e.department, a.assigned_role AS role_in_project,
                                  a.allocation_percentage, a.joined_date AS assigned_at
                             FROM project_assignment a JOIN employee e ON e.employee_id = a.employee_id
                            WHERE a.project_id = :id ORDER BY a.assignment_id""", id=project_id)


@router.post("/{project_id}/assignments", status_code=201)
def assign_employee(project_id: int, p: ProjectAssignmentCreate, ctx: Ctx = Depends(user_db(*MANAGERS))):
    aid = scalar(ctx.db, """INSERT INTO project_assignment (project_id, employee_id, assigned_role, allocation_percentage)
                            VALUES (:p, :e, :r, :a) RETURNING assignment_id""",
                 p=project_id, e=p.employee_id, r=p.role_in_project, a=p.allocation_percentage)
    ctx.commit()
    return {"status": "assigned", "assignment_id": aid}


@router.post("/{project_id}/refresh-metrics")
def refresh_metrics(project_id: int, ctx: Ctx = Depends(user_db(*MANAGERS))):
    r = row(ctx.db, "CALL sp_refresh_project_metrics(:id, NULL::numeric, NULL::int)", id=project_id)
    ctx.commit()
    p = row(ctx.db, "SELECT health_score, risk_level, status::text AS status FROM project WHERE project_id = :id", id=project_id)
    return {"status": "refreshed", "project_id": project_id, "burndown_percentage": float(r["p_burndown"]), "risk_score": r["p_risk_score"],
            "health_score": p["health_score"], "risk_level": p["risk_level"], "project_status": p["status"]}


@router.get("/{project_id}/kanban")
def kanban(project_id: int, sprint: Optional[int] = None, ctx: Ctx = Depends(user_db())):
    join, name = _assignee(ctx)
    blocked = ("(SELECT COUNT(*) FROM task_dependency d JOIN task x ON x.task_id = d.depends_on_task_id WHERE d.task_id = t.task_id AND x.status <> 'completed')"
               if ctx.user["role"] != "client" else "0")
    tasks = rows(ctx.db, f"""SELECT t.task_id, t.title, t.description, t.priority::text AS priority, t.status::text AS status, t.estimated_hours,
                                   t.actual_hours, t.deadline, t.assigned_to, t.sprint_number, {name} AS assignee_name,
                                   {blocked} AS blocked_by
                              FROM task t {join}
                             WHERE t.project_id = :p AND (:s IS NULL OR t.sprint_number = :s) ORDER BY t.deadline""", p=project_id, s=sprint)
    board = {k: [] for k in ("backlog", "todo", "in_progress", "review", "completed", "blocked")}
    for t in tasks:
        board[t["status"]].append(t)
    return board


@router.get("/{project_id}/forecast")
def forecast(project_id: int, ctx: Ctx = Depends(user_db(*MANAGERS))):
    f = row(ctx.db, "SELECT * FROM fn_forecast_project(:id)", id=project_id)
    if not f:
        raise HTTPException(404, "Project not found.")
    return f


@router.get("/{project_id}/weekly-report")
def weekly_report(project_id: int, ctx: Ctx = Depends(user_db(*MANAGERS))):
    """The weekly client progress report (3-4 hours by hand before NexusCore) generated by one SQL function."""
    rep = scalar(ctx.db, "SELECT fn_weekly_progress_report(:id)", id=project_id)
    if not rep:
        raise HTTPException(404, "Project not found.")
    return rep
