"""Translate PostgreSQL errors (business rules raised by triggers/procedures) into clean HTTP responses."""
import re

from fastapi import Request
from fastapi.responses import JSONResponse
from sqlalchemy.exc import DBAPIError

# SQLSTATE -> HTTP status
_STATUS = {
    "42501": 403,   # insufficient_privilege  (GRANT / RLS / EXECUTE denied)
    "23505": 409,   # unique_violation        (duplicate client, duplicate username ...)
    "23503": 409,   # foreign_key_violation
    "23001": 409,   # restrict_violation      (append-only ledger)
    "23514": 422,   # check_violation         (dependency / workload / capacity rules, CHECK constraints)
    "23502": 422,   # not_null_violation
    "22P02": 422,   # invalid_text_representation (bad enum value)
    "22003": 422,   # numeric_value_out_of_range
    "22007": 422,   # bad date
    "P0001": 400,   # raise_exception
    "P0002": 404,   # no_data_found
}


def pg_message(exc: DBAPIError) -> tuple[str | None, str]:
    orig = getattr(exc, "orig", None)
    code = getattr(orig, "pgcode", None)
    diag = getattr(orig, "diag", None)
    msg = (getattr(diag, "message_primary", None) or str(orig) or "Database error").strip()
    return code, msg


async def db_error_handler(request: Request, exc: DBAPIError):
    code, msg = pg_message(exc)
    http = _STATUS.get(code, 500)
    constraint = getattr(getattr(getattr(exc, "orig", None), "diag", None), "constraint_name", None)
    if code == "23505" and not re.match(r"^[A-Z_]{4,}:", msg):
        msg = f"A record with the same unique value already exists ({constraint or 'unique constraint'})."
    if code == "23503":
        msg = f"This change conflicts with related records ({constraint or 'foreign key'})."
    if code == "22P02":
        msg = "One of the submitted values is not valid for its type."
    if code == "42501":
        msg = "Access denied by database security policy."
    elif http == 500:
        msg = "Unexpected database error."
    tag = re.match(r"^([A-Z_]{4,}):", msg)
    return JSONResponse(status_code=http, content={"detail": msg, "code": tag.group(1) if tag else code})
