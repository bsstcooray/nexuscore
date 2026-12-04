# Architecture

## 1. The idea in one paragraph
PostgreSQL is the single source of truth **and** the rule engine. The API is deliberately thin: it identifies the caller, switches the
database session to that caller's PostgreSQL role, runs SQL / calls a stored procedure, and turns database errors into HTTP errors.
Because rules live in the database, nothing can bypass them – not a new endpoint, not a script, not a developer typing SQL.

## 2. Layers
1. **Presentation** (`frontend/`) – static HTML/CSS/JS served by FastAPI. Holds no business data; every table, chart and number is fetched from `/api/*`.
2. **API** (`backend/app/`) – 15 routers. Authentication (Argon2id, JWT, revocable sessions, TOTP), input validation (Pydantic), role guard, error mapping, WebSocket hub.
3. **Data** (`database/`) – tables, constraints, triggers, procedures, views, indexes, roles, RLS. Applied in order by `database/setup_db.py`.
4. **Integration & operations** (`services/`, `ops/`) – GitHub Sync Service, desktop activity agent, backups, WAL archive / PITR, CI.

## 3. One request, end to end
```
GET /api/projects/1/kanban   (Authorization: Bearer <JWT>)
 1. get_current_user   verify JWT signature, then check USER_SESSION (not revoked, not expired, user not locked)
 2. user_db(...)       open a session; on transaction start run
                         SET LOCAL ROLE nexus_dev;                      -- the user's PostgreSQL role
                         set_config('app.current_employee_id', '3', true), ...   -- identity for RLS + audit
 3. handler            plain SQL. PostgreSQL applies table/column GRANTs and RLS policies for nexus_dev
 4. response           rows the role may see; a forbidden column/table = SQLSTATE 42501 -> HTTP 403
```
`nexus_app` (the login role the API uses) has **no business privileges of its own** (`NOINHERIT`); it may only `SET ROLE` into the five group roles.
There is no "if no role is set, allow everything" fallback – no role means no rows.

## 4. Roles, privileges and Row-Level Security (`07_security.sql`)
| Role | Sees | Cannot |
|---|---|---|
| `nexus_ceo` | everything incl. finance, audit ledger, user accounts | modify the audit ledger (nobody can) |
| `nexus_pm` | clients, projects, tasks, bugs, GitHub staging, alerts, hourly rates & budgets | audit ledger, user accounts, SQL console |
| `nexus_dev` | own tasks / time / sessions, projects they are assigned to | budget & hourly-rate **columns** (column-level GRANT), other people's time logs (RLS) |
| `nexus_client` | own company's projects, milestones, burndown (read-only) | employees, bugs, time logs, finance |
| `nexus_ai_ro` | only the six `ai_v_*` views | everything else |

Tests that prove this: `test_role_matrix`, `test_database_itself_hides_finance_columns`, `test_developer_rls_own_time_logs_only`, `test_client_portal_sees_only_own_company`, `test_even_if_filter_is_bypassed_the_database_role_refuses`.

## 5. Audit ledger (`02_audit.sql`)
`AFTER INSERT/UPDATE/DELETE` triggers on 11 business tables append a row to `AUDIT_LOG`:
`current_hash = SHA-256(prev_hash | table | record_id | action | old_json | new_json | actor | time)`.
* The trigger takes `pg_advisory_xact_lock` so concurrent transactions cannot fork the chain (`test_concurrent_writes_never_fork_the_chain`).
* `BEFORE UPDATE/DELETE/TRUNCATE` triggers make the table append-only; no role is granted UPDATE/DELETE.
* Password hashes and MFA secrets are stripped from the JSON before hashing.
* `fn_verify_audit_chain()` recomputes every hash and every link in one query and returns the broken record ids.
* The demo "simulate tampering" function bypasses the immutability trigger the way a superuser could, so the detection can be shown live; it is disabled when `DEMO_TOOLS=false`. There is intentionally **no** "repair the chain" operation.

## 6. Smart assignment (`04_procedures.sql`)
`fn_rank_candidates(task)` scores each active engineer: **0.50 × skill fit** (proficiency vs required level, per skill) **+ 0.30 × free sprint capacity + 0.20 × deadline fit**
(free hours before the deadline vs estimate). `sp_assign_task_smart` locks the task row and the whole candidate pool (`FOR UPDATE`, in `employee_id` order so managers queue instead of deadlocking),
**then** ranks – so the ranking always sees the latest workload – assigns, and stores the top-3 explanation. `trg_workload_limit` rejects anything beyond 2 × weekly capacity.
Proof: `test_parallel_allocation_never_double_allocates` (8 simultaneous callers → exactly one assignment) and `…many_tasks…_without_deadlock`.

## 7. GitHub staging
Webhook (HMAC-verified) or the Sync Service writes the raw JSON into `GITHUB_STAGING`. The login role can **only INSERT there** – it has no privilege on `BUG`.
`sp_sync_github_staging` validates (number, title, state, not a pull request, not an identical payload already processed), maps labels → severity and `project:CODE` → project,
upserts `BUG` + `GITHUB_REFERENCE`, and updates the sync run – one transaction.

## 8. Work monitoring and real-time alerts
Agent → `POST /api/telemetry/heartbeat` → `sp_process_activity_event` (classifies by `APP_RULE`, stores process + window title only, updates the session).
`trg_activity_alert` raises an `ALERT` when non-work time passes the rule threshold (one active alert per session); `trg_alert_notify` calls `pg_notify`; a listener thread forwards it over
`/ws/alerts` to connected managers. `ACTIVITY_EVENT` is range-partitioned by month; `sp_purge_activity_partitions` drops whole old partitions (PDPA retention).

## 9. AI assistant
Gemini sees a description of the `ai_v_*` views only. The generated SQL must be a single SELECT over those views (validated), then runs as `nexus_ai_ro` in a read-only transaction with a 5 s timeout.
Even if validation were bypassed, that role cannot read anything else. Every request is stored in `AI_INTERACTION_LOG`. Without `GEMINI_API_KEY` it answers from pre-written safe queries and says so.

## 10. Performance
B-tree (FKs), partial (open tasks / unresolved bugs / pending staging / active alerts), GIN on JSONB, trigram GIN (fuzzy search and duplicate detection), BRIN (time-ordered logs).
Five materialized views refreshed `CONCURRENTLY` (scheduler thread every 5 min, or the Refresh button). The *Database* page runs `EXPLAIN (ANALYZE, BUFFERS)` with and without indexes so the speed-up is measured, not claimed;
load 10,000+ synthetic rows first: `python database/setup_db.py --reset --seed --bulk`. Measured results (including where indexes did **not** help at that size) are in `PROPOSAL_TRACEABILITY.md`.

## 11. Backup & recovery
* Logical: `ops/backup.sh` or the Backup page → `pg_dump -Fc` + `pg_restore --list` integrity check. The restore drill restores into a scratch database, compares row counts and verifies the audit chain on the copy.
* Physical / PITR: Docker stack runs with `archive_mode=on`; `ops/take_base_backup.sh` + `ops/restore_pitr.sh <base> "<timestamp>"` replay WAL to a chosen moment.

## 12. The 27 entities
Core business (11) · GitHub integration (2) · Work monitoring (4) · Intelligence & analytics (7) · Security & sessions (2) · AI (1). Live structure, constraints, indexes, triggers and policies of each table: **Database** page in the app.
