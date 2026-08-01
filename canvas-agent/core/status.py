"""Turns a Canvas assignment + submission pair into a status, and decides
whether that status counts as "incomplete" (i.e. belongs in the reminder
list). Canvas is the source of truth here -- the AI never touches this.
"""


class AssignmentStatus:
    NOT_STARTED = "not_started"
    IN_PROGRESS = "in_progress"
    SUBMITTED = "submitted"
    GRADED = "graded"
    MISSING = "missing"
    EXEMPT = "exempt"
    UNKNOWN = "unknown"


# Assignment submission_types that mean "there's nothing to submit online"
# (e.g. attendance, ungraded surveys) -- these shouldn't clutter the list.
_NON_ACTIONABLE_SUBMISSION_TYPES = {"not_graded", "wiki_page", "on_paper"}

_SUBMITTED_WORKFLOW_STATES = {"submitted", "pending_review", "complete"}

# What shows up in the incomplete list. Kept as a set (not hardcoded
# inline) so this is easy to make user-configurable later.
VISIBLE_STATUSES = {
    AssignmentStatus.NOT_STARTED,
    AssignmentStatus.IN_PROGRESS,
    AssignmentStatus.MISSING,
}


def determine_status(assignment: dict, submission: dict | None) -> str:
    submission_types = set(assignment.get("submission_types") or [])
    submission = submission or {}
    workflow_state = submission.get("workflow_state")

    if submission_types and submission_types <= _NON_ACTIONABLE_SUBMISSION_TYPES:
        return AssignmentStatus.EXEMPT

    if workflow_state == "graded":
        return AssignmentStatus.GRADED

    if workflow_state in _SUBMITTED_WORKFLOW_STATES:
        return AssignmentStatus.SUBMITTED

    if submission.get("missing"):
        return AssignmentStatus.MISSING

    if workflow_state in ("unsubmitted", None):
        return AssignmentStatus.NOT_STARTED

    return AssignmentStatus.UNKNOWN


def is_incomplete(status: str) -> bool:
    return status in VISIBLE_STATUSES
