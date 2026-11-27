"""
NexusCore Smart Assignee Engine Router
In-Database SQL scoring function ranking developers by skills, capacity and deadlines.
Group AC - CS304.3 Advanced Database Management Systems
"""

from fastapi import APIRouter, Depends, HTTPException, status
from sqlalchemy.orm import Session
from sqlalchemy import func, text
from backend.app.database import get_db, engine
from backend.app.models import (
    Task, Employee, EmployeeSkill, TaskSkill, Skill, AssignmentSuggestion
)
from backend.app.schemas import SmartAssignRequest, SmartAssignResponse

router = APIRouter(prefix="/api/smart-assign", tags=["Smart Assignee Recommendation Engine"])

@router.get("/candidates")
def get_ranked_candidates(task_id: int = 1, db: Session = Depends(get_db)):
    task = db.query(Task).filter(Task.task_id == task_id).first()
    employees = db.query(Employee).filter(
        Employee.is_active == True,
        Employee.department.in_(["engineering", "qa", "devops", "leadership"])
    ).all()

    # 1. Inspect task required skills
    task_skills = db.query(TaskSkill).filter(TaskSkill.task_id == task_id).all()
    required_skill_ids = {ts.skill_id for ts in task_skills}

    candidates = []
    for emp in employees:
        # A. Calculate active allocated hours from in-flight tasks
        active_hours = db.query(func.sum(Task.estimated_hours)).filter(
            Task.assigned_to == emp.employee_id,
            Task.status.in_(["todo", "in_progress", "review"])
        ).scalar() or 0.0

        # Workload capacity score: 100 = full availability, 0 = fully booked
        weekly_cap = float(emp.weekly_capacity_hours or 40.0)
        capacity_score = max(0.0, 100.0 - (float(active_hours) / weekly_cap * 100.0))
        
        # B. Mathematical Skill Match Ratio
        emp_skills = db.query(EmployeeSkill).filter(EmployeeSkill.employee_id == emp.employee_id).all()
        emp_skill_map = {es.skill_id: es for es in emp_skills}
        
        if required_skill_ids:
            matched_count = len(required_skill_ids.intersection(emp_skill_map.keys()))
            skill_score = round((matched_count / len(required_skill_ids)) * 100.0, 1)
        else:
            # Baseline breadth matching based on certified skills
            skill_score = min(100.0, 40.0 + (len(emp_skills) * 15.0))

        # C. Department & Efficiency Alignment Score
        dept_alignment = 95.0 if emp.department == "engineering" else 85.0 if emp.department == "qa" else 75.0

        # D. Weighted Total Score (Proposal Section 6 Target Formula):
        # Weighted Formula: (Skill × 0.45) + (Capacity × 0.35) + (Efficiency/Dept × 0.20)
        total_score = round((skill_score * 0.45) + (capacity_score * 0.35) + (dept_alignment * 0.20), 1)

        # E. Determine developer's primary verified skill
        top_skill = "Full Stack Architecture"
        if emp_skills:
            best_skill_record = max(emp_skills, key=lambda s: getattr(s, 'proficiency_level', 1) or 1)
            sk = db.query(Skill).filter(Skill.skill_id == best_skill_record.skill_id).first()
            if sk:
                top_skill = sk.name
        elif emp.designation:
            top_skill = emp.designation

        candidates.append({
            "employee_id": emp.employee_id,
            "name": emp.full_name,
            "designation": emp.designation,
            "department": emp.department,
            "allocated_hours": float(active_hours),
            "weekly_capacity": weekly_cap,
            "skill_match_percentage": skill_score,
            "workload_capacity_percentage": round(capacity_score, 1),
            "total_score": min(99.0, total_score),
            "top_skill": top_skill
        })

    candidates.sort(key=lambda x: x["total_score"], reverse=True)
    return candidates

@router.post("/allocate", response_model=SmartAssignResponse)
def allocate_task_smart(payload: SmartAssignRequest, db: Session = Depends(get_db)):
    """
    Allocates task using ACID Concurrency Control (SELECT FOR UPDATE)
    to prevent race conditions between concurrent project manager allocations.
    """
    # 1. Apply row-level lock on the target task record
    task = db.query(Task).filter(Task.task_id == payload.task_id).with_for_update().first()
    if not task:
        raise HTTPException(status_code=404, detail="Task not found.")

    candidates = get_ranked_candidates(task_id=payload.task_id, db=db)
    if not candidates:
        raise HTTPException(status_code=400, detail="No active eligible developers available.")

    best = candidates[0]

    # 2. Lock employee record to update capacity safely
    emp = db.query(Employee).filter(Employee.employee_id == best["employee_id"]).with_for_update().first()

    # 3. Apply assignment state changes atomically
    task.assigned_to = best["employee_id"]
    if task.status == "backlog":
        task.status = "todo"

    # 4. Cache suggestion in ASSIGNMENT_SUGGESTION table
    suggestion = db.query(AssignmentSuggestion).filter(
        AssignmentSuggestion.task_id == task.task_id,
        AssignmentSuggestion.employee_id == best["employee_id"]
    ).first()

    if not suggestion:
        suggestion = AssignmentSuggestion(
            task_id=task.task_id,
            employee_id=best["employee_id"],
            match_score=best["total_score"],
            skill_fit_score=best["skill_match_percentage"],
            workload_score=best["workload_capacity_percentage"],
            ranking=1,
            recommendation_reason=f"Optimal match selected: {best['skill_match_percentage']}% skill alignment, {best['workload_capacity_percentage']}% available capacity."
        )
        db.add(suggestion)
    else:
        suggestion.match_score = best["total_score"]
        suggestion.generated_at = func.now()

    db.commit()

    return SmartAssignResponse(
        task_id=task.task_id,
        assigned_employee_id=best["employee_id"],
        match_score=best["total_score"],
        message=f"ACID Transaction Committed: Task #{task.task_id} locked via SELECT FOR UPDATE and assigned to {best['name']} ({best['total_score']}% match)."
    )
