"""Daily Task Prioritization Agent.

A dependency-free CLI that scores tasks, builds a focused TOP 3, and creates
an additional time-budgeted schedule for the rest of the day.
"""

from __future__ import annotations

import argparse
import csv
import json
import sys
from dataclasses import dataclass
from datetime import date, datetime
from pathlib import Path
from typing import Any, Optional

EFFORT_DEFAULTS_MIN = {"S": 15, "M": 45, "L": 90}
IMPACT_MAP = {"low": 1, "medium": 2, "high": 3}
WEIGHTS = {"urgency": 2.0, "importance": 3.0, "quickwin_bonus": 1.0, "blocked_penalty": 5.0}
TOP3_COUNT = 3
NEXT5_COUNT = 5
AVAILABLE_MIN = 120
REQUIRED_COLUMNS = {"title"}
ALLOWED_COLUMNS = {"title", "description", "deadline", "effort", "impact", "blocked", "blocked_by", "tags"}


class TaskInputError(ValueError):
    """Raised when task input is malformed or contains invalid values."""


@dataclass(frozen=True)
class Task:
    title: str
    description: str
    deadline: Optional[date]
    effort_min: int
    impact: int
    blocked: bool
    tags: list[str]
    blocked_by: tuple[str, ...] = ()


def parse_date(value: str, *, row_number: Optional[int] = None) -> Optional[date]:
    value = (value or "").strip()
    if not value:
        return None
    try:
        return datetime.strptime(value, "%Y-%m-%d").date()
    except ValueError as exc:
        location = f" on CSV row {row_number}" if row_number else ""
        raise TaskInputError(f"Invalid deadline{location}: {value!r}; use YYYY-MM-DD or leave blank.") from exc


def parse_effort(value: str, *, row_number: Optional[int] = None) -> int:
    raw = (value or "").strip()
    if not raw:
        return EFFORT_DEFAULTS_MIN["M"]
    upper = raw.upper()
    if upper in EFFORT_DEFAULTS_MIN:
        return EFFORT_DEFAULTS_MIN[upper]
    normalized = raw.lower().removesuffix("minutes").removesuffix("minute").removesuffix("mins").removesuffix("min").removesuffix("m").strip()
    try:
        minutes = int(normalized)
    except ValueError as exc:
        location = f" on CSV row {row_number}" if row_number else ""
        raise TaskInputError(f"Invalid effort{location}: {raw!r}; use S, M, L, or a positive number of minutes.") from exc
    if minutes < 5:
        location = f" on CSV row {row_number}" if row_number else ""
        raise TaskInputError(f"Effort{location} must be at least 5 minutes.")
    return minutes


def parse_impact(value: str, *, row_number: Optional[int] = None) -> int:
    raw = (value or "medium").strip().lower()
    if raw not in IMPACT_MAP:
        location = f" on CSV row {row_number}" if row_number else ""
        raise TaskInputError(f"Invalid impact{location}: {raw!r}; choose low, medium, or high.")
    return IMPACT_MAP[raw]


def parse_bool(value: str, *, row_number: Optional[int] = None) -> bool:
    raw = (value or "no").strip().lower()
    if raw in {"yes", "true", "1", "y"}:
        return True
    if raw in {"no", "false", "0", "n", ""}:
        return False
    location = f" on CSV row {row_number}" if row_number else ""
    raise TaskInputError(f"Invalid blocked value{location}: {raw!r}; use yes or no.")


def read_tasks(path: str | Path) -> list[Task]:
    source = Path(path)
    if not source.is_file():
        raise TaskInputError(f"Input file not found: {source}")
    tasks: list[Task] = []
    try:
        with source.open("r", newline="", encoding="utf-8-sig") as handle:
            reader = csv.DictReader(handle)
            if not reader.fieldnames:
                raise TaskInputError("CSV is empty or has no header row.")
            reader.fieldnames = [header.strip() for header in reader.fieldnames]
            headers = {header for header in reader.fieldnames if header}
            missing = REQUIRED_COLUMNS - headers
            unknown = headers - ALLOWED_COLUMNS
            if missing:
                raise TaskInputError(f"CSV is missing required column(s): {', '.join(sorted(missing))}.")
            if unknown:
                raise TaskInputError(f"Unknown CSV column(s): {', '.join(sorted(unknown))}.")
            for row_number, row in enumerate(reader, start=2):
                title = (row.get("title") or "").strip()
                if not title:
                    if any((value or "").strip() for value in row.values() if isinstance(value, str)):
                        raise TaskInputError(f"Missing task title on CSV row {row_number}.")
                    continue
                blocked_by = tuple(part.strip() for part in (row.get("blocked_by") or "").split(";") if part.strip())
                explicitly_blocked = parse_bool(row.get("blocked") or "no", row_number=row_number)
                tasks.append(Task(
                    title=title,
                    description=(row.get("description") or "").strip(),
                    deadline=parse_date(row.get("deadline") or "", row_number=row_number),
                    effort_min=parse_effort(row.get("effort") or "", row_number=row_number),
                    impact=parse_impact(row.get("impact") or "medium", row_number=row_number),
                    blocked=explicitly_blocked or bool(blocked_by),
                    tags=[tag.strip() for tag in (row.get("tags") or "").split(",") if tag.strip()],
                    blocked_by=blocked_by,
                ))
    except (OSError, UnicodeError, csv.Error) as exc:
        raise TaskInputError(f"Could not read {source}: {exc}") from exc
    return tasks


def days_until(deadline: Optional[date], today: date) -> Optional[int]:
    return None if deadline is None else (deadline - today).days


def urgency_score(days_left: Optional[int]) -> float:
    if days_left is None:
        return 0.5
    if days_left <= 0:
        return 5.0
    if days_left == 1:
        return 4.0
    if days_left <= 3:
        return 3.0
    if days_left <= 7:
        return 2.0
    return 1.0


def urgency_label(days_left: Optional[int]) -> str:
    if days_left is None:
        return "Unscheduled"
    if days_left < 0:
        return f"Overdue by {abs(days_left)} day(s)"
    if days_left == 0:
        return "Due today"
    if days_left == 1:
        return "Due tomorrow"
    if days_left <= 3:
        return "Due in 2–3 days"
    if days_left <= 7:
        return "Due this week"
    return "Upcoming"


def compute_score(task: Task, today: Optional[date] = None) -> tuple[float, dict[str, float]]:
    today = today or date.today()
    urgency = urgency_score(days_until(task.deadline, today))
    importance = float(task.impact)
    quickwin = WEIGHTS["quickwin_bonus"] if task.effort_min <= 15 else 0.0
    blocked_penalty = WEIGHTS["blocked_penalty"] if task.blocked else 0.0
    score = WEIGHTS["urgency"] * urgency + WEIGHTS["importance"] * importance + quickwin - blocked_penalty
    breakdown = {"urgency": urgency, "importance": importance, "quickwin": quickwin,
                 "blocked_penalty": blocked_penalty, "final_score": score}
    return score, breakdown


def reason(task: Task, breakdown: dict[str, float], today: Optional[date] = None) -> str:
    today = today or date.today()
    days_left = days_until(task.deadline, today)
    parts: list[str] = []
    if days_left is None:
        parts.append("No deadline")
    elif days_left < 0:
        parts.append(f"Overdue by {abs(days_left)} day(s)")
    elif days_left == 0:
        parts.append("Due today")
    elif days_left == 1:
        parts.append("Due tomorrow")
    elif days_left <= 3:
        parts.append("Due soon")
    if task.impact == 3:
        parts.append("High impact")
    elif task.impact == 2:
        parts.append("Medium impact")
    if task.effort_min <= 15:
        parts.append("Quick win")
    if task.blocked:
        dependency_text = f" ({'; '.join(task.blocked_by)})" if task.blocked_by else ""
        parts.append(f"Blocked — resolve dependency first{dependency_text}")
    return ", ".join(parts) or "Lower priority"


def _serialize(items: list[tuple[Task, float, dict[str, float]]], today: date) -> list[dict[str, Any]]:
    output = []
    for task, score, breakdown in items:
        days_left = days_until(task.deadline, today)
        output.append({
            "title": task.title,
            "description": task.description,
            "deadline": task.deadline.isoformat() if task.deadline else None,
            "days_until_deadline": days_left,
            "urgency_label": urgency_label(days_left),
            "effort_min": task.effort_min,
            "impact": task.impact,
            "blocked": task.blocked,
            "blocked_by": list(task.blocked_by),
            "tags": task.tags,
            "score": round(score, 2),
            "reason": reason(task, breakdown, today),
            "score_breakdown": {key: round(value, 2) for key, value in breakdown.items()},
        })
    return output


def build_plan(tasks: list[Task], *, today: Optional[date] = None,
               available_min: int = AVAILABLE_MIN, top3_count: int = TOP3_COUNT,
               next5_count: int = NEXT5_COUNT) -> dict[str, Any]:
    """Build disjoint priority buckets plus a time-budgeted daily schedule.

    TOP 3 is deliberately capped at three focus commitments. The daily schedule
    then fills any remaining time with the highest-ranked tasks that fit. A long
    task that does not fit is skipped so shorter useful tasks can still be chosen.
    """
    if available_min < 0:
        raise ValueError("available_min cannot be negative")
    if top3_count < 0 or next5_count < 0:
        raise ValueError("category counts cannot be negative")
    today = today or date.today()
    scored = [(task, *compute_score(task, today)) for task in tasks]
    scored.sort(key=lambda item: (-item[1], item[0].effort_min, item[0].title.casefold()))

    blocked = [item for item in scored if item[0].blocked]
    candidates = [item for item in scored if not item[0].blocked]
    top3: list[tuple[Task, float, dict[str, float]]] = []
    remaining: list[tuple[Task, float, dict[str, float]]] = []
    top3_time = 0
    for item in candidates:
        task = item[0]
        if len(top3) < top3_count and top3_time + task.effort_min <= available_min:
            top3.append(item)
            top3_time += task.effort_min
        else:
            remaining.append(item)

    next5 = remaining[:next5_count]
    unassigned = remaining[next5_count:]
    defer: list[tuple[Task, float, dict[str, float]]] = []
    backlog: list[tuple[Task, float, dict[str, float]]] = []
    for item in unassigned:
        task = item[0]
        low_urgency = urgency_score(days_until(task.deadline, today)) <= 1.0
        if low_urgency and task.impact <= 1:
            defer.append(item)
        else:
            backlog.append(item)

    # Create a practical day schedule. TOP 3 stays a maximum-three focus list.
    # Fill remaining time from NEXT 5 and BACKLOG, but never pull DEFER tasks
    # into today's schedule. Oversized tasks are skipped so shorter tasks fit.
    daily_schedule = list(top3)
    scheduled_time = top3_time
    schedule_candidates = next5 + backlog
    for item in schedule_candidates:
        task = item[0]
        if scheduled_time + task.effort_min <= available_min:
            daily_schedule.append(item)
            scheduled_time += task.effort_min

    plan = {
        "generated_on": today.isoformat(),
        "daily_schedule": _serialize(daily_schedule, today),
        "top3": _serialize(top3, today),
        "next5": _serialize(next5, today),
        "unblock": _serialize(blocked, today),
        "defer": _serialize(defer, today),
        "backlog": _serialize(backlog, today),
        "summary": {
            "total_tasks": len(tasks), "scheduled_tasks": len(daily_schedule),
            "scheduled_time_used_min": scheduled_time,
            "scheduled_time_remaining_min": available_min - scheduled_time,
            "scheduled_top3": len(top3), "top3_time_used_min": top3_time,
            "next5": len(next5), "blocked": len(blocked), "deferred": len(defer),
            "backlog": len(backlog), "available_min": available_min,
            "remaining_budget_min": available_min - scheduled_time,
        },
        "assumptions": {
            "effort_defaults_min": EFFORT_DEFAULTS_MIN, "impact_map": IMPACT_MAP,
            "weights": WEIGHTS, "top3_count": top3_count,
            "next5_count": next5_count, "available_min": available_min,
            "schedule_policy": "TOP 3 focus tasks first, then highest-scoring tasks that fit remaining daily time; oversized tasks are skipped.",
        },
    }
    return plan


def render_summary(plan: dict[str, Any]) -> str:
    summary = plan["summary"]
    lines = [
        f"Daily Task Prioritization Plan ({plan['generated_on']})",
        "=" * 52,
        (f"Tasks: {summary['total_tasks']} | Daily schedule: {summary['scheduled_tasks']} tasks, "
         f"{summary['scheduled_time_used_min']}m / {summary['available_min']}m | "
         f"Remaining: {summary['scheduled_time_remaining_min']}m"),
        "TOP 3 is your focus shortlist; the daily schedule may include additional tasks.",
    ]

    def section(name: str, items: list[dict[str, Any]], *, show_reason: bool = True) -> None:
        lines.extend([f"\n{name} ({len(items)})", "-" * (len(name) + len(str(len(items))) + 3)])
        if not items:
            lines.append("  (none)")
            return
        for index, item in enumerate(items, start=1):
            deadline = item["deadline"] or "none"
            lines.append(f"{index}. {item['title']} | due: {deadline} | {item['effort_min']}m | score: {item['score']}")
            if show_reason:
                lines.append(f"   Why: {item['reason']}")

    section("TODAY'S SCHEDULE — Tasks selected within your time budget", plan["daily_schedule"])
    section("TOP 3 — Your main focus commitments", plan["top3"])
    section("NEXT 5 — Following priorities", plan["next5"])
    section("UNBLOCK — Dependencies to resolve", plan["unblock"])
    section("DEFER — Low urgency and low impact", plan["defer"])
    section("BACKLOG — Remaining tasks", plan["backlog"])
    return "\n".join(lines)


def main(argv: Optional[list[str]] = None) -> int:
    parser = argparse.ArgumentParser(description="Score tasks and generate a daily priority plan.")
    parser.add_argument("--input", default="tasks.csv", help="Path to task CSV (default: tasks.csv)")
    parser.add_argument("--json-output", default="plan.json", help="JSON output path")
    parser.add_argument("--text-output", default="plan.txt", help="Text output path")
    parser.add_argument("--budget-minutes", type=int, default=AVAILABLE_MIN, help="Total daily scheduling budget")
    args = parser.parse_args(argv)
    try:
        tasks = read_tasks(args.input)
        if not tasks:
            raise TaskInputError(f"No tasks found in {args.input}.")
        plan = build_plan(tasks, available_min=args.budget_minutes)
        json_path, text_path = Path(args.json_output), Path(args.text_output)
        json_path.parent.mkdir(parents=True, exist_ok=True)
        text_path.parent.mkdir(parents=True, exist_ok=True)
        json_path.write_text(json.dumps(plan, indent=2, ensure_ascii=False) + "\n", encoding="utf-8")
        summary = render_summary(plan)
        text_path.write_text(summary + "\n", encoding="utf-8")
        print(summary)
        print(f"\nSaved: {json_path} and {text_path}")
        return 0
    except (TaskInputError, ValueError, OSError) as exc:
        print(f"Error: {exc}", file=sys.stderr)
        return 2


if __name__ == "__main__":
    raise SystemExit(main())
