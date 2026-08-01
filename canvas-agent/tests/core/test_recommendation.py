from core import recommendation


def _assignment(
    name="Assignment",
    due_at=None,
    submission_status="not_started",
    submission_types=None,
    course_id=1001,
    html_url="https://canvas.example.edu/x",
):
    return {
        "canvas_assignment_id": hash(name) % 100000,
        "course_id": course_id,
        "course_name": "Physics 101",
        "name": name,
        "due_at": due_at,
        "html_url": html_url,
        "submission_status": submission_status,
        "priority_score": 0,
        "last_checked": "2026-08-01T00:00:00+00:00",
        "submission_types": submission_types or [],
    }


def test_recommend_returns_none_for_empty_list():
    assert recommendation.recommend([], []) is None


def test_estimate_minutes_uses_lookup_table():
    quiz = _assignment(submission_types=["online_quiz"])
    essay = _assignment(submission_types=["online_text_entry"])
    unknown = _assignment(submission_types=["some_future_type"])
    no_type = _assignment(submission_types=[])

    assert recommendation.estimate_minutes(quiz) == (15, 30)
    assert recommendation.estimate_minutes(essay) == (60, 120)
    assert recommendation.estimate_minutes(unknown) == (30, 60)
    assert recommendation.estimate_minutes(no_type) == (30, 60)


def test_recommend_prefers_overdue_over_due_soon():
    overdue = _assignment(name="Overdue Lab", due_at="2020-01-01T00:00:00Z", submission_status="not_started")
    due_soon = _assignment(name="Due Soon Quiz", due_at="2099-01-01T00:00:00Z", submission_status="not_started")

    result = recommendation.recommend([overdue, due_soon], [])

    assert result["assignment"]["name"] == "Overdue Lab"
    assert "overdue" in result["why"].lower()


def test_recommend_prefers_longer_task_when_equally_urgent():
    quiz = _assignment(name="Short Quiz", due_at=None, submission_types=["online_quiz"])
    essay = _assignment(name="Long Essay", due_at=None, submission_types=["online_text_entry"])

    result = recommendation.recommend([quiz, essay], [])

    assert result["assignment"]["name"] == "Long Essay"
    assert "longer than your other tasks" in result["why"]


def test_recommend_prefers_lower_grade_course_when_equally_urgent():
    weak_course = _assignment(name="Weak Course Homework", due_at=None, course_id=1001)
    strong_course = _assignment(name="Strong Course Homework", due_at=None, course_id=1002)
    course_grades = [
        {"course_id": 1001, "course_name": "Physics 101", "current_score": 60.0, "current_grade": "D-"},
        {"course_id": 1002, "course_name": "AP Calculus", "current_score": 98.0, "current_grade": "A+"},
    ]

    result = recommendation.recommend([weak_course, strong_course], course_grades)

    assert result["assignment"]["name"] == "Weak Course Homework"
    assert "boost" in result["why"]


def test_next_step_hidden_when_estimate_fits_default_session():
    quiz = _assignment(submission_types=["online_quiz"])  # (15, 30), low=15 <= 45

    result = recommendation.recommend([quiz], [])

    assert result["next_step"] is None


def test_next_step_shown_when_estimate_exceeds_default_session():
    essay = _assignment(submission_types=["online_text_entry"])  # (60, 120), low=60 > 45

    result = recommendation.recommend([essay], [])

    assert result["next_step"] is not None
    assert "outline" in result["next_step"]


def test_next_step_uses_time_available_and_is_prefixed():
    essay = _assignment(submission_types=["online_text_entry"])  # low=60

    result = recommendation.recommend([essay], [], time_available_minutes=20)

    assert result["next_step"].startswith("You have 20 minutes")
    assert "outline" in result["next_step"]


def test_next_step_hidden_when_it_fits_the_given_time_available():
    quiz = _assignment(submission_types=["online_quiz"])  # low=15

    result = recommendation.recommend([quiz], [], time_available_minutes=20)

    assert result["next_step"] is None
