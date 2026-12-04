"""Gemini AI assistant endpoints. The API key lives on the server only; every interaction is logged."""
from fastapi import APIRouter, Depends
from pydantic import BaseModel
from sqlalchemy import text

from backend.app.core.database import rows
from backend.app.core.deps import STAFF, Ctx, user_db
from backend.app.schemas import GeminiQueryRequest
from backend.app.services import gemini

router = APIRouter(prefix="/api/gemini", tags=["Gemini AI Assistant"])


def _log(ctx: Ctx, prompt: str, res: dict) -> None:
    ctx.db.execute(text("""INSERT INTO ai_interaction_log (user_id, prompt_text, generated_sql, response_summary, latency_ms, tokens_used, model_version, status)
                           VALUES (:u, :p, :sql, :sum, :lat, :tok, :m, :st)"""),
                   {"u": ctx.user["user_id"], "p": prompt, "sql": res.get("generated_sql"), "sum": (res.get("response_summary") or "")[:4000] or "-",
                    "lat": res["latency_ms"], "tok": res["tokens_used"], "m": res["model_version"][:50], "st": res["status"]})
    ctx.commit()


@router.post("/query")
def query(p: GeminiQueryRequest, ctx: Ctx = Depends(user_db(*STAFF))):
    res = gemini.ask(p.prompt)
    _log(ctx, p.prompt, res)
    return {"prompt": p.prompt, **res}


class SprintReq(BaseModel):
    project_code: str | None = None


@router.post("/sprint-summary")
def sprint_summary(p: SprintReq, ctx: Ctx = Depends(user_db(*STAFF))):
    res = gemini.sprint_summary(p.project_code)
    _log(ctx, f"sprint summary {p.project_code or '(all projects)'}", {"generated_sql": None, "response_summary": res["summary"], "latency_ms": res["latency_ms"],
                                                                      "tokens_used": res["tokens_used"], "model_version": "gemini" if res["mode"] == "gemini" else "demo-mode", "status": "success"})
    return res


@router.get("/logs")
def logs(limit: int = 15, ctx: Ctx = Depends(user_db(*STAFF))):
    """The CEO sees every interaction; everybody else only their own (Row-Level Security on AI_INTERACTION_LOG)."""
    return rows(ctx.db, """SELECT interaction_id AS id, prompt_text AS prompt, generated_sql, response_summary AS response, latency_ms, tokens_used AS tokens,
                                  model_version, status, created_at FROM ai_interaction_log ORDER BY interaction_id DESC LIMIT :n""", n=min(limit, 100))


@router.get("/status")
def status(ctx: Ctx = Depends(user_db(*STAFF))):
    from backend.app.core.config import settings
    return {"mode": "gemini" if settings.GEMINI_API_KEY else "demo", "model": settings.GEMINI_MODEL if settings.GEMINI_API_KEY else None,
            "views": gemini.load_schema().splitlines()}
