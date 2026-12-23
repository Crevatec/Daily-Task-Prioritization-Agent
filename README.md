# Daily Task Prioritization Agent

**Crevatec portfolio project** — an intelligent productivity and task-management web application built with Python, Flask and SQLite.

> Development status: Phases 1–6 implemented in this release; Phase 7 deployment packaging and publication materials prepared. Public hosting and GitHub publication are not performed by this archive.

## Capabilities

- Python prioritization engine: urgency, impact, effort, quick wins and dependency-aware classification.
- Responsive web dashboard with account registration, sign-in, task CRUD, completion and search.
- SQLite persistence with per-user task isolation and additive schema migration.
- Daily focus-budget preferences.
- Recurring daily, weekly and monthly tasks (a new occurrence is generated when the current one is completed).
- Productivity reports, completion activity history and CSV/JSON export.
- CSRF protection, password hashing, login throttling, security headers, secure-cookie production mode and user-owned task queries.
- Automated unit/integration tests and GitHub Actions CI.

## Technology

Python 3.12+, Flask 3, SQLite, Jinja templates, HTML/CSS, `unittest`, Gunicorn and Docker.

## Local setup (Windows PowerShell)

```powershell
python -m venv .venv
.\.venv\Scripts\Activate.ps1
python -m pip install -r requirements.txt
$env:SECRET_KEY = python -c "import secrets; print(secrets.token_urlsafe(48))"
python app.py
```

Open http://127.0.0.1:5000. Create an account, then add tasks. SQLite is created automatically in `instance/prioritizer.sqlite3`.

To run the original command-line agent:

```powershell
python agent.py
```

## Tests

```powershell
python -m unittest discover -s tests -v
python -m py_compile agent.py app.py wsgi.py
```

The tests cover parsing, prioritization, scheduling invariants, registration, authentication, CSRF, account isolation, recurring tasks, settings, exports and security headers.

## Main routes

| Route | Purpose |
|---|---|
| `/` | Redirect to sign-in or workspace |
| `/dashboard` | Daily plan and task library |
| `/tasks/new` | Create a task |
| `/reports` | Productivity and activity reports |
| `/settings` | Daily focus budget |
| `/export/csv` | Download task data as CSV |
| `/export/json` | Download task data as JSON |
| `/health` | Lightweight service health check |

## Production deployment

### Required environment variables

- `APP_ENV=production`
- `SECRET_KEY`: generate a unique random secret; never use the development placeholder.
- `DATABASE_PATH`: persistent writable SQLite path (or use a managed database for multi-instance deployments).
- `COOKIE_SECURE=1` when served over HTTPS.
- `PORT`: platform-provided port if required.

### Docker

```bash
docker build -t crevatec-task-agent .
docker run --rm -p 8000:8000 \
  -e APP_ENV=production \
  -e SECRET_KEY="$(python -c 'import secrets; print(secrets.token_urlsafe(48))')" \
  -e COOKIE_SECURE=1 \
  -v task-agent-data:/app/instance \
  crevatec-task-agent
```

Open http://localhost:8000. Use HTTPS at the reverse proxy in a real deployment. Persist `/app/instance` so the SQLite database survives container replacement. For multiple application instances or high write concurrency, move to PostgreSQL and managed backups.

### Generic PaaS / VPS

Install dependencies, set the production environment variables, provision persistent storage, and start with:

```bash
gunicorn --workers 2 --threads 4 --timeout 60 --bind 0.0.0.0:${PORT:-8000} wsgi:app
```

Configure HTTPS, firewall rules, automated database backups, log rotation, uptime monitoring and a deployment rollback procedure. Do not expose Flask's development server in production.

## Operational checklist

- [ ] Set a unique production `SECRET_KEY` and `APP_ENV=production`.
- [ ] Serve only behind HTTPS; enable secure cookies.
- [ ] Configure persistent database storage and tested backups.
- [ ] Run the full test suite and dependency audit in CI.
- [ ] Verify registration, login, logout, task ownership, recurring tasks and exports on the target host.
- [ ] Confirm `/health` monitoring and review logs.
- [ ] Capture real screenshots and a short demo after deployment.
- [ ] Publish the tested release to GitHub with a version tag and release notes.

## Project phases

1. Agent development — CLI engine and file outputs.
2. Intelligence and prioritization — scoring, time-aware scheduling and dependencies.
3. User interface — responsive Flask dashboard.
4. Data persistence — SQLite, authentication and per-user records.
5. Advanced features — recurring tasks, reports, activity history, configurable focus budget and exports.
6. Testing, security and optimization — integration coverage, CSRF, password hashing, login throttling, security headers, CI and dependency auditing.
7. Deployment and portfolio publication — WSGI/Gunicorn, Docker, deployment instructions and release checklist. Actual public deployment and GitHub push remain operator actions.

## License

MIT. See [LICENSE](LICENSE).

**Powered by Crevatec, and developed by Olakunle Sunday Olalekan.**

## Database backup

Create a consistent SQLite backup before upgrades or periodically:

```powershell
python scripts/backup_db.py
```

Backups are written to `backups/`. Store them securely outside the application host as well; test restoration periodically.
