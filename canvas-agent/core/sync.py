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


def _build_sync_data(client: CanvasClient | None) -> tuple[list[dict], list[dict], dict[int, str]]:
    checked_at = datetime.now(timezone.utc).isoformat()
    incomplete = []
    assignment_grades = []
    course_names: dict[int, str] = {}

    for course in get_active_courses(client):
        course_id = course["id"]
        course_name = course.get("name") or course.get("course_code") or "Unknown Course"
        course_names[course_id] = course_name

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
                        "submission_types": assignment.get("submission_types") or [],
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

    return incomplete, assignment_grades, course_names


def _sort_key(assignment: dict):
    # Soonest due date first; assignments with no due date sort last.
    due_at = assignment["due_at"]
    return (due_at is None, due_at, -assignment["priority_score"])


def _manual_assignment_to_dict(row) -> dict:
    return {
        "is_manual": True,
        "manual_id": row["id"],
        "course_id": None,
        "course_name": row["course_name"],
        "name": row["name"],
        "due_at": row["due_at"],
        "html_url": None,
        "submission_types": [],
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


def sync_with_canvas(client: CanvasClient | None = None) -> dict:
    """Fetch the current incomplete-assignment list and grades from Canvas
    and persist them to the local cache. Canvas is treated as the source of
    truth, so the cache is fully rebuilt on every call rather than merged."""
    incomplete, assignment_grades, course_names = _build_sync_data(client)
    incomplete.sort(key=_sort_key)

    # get_enrollment_grades() only returns course_id/current_score/current_grade,
    # but the course_grades table requires course_name (NOT NULL), and the UI
    # (Task 7) renders course_name too. Join in the course name resolved during
    # the same course loop above, plus a last_checked timestamp, so the single
    # enriched list is both what gets persisted and what callers get back.
    checked_at = datetime.now(timezone.utc).isoformat()
    course_grades = [
        {
            **grade,
            "course_name": course_names.get(grade["course_id"], "Unknown Course"),
            "last_checked": checked_at,
        }
        for grade in get_enrollment_grades(client)
    ]

    # Clear notification history for assignments that vanished from Canvas
    # entirely (deleted, unenrolled, etc.), but not for ones that simply moved
    # incomplete -> graded -- those are still tracked, just in the other list,
    # and clearing their "graded" notification here would make Task 5's
    # check_and_notify_grades re-fire on every subsequent sync.
    #
    # clear_stale_notifications deletes every row NOT in this list, so the ids
    # must come from the fully merged list (Canvas + manual, keyed by
    # assignment_key) -- otherwise each sync wipes the negative-keyed rows for
    # still-active manual assignments and check_and_notify re-fires their
    # "new"/"due_soon"/"overdue" toasts on every cycle. A manual assignment
    # that gets completed drops out of the merged list and has its history
    # cleared, which is harmless: there is no "un-complete" action.
    merged = merge_manual_assignments(incomplete)
    tracked_ids = [assignment_key(a) for a in merged] + [
        a["canvas_assignment_id"] for a in assignment_grades
    ]

    database.replace_assignments(incomplete)
    database.clear_stale_notifications(tracked_ids)
    database.replace_course_grades(course_grades)
    database.replace_assignment_grades(assignment_grades)

    return {
        "incomplete": merged,
        "course_grades": course_grades,
        "assignment_grades": assignment_grades,
    }
