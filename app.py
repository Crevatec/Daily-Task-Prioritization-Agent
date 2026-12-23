"""Web application for the Daily Task Prioritization Agent (Phases 3 & 4)."""
from __future__ import annotations

import os
import secrets
import sqlite3
from datetime import date, datetime
from functools import wraps
from pathlib import Path

from flask import (Flask, abort, flash, g, redirect, render_template, request,
                   session, url_for)
from werkzeug.security import check_password_hash, generate_password_hash

from agent import Task, build_plan

ROOT = Path(__file__).resolve().parent


def create_app(test_config=None):
    app = Flask(__name__, instance_relative_config=True)
    app.config.from_mapping(
        SECRET_KEY=os.environ.get("SECRET_KEY", "local-development-key-change-before-deployment"),
        DATABASE=os.environ.get("DATABASE_PATH", str(Path(app.instance_path) / "prioritizer.sqlite3")),
        MAX_CONTENT_LENGTH=1 * 1024 * 1024,
        SESSION_COOKIE_HTTPONLY=True,
        SESSION_COOKIE_SAMESITE="Lax",
        SESSION_COOKIE_SECURE=os.environ.get("COOKIE_SECURE", "1" if os.environ.get("APP_ENV") == "production" else "0") == "1",
    )
    if test_config:
        app.config.update(test_config)
    if os.environ.get("APP_ENV") == "production" and app.config["SECRET_KEY"] == "local-development-key-change-before-deployment":
        raise RuntimeError("Set a strong SECRET_KEY environment variable before production startup.")
    Path(app.instance_path).mkdir(parents=True, exist_ok=True)

    def connect_db():
        db = sqlite3.connect(app.config["DATABASE"])
        db.row_factory = sqlite3.Row
        db.execute("PRAGMA foreign_keys = ON")
        return db

    def init_db():
        db = connect_db()
        db.executescript("""
            CREATE TABLE IF NOT EXISTS users (
                id INTEGER PRIMARY KEY AUTOINCREMENT,
                email TEXT NOT NULL UNIQUE COLLATE NOCASE,
                password_hash TEXT NOT NULL,
                created_at TEXT NOT NULL
            );
            CREATE TABLE IF NOT EXISTS tasks (
                id INTEGER PRIMARY KEY AUTOINCREMENT,
                user_id INTEGER NOT NULL REFERENCES users(id) ON DELETE CASCADE,
                title TEXT NOT NULL,
                description TEXT NOT NULL DEFAULT '',
                deadline TEXT,
                effort_min INTEGER NOT NULL DEFAULT 45 CHECK(effort_min >= 5),
                impact TEXT NOT NULL DEFAULT 'medium' CHECK(impact IN ('low','medium','high')),
                blocked_by TEXT NOT NULL DEFAULT '',
                tags TEXT NOT NULL DEFAULT '',
                recurrence TEXT NOT NULL DEFAULT 'none' CHECK(recurrence IN ('none','daily','weekly','monthly')),
                completed INTEGER NOT NULL DEFAULT 0 CHECK(completed IN (0,1)),
                created_at TEXT NOT NULL,
                updated_at TEXT NOT NULL
            );
            CREATE INDEX IF NOT EXISTS idx_tasks_user_status ON tasks(user_id, completed);
            CREATE INDEX IF NOT EXISTS idx_tasks_user_deadline ON tasks(user_id, deadline);
            CREATE TABLE IF NOT EXISTS activity_log (
                id INTEGER PRIMARY KEY AUTOINCREMENT,
                user_id INTEGER NOT NULL REFERENCES users(id) ON DELETE CASCADE,
                task_id INTEGER,
                action TEXT NOT NULL,
                detail TEXT NOT NULL DEFAULT '',
                created_at TEXT NOT NULL
            );
            CREATE INDEX IF NOT EXISTS idx_activity_user_date ON activity_log(user_id, created_at);
            CREATE TABLE IF NOT EXISTS user_settings (
                user_id INTEGER PRIMARY KEY REFERENCES users(id) ON DELETE CASCADE,
                daily_budget INTEGER NOT NULL DEFAULT 120 CHECK(daily_budget BETWEEN 15 AND 1440)
            );
            CREATE TABLE IF NOT EXISTS login_attempts (
                email TEXT PRIMARY KEY COLLATE NOCASE,
                failures INTEGER NOT NULL DEFAULT 0,
                locked_until TEXT
            );
        """)
        # Safe, additive migration for databases created by earlier project phases.
        columns = {row['name'] for row in db.execute("PRAGMA table_info(tasks)").fetchall()}
        if 'recurrence' not in columns:
            db.execute("ALTER TABLE tasks ADD COLUMN recurrence TEXT NOT NULL DEFAULT 'none'")
        db.commit()
        db.close()

    init_db()

    @app.before_request
    def load_user_and_csrf():
        g.user = None
        if session.get("user_id"):
            db = connect_db()
            g.user = db.execute("SELECT id, email FROM users WHERE id=?", (session["user_id"],)).fetchone()
            db.close()
            if g.user is None:
                session.clear()
        if "csrf_token" not in session:
            session["csrf_token"] = secrets.token_urlsafe(32)
        if request.method == "POST":
            submitted = request.form.get("csrf_token", "")
            if not secrets.compare_digest(submitted, session.get("csrf_token", "")):
                abort(400, description="Invalid or missing form security token. Refresh and try again.")

    @app.after_request
    def security_headers(response):
        response.headers.setdefault("X-Content-Type-Options", "nosniff")
        response.headers.setdefault("X-Frame-Options", "DENY")
        response.headers.setdefault("Referrer-Policy", "strict-origin-when-cross-origin")
        response.headers.setdefault("Permissions-Policy", "camera=(), microphone=(), geolocation=()")
        response.headers.setdefault("Content-Security-Policy", "default-src 'self'; style-src 'self' 'unsafe-inline' https://fonts.googleapis.com; font-src 'self' https://fonts.gstatic.com; img-src 'self' data:; form-action 'self'; frame-ancestors 'none'; base-uri 'self'")
        if request.path.startswith('/dashboard') or request.path.startswith('/reports'):
            response.headers.setdefault("Cache-Control", "no-store")
        return response

    @app.context_processor
    def inject_globals():
        return {"csrf_token": session.get("csrf_token", ""), "current_year": date.today().year}

    def login_required(view):
        @wraps(view)
        def wrapped(*args, **kwargs):
            if not g.user:
                flash("Please sign in to continue.", "info")
                return redirect(url_for("login"))
            return view(*args, **kwargs)
        return wrapped

    def user_tasks(include_completed=False):
        db = connect_db()
        sql = "SELECT * FROM tasks WHERE user_id=?"
        if not include_completed:
            sql += " AND completed=0"
        sql += " ORDER BY created_at DESC"
        rows = db.execute(sql, (g.user["id"],)).fetchall()
        db.close()
        return rows

    def owned_task(task_id):
        db = connect_db()
        row = db.execute("SELECT * FROM tasks WHERE id=? AND user_id=?", (task_id, g.user["id"])).fetchone()
        db.close()
        if row is None:
            abort(404)
        return row

    def make_plan(rows):
        tasks = []
        for row in rows:
            deadline = date.fromisoformat(row["deadline"]) if row["deadline"] else None
            blockers = tuple(x.strip() for x in row["blocked_by"].split(";") if x.strip())
            tasks.append(Task(
                title=row["title"], description=row["description"], deadline=deadline,
                effort_min=row["effort_min"], impact={"low": 1, "medium": 2, "high": 3}[row["impact"]],
                blocked=bool(blockers), tags=[x.strip() for x in row["tags"].split(",") if x.strip()],
                blocked_by=blockers,
            ))
        db = connect_db()
        setting = db.execute("SELECT daily_budget FROM user_settings WHERE user_id=?", (g.user["id"],)).fetchone()
        db.close()
        budget = setting["daily_budget"] if setting else 120
        return build_plan(tasks, available_min=budget)

    @app.route("/")
    def index():
        return redirect(url_for("dashboard" if g.user else "login"))

    @app.route("/register", methods=["GET", "POST"])
    def register():
        if g.user:
            return redirect(url_for("dashboard"))
        if request.method == "POST":
            email = request.form.get("email", "").strip().lower()
            password = request.form.get("password", "")
            confirm = request.form.get("confirm_password", "")
            if len(email) > 254 or "@" not in email or "." not in email.rsplit("@", 1)[-1]:
                flash("Enter a valid email address.", "error")
            elif len(password) < 10:
                flash("Use a password with at least 10 characters.", "error")
            elif password != confirm:
                flash("The passwords do not match.", "error")
            else:
                db = connect_db()
                try:
                    cur = db.execute("INSERT INTO users(email,password_hash,created_at) VALUES(?,?,?)",
                                     (email, generate_password_hash(password), datetime.utcnow().isoformat()))
                    db.commit()
                    session.clear()
                    session["user_id"] = cur.lastrowid
                    session["csrf_token"] = secrets.token_urlsafe(32)
                    flash("Your account is ready. Add your first task.", "success")
                    return redirect(url_for("dashboard"))
                except sqlite3.IntegrityError:
                    flash("An account with that email already exists.", "error")
                finally:
                    db.close()
        return render_template("auth.html", mode="register")

    @app.route("/login", methods=["GET", "POST"])
    def login():
        if g.user:
            return redirect(url_for("dashboard"))
        if request.method == "POST":
            email = request.form.get("email", "").strip().lower()
            password = request.form.get("password", "")
            db = connect_db()
            attempt = db.execute("SELECT * FROM login_attempts WHERE email=?", (email,)).fetchone()
            now = datetime.utcnow()
            locked = bool(attempt and attempt["locked_until"] and datetime.fromisoformat(attempt["locked_until"]) > now)
            user = None if locked else db.execute("SELECT * FROM users WHERE email=?", (email,)).fetchone()
            valid = bool(user and check_password_hash(user["password_hash"], password))
            if valid:
                db.execute("DELETE FROM login_attempts WHERE email=?", (email,))
                db.commit(); db.close()
                session.clear()
                session["user_id"] = user["id"]
                session["csrf_token"] = secrets.token_urlsafe(32)
                flash("Welcome back.", "success")
                return redirect(url_for("dashboard"))
            failures = (attempt["failures"] if attempt else 0) + 1
            locked_until = (now + __import__('datetime').timedelta(minutes=15)).isoformat() if failures >= 5 else None
            db.execute("INSERT INTO login_attempts(email,failures,locked_until) VALUES(?,?,?) ON CONFLICT(email) DO UPDATE SET failures=excluded.failures, locked_until=excluded.locked_until", (email, failures, locked_until))
            db.commit(); db.close()
            flash("Sign-in temporarily locked. Try again in 15 minutes." if locked_until else "Email or password is incorrect.", "error")
        return render_template("auth.html", mode="login")

    @app.post("/logout")
    @login_required
    def logout():
        session.clear()
        flash("You have been signed out.", "info")
        return redirect(url_for("login"))

    @app.route("/dashboard")
    @login_required
    def dashboard():
        all_rows = user_tasks(include_completed=True)
        active = [r for r in all_rows if not r["completed"]]
        completed = [r for r in all_rows if r["completed"]]
        plan = make_plan(active)
        q = request.args.get("q", "").strip().lower()
        category = request.args.get("status", "active")
        visible = all_rows if category == "all" else completed if category == "completed" else active
        if q:
            visible = [r for r in visible if q in r["title"].lower() or q in r["description"].lower() or q in r["tags"].lower()]
        return render_template("dashboard.html", plan=plan, tasks=visible, active_count=len(active),
                               completed_count=len(completed), total_count=len(all_rows), q=q, status=category)

    def validate_task_form():
        title = request.form.get("title", "").strip()
        description = request.form.get("description", "").strip()
        deadline = request.form.get("deadline", "").strip() or None
        effort_raw = request.form.get("effort_min", "45").strip()
        impact = request.form.get("impact", "medium").strip().lower()
        blocked_by = request.form.get("blocked_by", "").strip()
        tags = request.form.get("tags", "").strip()
        recurrence = request.form.get("recurrence", "none").strip().lower()
        errors = []
        if not title or len(title) > 160: errors.append("Task title is required and must be 160 characters or fewer.")
        if len(description) > 2000: errors.append("Description must be 2,000 characters or fewer.")
        if deadline:
            try: date.fromisoformat(deadline)
            except ValueError: errors.append("Choose a valid deadline.")
        try: effort = int(effort_raw)
        except ValueError: effort = 0
        if effort < 5 or effort > 1440: errors.append("Effort must be between 5 and 1,440 minutes.")
        if impact not in {"low", "medium", "high"}: errors.append("Choose a valid impact level.")
        if recurrence not in {"none", "daily", "weekly", "monthly"}: errors.append("Choose a valid recurrence.")
        if len(blocked_by) > 500 or len(tags) > 300: errors.append("Dependency or tag text is too long.")
        return {"title": title, "description": description, "deadline": deadline, "effort_min": effort,
                "impact": impact, "blocked_by": blocked_by, "tags": tags, "recurrence": recurrence}, errors

    @app.route("/tasks/new", methods=["GET", "POST"])
    @login_required
    def new_task():
        if request.method == "POST":
            data, errors = validate_task_form()
            if errors:
                for error in errors: flash(error, "error")
                return render_template("task_form.html", mode="new", task=data)
            now = datetime.utcnow().isoformat()
            db = connect_db()
            db.execute("""INSERT INTO tasks(user_id,title,description,deadline,effort_min,impact,blocked_by,tags,recurrence,created_at,updated_at)
                          VALUES(?,?,?,?,?,?,?,?,?,?,?)""", (g.user["id"], data["title"], data["description"], data["deadline"],
                          data["effort_min"], data["impact"], data["blocked_by"], data["tags"], data["recurrence"], now, now))
            task_id = db.execute("SELECT last_insert_rowid()").fetchone()[0]
            db.execute("INSERT INTO activity_log(user_id,task_id,action,detail,created_at) VALUES(?,?,?,?,?)", (g.user["id"], task_id, "created", data["title"], now))
            db.commit(); db.close()
            flash("Task added and included in your prioritization plan.", "success")
            return redirect(url_for("dashboard"))
        return render_template("task_form.html", mode="new", task={})

    @app.route("/tasks/<int:task_id>/edit", methods=["GET", "POST"])
    @login_required
    def edit_task(task_id):
        row = owned_task(task_id)
        if request.method == "POST":
            data, errors = validate_task_form()
            if errors:
                for error in errors: flash(error, "error")
                return render_template("task_form.html", mode="edit", task=data)
            db = connect_db()
            db.execute("""UPDATE tasks SET title=?,description=?,deadline=?,effort_min=?,impact=?,blocked_by=?,tags=?,recurrence=?,updated_at=?
                          WHERE id=? AND user_id=?""", (data["title"], data["description"], data["deadline"], data["effort_min"],
                          data["impact"], data["blocked_by"], data["tags"], data["recurrence"], datetime.utcnow().isoformat(), task_id, g.user["id"]))
            db.execute("INSERT INTO activity_log(user_id,task_id,action,detail,created_at) VALUES(?,?,?,?,?)", (g.user["id"], task_id, "updated", data["title"], datetime.utcnow().isoformat()))
            db.commit(); db.close()
            flash("Task updated.", "success")
            return redirect(url_for("dashboard"))
        task = dict(row)
        return render_template("task_form.html", mode="edit", task=task)

    @app.post("/tasks/<int:task_id>/complete")
    @login_required
    def complete_task(task_id):
        row = owned_task(task_id)
        db = connect_db()
        now = datetime.utcnow()
        new_status = 0 if row["completed"] else 1
        db.execute("UPDATE tasks SET completed=?,updated_at=? WHERE id=? AND user_id=?",
                   (new_status, now.isoformat(), task_id, g.user["id"]))
        already_completed_before = db.execute("SELECT 1 FROM activity_log WHERE user_id=? AND task_id=? AND action='completed'", (g.user["id"], task_id)).fetchone()
        if new_status and row["recurrence"] != "none" and not already_completed_before:
            from calendar import monthrange
            current_deadline = date.fromisoformat(row["deadline"]) if row["deadline"] else date.today()
            if row["recurrence"] == "daily": next_deadline = current_deadline + __import__('datetime').timedelta(days=1)
            elif row["recurrence"] == "weekly": next_deadline = current_deadline + __import__('datetime').timedelta(days=7)
            else:
                year = current_deadline.year + (current_deadline.month == 12)
                month = 1 if current_deadline.month == 12 else current_deadline.month + 1
                next_deadline = date(year, month, min(current_deadline.day, monthrange(year, month)[1]))
            db.execute("INSERT INTO tasks(user_id,title,description,deadline,effort_min,impact,blocked_by,tags,recurrence,created_at,updated_at) VALUES(?,?,?,?,?,?,?,?,?,?,?)",
                       (g.user["id"], row["title"], row["description"], next_deadline.isoformat(), row["effort_min"], row["impact"], row["blocked_by"], row["tags"], row["recurrence"], now.isoformat(), now.isoformat()))
        db.execute("INSERT INTO activity_log(user_id,task_id,action,detail,created_at) VALUES(?,?,?,?,?)", (g.user["id"], task_id, "completed" if new_status else "reopened", row["title"], now.isoformat()))
        db.commit(); db.close()
        flash("Task marked as " + ("active." if row["completed"] else "completed."), "success")
        return redirect(url_for("dashboard"))

    @app.post("/tasks/<int:task_id>/delete")
    @login_required
    def delete_task(task_id):
        row = owned_task(task_id)
        db = connect_db()
        db.execute("INSERT INTO activity_log(user_id,task_id,action,detail,created_at) VALUES(?,?,?,?,?)", (g.user["id"], task_id, "deleted", row["title"], datetime.utcnow().isoformat()))
        db.execute("DELETE FROM tasks WHERE id=? AND user_id=?", (task_id, g.user["id"]))
        db.commit(); db.close()
        flash("Task deleted.", "info")
        return redirect(url_for("dashboard"))

    @app.route("/reports")
    @login_required
    def reports():
        db = connect_db()
        rows = db.execute("SELECT completed, COUNT(*) AS n FROM tasks WHERE user_id=? GROUP BY completed", (g.user["id"],)).fetchall()
        counts = {int(r["completed"]): r["n"] for r in rows}
        since = (datetime.utcnow() - __import__('datetime').timedelta(days=7)).isoformat()
        week_done = db.execute("SELECT COUNT(DISTINCT a.task_id) FROM activity_log a JOIN tasks t ON t.id=a.task_id AND t.user_id=a.user_id WHERE a.user_id=? AND a.action='completed' AND a.created_at>=? AND t.completed=1", (g.user["id"], since)).fetchone()[0]
        recent = db.execute("SELECT action,detail,created_at FROM activity_log WHERE user_id=? ORDER BY id DESC LIMIT 12", (g.user["id"],)).fetchall()
        daily = db.execute("SELECT day, COUNT(*) AS total FROM (SELECT a.task_id, substr(MAX(a.created_at),1,10) AS day FROM activity_log a JOIN tasks t ON t.id=a.task_id AND t.user_id=a.user_id WHERE a.user_id=? AND a.action='completed' AND a.created_at>=? AND t.completed=1 GROUP BY a.task_id) GROUP BY day ORDER BY day", (g.user["id"], since)).fetchall()
        db.close()
        total = counts.get(0, 0) + counts.get(1, 0)
        return render_template("reports.html", active=counts.get(0, 0), completed=counts.get(1, 0), total=total, week_done=week_done, recent=recent, daily=daily)

    @app.route("/settings", methods=["GET", "POST"])
    @login_required
    def settings():
        db = connect_db()
        if request.method == "POST":
            try: budget = int(request.form.get("daily_budget", "120"))
            except ValueError: budget = 0
            if not 15 <= budget <= 1440:
                flash("Daily focus budget must be between 15 and 1,440 minutes.", "error")
            else:
                db.execute("INSERT INTO user_settings(user_id,daily_budget) VALUES(?,?) ON CONFLICT(user_id) DO UPDATE SET daily_budget=excluded.daily_budget", (g.user["id"], budget))
                db.commit(); flash("Your daily focus budget was updated.", "success")
        setting = db.execute("SELECT daily_budget FROM user_settings WHERE user_id=?", (g.user["id"],)).fetchone()
        db.close()
        return render_template("settings.html", daily_budget=setting["daily_budget"] if setting else 120)

    @app.route("/export/<kind>")
    @login_required
    def export_data(kind):
        import csv, io, json
        db = connect_db(); rows = db.execute("SELECT title,description,deadline,effort_min,impact,blocked_by,tags,recurrence,completed,created_at,updated_at FROM tasks WHERE user_id=? ORDER BY created_at", (g.user["id"],)).fetchall(); db.close()
        records = [dict(row) for row in rows]
        if kind == "json":
            from flask import Response
            return Response(json.dumps(records, indent=2), mimetype="application/json", headers={"Content-Disposition":"attachment; filename=prioritize-tasks.json"})
        if kind == "csv":
            output = io.StringIO(); writer = csv.DictWriter(output, fieldnames=list(records[0].keys()) if records else ["title","description","deadline","effort_min","impact","blocked_by","tags","recurrence","completed","created_at","updated_at"]); writer.writeheader()
            # Prevent spreadsheet formula execution when user-controlled text is opened in spreadsheet software.
            for record in records:
                for key, value in record.items():
                    if isinstance(value, str) and value[:1] in {"=", "+", "-", "@", "\t", "\r"}:
                        record[key] = "'" + value
            writer.writerows(records)
            from flask import Response
            return Response(output.getvalue(), mimetype="text/csv", headers={"Content-Disposition":"attachment; filename=prioritize-tasks.csv"})
        abort(404)

    @app.route("/health")
    def health():
        return {"status": "ok", "service": "daily-task-prioritization-agent"}

    @app.errorhandler(400)
    def bad_request(error):
        return render_template("error.html", code=400, message=getattr(error, "description", "Bad request.")), 400

    @app.errorhandler(404)
    def not_found(error):
        return render_template("error.html", code=404, message="The page or task could not be found."), 404

    return app


app = create_app()

if __name__ == "__main__":
    app.run(host="127.0.0.1", port=int(os.environ.get("PORT", 5000)), debug=False)
