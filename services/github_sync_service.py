"""
GitHub Sync Service (decoupled, runs as its own process).

    python services/github_sync_service.py --once        # fetch issues once and exit
    python services/github_sync_service.py --interval 300
    python services/github_sync_service.py --file services/sample_issues.json   # offline demo, no GitHub token needed

It NEVER touches the BUG table. It delivers each issue to the API webhook (-> GITHUB_STAGING) exactly like GitHub's own
webhooks do, then asks a manager account to run the validating stored procedure sp_sync_github_staging().
Configuration comes from environment variables / .env:  NEXUSCORE_URL, GITHUB_TOKEN, GITHUB_REPO, GITHUB_WEBHOOK_SECRET,
SYNC_USERNAME, SYNC_PASSWORD (a project-manager account).
"""
import argparse
import hashlib
import hmac
import json
import os
import time
from pathlib import Path

import requests

ROOT = Path(__file__).resolve().parent.parent
env = ROOT / ".env"
if env.exists():
    for line in env.read_text(encoding="utf-8").splitlines():
        if line.strip() and not line.startswith("#") and "=" in line:
            k, v = line.split("=", 1)
            os.environ.setdefault(k.strip(), v.split(" #")[0].strip())

API = os.getenv("NEXUSCORE_URL", "http://127.0.0.1:8080").rstrip("/")
REPO = os.getenv("GITHUB_REPO", "HelaNexus/nexus-core-mono")
TOKEN = os.getenv("GITHUB_TOKEN", "")
SECRET = os.getenv("GITHUB_WEBHOOK_SECRET", "")


def fetch_from_github(since: str | None) -> list[dict]:
    headers = {"Accept": "application/vnd.github+json", "X-GitHub-Api-Version": "2022-11-28"}
    if TOKEN:
        headers["Authorization"] = f"Bearer {TOKEN}"
    params = {"state": "all", "per_page": 100, **({"since": since} if since else {})}
    r = requests.get(f"https://api.github.com/repos/{REPO}/issues", headers=headers, params=params, timeout=30)
    r.raise_for_status()
    return r.json()


def deliver(issue: dict) -> str:
    body = json.dumps({"action": "synced", "issue": issue, "repository": {"full_name": REPO}}).encode()
    headers = {"Content-Type": "application/json"}
    if SECRET:
        headers["X-Hub-Signature-256"] = "sha256=" + hmac.new(SECRET.encode(), body, hashlib.sha256).hexdigest()
    r = requests.post(f"{API}/api/github/webhook", data=body, headers=headers, timeout=20)
    r.raise_for_status()
    return r.json()["status"]


def process() -> dict | None:
    user, pw = os.getenv("SYNC_USERNAME"), os.getenv("SYNC_PASSWORD")
    if not (user and pw):
        print("  (SYNC_USERNAME / SYNC_PASSWORD not set: issues stay in staging until a manager clicks 'Run sp_sync_github_staging')")
        return None
    tok = requests.post(f"{API}/api/auth/login", json={"username": user, "password": pw}, timeout=20).json()["access_token"]
    h = {"Authorization": f"Bearer {tok}"}
    try:
        return requests.post(f"{API}/api/github/process-staging", headers=h, timeout=60).json()
    finally:
        requests.post(f"{API}/api/auth/logout", headers=h, timeout=10)


def cycle(source_file: str | None, since: str | None) -> None:
    issues = json.loads(Path(source_file).read_text(encoding="utf-8")) if source_file else fetch_from_github(since)
    issues = [i for i in issues if "pull_request" not in i]               # PRs are returned by the issues endpoint too
    stats: dict[str, int] = {}
    for issue in issues:
        s = deliver(issue)
        stats[s] = stats.get(s, 0) + 1
    print(f"[sync] {len(issues)} issue(s) delivered to staging: {stats}")
    result = process()
    if result:
        print(f"[sync] stored procedure result: {result}")


if __name__ == "__main__":
    ap = argparse.ArgumentParser()
    ap.add_argument("--once", action="store_true")
    ap.add_argument("--interval", type=int, default=300)
    ap.add_argument("--file", help="read issues from a JSON file instead of calling GitHub (offline demo)")
    a = ap.parse_args()
    last = None
    while True:
        try:
            cycle(a.file, last)
            last = time.strftime("%Y-%m-%dT%H:%M:%SZ", time.gmtime())
        except Exception as e:
            print(f"[sync] cycle failed: {type(e).__name__}: {e}")
        if a.once or a.file:
            break
        time.sleep(a.interval)
