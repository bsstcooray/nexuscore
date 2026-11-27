"""
NexusCore Bug & Defect Management Router
Defect reporting, severity tracking, reproduction steps, assignee allocation, and task/project linking.
Implements FR-33, FR-34, FR-35, FR-36, FR-37, FR-38, FR-39.
"""

from datetime import datetime, timezone
from typing import List, Optional
from fastapi import APIRouter, Depends, HTTPException, Query, status
from sqlalchemy.orm import Session
from backend.app.database import get_db
from backend.app.models import Bug, Project, Task, Employee
from backend.app.schemas import BugCreate, BugUpdate
from backend.app.security import get_current_user

router = APIRouter(prefix="/api/bugs", tags=["Bug & Defect Management"])

@router.get("")
def list_bugs(
    project_id: Optional[int] = None,
    severity: Optional[str] = None,
    status: Optional[str] = None,
    assigned_to: Optional[int] = None,
    page: int = Query(1, ge=1),
    page_size: int = Query(20, ge=1, le=100),
    db: Session = Depends(get_db)
):
    """
    FR-34, FR-37, FR-39, FR-50, FR-52: List bugs with multi-column filtering and pagination.
    """
    query = db.query(Bug)
    if project_id:
        query = query.filter(Bug.project_id == project_id)
    if severity:
        query = query.filter(Bug.severity == severity)
    if status:
        query = query.filter(Bug.status == status)
    if assigned_to:
        query = query.filter(Bug.assigned_to == assigned_to)

    total_count = query.count()
    bugs = query.order_by(Bug.bug_id.desc()).offset((page - 1) * page_size).limit(page_size).all()

    results = []
    for b in bugs:
        results.append({
            "bug_id": b.bug_id,
            "project_id": b.project_id,
            "project_name": b.project.name if b.project else "Unknown Project",
            "task_id": b.task_id,
            "title": b.title,
            "severity": b.severity,
            "status": b.status,
            "steps_to_reproduce": b.steps_to_reproduce,
            "resolution_notes": b.resolution_notes,
            "assigned_to": b.assigned_to,
            "assignee_name": b.assignee.full_name if b.assignee else "Unassigned",
            "github_issue_id": b.github_issue_id,
            "reported_by": b.reported_by,
            "created_at": b.created_at.isoformat() if b.created_at else None,
            "resolved_at": b.resolved_at.isoformat() if b.resolved_at else None
        })

    return {
        "page": page,
        "page_size": page_size,
        "total_count": total_count,
        "bugs": results
    }

@router.get("/{bug_id}")
def get_bug_detail(bug_id: int, db: Session = Depends(get_db)):
    """
    FR-34, FR-38: View detailed bug record with steps to reproduce and linked project/task.
    """
    b = db.query(Bug).filter(Bug.bug_id == bug_id).first()
    if not b:
        raise HTTPException(status_code=404, detail="Bug not found.")

    return {
        "bug_id": b.bug_id,
        "project_id": b.project_id,
        "project_name": b.project.name if b.project else None,
        "task_id": b.task_id,
        "task_title": b.task.title if b.task else None,
        "title": b.title,
        "severity": b.severity,
        "status": b.status,
        "steps_to_reproduce": b.steps_to_reproduce,
        "assigned_to": b.assigned_to,
        "assignee_name": b.assignee.full_name if b.assignee else "Unassigned",
        "github_issue_id": b.github_issue_id,
        "reported_by": b.reported_by,
        "created_at": b.created_at.isoformat() if b.created_at else None,
        "resolved_at": b.resolved_at.isoformat() if b.resolved_at else None
    }

@router.post("", status_code=status.HTTP_201_CREATED)
def report_bug(
    payload: BugCreate,
    current_user: Optional[dict] = Depends(get_current_user),
    db: Session = Depends(get_db)
):
    """
    FR-33, FR-37, FR-38, FR-39: Report a new bug with severity, reproduction steps, and project/task link.
    """
    project = db.query(Project).filter(Project.project_id == payload.project_id).first()
    if not project:
        raise HTTPException(status_code=404, detail="Project not found.")

    if payload.task_id:
        task = db.query(Task).filter(Task.task_id == payload.task_id).first()
        if not task:
            raise HTTPException(status_code=404, detail="Linked task not found.")

    if payload.assigned_to:
        emp = db.query(Employee).filter(Employee.employee_id == payload.assigned_to).first()
        if not emp:
            raise HTTPException(status_code=404, detail="Assigned developer not found.")

    valid_severities = ["low", "medium", "high", "critical"]
    if payload.severity.lower() not in valid_severities:
        raise HTTPException(status_code=400, detail=f"Invalid severity. Allowed: {valid_severities}")

    reporter = current_user.get("username") if current_user else "qa_engineer"

    bug = Bug(
        project_id=payload.project_id,
        task_id=payload.task_id,
        title=payload.title,
        severity=payload.severity.lower(),
        status=payload.status or "reported",
        steps_to_reproduce=payload.steps_to_reproduce,
        assigned_to=payload.assigned_to,
        github_issue_id=payload.github_issue_id,
        reported_by=reporter
    )
    db.add(bug)
    db.commit()
    db.refresh(bug)

    return {"status": "created", "bug_id": bug.bug_id, "title": bug.title}

@router.put("/{bug_id}")
def update_bug(
    bug_id: int,
    payload: BugUpdate,
    db: Session = Depends(get_db)
):
    """
    FR-35, FR-36, FR-38: Update bug information, assign to developer, update severity/resolution status.
    """
    bug = db.query(Bug).filter(Bug.bug_id == bug_id).first()
    if not bug:
        raise HTTPException(status_code=404, detail="Bug not found.")

    if payload.assigned_to is not None:
        emp = db.query(Employee).filter(Employee.employee_id == payload.assigned_to).first()
        if not emp:
            raise HTTPException(status_code=404, detail="Assigned developer not found.")
        bug.assigned_to = payload.assigned_to

    if payload.task_id is not None:
        bug.task_id = payload.task_id

    if payload.title:
        bug.title = payload.title
    if payload.severity:
        bug.severity = payload.severity.lower()
    if payload.steps_to_reproduce:
        bug.steps_to_reproduce = payload.steps_to_reproduce

    if payload.status:
        bug.status = payload.status
        if payload.status in ("resolved", "closed") and not bug.resolved_at:
            bug.resolved_at = datetime.now(timezone.utc)

    db.commit()
    return {"status": "success", "bug_id": bug_id, "status": bug.status}
