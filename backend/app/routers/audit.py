"""Audit ledger (CEO only). Verification is ONE database function; the application cannot write to or repair the chain."""
from fastapi import APIRouter, Depends, HTTPException, Query

from backend.app.core.config import settings
from backend.app.core.database import row, rows
from backend.app.core.deps import Ctx, user_db
from backend.app.schemas import TamperRequest

router = APIRouter(prefix="/api/audit", tags=["Audit Ledger"])


@router.get("/logs")
def logs(limit: int = Query(25, ge=1, le=200), offset: int = Query(0, ge=0), table: str | None = None, ctx: Ctx = Depends(user_db("ceo_admin"))):
    data = rows(ctx.db, """SELECT audit_id, table_name, record_id, action, changed_by, changed_at, prev_hash, current_hash
                             FROM audit_log WHERE (:t IS NULL OR table_name = :t) ORDER BY audit_id DESC LIMIT :n OFFSET :o""", t=table, n=limit, o=offset)
    return data


@router.get("/verify-chain")
def verify_chain(ctx: Ctx = Depends(user_db("ceo_admin"))):
    v = row(ctx.db, "SELECT * FROM fn_verify_audit_chain()")
    return {"total_records": v["total_records"], "valid_records": v["valid_records"], "tampered_count": v["tampered_count"],
            "is_chain_healthy": v["is_chain_healthy"], "broken_audit_ids": v["broken_audit_ids"],
            "message": "Hash chain intact: no record has been altered." if v["is_chain_healthy"]
            else f"TAMPERING DETECTED in {v['tampered_count']} record(s): audit_id {v['broken_audit_ids']}"}


def _demo_guard():
    if not settings.DEMO_TOOLS:
        raise HTTPException(403, "Demo tools are disabled (DEMO_TOOLS=false).")


@router.post("/simulate-tamper")
def simulate_tamper(p: TamperRequest, ctx: Ctx = Depends(user_db("ceo_admin"))):
    """DEMO ONLY - edits one ledger row the way a database superuser could, to show that verification catches it."""
    _demo_guard()
    r = row(ctx.db, "SELECT sp_demo_tamper_audit(:id, false) AS result", id=p.audit_id)
    ctx.commit()
    return {"audit_id": p.audit_id, "result": r["result"], "next_step": "Call GET /api/audit/verify-chain - the chain is now broken at this record."}


@router.post("/restore-demo")
def restore_demo(p: TamperRequest, ctx: Ctx = Depends(user_db("ceo_admin"))):
    """DEMO ONLY - undoes simulate-tamper so the demo can be repeated. There is NO general 'repair chain' operation."""
    _demo_guard()
    r = row(ctx.db, "SELECT sp_demo_tamper_audit(:id, true) AS result", id=p.audit_id)
    ctx.commit()
    return {"audit_id": p.audit_id, "result": r["result"]}
