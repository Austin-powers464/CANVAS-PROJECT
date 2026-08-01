"""Get the student's active courses.

Real endpoint: GET /api/v1/courses?enrollment_state=active
"""

from canvas.client import CanvasClient
from canvas.mock_data import get_mock_courses
from canvas.mode import is_mock_mode


def get_active_courses(client: CanvasClient | None) -> list[dict]:
    if is_mock_mode():
        return get_mock_courses()

    return client.get("/api/v1/courses", params={"enrollment_state": "active", "per_page": 100})
