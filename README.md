# Daily Task Prioritization Agent

A dependency-free Python command-line application that turns a CSV task list into a scored daily action plan. It considers deadlines, impact, estimated effort, a quick-win bonus, blocked status, and a configurable time budget.

## Features

- Scores tasks using a transparent, explainable formula.
- Selects a **TOP 3** focus list within a daily time budget.
- Produces a **NEXT 5** queue and a separate **UNBLOCK** list.
- Places low-urgency, low-impact overflow in **DEFER** and keeps every other unselected task in **BACKLOG**.
- Validates CSV input and reports actionable row-level errors instead of silently replacing invalid values.
- Writes human-readable `plan.txt` and machine-readable `plan.json` files.
- Uses only the Python standard library.

## Requirements

- Python 3.9 or later.
- No third-party dependencies.

## Quick start

```bash
git clone https://github.com/Crevatec/Daily-Task-Prioritization-Agent.git
cd Daily-Task-Prioritization-Agent
python agent.py
```

The default input is `tasks.csv`. The application creates or replaces `plan.json` and `plan.txt` in the current directory.

### Configure the daily budget

```bash
python agent.py --budget-minutes 180
```

### Use custom paths

```bash
python agent.py --input data/my_tasks.csv --json-output output/plan.json --text-output output/plan.txt
```

## CSV format

The CSV header must include `title`. Supported columns are:

| Column | Required | Accepted values |
|---|---:|---|
| `title` | Yes | Non-empty task title |
| `description` | No | Free text |
| `deadline` | No | `YYYY-MM-DD` or blank |
| `effort` | No | `S`, `M`, `L`, or minutes such as `25m`; blank defaults to `M` |
| `impact` | No | `low`, `medium`, `high`; blank defaults to `medium` |
| `blocked` | No | `yes` / `no`; blank defaults to `no` |
| `tags` | No | Comma-separated tags |

Effort defaults: `S = 15`, `M = 45`, `L = 90` minutes. Explicit numeric effort must be at least 5 minutes.

## Scoring model

```text
score = (urgency × 2.0) + (impact × 3.0) + quick_win_bonus − blocked_penalty
```

Urgency ranges from 0.5 (no deadline) to 5.0 (due today or overdue). A task estimated at 15 minutes or less receives a 1-point quick-win bonus. Blocked tasks receive a 5-point penalty, but are routed to `UNBLOCK` rather than the active focus queue.

| Deadline | Urgency |
|---|---:|
| Overdue or due today | 5.0 |
| Due tomorrow | 4.0 |
| Due in 2–3 days | 3.0 |
| Due in 4–7 days | 2.0 |
| Due later | 1.0 |
| No deadline | 0.5 |

## How tasks are classified

Every valid input task appears in exactly one output category:

1. **TOP 3** — highest-scoring unblocked tasks that fit the configured time budget, up to three tasks.
2. **NEXT 5** — the next five unblocked tasks after TOP 3.
3. **UNBLOCK** — all tasks marked blocked.
4. **DEFER** — remaining tasks with low urgency and low impact.
5. **BACKLOG** — all remaining unblocked tasks not selected above.

Tasks that do not fit in the remaining TOP 3 time budget are not discarded; they remain eligible for NEXT 5, DEFER, or BACKLOG.

## Project structure

```text
Daily-Task-Prioritization-Agent/
├── .github/
│   └── workflows/
│       └── tests.yml
├── tests/
│   └── test_agent.py
├── .gitignore
├── agent.py
├── LICENSE
├── README.md
└── tasks.csv
```

`plan.json` and `plan.txt` are generated at runtime and are intentionally ignored by Git so stale personal output is not committed as source data.

## Run tests

```bash
python -m unittest discover -s tests -v
```

The test suite covers input parsing and validation, time-budget handling, blocked-task routing, low-priority deferral, and the invariant that every task is classified exactly once.

## Exit behaviour

- Exit code `0`: plan generated successfully.
- Exit code `2`: invalid input, missing input file, or output error; a helpful message is printed to standard error.

## License

MIT. See `LICENSE`.
