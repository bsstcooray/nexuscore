"""
Real-time alerts: PostgreSQL LISTEN/NOTIFY -> WebSocket.
The database trigger trg_alert_notify fires pg_notify('nexus_alerts', ...) the moment an ALERT row is committed;
a background thread LISTENs and forwards each notification to every connected manager.
"""
import asyncio
import json
import select
import threading
from datetime import datetime

import psycopg2
from fastapi import WebSocket

from backend.app.core.config import settings


class AlertHub:
    def __init__(self):
        self.clients: set[WebSocket] = set()
        self.loop: asyncio.AbstractEventLoop | None = None
        self._stop = threading.Event()
        self._thread: threading.Thread | None = None

    async def connect(self, ws: WebSocket):
        await ws.accept()
        self.clients.add(ws)
        await ws.send_json({"type": "connected", "at": datetime.now().isoformat()})

    def disconnect(self, ws: WebSocket):
        self.clients.discard(ws)

    async def broadcast(self, message: dict):
        for ws in list(self.clients):
            try:
                await ws.send_json(message)
            except Exception:
                self.clients.discard(ws)

    def start(self, loop: asyncio.AbstractEventLoop):
        self.loop = loop
        self._stop.clear()
        self._thread = threading.Thread(target=self._listen, name="pg-listen", daemon=True)
        self._thread.start()

    def stop(self):
        self._stop.set()

    def _listen(self):
        url = settings.DATABASE_URL.replace("postgresql+psycopg2://", "postgresql://")
        while not self._stop.is_set():
            try:
                conn = psycopg2.connect(url)
                conn.autocommit = True
                conn.cursor().execute("LISTEN nexus_alerts")
                while not self._stop.is_set():
                    if select.select([conn], [], [], 2.0)[0]:
                        conn.poll()
                        while conn.notifies:
                            n = conn.notifies.pop(0)
                            try:
                                data = json.loads(n.payload)
                            except ValueError:
                                continue
                            if self.loop:
                                asyncio.run_coroutine_threadsafe(self.broadcast({"type": "alert", "data": data}), self.loop)
                conn.close()
            except Exception:
                self._stop.wait(3)       # database restarting? retry


hub = AlertHub()
