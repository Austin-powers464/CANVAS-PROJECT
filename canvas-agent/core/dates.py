"""Helpers for parsing Canvas due_at strings and classifying them."""

from datetime import datetime, timezone


def parse_due_at(due_at: str | None) -> datetime | None:
    if not due_at:
        return None
    # Canvas returns ISO 8601 UTC timestamps like "2026-08-05T23:59:00Z"
    return datetime.strptime(due_at, "%Y-%m-%dT%H:%M:%SZ").replace(tzinfo=timezone.utc)


def _now() -> datetime:
    return datetime.now(timezone.utc)


def hours_until_due(due_at: datetime) -> float:
    return (due_at - _now()).total_seconds() / 3600


def is_overdue(due_at: datetime | None) -> bool:
    return due_at is not None and due_at < _now()


def is_due_today(due_at: datetime | None) -> bool:
    return due_at is not None and due_at.astimezone().date() == _now().astimezone().date()


def is_due_tomorrow(due_at: datetime | None) -> bool:
    if due_at is None:
        return False
    delta_days = (due_at.astimezone().date() - _now().astimezone().date()).days
    return delta_days == 1


def is_due_within_days(due_at: datetime | None, days: int) -> bool:
    if due_at is None:
        return False
    delta_days = (due_at.astimezone().date() - _now().astimezone().date()).days
    return 0 <= delta_days <= days


def _time_label(local: datetime) -> str:
    # datetime.strftime's "no leading zero" flag differs by OS
    # (%-I on Linux/Mac, %#I on Windows), so build it manually instead.
    hour_12 = local.hour % 12 or 12
    return f"{hour_12}:{local.strftime('%M %p')}"


def _month_day_label(local: datetime) -> str:
    return f"{local.strftime('%b')} {local.day}"


def format_due_label(due_at_str: str | None) -> str:
    """Human-friendly label used in the UI, e.g. 'Due: Today', 'Due: Aug 5'."""
    due_at = parse_due_at(due_at_str)
    if due_at is None:
        return "No due date"

    local = due_at.astimezone()
    if is_overdue(due_at):
        return f"Overdue (was {_month_day_label(local)}, {_time_label(local)})"
    if is_due_today(due_at):
        return f"Due: Today, {_time_label(local)}"
    if is_due_tomorrow(due_at):
        return f"Due: Tomorrow, {_time_label(local)}"
    return f"Due: {_month_day_label(local)}"
