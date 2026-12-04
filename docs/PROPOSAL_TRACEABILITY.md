# Proposal traceability

Every objective of the submitted proposal (section 6) mapped to the code that implements it and the test that checks it.
"Verified" = executed in the build environment (PostgreSQL 16.15, Python 3.12): **98 pytest tests, 57 pgTAP assertions, UI smoke test of every tab for all four roles.**

| # | Proposal objective | Implemented in | Evidence |
|---|---|---|---|
| 1 | EER model + normalized schema, 27 entities, constraints & FK tests | `database/01_schema.sql` | pgTAP: 27 entities, PK/FK/UNIQUE/CHECK assertions · *Database* page · pytest `test_db_objects_match_the_proposal` |
| 2 | ≥ 6 stored procedures covered by pgTAP | `04_procedures.sql` (9 procedures + 15 functions) | pgTAP + pytest (`test_allocation_is_idempotent_and_logged`, `test_github_pipeline_…`, `test_fuzzy_duplicate_detection_and_atomic_merge`, `test_partition_lifecycle`) |
| 3 | ≥ 6 triggers; tampered audit hashes detected | `02_audit.sql`, `03_triggers.sql` (27 trigger objects: 12 business-rule triggers plus the audit / immutability triggers) | `test_audit_chain_verifies_and_detects_tampering`, `test_ledger_is_append_only`, pgTAP ledger tests |
| 4 | ACID + `SELECT FOR UPDATE`; parallel load → no double allocation | `sp_assign_task_smart` | `test_parallel_allocation_never_double_allocates` (8 threads, same task → exactly 1 assignment), `…many_tasks…without_deadlock` |
| 5 | RBAC, RLS, TOTP MFA, revocable sessions; restricted roles cannot see billing/audit | `07_security.sql`, `routers/auth.py`, `core/deps.py` | `test_role_matrix` (30 cases), `test_database_itself_hides_finance_columns`, `test_logout_revokes_token_server_side`, `test_mfa_secret_encrypted_and_enforced`, `test_lockout_then_admin_unlock` |
| 6 | B-tree, GIN, trigram, BRIN; ≥ 50 % faster by `EXPLAIN (ANALYZE, BUFFERS)` | `06_indexes.sql`, `GET /api/db/explain/{key}` | **Partly demonstrated.** Measured on the `--bulk` data set (10,014 tasks, 12,014 time logs, 1,506 bugs, 30,000 activity events), indexes vs forced sequential scan: `open_bugs_by_project` **-69.5 %**, `timelog_by_employee` **-58.2 %**, `open_tasks_by_assignee` **-35.3 %**; the trigram (`client_fuzzy_search`, `task_title_search`), GIN-JSONB and BRIN benchmarks showed **no gain at this size** (a sequential scan over a few thousand rows is just as fast). The "≥ 50 %" target is therefore *not* proven for every index type - repeat at 100k+ rows (or on HelaNexus-scale data) and report the real numbers, not the target |
| 7 | Smart assignment (top-3 in ≥ 75 % of tests) and MV dashboards; weekly report < 2 s | `fn_rank_candidates`, `05_views.sql`, `fn_weekly_progress_report` | `test_ranking_is_transparent_and_sorted`, `test_skill_requirement_drives_the_ranking`; the weekly report dialog shows the measured time. The "75 % top-3" accuracy study needs real HelaNexus assignment history – not measurable with synthetic data |
| 8 | Decoupled GitHub Sync Service with staging; duplicates rejected | `routers/github_sync.py`, `services/github_sync_service.py`, `sp_sync_github_staging` | `test_github_pipeline_staging_validation_upsert_and_duplicates`, `test_webhook_signature_enforced_when_secret_set`, `test_webhook_role_cannot_write_bug_table_directly` |
| 9 | Desktop agent + trigger alerts → real-time WebSocket | `services/desktop_agent.py`, `trg_activity_alert`, `trg_alert_notify`, `services/realtime.py` | `test_non_work_time_raises_alert_and_pushes_websocket` (heartbeat → trigger → NOTIFY → WebSocket message received) |
| 10 | Cloud VM with WAL archiving + PITR drill | `docker-compose.yml`, `ops/*.sh`, Backup page | **Logical backup + restore drill verified** (`test_real_backup_and_restore_drill`). WAL-archive/PITR scripts and Docker stack are written but **not executed** here – run the drill on your VM and keep the log as evidence |
| 11 | Gemini agent: safe NL queries, summary < 5 s, all logged | `services/gemini.py`, `routers/gemini_ai.py` | safety filter (13 rejected attack strings), DB-role defence-in-depth, logging, RLS on the log – all tested in demo mode. **A live Gemini call needs your `GEMINI_API_KEY` and was not exercised** |
| 12 | CI/CD, animated UI, sound, onboarding | `.github/workflows/ci.yml`, `frontend/` | CI runs pgTAP + pytest + UI smoke. **Playwright and Vitest are not included** (jsdom smoke test instead); k6 script provided (`tests/load/k6_api.js`) but not run |

## Guideline checklist (CS304.3)
| Requirement | Status |
|---|---|
| Real organisation, genuine problem, permission, interview | HelaNexus; interview report is an appendix of the proposal – attach the real file |
| Beyond CRUD, advanced database concepts | design, procedures, triggers, transactions, indexing, views, security, backup, analytics, partitioning/auditing – see above |
| Functional frontend + backend + integrated DB, RBAC, validation, security | yes, end to end |
| Reporting, searching, filtering, analysis | Reports page, fuzzy global search (Ctrl+K), filters, exports (CSV/JSON), weekly report, forecast |
| ER/EER diagrams, relational schemas | the live structure is browsable in the app; **export a final EER diagram** (e.g. from pgAdmin/dbdiagram) for the report |
| Testing incl. performance evaluation | pytest, pgTAP, UI smoke, EXPLAIN benchmark, k6 script |
| Technical documentation & user guidance | this `docs/` folder + in-app guided tour |
| Present to the organisation and record feedback | `docs/DEMO_SCRIPT.md`; collect and file the feedback yourself |

## Deviations from the written proposal (be upfront about these)
| Proposal says | What was built | Why / impact |
|---|---|---|
| Next.js 14 + TypeScript + shadcn/ui | vanilla HTML/CSS/JS (`frontend/`) | existing polished UI kept; no build step. Mention it in the report's technology section |
| Framer Motion, Canvas Confetti, Howler, Driver.js/React Joyride, 3D login | CSS animations, particles.js, Web Audio API sound engine, custom multi-page guided tour | functional equivalents; no confetti/3D |
| `pg_cron`, `pg_stat_statements` | scheduler thread inside the API (same refresh); `pg_stat_statements` preloaded in the Docker stack only | the standard `postgres` image has no pg_cron |
| Prometheus + Grafana | live metrics on the Overview page (cache-hit ratio, ping, WAL status, DB size) | not implemented |
| Playwright / Vitest | jsdom UI smoke test | browser download was not possible in the build environment |
| Hash-chained audit via triggers (stated) | exactly that – an earlier prototype computed the chain in Python | see `docs/WHAT_CHANGED.md` |
| pgcrypto column encryption | MFA secrets encrypted with `pgp_sym_encrypt`; password hashing is Argon2id in the API | client contact columns are not encrypted |
| Stretch goals (contract PDF parsing, 3D login) | not built | stretch only |

## Known limits you should know before the viva
* All data is synthetic (stated in the proposal). Employee/CEO names in the seed are demo identities.
* `Password123!` is a development convenience. With `ENVIRONMENT=production` the demo aliases, tamper tool and default keys are refused.
* The in-memory login rate limiter is per process (fine for one server, not for a cluster).
* Alerts are pushed to managers connected at that moment; missed alerts remain in the *Alerts* table.
* `GET /api/health` is public and reveals only up/down.
