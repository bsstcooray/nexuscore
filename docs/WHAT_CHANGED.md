# What changed from the earlier prototype (and why)

An earlier version of the project looked complete but, when examined, several headline features were simulations. This version replaces them with the real thing.

| Earlier prototype | Now |
|---|---|
| Ran on **SQLite**; the PostgreSQL scripts were never connected to the app | PostgreSQL 16 only; `setup_db.py` applies the SQL files; the API connects as the restricted role `nexus_app` |
| `/api/db/procedures/run/...` returned **hard-coded JSON** | real `CALL`s; assignment, GitHub sync, merge, heartbeat, metrics are stored procedures |
| Audit chain computed **in Python**; a `repair-chain` endpoint rewrote the hashes; genesis hash didn't match the formula | trigger-written chain, append-only, advisory-locked, verified by SQL; no repair operation |
| RLS policies allowed everything when no role was set; the API never set a role | `SET LOCAL ROLE` per request, per-role policies, column-level GRANTs, no "default allow" |
| Many endpoints (SQL console, telemetry, GitHub, smart-assign, Gemini, audit, search, overview) needed **no login** – the SQL console ran arbitrary SQL | every route authenticated; role guards; DB privileges as second line |
| Sessions "revocable" but never checked; logout only cleared the browser | token hash checked against `USER_SESSION` on every request; logout revokes server-side |
| Plain-text password fallback in `verify_password` | Argon2id only |
| Hard-coded secret key in code | `.env`, refuses to start with a missing/placeholder key |
| `/api/projects/{id}` crashed (wrong model attribute); `/api/bugs` crashed (missing column); time-log and report endpoints didn't match what the UI sent | rewritten and covered by tests for every role |
| Frontend: smart assignment, GitHub queue, audit tamper/repair, procedure runner, trigram search, Kanban, overview, telemetry were **JavaScript arrays and `setTimeout` simulations**; dashboard numbers hard-coded (e.g. "pg_cron Active") | every view loads from the API; nothing displayed is invented |
| Mascot chat fell back to an invented "offline" answer with made-up sprint numbers | shows an honest error instead |
| Gemini API key typed in the browser and sent to the server; whole SQL files fed to the prompt | key on the server only; prompt contains the six safe views only; SQL validated; read-only role; logged |
| Backup page returned fake backup IDs and "PASSED" | real `pg_dump`, integrity check, restore into a scratch DB, audit-chain verification |
| Test suite: SQLite, 1 failing test | 98 pytest tests on PostgreSQL + 57 pgTAP assertions, including concurrency, RLS, MFA, WebSocket, backup |
| GitHub Actions workflow sat in a folder GitHub ignores; `nexuscore.db`, `__pycache__`, `node_modules`, PDFs were committed | workflow at `.github/workflows/ci.yml`; clean `.gitignore`; documents in `docs/` |
