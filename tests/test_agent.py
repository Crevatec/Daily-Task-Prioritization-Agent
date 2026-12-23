import tempfile
import unittest
from datetime import date
from pathlib import Path

from agent import Task, TaskInputError, build_plan, parse_bool, parse_date, parse_effort, read_tasks


class ParsingTests(unittest.TestCase):
    def test_effort_labels_and_minutes(self):
        self.assertEqual(parse_effort("S"), 15)
        self.assertEqual(parse_effort("45m"), 45)
        self.assertEqual(parse_effort("30 minutes"), 30)

    def test_invalid_effort_is_rejected(self):
        with self.assertRaises(TaskInputError):
            parse_effort("a lot")

    def test_invalid_date_is_rejected(self):
        with self.assertRaises(TaskInputError):
            parse_date("2026-02-30")

    def test_boolean_values(self):
        self.assertTrue(parse_bool("yes"))
        self.assertFalse(parse_bool("no"))
        with self.assertRaises(TaskInputError):
            parse_bool("sometimes")

    def test_blocked_by_dependencies_mark_task_as_blocked(self):
        with tempfile.TemporaryDirectory() as folder:
            path = Path(folder) / "tasks.csv"
            path.write_text("title,blocked,blocked_by\nPrepare release,no,QA sign-off; security review\n", encoding="utf-8")
            task = read_tasks(path)[0]
            self.assertTrue(task.blocked)
            self.assertEqual(task.blocked_by, ("QA sign-off", "security review"))

    def test_csv_missing_title_is_rejected(self):
        with tempfile.TemporaryDirectory() as folder:
            path = Path(folder) / "tasks.csv"
            path.write_text("title,effort\n,15m\n", encoding="utf-8")
            with self.assertRaises(TaskInputError):
                read_tasks(path)


class PlanningTests(unittest.TestCase):
    def task(self, title, *, effort=15, impact=2, blocked=False, deadline=None):
        return Task(title, "", deadline, effort, impact, blocked, [])

    def test_every_task_is_classified_exactly_once(self):
        tasks = [
            self.task("Urgent A", deadline=date(2026, 12, 23)),
            self.task("Urgent B", deadline=date(2026, 12, 23)),
            self.task("Urgent C", deadline=date(2026, 12, 23)),
            self.task("Urgent D", deadline=date(2026, 12, 23)),
            self.task("Medium E", impact=2, deadline=date(2026, 12, 27)),
            self.task("Low F", impact=1),
            self.task("Blocked G", blocked=True),
        ]
        plan = build_plan(tasks, today=date(2026, 12, 23), available_min=60)
        categories = ["top3", "next5", "unblock", "defer", "backlog"]
        titles = [item["title"] for key in categories for item in plan[key]]
        self.assertEqual(len(titles), len(tasks))
        self.assertEqual(len(titles), len(set(titles)))
        self.assertEqual(set(titles), {task.title for task in tasks})

    def test_top3_respects_time_budget(self):
        tasks = [self.task("A", effort=45), self.task("B", effort=45), self.task("C", effort=45)]
        plan = build_plan(tasks, today=date(2026, 12, 23), available_min=90)
        self.assertEqual(len(plan["top3"]), 2)
        self.assertEqual(plan["summary"]["top3_time_used_min"], 90)

    def test_blocked_tasks_only_appear_in_unblock(self):
        plan = build_plan([self.task("Blocked", blocked=True)], today=date(2026, 12, 23))
        self.assertEqual(len(plan["unblock"]), 1)
        self.assertFalse(plan["top3"] or plan["next5"] or plan["defer"] or plan["backlog"])

    def test_daily_schedule_fills_available_budget_beyond_top3(self):
        tasks = [self.task("Focus A", effort=30, deadline=date(2026, 12, 23)),
                 self.task("Focus B", effort=30, deadline=date(2026, 12, 23)),
                 self.task("Extra C", effort=20, deadline=date(2026, 12, 24)),
                 self.task("Extra D", effort=20, deadline=date(2026, 12, 24))]
        plan = build_plan(tasks, today=date(2026, 12, 23), available_min=100)
        self.assertEqual(len(plan["top3"]), 3)
        self.assertEqual(plan["summary"]["scheduled_time_used_min"], 100)
        self.assertEqual(plan["summary"]["scheduled_tasks"], 4)

    def test_schedule_skips_oversized_task_and_uses_shorter_fit(self):
        tasks = [self.task("Focus", effort=30, deadline=date(2026, 12, 23)),
                 self.task("Too long", effort=90, deadline=date(2026, 12, 24)),
                 self.task("Short fit", effort=20, deadline=date(2026, 12, 25))]
        plan = build_plan(tasks, today=date(2026, 12, 23), available_min=50, top3_count=1)
        titles = [item["title"] for item in plan["daily_schedule"]]
        self.assertIn("Short fit", titles)
        self.assertNotIn("Too long", titles)
        self.assertEqual(plan["summary"]["scheduled_time_used_min"], 50)

    def test_low_priority_overflow_is_deferred(self):
        tasks = [self.task(f"High {i}", impact=3, deadline=date(2026, 12, 23)) for i in range(3)]
        tasks += [self.task(f"Low {i}", impact=1) for i in range(7)]
        plan = build_plan(tasks, today=date(2026, 12, 23), available_min=180, top3_count=1, next5_count=1)
        self.assertGreaterEqual(len(plan["defer"]), 1)
        scheduled_titles = {item["title"] for item in plan["daily_schedule"]}
        deferred_titles = {item["title"] for item in plan["defer"]}
        self.assertTrue(scheduled_titles.isdisjoint(deferred_titles))


class HeaderTests(unittest.TestCase):
    def test_spaces_in_csv_headers_are_ignored(self):
        import tempfile
        from pathlib import Path
        from agent import read_tasks
        with tempfile.TemporaryDirectory() as folder:
            path = Path(folder) / "tasks.csv"
            path.write_text("title, impact\nA, high\n", encoding="utf-8")
            self.assertEqual(read_tasks(path)[0].impact, 3)


if __name__ == "__main__":
    unittest.main()
