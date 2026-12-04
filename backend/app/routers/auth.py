"""Authentication: Argon2 login, lock-out, TOTP MFA (secret encrypted with pgcrypto), revocable sessions."""
import ipaddress
import time
from collections import defaultdict, deque

from fastapi import APIRouter, Depends, HTTPException, Request, status
from sqlalchemy import text
from sqlalchemy.orm import Session

from backend.app.core.config import settings
from backend.app.core.database import row, rows, scalar
from backend.app.core.deps import Ctx, get_current_user, get_db, user_db
from backend.app.core.security import (
    create_access_token, hash_password, new_totp_secret, token_hash, totp_uri, verify_password, verify_totp)
from backend.app.schemas import LoginRequest, MFAVerifyRequest, TokenResponse

router = APIRouter(prefix="/api/auth", tags=["Authentication & Sessions"])

_DUMMY_HASH = hash_password("not-a-real-password")           # equalises timing for unknown usernames
_ATTEMPTS: dict[str, deque] = defaultdict(deque)              # tiny in-memory per-IP limiter (10 logins / minute)
DEMO_ALIASES = {"admin": "kavindu", "ceo": "kavindu", "pm": "dilshan", "dev": "bimsari", "developer": "bimsari"}


def _rate_limit(ip: str) -> None:
    now = time.time()
    q = _ATTEMPTS[ip]
    while q and now - q[0] > 60:
        q.popleft()
    if len(q) >= 10 and settings.ENVIRONMENT != "test":
        raise HTTPException(status.HTTP_429_TOO_MANY_REQUESTS, "Too many login attempts. Wait a minute and try again.")
    q.append(now)


@router.post("/login", response_model=TokenResponse)
def login(payload: LoginRequest, request: Request, db: Session = Depends(get_db)):
    raw_ip = request.client.host if request.client else "unknown"
    _rate_limit(raw_ip)
    try:                                                   # INET column: store only a syntactically valid address
        ip = str(ipaddress.ip_address(raw_ip))
    except ValueError:
        ip = None
    username = payload.username.strip()
    if settings.DEMO_TOOLS:
        username = DEMO_ALIASES.get(username.lower(), username)

    user = row(
        db,
        """SELECT u.user_id, u.username, u.password_hash, u.role::text AS role, u.employee_id, u.client_id,
                  u.mfa_enabled, u.is_locked, u.failed_login_count,
                  CASE WHEN u.mfa_enabled THEN pgp_sym_decrypt(decode(u.mfa_secret, 'base64'), :k) END AS mfa_secret,
                  COALESCE(e.full_name, c.company_name, u.username) AS full_name,
                  COALESCE(e.designation, CASE WHEN u.client_id IS NOT NULL THEN 'Client Representative' END) AS designation
             FROM app_user u
             LEFT JOIN employee e ON e.employee_id = u.employee_id
             LEFT JOIN client   c ON c.client_id   = u.client_id
            WHERE u.username = :u""",
        k=settings.DATA_ENCRYPTION_KEY, u=username,
    )

    def fail(reason: str, code=status.HTTP_401_UNAUTHORIZED, detail="Invalid username or password."):
        db.execute(text("INSERT INTO login_attempt (username, ip_address, is_success, failure_reason) VALUES (:u, :ip, false, :r)"),
                   {"u": payload.username[:80], "ip": ip, "r": reason})
        db.commit()
        raise HTTPException(code, detail)

    if not user:
        verify_password(payload.password, _DUMMY_HASH)
        fail("unknown user")
    if user["is_locked"]:
        fail("account locked", status.HTTP_403_FORBIDDEN, "Account locked after repeated failures. Ask an administrator to unlock it.")
    if not verify_password(payload.password, user["password_hash"]):
        db.execute(text("UPDATE app_user SET failed_login_count = failed_login_count + 1, "
                        "is_locked = (failed_login_count + 1 >= :m) WHERE user_id = :id"),
                   {"m": settings.MAX_FAILED_LOGINS, "id": user["user_id"]})
        fail("bad password")

    if user["mfa_enabled"]:
        if not payload.totp_code:
            return TokenResponse(access_token="", user_id=user["user_id"], username=user["username"], role=user["role"], mfa_required=True)
        if not verify_totp(user["mfa_secret"], payload.totp_code):
            fail("bad totp", detail="Invalid authenticator code.")

    claims = {"sub": user["username"], "role": user["role"], "user_id": user["user_id"],
              "employee_id": user["employee_id"], "client_id": user["client_id"]}
    token, expires = create_access_token(claims)
    db.execute(text("UPDATE app_user SET failed_login_count = 0 WHERE user_id = :id"), {"id": user["user_id"]})
    db.execute(text("INSERT INTO user_session (user_id, token_hash, ip_address, user_agent, expires_at) VALUES (:u, :h, :ip, :ua, :exp)"),
               {"u": user["user_id"], "h": token_hash(token), "ip": ip, "ua": request.headers.get("user-agent", "")[:300], "exp": expires})
    db.execute(text("INSERT INTO login_attempt (username, ip_address, is_success) VALUES (:u, :ip, true)"), {"u": user["username"], "ip": ip})
    db.commit()

    return TokenResponse(access_token=token, user_id=user["user_id"], username=user["username"], role=user["role"],
                         full_name=user["full_name"], designation=user["designation"], employee_id=user["employee_id"],
                         client_id=user["client_id"], expires_at=expires)


@router.post("/logout")
def logout(user: dict = Depends(get_current_user), db: Session = Depends(get_db)):
    """Revokes the session server-side: the token stops working immediately, even though its signature is still valid."""
    db.execute(text("UPDATE user_session SET is_revoked = true WHERE token_hash = :h"), {"h": user["token_hash"]})
    db.commit()
    return {"status": "logged_out"}


@router.get("/me")
def me(user: dict = Depends(get_current_user), db: Session = Depends(get_db)):
    mfa = scalar(db, "SELECT mfa_enabled FROM app_user WHERE user_id = :id", id=user["user_id"])
    return {"username": user["username"], "role": user["role"], "user_id": user["user_id"],
            "employee_id": user["employee_id"], "client_id": user["client_id"], "mfa_enabled": bool(mfa)}


@router.post("/mfa/setup")
def mfa_setup(user: dict = Depends(get_current_user), db: Session = Depends(get_db)):
    secret = new_totp_secret()
    db.execute(text("UPDATE app_user SET mfa_secret = encode(pgp_sym_encrypt(:s, :k), 'base64'), mfa_enabled = false WHERE user_id = :id"),
               {"s": secret, "k": settings.DATA_ENCRYPTION_KEY, "id": user["user_id"]})
    db.commit()
    return {"secret": secret, "otpauth_url": totp_uri(secret, user["username"])}


@router.post("/mfa/verify")
def mfa_verify(payload: MFAVerifyRequest, user: dict = Depends(get_current_user), db: Session = Depends(get_db)):
    secret = scalar(db, "SELECT pgp_sym_decrypt(decode(mfa_secret, 'base64'), :k) FROM app_user WHERE user_id = :id AND mfa_secret IS NOT NULL",
                    k=settings.DATA_ENCRYPTION_KEY, id=user["user_id"])
    if not secret:
        raise HTTPException(400, "MFA setup has not been started.")
    if not verify_totp(secret, payload.code):
        raise HTTPException(400, "Invalid verification code.")
    db.execute(text("UPDATE app_user SET mfa_enabled = true WHERE user_id = :id"), {"id": user["user_id"]})
    db.commit()
    return {"status": "success", "message": "TOTP multi-factor authentication is now active."}


# ---- administrator tools -----------------------------------------------------------------------
@router.get("/users")
def list_users(ctx: Ctx = Depends(user_db("ceo_admin"))):
    return rows(ctx.db, """SELECT u.user_id, u.username, u.role::text AS role, u.mfa_enabled, u.is_locked, u.failed_login_count,
                                  (SELECT COUNT(*) FROM user_session s WHERE s.user_id = u.user_id AND NOT s.is_revoked AND s.expires_at > now()) AS active_sessions
                             FROM app_user u ORDER BY u.user_id""")


@router.post("/users/{user_id}/unlock")
def unlock_user(user_id: int, ctx: Ctx = Depends(user_db("ceo_admin"))):
    n = ctx.db.execute(text("UPDATE app_user SET is_locked = false, failed_login_count = 0 WHERE user_id = :id"), {"id": user_id}).rowcount
    if not n:
        raise HTTPException(404, "User not found.")
    ctx.commit()
    return {"status": "unlocked", "user_id": user_id}


@router.post("/users/{user_id}/revoke-sessions")
def revoke_sessions(user_id: int, ctx: Ctx = Depends(user_db("ceo_admin"))):
    n = ctx.db.execute(text("UPDATE user_session SET is_revoked = true WHERE user_id = :id AND NOT is_revoked"), {"id": user_id}).rowcount
    ctx.commit()
    return {"status": "revoked", "sessions_revoked": n}
