"""FastAPI dependencies: authentication, session revocation check, role guard, per-request DB context."""
from dataclasses import dataclass

from fastapi import Depends, HTTPException, Request, status
from fastapi.security import HTTPAuthorizationCredentials, HTTPBearer
from sqlalchemy import text
from sqlalchemy.orm import Session

from backend.app.core.database import ROLE_MAP, SessionLocal
from backend.app.core.security import decode_access_token, token_hash

bearer = HTTPBearer(auto_error=False)


def get_db():
    """Plain session as the login role (nexus_app). Only used by authentication + the GitHub webhook."""
    db = SessionLocal()
    try:
        yield db
    finally:
        db.close()


def get_current_user(credentials: HTTPAuthorizationCredentials | None = Depends(bearer)) -> dict:
    unauth = HTTPException(status.HTTP_401_UNAUTHORIZED, "Authentication required.", headers={"WWW-Authenticate": "Bearer"})
    if not credentials:
        raise unauth
    payload = decode_access_token(credentials.credentials)
    if not payload:
        raise HTTPException(status.HTTP_401_UNAUTHORIZED, "Session expired or token invalid.", headers={"WWW-Authenticate": "Bearer"})

    # A valid signature is not enough: the session must still exist and must not be revoked (logout / admin revoke).
    with SessionLocal() as db:
        live = db.execute(
            text("SELECT 1 FROM user_session s JOIN app_user u ON u.user_id = s.user_id "
                 "WHERE s.token_hash = :h AND NOT s.is_revoked AND s.expires_at > now() AND NOT u.is_locked"),
            {"h": token_hash(credentials.credentials)},
        ).first()
    if not live:
        raise HTTPException(status.HTTP_401_UNAUTHORIZED, "Session revoked or expired. Please sign in again.", headers={"WWW-Authenticate": "Bearer"})

    return {
        "user_id": int(payload["user_id"]), "username": payload["sub"], "role": payload["role"],
        "employee_id": payload.get("employee_id"), "client_id": payload.get("client_id"),
        "token_hash": token_hash(credentials.credentials),
    }


@dataclass
class Ctx:
    """What a route handler receives: the authenticated user + a DB session already running as that user's PG role."""
    db: Session
    user: dict

    def commit(self):
        self.db.commit()


def user_db(*allowed_roles: str):
    """Dependency factory. `user_db()` = any signed-in user; `user_db("ceo_admin", "project_manager")` = those roles only."""
    allowed = set(allowed_roles)

    def dependency(user: dict = Depends(get_current_user)):
        if allowed and user["role"] not in allowed:
            raise HTTPException(status.HTTP_403_FORBIDDEN, f"Role '{user['role']}' is not allowed to use this resource.")
        db = SessionLocal()
        db.info["ctx"] = {**user, "pg_role": ROLE_MAP[user["role"]]}
        try:
            yield Ctx(db=db, user=user)
        finally:
            db.rollback()
            db.close()

    return dependency


MANAGERS = ("ceo_admin", "project_manager")
STAFF = ("ceo_admin", "project_manager", "developer_qa")
