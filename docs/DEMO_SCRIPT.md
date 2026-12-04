# 12-minute demo script

Prepare: `python database/setup_db.py --reset --seed --bulk`, start the server, open two browser windows (one signed in as `kavindu`, one as `bimsari`).

| Min | Do | Say / show | Proves |
|---|---|---|---|
| 0–1 | Overview as **kavindu** | every number is live; DB banner shows PostgreSQL version, cache-hit ratio, WAL state | one source of truth, no hard-coded data |
| 1–2 | **Clients** → *Add client* "CarePlus Telehealth Systems Ltd" | rejected: `DUPLICATE_CLIENT` – a trigger, not the UI. Then *Find duplicates* → *Merge* | interview Q10, trigger + procedure |
| 2–4 | **Projects** → drag a task whose prerequisite is open into *Done* | `DEPENDENCY_VIOLATION` from the database. Open the task: history written by a trigger | triggers, DAG |
| 4–5 | New task 500 h → rejected `WORKLOAD_LIMIT`. Create a normal unassigned task | database rule, not UI | workload rule |
| 5–6 | **Smart Assignment** → pick it → show the three score bars → *Allocate* | transparent formula `fn_rank_candidates`; second click says already assigned. Mention the 8-thread test | ACID, `FOR UPDATE` |
| 6–7 | **GitHub Staging** → *Deliver sample webhook* → *Run sp_sync_github_staging()* | raw payload in staging → validated → BUG; duplicate/PR/blank rejected with reasons | decoupled sync |
| 7–8 | Window 2 (**bimsari**): *Work Telemetry* → start session → *Report YouTube* twice. Window 1 shows the alert **instantly** | trigger → NOTIFY → WebSocket; only process names stored | real-time monitoring, PDPA |
| 8–9 | As bimsari: Projects shows `restricted` budgets and the sidebar has no Security/Database tabs. In Swagger (`/docs`) → *Authorize* with bimsari's token → `GET /api/audit/logs` → 403 | PostgreSQL column GRANTs + RLS | security |
| 9–10 | **Security & Audit** as kavindu: *Re-verify* (green) → *Simulate tampering* → red record → *Restore* | hash chain, `fn_verify_audit_chain` | tamper evidence |
| 10–11 | **Database** → *Index benchmark* (`client_fuzzy_search`, `open_tasks_by_assignee`) | measured with vs without indexes (needs `--bulk`; expect clear wins for open bugs / time logs / open tasks, little for the small trigram tables - say so); counts of triggers/procedures/policies are live | indexing |
| 11–12 | **AI Assistant**: "Who has the highest workload?" → show generated SQL; try *"delete all tasks"* → rejected. **Backup** → *Take backup* → *Run restore drill* | read-only role, logging; restore into scratch DB + audit chain intact | AI safety, recovery |

Questions you may be asked
* *"Where is the business logic?"* – `database/03_triggers.sql` and `04_procedures.sql`; the API only calls them.
* *"What stops a developer reading salaries?"* – the `nexus_dev` role has no SELECT on `employee.hourly_rate` (`07_security.sql`); show `test_database_itself_hides_finance_columns`.
* *"Can the audit log be edited?"* – not by any role; a superuser can, and the next verification flags exactly which record changed.
* *"Why vanilla JS, not Next.js?"* – see deviations in `PROPOSAL_TRACEABILITY.md`.
