"""Shared score formatting, so the Grades tab and the grade notification
render a score the same way.

Canvas returns floats (45.0/50.0, not 45/50) and uses a null score to mark
an excused submission, which still has workflow_state "graded".
"""


def format_score(score, points_possible) -> str:
    if score is None:
        return "Excused / not scored"
    left = f"{score:g}"
    return f"{left}/{points_possible:g}" if points_possible is not None else left
