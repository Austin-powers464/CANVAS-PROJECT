"""SQLite storage for cached assignments and app settings.

Canvas is the source of truth: this database is just a local cache that
gets rebuilt on every refresh, plus a small settings table and a table for
tracking which notifications have already been sent (so we don't spam the
user every refresh cycle).
"""

import sqlite3
from contextlib import contextmanager
from datetime import datetime, timezone

from config import DATABASE_PATH, DEFAULT_SETTINGS


@contextmanager
def get_connection():
    conn = sqlite3.connect(DATABASE_PATH)
    conn.row_factory = sqlite3.Row
    try:
        yield conn
        conn.commit()
    finally:
        conn.close()


def init_db() -> None:
    with get_connection() as conn:
        conn.execute(
            """
            CREATE TABLE IF NOT EXISTS assignments (
                id INTEGER PRIMARY KEY AUTOINCREMENT,
                canvas_assignment_id INTEGER NOT NULL,
                course_id INTEGER NOT NULL,
                course_name TEXT NOT NULL,
                name TEXT NOT NULL,
                due_at TEXT,
                html_url TEXT,
                submission_status TEXT,
                priority_score INTEGER DEFAULT 0,
                last_checked TEXT,
                UNIQUE(canvas_assignment_id)
            )
            """
        )
        conn.execute(
            """
            CREATE TABLE IF NOT EXISTS settings (
                key TEXT PRIMARY KEY,
                value TEXT
            )
            """
        )
        conn.execute(
            """
            CREATE TABLE IF NOT EXISTS notification_log (
                canvas_assignment_id INTEGER NOT NULL,
                notification_type TEXT NOT NULL,
                sent_at TEXT NOT NULL,
                PRIMARY KEY (canvas_assignment_id, notification_type)
            )
            """
        )
        conn.execute(
            """
            CREATE TABLE IF NOT EXISTS course_grades (
                course_id INTEGER PRIMARY KEY,
                course_name TEXT NOT NULL,
                current_score REAL,
                current_grade TEXT,
                last_checked TEXT
            )
            """
        )
        conn.execute(
            """
            CREATE TABLE IF NOT EXISTS assignment_grades (
                canvas_assignment_id INTEGER PRIMARY KEY,
                course_id INTEGER NOT NULL,
                course_name TEXT NOT NULL,
                name TEXT NOT NULL,
                score REAL,
                points_possible REAL,
                grade TEXT,
                graded_at TEXT,
                html_url TEXT,
                last_checked TEXT
            )
            """
        )
        conn.execute(
            """
            CREATE TABLE IF NOT EXISTS manual_assignments (
                id INTEGER PRIMARY KEY AUTOINCREMENT,
                name TEXT NOT NULL,
                course_name TEXT,
                due_at TEXT,
                completed INTEGER NOT NULL DEFAULT 0,
                created_at TEXT NOT NULL
            )
            """
        )

        for key, value in DEFAULT_SETTINGS.items():
            conn.execute(
                "INSERT OR IGNORE INTO settings (key, value) VALUES (?, ?)",
                (key, str(value)),
            )


def replace_assignments(assignments: list[dict]) -> None:
    """Rebuild the assignments table from a fresh list fetched from Canvas.

    Canvas is the source of truth, so we don't try to diff/merge -- we just
    clear the table and insert the current incomplete list every refresh.
    """
    with get_connection() as conn:
        conn.execute("DELETE FROM assignments")
        conn.executemany(
            """
            INSERT INTO assignments (
                canvas_assignment_id, course_id, course_name, name,
                due_at, html_url, submission_status, priority_score, last_checked
            ) VALUES (:canvas_assignment_id, :course_id, :course_name, :name,
                      :due_at, :html_url, :submission_status, :priority_score, :last_checked)
            """,
            assignments,
        )


def get_all_assignments() -> list[sqlite3.Row]:
    with get_connection() as conn:
        cursor = conn.execute(
            "SELECT * FROM assignments ORDER BY (due_at IS NULL), due_at ASC, priority_score DESC"
        )
        return cursor.fetchall()


def get_setting(key: str) -> str | None:
    with get_connection() as conn:
        row = conn.execute("SELECT value FROM settings WHERE key = ?", (key,)).fetchone()
        return row["value"] if row else None


def set_setting(key: str, value) -> None:
    with get_connection() as conn:
        conn.execute(
            "INSERT INTO settings (key, value) VALUES (?, ?) "
            "ON CONFLICT(key) DO UPDATE SET value = excluded.value",
            (key, str(value)),
        )


def get_all_settings() -> dict:
    with get_connection() as conn:
        rows = conn.execute("SELECT key, value FROM settings").fetchall()
        return {row["key"]: row["value"] for row in rows}


def was_notification_sent(canvas_assignment_id: int, notification_type: str) -> bool:
    with get_connection() as conn:
        row = conn.execute(
            "SELECT 1 FROM notification_log WHERE canvas_assignment_id = ? AND notification_type = ?",
            (canvas_assignment_id, notification_type),
        ).fetchone()
        return row is not None


def mark_notification_sent(canvas_assignment_id: int, notification_type: str, sent_at: str) -> None:
    with get_connection() as conn:
        conn.execute(
            "INSERT OR REPLACE INTO notification_log (canvas_assignment_id, notification_type, sent_at) "
            "VALUES (?, ?, ?)",
            (canvas_assignment_id, notification_type, sent_at),
        )


def clear_stale_notifications(active_assignment_ids: list[int]) -> None:
    """Remove notification history for assignments no longer incomplete,
    so if they become incomplete again later (e.g. resubmission required)
    the user gets notified again."""
    with get_connection() as conn:
        if not active_assignment_ids:
            conn.execute("DELETE FROM notification_log")
            return
        placeholders = ",".join("?" for _ in active_assignment_ids)
        conn.execute(
            f"DELETE FROM notification_log WHERE canvas_assignment_id NOT IN ({placeholders})",
            active_assignment_ids,
        )


def replace_course_grades(course_grades: list[dict]) -> None:
    """Rebuild the course_grades table from a fresh list fetched from
    Canvas. Same full-rebuild approach as replace_assignments."""
    with get_connection() as conn:
        conn.execute("DELETE FROM course_grades")
        conn.executemany(
            """
            INSERT OR REPLACE INTO course_grades (
                course_id, course_name, current_score, current_grade, last_checked
            ) VALUES (:course_id, :course_name, :current_score, :current_grade, :last_checked)
            """,
            course_grades,
        )


def get_all_course_grades() -> list[sqlite3.Row]:
    with get_connection() as conn:
        cursor = conn.execute("SELECT * FROM course_grades ORDER BY course_name ASC")
        return cursor.fetchall()


def replace_assignment_grades(assignment_grades: list[dict]) -> None:
    """Rebuild the assignment_grades table from a fresh list fetched from
    Canvas. Same full-rebuild approach as replace_assignments."""
    with get_connection() as conn:
        conn.execute("DELETE FROM assignment_grades")
        conn.executemany(
            """
            INSERT OR REPLACE INTO assignment_grades (
                canvas_assignment_id, course_id, course_name, name,
                score, points_possible, grade, graded_at, html_url, last_checked
            ) VALUES (:canvas_assignment_id, :course_id, :course_name, :name,
                      :score, :points_possible, :grade, :graded_at, :html_url, :last_checked)
            """,
            assignment_grades,
        )


def get_all_assignment_grades() -> list[sqlite3.Row]:
    with get_connection() as conn:
        cursor = conn.execute(
            "SELECT * FROM assignment_grades ORDER BY course_id ASC, name ASC"
        )
        return cursor.fetchall()


def add_manual_assignment(name: str, course_name: str | None, due_at: str | None) -> int:
    with get_connection() as conn:
        cursor = conn.execute(
            "INSERT INTO manual_assignments (name, course_name, due_at, completed, created_at) "
            "VALUES (?, ?, ?, 0, ?)",
            (name, course_name, due_at, datetime.now(timezone.utc).isoformat()),
        )
        return cursor.lastrowid


def get_active_manual_assignments() -> list[sqlite3.Row]:
    with get_connection() as conn:
        cursor = conn.execute(
            "SELECT * FROM manual_assignments WHERE completed = 0 "
            "ORDER BY (due_at IS NULL), due_at ASC"
        )
        return cursor.fetchall()


def mark_manual_assignment_complete(manual_id: int) -> None:
    with get_connection() as conn:
        conn.execute(
            "UPDATE manual_assignments SET completed = 1 WHERE id = ?",
            (manual_id,),
        )
