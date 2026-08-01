from canvas import grades


class FakeClient:
    def __init__(self, response):
        self._response = response
        self.requested_path = None
        self.requested_params = None

    def get(self, path, params=None):
        self.requested_path = path
        self.requested_params = params
        return self._response


def test_get_enrollment_grades_mock_mode(monkeypatch):
    monkeypatch.setattr("canvas.grades.is_mock_mode", lambda: True)

    result = grades.get_enrollment_grades(None)

    assert {g["course_id"] for g in result} == {1001, 1002, 1003}


def test_get_enrollment_grades_real_mode_maps_response(monkeypatch):
    monkeypatch.setattr("canvas.grades.is_mock_mode", lambda: False)
    fake_client = FakeClient([
        {"course_id": 1001, "type": "StudentEnrollment",
         "grades": {"current_score": 91.4, "current_grade": "A-"}},
        {"course_id": 1002, "type": "StudentEnrollment",
         "grades": {"current_score": 84.2, "current_grade": "B"}},
    ])

    result = grades.get_enrollment_grades(fake_client)

    assert result == [
        {"course_id": 1001, "current_score": 91.4, "current_grade": "A-"},
        {"course_id": 1002, "current_score": 84.2, "current_grade": "B"},
    ]
    assert fake_client.requested_path == "/api/v1/users/self/enrollments"
    # These params are load-bearing: they exclude non-student and inactive
    # enrollments. Losing them silently would widen the duplicate-course
    # problem this module dedupes against.
    assert fake_client.requested_params == {
        "state[]": "active",
        "type[]": "StudentEnrollment",
        "per_page": 100,
    }


def test_get_enrollment_grades_dedupes_multiple_enrollments_per_course(monkeypatch):
    """Canvas returns one object per *enrollment*, so a student in two
    sections of the same course gets two objects sharing a course_id.
    course_grades.course_id is a PRIMARY KEY, so duplicates must not
    escape this function."""
    monkeypatch.setattr("canvas.grades.is_mock_mode", lambda: False)
    fake_client = FakeClient([
        {"course_id": 1001, "type": "StudentEnrollment",
         "grades": {"current_score": 91.4, "current_grade": "A-"}},
        {"course_id": 1001, "type": "StudentEnrollment",
         "grades": {"current_score": 77.0, "current_grade": "C+"}},
        {"course_id": 1002, "type": "StudentEnrollment",
         "grades": {"current_score": 84.2, "current_grade": "B"}},
    ])

    result = grades.get_enrollment_grades(fake_client)

    assert result == [
        {"course_id": 1001, "current_score": 91.4, "current_grade": "A-"},
        {"course_id": 1002, "current_score": 84.2, "current_grade": "B"},
    ]
