# "What Should I Do?" Recommendation Implementation Plan

> **For agentic workers:** REQUIRED SUB-SKILL: Use superpowers:subagent-driven-development (recommended) or superpowers:executing-plans to implement this plan task-by-task. Steps use checkbox (`- [ ]`) syntax for tracking.

**Goal:** Add a third "Recommend" tab that picks exactly one task to work on right now — using deterministic, explainable scoring (no LLM) over the same Canvas + manual assignment data the app already tracks — with a due date, an estimated time range, a short "why," and (when the task doesn't fit in one sitting) a concrete first step.

**Architecture:** A new pure module `core/recommendation.py` scores every currently-cached assignment (urgency + workload estimate + course-grade-derived importance) and returns the top pick plus display text. `ui/window.py`'s Recommend tab renders it from the *same* `_cached_assignments`/`_cached_course_grades` the Assignments and Grades tabs already populate — no new data plumbing from `app.py` is needed, since that data is already flowing into the window on every sync.

**Tech Stack:** Python 3.14, customtkinter, pytest (existing `canvas-agent/pytest.ini`/`tests/conftest.py` `db` fixture, `--import-mode=importlib`).

## Global Constraints

- Python 3.14, existing venv at `canvas-agent/venv` — use `venv/Scripts/python.exe` for installs/running tests.
- Tests run from `canvas-agent/` via `venv/Scripts/python.exe -m pytest`. No new pytest config needed.
- No LLM/API call anywhere in this feature — every piece of generated text (scoring, "why," "next step") is a deterministic lookup or template, matching `core/priority.py`'s existing "Simple, explainable priority scoring (non-AI)" philosophy.
- `MainWindow.__init__`'s constructor signature does **not** change in this plan — the Recommend tab reads from `self._cached_assignments`/`self._cached_course_grades`, which `set_assignments`/`set_grades` already populate. `app.py` requires **no changes** for this feature.
- Match existing code style: short module-level docstring, minimal inline comments (only for non-obvious *why*), no docstring/type-hint bloat.
- The "time available" input is transient UI-only state (`MainWindow._time_available_minutes`), never persisted to settings or the database.

---

### Task 1: Carry `submission_types` onto assignment dicts

**Files:**
- Modify: `canvas-agent/core/sync.py`
- Modify: `canvas-agent/tests/core/test_sync.py`

**Interfaces:**
- Consumes: nothing new.
- Produces (used by Task 2): every dict in `sync_with_canvas(...)["incomplete"]` now has a `"submission_types": list[str]` key — the raw Canvas `submission_types` list for Canvas-sourced entries (`[]` if Canvas omitted it), and always `[]` for manual assignment dicts.

- [ ] **Step 1: Write the failing tests**

Add to `canvas-agent/tests/core/test_sync.py` (append to the existing file):
```python
def test_incomplete_assignment_carries_submission_types(db, monkeypatch):
    monkeypatch.setattr(sync, "get_active_courses", lambda client: [_course(1001, "Physics 101")])
    monkeypatch.setattr(
        sync,
        "get_assignments",
        lambda client, course_id: [
            {
                "id": 5001,
                "course_id": 1001,
                "name": "Reading Quiz 3",
                "due_at": None,
                "html_url": "https://canvas.example.edu/x",
                "submission_types": ["online_quiz"],
            }
        ],
    )
    monkeypatch.setattr(sync, "get_submission", lambda client, course_id, assignment_id: {"workflow_state": "unsubmitted"})
    monkeypatch.setattr(sync, "get_enrollment_grades", lambda client: [])

    result = sync.sync_with_canvas(client=None)

    assert result["incomplete"][0]["submission_types"] == ["online_quiz"]


def test_manual_assignment_has_empty_submission_types(db):
    db.add_manual_assignment("Worksheet 4", "Chemistry", None)

    merged = sync.merge_manual_assignments([])

    assert merged[0]["submission_types"] == []
```

- [ ] **Step 2: Run tests to verify they fail**

Run: `canvas-agent/venv/Scripts/python.exe -m pytest tests/core/test_sync.py -v` (from `canvas-agent/`)
Expected: FAIL with `KeyError: 'submission_types'`

- [ ] **Step 3: Implement the change in `core/sync.py`**

In `_build_sync_data`, add one key to the `incomplete.append({...})` dict literal (right after `"html_url": assignment.get("html_url"),`):
```python
                        "submission_types": assignment.get("submission_types") or [],
```

In `_manual_assignment_to_dict`, add one key to the returned dict (right after `"html_url": None,`):
```python
        "submission_types": [],
```

- [ ] **Step 4: Run tests to verify they pass**

Run: `canvas-agent/venv/Scripts/python.exe -m pytest tests/core/test_sync.py -v`
Expected: PASS (all tests in the file, including the 2 new ones)

- [ ] **Step 5: Commit**

```bash
git add canvas-agent/core/sync.py canvas-agent/tests/core/test_sync.py
git commit -m "feat: carry submission_types onto assignment dicts for the recommendation feature"
```

---

### Task 2: `core/recommendation.py` — scoring, why, and next-step logic

**Files:**
- Create: `canvas-agent/core/recommendation.py`
- Create: `canvas-agent/tests/core/test_recommendation.py`

**Interfaces:**
- Consumes: `assignment["submission_status"]`, `assignment["due_at"]`, `assignment["submission_types"]`, `assignment["course_id"]` (Task 1); `core.priority.calculate_priority`; `core.dates.parse_due_at`/`is_overdue`.
- Produces (used by Task 3 and 4):
  - `recommend(assignments: list[dict], course_grades: list[dict], time_available_minutes: int | None = None) -> dict | None` — `None` if `assignments` is empty, else `{"assignment": dict, "estimate_low": int, "estimate_high": int, "why": str, "next_step": str | None}`.
  - `estimate_minutes(assignment: dict) -> tuple[int, int]` — exposed for Task 3/4 if useful, but primarily an internal helper.

- [ ] **Step 1: Write the failing tests**

Create `canvas-agent/tests/core/test_recommendation.py`:
```python
from core import recommendation


def _assignment(
    name="Assignment",
    due_at=None,
    submission_status="not_started",
    submission_types=None,
    course_id=1001,
    html_url="https://canvas.example.edu/x",
):
    return {
        "canvas_assignment_id": hash(name) % 100000,
        "course_id": course_id,
        "course_name": "Physics 101",
        "name": name,
        "due_at": due_at,
        "html_url": html_url,
        "submission_status": submission_status,
        "priority_score": 0,
        "last_checked": "2026-08-01T00:00:00+00:00",
        "submission_types": submission_types or [],
    }


def test_recommend_returns_none_for_empty_list():
    assert recommendation.recommend([], []) is None


def test_estimate_minutes_uses_lookup_table():
    quiz = _assignment(submission_types=["online_quiz"])
    essay = _assignment(submission_types=["online_text_entry"])
    unknown = _assignment(submission_types=["some_future_type"])
    no_type = _assignment(submission_types=[])

    assert recommendation.estimate_minutes(quiz) == (15, 30)
    assert recommendation.estimate_minutes(essay) == (60, 120)
    assert recommendation.estimate_minutes(unknown) == (30, 60)
    assert recommendation.estimate_minutes(no_type) == (30, 60)


def test_recommend_prefers_overdue_over_due_soon():
    overdue = _assignment(name="Overdue Lab", due_at="2020-01-01T00:00:00Z", submission_status="not_started")
    due_soon = _assignment(name="Due Soon Quiz", due_at="2099-01-01T00:00:00Z", submission_status="not_started")

    result = recommendation.recommend([overdue, due_soon], [])

    assert result["assignment"]["name"] == "Overdue Lab"
    assert "overdue" in result["why"].lower()


def test_recommend_prefers_longer_task_when_equally_urgent():
    quiz = _assignment(name="Short Quiz", due_at=None, submission_types=["online_quiz"])
    essay = _assignment(name="Long Essay", due_at=None, submission_types=["online_text_entry"])

    result = recommendation.recommend([quiz, essay], [])

    assert result["assignment"]["name"] == "Long Essay"
    assert "longer than your other tasks" in result["why"]


def test_recommend_prefers_lower_grade_course_when_equally_urgent():
    weak_course = _assignment(name="Weak Course Homework", due_at=None, course_id=1001)
    strong_course = _assignment(name="Strong Course Homework", due_at=None, course_id=1002)
    course_grades = [
        {"course_id": 1001, "course_name": "Physics 101", "current_score": 60.0, "current_grade": "D-"},
        {"course_id": 1002, "course_name": "AP Calculus", "current_score": 98.0, "current_grade": "A+"},
    ]

    result = recommendation.recommend([weak_course, strong_course], course_grades)

    assert result["assignment"]["name"] == "Weak Course Homework"
    assert "boost" in result["why"]


def test_next_step_hidden_when_estimate_fits_default_session():
    quiz = _assignment(submission_types=["online_quiz"])  # (15, 30), low=15 <= 45

    result = recommendation.recommend([quiz], [])

    assert result["next_step"] is None


def test_next_step_shown_when_estimate_exceeds_default_session():
    essay = _assignment(submission_types=["online_text_entry"])  # (60, 120), low=60 > 45

    result = recommendation.recommend([essay], [])

    assert result["next_step"] is not None
    assert "outline" in result["next_step"]


def test_next_step_uses_time_available_and_is_prefixed():
    essay = _assignment(submission_types=["online_text_entry"])  # low=60

    result = recommendation.recommend([essay], [], time_available_minutes=20)

    assert result["next_step"].startswith("You have 20 minutes")
    assert "outline" in result["next_step"]


def test_next_step_hidden_when_it_fits_the_given_time_available():
    quiz = _assignment(submission_types=["online_quiz"])  # low=15

    result = recommendation.recommend([quiz], [], time_available_minutes=20)

    assert result["next_step"] is None
```

- [ ] **Step 2: Run tests to verify they fail**

Run: `canvas-agent/venv/Scripts/python.exe -m pytest tests/core/test_recommendation.py -v`
Expected: FAIL with `ModuleNotFoundError: No module named 'core.recommendation'`

- [ ] **Step 3: Implement `core/recommendation.py`**

Create `canvas-agent/core/recommendation.py`:
```python
"""Deterministic, rule-based "what should I work on right now" pick.
No AI/LLM call -- matches core/priority.py's "simple, explainable" scoring
philosophy: everything here is a lookup table or a template.
"""

from core import dates
from core.priority import calculate_priority

ESTIMATE_MINUTES = {
    "online_quiz": (15, 30),
    "discussion_topic": (15, 20),
    "online_text_entry": (60, 120),
    "online_upload": (30, 60),
    "media_recording": (30, 60),
}
DEFAULT_ESTIMATE_MINUTES = (30, 60)

NEXT_STEP_TEMPLATES = {
    "online_quiz": "Review your notes for the first 15-20 minutes, then start the quiz.",
    "discussion_topic": "Spend 10 minutes reading the prompt and prior posts, then draft your reply.",
    "online_text_entry": "Spend the next 30 minutes on an outline or the first section.",
    "online_upload": "Spend the next 30 minutes gathering your materials and starting the first part.",
}
DEFAULT_NEXT_STEP = "Spend the next 20-30 minutes just getting started."

_DEFAULT_SESSION_MINUTES = 45
_DEFAULT_COURSE_IMPORTANCE_WEIGHT = 20
_LOW_GRADE_THRESHOLD = 80


def _submission_type(assignment: dict) -> str | None:
    types = assignment.get("submission_types") or []
    return types[0] if types else None


def estimate_minutes(assignment: dict) -> tuple[int, int]:
    return ESTIMATE_MINUTES.get(_submission_type(assignment), DEFAULT_ESTIMATE_MINUTES)


def _course_current_score(assignment: dict, course_grades: list[dict]) -> float | None:
    course_id = assignment.get("course_id")
    if course_id is None:
        return None
    for grade in course_grades:
        if grade["course_id"] == course_id:
            return grade.get("current_score")
    return None


def _score(assignment: dict, course_grades: list[dict]) -> int:
    urgency = calculate_priority(assignment["submission_status"], assignment["due_at"])

    low, high = estimate_minutes(assignment)
    workload = (low + high) // 2 // 10

    current_score = _course_current_score(assignment, course_grades)
    importance = _DEFAULT_COURSE_IMPORTANCE_WEIGHT if current_score is None else int(100 - current_score)

    return urgency + workload + importance


def _sort_key(assignment: dict, course_grades: list[dict]):
    # Highest score first; earliest due date (nulls last) breaks ties --
    # mirrors core.sync._sort_key's due-date-tiebreak convention.
    due_at = assignment["due_at"]
    return (-_score(assignment, course_grades), due_at is None, due_at)


def _why(chosen: dict, assignments: list[dict], course_grades: list[dict]) -> str:
    due_at = dates.parse_due_at(chosen["due_at"])
    lead = "This is overdue." if dates.is_overdue(due_at) else "This is your highest-priority upcoming assignment."

    # Strictly greater than every other candidate -- a tie (e.g. two
    # assignments that both fall through to the same default estimate)
    # should not claim to be "longer than your other tasks", since it
    # isn't. This lets the low-grade-course clause below apply instead.
    chosen_mid = sum(estimate_minutes(chosen)) // 2
    is_longest = len(assignments) > 1 and all(
        chosen_mid > sum(estimate_minutes(a)) // 2 for a in assignments if a is not chosen
    )

    current_score = _course_current_score(chosen, course_grades)

    if is_longest:
        return lead + " It will also take longer than your other tasks."
    if current_score is not None and current_score < _LOW_GRADE_THRESHOLD:
        return lead + " Your grade in this course could use the boost."
    return lead


def _next_step(chosen: dict, time_available_minutes: int | None) -> str | None:
    low, _ = estimate_minutes(chosen)
    threshold = time_available_minutes if time_available_minutes is not None else _DEFAULT_SESSION_MINUTES

    if low <= threshold:
        return None

    template = NEXT_STEP_TEMPLATES.get(_submission_type(chosen), DEFAULT_NEXT_STEP)
    if time_available_minutes is not None:
        return f"You have {time_available_minutes} minutes — spend it on: {template}"
    return template


def recommend(
    assignments: list[dict],
    course_grades: list[dict],
    time_available_minutes: int | None = None,
) -> dict | None:
    if not assignments:
        return None

    chosen = min(assignments, key=lambda a: _sort_key(a, course_grades))
    low, high = estimate_minutes(chosen)

    return {
        "assignment": chosen,
        "estimate_low": low,
        "estimate_high": high,
        "why": _why(chosen, assignments, course_grades),
        "next_step": _next_step(chosen, time_available_minutes),
    }
```

- [ ] **Step 4: Run tests to verify they pass**

Run: `canvas-agent/venv/Scripts/python.exe -m pytest tests/core/test_recommendation.py -v`
Expected: PASS (10 passed)

- [ ] **Step 5: Commit**

```bash
git add canvas-agent/core/recommendation.py canvas-agent/tests/core/test_recommendation.py
git commit -m "feat: add core/recommendation.py deterministic scoring engine"
```

---

### Task 3: `ui/recommendation_card.py` — recommendation display widget

**Files:**
- Create: `canvas-agent/ui/recommendation_card.py`
- Create: `canvas-agent/tests/ui/test_recommendation_card.py`

**Interfaces:**
- Consumes: the `dict` shape `core.recommendation.recommend(...)` returns (Task 2).
- Produces (used by Task 4): `RecommendationCard(master, recommendation: dict, **kwargs)` — a `ctk.CTkFrame`.

*Note: these tests instantiate real customtkinter/Tk widgets and require a display.*

- [ ] **Step 1: Write the failing tests**

Create `canvas-agent/tests/ui/test_recommendation_card.py`:
```python
import customtkinter as ctk

from ui.recommendation_card import RecommendationCard


def _root():
    root = ctk.CTk()
    root.withdraw()
    return root


def _recommendation(next_step=None, html_url="https://canvas.example.edu/x"):
    return {
        "assignment": {
            "name": "AP Physics Lab Report",
            "due_at": "2026-08-05T23:59:00Z",
            "html_url": html_url,
        },
        "estimate_low": 60,
        "estimate_high": 90,
        "why": "This is your highest-priority upcoming assignment.",
        "next_step": next_step,
    }


def test_renders_core_fields_and_view_button():
    root = _root()
    try:
        card = RecommendationCard(root, _recommendation())
        card.update_idletasks()

        texts = [w.cget("text") for w in card.winfo_children() if "text" in w.keys()]
        assert any("AP Physics Lab Report" in t for t in texts)
        assert any("60" in t and "90" in t for t in texts)
        assert any("highest-priority" in t for t in texts)
        assert any(t == "View Assignment" for t in texts)
    finally:
        root.destroy()


def test_hides_next_step_when_none():
    root = _root()
    try:
        card = RecommendationCard(root, _recommendation(next_step=None))
        card.update_idletasks()

        texts = [w.cget("text") for w in card.winfo_children() if "text" in w.keys()]
        assert not any("Next step" in t for t in texts)
    finally:
        root.destroy()


def test_shows_next_step_when_present():
    root = _root()
    try:
        card = RecommendationCard(root, _recommendation(next_step="Spend the next 30 minutes on an outline."))
        card.update_idletasks()

        texts = [w.cget("text") for w in card.winfo_children() if "text" in w.keys()]
        assert any("Next step" in t and "outline" in t for t in texts)
    finally:
        root.destroy()


def test_hides_view_button_when_no_html_url():
    root = _root()
    try:
        card = RecommendationCard(root, _recommendation(html_url=None))
        card.update_idletasks()

        texts = [w.cget("text") for w in card.winfo_children() if "text" in w.keys()]
        assert not any(t == "View Assignment" for t in texts)
    finally:
        root.destroy()
```

- [ ] **Step 2: Run tests to verify they fail**

Run: `canvas-agent/venv/Scripts/python.exe -m pytest tests/ui/test_recommendation_card.py -v`
Expected: FAIL with `ModuleNotFoundError: No module named 'ui.recommendation_card'`

- [ ] **Step 3: Implement `ui/recommendation_card.py`**

Create `canvas-agent/ui/recommendation_card.py`:
```python
"""Displays the single recommended task from core.recommendation.recommend,
shown in the main window's Recommend tab."""

import webbrowser

import customtkinter as ctk

from core import dates

_NEXT_STEP_COLOR = "#f5a623"


class RecommendationCard(ctk.CTkFrame):
    def __init__(self, master, recommendation: dict, **kwargs):
        super().__init__(master, corner_radius=8, **kwargs)
        self.grid_columnconfigure(0, weight=1)

        assignment = recommendation["assignment"]
        row = 0

        ctk.CTkLabel(
            self,
            text=f'Work on: {assignment["name"]}',
            font=ctk.CTkFont(size=15, weight="bold"),
            anchor="w",
            wraplength=300,
            justify="left",
        ).grid(row=row, column=0, sticky="w", padx=14, pady=(12, 2))
        row += 1

        ctk.CTkLabel(
            self,
            text=f'Due: {dates.format_due_label(assignment["due_at"])}',
            font=ctk.CTkFont(size=12),
            text_color="gray",
            anchor="w",
        ).grid(row=row, column=0, sticky="w", padx=14)
        row += 1

        ctk.CTkLabel(
            self,
            text=f'Estimated time: {recommendation["estimate_low"]}-{recommendation["estimate_high"]} min',
            font=ctk.CTkFont(size=12),
            text_color="gray",
            anchor="w",
        ).grid(row=row, column=0, sticky="w", padx=14, pady=(0, 8))
        row += 1

        ctk.CTkLabel(
            self,
            text=f'Why: {recommendation["why"]}',
            font=ctk.CTkFont(size=12),
            anchor="w",
            wraplength=300,
            justify="left",
        ).grid(row=row, column=0, sticky="w", padx=14, pady=(0, 8))
        row += 1

        if recommendation["next_step"]:
            ctk.CTkLabel(
                self,
                text=f'Next step: {recommendation["next_step"]}',
                font=ctk.CTkFont(size=12, weight="bold"),
                text_color=_NEXT_STEP_COLOR,
                anchor="w",
                wraplength=300,
                justify="left",
            ).grid(row=row, column=0, sticky="w", padx=14, pady=(0, 8))
            row += 1

        url = assignment.get("html_url")
        if url:
            ctk.CTkButton(
                self, text="View Assignment", command=lambda: webbrowser.open(url)
            ).grid(row=row, column=0, padx=14, pady=(0, 12))
```

- [ ] **Step 4: Run tests to verify they pass**

Run: `canvas-agent/venv/Scripts/python.exe -m pytest tests/ui/test_recommendation_card.py -v`
Expected: PASS (4 passed)

- [ ] **Step 5: Commit**

```bash
git add canvas-agent/ui/recommendation_card.py canvas-agent/tests/ui/test_recommendation_card.py
git commit -m "feat: add RecommendationCard widget"
```

---

### Task 4: Wire the Recommend tab into `MainWindow`

**Files:**
- Modify: `canvas-agent/ui/window.py`
- Test: `canvas-agent/tests/ui/test_window_recommend_tab.py`

**Interfaces:**
- Consumes: `core.recommendation.recommend` (Task 2), `RecommendationCard` (Task 3).
- Produces: no public API changes — `MainWindow.__init__`'s signature is unchanged (per this plan's Global Constraints). Internally adds `self._time_available_minutes: int | None = None` and a third tab that reads from the already-existing `self._cached_assignments`/`self._cached_course_grades`.

- [ ] **Step 1: Write the failing tests**

Create `canvas-agent/tests/ui/test_window_recommend_tab.py`:
```python
from ui.window import MainWindow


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


def _canvas_assignment(name="Reading Quiz 3", due_at=None, submission_types=None):
    return {
        "canvas_assignment_id": 5001,
        "course_id": 1001,
        "course_name": "Physics 101",
        "name": name,
        "due_at": due_at,
        "html_url": "https://canvas.example.edu/x",
        "submission_status": "not_started",
        "priority_score": 0,
        "last_checked": "2026-08-01T00:00:00+00:00",
        "submission_types": submission_types or ["online_quiz"],
    }


def test_recommend_tab_renders_a_card_when_assignments_exist():
    window = _make_window()
    try:
        window.set_assignments([_canvas_assignment()])
        window.set_grades(course_grades=[], assignment_grades=[])

        window._handle_tab_change("Recommend")
        window.update_idletasks()

        from ui.recommendation_card import RecommendationCard
        cards = [c for c in window.list_frame.winfo_children() if isinstance(c, RecommendationCard)]
        assert len(cards) == 1
    finally:
        window.destroy()


def test_recommend_tab_shows_empty_state_when_no_assignments():
    window = _make_window()
    try:
        window.set_assignments([])
        window.set_grades(course_grades=[], assignment_grades=[])

        window._handle_tab_change("Recommend")
        window.update_idletasks()

        from ui.recommendation_card import RecommendationCard
        cards = [c for c in window.list_frame.winfo_children() if isinstance(c, RecommendationCard)]
        assert cards == []
    finally:
        window.destroy()


def test_applying_time_available_changes_the_next_step_text():
    window = _make_window()
    try:
        window.set_assignments([_canvas_assignment(submission_types=["online_text_entry"])])
        window.set_grades(course_grades=[], assignment_grades=[])

        window._handle_tab_change("Recommend")
        window.update_idletasks()

        window._handle_apply_time_available("20")
        window.update_idletasks()

        assert window._time_available_minutes == 20

        from ui.recommendation_card import RecommendationCard
        card = next(c for c in window.list_frame.winfo_children() if isinstance(c, RecommendationCard))
        texts = [w.cget("text") for w in card.winfo_children() if "text" in w.keys()]
        assert any("You have 20 minutes" in t for t in texts)
    finally:
        window.destroy()
```

- [ ] **Step 2: Run tests to verify they fail**

Run: `canvas-agent/venv/Scripts/python.exe -m pytest tests/ui/test_window_recommend_tab.py -v`
Expected: FAIL — `_handle_tab_change("Recommend")` renders nothing (falls through to `_render_assignments`, since the segmented button only knows `["Assignments", "Grades"]` and `_render_active_tab` has no `"Recommend"` branch), so no `RecommendationCard` is found.

- [ ] **Step 3: Implement the changes in `ui/window.py`**

Add the imports at the top, alongside the other `ui.*`/`core.*`-adjacent imports:
```python
from core.recommendation import recommend
from ui.recommendation_card import RecommendationCard
```

In `__init__`, add this line right after `self._active_tab = "Assignments"`:
```python
        self._time_available_minutes: int | None = None
```

In `_build_header`, change the segmented button's values from:
```python
        self.tab_selector = ctk.CTkSegmentedButton(
            header, values=["Assignments", "Grades"], command=self._handle_tab_change
        )
```
to:
```python
        self.tab_selector = ctk.CTkSegmentedButton(
            header, values=["Assignments", "Grades", "Recommend"], command=self._handle_tab_change
        )
```

In `_render_active_tab`, change:
```python
    def _render_active_tab(self) -> None:
        for child in self.list_frame.winfo_children():
            child.destroy()

        if self._active_tab == "Grades":
            self._render_grades()
        else:
            self._render_assignments()
```
to:
```python
    def _render_active_tab(self) -> None:
        for child in self.list_frame.winfo_children():
            child.destroy()

        if self._active_tab == "Grades":
            self._render_grades()
        elif self._active_tab == "Recommend":
            self._render_recommend()
        else:
            self._render_assignments()
```

Add these new methods, right after `_render_grades`:
```python
    def _render_recommend(self) -> None:
        self._build_time_available_row()

        recommendation = recommend(
            self._cached_assignments, self._cached_course_grades, self._time_available_minutes
        )
        if recommendation is None:
            ctk.CTkLabel(
                self.list_frame,
                text="Nothing outstanding right now — you're all caught up! \U0001F389",
                text_color="gray",
            ).pack(pady=20)
            return

        RecommendationCard(self.list_frame, recommendation).pack(fill="x", pady=4)

    def _build_time_available_row(self) -> None:
        row = ctk.CTkFrame(self.list_frame, fg_color="transparent")
        row.pack(fill="x", pady=(0, 8))

        entry = ctk.CTkEntry(row, width=80, placeholder_text="minutes")
        entry.pack(side="left", padx=(0, 6))
        if self._time_available_minutes is not None:
            entry.insert(0, str(self._time_available_minutes))

        ctk.CTkButton(
            row, text="Apply", width=60, command=lambda: self._handle_apply_time_available(entry.get())
        ).pack(side="left")

    def _handle_apply_time_available(self, text: str) -> None:
        text = text.strip()
        self._time_available_minutes = int(text) if text.isdigit() else None
        self._render_active_tab()
```

- [ ] **Step 4: Run tests to verify they pass**

Run: `canvas-agent/venv/Scripts/python.exe -m pytest tests/ui/test_window_recommend_tab.py -v`
Expected: PASS (3 passed)

- [ ] **Step 5: Run the full test suite to check for regressions**

Run: `canvas-agent/venv/Scripts/python.exe -m pytest -v`
Expected: all tests pass (confirms the tab-selector/`_render_active_tab` changes didn't break the Assignments/Grades tabs)

- [ ] **Step 6: Commit**

```bash
git add canvas-agent/ui/window.py canvas-agent/tests/ui/test_window_recommend_tab.py
git commit -m "feat: add Recommend tab to the main window"
```

---

### Task 5: Manual end-to-end verification

**Files:** none (verification only)

- [ ] **Step 1: Run the app in mock mode**

Run: `canvas-agent/venv/Scripts/python.exe app.py` (from `canvas-agent/`)

- [ ] **Step 2: Verify the Assignments and Grades tabs are unchanged**

Confirm both existing tabs still work exactly as before — this feature added no changes to `app.py`, so nothing about the sync/notification/grades flow should differ.

- [ ] **Step 3: Verify the Recommend tab**

Click the new "Recommend" segment. Confirm:
- A single recommendation card appears, naming one of the mock assignments.
- The "Due," "Estimated time," and "Why" lines are populated and read sensibly given the mock data (e.g. the overdue "Lab Report 4" or the essay-shaped assignment should plausibly win over shorter/less-urgent ones).
- If the picked assignment's estimate exceeds 45 minutes, a "Next step" line appears with reasonable phrasing.
- Clicking "View Assignment" opens the mock `html_url` in the browser.

- [ ] **Step 4: Verify the time-available field**

Enter a small number (e.g. "10") in the minutes field and click "Apply." Confirm the recommendation still shows the same top pick (urgency shouldn't change because of this field) but the "Next step" text now starts with "You have 10 minutes."

- [ ] **Step 5: Verify the empty state**

Complete/dismiss all mock assignments somehow reachable in the UI (or check with an empty manual-assignment-only state if mock data can't be fully cleared) — at minimum, confirm the empty-state message renders correctly when `core.recommendation.recommend([], [])` is the effective input (already covered by Task 4's automated test; use this step to visually confirm the wording and styling look right).

- [ ] **Step 6: Note results**

If everything in Steps 2-5 checks out, the feature is complete. If anything looks wrong, note exactly what and return to the relevant task above to fix it.

---

## Self-Review Notes

- **Spec coverage:** third tab (Task 4), scoring/why/next-step engine (Task 2), the required `submission_types` plumbing the spec called out explicitly (Task 1), the display widget (Task 3), and manual verification of the time-available field and empty state (Task 5) — all spec sections have a corresponding task.
- **Placeholder scan:** no TBD/TODO; every step has literal, runnable code.
- **Type consistency:** the `recommend(...)` return shape (`assignment, estimate_low, estimate_high, why, next_step`) is identical everywhere it's produced (Task 2) and consumed (Tasks 3, 4). `estimate_minutes`'s `(low, high)` tuple shape is used consistently in scoring, "why," and "next step" logic within Task 2.
- **No `app.py` changes:** confirmed the Recommend tab only reads `MainWindow`'s already-populated `_cached_assignments`/`_cached_course_grades` — no new setter, no new constructor parameter, no new callback. This keeps the feature's blast radius to `core/sync.py` (one additive key), one new pure module, one new widget, and `ui/window.py`.
