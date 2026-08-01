# Manual (Paper) Assignments Implementation Plan

> **For agentic workers:** REQUIRED SUB-SKILL: Use superpowers:subagent-driven-development (recommended) or superpowers:executing-plans to implement this plan task-by-task. Steps use checkbox (`- [ ]`) syntax for tracking.

**Goal:** Let a student manually add their own to-do entries (e.g. paper assignments Canvas never sees) that appear mixed into the Assignments tab alongside Canvas-synced work, get the same due-date notifications, and can be checked off locally without a Canvas sync.

**Architecture:** A new `manual_assignments` table stores manual entries separately from the Canvas-owned `assignments` table (which is fully rebuilt every sync). A new `core/sync.py` helper merges the two lists at read time — both during a real Canvas sync and for a lightweight local-only refresh after add/complete actions — so neither list ever has to know about the other's storage. A shared `assignment_key` helper gives every assignment dict (Canvas or manual) one collision-free identity for completion-tracking and notification dedup.

**Tech Stack:** Python 3.14, customtkinter, sqlite3, pytest (already set up from the prior Grades-tab plan: `canvas-agent/pytest.ini`, `canvas-agent/tests/conftest.py`'s `db` fixture, `--import-mode=importlib`).

## Global Constraints

- Python 3.14, existing venv at `canvas-agent/venv` — use `venv/Scripts/python.exe` for installs/running tests.
- Tests run from `canvas-agent/` via `venv/Scripts/python.exe -m pytest`. No new pytest config needed — reuse the existing `pytest.ini`/`conftest.py` `db` fixture from the prior plan.
- Manual assignments must **never** be written to the `assignments` table — that table is exclusively Canvas's own source-of-truth cache (`INSERT` requires `canvas_assignment_id NOT NULL`, which manual entries don't have). Manual entries live only in their own `manual_assignments` table and are merged into the displayed/notified list at read time.
- A due date the student types is **local time**; convert it to the exact same UTC ISO format Canvas already uses (`"%Y-%m-%dT%H:%M:%SZ"`) before storing, so every existing consumer (`core/dates.py`, the sort key, notification thresholds) works on manual assignments unchanged, with no special-casing.
- Every assignment dict (Canvas-sourced or manual) must resolve to one collision-free identity via `core.sync.assignment_key` (Canvas: `canvas_assignment_id`; manual: negative `manual_id`) — reuse this helper anywhere an assignment needs to be identified by id (completion-tracking, notification dedup). Don't reimplement the collision-avoidance logic in more than one place.
- Match existing code style: short module-level docstring, minimal inline comments (only for non-obvious *why*), no docstring/type-hint bloat.
- No editing or deleting a manual assignment once added, and no "un-complete" action — add + mark-complete only, per the approved design's non-goals.

---

### Task 1: Manual assignments storage layer

**Files:**
- Modify: `canvas-agent/storage/database.py`
- Test: `canvas-agent/tests/storage/test_manual_assignments.py`

**Interfaces:**
- Produces (used by Tasks 2 and 7):
  - `database.add_manual_assignment(name: str, course_name: str | None, due_at: str | None) -> int` — returns the new row's id.
  - `database.get_active_manual_assignments() -> list[sqlite3.Row]` — only `completed = 0` rows, ordered by due date (nulls last).
  - `database.mark_manual_assignment_complete(manual_id: int) -> None`

- [ ] **Step 1: Write the failing tests**

Create `canvas-agent/tests/storage/test_manual_assignments.py`:
```python
def test_add_manual_assignment_returns_new_id(db):
    first_id = db.add_manual_assignment("Worksheet 4", "Chemistry", "2026-08-05T23:59:00Z")
    second_id = db.add_manual_assignment("Reading", None, None)

    assert isinstance(first_id, int)
    assert second_id != first_id


def test_get_active_manual_assignments_excludes_completed(db):
    active_id = db.add_manual_assignment("Worksheet 4", "Chemistry", "2026-08-05T23:59:00Z")
    completed_id = db.add_manual_assignment("Old Worksheet", "Chemistry", None)
    db.mark_manual_assignment_complete(completed_id)

    rows = db.get_active_manual_assignments()

    assert [row["id"] for row in rows] == [active_id]
    assert rows[0]["name"] == "Worksheet 4"
    assert rows[0]["course_name"] == "Chemistry"
    assert rows[0]["due_at"] == "2026-08-05T23:59:00Z"


def test_get_active_manual_assignments_orders_by_due_date_nulls_last(db):
    no_due_id = db.add_manual_assignment("No due date", None, None)
    soon_id = db.add_manual_assignment("Due soon", None, "2026-08-02T00:00:00Z")
    later_id = db.add_manual_assignment("Due later", None, "2026-08-10T00:00:00Z")

    rows = db.get_active_manual_assignments()

    assert [row["id"] for row in rows] == [soon_id, later_id, no_due_id]


def test_mark_manual_assignment_complete_is_idempotent(db):
    manual_id = db.add_manual_assignment("Worksheet 4", None, None)

    db.mark_manual_assignment_complete(manual_id)
    db.mark_manual_assignment_complete(manual_id)

    assert db.get_active_manual_assignments() == []
```

- [ ] **Step 2: Run tests to verify they fail**

Run: `canvas-agent/venv/Scripts/python.exe -m pytest tests/storage/test_manual_assignments.py -v` (from `canvas-agent/`)
Expected: FAIL with `AttributeError: module 'storage.database' has no attribute 'add_manual_assignment'`

- [ ] **Step 3: Implement the schema and CRUD functions**

In `canvas-agent/storage/database.py`, add the import at the top (alongside the existing `sqlite3`/`contextlib` imports):
```python
from datetime import datetime, timezone
```

Add this table to `init_db()`, right after the `assignment_grades` table creation (before the `DEFAULT_SETTINGS` loop):
```python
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
```

Add these functions at the end of the file:
```python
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
```

- [ ] **Step 4: Run tests to verify they pass**

Run: `canvas-agent/venv/Scripts/python.exe -m pytest tests/storage/test_manual_assignments.py -v`
Expected: PASS (4 passed)

- [ ] **Step 5: Commit**

```bash
git add canvas-agent/storage/database.py canvas-agent/tests/storage/test_manual_assignments.py
git commit -m "feat: add manual_assignments storage table and CRUD"
```

---

### Task 2: Merge manual assignments into the sync pipeline

**Files:**
- Modify: `canvas-agent/core/sync.py`
- Test: `canvas-agent/tests/core/test_sync.py`

**Interfaces:**
- Consumes: `database.get_active_manual_assignments` (Task 1).
- Produces (used by Tasks 3 and 7):
  - `sync.merge_manual_assignments(canvas_incomplete: list[dict]) -> list[dict]` — combines and re-sorts.
  - `sync.assignment_key(assignment: dict) -> int` — Canvas dicts: `assignment["canvas_assignment_id"]`; manual dicts (`is_manual: True`): `-assignment["manual_id"]`.
  - `sync_with_canvas(...)`'s returned `"incomplete"` list now includes manual assignments merged in (each manual dict has keys: `is_manual, manual_id, course_id (None), course_name, name, due_at, html_url (None), submission_status ("manual"), priority_score, last_checked`). The `assignments` **table** persisted via `database.replace_assignments` is unaffected — it still only ever receives the pure Canvas-sourced list.

- [ ] **Step 1: Write the failing tests**

Add to `canvas-agent/tests/core/test_sync.py` (append to the existing file):
```python
def test_assignment_key_distinguishes_canvas_and_manual():
    canvas_dict = {"canvas_assignment_id": 42}
    manual_dict = {"is_manual": True, "manual_id": 42}

    assert sync.assignment_key(canvas_dict) == 42
    assert sync.assignment_key(manual_dict) == -42
    assert sync.assignment_key(canvas_dict) != sync.assignment_key(manual_dict)


def test_merge_manual_assignments_combines_and_sorts(db):
    db.add_manual_assignment("Worksheet 4", "Chemistry", "2026-08-02T00:00:00Z")

    canvas_incomplete = [
        {
            "canvas_assignment_id": 5001,
            "course_id": 1001,
            "course_name": "Physics 101",
            "name": "Lab Report 4",
            "due_at": "2026-08-10T00:00:00Z",
            "html_url": "https://canvas.example.edu/x",
            "submission_status": "not_started",
            "priority_score": 0,
            "last_checked": "2026-08-01T00:00:00+00:00",
        }
    ]

    merged = sync.merge_manual_assignments(canvas_incomplete)

    assert [a["name"] for a in merged] == ["Worksheet 4", "Lab Report 4"]
    manual_entry = merged[0]
    assert manual_entry["is_manual"] is True
    assert isinstance(manual_entry["manual_id"], int)
    assert manual_entry["course_name"] == "Chemistry"
    assert manual_entry["html_url"] is None


def test_sync_with_canvas_merges_manual_assignments_without_persisting_them(db, monkeypatch):
    monkeypatch.setattr(sync, "get_active_courses", lambda client: [])
    monkeypatch.setattr(sync, "get_assignments", lambda client, course_id: [])
    monkeypatch.setattr(sync, "get_submission", lambda client, course_id, assignment_id: {})
    monkeypatch.setattr(sync, "get_enrollment_grades", lambda client: [])

    db.add_manual_assignment("Worksheet 4", "Chemistry", None)

    result = sync.sync_with_canvas(client=None)

    assert len(result["incomplete"]) == 1
    assert result["incomplete"][0]["is_manual"] is True
    # The manual entry must never reach the Canvas-owned assignments table.
    assert db.get_all_assignments() == []
```

- [ ] **Step 2: Run tests to verify they fail**

Run: `canvas-agent/venv/Scripts/python.exe -m pytest tests/core/test_sync.py -v`
Expected: FAIL with `AttributeError: module 'core.sync' has no attribute 'assignment_key'`

- [ ] **Step 3: Implement the changes in `core/sync.py`**

Add these two functions after `_sort_key` and before `sync_with_canvas`:
```python
def _manual_assignment_to_dict(row) -> dict:
    return {
        "is_manual": True,
        "manual_id": row["id"],
        "course_id": None,
        "course_name": row["course_name"],
        "name": row["name"],
        "due_at": row["due_at"],
        "html_url": None,
        "submission_status": "manual",
        "priority_score": calculate_priority("manual", row["due_at"]),
        "last_checked": row["created_at"],
    }


def merge_manual_assignments(canvas_incomplete: list[dict]) -> list[dict]:
    """Combines the Canvas-sourced incomplete list with the student's own
    manually-added (e.g. paper) assignments, sorted together. Manual
    assignments never touch the `assignments` table (Canvas's own source-
    of-truth cache) -- they live in a separate table and are merged in
    here at read time instead, so a Canvas sync can never wipe them."""
    manual = [_manual_assignment_to_dict(row) for row in database.get_active_manual_assignments()]
    combined = canvas_incomplete + manual
    combined.sort(key=_sort_key)
    return combined


def assignment_key(assignment: dict) -> int:
    """A single identity for an assignment dict regardless of source, used
    for completion-tracking and notification dedup so Canvas and manual
    assignments share one id space without colliding: manual ids are
    stored as negative numbers, since real Canvas assignment ids are
    always positive."""
    if assignment.get("is_manual"):
        return -assignment["manual_id"]
    return assignment["canvas_assignment_id"]
```

Change only the `return` statement of `sync_with_canvas` (everything above it — persistence, notification tracking, course_grades — stays exactly as-is, since it must keep operating on the pure Canvas list):
```python
    return {
        "incomplete": merge_manual_assignments(incomplete),
        "course_grades": course_grades,
        "assignment_grades": assignment_grades,
    }
```

- [ ] **Step 4: Run tests to verify they pass**

Run: `canvas-agent/venv/Scripts/python.exe -m pytest tests/core/test_sync.py -v`
Expected: PASS (all tests in the file, including the 3 new ones)

- [ ] **Step 5: Commit**

```bash
git add canvas-agent/core/sync.py canvas-agent/tests/core/test_sync.py
git commit -m "feat: merge manual assignments into the sync pipeline"
```

---

### Task 3: Notifications support manual assignments

**Files:**
- Modify: `canvas-agent/core/notifications.py`
- Test: `canvas-agent/tests/core/test_notifications.py`

**Interfaces:**
- Consumes: `core.sync.assignment_key` (Task 2).
- Produces: `check_and_notify` now accepts assignment dicts of either shape (Canvas or manual) in the same list.

- [ ] **Step 1: Write the failing tests**

Add to `canvas-agent/tests/core/test_notifications.py` (append to the existing file):
```python
def _manual_overdue_assignment(manual_id, course_name="Chemistry"):
    return {
        "is_manual": True,
        "manual_id": manual_id,
        "course_name": course_name,
        "name": "Worksheet 4",
        "due_at": "2020-01-01T00:00:00Z",
        "html_url": None,
    }


def test_check_and_notify_handles_manual_assignments(db, monkeypatch):
    sent = []
    monkeypatch.setattr(notifications, "_send", lambda title, message: sent.append((title, message)))

    notifications.check_and_notify([_manual_overdue_assignment(manual_id=5001)])

    titles = [t for t, _ in sent]
    assert "New incomplete assignment" in titles
    assert "Assignment overdue" in titles
    assert "Chemistry: Worksheet 4" in [m for _, m in sent if "Worksheet 4" in m][0]


def test_manual_and_canvas_notifications_do_not_collide_on_shared_numeric_id(db, monkeypatch):
    sent = []
    monkeypatch.setattr(notifications, "_send", lambda title, message: sent.append((title, message)))

    canvas_assignment = {
        "canvas_assignment_id": 5001,
        "course_name": "Physics 101",
        "name": "Lab Report 4",
        "due_at": "2020-01-01T00:00:00Z",
        "html_url": "https://canvas.example.edu/x",
    }
    manual_assignment = _manual_overdue_assignment(manual_id=5001)

    notifications.check_and_notify([canvas_assignment])
    notifications.check_and_notify([manual_assignment])

    # Both should have fired their own "new" + "overdue" pair -- the shared
    # numeric id (5001) must not make the second call see the first as
    # already notified.
    assert len([t for t, m in sent if "Lab Report 4" in m]) == 2
    assert len([t for t, m in sent if "Worksheet 4" in m]) == 2


def test_check_and_notify_manual_assignment_without_course_name(db, monkeypatch):
    sent = []
    monkeypatch.setattr(notifications, "_send", lambda title, message: sent.append((title, message)))

    notifications.check_and_notify([_manual_overdue_assignment(manual_id=9001, course_name=None)])

    new_message = [m for t, m in sent if t == "New incomplete assignment"][0]
    assert new_message == "Worksheet 4"
```

- [ ] **Step 2: Run tests to verify they fail**

Run: `canvas-agent/venv/Scripts/python.exe -m pytest tests/core/test_notifications.py -v`
Expected: FAIL — the collision test fails because both calls use the raw `canvas_assignment_id`-style lookup, so the shared numeric id `5001` causes the second call's "new"/"overdue" to be seen as already sent.

- [ ] **Step 3: Implement the changes in `core/notifications.py`**

Add the import at the top, alongside the existing `core.grade_format` import:
```python
from core.sync import assignment_key
```

Replace the body of `check_and_notify`'s per-assignment loop header (the first three lines inside the `for` loop) from:
```python
    for assignment in assignments:
        assignment_id = assignment["canvas_assignment_id"]
        title_line = f'{assignment["course_name"]}: {assignment["name"]}'
        due_at = dates.parse_due_at(assignment["due_at"])
```
to:
```python
    for assignment in assignments:
        assignment_id = assignment_key(assignment)
        course_name = assignment.get("course_name")
        title_line = f'{course_name}: {assignment["name"]}' if course_name else assignment["name"]
        due_at = dates.parse_due_at(assignment["due_at"])
```

- [ ] **Step 4: Run tests to verify they pass**

Run: `canvas-agent/venv/Scripts/python.exe -m pytest tests/core/test_notifications.py -v`
Expected: PASS (all tests in the file)

- [ ] **Step 5: Commit**

```bash
git add canvas-agent/core/notifications.py canvas-agent/tests/core/test_notifications.py
git commit -m "feat: notifications support manual assignments without id collisions"
```

---

### Task 4: `AssignmentCard` supports manual assignments

**Files:**
- Modify: `canvas-agent/ui/assignment_card.py`
- Test: `canvas-agent/tests/ui/test_assignment_card.py` (new file — no test file exists for this component yet)

**Interfaces:**
- Produces (used by Task 6): `AssignmentCard(master, assignment: dict, on_toggle_manual_complete: Callable[[int], None] | None = None, **kwargs)`. For a Canvas assignment dict (no `is_manual` key), renders exactly as before (unchanged). For a manual assignment dict (`is_manual: True`), renders a checkbox instead of the "Open" button; checking it calls `on_toggle_manual_complete(assignment["manual_id"])`.

*Note: these tests instantiate real customtkinter/Tk widgets and require a display (same as the existing Grades-tab UI tests — this is a local machine with a display, so that's available).*

- [ ] **Step 1: Write the failing tests**

Create `canvas-agent/tests/ui/test_assignment_card.py`:
```python
import customtkinter as ctk

from ui.assignment_card import AssignmentCard


def _root():
    root = ctk.CTk()
    root.withdraw()
    return root


def _canvas_assignment():
    return {
        "canvas_assignment_id": 5001,
        "course_id": 1001,
        "course_name": "Physics 101",
        "name": "Lab Report 4",
        "due_at": None,
        "html_url": "https://canvas.example.edu/courses/1001/assignments/5001",
    }


def _manual_assignment():
    return {
        "is_manual": True,
        "manual_id": 7,
        "course_id": None,
        "course_name": "Chemistry",
        "name": "Worksheet 4",
        "due_at": None,
        "html_url": None,
    }


def test_canvas_card_still_shows_open_button_not_checkbox():
    root = _root()
    try:
        card = AssignmentCard(root, _canvas_assignment())
        card.update_idletasks()

        assert not hasattr(card, "complete_checkbox")
        assert hasattr(card, "assignment")
    finally:
        root.destroy()


def test_manual_card_shows_checkbox_not_open_button():
    root = _root()
    try:
        card = AssignmentCard(root, _manual_assignment())
        card.update_idletasks()

        assert hasattr(card, "complete_checkbox")
    finally:
        root.destroy()


def test_manual_card_checkbox_toggle_calls_callback_with_manual_id():
    root = _root()
    try:
        calls = []
        card = AssignmentCard(
            root, _manual_assignment(), on_toggle_manual_complete=lambda manual_id: calls.append(manual_id)
        )
        card.update_idletasks()

        card._handle_toggle_complete()

        assert calls == [7]
    finally:
        root.destroy()
```

- [ ] **Step 2: Run tests to verify they fail**

Run: `canvas-agent/venv/Scripts/python.exe -m pytest tests/ui/test_assignment_card.py -v`
Expected: FAIL — `test_manual_card_shows_checkbox_not_open_button` fails with `AssertionError` (no `complete_checkbox` attribute exists yet); `test_manual_card_checkbox_toggle_calls_callback_with_manual_id` fails with `AttributeError: 'AssignmentCard' object has no attribute '_handle_toggle_complete'`.

- [ ] **Step 3: Implement the changes in `ui/assignment_card.py`**

Add the import at the top, alongside the existing imports:
```python
from typing import Callable
```

Replace the full contents of the `AssignmentCard.__init__` method (keep `_urgency_color` and the module docstring/color constants above it unchanged) with:
```python
class AssignmentCard(ctk.CTkFrame):
    def __init__(
        self,
        master,
        assignment: dict,
        on_toggle_manual_complete: Callable[[int], None] | None = None,
        **kwargs,
    ):
        super().__init__(master, corner_radius=8, **kwargs)
        self.assignment = assignment
        self._on_toggle_manual_complete = on_toggle_manual_complete

        self.grid_columnconfigure(1, weight=1)

        color = _urgency_color(assignment["due_at"])
        dot = ctk.CTkLabel(self, text="●", text_color=color, font=ctk.CTkFont(size=16))
        dot.grid(row=0, column=0, rowspan=2, padx=(10, 6), pady=8, sticky="n")

        course_label = ctk.CTkLabel(
            self,
            text=assignment.get("course_name") or "Manual",
            font=ctk.CTkFont(size=12, weight="bold"),
            anchor="w",
        )
        course_label.grid(row=0, column=1, sticky="w", pady=(8, 0))

        name_label = ctk.CTkLabel(self, text=assignment["name"], font=ctk.CTkFont(size=13), anchor="w")
        name_label.grid(row=1, column=1, sticky="w")

        due_label = ctk.CTkLabel(
            self,
            text=dates.format_due_label(assignment["due_at"]),
            font=ctk.CTkFont(size=11),
            text_color=color,
            anchor="w",
        )
        due_label.grid(row=2, column=1, sticky="w", pady=(0, 8))

        if assignment.get("is_manual"):
            self.complete_checkbox = ctk.CTkCheckBox(
                self, text="", width=24, command=self._handle_toggle_complete
            )
            self.complete_checkbox.grid(row=0, column=2, rowspan=3, padx=10, pady=8)
        else:
            open_button = ctk.CTkButton(
                self, text="Open", width=60, height=24, command=self._open_in_canvas
            )
            open_button.grid(row=0, column=2, rowspan=3, padx=10, pady=8)

            # Clicking anywhere on the card (not just the button) opens Canvas too.
            for widget in (self, dot, course_label, name_label, due_label):
                widget.bind("<Button-1>", lambda _event: self._open_in_canvas())
                widget.configure(cursor="hand2")

    def _open_in_canvas(self) -> None:
        url = self.assignment.get("html_url")
        if url:
            webbrowser.open(url)

    def _handle_toggle_complete(self) -> None:
        if self._on_toggle_manual_complete:
            self._on_toggle_manual_complete(self.assignment["manual_id"])
```

- [ ] **Step 4: Run tests to verify they pass**

Run: `canvas-agent/venv/Scripts/python.exe -m pytest tests/ui/test_assignment_card.py -v`
Expected: PASS (3 passed)

- [ ] **Step 5: Commit**

```bash
git add canvas-agent/ui/assignment_card.py canvas-agent/tests/ui/test_assignment_card.py
git commit -m "feat: AssignmentCard shows a checkbox for manual assignments"
```

---

### Task 5: Add-manual-assignment dialog

**Files:**
- Create: `canvas-agent/ui/add_manual_assignment_dialog.py`
- Test: `canvas-agent/tests/ui/test_add_manual_assignment_dialog.py`

**Interfaces:**
- Produces (used by Task 6): `AddManualAssignmentDialog(master, on_add: Callable[[str, str | None, str | None], None])` — a `ctk.CTkToplevel`. On successful save, calls `on_add(name, course_name, due_at)` where `due_at` is either `None` or a UTC ISO string in exactly Canvas's format (`"%Y-%m-%dT%H:%M:%SZ"`), converted from the student's local-time entry.

*Note: these tests instantiate real customtkinter/Tk widgets and require a display.*

- [ ] **Step 1: Write the failing tests**

Create `canvas-agent/tests/ui/test_add_manual_assignment_dialog.py`:
```python
from datetime import datetime, timezone

import customtkinter as ctk

from ui.add_manual_assignment_dialog import AddManualAssignmentDialog


def _root():
    root = ctk.CTk()
    root.withdraw()
    return root


def test_add_with_name_only_calls_on_add_with_none_course_and_due_date():
    root = _root()
    try:
        calls = []
        dialog = AddManualAssignmentDialog(root, on_add=lambda *args: calls.append(args))
        dialog.name_entry.insert(0, "Worksheet 4")

        dialog._handle_add()

        assert calls == [("Worksheet 4", None, None)]
    finally:
        root.destroy()


def test_add_with_course_and_due_date_converts_local_time_to_utc():
    root = _root()
    try:
        calls = []
        dialog = AddManualAssignmentDialog(root, on_add=lambda *args: calls.append(args))
        dialog.name_entry.insert(0, "Worksheet 4")
        dialog.course_entry.insert(0, "Chemistry")
        dialog.due_entry.insert(0, "2026-08-05 23:59")

        dialog._handle_add()

        expected_due_at = (
            datetime.strptime("2026-08-05 23:59", "%Y-%m-%d %H:%M")
            .astimezone(timezone.utc)
            .strftime("%Y-%m-%dT%H:%M:%SZ")
        )
        assert calls == [("Worksheet 4", "Chemistry", expected_due_at)]
    finally:
        root.destroy()


def test_add_without_name_shows_error_and_does_not_call_on_add():
    root = _root()
    try:
        calls = []
        dialog = AddManualAssignmentDialog(root, on_add=lambda *args: calls.append(args))

        dialog._handle_add()

        assert calls == []
        assert "required" in dialog.error_label.cget("text").lower()
    finally:
        root.destroy()


def test_add_with_malformed_due_date_shows_error_and_does_not_call_on_add():
    root = _root()
    try:
        calls = []
        dialog = AddManualAssignmentDialog(root, on_add=lambda *args: calls.append(args))
        dialog.name_entry.insert(0, "Worksheet 4")
        dialog.due_entry.insert(0, "not a date")

        dialog._handle_add()

        assert calls == []
        assert dialog.error_label.cget("text") != ""
    finally:
        root.destroy()
```

- [ ] **Step 2: Run tests to verify they fail**

Run: `canvas-agent/venv/Scripts/python.exe -m pytest tests/ui/test_add_manual_assignment_dialog.py -v`
Expected: FAIL with `ModuleNotFoundError: No module named 'ui.add_manual_assignment_dialog'`

- [ ] **Step 3: Implement `ui/add_manual_assignment_dialog.py`**

Create `canvas-agent/ui/add_manual_assignment_dialog.py`:
```python
"""Small dialog for adding a manually-tracked (e.g. paper) assignment that
Canvas never sees. Follows the same pattern as ui/settings_dialog.py."""

from datetime import datetime, timezone
from typing import Callable

import customtkinter as ctk


class AddManualAssignmentDialog(ctk.CTkToplevel):
    def __init__(self, master, on_add: Callable[[str, str | None, str | None], None]):
        super().__init__(master)
        self._on_add = on_add

        self.title("Add Assignment")
        self.geometry("340x340")
        self.resizable(False, False)
        self.transient(master)
        self.grab_set()

        label_opts = {"font": ctk.CTkFont(size=11), "text_color": "gray", "anchor": "w"}
        section_pad = {"padx": 20, "pady": (14, 0)}

        ctk.CTkLabel(self, text="Name", **label_opts).pack(fill="x", **section_pad)
        self.name_entry = ctk.CTkEntry(self, placeholder_text="Worksheet 4")
        self.name_entry.pack(fill="x", padx=20, pady=(2, 0))

        ctk.CTkLabel(self, text="Course (optional)", **label_opts).pack(fill="x", **section_pad)
        self.course_entry = ctk.CTkEntry(self, placeholder_text="Chemistry")
        self.course_entry.pack(fill="x", padx=20, pady=(2, 0))

        ctk.CTkLabel(self, text="Due date (optional)", **label_opts).pack(fill="x", **section_pad)
        self.due_entry = ctk.CTkEntry(self, placeholder_text="YYYY-MM-DD HH:MM")
        self.due_entry.pack(fill="x", padx=20, pady=(2, 0))

        self.error_label = ctk.CTkLabel(self, text="", text_color="#e5484d", wraplength=300)
        self.error_label.pack(fill="x", padx=20, pady=(10, 0))

        button_row = ctk.CTkFrame(self, fg_color="transparent")
        button_row.pack(pady=16)
        ctk.CTkButton(button_row, text="Cancel", fg_color="gray40", command=self.destroy).pack(
            side="left", padx=6
        )
        ctk.CTkButton(button_row, text="Add", command=self._handle_add).pack(side="left", padx=6)

    def _handle_add(self) -> None:
        name = self.name_entry.get().strip()
        course_name = self.course_entry.get().strip() or None
        due_text = self.due_entry.get().strip()

        if not name:
            self.error_label.configure(text="Name is required.")
            return

        due_at = None
        if due_text:
            try:
                parsed_naive = datetime.strptime(due_text, "%Y-%m-%d %H:%M")
            except ValueError:
                self.error_label.configure(text="Due date must look like 2026-08-05 23:59.")
                return
            # A naive datetime's .astimezone(tz) treats it as local system
            # time and converts -- matching how Canvas due dates are always
            # stored/interpreted as UTC everywhere else in this codebase.
            due_at = parsed_naive.astimezone(timezone.utc).strftime("%Y-%m-%dT%H:%M:%SZ")

        self._on_add(name, course_name, due_at)
        self.destroy()
```

- [ ] **Step 4: Run tests to verify they pass**

Run: `canvas-agent/venv/Scripts/python.exe -m pytest tests/ui/test_add_manual_assignment_dialog.py -v`
Expected: PASS (4 passed)

- [ ] **Step 5: Commit**

```bash
git add canvas-agent/ui/add_manual_assignment_dialog.py canvas-agent/tests/ui/test_add_manual_assignment_dialog.py
git commit -m "feat: add AddManualAssignmentDialog"
```

---

### Task 6: Wire the "+" button and checkbox callback into `MainWindow`

**Files:**
- Modify: `canvas-agent/ui/window.py`
- Modify: `canvas-agent/tests/ui/test_window_grades_tab.py` (its `_make_window()` helper constructs `MainWindow` directly and must pass the two new required callbacks)
- Test: `canvas-agent/tests/ui/test_window_manual_assignments.py`

**Interfaces:**
- Consumes: `AssignmentCard`'s new `on_toggle_manual_complete` parameter (Task 4).
- Produces (used by Task 7): `MainWindow.__init__` gains two new **required** parameters: `on_add_manual_assignment: Callable[[], None]` and `on_toggle_manual_complete: Callable[[int], None]`.

- [ ] **Step 1: Write the failing tests**

Create `canvas-agent/tests/ui/test_window_manual_assignments.py`:
```python
from ui.window import MainWindow


def _make_window(on_add_manual_assignment=lambda: None, on_toggle_manual_complete=lambda manual_id: None):
    window = MainWindow(
        on_refresh_requested=lambda: None,
        on_minimize_to_tray=lambda: None,
        on_open_settings=lambda: None,
        on_test_celebration=lambda: None,
        on_add_manual_assignment=on_add_manual_assignment,
        on_toggle_manual_complete=on_toggle_manual_complete,
    )
    window.withdraw()
    return window


def test_add_button_triggers_callback():
    calls = []
    window = _make_window(on_add_manual_assignment=lambda: calls.append(True))
    try:
        window.add_manual_button.invoke()
        assert calls == [True]
    finally:
        window.destroy()


def test_rendered_manual_card_toggle_calls_window_callback():
    calls = []
    window = _make_window(on_toggle_manual_complete=lambda manual_id: calls.append(manual_id))
    try:
        window.set_assignments([
            {
                "is_manual": True,
                "manual_id": 7,
                "course_id": None,
                "course_name": "Chemistry",
                "name": "Worksheet 4",
                "due_at": None,
                "html_url": None,
            }
        ])
        window.update_idletasks()

        card = window.list_frame.winfo_children()[0]
        card._handle_toggle_complete()

        assert calls == [7]
    finally:
        window.destroy()
```

Modify `canvas-agent/tests/ui/test_window_grades_tab.py`'s `_make_window()` helper from:
```python
def _make_window():
    window = MainWindow(
        on_refresh_requested=lambda: None,
        on_minimize_to_tray=lambda: None,
        on_open_settings=lambda: None,
        on_test_celebration=lambda: None,
    )
    window.withdraw()
    return window
```
to:
```python
def _make_window():
    window = MainWindow(
        on_refresh_requested=lambda: None,
        on_minimize_to_tray=lambda: None,
        on_open_settings=lambda: None,
        on_test_celebration=lambda: None,
        on_add_manual_assignment=lambda: None,
        on_toggle_manual_complete=lambda manual_id: None,
    )
    window.withdraw()
    return window
```

- [ ] **Step 2: Run tests to verify they fail**

Run: `canvas-agent/venv/Scripts/python.exe -m pytest tests/ui/test_window_manual_assignments.py -v`
Expected: FAIL with `TypeError: MainWindow.__init__() got an unexpected keyword argument 'on_add_manual_assignment'`

- [ ] **Step 3: Implement the changes in `ui/window.py`**

In `__init__`, change the parameter list from:
```python
    def __init__(
        self,
        on_refresh_requested: Callable[[], None],
        on_minimize_to_tray: Callable[[], None],
        on_open_settings: Callable[[], None],
        on_test_celebration: Callable[[], None],
        always_on_top: bool = False,
    ):
        super().__init__()

        self._on_refresh_requested = on_refresh_requested
        self._on_minimize_to_tray = on_minimize_to_tray
        self._on_open_settings = on_open_settings
        self._on_test_celebration = on_test_celebration
```
to:
```python
    def __init__(
        self,
        on_refresh_requested: Callable[[], None],
        on_minimize_to_tray: Callable[[], None],
        on_open_settings: Callable[[], None],
        on_test_celebration: Callable[[], None],
        on_add_manual_assignment: Callable[[], None],
        on_toggle_manual_complete: Callable[[int], None],
        always_on_top: bool = False,
    ):
        super().__init__()

        self._on_refresh_requested = on_refresh_requested
        self._on_minimize_to_tray = on_minimize_to_tray
        self._on_open_settings = on_open_settings
        self._on_test_celebration = on_test_celebration
        self._on_add_manual_assignment = on_add_manual_assignment
        self._on_toggle_manual_complete = on_toggle_manual_complete
```

In `_build_header`, add the "+" button right after the existing `test_celebration_button` block:
```python
        self.add_manual_button = ctk.CTkButton(
            header, text="+", width=32, fg_color="gray40", command=self._on_add_manual_assignment
        )
        self.add_manual_button.grid(row=0, column=4, padx=(4, 0))
```

Replace `_render_assignments` from:
```python
    def _render_assignments(self) -> None:
        if not self._cached_assignments:
            ctk.CTkLabel(
                self.list_frame, text="Nothing outstanding. \U0001F389", text_color="gray"
            ).pack(pady=20)
            return

        for assignment in self._cached_assignments:
            AssignmentCard(self.list_frame, assignment).pack(fill="x", pady=4)
```
to:
```python
    def _render_assignments(self) -> None:
        if not self._cached_assignments:
            ctk.CTkLabel(
                self.list_frame, text="Nothing outstanding. \U0001F389", text_color="gray"
            ).pack(pady=20)
            return

        for assignment in self._cached_assignments:
            AssignmentCard(
                self.list_frame,
                assignment,
                on_toggle_manual_complete=self._on_toggle_manual_complete,
            ).pack(fill="x", pady=4)
```

- [ ] **Step 4: Run tests to verify they pass**

Run: `canvas-agent/venv/Scripts/python.exe -m pytest tests/ui/test_window_manual_assignments.py -v`
Expected: PASS (2 passed)

- [ ] **Step 5: Run the full test suite to check for regressions**

Run: `canvas-agent/venv/Scripts/python.exe -m pytest -v`
Expected: all tests pass (confirms the `test_window_grades_tab.py` update didn't break anything)

- [ ] **Step 6: Commit**

```bash
git add canvas-agent/ui/window.py canvas-agent/tests/ui/test_window_grades_tab.py canvas-agent/tests/ui/test_window_manual_assignments.py
git commit -m "feat: wire the add-manual-assignment button and checkbox callback into MainWindow"
```

---

### Task 7: Wire everything into `app.py`

**Files:**
- Modify: `canvas-agent/app.py`
- Test: `canvas-agent/tests/test_app_manual_assignments.py`

**Interfaces:**
- Consumes: `database.add_manual_assignment`/`get_active_manual_assignments`/`mark_manual_assignment_complete` (Task 1), `sync.merge_manual_assignments`/`assignment_key` (Task 2), `AddManualAssignmentDialog` (Task 5), `MainWindow`'s new constructor params (Task 6).
- Produces: `CanvasAgentApp.open_add_manual_assignment_dialog()`, `CanvasAgentApp.add_manual_assignment(name, course_name, due_at)`, `CanvasAgentApp.toggle_manual_assignment_complete(manual_id)`.

- [ ] **Step 1: Write the failing tests**

Create `canvas-agent/tests/test_app_manual_assignments.py`:
```python
from app import CanvasAgentApp


def test_add_manual_assignment_appears_in_window_without_a_sync(db):
    app = CanvasAgentApp()
    try:
        app.add_manual_assignment("Worksheet 4", "Chemistry", None)
        app.window.update()

        names = [a["name"] for a in app.window._cached_assignments]
        assert "Worksheet 4" in names
        assert len(db.get_active_manual_assignments()) == 1
    finally:
        app.window.destroy()


def test_toggle_manual_assignment_complete_removes_it_immediately(db):
    app = CanvasAgentApp()
    try:
        app.add_manual_assignment("Worksheet 4", "Chemistry", None)
        app.window.update()
        manual_id = next(
            a["manual_id"] for a in app.window._cached_assignments if a["name"] == "Worksheet 4"
        )

        app.toggle_manual_assignment_complete(manual_id)
        app.window.update()

        names = [a["name"] for a in app.window._cached_assignments]
        assert "Worksheet 4" not in names
        assert db.get_active_manual_assignments() == []
    finally:
        app.window.destroy()


def test_manual_assignment_survives_a_real_sync(db):
    app = CanvasAgentApp()
    try:
        app.add_manual_assignment("Worksheet 4", "Chemistry", None)
        app.window.update()

        app._refresh_once()
        app.window.update()

        names = [a["name"] for a in app.window._cached_assignments]
        assert "Worksheet 4" in names
    finally:
        app.window.destroy()
```

- [ ] **Step 2: Run tests to verify they fail**

Run: `canvas-agent/venv/Scripts/python.exe -m pytest tests/test_app_manual_assignments.py -v`
Expected: FAIL with `TypeError: MainWindow(...) missing 2 required positional arguments: 'on_add_manual_assignment' and 'on_toggle_manual_complete'`

- [ ] **Step 3: Implement the changes in `app.py`**

Change the import line:
```python
from core.sync import sync_with_canvas
```
to:
```python
from core.sync import assignment_key, merge_manual_assignments, sync_with_canvas
```

Add the import for the new dialog, alongside the existing `ui.settings_dialog` import:
```python
from ui.add_manual_assignment_dialog import AddManualAssignmentDialog
```

In `__init__`, add this line right after `self._known_graded_ids: set[int] | None = None`:
```python
        self._last_canvas_incomplete: list[dict] = []
```

Change the `MainWindow(...)` construction from:
```python
        self.window = MainWindow(
            on_refresh_requested=self.request_refresh,
            on_minimize_to_tray=self.minimize_to_tray,
            on_open_settings=self.open_settings,
            on_test_celebration=self.test_celebration,
            always_on_top=self.always_on_top,
        )
```
to:
```python
        self.window = MainWindow(
            on_refresh_requested=self.request_refresh,
            on_minimize_to_tray=self.minimize_to_tray,
            on_open_settings=self.open_settings,
            on_test_celebration=self.test_celebration,
            on_add_manual_assignment=self.open_add_manual_assignment_dialog,
            on_toggle_manual_complete=self.toggle_manual_assignment_complete,
            always_on_top=self.always_on_top,
        )
```

In `_refresh_once`, add this line right after `assignments = sync_result["incomplete"]`:
```python
            self._last_canvas_incomplete = [a for a in assignments if not a.get("is_manual")]
```

Change `_track_completions`'s dict-building line from:
```python
        current = {a["canvas_assignment_id"]: a for a in assignments}
```
to:
```python
        current = {assignment_key(a): a for a in assignments}
```

Add these new methods, right after `_filter_new_grades`:
```python
    def open_add_manual_assignment_dialog(self) -> None:
        AddManualAssignmentDialog(self.window, on_add=self.add_manual_assignment)

    def add_manual_assignment(self, name: str, course_name: str | None, due_at: str | None) -> None:
        database.add_manual_assignment(name, course_name, due_at)
        self._refresh_local_view()

    def toggle_manual_assignment_complete(self, manual_id: int) -> None:
        database.mark_manual_assignment_complete(manual_id)
        self._refresh_local_view()

    def _refresh_local_view(self) -> None:
        """Re-renders the Assignments tab from the last known Canvas data
        plus the current manual-assignment list, without hitting the
        Canvas API -- used right after adding or completing a manual
        assignment."""
        merged = merge_manual_assignments(self._last_canvas_incomplete)
        newly_completed_names = self._track_completions(merged)
        self.window.after(0, lambda: self.window.set_assignments(merged))
        if newly_completed_names:
            self.window.after(0, lambda: self.run_celebration(newly_completed_names))
```

- [ ] **Step 4: Run tests to verify they pass**

Run: `canvas-agent/venv/Scripts/python.exe -m pytest tests/test_app_manual_assignments.py -v`
Expected: PASS (3 passed)

- [ ] **Step 5: Run the full test suite**

Run: `canvas-agent/venv/Scripts/python.exe -m pytest -v`
Expected: all tests pass

- [ ] **Step 6: Commit**

```bash
git add canvas-agent/app.py canvas-agent/tests/test_app_manual_assignments.py
git commit -m "feat: wire manual assignment add/complete into the app"
```

---

### Task 8: Manual end-to-end verification

**Files:** none (verification only)

- [ ] **Step 1: Run the app in mock mode**

Run: `canvas-agent/venv/Scripts/python.exe app.py` (from `canvas-agent/`)

- [ ] **Step 2: Add a manual assignment**

Click the new "+" button. In the dialog, enter a name (e.g. "Worksheet 4"), a course (e.g. "Chemistry"), and a due date a few days out. Click "Add". Confirm:
- The dialog closes.
- The new entry appears in the Assignments tab immediately (no Refresh click needed), sorted correctly among the mock Canvas assignments by due date.
- It shows a checkbox instead of an "Open" button.

- [ ] **Step 3: Complete it**

Check the checkbox. Confirm the card disappears from the list immediately.

- [ ] **Step 4: Confirm it doesn't come back**

Click Refresh (triggers a real mock-mode sync). Confirm the completed manual assignment does not reappear, and any still-active Canvas mock assignments are unaffected.

- [ ] **Step 5: Confirm it survives a sync while still active**

Add another manual assignment, then click Refresh before completing it. Confirm it's still present in the list after the sync (proving it isn't wiped by the Canvas-rebuild path).

- [ ] **Step 6: Note results**

If everything in Steps 2-5 checks out, the feature is complete. If anything looks wrong, note exactly what and return to the relevant task above to fix it.

---

## Self-Review Notes

- **Spec coverage:** storage (Task 1), merge-at-read-time into the sync pipeline without ever persisting to the Canvas-owned table (Task 2), notification support with collision-safe ids (Task 3), checkbox UI on the card (Task 4), add dialog with correct local-to-UTC due-date conversion (Task 5), header button + card wiring (Task 6), full app wiring including the "no full sync needed" local refresh path (Task 7) — all five spec sections have a corresponding task.
- **Placeholder scan:** no TBD/TODO; every step has literal, runnable code.
- **Type consistency:** manual assignment dict shape (`is_manual, manual_id, course_id, course_name, name, due_at, html_url, submission_status, priority_score, last_checked`) is identical everywhere it's constructed (Task 2) and consumed (Tasks 3, 4, 6, 7). `assignment_key`'s signature and behavior are used identically in Tasks 3 and 7. `AddManualAssignmentDialog`'s `on_add` callback signature (`name, course_name, due_at`) matches exactly what `CanvasAgentApp.add_manual_assignment` accepts in Task 7.
- **Cross-task consistency check:** Task 7's `_refresh_once` now derives `_last_canvas_incomplete` by filtering `is_manual` back out of the already-merged list `sync_with_canvas` returns, rather than requiring `sync_with_canvas` to expose a second, separate return key — this keeps Task 2's return-shape change minimal (only the existing `"incomplete"` key's contents change) while still giving Task 7 what it needs for the local-only refresh path.
