"""
GitHub integration.  External payloads are NEVER written to BUG directly:
    webhook / sync service  ->  GITHUB_STAGING (raw JSONB)  ->  sp_sync_github_staging()  ->  BUG + GITHUB_REFERENCE
The unauthenticated webhook can only INSERT into staging (that is all the nexus_app role is granted) and must carry a valid HMAC signature.
"""
import hashlib
import hmac
import json

from fastapi import APIRouter, Depends, Header, HTTPException, Request
from sqlalchemy import text
from sqlalchemy.orm import Session

from backend.app.core.config import settings
from backend.app.core.database import row, rows, scalar
from backend.app.core.deps import MANAGERS, Ctx, get_db, user_db

router = APIRouter(prefix="/api/github", tags=["GitHub Integration & Staging"])


def _verify_signature(body: bytes, signature: str | None) -> None:
    if not settings.GITHUB_WEBHOOK_SECRET:
        if settings.IS_PROD:
            raise HTTPException(503, "GITHUB_WEBHOOK_SECRET is not configured.")
        return                                   # development: unsigned webhooks accepted so it can be demoed with curl
    expected = "sha256=" + hmac.new(settings.GITHUB_WEBHOOK_SECRET.encode(), body, hashlib.sha256).hexdigest()
    if not signature or not hmac.compare_digest(expected, signature):
        raise HTTPException(401, "Invalid webhook signature.")


@router.post("/webhook", status_code=202)
async def github_webhook(request: Request, x_hub_signature_256: str | None = Header(None), db: Session = Depends(get_db)):
    body = await request.body()
    _verify_signature(body, x_hub_signature_256)
    try:
        payload = json.loads(body)
        issue = payload["issue"]
        number = int(issue["number"])
    except (ValueError, KeyError, TypeError):
        raise HTTPException(422, "Payload must contain an 'issue' object with a numeric 'number'.")
    issue = {**issue, "repository": payload.get("repository") or issue.get("repository") or {}}

    dup = scalar(db, "SELECT 1 FROM github_staging WHERE issue_number = :n AND staging_status = 'pending' AND raw_payload = CAST(:p AS jsonb) LIMIT 1",
                 n=number, p=json.dumps(issue))
    if dup:
        return {"status": "duplicate_ignored", "issue_number": number}
    run_id = scalar(db, "INSERT INTO sync_run (source, status, items_fetched) VALUES ('github-webhook', 'processing', 1) RETURNING run_id")
    sid = scalar(db, """INSERT INTO github_staging (run_id, issue_number, title, state, raw_payload)
                        VALUES (:r, :n, :t, :s, CAST(:p AS jsonb)) RETURNING staging_id""",
                 r=run_id, n=number, t=str(issue.get("title", ""))[:255], s=str(issue.get("state", "open")).lower(), p=json.dumps(issue))
    db.commit()
    return {"status": "staged", "staging_id": sid, "issue_number": number, "next": "POST /api/github/process-staging (or the sync service) validates and upserts it"}


@router.get("/staging-queue")
def staging_queue(staging_status: str | None = None, ctx: Ctx = Depends(user_db(*MANAGERS))):
    data = rows(ctx.db, """SELECT staging_id, run_id, issue_number, title, state, staging_status::text AS staging_status, validation_error, ingested_at AS received_at,
                                  (SELECT string_agg(l->>'name', ', ') FROM jsonb_array_elements(CASE WHEN jsonb_typeof(raw_payload->'labels') = 'array'
                                                                                                      THEN raw_payload->'labels' ELSE '[]'::jsonb END) l) AS labels
                             FROM github_staging WHERE (:s IS NULL OR staging_status::text = :s) ORDER BY staging_id DESC LIMIT 100""", s=staging_status)
    return {"total": len(data), "pending": sum(1 for d in data if d["staging_status"] == "pending"), "items": data}


@router.post("/process-staging")
def process_staging(ctx: Ctx = Depends(user_db(*MANAGERS))):
    """One stored procedure, one transaction: validate -> map severity/project -> upsert BUG -> link GITHUB_REFERENCE."""
    r = row(ctx.db, "CALL sp_sync_github_staging(NULL::int, NULL::int, NULL::int)")
    ctx.commit()
    return {"status": "processed", "synced": r["p_synced_count"], "rejected": r["p_failed_count"]}


@router.get("/sync-runs")
def sync_runs(ctx: Ctx = Depends(user_db(*MANAGERS))):
    return rows(ctx.db, "SELECT run_id, source, status::text AS status, items_fetched, items_synced, items_failed, started_at, completed_at "
                        "FROM sync_run ORDER BY run_id DESC LIMIT 30")
