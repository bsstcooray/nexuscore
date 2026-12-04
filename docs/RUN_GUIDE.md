# Run guide (VS Code)

## A. One-time installation
1. **PostgreSQL 16+** – https://www.postgresql.org/download/ . During installation choose a password for the `postgres` user and **remember it**. Keep the default port 5432. (Also installs `psql`, `pg_dump`, `pg_restore`.)
2. **Python 3.10 or newer** – https://www.python.org/downloads/ (Windows: tick *Add Python to PATH*).
3. **VS Code** + the *Python* extension.
4. (Optional) **Node 20+** for the UI smoke test, **Docker Desktop** for the Docker route, **k6** for load tests.

## B. First run
Open the `nexuscore` folder in VS Code (*File → Open Folder* – the folder that contains `README.md`). Open a terminal (Ctrl+`).

```powershell
python -m venv .venv
.venv\Scripts\activate                     # macOS/Linux:  source .venv/bin/activate
pip install -r requirements.txt
python scripts/init_env.py                 # creates .env (random SECRET_KEY / DATA_ENCRYPTION_KEY)
```
Open `.env` and set your PostgreSQL password in **both** `ADMIN_DATABASE_URL` and `BACKUP_DATABASE_URL`:
`postgresql://postgres:YOUR_PASSWORD@localhost:5432/nexuscore`

```powershell
python database/setup_db.py --reset --seed        # creates the database, roles, schema, triggers, procedures, demo data
python -m uvicorn backend.app.main:app --port 8080
```
Open **http://127.0.0.1:8080** and sign in (password `Password123!`): `kavindu` (CEO), `dilshan` (PM), `bimsari` (developer), `client`.
API documentation (Swagger): http://127.0.0.1:8080/docs

Next time you only need: activate the venv, then `python -m uvicorn backend.app.main:app --port 8080`.

### In VS Code
*Run and Debug → create launch.json → Python → Module* → `uvicorn`, args `backend.app.main:app --port 8080 --reload`, to run with breakpoints.

## C. Docker alternative
```bash
python scripts/init_env.py
docker compose up --build        # PostgreSQL (WAL archiving ON) + one-shot setup + API on :8080
```

## D. Optional extras
| Task | Command |
|---|---|
| 10,000+ synthetic rows for the index benchmark | `python database/setup_db.py --reset --seed --bulk` |
| Enable real Gemini | put `GEMINI_API_KEY=...` in `.env` and restart (key stays on the server) |
| Offline GitHub sync demo | `python services/github_sync_service.py --file services/sample_issues.json` |
| Desktop agent demo | start a session in the app (*Work Telemetry*), then `python services/desktop_agent.py --username bimsari --password Password123! --simulate` |
| Run all tests | `python -m pytest -q` and `psql -d nexuscore -t -A -f database/tests/pgtap_tests.sql` (needs the `pgtap` extension) |
| Backup | *Backup & Recovery* page, or `ops/backup.sh` |

## E. Troubleshooting
| Message | Fix |
|---|---|
| `password authentication failed for user "postgres"` | wrong password in `ADMIN_DATABASE_URL` (.env) |
| `Cannot connect to PostgreSQL` | PostgreSQL service not running (Windows: *Services → postgresql-x64-16 → Start*) |
| `Insecure configuration: SECRET_KEY …` | run `python scripts/init_env.py` (or delete the placeholder values in `.env`) |
| `Cannot reach the NexusCore database as role nexus_app` | run `python database/setup_db.py --reset --seed` first |
| `type "client_tier_enum" already exists` | the database was set up before – add `--reset` (this wipes it) |
| `extension "pg_trgm" is not available` | install the PostgreSQL *contrib* package (Linux: `postgresql-contrib`) |
| `extension "pgtap" is not available` | only needed for the pgTAP tests (Linux: `postgresql-16-pgtap`; Docker image already has it) |
| Port 8080 busy | `--port 8081` and open that port |
| `No module named backend` | you started uvicorn from the wrong folder – run it from the folder containing `backend/` |
| Backup button says *pg_dump not installed* | add PostgreSQL's `bin` folder to PATH |
| Login shows "Account locked" | sign in as `kavindu` → *Security & Audit* → Unlock (or re-run setup with `--reset`) |
