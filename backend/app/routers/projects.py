"""
NexusCore Projects, Sprints & Kanban Tasks Router
Full CRUD, Project Assignments, Workload Enforcements (FR-31, FR-32),
DAG dependency checks, Metric Refreshes (FR-20), and Financial Redaction for Dev/QA (FR-05).
"""

from datetime import datetime, timezone, timedelta
from typing import List, Optional
from fastapi import APIRouter, Depends, HTTPException, Query, status
from sqlalchemy.orm import Session
from sqlalchemy import func
from backend.app.database import get_db
from backend.app.models import (
    Project, Task, Bug, TaskDependency, TaskStatusHistory, Employee,
    ProjectAssignment, Client, GithubReference
)
from backend.app.schemas import (
    ProjectCreate, ProjectUpdate, ProjectAssignmentCreate,
    TaskCreate, TaskUpdate, TaskStatusUpdate
)
from backend.app.security import get_current_user, require_role

router = APIRouter(prefix="/api/projects", tags=["Projects, Sprints & Kanban"])

@router.get("")
def list_projects(
    status: Optional[str] = None,
    client_id: Optional[int] = None,
    current_user: Optional[dict] = Depends(get_current_user),
    db: Session = Depends(get_db)
):
    """
    FR-14: View project list.
    FR-05: Redacts financial budget numbers if user is developer_qa.
    """
    role = current_user.get("role") if current_user else "ceo_admin"
    is_restricted_dev = role == "developer_qa"

    query = db.query(Project)
    if status:
        query = query.filter(Project.status == status)
    if client_id:
        query = query.filter(Project.client_id == client_id)

    projects = query.all()
    results = []
    for p in projects:
        item = {
            "project_id": p.project_id,
            "code": p.code,
            "name": p.name,
            "description": p.description,
            "status": p.status,
            "health_score": p.health_score,
            "risk_level": p.risk_level,
            "client_id": p.client_id,
            "client_name": p.client.company_name if p.client else None,
            "start_date": p.start_date.isoformat() if p.start_date else None,
            "target_end_date": p.target_end_date.isoformat() if p.target_end_date else None
        }
        if not is_restricted_dev:
            item["budget_allocated"] = float(p.budget_allocated)
            item["budget_spent"] = float(p.budget_spent)
        else:
            item["budget_allocated"] = "[REDACTED - ROLE RESTRICTED]"
            item["budget_spent"] = "[REDACTED - ROLE RESTRICTED]"
        results.append(item)

    return results

@router.get("/{project_id}")
def get_project_detail(
    project_id: int,
    current_user: Optional[dict] = Depends(get_current_user),
    db: Session = Depends(get_db)
):
    """
    FR-14, FR-16, FR-17: View comprehensive project details.
    FR-05: Redacts budgets for developer_qa.
    """
    p = db.query(Project).filter(Project.project_id == project_id).first()
    if not p:
        raise HTTPException(status_code=404, detail="Project not found.")

    role = current_user.get("role") if current_user else "ceo_admin"
    is_restricted_dev = role == "developer_qa"

    # Associated tasks and bugs
    task_count = db.query(Task).filter(Task.project_id == project_id).count()
    completed_task_count = db.query(Task).filter(Task.project_id == project_id, Task.status == "completed").count()
    bug_count = db.query(Bug).filter(Bug.project_id == project_id).count()

    # Associated repository
    repo_ref = db.query(GithubReference).filter(GithubReference.project_id == project_id).first()

    # Assigned staff
    assignments = db.query(ProjectAssignment).filter(ProjectAssignment.project_id == project_id).all()
    assigned_staff = [
        {
            "assignment_id": a.assignment_id,
            "employee_id": a.employee_id,
            "employee_name": a.employee.full_name if a.employee else "Unknown",
            "role_in_project": a.assigned_role,
            "allocation_percentage": float(a.allocation_percentage)
        }
        for a in assignments
    ]

    detail = {
        "project_id": p.project_id,
        "code": p.code,
        "name": p.name,
        "description": p.description,
        "status": p.status,
        "health_score": p.health_score,
        "risk_level": p.risk_level,
        "client_id": p.client_id,
        "client_name": p.client.company_name if p.client else None,
        "start_date": p.start_date.isoformat() if p.start_date else None,
        "target_end_date": p.target_end_date.isoformat() if p.target_end_date else None,
        "repo_url": repo_ref.repo_url if repo_ref else None,
        "total_tasks": task_count,
        "completed_tasks": completed_task_count,
        "open_bugs": bug_count,
        "assigned_staff": assigned_staff
    }

    if not is_restricted_dev:
        detail["budget_allocated"] = float(p.budget_allocated)
        detail["budget_spent"] = float(p.budget_spent)
    else:
        detail["budget_allocated"] = "[REDACTED - ROLE RESTRICTED]"
        detail["budget_spent"] = "[REDACTED - ROLE RESTRICTED]"

    return detail

@router.post("", status_code=status.HTTP_201_CREATED)
def create_project(
    payload: ProjectCreate,
    current_user: Optional[dict] = Depends(require_role(["ceo_admin", "project_manager"])),
    db: Session = Depends(get_db)
):
    """
    FR-13, FR-16, FR-17: Create a new project associated with a client.
    """
    client = db.query(Client).filter(Client.client_id == payload.client_id).first()
    if not client:
        raise HTTPException(status_code=404, detail="Associated client not found.")

    existing_code = db.query(Project).filter(Project.code == payload.code.upper()).first()
    if existing_code:
        raise HTTPException(status_code=400, detail=f"Project code '{payload.code}' already in use.")

    project = Project(
        client_id=payload.client_id,
        code=payload.code.upper(),
        name=payload.name,
        description=payload.description,
        status=payload.status or "active",
        budget_allocated=payload.budget_allocated,
        budget_spent=0.0,
        health_score=100,
        risk_level="low",
        start_date=payload.start_date or datetime.now().date(),
        target_end_date=payload.target_end_date or (datetime.now().date() + timedelta(days=90))
    )
    db.add(project)
    db.commit()
    db.refresh(project)

    if payload.repo_url:
        ref = GithubReference(project_id=project.project_id, repo_url=payload.repo_url)
        db.add(ref)
        db.commit()

    return {"status": "created", "project_id": project.project_id, "code": project.code}

@router.put("/{project_id}")
def update_project(
    project_id: int,
    payload: ProjectUpdate,
    current_user: Optional[dict] = Depends(require_role(["ceo_admin", "project_manager"])),
    db: Session = Depends(get_db)
):
    """
    FR-15: Update project details, budgets, or milestones.
    """
    project = db.query(Project).filter(Project.project_id == project_id).first()
    if not project:
        raise HTTPException(status_code=404, detail="Project not found.")

    for field, val in payload.model_dump(exclude_unset=True).items():
        setattr(project, field, val)

    db.commit()
    return {"status": "success", "project_id": project_id, "message": "Project updated successfully."}

@router.post("/{project_id}/assignments", status_code=status.HTTP_201_CREATED)
def assign_employee_to_project(
    project_id: int,
    payload: ProjectAssignmentCreate,
    current_user: Optional[dict] = Depends(require_role(["ceo_admin", "project_manager"])),
    db: Session = Depends(get_db)
):
    """
    FR-18, FR-19: Assign employee to project with role and allocation percentage.
    """
    project = db.query(Project).filter(Project.project_id == project_id).first()
    if not project:
        raise HTTPException(status_code=404, detail="Project not found.")

    emp = db.query(Employee).filter(Employee.employee_id == payload.employee_id).first()
    if not emp:
        raise HTTPException(status_code=404, detail="Employee not found.")

    assignment = ProjectAssignment(
        project_id=project_id,
        employee_id=payload.employee_id,
        assigned_role=payload.role_in_project,
        allocation_percentage=payload.allocation_percentage
    )
    db.add(assignment)
    db.commit()
    db.refresh(assignment)

    return {"status": "assigned", "assignment_id": assignment.assignment_id, "employee": emp.full_name}

@router.get("/{project_id}/assignments")
def get_project_assignments(project_id: int, db: Session = Depends(get_db)):
    """
    FR-19: Maintain and view project assignments and employee roles.
    """
    assignments = db.query(ProjectAssignment).filter(ProjectAssignment.project_id == project_id).all()
    return [
        {
            "assignment_id": a.assignment_id,
            "employee_id": a.employee_id,
            "name": a.employee.full_name if a.employee else None,
            "department": a.employee.department if a.employee else None,
            "role_in_project": a.assigned_role,
            "allocation_percentage": float(a.allocation_percentage),
            "assigned_at": a.joined_date.isoformat() if a.joined_date else None
        }
        for a in assignments
    ]

@router.post("/{project_id}/refresh-metrics")
def refresh_project_metrics(project_id: int, db: Session = Depends(get_db)):
    """
    FR-20: Automatically calculate and update project health and status based on task/bug progress.
    """
    project = db.query(Project).filter(Project.project_id == project_id).first()
    if not project:
        raise HTTPException(status_code=404, detail="Project not found.")

    tasks = db.query(Task).filter(Task.project_id == project_id).all()
    bugs = db.query(Bug).filter(Bug.project_id == project_id).all()

    total_tasks = len(tasks)
    completed_tasks = sum(1 for t in tasks if t.status == "completed")
    critical_bugs = sum(1 for b in bugs if b.severity == "critical" and b.status != "closed")

    task_ratio = (completed_tasks / total_tasks) if total_tasks > 0 else 1.0
    health = max(0, min(100, int((task_ratio * 100) - (critical_bugs * 15))))

    project.health_score = health
    if health < 50:
        project.risk_level = "high"
    elif health < 75:
        project.risk_level = "medium"
    else:
        project.risk_level = "low"

    if total_tasks > 0 and completed_tasks == total_tasks:
        project.status = "completed"

    db.commit()

    return {
        "status": "refreshed",
        "project_id": project_id,
        "health_score": project.health_score,
        "risk_level": project.risk_level,
        "project_status": project.status
    }

# --- KANBAN & TASK MANAGEMENT ---

@router.get("/{project_id}/kanban")
def get_project_kanban(project_id: int, sprint: Optional[int] = None, db: Session = Depends(get_db)):
    """
    FR-30, FR-56: Kanban board view grouped by sprint statuses.
    """
    query = db.query(Task).filter(Task.project_id == project_id)
    if sprint:
        query = query.filter(Task.sprint_number == sprint)
    tasks = query.all()

    kanban = {"todo": [], "in_progress": [], "review": [], "completed": []}
    for t in tasks:
        item = {
            "task_id": t.task_id,
            "title": t.title,
            "description": t.description,
            "priority": t.priority,
            "status": t.status,
            "estimated_hours": float(t.estimated_hours),
            "actual_hours": float(t.actual_hours),
            "deadline": t.deadline.isoformat() if t.deadline else None,
            "assigned_to": t.assigned_to,
            "assignee_name": t.assignee.full_name if t.assignee else "Unassigned"
        }
        if t.status in kanban:
            kanban[t.status].append(item)
        else:
            kanban["todo"].append(item)

    return kanban

@router.get("/tasks/{task_id}")
def get_task_detail(task_id: int, db: Session = Depends(get_db)):
    """
    FR-26: View task details including assignee and DAG prerequisites.
    """
    t = db.query(Task).filter(Task.task_id == task_id).first()
    if not t:
        raise HTTPException(status_code=404, detail="Task not found.")

    deps = db.query(TaskDependency).filter(TaskDependency.task_id == task_id).all()
    prereq_ids = [d.depends_on_task_id for d in deps]

    return {
        "task_id": t.task_id,
        "project_id": t.project_id,
        "project_name": t.project.name if t.project else None,
        "title": t.title,
        "description": t.description,
        "priority": t.priority,
        "status": t.status,
        "estimated_hours": float(t.estimated_hours),
        "actual_hours": float(t.actual_hours),
        "sprint_number": t.sprint_number,
        "deadline": t.deadline.isoformat() if t.deadline else None,
        "assigned_to": t.assigned_to,
        "assignee_name": t.assignee.full_name if t.assignee else "Unassigned",
        "prerequisites": prereq_ids
    }

@router.post("/tasks", status_code=status.HTTP_201_CREATED)
def create_task(
    payload: TaskCreate,
    current_user: Optional[dict] = Depends(require_role(["ceo_admin", "project_manager"])),
    db: Session = Depends(get_db)
):
    """
    FR-25, FR-28, FR-29: Create tasks for projects.
    FR-31, FR-32: Checks developer workload and prevents assignments exceeding weekly capacity limit.
    """
    project = db.query(Project).filter(Project.project_id == payload.project_id).first()
    if not project:
        raise HTTPException(status_code=404, detail="Project not found.")

    if payload.assigned_to:
        emp = db.query(Employee).filter(Employee.employee_id == payload.assigned_to).first()
        if not emp:
            raise HTTPException(status_code=404, detail="Assigned developer not found.")

        # FR-31 & FR-32: Workload Check & Enforcement
        current_allocated = db.query(func.sum(Task.estimated_hours)).filter(
            Task.assigned_to == payload.assigned_to,
            Task.status.in_(["todo", "in_progress", "review"])
        ).scalar() or 0.0

        capacity = float(emp.weekly_capacity_hours or 40.0)
        new_total = float(current_allocated) + float(payload.estimated_hours)

        if new_total > capacity:
            raise HTTPException(
                status_code=status.HTTP_400_BAD_REQUEST,
                detail=f"Workload Limit Violation: Assignee '{emp.full_name}' has {float(current_allocated):.1f}h allocated of {capacity:.1f}h weekly capacity. Adding {payload.estimated_hours:.1f}h would reach {new_total:.1f}h (exceeding limit)."
            )

    new_task = Task(
        project_id=payload.project_id,
        title=payload.title,
        description=payload.description,
        priority=payload.priority,
        status=payload.status,
        estimated_hours=payload.estimated_hours,
        sprint_number=payload.sprint_number,
        deadline=payload.deadline,
        assigned_to=payload.assigned_to
    )
    db.add(new_task)
    db.commit()
    db.refresh(new_task)
    return {"status": "created", "task_id": new_task.task_id}

@router.put("/tasks/{task_id}")
def update_task(
    task_id: int,
    payload: TaskUpdate,
    current_user: Optional[dict] = Depends(require_role(["ceo_admin", "project_manager"])),
    db: Session = Depends(get_db)
):
    """
    FR-27, FR-31, FR-32: Update task attributes and re-validate developer capacity limits on re-assignment.
    """
    task = db.query(Task).filter(Task.task_id == task_id).first()
    if not task:
        raise HTTPException(status_code=404, detail="Task not found.")

    if payload.assigned_to is not None and payload.assigned_to != task.assigned_to:
        emp = db.query(Employee).filter(Employee.employee_id == payload.assigned_to).first()
        if not emp:
            raise HTTPException(status_code=404, detail="Assigned developer not found.")

        current_allocated = db.query(func.sum(Task.estimated_hours)).filter(
            Task.assigned_to == payload.assigned_to,
            Task.status.in_(["todo", "in_progress", "review"]),
            Task.task_id != task_id
        ).scalar() or 0.0

        est_hours = payload.estimated_hours or task.estimated_hours
        capacity = float(emp.weekly_capacity_hours or 40.0)
        new_total = float(current_allocated) + float(est_hours)

        if new_total > capacity:
            raise HTTPException(
                status_code=status.HTTP_400_BAD_REQUEST,
                detail=f"Workload Limit Violation: Assignee '{emp.full_name}' cannot take task. Would reach {new_total:.1f}h/{capacity:.1f}h limit."
            )
        task.assigned_to = payload.assigned_to

    for field, val in payload.model_dump(exclude_unset=True).items():
        if field != "assigned_to":
            setattr(task, field, val)

    db.commit()
    return {"status": "success", "task_id": task_id, "message": "Task updated successfully."}

@router.put("/tasks/{task_id}/status")
def update_task_status(task_id: int, payload: TaskStatusUpdate, db: Session = Depends(get_db)):
    """
    FR-30, FR-73: Validate status transitions and DAG prerequisites.
    """
    task = db.query(Task).filter(Task.task_id == task_id).first()
    if not task:
        raise HTTPException(status_code=404, detail="Task not found.")

    old_status = task.status
    new_status = payload.status

    valid_statuses = ["backlog", "todo", "in_progress", "review", "completed"]
    if new_status not in valid_statuses:
        raise HTTPException(status_code=400, detail=f"Invalid status '{new_status}'. Allowed: {valid_statuses}")

    # DAG Dependency Check (FR-73)
    if new_status in ("review", "completed") and old_status != new_status:
        deps = db.query(TaskDependency).filter(TaskDependency.task_id == task_id).all()
        for d in deps:
            prereq = db.query(Task).filter(Task.task_id == d.depends_on_task_id).first()
            if prereq and prereq.status != "completed":
                raise HTTPException(
                    status_code=400,
                    detail=f"Dependency Violation: Task #{task_id} cannot transition to '{new_status}' because prerequisite Task #{prereq.task_id} ('{prereq.title}') is '{prereq.status}'."
                )

    task.status = new_status
    if new_status == "completed" and (task.actual_hours == 0 or task.actual_hours is None):
        task.actual_hours = task.estimated_hours

    # Record history (FR-66)
    history = TaskStatusHistory(
        task_id=task.task_id,
        old_status=old_status,
        new_status=new_status,
        changed_by="kanban_user",
        notes=payload.notes or f"Updated status to {new_status}"
    )
    db.add(history)
    db.commit()

    return {"status": "success", "task_id": task_id, "new_status": new_status}
