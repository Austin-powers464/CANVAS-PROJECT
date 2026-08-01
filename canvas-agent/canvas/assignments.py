"""Get assignments for a course.

Real endpoint: GET /api/v1/courses/:course_id/assignments
"""

from canvas.client import CanvasClient
from canvas.mock_data import get_mock_assignments
from canvas.mode import is_mock_mode


def get_assignments(client: CanvasClient | None, course_id: int) -> list[dict]:
    if is_mock_mode():
        return get_mock_assignments(course_id)

    return client.get(
        f"/api/v1/courses/{course_id}/assignments",
        params={"order_by": "due_at", "per_page": 100},
    )
