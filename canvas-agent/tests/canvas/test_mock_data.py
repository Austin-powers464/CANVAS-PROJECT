from canvas import mock_data


def test_get_mock_enrollment_grades_covers_every_mock_course():
    course_ids = {c["id"] for c in mock_data.get_mock_courses()}
    grade_course_ids = {g["course_id"] for g in mock_data.get_mock_enrollment_grades()}

    assert grade_course_ids == course_ids


def test_mock_enrollment_grades_have_score_and_letter_grade():
    for grade in mock_data.get_mock_enrollment_grades():
        assert isinstance(grade["current_score"], (int, float))
        assert isinstance(grade["current_grade"], str)


def test_graded_mock_submission_has_a_score():
    submission = mock_data.get_mock_submission(1003, 5006)

    assert submission["workflow_state"] == "graded"
    assert submission["score"] == 45


def test_graded_mock_assignment_has_points_possible():
    assignments = mock_data.get_mock_assignments(1003)
    essay = next(a for a in assignments if a["id"] == 5006)

    assert essay["points_possible"] == 50
