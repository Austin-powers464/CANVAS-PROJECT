"""Get the current user's submission for a specific assignment.

Real endpoint: GET /api/v1/courses/:course_id/assignments/:assignment_id/submissions/self
"""

from canvas.client import CanvasClient
from canvas.mock_data import get_mock_submission
from canvas.mode import is_mock_mode


def get_submission(client: CanvasClient | None, course_id: int, assignment_id: int) -> dict:
    if is_mock_mode():
        return get_mock_submission(course_id, assignment_id)

    return client.get(f"/api/v1/courses/{course_id}/assignments/{assignment_id}/submissions/self")
