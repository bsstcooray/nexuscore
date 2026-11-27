"""
NexusCore Employee & Staff Management Router
Staff directory, competencies/skills, capacity calculation, and user account association.
Implements FR-21, FR-22, FR-23, FR-24, FR-57.
"""

from typing import List, Optional
from fastapi import APIRouter, Depends, HTTPException, Query, status
from sqlalchemy.orm import Session
from sqlalchemy import func
from backend.app.database import get_db
from backend.app.models import Employee, EmployeeSkill, Skill, AppUser, Task
from backend.app.schemas import EmployeeCreate, EmployeeUpdate, EmployeeSkillAssign
from backend.app.security import get_current_user, require_role

router = APIRouter(prefix="/api/employees", tags=["Employee Management"])

@router.get("")
def list_employees(
    department: Optional[str] = None,
    is_active: Optional[bool] = True,
    db: Session = Depends(get_db)
):
    """
    FR-21, FR-22: List employees with designation, department, and active workload hours.
    """
    query = db.query(Employee)
    if is_active is not None:
        query = query.filter(Employee.is_active == is_active)
    if department:
        query = query.filter(Employee.department == department)

    employees = query.all()
    results = []

    for emp in employees:
        # Calculate active task allocated hours
        active_hours = db.query(func.sum(Task.estimated_hours)).filter(
            Task.assigned_to == emp.employee_id,
            Task.status.in_(["todo", "in_progress", "review"])
        ).scalar() or 0.0

        # Associated user account (FR-23, FR-24)
        user_account = db.query(AppUser).filter(AppUser.employee_id == emp.employee_id).first()

        # Certified skills count
        skills = db.query(EmployeeSkill).filter(EmployeeSkill.employee_id == emp.employee_id).all()

        results.append({
            "employee_id": emp.employee_id,
            "full_name": emp.full_name,
            "work_email": emp.work_email,
            "designation": emp.designation,
            "department": emp.department,
            "hourly_rate": float(emp.hourly_rate),
            "weekly_capacity_hours": float(emp.weekly_capacity_hours or 40.0),
            "allocated_hours": float(active_hours),
            "capacity_utilization_pct": round(min(100.0, (float(active_hours) / float(emp.weekly_capacity_hours or 40.0)) * 100.0), 1),
            "is_active": emp.is_active,
            "skills_count": len(skills),
            "system_account": {
                "username": user_account.username if user_account else None,
                "role": user_account.role if user_account else None,
                "is_active": (not user_account.is_locked) if user_account else None
            } if user_account else None
        })

    return results

@router.get("/{employee_id}")
def get_employee_detail(employee_id: int, db: Session = Depends(get_db)):
    """
    FR-22, FR-23: View detailed employee record including skills, projects, and workload.
    """
    emp = db.query(Employee).filter(Employee.employee_id == employee_id).first()
    if not emp:
        raise HTTPException(status_code=404, detail="Employee not found.")

    skills_data = (
        db.query(EmployeeSkill, Skill)
        .join(Skill, EmployeeSkill.skill_id == Skill.skill_id)
        .filter(EmployeeSkill.employee_id == employee_id)
        .all()
    )

    skills_list = [
        {
            "skill_id": s.skill_id,
            "skill_name": s.name,
            "category": s.category,
            "competency_level": es.proficiency_level,
            "years_experience": float(es.years_experience or 1.0)
        }
        for es, s in skills_data
    ]

    active_tasks = db.query(Task).filter(
        Task.assigned_to == employee_id,
        Task.status.in_(["todo", "in_progress", "review"])
    ).all()

    allocated_hours = sum(float(t.estimated_hours) for t in active_tasks)
    capacity = float(emp.weekly_capacity_hours or 40.0)

    user_acc = db.query(AppUser).filter(AppUser.employee_id == employee_id).first()

    return {
        "employee_id": emp.employee_id,
        "full_name": emp.full_name,
        "work_email": emp.work_email,
        "designation": emp.designation,
        "department": emp.department,
        "hourly_rate": float(emp.hourly_rate),
        "weekly_capacity_hours": capacity,
        "allocated_hours": allocated_hours,
        "available_hours": max(0.0, capacity - allocated_hours),
        "is_active": emp.is_active,
        "skills": skills_list,
        "active_tasks_count": len(active_tasks),
        "user_account": {
            "username": user_acc.username,
            "role": user_acc.role,
            "mfa_enabled": user_acc.mfa_enabled
        } if user_acc else None
    }

@router.post("", status_code=status.HTTP_201_CREATED)
def create_employee(
    payload: EmployeeCreate,
    current_user: Optional[dict] = Depends(require_role(["ceo_admin", "project_manager"])),
    db: Session = Depends(get_db)
):
    """
    FR-21: Create a new employee record.
    """
    existing = db.query(Employee).filter(Employee.work_email == payload.work_email).first()
    if existing:
        raise HTTPException(status_code=400, detail=f"Employee email '{payload.work_email}' already registered.")

    emp = Employee(
        full_name=payload.full_name,
        work_email=payload.work_email,
        designation=payload.designation,
        department=payload.department,
        hourly_rate=payload.hourly_rate,
        weekly_capacity_hours=payload.weekly_capacity_hours,
        is_active=True
    )
    db.add(emp)
    db.commit()
    db.refresh(emp)

    return {"status": "created", "employee_id": emp.employee_id, "name": emp.full_name}

@router.put("/{employee_id}")
def update_employee(
    employee_id: int,
    payload: EmployeeUpdate,
    current_user: Optional[dict] = Depends(require_role(["ceo_admin", "project_manager"])),
    db: Session = Depends(get_db)
):
    """
    FR-21, FR-24: Update employee details and active status.
    """
    emp = db.query(Employee).filter(Employee.employee_id == employee_id).first()
    if not emp:
        raise HTTPException(status_code=404, detail="Employee not found.")

    for field, val in payload.model_dump(exclude_unset=True).items():
        setattr(emp, field, val)

    db.commit()
    return {"status": "success", "employee_id": employee_id, "message": "Employee updated successfully."}

@router.post("/{employee_id}/skills")
def assign_employee_skill(
    employee_id: int,
    payload: EmployeeSkillAssign,
    current_user: Optional[dict] = Depends(require_role(["ceo_admin", "project_manager"])),
    db: Session = Depends(get_db)
):
    """
    FR-22: Store and update technical competencies and skill levels for an employee.
    """
    emp = db.query(Employee).filter(Employee.employee_id == employee_id).first()
    if not emp:
        raise HTTPException(status_code=404, detail="Employee not found.")

    skill = db.query(Skill).filter(Skill.skill_id == payload.skill_id).first()
    if not skill:
        raise HTTPException(status_code=404, detail="Skill not found.")

    emp_skill = db.query(EmployeeSkill).filter(
        EmployeeSkill.employee_id == employee_id,
        EmployeeSkill.skill_id == payload.skill_id
    ).first()

    if emp_skill:
        emp_skill.proficiency_level = payload.competency_level
        emp_skill.years_experience = payload.years_experience
    else:
        emp_skill = EmployeeSkill(
            employee_id=employee_id,
            skill_id=payload.skill_id,
            proficiency_level=payload.competency_level,
            years_experience=payload.years_experience
        )
        db.add(emp_skill)

    db.commit()
    return {"status": "success", "employee_id": employee_id, "skill_id": payload.skill_id}

@router.get("/{employee_id}/workload")
def get_employee_workload(employee_id: int, db: Session = Depends(get_db)):
    """
    FR-31, FR-57: Real-time calculation of developer workload vs weekly limit.
    """
    emp = db.query(Employee).filter(Employee.employee_id == employee_id).first()
    if not emp:
        raise HTTPException(status_code=404, detail="Employee not found.")

    tasks = db.query(Task).filter(
        Task.assigned_to == employee_id,
        Task.status.in_(["todo", "in_progress", "review"])
    ).all()

    total_allocated = sum(float(t.estimated_hours) for t in tasks)
    cap = float(emp.weekly_capacity_hours or 40.0)

    return {
        "employee_id": emp.employee_id,
        "name": emp.full_name,
        "weekly_capacity_hours": cap,
        "allocated_hours": total_allocated,
        "remaining_capacity_hours": max(0.0, cap - total_allocated),
        "is_overloaded": total_allocated > cap,
        "active_tasks_count": len(tasks),
        "tasks": [
            {"task_id": t.task_id, "title": t.title, "priority": t.priority, "status": t.status, "estimated_hours": float(t.estimated_hours)}
            for t in tasks
        ]
    }
