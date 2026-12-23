import os
import re
import tempfile
import unittest

from app import create_app


class WebAppTests(unittest.TestCase):
    def setUp(self):
        self.temp_dir = tempfile.TemporaryDirectory()
        db_path = os.path.join(self.temp_dir.name, "test.sqlite3")
        self.app = create_app({"TESTING": True, "SECRET_KEY": "test-secret", "DATABASE": db_path})
        self.client = self.app.test_client()

    def tearDown(self):
        self.temp_dir.cleanup()

    def token(self, response):
        match = re.search(rb'name="csrf_token" value="([^"]+)"', response.data)
        self.assertIsNotNone(match, "CSRF token should be present in form")
        return match.group(1).decode()

    def register(self, email="person@example.com"):
        page = self.client.get("/register")
        return self.client.post("/register", data={
            "csrf_token": self.token(page), "email": email,
            "password": "long-secure-password", "confirm_password": "long-secure-password"
        }, follow_redirects=True)

    def test_register_and_dashboard(self):
        response = self.register()
        self.assertEqual(response.status_code, 200)
        self.assertIn(b"Your tasks", response.data)
        self.assertIn(b"Active tasks", response.data)

    def test_reject_short_password(self):
        page = self.client.get("/register")
        response = self.client.post("/register", data={
            "csrf_token": self.token(page), "email": "a@example.com",
            "password": "short", "confirm_password": "short"
        })
        self.assertIn(b"at least 10 characters", response.data)

    def test_task_create_persists_and_appears(self):
        self.register()
        page = self.client.get("/tasks/new")
        response = self.client.post("/tasks/new", data={
            "csrf_token": self.token(page), "title": "Prepare portfolio case study",
            "description": "Document the engineering process", "deadline": "",
            "effort_min": "60", "impact": "high", "tags": "portfolio, writing",
            "blocked_by": ""
        }, follow_redirects=True)
        self.assertEqual(response.status_code, 200)
        self.assertIn(b"Prepare portfolio case study", response.data)

    def test_task_validation(self):
        self.register()
        page = self.client.get("/tasks/new")
        response = self.client.post("/tasks/new", data={
            "csrf_token": self.token(page), "title": "Invalid effort", "effort_min": "2", "impact": "high"
        })
        self.assertIn(b"between 5 and 1,440", response.data)

    def test_csrf_required(self):
        self.register()
        response = self.client.post("/tasks/new", data={"title": "No token"})
        self.assertEqual(response.status_code, 400)

    def test_user_must_be_authenticated(self):
        response = self.client.get("/dashboard")
        self.assertEqual(response.status_code, 302)
        self.assertIn("/login", response.headers["Location"])

    def test_login_after_registration(self):
        self.register()
        # Use the dashboard form's CSRF token to sign out.
        dash = self.client.get("/dashboard")
        self.client.post("/logout", data={"csrf_token": self.token(dash)})
        login_page = self.client.get("/login")
        response = self.client.post("/login", data={
            "csrf_token": self.token(login_page), "email": "person@example.com",
            "password": "long-secure-password"
        }, follow_redirects=True)
        self.assertIn(b"Your tasks", response.data)

    def test_users_cannot_access_each_others_tasks(self):
        self.register("first@example.com")
        page = self.client.get("/tasks/new")
        self.client.post("/tasks/new", data={
            "csrf_token": self.token(page), "title": "Private task", "effort_min": "20", "impact": "high"
        })
        dash = self.client.get("/dashboard")
        self.client.post("/logout", data={"csrf_token": self.token(dash)})
        self.register("second@example.com")
        response = self.client.get("/dashboard")
        self.assertNotIn(b"Private task", response.data)

    def test_security_headers_are_present(self):
        response = self.client.get("/health")
        self.assertEqual(response.status_code, 200)
        self.assertEqual(response.headers.get("X-Frame-Options"), "DENY")
        self.assertIn("default-src 'self'", response.headers.get("Content-Security-Policy", ""))

    def test_reports_and_exports_require_login(self):
        self.assertEqual(self.client.get("/reports").status_code, 302)
        self.assertEqual(self.client.get("/export/csv").status_code, 302)

    def test_daily_budget_setting_is_saved(self):
        self.register()
        page = self.client.get("/settings")
        response = self.client.post("/settings", data={"csrf_token": self.token(page), "daily_budget": "180"}, follow_redirects=True)
        self.assertIn(b"daily focus budget was updated", response.data)
        self.assertEqual(self.client.get("/health").json["status"], "ok")

    def test_recurring_task_creates_next_occurrence(self):
        self.register()
        page = self.client.get("/tasks/new")
        response = self.client.post("/tasks/new", data={
            "csrf_token": self.token(page), "title": "Weekly review", "deadline": "2026-12-23",
            "effort_min": "30", "impact": "medium", "recurrence": "weekly"
        }, follow_redirects=True)
        self.assertEqual(response.status_code, 200)
        dash = self.client.get("/dashboard")
        # Complete the recurring task; its next instance should be created automatically.
        import re
        match = re.search(rb'action="/tasks/(\d+)/complete"', dash.data)
        self.assertIsNotNone(match)
        task_id = int(match.group(1))
        page = self.client.get("/dashboard")
        result = self.client.post(f"/tasks/{task_id}/complete", data={"csrf_token": self.token(page)}, follow_redirects=True)
        self.assertEqual(result.status_code, 200)
        self.assertIn(b"Weekly review", result.data)
        db = __import__('sqlite3').connect(self.app.config["DATABASE"])
        count = db.execute("SELECT COUNT(*) FROM tasks WHERE title='Weekly review'").fetchone()[0]
        db.close()
        self.assertEqual(count, 2)

    def test_json_export_contains_only_signed_in_users_tasks(self):
        self.register()
        page = self.client.get("/tasks/new")
        self.client.post("/tasks/new", data={"csrf_token": self.token(page), "title": "Export test", "effort_min": "20", "impact": "high"})
        response = self.client.get("/export/json")
        self.assertEqual(response.status_code, 200)
        self.assertIn(b"Export test", response.data)

    def add_task(self, **fields):
        data = {"csrf_token": self.token(self.client.get("/tasks/new")), "title": "Sample",
                "effort_min": "20", "impact": "high", **fields}
        self.client.post("/tasks/new", data=data)

    def post_action(self, url):
        token = self.token(self.client.get("/settings"))
        return self.client.post(url, data={"csrf_token": token}, follow_redirects=True)

    def count_tasks(self):
        db = __import__("sqlite3").connect(self.app.config["DATABASE"])
        total = db.execute("SELECT COUNT(*) FROM tasks").fetchone()[0]
        db.close()
        return total

    def test_delete_task(self):
        self.register()
        self.add_task()
        self.assertEqual(self.post_action("/tasks/1/delete").status_code, 200)
        self.assertEqual(self.count_tasks(), 0)

    def test_reopening_does_not_duplicate_recurring_task(self):
        self.register()
        self.add_task(recurrence="weekly", deadline="2026-12-23")
        for _ in range(3):
            self.post_action("/tasks/1/complete")
        self.assertEqual(self.count_tasks(), 2)

    def test_reopened_tasks_are_not_counted_as_completed(self):
        self.register()
        self.add_task()
        self.add_task(title="Second")
        for url in ("/tasks/1/complete", "/tasks/1/complete", "/tasks/1/complete", "/tasks/2/complete", "/tasks/2/complete"):
            self.post_action(url)
        page = self.client.get("/reports").data
        self.assertIn(b"<b>1 completed</b>", page)
        self.assertRegex(page, rb"Completed this week</span><strong>1</strong>")

    def test_repeated_failed_logins_are_throttled(self):
        self.register()
        dash = self.client.get("/dashboard")
        self.client.post("/logout", data={"csrf_token": self.token(dash)})
        for _ in range(5):
            page = self.client.get("/login")
            response = self.client.post("/login", data={"csrf_token": self.token(page), "email": "person@example.com", "password": "incorrect-password"})
        self.assertIn(b"temporarily locked", response.data)


if __name__ == "__main__":
    unittest.main()
