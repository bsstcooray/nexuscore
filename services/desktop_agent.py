"""
NexusCore Desktop Activity Agent.

Every INTERVAL seconds it reads the ACTIVE WINDOW TITLE and PROCESS NAME and sends them to the API. Nothing else:
no keystrokes, no screenshots, no file contents, no clipboard (PDPA No. 9 of 2022). It runs only while the employee has
a started work session, and the employee can stop it at any time (Ctrl+C).

    python services/desktop_agent.py --username bimsari --password Password123!
    python services/desktop_agent.py --simulate        # no OS access needed: replays a scripted sequence (demo / CI)

Active-window lookup:  Windows -> pywin32 + psutil   |   macOS -> osascript   |   Linux (X11) -> xdotool
"""
import argparse
import os
import platform
import subprocess
import sys
import time

import requests

API = os.getenv("NEXUSCORE_URL", "http://127.0.0.1:8080").rstrip("/")


def active_window() -> tuple[str, str]:
    system = platform.system()
    try:
        if system == "Windows":
            import psutil, win32gui, win32process                      # pip install pywin32 psutil
            hwnd = win32gui.GetForegroundWindow()
            _, pid = win32process.GetWindowThreadProcessId(hwnd)
            return psutil.Process(pid).name(), win32gui.GetWindowText(hwnd)
        if system == "Darwin":
            script = 'tell application "System Events" to get name of first application process whose frontmost is true'
            name = subprocess.check_output(["osascript", "-e", script], text=True).strip()
            return name, name
        title = subprocess.check_output(["xdotool", "getactivewindow", "getwindowname"], text=True).strip()
        pid = subprocess.check_output(["xdotool", "getactivewindow", "getwindowpid"], text=True).strip()
        return open(f"/proc/{pid}/comm").read().strip(), title
    except Exception:
        return "unknown", ""


SCRIPT = [("Code.exe", "main.py - Visual Studio Code"), ("Code.exe", "views.js - Visual Studio Code"), ("chrome", "YouTube - lo-fi beats"),
          ("chrome", "YouTube - lo-fi beats"), ("chrome", "YouTube - lo-fi beats"), ("Code.exe", "test_api.py - Visual Studio Code")]


def main():
    ap = argparse.ArgumentParser()
    ap.add_argument("--username", default=os.getenv("AGENT_USERNAME"))
    ap.add_argument("--password", default=os.getenv("AGENT_PASSWORD"))
    ap.add_argument("--interval", type=int, default=30)
    ap.add_argument("--simulate", action="store_true")
    a = ap.parse_args()
    if not (a.username and a.password):
        sys.exit("Provide --username/--password (or AGENT_USERNAME / AGENT_PASSWORD).")

    login = requests.post(f"{API}/api/auth/login", json={"username": a.username, "password": a.password}, timeout=20)
    login.raise_for_status()
    h = {"Authorization": "Bearer " + login.json()["access_token"]}
    sess = requests.get(f"{API}/api/telemetry/my-session", headers=h, timeout=20).json()
    if not sess["active"]:
        sys.exit("Start a work session in the NexusCore web app first (Work Telemetry -> Start work session).")
    sid = sess["session"]["session_id"]
    print(f"[agent] reporting active window for session #{sid} every {a.interval}s. Ctrl+C to stop.")
    i = 0
    try:
        while True:
            proc, title = SCRIPT[i % len(SCRIPT)] if a.simulate else active_window()
            r = requests.post(f"{API}/api/telemetry/heartbeat", headers=h, timeout=20,
                              json={"session_id": sid, "process_name": proc, "window_title": title[:255], "duration_seconds": a.interval})
            if r.status_code != 200:
                print("[agent] server said:", r.json().get("detail")); break
            d = r.json()
            print(f"[agent] {proc:14} {'work' if d['is_productive'] else 'NON-WORK'}{'  -> manager alerted' if d['alert_raised'] else ''}")
            i += 1
            time.sleep(1 if a.simulate else a.interval)
    except KeyboardInterrupt:
        print("\n[agent] stopped by the employee.")


if __name__ == "__main__":
    main()
