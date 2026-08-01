# Canvas Grades Tab — Design

## Background

The app (`canvas-agent/`) already talks to the real Canvas LMS REST API to track
incomplete assignments. Infinite Campus was evaluated as a grade source but
has no supported self-service API for an individual student (see prior
conversation) — CCSD's grade data is only reachable through the Campus
portal/app or a district-issued OneRoster integration, neither of which fits
a personal desktop app. Since some teachers post grades directly in Canvas,
this feature adds a **Grades tab** that surfaces whatever grade data Canvas
already exposes, as a partial substitute.

Today, `core/status.py` explicitly filters graded/submitted assignments **out**
of the incomplete list, and `canvas/submissions.py` never even reads the
`score` field. This is genuinely new functionality, not a dormant feature.

## Goals

- Show, per course: the overall computed grade, and the individual graded
  assignment scores underneath it.
- Reuse the existing sync cycle (manual refresh + background loop) rather
  than adding a second polling path.
- Notify the user when a new grade is posted, using the existing
  notification-dedup mechanism so it survives restarts and doesn't repeat.
- Keep mock mode fully functional so the UI can be exercised without a real
  Canvas token.

## Non-goals

- No editing/interacting with grades — read-only.
- No re-notification when a previously-posted grade changes (regrades).
- No grade trend history/graphing — just current state.

## Data flow (Canvas API)

Two new data sources, both fetched during the existing sync cycle:

1. **Course-level grade** — one call:
   `GET /api/v1/users/self/enrollments?state[]=active&type[]=StudentEnrollment`
   Each enrollment object includes `course_id` and a `grades` hash with
   `current_score` / `current_grade`.

2. **Per-assignment scores** — no new call needed. `core/sync.py` already
   iterates every course → assignment → submission to build the incomplete
   list. That same loop is extended to also collect graded entries
   (`submission.score`, `submission.grade`, `assignment.points_possible`,
   `submission.graded_at`) instead of discarding them once
   `determine_status()` returns `GRADED`.

`core/sync.py`'s `sync_with_canvas(client)` changes shape from returning just
the incomplete list to returning:

```python
{
    "incomplete": [...],        # unchanged shape
    "course_grades": [
        {"course_id": ..., "course_name": ..., "current_score": 91.4, "current_grade": "A-", "last_checked": ...},
        ...
    ],
    "assignment_grades": [
        {"canvas_assignment_id": ..., "course_id": ..., "course_name": ...,
         "name": ..., "score": 45, "points_possible": 50, "grade": "45",
         "graded_at": ..., "html_url": ..., "last_checked": ...},
        ...
    ],
}
```

New module `canvas/grades.py` holds `get_enrollment_grades(client)` (mirrors
the style of `canvas/courses.py` / `canvas/assignments.py`, mock-mode aware).

## Storage

Two new tables in `storage/database.py`, following the existing "Canvas is
the source of truth, full rebuild every refresh" pattern already used for
`assignments`:

```sql
CREATE TABLE course_grades (
    course_id INTEGER PRIMARY KEY,
    course_name TEXT NOT NULL,
    current_score REAL,
    current_grade TEXT,
    last_checked TEXT
)

CREATE TABLE assignment_grades (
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
```

`replace_course_grades(...)` / `replace_assignment_grades(...)` mirror
`replace_assignments(...)`: delete-all-then-insert on every sync.

## Sync orchestration

`core/sync.py`:
- The existing per-course/per-assignment loop (currently in
  `build_incomplete_list`) is extended to branch on the status returned by
  `determine_status()`: statuses in `VISIBLE_STATUSES` go to the incomplete
  list as today; `AssignmentStatus.GRADED` goes to a new graded-assignments
  list instead of being dropped.
- A new call to fetch enrollment grades is added alongside the existing
  courses call.
- `sync_with_canvas` persists all three result sets and returns all three to
  the caller.

## UI

`ui/window.py` gets a two-way toggle in the header, next to the existing
Refresh/⚙/🎉 buttons: **"Assignments" | "Grades"**. Switching tabs swaps what's
rendered in the existing `list_frame` scrollable area — no new window, no
resize logic.

New component `ui/grade_section.py`, one instance per course:
- Header row: course name + `current_grade (current_score%)`, color-coded
  using the same urgency-color pattern as `assignment_card.py`
  (green ≥ 90, yellow 70–89, red < 70).
- Rows underneath: each graded assignment as `name — score/points_possible`;
  clicking a row opens it in Canvas via `webbrowser.open(html_url)`, same as
  `AssignmentCard`.

`MainWindow` gets `set_grades(course_grades, assignment_grades)` alongside
the existing `set_assignments(...)`; both are cached, and the active tab
re-renders from cache on toggle (no re-fetch needed to switch tabs).

`app.py`'s `_refresh_once` calls both setters after each sync.

## Notifications

New notification type `"graded"` in `core/notifications.py`, reusing the
existing `notification_log` table (same dedup mechanism as due-date
notifications, so it survives restarts and fires once per assignment):

> "New grade posted: {course}: {assignment} — {score}/{points_possible}"

Fired from `_refresh_once` alongside the existing `check_and_notify` call,
gated by the same `notifications_enabled` setting.

## Mock data

`canvas/mock_data.py` gets:
- A mock enrollments response (`get_mock_enrollment_grades()`), one entry per
  mock course with a plausible `current_score`/`current_grade`.
- The existing graded mock submission (course 1003 / assignment 5006) gets
  real `score` and `points_possible` values so mock mode can exercise the
  Grades tab meaningfully. `points_possible` is added to that mock
  assignment too.

## Testing

- Unit tests for the extended sync loop: an assignment with a graded
  submission ends up in `assignment_grades`, not `incomplete`.
- Unit tests for `core/notifications.py`'s new `"graded"` dedup path (fires
  once, not again on a second identical sync).
- Manual verification in mock mode: toggle to the Grades tab, confirm course
  header + assignment rows render and color-code correctly.
