def test_replace_and_get_course_grades(db):
    db.replace_course_grades([
        {"course_id": 1001, "course_name": "Physics 101", "current_score": 91.4,
         "current_grade": "A-", "last_checked": "2026-08-01T00:00:00+00:00"},
    ])

    rows = db.get_all_course_grades()

    assert len(rows) == 1
    assert rows[0]["course_id"] == 1001
    assert rows[0]["current_grade"] == "A-"


def test_replace_course_grades_clears_previous_rows(db):
    db.replace_course_grades([
        {"course_id": 1001, "course_name": "Physics 101", "current_score": 91.4,
         "current_grade": "A-", "last_checked": "2026-08-01T00:00:00+00:00"},
    ])
    db.replace_course_grades([
        {"course_id": 1002, "course_name": "AP Calculus", "current_score": 84.2,
         "current_grade": "B", "last_checked": "2026-08-01T00:00:00+00:00"},
    ])

    rows = db.get_all_course_grades()

    assert len(rows) == 1
    assert rows[0]["course_id"] == 1002


def test_replace_and_get_assignment_grades(db):
    db.replace_assignment_grades([
        {"canvas_assignment_id": 5006, "course_id": 1003, "course_name": "English Literature",
         "name": "Essay Draft 2", "score": 45, "points_possible": 50, "grade": "45",
         "graded_at": "2026-07-30T12:00:00Z", "html_url": "https://canvas.example.edu/x",
         "last_checked": "2026-08-01T00:00:00+00:00"},
    ])

    rows = db.get_all_assignment_grades()

    assert len(rows) == 1
    assert rows[0]["canvas_assignment_id"] == 5006
    assert rows[0]["score"] == 45
    assert rows[0]["points_possible"] == 50


def test_replace_course_grades_tolerates_duplicate_course_ids(db):
    """Defense in depth: a duplicate course_id in one batch must not raise
    an IntegrityError and break the whole sync."""
    db.replace_course_grades([
        {"course_id": 1001, "course_name": "Physics 101", "current_score": 91.4,
         "current_grade": "A-", "last_checked": "2026-08-01T00:00:00+00:00"},
        {"course_id": 1001, "course_name": "Physics 101", "current_score": 77.0,
         "current_grade": "C+", "last_checked": "2026-08-01T00:00:00+00:00"},
    ])

    rows = db.get_all_course_grades()

    assert len(rows) == 1
    assert rows[0]["current_grade"] == "C+"  # last write wins


def test_replace_assignment_grades_tolerates_duplicate_assignment_ids(db):
    db.replace_assignment_grades([
        {"canvas_assignment_id": 5006, "course_id": 1003, "course_name": "English Literature",
         "name": "Essay Draft 2", "score": 45, "points_possible": 50, "grade": "45",
         "graded_at": "2026-07-30T12:00:00Z", "html_url": "https://canvas.example.edu/x",
         "last_checked": "2026-08-01T00:00:00+00:00"},
        {"canvas_assignment_id": 5006, "course_id": 1003, "course_name": "English Literature",
         "name": "Essay Draft 2", "score": 48, "points_possible": 50, "grade": "48",
         "graded_at": "2026-07-31T12:00:00Z", "html_url": "https://canvas.example.edu/x",
         "last_checked": "2026-08-01T00:00:00+00:00"},
    ])

    rows = db.get_all_assignment_grades()

    assert len(rows) == 1
    assert rows[0]["score"] == 48  # last write wins
