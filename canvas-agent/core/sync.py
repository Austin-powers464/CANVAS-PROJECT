"""Orchestrates a full Canvas sync: courses -> assignments -> submissions ->
status -> priority -> incomplete list. This is the one function the UI and
background loop call.
"""

from datetime import datetime, timezone

from canvas.client import CanvasClient
from canvas.courses import get_active_courses
from canvas.assignments import get_assignments
from canvas.submissions import get_submission
from core.priority import calculate_priority
from core.status import determine_status, is_incomplete
from storage import database


def build_incomplete_list(client: CanvasClient | None) -> list[dict]:
    checked_at = datetime.now(timezone.utc).isoformat()
    incomplete = []

    for course in get_active_courses(client):
        course_id = course["id"]
        course_name = course.get("name") or course.get("course_code") or "Unknown Course"

        for assignment in get_assignments(client, course_id):
            submission = get_submission(client, course_id, assignment["id"])
            status = determine_status(assignment, submission)

            if not is_incomplete(status):
                continue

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

    return incomplete


def _sort_key(assignment: dict):
    # Soonest due date first; assignments with no due date sort last.
    due_at = assignment["due_at"]
    return (due_at is None, due_at, -assignment["priority_score"])


def sync_with_canvas(client: CanvasClient | None = None) -> list[dict]:
    """Fetch the current incomplete-assignment list from Canvas and persist
    it to the local cache. Canvas is treated as the source of truth, so the
    cache is fully rebuilt on every call rather than merged/diffed."""
    incomplete = build_incomplete_list(client)
    incomplete.sort(key=_sort_key)
    database.replace_assignments(incomplete)
    database.clear_stale_notifications([a["canvas_assignment_id"] for a in incomplete])
    return incomplete
