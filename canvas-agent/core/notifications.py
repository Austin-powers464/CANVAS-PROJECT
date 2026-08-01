"""Desktop notifications for assignments: "new", "due_soon" and "overdue"
for incomplete work, plus "graded" when a score gets posted.

Each (assignment, notification_type) pair is only sent once -- history is
kept in the notification_log table so refreshing every 10 minutes doesn't
spam the user. History is cleared only once an assignment disappears from
Canvas entirely, i.e. from both the incomplete list and the graded list
(see storage.database.clear_stale_notifications, called from core.sync
with the union of the two). An assignment that merely moves from
incomplete to graded keeps its history, so its "graded" notification
doesn't re-fire on every subsequent sync. If it does vanish and later
comes back, it will notify again.
"""

from datetime import datetime, timezone

from plyer import notification as plyer_notification

from core import dates
from core.grade_format import format_score
from core.sync import assignment_key
from storage import database


def _send(title: str, message: str) -> None:
    try:
        plyer_notification.notify(title=title, message=message, app_name="Canvas Agent", timeout=10)
    except Exception:
        # Notifications are a nice-to-have; never let a notification
        # failure crash the sync loop.
        pass


def check_and_notify(assignments: list[dict], notify_within_hours: int = 24) -> None:
    now_iso = datetime.now(timezone.utc).isoformat()

    for assignment in assignments:
        assignment_id = assignment_key(assignment)
        course_name = assignment.get("course_name")
        title_line = f'{course_name}: {assignment["name"]}' if course_name else assignment["name"]
        due_at = dates.parse_due_at(assignment["due_at"])

        if not database.was_notification_sent(assignment_id, "new"):
            _send("New incomplete assignment", title_line)
            database.mark_notification_sent(assignment_id, "new", now_iso)

        if due_at is None:
            continue

        if dates.is_overdue(due_at):
            if not database.was_notification_sent(assignment_id, "overdue"):
                _send("Assignment overdue", f"{title_line} is overdue.")
                database.mark_notification_sent(assignment_id, "overdue", now_iso)
        elif 0 <= dates.hours_until_due(due_at) <= notify_within_hours:
            if not database.was_notification_sent(assignment_id, "due_soon"):
                _send("Assignment due soon", f"{title_line} — {dates.format_due_label(assignment['due_at'])}")
                database.mark_notification_sent(assignment_id, "due_soon", now_iso)


def check_and_notify_grades(assignment_grades: list[dict]) -> None:
    now_iso = datetime.now(timezone.utc).isoformat()

    for grade in assignment_grades:
        assignment_id = grade["canvas_assignment_id"]
        if database.was_notification_sent(assignment_id, "graded"):
            continue

        # An excused submission comes back graded with a null score. That's
        # not a grade worth a toast -- but still log it, so it isn't
        # re-evaluated on every subsequent sync.
        if grade["score"] is not None:
            title_line = (
                f'{grade["course_name"]}: {grade["name"]} — '
                f'{format_score(grade["score"], grade["points_possible"])}'
            )
            _send("New grade posted", title_line)

        database.mark_notification_sent(assignment_id, "graded", now_iso)
