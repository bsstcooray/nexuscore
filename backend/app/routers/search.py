"""Unified search. Substring matching and fuzzy matching both use the trigram GIN indexes (06_indexes.sql)."""
from typing import Optional

from fastapi import APIRouter, Depends, Query

from backend.app.core.database import rows
from backend.app.core.deps import MANAGERS, STAFF, Ctx, user_db

router = APIRouter(prefix="/api/search", tags=["Search & Data Retrieval"])


@router.get("")
def unified_search(q: str = Query("", max_length=100), entity: str = "all", status: Optional[str] = None, priority: Optional[str] = None,
                   department: Optional[str] = None, fuzzy: bool = False, page: int = Query(1, ge=1),
                   page_size: int = Query(10, ge=1, le=50), ctx: Ctx = Depends(user_db(*STAFF))):
    term = q.strip()
    role = ctx.user["role"]
    results: list[dict] = []
    like = f"%{term}%"
    cond = lambda col: (f"({col} ILIKE :like OR word_similarity(:term, {col}) > 0.45)" if fuzzy else f"{col} ILIKE :like")
    p = {"like": like, "term": term}
    empty = not term

    if entity in ("all", "clients") and role in MANAGERS:
        for r in rows(ctx.db, f"""SELECT client_id AS id, company_name AS title, 'Industry: ' || industry || ' | Tier: ' || billing_tier AS subtitle,
                                         CASE WHEN is_archived THEN 'archived' ELSE 'active' END AS status, created_at AS date,
                                         similarity(company_name, :term) AS score
                                    FROM client WHERE {'TRUE' if empty else cond('company_name') + ' OR industry ILIKE :like'} ORDER BY score DESC NULLS LAST LIMIT 50""", **p):
            results.append({"entity_type": "client", **r, "detail_url": f"/api/clients/{r['id']}"})
    if entity in ("all", "projects"):
        for r in rows(ctx.db, f"""SELECT project_id AS id, '[' || code || '] ' || name AS title, 'Health: ' || health_score || '% | Risk: ' || risk_level AS subtitle,
                                         status::text AS status, start_date AS date, similarity(name, :term) AS score
                                    FROM project WHERE (:st IS NULL OR status = CAST(:st AS project_status_enum))
                                     AND ({'TRUE' if empty else cond('name') + ' OR code ILIKE :like'}) ORDER BY score DESC NULLS LAST LIMIT 50""", **p, st=status):
            results.append({"entity_type": "project", **r, "detail_url": f"/api/projects/{r['id']}"})
    if entity in ("all", "employees"):
        for r in rows(ctx.db, f"""SELECT employee_id AS id, full_name AS title, designation || ' (' || department || ')' AS subtitle,
                                         CASE WHEN is_active THEN 'active' ELSE 'inactive' END AS status, NULL::timestamptz AS date,
                                         similarity(full_name, :term) AS score
                                    FROM employee WHERE (:dep IS NULL OR department = :dep)
                                     AND ({'TRUE' if empty else cond('full_name') + ' OR designation ILIKE :like'}) ORDER BY score DESC NULLS LAST LIMIT 50""", **p, dep=department):
            results.append({"entity_type": "employee", **r, "detail_url": f"/api/employees/{r['id']}"})
    if entity in ("all", "tasks"):
        for r in rows(ctx.db, f"""SELECT task_id AS id, 'Task #' || task_id || ': ' || title AS title, 'Priority: ' || priority || ' | Est: ' || estimated_hours || 'h' AS subtitle,
                                         status::text AS status, deadline AS date, similarity(title, :term) AS score
                                    FROM task WHERE (:st IS NULL OR status = CAST(:st AS task_status_enum)) AND (:pr IS NULL OR priority = CAST(:pr AS task_priority_enum))
                                     AND ({'TRUE' if empty else cond('title')}) ORDER BY score DESC NULLS LAST LIMIT 50""", **p, st=status, pr=priority):
            results.append({"entity_type": "task", **r, "detail_url": f"/api/projects/tasks/{r['id']}"})
    if entity in ("all", "bugs"):
        for r in rows(ctx.db, f"""SELECT bug_id AS id, 'Bug #' || bug_id || ': ' || title AS title, 'Severity: ' || severity AS subtitle,
                                         status::text AS status, created_at AS date, similarity(title, :term) AS score
                                    FROM bug WHERE (:st IS NULL OR status = CAST(:st AS bug_status_enum)) AND (:pr IS NULL OR severity = CAST(:pr AS bug_severity_enum))
                                     AND ({'TRUE' if empty else cond('title')}) ORDER BY score DESC NULLS LAST LIMIT 50""", **p, st=status, pr=priority):
            results.append({"entity_type": "bug", **r, "detail_url": f"/api/bugs/{r['id']}"})

    results.sort(key=lambda x: -(float(x.pop("score", 0) or 0)))
    total = len(results)
    start = (page - 1) * page_size
    return {"query": term, "total_results": total, "page": page, "page_size": page_size, "results": results[start:start + page_size]}
