from core import notifications, sync


def _course(course_id, name):
    return {"id": course_id, "name": name}


def _assignment(assignment_id, course_id, name, due_at=None, points_possible=None):
    return {
        "id": assignment_id,
        "course_id": course_id,
        "name": name,
        "due_at": due_at,
        "points_possible": points_possible,
        "html_url": f"https://canvas.example.edu/courses/{course_id}/assignments/{assignment_id}",
        "submission_types": ["online_upload"],
    }


def test_sync_splits_incomplete_and_graded_assignments(db, monkeypatch):
    monkeypatch.setattr(sync, "get_active_courses", lambda client: [_course(1001, "Physics 101")])
    monkeypatch.setattr(
        sync,
        "get_assignments",
        lambda client, course_id: [
            _assignment(5001, 1001, "Lab Report 4", due_at="2026-08-05T23:59:00Z"),
            _assignment(5002, 1001, "Lab Report 3", points_possible=50),
        ],
    )

    def fake_get_submission(client, course_id, assignment_id):
        if assignment_id == 5001:
            return {"workflow_state": "unsubmitted"}
        return {"workflow_state": "graded", "score": 45, "grade": "45", "graded_at": "2026-07-30T12:00:00Z"}

    monkeypatch.setattr(sync, "get_submission", fake_get_submission)
    monkeypatch.setattr(
        sync,
        "get_enrollment_grades",
        lambda client: [{"course_id": 1001, "current_score": 91.4, "current_grade": "A-"}],
    )

    result = sync.sync_with_canvas(client=None)

    incomplete_ids = {a["canvas_assignment_id"] for a in result["incomplete"]}
    graded_ids = {a["canvas_assignment_id"] for a in result["assignment_grades"]}

    assert incomplete_ids == {5001}
    assert graded_ids == {5002}

    graded_entry = result["assignment_grades"][0]
    assert graded_entry["score"] == 45
    assert graded_entry["points_possible"] == 50

    assert len(result["course_grades"]) == 1
    course_grade = result["course_grades"][0]
    assert course_grade["course_id"] == 1001
    assert course_grade["course_name"] == "Physics 101"
    assert course_grade["current_score"] == 91.4
    assert course_grade["current_grade"] == "A-"
    assert "last_checked" in course_grade


def test_sync_persists_grades_to_database(db, monkeypatch):
    monkeypatch.setattr(sync, "get_active_courses", lambda client: [_course(1001, "Physics 101")])
    monkeypatch.setattr(
        sync,
        "get_assignments",
        lambda client, course_id: [_assignment(5002, 1001, "Lab Report 3", points_possible=50)],
    )
    monkeypatch.setattr(
        sync,
        "get_submission",
        lambda client, course_id, assignment_id: {
            "workflow_state": "graded", "score": 45, "grade": "45", "graded_at": None
        },
    )
    monkeypatch.setattr(
        sync,
        "get_enrollment_grades",
        lambda client: [{"course_id": 1001, "current_score": 91.4, "current_grade": "A-"}],
    )

    sync.sync_with_canvas(client=None)

    assert len(db.get_all_course_grades()) == 1
    assert len(db.get_all_assignment_grades()) == 1


def test_sync_does_not_clear_notification_log_for_graded_assignments(db, monkeypatch):
    # A graded assignment is never in `incomplete` (it lives in
    # `assignment_grades` instead), so clear_stale_notifications must not
    # treat "not in incomplete" as "vanished from Canvas" -- otherwise every
    # sync wipes the "graded" notification history for every graded
    # assignment and Task 5's check_and_notify_grades re-fires forever.
    monkeypatch.setattr(sync, "get_active_courses", lambda client: [_course(1001, "Physics 101")])
    monkeypatch.setattr(
        sync,
        "get_assignments",
        lambda client, course_id: [_assignment(5002, 1001, "Lab Report 3", points_possible=50)],
    )
    monkeypatch.setattr(
        sync,
        "get_submission",
        lambda client, course_id, assignment_id: {
            "workflow_state": "graded", "score": 45, "grade": "45", "graded_at": "2026-07-30T12:00:00Z"
        },
    )
    monkeypatch.setattr(
        sync,
        "get_enrollment_grades",
        lambda client: [{"course_id": 1001, "current_score": 91.4, "current_grade": "A-"}],
    )

    sync.sync_with_canvas(client=None)
    db.mark_notification_sent(5002, "graded", "2026-07-30T12:05:00Z")
    assert db.was_notification_sent(5002, "graded")

    sync.sync_with_canvas(client=None)

    assert db.was_notification_sent(5002, "graded")


def test_assignment_key_distinguishes_canvas_and_manual():
    canvas_dict = {"canvas_assignment_id": 42}
    manual_dict = {"is_manual": True, "manual_id": 42}

    assert sync.assignment_key(canvas_dict) == 42
    assert sync.assignment_key(manual_dict) == -42
    assert sync.assignment_key(canvas_dict) != sync.assignment_key(manual_dict)


def test_merge_manual_assignments_combines_and_sorts(db):
    db.add_manual_assignment("Worksheet 4", "Chemistry", "2026-08-02T00:00:00Z")

    canvas_incomplete = [
        {
            "canvas_assignment_id": 5001,
            "course_id": 1001,
            "course_name": "Physics 101",
            "name": "Lab Report 4",
            "due_at": "2026-08-10T00:00:00Z",
            "html_url": "https://canvas.example.edu/x",
            "submission_status": "not_started",
            "priority_score": 0,
            "last_checked": "2026-08-01T00:00:00+00:00",
        }
    ]

    merged = sync.merge_manual_assignments(canvas_incomplete)

    assert [a["name"] for a in merged] == ["Worksheet 4", "Lab Report 4"]
    manual_entry = merged[0]
    assert manual_entry["is_manual"] is True
    assert isinstance(manual_entry["manual_id"], int)
    assert manual_entry["course_name"] == "Chemistry"
    assert manual_entry["html_url"] is None


def test_sync_with_canvas_merges_manual_assignments_without_persisting_them(db, monkeypatch):
    monkeypatch.setattr(sync, "get_active_courses", lambda client: [])
    monkeypatch.setattr(sync, "get_assignments", lambda client, course_id: [])
    monkeypatch.setattr(sync, "get_submission", lambda client, course_id, assignment_id: {})
    monkeypatch.setattr(sync, "get_enrollment_grades", lambda client: [])

    db.add_manual_assignment("Worksheet 4", "Chemistry", None)

    result = sync.sync_with_canvas(client=None)

    assert len(result["incomplete"]) == 1
    assert result["incomplete"][0]["is_manual"] is True
    # The manual entry must never reach the Canvas-owned assignments table.
    assert db.get_all_assignments() == []


def test_sync_does_not_clear_notification_log_for_active_manual_assignments(db, monkeypatch):
    # clear_stale_notifications DELETEs every notification_log row whose id
    # isn't in the tracked list -- including the negative-keyed rows written
    # for manual assignments. If tracked_ids is built from the pure Canvas
    # list only, every sync wipes manual assignments' notification history
    # and the next check_and_notify re-fires "new"/"overdue" forever.
    monkeypatch.setattr(sync, "get_active_courses", lambda client: [])
    monkeypatch.setattr(sync, "get_assignments", lambda client, course_id: [])
    monkeypatch.setattr(sync, "get_submission", lambda client, course_id, assignment_id: {})
    monkeypatch.setattr(sync, "get_enrollment_grades", lambda client: [])

    sent = []
    monkeypatch.setattr(notifications, "_send", lambda title, message: sent.append((title, message)))

    db.add_manual_assignment("Paper draft", "History", "2020-01-01T00:00:00Z")

    for _ in range(2):
        result = sync.sync_with_canvas(client=None)
        notifications.check_and_notify(result["incomplete"], notify_within_hours=24)

    titles = [title for title, _ in sent]
    assert titles.count("New incomplete assignment") == 1
    assert titles.count("Assignment overdue") == 1
    assert titles.count("Assignment due soon") == 0
    assert len(sent) == 2


def test_incomplete_assignment_carries_submission_types(db, monkeypatch):
    monkeypatch.setattr(sync, "get_active_courses", lambda client: [_course(1001, "Physics 101")])
    monkeypatch.setattr(
        sync,
        "get_assignments",
        lambda client, course_id: [
            {
                "id": 5001,
                "course_id": 1001,
                "name": "Reading Quiz 3",
                "due_at": None,
                "html_url": "https://canvas.example.edu/x",
                "submission_types": ["online_quiz"],
            }
        ],
    )
    monkeypatch.setattr(sync, "get_submission", lambda client, course_id, assignment_id: {"workflow_state": "unsubmitted"})
    monkeypatch.setattr(sync, "get_enrollment_grades", lambda client: [])

    result = sync.sync_with_canvas(client=None)

    assert result["incomplete"][0]["submission_types"] == ["online_quiz"]


def test_manual_assignment_has_empty_submission_types(db):
    db.add_manual_assignment("Worksheet 4", "Chemistry", None)

    merged = sync.merge_manual_assignments([])

    assert merged[0]["submission_types"] == []
