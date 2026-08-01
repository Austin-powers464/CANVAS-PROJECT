"""Get the student's overall grade for each active course.

Real endpoint: GET /api/v1/users/self/enrollments
"""

from canvas.client import CanvasClient
from canvas.mock_data import get_mock_enrollment_grades
from canvas.mode import is_mock_mode


def get_enrollment_grades(client: CanvasClient | None) -> list[dict]:
    if is_mock_mode():
        return get_mock_enrollment_grades()

    enrollments = client.get(
        "/api/v1/users/self/enrollments",
        params={"state[]": "active", "type[]": "StudentEnrollment", "per_page": 100},
    )

    return [
        {
            "course_id": enrollment["course_id"],
            "current_score": enrollment.get("grades", {}).get("current_score"),
            "current_grade": enrollment.get("grades", {}).get("current_grade"),
        }
        for enrollment in enrollments
    ]
