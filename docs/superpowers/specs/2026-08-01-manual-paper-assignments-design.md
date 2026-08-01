# Manual (Paper) Assignments — Design

## Background

Canvas is the app's source of truth for the incomplete-assignment list, but
some teachers assign work that never gets tracked in Canvas at all (handed
out on paper, announced verbally, etc.). `core/status.py` already treats
`submission_types: ["on_paper"]` Canvas assignments as `EXEMPT` — i.e.
already-known paper assignments are deliberately excluded from the list,
which is correct for Canvas-side paper assignments but doesn't help with
paper work that was never entered into Canvas at all.

This feature lets the student manually add their own to-do entries (name,
optional course, optional due date) that live alongside the Canvas-synced
list and can be checked off directly in the app.

## Goals

- Add a manual assignment via a small dialog (name, optional free-text
  course, optional due date).
- Manual assignments appear mixed into the same Assignments tab list as
  Canvas ones, sorted together by due date/priority.
- Mark a manual assignment complete via a checkbox on its card; it
  disappears from the list immediately, no Canvas sync required.
- Manual assignments get the same due-soon/overdue desktop notifications
  Canvas assignments already get.
- Manual assignments survive every Canvas sync (Canvas fully rebuilds the
  `assignments` table on every refresh; manual entries must not be wiped by
  that rebuild).

## Non-goals

- No editing or deleting a manual assignment once added (only add + mark
  complete). A future feature can add that if it turns out to be needed.
- No "un-complete" action.
- No syncing manual assignments to Canvas — they are purely local.

## Storage

New table in `storage/database.py`, separate from `assignments` (which is
fully rebuilt every sync — a manual entry must not live there):

```sql
CREATE TABLE manual_assignments (
    id INTEGER PRIMARY KEY AUTOINCREMENT,
    name TEXT NOT NULL,
    course_name TEXT,
    due_at TEXT,
    completed INTEGER NOT NULL DEFAULT 0,
    created_at TEXT NOT NULL
)
```

New functions: `add_manual_assignment(name, course_name, due_at) -> int`
(returns the new row's id), `get_active_manual_assignments() -> list[Row]`
(`WHERE completed = 0`), `mark_manual_assignment_complete(id) -> None`.

## Merging into the Assignments list

`core/sync.py`'s `sync_with_canvas` builds the Canvas-sourced incomplete
list as today, then appends the active manual assignments (converted to the
same dict shape `AssignmentCard` already expects, plus two extra keys:
`is_manual: True` and `manual_id`), computing each one's `priority_score`
via the existing `core.priority.calculate_priority(status, due_at)` (passing
a non-`MISSING` status so only the due-date component applies). The
combined list is sorted together with the existing `_sort_key`, so manual
and Canvas entries interleave correctly by urgency.

Manual assignment dict shape:
```python
{
    "is_manual": True,
    "manual_id": 7,
    "course_name": "Chemistry" or None,
    "name": "Worksheet 4",
    "due_at": "2026-08-05T23:59:00Z" or None,
    "html_url": None,
    "submission_status": "manual",
    "priority_score": 30,
    "last_checked": checked_at,
}
```
(No `canvas_assignment_id` — manual entries never touch the `assignments`
table or its notification dedup keyed on that column; see Notifications
below.)

## UI

- A new "+" button in `ui/window.py`'s header (next to Refresh/⚙/🎉) opens a
  new `ui/add_manual_assignment_dialog.py` dialog, following the same
  pattern as the existing `ui/settings_dialog.py`: text entry for name
  (required), text entry for course (optional), a due-date entry (optional,
  free-text `YYYY-MM-DD HH:MM`). `core/dates.py`'s `parse_due_at` expects
  Canvas's exact `"%Y-%m-%dT%H:%M:%SZ"` ISO format — the same format every
  other piece of code (sort key, notification thresholds, `format_due_label`)
  already assumes — so the dialog parses the user's `YYYY-MM-DD HH:MM` input
  with `datetime.strptime(..., "%Y-%m-%d %H:%M")` and converts it to that
  same `"%Y-%m-%dT%H:%M:%SZ"` string before calling
  `database.add_manual_assignment(...)`, so `due_at` is stored in exactly
  the format every downstream consumer already expects. An empty due-date
  field stores `None`, matching how Canvas assignments with no due date are
  already handled (sorts to the end of the list). On save, the dialog
  triggers an immediate local re-render (no Canvas sync needed) via the
  same cache-then-render path `set_assignments` already uses.
- `ui/assignment_card.py`'s `AssignmentCard` branches on `assignment.get("is_manual")`:
  Canvas cards keep the existing "Open" button (opens `html_url` in the
  browser); manual cards show a checkbox in its place. Checking it calls
  back through `on_toggle_manual_complete(manual_id)`, which calls
  `database.mark_manual_assignment_complete(manual_id)` and removes the
  card from the visible list immediately (a local re-render from the
  already-cached list minus that entry, not a full re-sync).

## Notifications

`core/notifications.py`'s `check_and_notify` already dedups desktop
notifications via `notification_log`, keyed on `(canvas_assignment_id,
notification_type)`. Manual assignments reuse the exact same function
(same due-soon/overdue text and thresholds), but their `manual_id` comes
from a separate autoincrement space that could numerically collide with a
real Canvas assignment ID sharing the same table.

Fix: when calling `was_notification_sent`/`mark_notification_sent` for a
manual assignment, use `-manual_id` (negative) as the id argument. Real
Canvas assignment IDs are always positive, so this guarantees zero
collision with zero schema changes. `check_and_notify` is extended to
accept assignment dicts that carry `is_manual`/`manual_id` and picks the
right id key accordingly; the message text is otherwise unchanged.

Manual assignments **are** included in `clear_stale_notifications`'s
tracked-id list, keyed by `assignment_key` (i.e. `-manual_id`). That
function is a `DELETE ... WHERE canvas_assignment_id NOT IN (...)`, so
omitting an id does not merely skip clearing it — it actively deletes it.
`core.sync` therefore builds its tracked-id list from the fully **merged**
(Canvas + manual) incomplete list, not the pure Canvas one. The result:
an active manual assignment keeps its notification history across syncs,
so `check_and_notify`'s dedup holds and its "new"/"due_soon"/"overdue"
toasts fire once rather than once per refresh cycle. When a manual
assignment is completed it drops out of `get_active_manual_assignments()`
and thus out of the merged list, so its history is cleared on the next
sync — harmless, since there is no "un-complete" action (non-goal).

## Testing

- Storage: add/get-active/mark-complete round-trip; a completed entry
  disappears from `get_active_manual_assignments()`.
- Sync: a manual assignment merges into `sync_with_canvas`'s returned
  incomplete list, sorted correctly alongside Canvas ones.
- Notifications: a manual assignment's due-soon/overdue notification fires
  once (dedup works) and does not collide with a Canvas assignment sharing
  the same numeric id.
- UI: `AssignmentCard` renders a checkbox (not an "Open" button) for a
  manual assignment; checking it triggers the completion callback with the
  right `manual_id`.
- Manual verification in mock mode: add a manual assignment via the dialog,
  confirm it appears sorted correctly among mock Canvas assignments, check
  it complete, confirm it disappears immediately without a Refresh click.
