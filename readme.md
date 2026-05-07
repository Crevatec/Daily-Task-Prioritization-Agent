# Daily Task Prioritization Agent 🗂️

A lightweight Python CLI tool that reads your tasks from a CSV file, scores them using urgency, impact, and effort, and produces a prioritized daily plan — respecting your available time budget.

---

## Features

- Scores tasks by **urgency**, **impact**, and **quick-win bonus**
- Penalizes **blocked** tasks automatically
- Respects a **daily time budget** (default: 120 minutes)
- Outputs a **TOP 3** focus list, **NEXT 5** queue, **blocked** tasks, and **defer** list
- Saves results as both `plan.txt` (human-readable) and `plan.json` (machine-readable)

---

## Project Structure

```
Daily Task Prioritization Agent/
├── agent.py        # Main script
├── tasks.csv       # Your task input file (you create/edit this daily)
├── plan.txt        # Generated summary (auto-created on run)
└── plan.json       # Generated full plan with scores (auto-created on run)
```

---

## Requirements

- Python 3.8 or higher
- No external packages needed — uses only the standard library

---

## Setup

```bash
# 1. Clone or download the project folder
cd "Daily Task Prioritization Agent"

# 2. Create your tasks.csv (see CSV Guide below)
# 3. Run the agent
python3 agent.py
```

---

## CSV Format Guide

Your `tasks.csv` must have this exact header row:

```
title,description,deadline,effort,impact,blocked,tags
```

### Column Reference

| Column        | Required | Format / Accepted Values | Example |
|---------------|----------|--------------------------|---------|
| `title`       | ✅ Yes   | Any text                 | `Fix login bug` |
| `description` | No       | Any text                 | `Reproduce and patch issue` |
| `deadline`    | No       | `YYYY-MM-DD` or blank    | `2025-12-24` |
| `effort`      | No       | `S`, `M`, `L`, or minutes like `25m` | `30m` or `L` |
| `impact`      | No       | `low`, `medium`, `high`  | `high` |
| `blocked`     | No       | `yes` / `no`             | `no` |
| `tags`        | No       | Comma-separated          | `work,urgent` |

### Effort Size Guide

| Value | Minutes | Use for |
|-------|---------|---------|
| `S`   | 15 min  | Very quick tasks |
| `M`   | 45 min  | Medium tasks (default if blank) |
| `L`   | 90 min  | Large/complex tasks |
| `25m` | 25 min  | Exact minute estimate |

---

## Sample tasks.csv

```csv
title,description,deadline,effort,impact,blocked,tags
Send proposal to client,Finalize and email proposal,2025-12-22,25m,high,no,work
Pay electricity bill,Online payment,2025-12-22,10m,medium,no,personal
Book dentist appointment,Call dentist office,,10m,low,no,personal
Prepare meeting agenda,Outline topics and decisions,2025-12-23,30m,high,no,work
Fix login bug,Reproduce and patch issue,2025-12-24,L,high,no,work
Wait for design assets,Need final banner files,2025-12-22,15m,high,yes,work
Clean downloads folder,Organize files,,S,low,no,personal
```

---

## How Scoring Works

Each task gets a score calculated as:

```
score = (urgency × 2.0) + (impact × 3.0) + quick_win_bonus − blocked_penalty
```

### Urgency Scale (0–5)

| Deadline Status     | Urgency Score |
|---------------------|---------------|
| Overdue             | 5.0 |
| Due today           | 5.0 |
| Due tomorrow        | 4.0 |
| Due in 2–3 days     | 3.0 |
| Due in 4–7 days     | 2.0 |
| Due later           | 1.0 |
| No deadline         | 0.5 |

### Other Factors

| Factor              | Effect |
|---------------------|--------|
| High impact         | +3.0 to score |
| Medium impact       | +2.0 to score |
| Low impact          | +1.0 to score |
| Effort ≤ 15 min     | +1.0 quick win bonus |
| Blocked = yes       | −5.0 penalty |

---

## Output Sections

| Section       | Description |
|---------------|-------------|
| **TOP 3**     | Highest-scored unblocked tasks that fit within your time budget |
| **NEXT 5**    | Next best tasks after TOP 3 |
| **UNBLOCK**   | Blocked tasks that need a dependency resolved first |
| **DEFER**     | Low urgency + low impact tasks to skip today |

---

## Configuration

All tweakable settings are at the top of `agent.py`:

```python
AVAILABLE_MIN = 120       # Your daily time budget in minutes

EFFORT_DEFAULTS_MIN = {   # Default minutes for S/M/L effort labels
    "S": 15,
    "M": 45,
    "L": 90
}

WEIGHTS = {
    "urgency": 2.0,
    "importance": 3.0,
    "quickwin_bonus": 1.0,
    "blocked_penalty": 5.0,
}

TOP3_COUNT = 3            # How many tasks in the TOP focus list
NEXT5_COUNT = 5           # How many tasks in the NEXT queue
```

---

## Example Output

```
Daily Task Prioritization Plan (2025-12-22)
=============================================
Time budget: 65m used / 120m available

TOP 3 (Do these first)
----------------------
1. Send proposal to client  | deadline: 2025-12-22 | effort: 25m | score: 19.0
   Why: Due today, High impact
2. Pay electricity bill  | deadline: 2025-12-22 | effort: 10m | score: 16.0
   Why: Due today, Medium impact, Quick win
3. Prepare meeting agenda  | deadline: 2025-12-23 | effort: 30m | score: 17.0
   Why: Due soon, High impact

NEXT 5
------
1. Fix login bug  | deadline: 2025-12-24 | effort: 90m | score: 15.0
   Why: Due soon, High impact
...

UNBLOCK (Blocked tasks)
-----------------------
1. Wait for design assets  | deadline: 2025-12-22 | effort: 15m | score: 14.0
   Why: Due today, High impact, Blocked (needs unblock step)

DEFER (Low urgency/impact)
--------------------------
1. Clean downloads folder  | deadline: none | effort: 15m | score: 4.5
   Why: No deadline
```

---

## Tips for Daily Use

- **Update `tasks.csv` each morning** with new tasks and remove completed ones
- **Use deadlines** — they drive urgency scoring and directly affect what lands in TOP 3
- **Mark tasks blocked** so they don't take up your TOP 3 slots
- **Use `S` for anything under 20 minutes** to get the quick win bonus
- **Increase `AVAILABLE_MIN`** on days you have more free time

---

## License

MIT — free to use, modify, and distribute.