"""Simple, explainable priority scoring (non-AI). Higher score = more urgent."""

from core import dates
from core.status import AssignmentStatus


def calculate_priority(status: str, due_at_str: str | None) -> int:
    due_at = dates.parse_due_at(due_at_str)
    score = 0

    if dates.is_overdue(due_at):
        score += 100
    elif dates.is_due_today(due_at):
        score += 80
    elif dates.is_due_tomorrow(due_at):
        score += 50
    elif dates.is_due_within_days(due_at, 3):
        score += 30

    if status == AssignmentStatus.MISSING:
        score += 20

    return score
