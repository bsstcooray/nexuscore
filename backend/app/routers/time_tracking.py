"""
NexusCore Time Tracking Router
Task work duration logs, billable vs non-billable metrics, and project hour rollups.
Implements FR-40, FR-41, FR-42.
"""

from datetime import datetime, date, timezone
from typing import List, Optional
from fastapi import APIRouter, Depends, HTTPException, Query, status
from sqlalchemy.orm import Session
from sqlalchemy import func
from backend.app.database import get_db
from backend.app.models import TimeLog, Task, Employee, Project
from backend.app.schemas import TimeLogCreate
from backend.app.security import get_current_user

router = APIRouter(prefix="/api/time-logs", tags=["Time Tracking"])

@router.get("")
def list_time_logs(
    employee_id: Optional[int] = None,
    task_id: Optional[int] = None,
    project_id: Optional[int] = None,
    is_billable: Optional[bool] = None,
    start_date: Optional[date] = None,
    end_date: Optional[date] = None,
    page: int = Query(1, ge=1),
    page_size: int = Query(25, ge=1, le=100),
    db: Session = Depends(get_db)
):
    """
    FR-42, FR-50, FR-52: View recorded work hours with multi-parameter filtering and pagination.
    """
    query = db.query(TimeLog)

    if employee_id:
        query = query.filter(TimeLog.employee_id == employee_id)
    if task_id:
        query = query.filter(TimeLog.task_id == task_id)
    if is_billable is not None:
        query = query.filter(TimeLog.is_billable == is_billable)
    if start_date:
        query = query.filter(TimeLog.logged_date >= start_date)
    if end_date:
        query = query.filter(TimeLog.logged_date <= end_date)
    if project_id:
        query = query.join(Task, TimeLog.task_id == Task.task_id).filter(Task.project_id == project_id)

    total_count = query.count()
    logs = query.order_by(TimeLog.logged_date.desc(), TimeLog.log_id.desc()).offset((page - 1) * page_size).limit(page_size).all()

    results = []
    for l in logs:
        results.append({
            "log_id": l.log_id,
            "task_id": l.task_id,
            "task_title": l.task.title if l.task else None,
            "project_name": l.task.project.name if l.task and l.task.project else None,
            "employee_id": l.employee_id,
            "employee_name": l.employee.full_name if l.employee else None,
            "log_date": l.logged_date.isoformat() if l.logged_date else None,
            "hours_spent": float(l.hours_spent),
            "description": l.work_summary,
            "is_billable": l.is_billable,
            "logged_at": l.created_at.isoformat() if l.created_at else None
        })

    return {
        "page": page,
        "page_size": page_size,
        "total_count": total_count,
        "time_logs": results
    }

@router.post("", status_code=status.HTTP_201_CREATED)
def record_time_log(
    payload: TimeLogCreate,
    current_user: Optional[dict] = Depends(get_current_user),
    db: Session = Depends(get_db)
):
    """
    FR-40, FR-41: Record hours spent working on a task.
    Updates task actual_hours automatically.
    """
    task = db.query(Task).filter(Task.task_id == payload.task_id).first()
    if not task:
        raise HTTPException(status_code=404, detail="Task not found.")

    emp = db.query(Employee).filter(Employee.employee_id == payload.employee_id).first()
    if not emp:
        raise HTTPException(status_code=404, detail="Employee not found.")

    if payload.hours_spent <= 0:
        raise HTTPException(status_code=400, detail="Hours spent must be greater than zero.")

    log_entry = TimeLog(
        task_id=payload.task_id,
        employee_id=payload.employee_id,
        logged_date=payload.log_date or datetime.now().date(),
        hours_spent=payload.hours_spent,
        work_summary=payload.description or f"Development progress on task #{payload.task_id}",
        is_billable=payload.is_billable
    )
    db.add(log_entry)

    # Increment task actual hours
    task.actual_hours = float(task.actual_hours or 0.0) + float(payload.hours_spent)

    db.commit()
    db.refresh(log_entry)

    return {
        "status": "created",
        "log_id": log_entry.log_id,
        "hours_logged": float(log_entry.hours_spent),
        "task_total_actual_hours": float(task.actual_hours)
    }

@router.get("/summary")
def get_time_summary(
    project_id: Optional[int] = None,
    employee_id: Optional[int] = None,
    db: Session = Depends(get_db)
):
    """
    FR-42: Aggregated summary of recorded work hours (billable vs non-billable).
    """
    query = db.query(TimeLog)
    if employee_id:
        query = query.filter(TimeLog.employee_id == employee_id)
    if project_id:
        query = query.join(Task, TimeLog.task_id == Task.task_id).filter(Task.project_id == project_id)

    total_hours = query.with_entities(func.sum(TimeLog.hours_spent)).scalar() or 0.0
    billable_hours = query.filter(TimeLog.is_billable == True).with_entities(func.sum(TimeLog.hours_spent)).scalar() or 0.0
    non_billable_hours = float(total_hours) - float(billable_hours)

    return {
        "total_hours": round(float(total_hours), 2),
        "billable_hours": round(float(billable_hours), 2),
        "non_billable_hours": round(float(non_billable_hours), 2),
        "billable_percentage": round((float(billable_hours) / float(total_hours) * 100.0) if total_hours > 0 else 0.0, 1)
    }
