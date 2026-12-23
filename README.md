# Daily Task Prioritization Agent

A rule-based planner that ranks tasks by deadline, impact, effort and blockers, then builds a plan that fits your available time. It can be used as a web app or from the command line.

**Developed by Olakunle Sunday Olalekan · Crevatec**
*Creating Value Through Tech Synergies.*

![Dashboard](docs/screenshots/04-web-dashboard.png)

## Features

- Scores tasks and explains why each was ranked
- Keeps a focus list of up to three tasks and fills a daily time budget (default 120 minutes)
- Separates blocked, deferred and backlog tasks
- Web app with accounts, SQLite storage, recurring tasks, reports and CSV/JSON export
- Command-line mode that reads `tasks.csv` and writes `plan.txt` and `plan.json`

## Run it (Windows PowerShell)

Tested on Python 3.12 and 3.14.

```powershell
git clone https://github.com/Crevatec/Daily-Task-Prioritization-Agent.git
cd Daily-Task-Prioritization-Agent
python -m venv .venv
.\.venv\Scripts\Activate.ps1
python -m pip install -r requirements.txt
python app.py
```

Open http://127.0.0.1:5000 and create an account.

For the command-line agent:

```powershell
python agent.py --budget-minutes 120
```

For the tests:

```powershell
python -m unittest discover -s tests -v
```

## How scoring works

`score = urgency × 2 + impact × 3 + quick-win bonus − blocked penalty`

Urgency runs from 0.5 (no deadline) to 5 (due today or overdue). Impact is 1 to 3. Tasks of 15 minutes or less earn 1 point, and blocked tasks lose 5. When scores tie, the shorter task comes first.

A dependency is a text note: the task stays blocked until you edit it and remove the note.

## Screenshots

The web app:

![Sign in](docs/screenshots/03-web-sign-in.png)
![Priority groups](docs/screenshots/05-web-priority-groups.png)
![Add a task](docs/screenshots/06-web-add-task.png)
![Dependencies](docs/screenshots/07-web-add-task-dependencies.png)
![Reports](docs/screenshots/08-web-reports.png)
![Activity history](docs/screenshots/09-web-activity-history.png)

The first command-line release (`v0.1.0`):

![Daily plan](docs/screenshots/01-phase1-daily-plan.png)
![Backlog](docs/screenshots/02-phase1-backlog.png)

## Project status

| Phase | Work | Status |
|---|---|---|
| 1 | Command-line agent | Complete |
| 2–5 | Prioritization, web interface, storage, reports | Complete |
| 6 | Automated tests and basic security measures | Complete |
| 7 | Public deployment | Pending |

This is a portfolio project and has not had a formal security audit. See [SECURITY.md](SECURITY.md) and the [deployment checklist](docs/DEPLOYMENT_CHECKLIST.md) before hosting it.

## Licence and credit

Copyright © 2026 Olakunle Sunday Olalekan (Crevatec).

Licensed under the [Apache License 2.0](LICENSE). You may use, modify and share this project, including commercially. If you redistribute it, include the licence, keep the copyright notices and the [NOTICE](NOTICE) credits, and state what you changed.
