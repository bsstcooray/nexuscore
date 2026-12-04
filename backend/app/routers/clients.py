"""Client management. Duplicate prevention, fuzzy duplicate detection and the atomic merge are database features."""
from typing import Optional

from fastapi import APIRouter, Depends, HTTPException, Query
from sqlalchemy import text

from backend.app.core.database import row, rows, scalar
from backend.app.core.deps import MANAGERS, Ctx, user_db
from backend.app.schemas import ClientCreate, ClientInteractionCreate, ClientMergeRequest, ClientUpdate

router = APIRouter(prefix="/api/clients", tags=["Client Management"])


@router.get("")
def list_clients(page: int = Query(1, ge=1), page_size: int = Query(20, ge=1, le=100), industry: Optional[str] = None,
                 billing_tier: Optional[str] = None, q: Optional[str] = None, include_archived: bool = False,
                 ctx: Ctx = Depends(user_db(*MANAGERS))):
    where = """WHERE (:ind IS NULL OR industry ILIKE '%' || :ind || '%')
                 AND (:tier IS NULL OR billing_tier = CAST(:tier AS client_tier_enum))
                 AND (:q IS NULL OR company_name ILIKE '%' || :q || '%' OR similarity(company_name, :q) > 0.3)
                 AND (:arch OR NOT is_archived)"""
    p = {"ind": industry, "tier": billing_tier, "q": q, "arch": include_archived}
    total = scalar(ctx.db, f"SELECT COUNT(*) FROM client {where}", **p)
    clients = rows(ctx.db, f"""SELECT client_id, company_name, industry, contact_email, contact_phone, billing_tier::text AS billing_tier,
                                      sla_response_hours, is_archived, created_at,
                                      (SELECT COUNT(*) FROM project pr WHERE pr.client_id = client.client_id) AS project_count
                                 FROM client {where} ORDER BY client_id LIMIT :lim OFFSET :off""", **p, lim=page_size, off=(page - 1) * page_size)
    return {"page": page, "page_size": page_size, "total_count": total, "clients": clients}


@router.get("/duplicates/detect")
def detect_duplicates(threshold: float = Query(0.65, ge=0.1, le=1.0), ctx: Ctx = Depends(user_db(*MANAGERS))):
    """pg_trgm similarity on normalised company names (suffixes like Ltd / Pvt / Inc are ignored)."""
    pairs = rows(ctx.db, """SELECT d.similarity_score, a.client_id AS a_id, a.company_name AS a_name, a.industry AS a_ind, a.contact_email AS a_mail,
                                   b.client_id AS b_id, b.company_name AS b_name, b.industry AS b_ind, b.contact_email AS b_mail
                              FROM fn_find_duplicate_clients(:t) d
                              JOIN client a ON a.client_id = d.client_a_id JOIN client b ON b.client_id = d.client_b_id
                             WHERE NOT a.is_archived AND NOT b.is_archived""", t=threshold)
    out = [{"client_a": {"client_id": r["a_id"], "company_name": r["a_name"], "industry": r["a_ind"], "email": r["a_mail"]},
            "client_b": {"client_id": r["b_id"], "company_name": r["b_name"], "industry": r["b_ind"], "email": r["b_mail"]},
            "similarity_score": round(float(r["similarity_score"]) * 100, 1),
            "match_type": "Normalised company-name trigram similarity (pg_trgm)"} for r in pairs]
    return {"total_duplicate_pairs": len(out), "potential_duplicates": out}


@router.get("/{client_id}")
def client_detail(client_id: int, ctx: Ctx = Depends(user_db(*MANAGERS))):
    c = row(ctx.db, """SELECT client_id, company_name, industry, contact_email, contact_phone, billing_tier::text AS billing_tier,
                              sla_response_hours, is_archived, created_at FROM client WHERE client_id = :id""", id=client_id)
    if not c:
        raise HTTPException(404, "Client not found.")
    c["associated_projects"] = rows(ctx.db, """SELECT project_id, code, name, status::text AS status, health_score, budget_allocated
                                                 FROM project WHERE client_id = :id ORDER BY project_id""", id=client_id)
    return c


@router.post("", status_code=201)
def create_client(p: ClientCreate, ctx: Ctx = Depends(user_db(*MANAGERS))):
    """A near-duplicate company name is rejected by trg_client_duplicate_guard (HTTP 409 with the matching client)."""
    cid = scalar(ctx.db, """INSERT INTO client (company_name, industry, contact_email, contact_phone, billing_tier, sla_response_hours)
                            VALUES (:company_name, :industry, :contact_email, :contact_phone, :billing_tier, :sla_response_hours)
                            RETURNING client_id""", **p.model_dump())
    ctx.commit()
    return {"status": "created", "client_id": cid, "company_name": p.company_name}


_FIELDS = {"company_name", "industry", "contact_email", "contact_phone", "billing_tier", "sla_response_hours"}


@router.put("/{client_id}")
def update_client(client_id: int, p: ClientUpdate, ctx: Ctx = Depends(user_db(*MANAGERS))):
    data = {k: v for k, v in p.model_dump(exclude_unset=True).items() if k in _FIELDS}
    if not data:
        raise HTTPException(400, "Nothing to update.")
    sets = ", ".join(f"{k} = :{k}" for k in data)
    n = ctx.db.execute(text(f"UPDATE client SET {sets} WHERE client_id = :id"), {**data, "id": client_id}).rowcount
    if not n:
        raise HTTPException(404, "Client not found.")
    ctx.commit()
    return {"status": "success", "client_id": client_id, "message": "Client updated."}


@router.delete("/{client_id}")
def archive_client(client_id: int, ctx: Ctx = Depends(user_db("ceo_admin"))):
    """Soft delete: the row stays so projects, invoices and the audit trail remain intact."""
    n = ctx.db.execute(text("UPDATE client SET is_archived = true WHERE client_id = :id"), {"id": client_id}).rowcount
    if not n:
        raise HTTPException(404, "Client not found.")
    ctx.commit()
    return {"status": "success", "message": f"Client #{client_id} archived (history preserved)."}


@router.get("/{client_id}/interactions")
def interactions(client_id: int, ctx: Ctx = Depends(user_db(*MANAGERS))):
    return rows(ctx.db, """SELECT interaction_id, interaction_date, interaction_type AS channel, summary AS subject, details AS notes,
                                  sentiment_score, logged_by FROM client_interaction WHERE client_id = :id ORDER BY interaction_date DESC""", id=client_id)


@router.post("/{client_id}/interactions", status_code=201)
def log_interaction(client_id: int, p: ClientInteractionCreate, ctx: Ctx = Depends(user_db(*MANAGERS))):
    iid = scalar(ctx.db, """INSERT INTO client_interaction (client_id, interaction_type, summary, details, sentiment_score, logged_by)
                            VALUES (:c, :ch, :s, :n, :sc, :by) RETURNING interaction_id""",
                 c=client_id, ch=p.channel, s=p.subject, n=p.notes, sc=p.sentiment_score, by=ctx.user["username"])
    ctx.commit()
    return {"status": "created", "interaction_id": iid}


@router.post("/merge")
def merge_clients(p: ClientMergeRequest, ctx: Ctx = Depends(user_db(*MANAGERS))):
    """One atomic stored procedure: re-points projects / interactions / users, logs the merge, deletes the duplicate."""
    r = row(ctx.db, "CALL sp_merge_duplicate_clients(:a, :b, NULL::text)", a=p.primary_client_id, b=p.duplicate_client_id)
    ctx.commit()
    return {"status": "merged", "primary_client_id": p.primary_client_id, "duplicate_client_id": p.duplicate_client_id,
            "message": r["p_result_message"]}
