# "What Should I Do?" Recommendation — Design

## Background

The app already tracks incomplete Canvas assignments, manually-added (paper)
assignments, and per-course grades (Grades tab). A student facing a long
list of due work has no single answer to "what should I actually work on
right now?" — they have to eyeball due dates, remember which courses they're
struggling in, and guess how long each thing will take. This feature adds a
single, deterministic recommendation: one task, why it was picked, how long
it'll roughly take, and (if it's too big for one sitting) a concrete first
step.

Everything here is rule-based, matching the existing `core/priority.py`
philosophy ("Simple, explainable priority scoring (non-AI)") — there is no
LLM call, no API key, no network dependency, no new cost. The `ai/` folder in
this codebase is currently empty and unrelated to this feature.

## Goals

- A new "Recommend" tab (third segment alongside Assignments/Grades) shows
  exactly one recommended task at a time, computed from the same merged
  incomplete list (Canvas + manual assignments) the Assignments tab already
  builds.
- The recommendation considers: due date/overdue-ness, a deterministic
  workload estimate, the assignment's course's current grade (as a proxy for
  "course importance"), and — if the student fills in how much time they
  have right now — whether the top pick fits or needs a smaller first step.
- Shows: the task name, due date, estimated time range, a one-to-two
  sentence "why," and (when applicable) a concrete "next step."
- A "View Assignment" button opens the Canvas assignment's URL (hidden for
  manual assignments, which have none).
- A clean empty state when there's nothing outstanding at all.

## Non-goals

- No real LLM/API call for generating explanations or steps — everything is
  template-based and deterministic, per the approved design choice.
- No persistence of the "time available" input across app restarts — it's a
  transient, recompute-on-the-fly value for the current session only.
- No per-course manual "importance" setting — course importance is derived
  entirely from the course's current grade (Grades tab data), not a new
  student-configured weight.
- No change to how the Assignments or Grades tabs work.

## Scoring

New pure module `core/recommendation.py`. For every assignment in the
merged incomplete list (the same shape `sync_with_canvas` already returns —
Canvas dicts and manual dicts alike), compute one additive score:

```python
score = urgency_score + workload_weight + course_importance_weight
```

- **`urgency_score`** — reuse `core.priority.calculate_priority(status, due_at)`
  unchanged (overdue=100, due today=80, due tomorrow=50, due within 3
  days=30, +20 if `submission_status == "missing"`). For manual assignments,
  `submission_status` is already `"manual"` (never `"missing"`), so they
  never get the +20 bonus — consistent with how `core/sync.py` already
  treats them.
- **`workload_weight`** — `estimate_minutes(assignment)`'s midpoint (see
  Estimated Time below) divided by 10, rounded down. A 90-minute essay
  contributes more weight than a 20-minute quiz.
- **`course_importance_weight`** — `100 - current_score` where
  `current_score` is looked up from `course_grades` by `course_id`
  (matching how `ui/window.py`'s `_render_grades` already joins these two
  lists). If the course has no entry in `course_grades` (ungraded course,
  or a manual assignment with `course_id: None`), use a flat default of
  `20` (roughly the weight of an 80% grade) rather than `0`, so
  ungraded/manual work isn't systematically under-ranked just because grade
  data doesn't exist for it yet.

The assignment with the highest `score` is the recommendation. Ties break by
earliest `due_at` (nulls last), reusing `core.sync._sort_key`'s tie-break
convention. If the merged list is empty, there is no recommendation (empty
state).

## Required small addition to `core/sync.py`

`_build_sync_data`'s incomplete-assignment dict (in `core/sync.py`) does not
currently carry the raw Canvas `submission_types` list — it's read from the
raw assignment object while computing `EXEMPT` status in `core/status.py`,
but never copied into the dict that gets persisted/returned/rendered. This
feature needs it (see Estimated Time below), so `_build_sync_data` must add
one key to that dict:

```python
"submission_types": assignment.get("submission_types") or [],
```

This is purely additive — existing consumers (`AssignmentCard`,
notifications, the `assignments` table's `INSERT`) already tolerate extra
dict keys they don't use, and `storage.database.replace_assignments`'s
named-parameter `INSERT` only reads the keys it lists, so no schema change
is needed. Manual assignment dicts (built by `core.sync._manual_assignment_to_dict`)
get `"submission_types": []` for the same reason — they have no Canvas
submission type at all, and an empty list falls through to the default
estimate/next-step below cleanly.

## Estimated Time

A small deterministic lookup table keyed on the first entry of the
assignment's `submission_types` list (Canvas assignments can have more than
one type; in practice the first is representative). Manual assignments have
an empty `submission_types` list and always fall through to the default
range.

```python
ESTIMATE_MINUTES = {
    "online_quiz": (15, 30),
    "discussion_topic": (15, 20),
    "online_text_entry": (60, 120),
    "online_upload": (30, 60),
    "media_recording": (30, 60),
}
DEFAULT_ESTIMATE_MINUTES = (30, 60)
```

`estimate_minutes(assignment) -> tuple[int, int]` returns the `(low, high)`
range for display (e.g. "60–90 minutes") and its midpoint for the workload
weight above.

## "Why" text

A short, deterministic sentence (or two) built from which factors actually
drove the score, in this priority order (first that applies wins the lead
clause; a second clause can be appended):

1. Lead clause: `"This is overdue."` if overdue, else
   `"This is your highest-priority upcoming assignment."`
2. Optional appended clause, in order of relevance, at most one:
   - if this assignment's estimated-time midpoint is the largest among all
     scored assignments: `" It will also take longer than your other tasks."`
   - elif its course's `current_score` (if known) is below 80:
     `" Your grade in this course could use the boost."`

Matches the example's tone exactly: *"This is your highest-priority
upcoming assignment and will take longer than your other tasks."*

## "Next step" text

Only shown when the task doesn't comfortably fit in one sitting:
- If the student entered a time-available value: shown when the
  estimate's low end exceeds that value.
- If no time-available value was entered: shown when the estimate's low end
  exceeds a default single-session threshold of 45 minutes.

Deterministic template keyed on `submission_types` (same lookup style as
Estimated Time):

```python
NEXT_STEP_TEMPLATES = {
    "online_quiz": "Review your notes for the first 15-20 minutes, then start the quiz.",
    "discussion_topic": "Spend 10 minutes reading the prompt and prior posts, then draft your reply.",
    "online_text_entry": "Spend the next 30 minutes on an outline or the first section.",
    "online_upload": "Spend the next 30 minutes gathering your materials and starting the first part.",
}
DEFAULT_NEXT_STEP = "Spend the next 20-30 minutes just getting started."
```

If a time-available value was entered and is smaller than the template's
implied chunk, prefix the template with the actual number the student gave,
e.g. `"You have 20 minutes — spend it on: <template text>"` rather than
inventing a different breakdown per minute value (keeps this deterministic
and simple, not a second axis of templates).

## Module interface

```python
def recommend(
    assignments: list[dict],       # merged Canvas + manual incomplete list
    course_grades: list[dict],     # from sync_with_canvas's "course_grades"
    time_available_minutes: int | None = None,
) -> dict | None:
    """Returns None if `assignments` is empty, else:
    {
        "assignment": {...},          # the chosen assignment dict, unchanged
        "estimate_low": int,
        "estimate_high": int,
        "why": str,
        "next_step": str | None,      # None when not needed
    }
    """
```

Pure function, no I/O, no UI, no database access — everything it needs is
passed in, matching `core/priority.py` and `core/grade_format.py`'s
existing style.

## UI

- `ui/window.py`'s tab toggle gains a third segment: `["Assignments",
  "Grades", "Recommend"]`. Rendering follows the same
  cache-then-conditionally-render pattern already used for the other two
  tabs (`set_recommendation_inputs`-style cache, `_render_recommend`
  dispatched from `_render_active_tab`).
- New widget `ui/recommendation_card.py`: a single `ctk.CTkFrame` showing
  "Work on: {name}", "Due: {label}" (reusing `core.dates.format_due_label`),
  "Estimated time: {low}–{high} min", "Why: {why}", "Next step: {next_step}"
  (only if not `None`), and a "View Assignment" button (only shown if
  `html_url` is truthy).
- At the top of the Recommend tab: an "I have ___ minutes" `CTkEntry` plus
  an "Apply" `CTkButton`. Applying re-renders the tab's recommendation using
  the entered value (parsed as a whole number; invalid/empty input is
  treated as "not provided", not an error — this is a soft input, not a
  form). The value lives only in `MainWindow`'s in-memory state for the
  current session; it is not persisted to settings or the database.
- Empty state (no assignments at all): a centered label, "Nothing
  outstanding right now — you're all caught up! 🎉" (matching the existing
  empty-state tone used elsewhere in the app).
- The recommendation recomputes whenever the Assignments tab's underlying
  data changes (i.e. whenever `set_assignments`/`set_grades` are called) if
  the Recommend tab is active, and lazily when the user switches to it
  otherwise — same cache-then-conditionally-render discipline the Grades
  tab already established, so no extra Canvas sync is triggered by this
  feature.

## Testing

- `core/recommendation.py`: unit tests for scoring (overdue beats due-soon,
  a bigger/longer assignment outranks a smaller equally-urgent one, a
  low-grade course's assignment outranks an equal-urgency high-grade one),
  the "why" text's factor selection, the "next step" threshold logic (with
  and without a time-available value), and the empty-list `None` case.
- `ui/recommendation_card.py`: renders all fields; hides "Next step" when
  `None`; hides the "View Assignment" button when `html_url` is falsy
  (manual assignments).
- `ui/window.py`: the third tab renders the recommendation card when
  assignments exist and the empty state when they don't; applying a
  time-available value re-renders with a different "next step" where
  applicable.
- Manual verification in mock mode: switch to the Recommend tab, confirm a
  sensible pick with matching why/estimate text, enter a small time value
  and confirm the "next step" text changes accordingly.
