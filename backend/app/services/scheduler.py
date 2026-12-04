"""Background maintenance (replaces pg_cron, which the standard postgres Docker image does not ship)."""
import threading

from sqlalchemy import text

from backend.app.core.config import settings
from backend.app.core.database import engine

_stop = threading.Event()


def _loop():
    ticks = 0
    while not _stop.wait(settings.MV_REFRESH_SECONDS):
        try:
            with engine.begin() as conn:
                conn.execute(text("CALL sp_refresh_all_materialized_views()"))
                if ticks % 288 == 0:                       # roughly daily at the default 5-minute interval
                    conn.execute(text("CALL sp_ensure_activity_partitions(1, 3)"))
        except Exception as e:                              # never let a maintenance job kill the API
            print(f"[scheduler] job failed: {type(e).__name__}")
        ticks += 1


def start():
    _stop.clear()
    threading.Thread(target=_loop, name="nexus-scheduler", daemon=True).start()


def stop():
    _stop.set()
