"""
NexusCore Unified Search & Data Retrieval Router
Multi-entity search, filtering, sorting, pagination, full-text matching, and trigram fuzzy matching.
Implements FR-49, FR-50, FR-51, FR-52, FR-53, FR-54.
"""

from typing import List, Optional, Dict, Any
from difflib import SequenceMatcher
from fastapi import APIRouter, Depends, Query
from sqlalchemy.orm import Session
from sqlalchemy import or_
from backend.app.database import get_db
from backend.app.models import Client, Project, Employee, Task, Bug

router = APIRouter(prefix="/api/search", tags=["Search & Data Retrieval"])

@router.get("")
def unified_search(
    q: str = Query("", description="Search term for full-text / pattern matching"),
    entity: str = Query("all", description="Entity type: all, clients, projects, employees, tasks, bugs"),
    status: Optional[str] = Query(None, description="Filter by status (FR-50)"),
    priority: Optional[str] = Query(None, description="Filter by priority (FR-50)"),
    department: Optional[str] = Query(None, description="Filter by department (FR-50)"),
    sort_by: str = Query("relevance", description="Sort field: relevance, name, date, priority (FR-51)"),
    page: int = Query(1, ge=1, description="Page number (FR-52)"),
    page_size: int = Query(10, ge=1, le=50, description="Items per page (FR-52)"),
    fuzzy: bool = Query(False, description="Enable fuzzy similarity matching (FR-54)"),
    db: Session = Depends(get_db)
):
    """
    FR-49: Search across clients, projects, employees, tasks, and bugs.
    FR-50: Multi-field filtering.
    FR-51: Sorting results.
    FR-52: Pagination.
    FR-53: Full-text search matching titles, descriptions, and names.
    FR-54: Fuzzy matching using similarity ratios.
    """
    term = q.strip().lower()
    results: List[Dict[str, Any]] = []

    # 1. Search Clients
    if entity in ("all", "clients"):
        cq = db.query(Client)
        if term:
            if not fuzzy:
                cq = cq.filter(or_(
                    Client.company_name.ilike(f"%{term}%"),
                    Client.industry.ilike(f"%{term}%"),
                    Client.contact_email.ilike(f"%{term}%")
                ))
            else:
                all_clients = cq.all()
                matched_clients = []
                for c in all_clients:
                    ratio = max(
                        SequenceMatcher(None, term, c.company_name.lower()).ratio(),
                        SequenceMatcher(None, term, (c.industry or "").lower()).ratio()
                    )
                    if ratio >= 0.45 or term in c.company_name.lower():
                        matched_clients.append((c, ratio))
                all_clients = [c for c, _ in sorted(matched_clients, key=lambda x: x[1], reverse=True)]
                cq = None
        
        client_list = cq.all() if cq is not None else all_clients
        for c in client_list:
            results.append({
                "entity_type": "client",
                "id": c.client_id,
                "title": c.company_name,
                "subtitle": f"Industry: {c.industry} | Tier: {c.billing_tier}",
                "status": "active",
                "date": c.created_at.isoformat() if c.created_at else None,
                "detail_url": f"/api/clients/{c.client_id}"
            })

    # 2. Search Projects
    if entity in ("all", "projects"):
        pq = db.query(Project)
        if status:
            pq = pq.filter(Project.status == status)
        if term:
            pq = pq.filter(or_(
                Project.name.ilike(f"%{term}%"),
                Project.code.ilike(f"%{term}%"),
                Project.description.ilike(f"%{term}%")
            ))
        for p in pq.all():
            results.append({
                "entity_type": "project",
                "id": p.project_id,
                "title": f"[{p.code}] {p.name}",
                "subtitle": f"Health: {p.health_score}% | Risk: {p.risk_level}",
                "status": p.status,
                "date": p.start_date.isoformat() if p.start_date else None,
                "detail_url": f"/api/projects/{p.project_id}"
            })

    # 3. Search Employees
    if entity in ("all", "employees"):
        eq = db.query(Employee).filter(Employee.is_active == True)
        if department:
            eq = eq.filter(Employee.department == department)
        if term:
            eq = eq.filter(or_(
                Employee.full_name.ilike(f"%{term}%"),
                Employee.designation.ilike(f"%{term}%"),
                Employee.department.ilike(f"%{term}%")
            ))
        for e in eq.all():
            results.append({
                "entity_type": "employee",
                "id": e.employee_id,
                "title": e.full_name,
                "subtitle": f"{e.designation} ({e.department})",
                "status": "active" if e.is_active else "inactive",
                "date": None,
                "detail_url": f"/api/employees/{e.employee_id}"
            })

    # 4. Search Tasks
    if entity in ("all", "tasks"):
        tq = db.query(Task)
        if status:
            tq = tq.filter(Task.status == status)
        if priority:
            tq = tq.filter(Task.priority == priority)
        if term:
            tq = tq.filter(or_(
                Task.title.ilike(f"%{term}%"),
                Task.description.ilike(f"%{term}%")
            ))
        for t in tq.all():
            results.append({
                "entity_type": "task",
                "id": t.task_id,
                "title": f"Task #{t.task_id}: {t.title}",
                "subtitle": f"Priority: {t.priority} | Est: {t.estimated_hours}h",
                "status": t.status,
                "date": t.deadline.isoformat() if t.deadline else None,
                "detail_url": f"/api/projects/tasks/{t.task_id}"
            })

    # 5. Search Bugs
    if entity in ("all", "bugs"):
        bq = db.query(Bug)
        if status:
            bq = bq.filter(Bug.status == status)
        if priority:  # Maps to severity
            bq = bq.filter(Bug.severity == priority)
        if term:
            bq = bq.filter(or_(
                Bug.title.ilike(f"%{term}%"),
                Bug.steps_to_reproduce.ilike(f"%{term}%")
            ))
        for b in bq.all():
            results.append({
                "entity_type": "bug",
                "id": b.bug_id,
                "title": f"Bug #{b.bug_id}: {b.title}",
                "subtitle": f"Severity: {b.severity} | Issue #{b.github_issue_id or 'Local'}",
                "status": b.status,
                "date": b.created_at.isoformat() if b.created_at else None,
                "detail_url": f"/api/bugs/{b.bug_id}"
            })

    # Sorting (FR-51)
    if sort_by == "name":
        results.sort(key=lambda x: x["title"].lower())
    elif sort_by == "date":
        results.sort(key=lambda x: x["date"] or "", reverse=True)
    elif sort_by == "priority":
        prio_order = {"critical": 0, "high": 1, "medium": 2, "low": 3}
        results.sort(key=lambda x: prio_order.get(x.get("subtitle", "").split("Priority: ")[-1].split(" ")[0].lower(), 4))

    # Pagination (FR-52)
    total_matches = len(results)
    start_idx = (page - 1) * page_size
    end_idx = start_idx + page_size
    paginated_results = results[start_idx:end_idx]

    return {
        "query": q,
        "entity": entity,
        "page": page,
        "page_size": page_size,
        "total_results": total_matches,
        "total_pages": (total_matches + page_size - 1) // page_size if total_matches > 0 else 1,
        "results": paginated_results
    }
