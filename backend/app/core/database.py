"""
Database access.

  * One SQLAlchemy engine, connecting as the restricted PostgreSQL role  nexus_app.
  * Every authenticated request gets a Session whose transactions START with
        SET LOCAL ROLE nexus_<ceo|pm|dev|client>
        set_config('app.current_user_id' ...)      (used by the Row-Level-Security policies and the audit trigger)
    so PostgreSQL itself enforces privileges, column hiding and RLS - not Python code.
  * There is deliberately NO unrestricted "admin" session in the request path.
"""
from sqlalchemy import create_engine, event, text
from sqlalchemy.orm import Session, sessionmaker

from backend.app.core.config import settings

engine = create_engine(settings.DATABASE_URL, pool_size=10, max_overflow=20, pool_pre_ping=True, future=True)
SessionLocal = sessionmaker(bind=engine, autoflush=False, expire_on_commit=False, future=True)

ROLE_MAP = {
    "ceo_admin": "nexus_ceo",
    "project_manager": "nexus_pm",
    "developer_qa": "nexus_dev",
    "client": "nexus_client",
}


@event.listens_for(Session, "after_begin")
def _apply_request_context(session, transaction, connection):
    ctx = session.info.get("ctx")
    if not ctx:
        return
    connection.execute(
        text(
            "SELECT set_config('app.current_user_id', :uid, true),"
            "       set_config('app.current_username', :uname, true),"
            "       set_config('app.current_role', :role, true),"
            "       set_config('app.current_employee_id', :eid, true),"
            "       set_config('app.current_client_id', :cid, true),"
            "       set_config('app.demo_tools', :demo, true)"
        ),
        {
            "uid": str(ctx["user_id"]), "uname": ctx["username"], "role": ctx["role"],
            "eid": str(ctx.get("employee_id") or ""), "cid": str(ctx.get("client_id") or ""),
            "demo": "on" if settings.DEMO_TOOLS else "off",
        },
    )
    # pg_role comes from a fixed whitelist (ROLE_MAP), never from user input
    connection.exec_driver_sql(f"SET LOCAL ROLE {ctx['pg_role']}")


def rows(db: Session, sql: str, **params) -> list[dict]:
    return [dict(r) for r in db.execute(text(sql), params).mappings().all()]


def row(db: Session, sql: str, **params) -> dict | None:
    r = db.execute(text(sql), params).mappings().first()
    return dict(r) if r else None


def scalar(db: Session, sql: str, **params):
    return db.execute(text(sql), params).scalar()
