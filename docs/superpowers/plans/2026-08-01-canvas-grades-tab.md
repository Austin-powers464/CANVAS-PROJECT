# Canvas Grades Tab Implementation Plan

> **For agentic workers:** REQUIRED SUB-SKILL: Use superpowers:subagent-driven-development (recommended) or superpowers:executing-plans to implement this plan task-by-task. Steps use checkbox (`- [ ]`) syntax for tracking.

**Goal:** Add a "Grades" tab to the Canvas Agent desktop app that shows each course's overall grade plus its graded-assignment breakdown, pulled from the real Canvas LMS API (Infinite Campus has no supported self-service API — see `docs/superpowers/specs/2026-08-01-canvas-grades-tab-design.md`).

**Architecture:** Extend the existing sync cycle (`core/sync.py`) to also collect graded assignments (currently discarded) and fetch course-level enrollment grades in one extra API call. Persist both to two new SQLite tables, rebuilt every sync like the existing `assignments` table. Add a tab toggle to the existing always-open window that swaps the rendered list between assignment cards and new per-course grade sections. Fire a one-time desktop notification per newly-graded assignment, reusing the existing notification-dedup table.

**Tech Stack:** Python 3.14, customtkinter (GUI), requests (Canvas REST calls), sqlite3 (local cache), plyer (desktop notifications), pytest (new, dev-only, for this feature's tests).

## Global Constraints

- Python 3.14, existing venv at `canvas-agent/venv` — use `venv/Scripts/python.exe` for everything (installs, running tests, running the app).
- Add `pytest` as a **dev-only** dependency in a new `canvas-agent/requirements-dev.txt`, separate from `requirements.txt` — `CanvasAgent.spec`'s `Analysis(['app.py'], ...)` only bundles what `app.py` actually imports, so this doesn't touch the built `.exe`, but keeping it out of `requirements.txt` keeps prod installs clean.
- Tests run from the `canvas-agent/` directory: `venv/Scripts/python.exe -m pytest`. A `canvas-agent/pytest.ini` sets `pythonpath = .` and `testpaths = tests` so `from storage import database`-style absolute imports resolve without editing `sys.path` in test files.
- Canvas remains the source of truth: the two new grade tables are fully rebuilt (delete-all-then-insert) on every sync — no diff/merge logic, matching the existing `assignments` table pattern in `storage/database.py`.
- No re-notification when a previously-posted grade later changes (regrades) — matches the existing "new assignment" notification, which also never re-fires on changes.
- Match existing code style: short module-level docstring naming the real Canvas endpoint it wraps, minimal inline comments (only for non-obvious *why*), no type-hint-only or docstring bloat.

---

### Task 1: Test infrastructure + grades storage schema

**Files:**
- Create: `canvas-agent/requirements-dev.txt`
- Create: `canvas-agent/pytest.ini`
- Create: `canvas-agent/tests/conftest.py`
- Create: `canvas-agent/tests/storage/test_grades.py`
- Modify: `canvas-agent/storage/database.py`

**Interfaces:**
- Produces (used by Tasks 4, 5, 8, and their tests):
  - `database.replace_course_grades(course_grades: list[dict]) -> None` — each dict has keys `course_id, course_name, current_score, current_grade, last_checked`.
  - `database.replace_assignment_grades(assignment_grades: list[dict]) -> None` — each dict has keys `canvas_assignment_id, course_id, course_name, name, score, points_possible, grade, graded_at, html_url, last_checked`.
  - `database.get_all_course_grades() -> list[sqlite3.Row]`
  - `database.get_all_assignment_grades() -> list[sqlite3.Row]`
  - pytest fixture `db` (in `tests/conftest.py`) — isolates every test's SQLite file to a temp path and returns the `storage.database` module with `init_db()` already called.

- [ ] **Step 1: Add pytest as a dev dependency and install it**

Create `canvas-agent/requirements-dev.txt`:
```
pytest==8.3.4
```

Run:
```
canvas-agent/venv/Scripts/python.exe -m pip install -r canvas-agent/requirements-dev.txt
```

- [ ] **Step 2: Add pytest config**

Create `canvas-agent/pytest.ini`:
```ini
[pytest]
pythonpath = .
testpaths = tests
```

- [ ] **Step 3: Add the DB-isolation fixture**

Create `canvas-agent/tests/conftest.py`:
```python
import pytest

from storage import database


@pytest.fixture
def db(tmp_path, monkeypatch):
    monkeypatch.setattr(database, "DATABASE_PATH", str(tmp_path / "test.db"))
    database.init_db()
    return database
```

- [ ] **Step 4: Write the failing tests**

Create `canvas-agent/tests/storage/test_grades.py`:
```python
def test_replace_and_get_course_grades(db):
    db.replace_course_grades([
        {"course_id": 1001, "course_name": "Physics 101", "current_score": 91.4,
         "current_grade": "A-", "last_checked": "2026-08-01T00:00:00+00:00"},
    ])

    rows = db.get_all_course_grades()

    assert len(rows) == 1
    assert rows[0]["course_id"] == 1001
    assert rows[0]["current_grade"] == "A-"


def test_replace_course_grades_clears_previous_rows(db):
    db.replace_course_grades([
        {"course_id": 1001, "course_name": "Physics 101", "current_score": 91.4,
         "current_grade": "A-", "last_checked": "2026-08-01T00:00:00+00:00"},
    ])
    db.replace_course_grades([
        {"course_id": 1002, "course_name": "AP Calculus", "current_score": 84.2,
         "current_grade": "B", "last_checked": "2026-08-01T00:00:00+00:00"},
    ])

    rows = db.get_all_course_grades()

    assert len(rows) == 1
    assert rows[0]["course_id"] == 1002


def test_replace_and_get_assignment_grades(db):
    db.replace_assignment_grades([
        {"canvas_assignment_id": 5006, "course_id": 1003, "course_name": "English Literature",
         "name": "Essay Draft 2", "score": 45, "points_possible": 50, "grade": "45",
         "graded_at": "2026-07-30T12:00:00Z", "html_url": "https://canvas.example.edu/x",
         "last_checked": "2026-08-01T00:00:00+00:00"},
    ])

    rows = db.get_all_assignment_grades()

    assert len(rows) == 1
    assert rows[0]["canvas_assignment_id"] == 5006
    assert rows[0]["score"] == 45
    assert rows[0]["points_possible"] == 50
```

- [ ] **Step 5: Run tests to verify they fail**

Run: `canvas-agent/venv/Scripts/python.exe -m pytest tests/storage/test_grades.py -v` (from `canvas-agent/`)
Expected: FAIL with `AttributeError: module 'storage.database' has no attribute 'replace_course_grades'`

- [ ] **Step 6: Implement the schema and CRUD functions**

In `canvas-agent/storage/database.py`, add the two `CREATE TABLE` statements inside `init_db()`, right after the existing `notification_log` table creation (before the `DEFAULT_SETTINGS` loop):
```python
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
```

Then add these functions at the end of the file (after `clear_stale_notifications`):
```python
def replace_course_grades(course_grades: list[dict]) -> None:
    """Rebuild the course_grades table from a fresh list fetched from
    Canvas. Same full-rebuild approach as replace_assignments."""
    with get_connection() as conn:
        conn.execute("DELETE FROM course_grades")
        conn.executemany(
            """
            INSERT INTO course_grades (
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
            INSERT INTO assignment_grades (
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
```

- [ ] **Step 7: Run tests to verify they pass**

Run: `canvas-agent/venv/Scripts/python.exe -m pytest tests/storage/test_grades.py -v`
Expected: PASS (3 passed)

- [ ] **Step 8: Commit**

```bash
git add canvas-agent/requirements-dev.txt canvas-agent/pytest.ini canvas-agent/tests/conftest.py canvas-agent/tests/storage/test_grades.py canvas-agent/storage/database.py
git commit -m "feat: add course_grades and assignment_grades storage tables"
```

---

### Task 2: Mock data for grades

**Files:**
- Modify: `canvas-agent/canvas/mock_data.py`
- Create: `canvas-agent/tests/canvas/test_mock_data.py`

**Interfaces:**
- Consumes: nothing new.
- Produces (used by Task 3 and manual verification):
  - `mock_data.get_mock_enrollment_grades() -> list[dict]` — one entry per mock course, each `{"course_id": int, "current_score": float, "current_grade": str}`.
  - The existing graded mock submission (course `1003`, assignment `5006`) now includes `score` and `grade`; the corresponding mock assignment includes `points_possible`.

- [ ] **Step 1: Write the failing tests**

Create `canvas-agent/tests/canvas/test_mock_data.py`:
```python
from canvas import mock_data


def test_get_mock_enrollment_grades_covers_every_mock_course():
    course_ids = {c["id"] for c in mock_data.get_mock_courses()}
    grade_course_ids = {g["course_id"] for g in mock_data.get_mock_enrollment_grades()}

    assert grade_course_ids == course_ids


def test_mock_enrollment_grades_have_score_and_letter_grade():
    for grade in mock_data.get_mock_enrollment_grades():
        assert isinstance(grade["current_score"], (int, float))
        assert isinstance(grade["current_grade"], str)


def test_graded_mock_submission_has_a_score():
    submission = mock_data.get_mock_submission(1003, 5006)

    assert submission["workflow_state"] == "graded"
    assert submission["score"] == 45


def test_graded_mock_assignment_has_points_possible():
    assignments = mock_data.get_mock_assignments(1003)
    essay = next(a for a in assignments if a["id"] == 5006)

    assert essay["points_possible"] == 50
```

- [ ] **Step 2: Run tests to verify they fail**

Run: `canvas-agent/venv/Scripts/python.exe -m pytest tests/canvas/test_mock_data.py -v`
Expected: FAIL with `AttributeError: module 'canvas.mock_data' has no attribute 'get_mock_enrollment_grades'`

- [ ] **Step 3: Implement the mock data additions**

In `canvas-agent/canvas/mock_data.py`, add `"points_possible": 50` to the assignment dict with `"id": 5006` (course 1003's "Essay Draft 2"), so it reads:
```python
        {
            "id": 5006,
            "course_id": 1003,
            "name": "Essay Draft 2",
            "due_at": _iso(timedelta(days=5)),
            "html_url": "https://canvas.example.edu/courses/1003/assignments/5006",
            "submission_types": ["online_text_entry"],
            "points_possible": 50,
        },
```

Change the `(1003, 5006)` entry in `_MOCK_SUBMISSIONS` from:
```python
    (1003, 5006): {"workflow_state": "graded", "submitted_at": _iso(timedelta(days=-2))},
```
to:
```python
    (1003, 5006): {
        "workflow_state": "graded",
        "submitted_at": _iso(timedelta(days=-2)),
        "score": 45,
        "grade": "45",
        "graded_at": _iso(timedelta(days=-1)),
    },
```

Add this after `_MOCK_SUBMISSIONS` and before `get_mock_courses()`:
```python
_MOCK_ENROLLMENT_GRADES = [
    {"course_id": 1001, "current_score": 91.4, "current_grade": "A-"},
    {"course_id": 1002, "current_score": 84.2, "current_grade": "B"},
    {"course_id": 1003, "current_score": 95.0, "current_grade": "A"},
]
```

Add this function at the end of the file:
```python
def get_mock_enrollment_grades() -> list[dict]:
    return _MOCK_ENROLLMENT_GRADES
```

- [ ] **Step 4: Run tests to verify they pass**

Run: `canvas-agent/venv/Scripts/python.exe -m pytest tests/canvas/test_mock_data.py -v`
Expected: PASS (4 passed)

- [ ] **Step 5: Commit**

```bash
git add canvas-agent/canvas/mock_data.py canvas-agent/tests/canvas/test_mock_data.py
git commit -m "feat: add mock enrollment grades and scores to mock data"
```

---

### Task 3: `canvas/grades.py` — fetch enrollment (course-level) grades

**Files:**
- Create: `canvas-agent/canvas/grades.py`
- Create: `canvas-agent/tests/canvas/test_grades.py`

**Interfaces:**
- Consumes: `canvas.mock_data.get_mock_enrollment_grades()` (Task 2), `canvas.mode.is_mock_mode()`, `canvas.client.CanvasClient.get(path, params=None)`.
- Produces (used by Task 4): `grades.get_enrollment_grades(client: CanvasClient | None) -> list[dict]` — each dict has keys `course_id, current_score, current_grade`.

- [ ] **Step 1: Write the failing tests**

Create `canvas-agent/tests/canvas/test_grades.py`:
```python
from canvas import grades


class FakeClient:
    def __init__(self, response):
        self._response = response
        self.requested_path = None
        self.requested_params = None

    def get(self, path, params=None):
        self.requested_path = path
        self.requested_params = params
        return self._response


def test_get_enrollment_grades_mock_mode(monkeypatch):
    monkeypatch.setattr("canvas.grades.is_mock_mode", lambda: True)

    result = grades.get_enrollment_grades(None)

    assert {g["course_id"] for g in result} == {1001, 1002, 1003}


def test_get_enrollment_grades_real_mode_maps_response(monkeypatch):
    monkeypatch.setattr("canvas.grades.is_mock_mode", lambda: False)
    fake_client = FakeClient([
        {"course_id": 1001, "type": "StudentEnrollment",
         "grades": {"current_score": 91.4, "current_grade": "A-"}},
        {"course_id": 1002, "type": "StudentEnrollment",
         "grades": {"current_score": 84.2, "current_grade": "B"}},
    ])

    result = grades.get_enrollment_grades(fake_client)

    assert result == [
        {"course_id": 1001, "current_score": 91.4, "current_grade": "A-"},
        {"course_id": 1002, "current_score": 84.2, "current_grade": "B"},
    ]
    assert fake_client.requested_path == "/api/v1/users/self/enrollments"
```

- [ ] **Step 2: Run tests to verify they fail**

Run: `canvas-agent/venv/Scripts/python.exe -m pytest tests/canvas/test_grades.py -v`
Expected: FAIL with `ModuleNotFoundError: No module named 'canvas.grades'`

- [ ] **Step 3: Implement `canvas/grades.py`**

Create `canvas-agent/canvas/grades.py`:
```python
"""Get the student's overall grade for each active course.

Real endpoint: GET /api/v1/users/self/enrollments
"""

from canvas.client import CanvasClient
from canvas.mock_data import get_mock_enrollment_grades
from canvas.mode import is_mock_mode


def get_enrollment_grades(client: CanvasClient | None) -> list[dict]:
    if is_mock_mode():
        return get_mock_enrollment_grades()

    enrollments = client.get(
        "/api/v1/users/self/enrollments",
        params={"state[]": "active", "type[]": "StudentEnrollment", "per_page": 100},
    )

    return [
        {
            "course_id": enrollment["course_id"],
            "current_score": enrollment.get("grades", {}).get("current_score"),
            "current_grade": enrollment.get("grades", {}).get("current_grade"),
        }
        for enrollment in enrollments
    ]
```

- [ ] **Step 4: Run tests to verify they pass**

Run: `canvas-agent/venv/Scripts/python.exe -m pytest tests/canvas/test_grades.py -v`
Expected: PASS (2 passed)

- [ ] **Step 5: Commit**

```bash
git add canvas-agent/canvas/grades.py canvas-agent/tests/canvas/test_grades.py
git commit -m "feat: add canvas/grades.py to fetch per-course enrollment grades"
```

---

### Task 4: Extend `core/sync.py` to collect and persist grades

**Files:**
- Modify: `canvas-agent/core/sync.py`
- Create: `canvas-agent/tests/core/test_sync.py`

**Interfaces:**
- Consumes: `canvas.grades.get_enrollment_grades` (Task 3), `database.replace_course_grades` / `database.replace_assignment_grades` (Task 1), `core.status.AssignmentStatus.GRADED`, `core.status.is_incomplete`.
- Produces (used by Task 8): `sync.sync_with_canvas(client=None) -> dict` now returns `{"incomplete": list[dict], "course_grades": list[dict], "assignment_grades": list[dict]}` (previously returned just the incomplete list).

- [ ] **Step 1: Write the failing tests**

Create `canvas-agent/tests/core/test_sync.py`:
```python
from core import sync


def _course(course_id, name):
    return {"id": course_id, "name": name}


def _assignment(assignment_id, course_id, name, due_at=None, points_possible=None):
    return {
        "id": assignment_id,
        "course_id": course_id,
        "name": name,
        "due_at": due_at,
        "points_possible": points_possible,
        "html_url": f"https://canvas.example.edu/courses/{course_id}/assignments/{assignment_id}",
        "submission_types": ["online_upload"],
    }


def test_sync_splits_incomplete_and_graded_assignments(db, monkeypatch):
    monkeypatch.setattr(sync, "get_active_courses", lambda client: [_course(1001, "Physics 101")])
    monkeypatch.setattr(
        sync,
        "get_assignments",
        lambda client, course_id: [
            _assignment(5001, 1001, "Lab Report 4", due_at="2026-08-05T23:59:00Z"),
            _assignment(5002, 1001, "Lab Report 3", points_possible=50),
        ],
    )

    def fake_get_submission(client, course_id, assignment_id):
        if assignment_id == 5001:
            return {"workflow_state": "unsubmitted"}
        return {"workflow_state": "graded", "score": 45, "grade": "45", "graded_at": "2026-07-30T12:00:00Z"}

    monkeypatch.setattr(sync, "get_submission", fake_get_submission)
    monkeypatch.setattr(
        sync,
        "get_enrollment_grades",
        lambda client: [{"course_id": 1001, "current_score": 91.4, "current_grade": "A-"}],
    )

    result = sync.sync_with_canvas(client=None)

    incomplete_ids = {a["canvas_assignment_id"] for a in result["incomplete"]}
    graded_ids = {a["canvas_assignment_id"] for a in result["assignment_grades"]}

    assert incomplete_ids == {5001}
    assert graded_ids == {5002}

    graded_entry = result["assignment_grades"][0]
    assert graded_entry["score"] == 45
    assert graded_entry["points_possible"] == 50
    assert result["course_grades"] == [{"course_id": 1001, "current_score": 91.4, "current_grade": "A-"}]


def test_sync_persists_grades_to_database(db, monkeypatch):
    monkeypatch.setattr(sync, "get_active_courses", lambda client: [_course(1001, "Physics 101")])
    monkeypatch.setattr(
        sync,
        "get_assignments",
        lambda client, course_id: [_assignment(5002, 1001, "Lab Report 3", points_possible=50)],
    )
    monkeypatch.setattr(
        sync,
        "get_submission",
        lambda client, course_id, assignment_id: {
            "workflow_state": "graded", "score": 45, "grade": "45", "graded_at": None
        },
    )
    monkeypatch.setattr(
        sync,
        "get_enrollment_grades",
        lambda client: [{"course_id": 1001, "current_score": 91.4, "current_grade": "A-"}],
    )

    sync.sync_with_canvas(client=None)

    assert len(db.get_all_course_grades()) == 1
    assert len(db.get_all_assignment_grades()) == 1
```

- [ ] **Step 2: Run tests to verify they fail**

Run: `canvas-agent/venv/Scripts/python.exe -m pytest tests/core/test_sync.py -v`
Expected: FAIL — `result` is a `list`, not a `dict`, so `result["incomplete"]` raises `TypeError`.

- [ ] **Step 3: Implement the changes in `core/sync.py`**

Replace the full contents of `canvas-agent/core/sync.py` with:
```python
"""Orchestrates a full Canvas sync: courses -> assignments -> submissions ->
status -> priority -> incomplete list, plus course-level and per-assignment
grades. This is the one function the UI and background loop call.
"""

from datetime import datetime, timezone

from canvas.client import CanvasClient
from canvas.courses import get_active_courses
from canvas.assignments import get_assignments
from canvas.submissions import get_submission
from canvas.grades import get_enrollment_grades
from core.priority import calculate_priority
from core.status import AssignmentStatus, determine_status, is_incomplete
from storage import database


def _build_sync_data(client: CanvasClient | None) -> tuple[list[dict], list[dict]]:
    checked_at = datetime.now(timezone.utc).isoformat()
    incomplete = []
    assignment_grades = []

    for course in get_active_courses(client):
        course_id = course["id"]
        course_name = course.get("name") or course.get("course_code") or "Unknown Course"

        for assignment in get_assignments(client, course_id):
            submission = get_submission(client, course_id, assignment["id"])
            status = determine_status(assignment, submission)

            if is_incomplete(status):
                due_at = assignment.get("due_at")
                incomplete.append(
                    {
                        "canvas_assignment_id": assignment["id"],
                        "course_id": course_id,
                        "course_name": course_name,
                        "name": assignment.get("name") or "Untitled Assignment",
                        "due_at": due_at,
                        "html_url": assignment.get("html_url"),
                        "submission_status": status,
                        "priority_score": calculate_priority(status, due_at),
                        "last_checked": checked_at,
                    }
                )
            elif status == AssignmentStatus.GRADED:
                assignment_grades.append(
                    {
                        "canvas_assignment_id": assignment["id"],
                        "course_id": course_id,
                        "course_name": course_name,
                        "name": assignment.get("name") or "Untitled Assignment",
                        "score": submission.get("score"),
                        "points_possible": assignment.get("points_possible"),
                        "grade": submission.get("grade"),
                        "graded_at": submission.get("graded_at"),
                        "html_url": assignment.get("html_url"),
                        "last_checked": checked_at,
                    }
                )

    return incomplete, assignment_grades


def _sort_key(assignment: dict):
    # Soonest due date first; assignments with no due date sort last.
    due_at = assignment["due_at"]
    return (due_at is None, due_at, -assignment["priority_score"])


def sync_with_canvas(client: CanvasClient | None = None) -> dict:
    """Fetch the current incomplete-assignment list and grades from Canvas
    and persist them to the local cache. Canvas is treated as the source of
    truth, so the cache is fully rebuilt on every call rather than merged."""
    incomplete, assignment_grades = _build_sync_data(client)
    incomplete.sort(key=_sort_key)
    course_grades = get_enrollment_grades(client)

    database.replace_assignments(incomplete)
    database.clear_stale_notifications([a["canvas_assignment_id"] for a in incomplete])
    database.replace_course_grades(course_grades)
    database.replace_assignment_grades(assignment_grades)

    return {
        "incomplete": incomplete,
        "course_grades": course_grades,
        "assignment_grades": assignment_grades,
    }
```

- [ ] **Step 4: Run tests to verify they pass**

Run: `canvas-agent/venv/Scripts/python.exe -m pytest tests/core/test_sync.py -v`
Expected: PASS (2 passed)

- [ ] **Step 5: Commit**

```bash
git add canvas-agent/core/sync.py canvas-agent/tests/core/test_sync.py
git commit -m "feat: collect and persist course and assignment grades during sync"
```

---

### Task 5: Notify on newly-posted grades

**Files:**
- Modify: `canvas-agent/core/notifications.py`
- Create: `canvas-agent/tests/core/test_notifications.py`

**Interfaces:**
- Consumes: `database.was_notification_sent`, `database.mark_notification_sent` (existing), the `assignment_grades` list shape from Task 4.
- Produces (used by Task 8): `notifications.check_and_notify_grades(assignment_grades: list[dict]) -> None`.

- [ ] **Step 1: Write the failing tests**

Create `canvas-agent/tests/core/test_notifications.py`:
```python
from core import notifications


def _graded_assignment(assignment_id=5002, score=45, points_possible=50):
    return {
        "canvas_assignment_id": assignment_id,
        "course_id": 1001,
        "course_name": "Physics 101",
        "name": "Lab Report 3",
        "score": score,
        "points_possible": points_possible,
        "grade": str(score),
        "graded_at": "2026-07-30T12:00:00Z",
        "html_url": "https://canvas.example.edu/courses/1001/assignments/5002",
        "last_checked": "2026-08-01T00:00:00+00:00",
    }


def test_check_and_notify_grades_sends_once(db, monkeypatch):
    sent = []
    monkeypatch.setattr(notifications, "_send", lambda title, message: sent.append((title, message)))

    notifications.check_and_notify_grades([_graded_assignment()])
    notifications.check_and_notify_grades([_graded_assignment()])

    assert len(sent) == 1
    assert sent[0][0] == "New grade posted"
    assert "Lab Report 3" in sent[0][1]
    assert "45/50" in sent[0][1]


def test_check_and_notify_grades_is_per_assignment(db, monkeypatch):
    sent = []
    monkeypatch.setattr(notifications, "_send", lambda title, message: sent.append((title, message)))

    notifications.check_and_notify_grades(
        [_graded_assignment(assignment_id=5002), _graded_assignment(assignment_id=5003)]
    )

    assert len(sent) == 2
```

- [ ] **Step 2: Run tests to verify they fail**

Run: `canvas-agent/venv/Scripts/python.exe -m pytest tests/core/test_notifications.py -v`
Expected: FAIL with `AttributeError: module 'core.notifications' has no attribute 'check_and_notify_grades'`

- [ ] **Step 3: Implement `check_and_notify_grades`**

Add this function at the end of `canvas-agent/core/notifications.py`:
```python
def check_and_notify_grades(assignment_grades: list[dict]) -> None:
    now_iso = datetime.now(timezone.utc).isoformat()

    for grade in assignment_grades:
        assignment_id = grade["canvas_assignment_id"]
        if database.was_notification_sent(assignment_id, "graded"):
            continue

        title_line = f'{grade["course_name"]}: {grade["name"]} — {grade["score"]}/{grade["points_possible"]}'
        _send("New grade posted", title_line)
        database.mark_notification_sent(assignment_id, "graded", now_iso)
```

- [ ] **Step 4: Run tests to verify they pass**

Run: `canvas-agent/venv/Scripts/python.exe -m pytest tests/core/test_notifications.py -v`
Expected: PASS (2 passed)

- [ ] **Step 5: Commit**

```bash
git add canvas-agent/core/notifications.py canvas-agent/tests/core/test_notifications.py
git commit -m "feat: notify once when a new Canvas grade is posted"
```

---

### Task 6: `ui/grade_section.py` — course grade widget

**Files:**
- Create: `canvas-agent/ui/grade_section.py`
- Create: `canvas-agent/tests/ui/test_grade_section.py`

**Interfaces:**
- Consumes: nothing new (pure `customtkinter` widget).
- Produces (used by Task 7): `GradeSection(master, course_grade: dict, assignment_grades: list[dict], **kwargs)` — a `ctk.CTkFrame` subclass. `course_grade` has keys `course_id, course_name, current_score, current_grade`. `assignment_grades` is a list of dicts with keys `name, score, points_possible, html_url`.

*Note: these tests instantiate real `customtkinter`/Tk widgets and require a display (this is a local Windows desktop machine, so that's available — same as running the app itself).*

- [ ] **Step 1: Write the failing tests**

Create `canvas-agent/tests/ui/test_grade_section.py`:
```python
import customtkinter as ctk

from ui.grade_section import GradeSection


def _root():
    root = ctk.CTk()
    root.withdraw()
    return root


def test_grade_section_renders_header_and_rows():
    root = _root()
    try:
        section = GradeSection(
            root,
            course_grade={
                "course_id": 1001, "course_name": "Physics 101",
                "current_score": 91.4, "current_grade": "A-",
            },
            assignment_grades=[
                {"name": "Lab Report 3", "score": 45, "points_possible": 50, "html_url": "https://x"},
            ],
        )
        section.update_idletasks()

        assert len(section.winfo_children()) == 2  # header label + 1 assignment row
    finally:
        root.destroy()


def test_grade_section_shows_placeholder_when_no_grades_yet():
    root = _root()
    try:
        section = GradeSection(
            root,
            course_grade={
                "course_id": 1001, "course_name": "Physics 101",
                "current_score": None, "current_grade": None,
            },
            assignment_grades=[],
        )
        section.update_idletasks()

        assert len(section.winfo_children()) == 2  # header label + placeholder label
    finally:
        root.destroy()
```

- [ ] **Step 2: Run tests to verify they fail**

Run: `canvas-agent/venv/Scripts/python.exe -m pytest tests/ui/test_grade_section.py -v`
Expected: FAIL with `ModuleNotFoundError: No module named 'ui.grade_section'`

- [ ] **Step 3: Implement `ui/grade_section.py`**

Create `canvas-agent/ui/grade_section.py`:
```python
"""One course's grade summary: overall grade header + graded assignment
rows underneath it, shown in the main window's Grades tab."""

import webbrowser

import customtkinter as ctk

_HIGH_COLOR = "#2ecc71"   # >= 90
_MID_COLOR = "#f5a623"    # 70-89, or no score yet
_LOW_COLOR = "#e5484d"    # < 70


def _grade_color(current_score: float | None) -> str:
    if current_score is None:
        return _MID_COLOR
    if current_score >= 90:
        return _HIGH_COLOR
    if current_score >= 70:
        return _MID_COLOR
    return _LOW_COLOR


class GradeSection(ctk.CTkFrame):
    def __init__(self, master, course_grade: dict, assignment_grades: list[dict], **kwargs):
        super().__init__(master, corner_radius=8, **kwargs)
        self.grid_columnconfigure(0, weight=1)

        score = course_grade.get("current_score")
        letter = course_grade.get("current_grade") or "—"
        header_text = f"{course_grade['course_name']} — {letter} ({score:.1f}%)" if score is not None \
            else f"{course_grade['course_name']} — {letter}"

        header = ctk.CTkLabel(
            self,
            text=header_text,
            font=ctk.CTkFont(size=13, weight="bold"),
            text_color=_grade_color(score),
            anchor="w",
        )
        header.grid(row=0, column=0, sticky="w", padx=10, pady=(8, 4))

        if not assignment_grades:
            ctk.CTkLabel(
                self, text="No graded assignments yet", text_color="gray", anchor="w"
            ).grid(row=1, column=0, sticky="w", padx=20, pady=(0, 8))
            return

        for row, assignment in enumerate(assignment_grades, start=1):
            self._add_assignment_row(row, assignment)

    def _add_assignment_row(self, row: int, assignment: dict) -> None:
        label = ctk.CTkLabel(
            self,
            text=f'{assignment["name"]} — {assignment["score"]}/{assignment["points_possible"]}',
            font=ctk.CTkFont(size=12),
            anchor="w",
            cursor="hand2",
        )
        label.grid(row=row, column=0, sticky="w", padx=20, pady=(0, 4))
        url = assignment.get("html_url")
        if url:
            label.bind("<Button-1>", lambda _event, u=url: webbrowser.open(u))
```

- [ ] **Step 4: Run tests to verify they pass**

Run: `canvas-agent/venv/Scripts/python.exe -m pytest tests/ui/test_grade_section.py -v`
Expected: PASS (2 passed)

- [ ] **Step 5: Commit**

```bash
git add canvas-agent/ui/grade_section.py canvas-agent/tests/ui/test_grade_section.py
git commit -m "feat: add GradeSection widget for the Grades tab"
```

---

### Task 7: `ui/window.py` — Assignments/Grades tab toggle

**Files:**
- Modify: `canvas-agent/ui/window.py`
- Create: `canvas-agent/tests/ui/test_window_grades_tab.py`

**Interfaces:**
- Consumes: `ui.grade_section.GradeSection` (Task 6).
- Produces (used by Task 8): `MainWindow.set_grades(course_grades: list[dict], assignment_grades: list[dict]) -> None`. `MainWindow.set_assignments(...)` keeps its existing signature but now only re-renders the list if the Assignments tab is active.

- [ ] **Step 1: Write the failing tests**

Create `canvas-agent/tests/ui/test_window_grades_tab.py`:
```python
from ui.window import MainWindow


def _make_window():
    window = MainWindow(
        on_refresh_requested=lambda: None,
        on_minimize_to_tray=lambda: None,
        on_open_settings=lambda: None,
        on_test_celebration=lambda: None,
    )
    window.withdraw()
    return window


def test_grades_tab_renders_cached_grade_sections():
    window = _make_window()
    try:
        window.set_grades(
            course_grades=[
                {"course_id": 1001, "course_name": "Physics 101", "current_score": 91.4, "current_grade": "A-"}
            ],
            assignment_grades=[
                {"canvas_assignment_id": 5002, "course_id": 1001, "course_name": "Physics 101",
                 "name": "Lab Report 3", "score": 45, "points_possible": 50, "html_url": "https://x"},
            ],
        )
        window._handle_tab_change("Grades")
        window.update_idletasks()

        assert len(window.list_frame.winfo_children()) == 1  # one GradeSection
    finally:
        window.destroy()


def test_switching_back_to_assignments_tab_restores_assignment_cards():
    from ui.assignment_card import AssignmentCard

    window = _make_window()
    try:
        window.set_assignments([
            {"canvas_assignment_id": 5001, "course_id": 1001, "course_name": "Physics 101",
             "name": "Lab Report 4", "due_at": None, "html_url": "https://x"},
        ])
        window.set_grades(course_grades=[], assignment_grades=[])

        window._handle_tab_change("Grades")
        window.update_idletasks()
        window._handle_tab_change("Assignments")
        window.update_idletasks()

        children = window.list_frame.winfo_children()
        assert len(children) == 1
        assert isinstance(children[0], AssignmentCard)
    finally:
        window.destroy()
```

- [ ] **Step 2: Run tests to verify they fail**

Run: `canvas-agent/venv/Scripts/python.exe -m pytest tests/ui/test_window_grades_tab.py -v`
Expected: FAIL with `AttributeError: 'MainWindow' object has no attribute 'set_grades'`

- [ ] **Step 3: Implement the changes in `ui/window.py`**

Add the import at the top, alongside the other `ui.*` imports:
```python
from ui.grade_section import GradeSection
```

In `__init__`, right after the four `self._on_*` callback assignments and before `self.title(...)`, add:
```python
        self._cached_assignments: list[dict] = []
        self._cached_course_grades: list[dict] = []
        self._cached_assignment_grades: list[dict] = []
        self._active_tab = "Assignments"
```

In `_build_header`, add the tab toggle right after the `on_top_switch` block (still inside `_build_header`):
```python
        self.tab_selector = ctk.CTkSegmentedButton(
            header, values=["Assignments", "Grades"], command=self._handle_tab_change
        )
        self.tab_selector.set("Assignments")
        self.tab_selector.grid(row=2, column=0, columnspan=4, sticky="w", pady=(6, 0))
```

Replace `_build_assignment_list` (drop the now-unused `self.empty_label` creation — it's superseded by the dynamic rendering below):
```python
    def _build_assignment_list(self) -> None:
        self.list_frame = ctk.CTkScrollableFrame(self, label_text="")
        self.list_frame.pack(fill="both", expand=True, padx=10, pady=10)
```

Replace the existing `set_assignments` method with:
```python
    def set_assignments(self, assignments: list[dict]) -> None:
        self._cached_assignments = assignments
        if self._active_tab == "Assignments":
            self._render_active_tab()

        self.refresh_button.configure(state="normal")
        self.set_status(f"Last updated: {datetime.now().strftime('%I:%M %p').lstrip('0')}")
```

Add these new methods right after `set_assignments`:
```python
    def set_grades(self, course_grades: list[dict], assignment_grades: list[dict]) -> None:
        self._cached_course_grades = course_grades
        self._cached_assignment_grades = assignment_grades
        if self._active_tab == "Grades":
            self._render_active_tab()

    def _handle_tab_change(self, value: str) -> None:
        self._active_tab = value
        self._render_active_tab()

    def _render_active_tab(self) -> None:
        for child in self.list_frame.winfo_children():
            child.destroy()

        if self._active_tab == "Grades":
            self._render_grades()
        else:
            self._render_assignments()

    def _render_assignments(self) -> None:
        if not self._cached_assignments:
            ctk.CTkLabel(
                self.list_frame, text="Nothing outstanding. \U0001F389", text_color="gray"
            ).pack(pady=20)
            return

        for assignment in self._cached_assignments:
            AssignmentCard(self.list_frame, assignment).pack(fill="x", pady=4)

    def _render_grades(self) -> None:
        if not self._cached_course_grades:
            ctk.CTkLabel(self.list_frame, text="No grades yet.", text_color="gray").pack(pady=20)
            return

        assignments_by_course: dict[int, list[dict]] = {}
        for assignment in self._cached_assignment_grades:
            assignments_by_course.setdefault(assignment["course_id"], []).append(assignment)

        for course_grade in self._cached_course_grades:
            GradeSection(
                self.list_frame,
                course_grade,
                assignments_by_course.get(course_grade["course_id"], []),
            ).pack(fill="x", pady=4)
```

- [ ] **Step 4: Run tests to verify they pass**

Run: `canvas-agent/venv/Scripts/python.exe -m pytest tests/ui/test_window_grades_tab.py -v`
Expected: PASS (2 passed)

- [ ] **Step 5: Run the full test suite to check for regressions**

Run: `canvas-agent/venv/Scripts/python.exe -m pytest -v`
Expected: all tests pass (no regressions from the `set_assignments`/`_build_assignment_list` rewrite)

- [ ] **Step 6: Commit**

```bash
git add canvas-agent/ui/window.py canvas-agent/tests/ui/test_window_grades_tab.py
git commit -m "feat: add Assignments/Grades tab toggle to the main window"
```

---

### Task 8: Wire grades into the app's refresh cycle

**Files:**
- Modify: `canvas-agent/app.py`
- Create: `canvas-agent/tests/test_app_grades_wiring.py`

**Interfaces:**
- Consumes: `sync.sync_with_canvas` (Task 4, new dict return shape), `notifications.check_and_notify_grades` (Task 5), `window.set_grades` (Task 7).
- Produces: nothing further downstream — this is the integration point.

- [ ] **Step 1: Write the failing test**

Create `canvas-agent/tests/test_app_grades_wiring.py`:
```python
from app import CanvasAgentApp


def test_refresh_once_populates_grades_tab(db):
    app = CanvasAgentApp()
    try:
        app._refresh_once()
        app.window.update()

        assert len(app.window._cached_course_grades) == 3
        assert len(app.window._cached_assignment_grades) >= 1
    finally:
        app.window.destroy()
```

- [ ] **Step 2: Run test to verify it fails**

Run: `canvas-agent/venv/Scripts/python.exe -m pytest tests/test_app_grades_wiring.py -v`
Expected: FAIL — `sync_with_canvas` returns a dict, but `app.py` still treats it as the assignments list directly, so `_track_completions`/`notifications.check_and_notify` blow up on a dict, or `window._cached_course_grades` stays empty.

- [ ] **Step 3: Update `_refresh_once` in `app.py`**

Replace the body of `_refresh_once` with:
```python
    def _refresh_once(self) -> None:
        try:
            if not is_mock_mode() and self.client is None:
                raise RuntimeError("Canvas URL and access token are required. Open Settings to add them.")
            sync_result = sync_with_canvas(self.client)
            assignments = sync_result["incomplete"]
            newly_completed_names = self._track_completions(assignments)
            if self.notifications_enabled:
                notifications.check_and_notify(assignments, self.notify_within_hours)
                notifications.check_and_notify_grades(sync_result["assignment_grades"])
            self.window.after(0, lambda: self.window.set_assignments(assignments))
            self.window.after(
                0,
                lambda: self.window.set_grades(
                    sync_result["course_grades"], sync_result["assignment_grades"]
                ),
            )
            if newly_completed_names:
                self.window.after(0, lambda: self.run_celebration(newly_completed_names))
        except Exception as error:
            traceback.print_exc()
            message = str(error)
            self.window.after(0, lambda: self.window.show_error(message))
```

- [ ] **Step 4: Run test to verify it passes**

Run: `canvas-agent/venv/Scripts/python.exe -m pytest tests/test_app_grades_wiring.py -v`
Expected: PASS

- [ ] **Step 5: Run the full test suite**

Run: `canvas-agent/venv/Scripts/python.exe -m pytest -v`
Expected: all tests pass

- [ ] **Step 6: Commit**

```bash
git add canvas-agent/app.py canvas-agent/tests/test_app_grades_wiring.py
git commit -m "feat: wire grade sync, notifications, and UI updates into the refresh cycle"
```

---

### Task 9: Manual end-to-end verification

**Files:** none (verification only)

- [ ] **Step 1: Run the app in mock mode**

Run: `canvas-agent/venv/Scripts/python.exe app.py` (from `canvas-agent/`)

- [ ] **Step 2: Verify the Assignments tab is unchanged**

Confirm the window opens showing the incomplete-assignment list as before (mock course data), corner-locked, with the existing Refresh/⚙/🎉 buttons and "Always on top" switch all present.

- [ ] **Step 3: Verify the Grades tab**

Click the new "Grades" segment. Confirm:
- Three course sections appear (Physics 101, AP Calculus, English Literature), each with a colored header showing letter grade + percentage.
- English Literature shows one graded row: "Essay Draft 2 — 45/50".
- Physics 101 and AP Calculus show "No graded assignments yet" (mock data has no other graded entries).
- Clicking the "Essay Draft 2" row opens `https://canvas.example.edu/courses/1003/assignments/5006` in the browser.

- [ ] **Step 4: Verify tab switching preserves state**

Switch back to "Assignments", confirm the incomplete list is still intact and unaffected. Switch to "Grades" again without clicking Refresh — confirm it renders instantly from cache (no re-fetch).

- [ ] **Step 5: Verify the grade notification fires once**

Check for a desktop notification titled "New grade posted" mentioning "Essay Draft 2" after the first refresh. Click Refresh again (or wait for the background loop) and confirm it does **not** fire a second time for the same assignment.

- [ ] **Step 6: Note results**

If everything in Steps 2–5 checks out, the feature is complete. If anything looks wrong, note exactly what and return to the relevant task above to fix it — do not patch UI code ad hoc outside the test-covered functions.

---

## Self-Review Notes

- **Spec coverage:** course-level + per-assignment grades (Tasks 3–4), separate Grades tab (Tasks 6–7), grade notifications (Task 5), mock-mode support (Task 2) — all five spec sections have a corresponding task.
- **Placeholder scan:** no TBD/TODO; every step has literal, runnable code.
- **Type consistency:** `course_grades` dicts use `course_id, course_name, current_score, current_grade` consistently across Tasks 1, 2, 3, 4, 6, 7. `assignment_grades` dicts use `canvas_assignment_id, course_id, course_name, name, score, points_possible, grade, graded_at, html_url, last_checked` consistently across Tasks 1, 4, 5, 6, 7. `sync_with_canvas`'s returned dict keys (`incomplete, course_grades, assignment_grades`) match what Task 8's `app.py` reads.
