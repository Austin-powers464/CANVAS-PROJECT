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
