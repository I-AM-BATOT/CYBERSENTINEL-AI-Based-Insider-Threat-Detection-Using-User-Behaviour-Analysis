"""Small SQLite layer for accounts and alert triage status (stdlib only)."""
import sqlite3
from contextlib import contextmanager
from datetime import datetime, timezone

from .config import settings
from .security import hash_password

VALID_STATUSES = ("open", "investigating", "resolved", "false_positive")


@contextmanager
def connect():
    conn = sqlite3.connect(settings.db_path)
    conn.row_factory = sqlite3.Row
    try:
        yield conn
        conn.commit()
    finally:
        conn.close()


def init_db() -> None:
    with connect() as db:
        db.execute("""CREATE TABLE IF NOT EXISTS accounts (
            username TEXT PRIMARY KEY, password_hash TEXT NOT NULL, role TEXT NOT NULL,
            full_name TEXT NOT NULL)""")
        db.execute("""CREATE TABLE IF NOT EXISTS alert_status (
            alert_id TEXT PRIMARY KEY, status TEXT NOT NULL, note TEXT,
            updated_by TEXT NOT NULL, updated_at TEXT NOT NULL)""")
        db.execute("""CREATE TABLE IF NOT EXISTS live_alerts (
            id INTEGER PRIMARY KEY AUTOINCREMENT, alert_id TEXT NOT NULL, user TEXT NOT NULL, day TEXT NOT NULL,
            severity TEXT NOT NULL, risk_score REAL NOT NULL, partial_day INTEGER NOT NULL,
            created_at TEXT NOT NULL, payload TEXT NOT NULL)""")
        db.execute("""CREATE TABLE IF NOT EXISTS employees (
            employee_id TEXT PRIMARY KEY, full_name TEXT NOT NULL, department TEXT NOT NULL,
            created_by TEXT NOT NULL, created_at TEXT NOT NULL, sim_next TEXT NOT NULL)""")
        if db.execute("SELECT COUNT(*) FROM accounts").fetchone()[0] == 0:
            db.executemany(
                "INSERT INTO accounts VALUES (?,?,?,?)",
                [("admin", hash_password(settings.admin_password), "admin", "System Administrator"),
                 ("analyst", hash_password(settings.analyst_password), "analyst", "Security Analyst")],
            )


def get_account(username: str):
    with connect() as db:
        return db.execute("SELECT * FROM accounts WHERE username = ?", (username,)).fetchone()


def all_statuses() -> dict:
    with connect() as db:
        rows = db.execute("SELECT alert_id, status, note, updated_by, updated_at FROM alert_status").fetchall()
    return {r["alert_id"]: dict(r) for r in rows}


def get_status(alert_id: str) -> dict | None:
    with connect() as db:
        row = db.execute("SELECT * FROM alert_status WHERE alert_id = ?", (alert_id,)).fetchone()
    return dict(row) if row else None


def set_status(alert_id: str, status: str, note: str | None, username: str) -> dict:
    now = datetime.now(timezone.utc).isoformat(timespec="seconds")
    with connect() as db:
        db.execute(
            "INSERT INTO alert_status (alert_id, status, note, updated_by, updated_at) VALUES (?,?,?,?,?) "
            "ON CONFLICT(alert_id) DO UPDATE SET status=excluded.status, note=excluded.note, "
            "updated_by=excluded.updated_by, updated_at=excluded.updated_at",
            (alert_id, status, note, username, now),
        )
    return {"alert_id": alert_id, "status": status, "note": note, "updated_by": username, "updated_at": now}


# ---------------------------------------------------------------- live (real-time) alerts
def insert_live_alert(payload: dict) -> int:
    import json
    now = datetime.now(timezone.utc).isoformat(timespec="seconds")
    with connect() as db:
        cur = db.execute(
            "INSERT INTO live_alerts (alert_id, user, day, severity, risk_score, partial_day, created_at, payload) "
            "VALUES (?,?,?,?,?,?,?,?)",
            (payload["alert_id"], payload["user"], payload["day"], payload["severity"], payload["risk_score"],
             int(payload["partial_day"]), now, json.dumps(payload)))
        return int(cur.lastrowid)


def recent_live_alerts(limit: int = 50, severity: str | None = None) -> list[dict]:
    import json
    sql, args = "SELECT id, created_at, payload FROM live_alerts", []
    if severity:
        sql += " WHERE severity = ?"
        args.append(severity)
    sql += " ORDER BY id DESC LIMIT ?"
    args.append(limit)
    with connect() as db:
        rows = db.execute(sql, args).fetchall()
    return [{**json.loads(r["payload"]), "id": r["id"], "created_at": r["created_at"]} for r in rows]


def latest_live_alert(alert_id: str) -> dict | None:
    import json
    with connect() as db:
        r = db.execute("SELECT id, created_at, payload FROM live_alerts WHERE alert_id = ? ORDER BY id DESC LIMIT 1",
                       (alert_id,)).fetchone()
    return {**json.loads(r["payload"]), "id": r["id"], "created_at": r["created_at"]} if r else None


def clear_live_alerts() -> None:
    with connect() as db:
        db.execute("DELETE FROM live_alerts")


# ---------------------------------------------------------------- monitored employees
def add_employee(employee_id: str, full_name: str, department: str, username: str, sim_next: str) -> None:
    now = datetime.now(timezone.utc).isoformat(timespec="seconds")
    with connect() as db:
        db.execute("INSERT INTO employees VALUES (?,?,?,?,?,?)", (employee_id, full_name, department, username, now, sim_next))


def get_employee(employee_id: str) -> dict | None:
    with connect() as db:
        row = db.execute("SELECT * FROM employees WHERE employee_id = ?", (employee_id,)).fetchone()
    return dict(row) if row else None


def list_employees() -> list[dict]:
    with connect() as db:
        return [dict(r) for r in db.execute("SELECT * FROM employees ORDER BY created_at DESC").fetchall()]


def set_sim_next(employee_id: str, day: str) -> None:
    with connect() as db:
        db.execute("UPDATE employees SET sim_next = ? WHERE employee_id = ?", (day, employee_id))


def delete_employee(employee_id: str) -> None:
    with connect() as db:
        db.execute("DELETE FROM employees WHERE employee_id = ?", (employee_id,))
