"""Passwords (Argon2id), JWT access tokens, TOTP (RFC 6238)."""
import hashlib
import uuid
from datetime import datetime, timedelta, timezone

import jwt
import pyotp
from argon2 import PasswordHasher
from argon2.exceptions import InvalidHashError, VerificationError, VerifyMismatchError

from backend.app.core.config import settings

_hasher = PasswordHasher(time_cost=3, memory_cost=65536, parallelism=4, hash_len=32, salt_len=16)


def hash_password(password: str) -> str:
    return _hasher.hash(password)


def verify_password(password: str, stored_hash: str) -> bool:
    """Argon2id only. There is no plaintext / legacy fallback."""
    if not password or not stored_hash:
        return False
    try:
        return _hasher.verify(stored_hash, password)
    except (VerifyMismatchError, VerificationError, InvalidHashError):
        return False


def token_hash(token: str) -> str:
    """Only the SHA-256 of a token is stored (USER_SESSION.token_hash) so a DB leak never leaks live sessions."""
    return hashlib.sha256(token.encode()).hexdigest()


def create_access_token(claims: dict, minutes: int | None = None) -> tuple[str, datetime]:
    now = datetime.now(timezone.utc)
    expires = now + timedelta(minutes=minutes or settings.ACCESS_TOKEN_EXPIRE_MINUTES)
    payload = {**claims, "iat": int(now.timestamp()), "exp": int(expires.timestamp()),
               "jti": uuid.uuid4().hex, "iss": "nexuscore"}
    return jwt.encode(payload, settings.SECRET_KEY, algorithm=settings.ALGORITHM), expires


def decode_access_token(token: str) -> dict | None:
    try:
        return jwt.decode(token, settings.SECRET_KEY, algorithms=[settings.ALGORITHM], issuer="nexuscore")
    except jwt.PyJWTError:
        return None


def new_totp_secret() -> str:
    return pyotp.random_base32()


def totp_uri(secret: str, username: str) -> str:
    return pyotp.TOTP(secret).provisioning_uri(name=username, issuer_name="HelaNexus-NexusCore")


def verify_totp(secret: str, code: str) -> bool:
    return bool(secret and code) and pyotp.TOTP(secret).verify(code.strip(), valid_window=1)
