"""
Create / reset the NexusCore database from the SQL files in this folder.

    python database/setup_db.py            # create if missing, apply all SQL files (fails if already applied)
    python database/setup_db.py --reset    # DROP + recreate the schema first (safe for local/dev/test)
    python database/setup_db.py --seed     # also load the demo data
    python database/setup_db.py --bulk     # also load 10,000+ synthetic rows for the performance benchmark

It needs a PostgreSQL SUPERUSER (or at least a role that can create roles/extensions) in ADMIN_DATABASE_URL,
because it creates the application role (nexus_app) and the extensions. The running application itself only
ever connects as the restricted nexus_app role.
"""
import argparse
import os
import re
import sys
from pathlib import Path

import psycopg2
from psycopg2 import sql

ROOT = Path(__file__).resolve().parent
SQL_FILES = [
    "00_extensions_roles.sql", "01_schema.sql", "02_audit.sql", "03_triggers.sql",
    "04_procedures.sql", "05_views.sql", "06_indexes.sql", "07_security.sql",
]


def ensure_env():
    """First run: create .env from .env.example with freshly generated random secrets."""
    import secrets
    env_file, example = ROOT.parent / ".env", ROOT.parent / ".env.example"
    if env_file.exists() or not example.exists():
        return
    text = example.read_text(encoding="utf-8")
    text = text.replace("SECRET_KEY=change-me", f"SECRET_KEY={secrets.token_urlsafe(48)}")
    text = text.replace("DATA_ENCRYPTION_KEY=change-me", f"DATA_ENCRYPTION_KEY={secrets.token_urlsafe(32)}")
    env_file.write_text(text, encoding="utf-8")
    print("[setup] created .env with new random SECRET_KEY / DATA_ENCRYPTION_KEY")


def load_env():
    ensure_env()
    env_file = ROOT.parent / ".env"
    if env_file.exists():
        for line in env_file.read_text(encoding="utf-8").splitlines():
            line = line.strip()
            if line and not line.startswith("#") and "=" in line:
                k, v = line.split("=", 1)
                v = re.split(r"\s+#", v, maxsplit=1)[0]                   # ignore trailing "  # comment"
                os.environ.setdefault(k.strip(), v.strip().strip('"').strip("'"))


def connect_admin(url: str):
    """Connect as the admin role; create the database itself if it does not exist yet."""
    dsn = psycopg2.extensions.parse_dsn(url)
    try:
        return psycopg2.connect(**dsn)
    except psycopg2.OperationalError as e:
        msg = str(e)
        if "does not exist" in msg and "database" in msg:
            maint = psycopg2.connect(**{**dsn, "dbname": "postgres"})
            maint.autocommit = True
            with maint.cursor() as c:
                c.execute(sql.SQL("CREATE DATABASE {}").format(sql.Identifier(dsn["dbname"])))
            maint.close()
            print(f"[setup] created database {dsn['dbname']}")
            return psycopg2.connect(**dsn)
        hint = ("Cannot connect to PostgreSQL with ADMIN_DATABASE_URL.\n"
                "  - Is PostgreSQL running?  - Is the password in .env the one you chose when installing PostgreSQL?\n"
                "  - Edit ADMIN_DATABASE_URL in .env, e.g. postgresql://postgres:YOUR_PASSWORD@localhost:5432/nexuscore\n"
                f"  (driver said: {msg.strip().splitlines()[0]})")
        raise SystemExit(hint)


def main(argv=None):
    load_env()
    ap = argparse.ArgumentParser()
    ap.add_argument("--reset", action="store_true", help="drop and recreate everything")
    ap.add_argument("--seed", action="store_true", help="load demo data")
    ap.add_argument("--bulk", action="store_true", help="load 10k+ synthetic benchmark rows")
    ap.add_argument("--admin-url", default=os.getenv("ADMIN_DATABASE_URL", "postgresql://postgres:postgres@localhost:5432/nexuscore"))
    ap.add_argument("--app-password", default=os.getenv("APP_DB_PASSWORD", "nexus_app_dev_password"))
    args = ap.parse_args(argv)

    conn = connect_admin(args.admin_url)
    conn.autocommit = True
    cur = conn.cursor()

    if args.reset:
        print("[setup] resetting schema ...")
        cur.execute("DROP SCHEMA IF EXISTS public CASCADE")
        cur.execute("CREATE SCHEMA public")
        cur.execute("GRANT ALL ON SCHEMA public TO CURRENT_USER")

    cur.execute("SELECT 1 FROM pg_roles WHERE rolname = 'nexus_app'")
    if cur.fetchone():
        cur.execute(sql.SQL("ALTER ROLE nexus_app LOGIN NOINHERIT PASSWORD {}").format(sql.Literal(args.app_password)))
    else:
        cur.execute(sql.SQL("CREATE ROLE nexus_app LOGIN NOINHERIT PASSWORD {}").format(sql.Literal(args.app_password)))
    cur.execute("SELECT current_database()")
    dbname = cur.fetchone()[0]
    cur.execute(sql.SQL("GRANT CONNECT ON DATABASE {} TO nexus_app").format(sql.Identifier(dbname)))

    for name in SQL_FILES:
        print(f"[setup] applying {name}")
        cur.execute((ROOT / name).read_text(encoding="utf-8"))

    cur.execute("CALL sp_ensure_activity_partitions(2, 4)")
    conn.close()
    print("[setup] schema ready.")

    if args.seed or args.bulk:
        sys.path.insert(0, str(ROOT.parent))
        from database import seed
        seed.run(args.admin_url, bulk=args.bulk)
    print("[setup] done.")


if __name__ == "__main__":
    main()
