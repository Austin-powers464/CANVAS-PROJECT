from core import notifications


def _graded_assignment(assignment_id=5002, score=45, points_possible=50):
    return {
        "canvas_assignment_id": assignment_id,
        "course_id": 1001,
        "course_name": "Physics 101",
        "name": "Lab Report 3",
        "score": score,
        "points_possible": points_possible,
        "grade": str(score),
        "graded_at": "2026-07-30T12:00:00Z",
        "html_url": "https://canvas.example.edu/courses/1001/assignments/5002",
        "last_checked": "2026-08-01T00:00:00+00:00",
    }


def test_check_and_notify_grades_sends_once(db, monkeypatch):
    sent = []
    monkeypatch.setattr(notifications, "_send", lambda title, message: sent.append((title, message)))

    notifications.check_and_notify_grades([_graded_assignment()])
    notifications.check_and_notify_grades([_graded_assignment()])

    assert len(sent) == 1
    assert sent[0][0] == "New grade posted"
    assert "Lab Report 3" in sent[0][1]
    assert "45/50" in sent[0][1]


def test_check_and_notify_grades_is_per_assignment(db, monkeypatch):
    sent = []
    monkeypatch.setattr(notifications, "_send", lambda title, message: sent.append((title, message)))

    notifications.check_and_notify_grades(
        [_graded_assignment(assignment_id=5002), _graded_assignment(assignment_id=5003)]
    )

    assert len(sent) == 2
