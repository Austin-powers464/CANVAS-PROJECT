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

    # Canvas returns one object per *enrollment*, not per course -- a student
    # in two sections of the same course gets two objects sharing a course_id.
    # course_grades.course_id is a PRIMARY KEY downstream, so collapse to one
    # entry per course (first seen wins).
    by_course_id: dict[int, dict] = {}
    for enrollment in enrollments:
        course_id = enrollment["course_id"]
        if course_id in by_course_id:
            continue
        by_course_id[course_id] = {
            "course_id": course_id,
            "current_score": enrollment.get("grades", {}).get("current_score"),
            "current_grade": enrollment.get("grades", {}).get("current_grade"),
        }

    return list(by_course_id.values())
