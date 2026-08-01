def test_add_manual_assignment_returns_new_id(db):
    first_id = db.add_manual_assignment("Worksheet 4", "Chemistry", "2026-08-05T23:59:00Z")
    second_id = db.add_manual_assignment("Reading", None, None)

    assert isinstance(first_id, int)
    assert second_id != first_id


def test_get_active_manual_assignments_excludes_completed(db):
    active_id = db.add_manual_assignment("Worksheet 4", "Chemistry", "2026-08-05T23:59:00Z")
    completed_id = db.add_manual_assignment("Old Worksheet", "Chemistry", None)
    db.mark_manual_assignment_complete(completed_id)

    rows = db.get_active_manual_assignments()

    assert [row["id"] for row in rows] == [active_id]
    assert rows[0]["name"] == "Worksheet 4"
    assert rows[0]["course_name"] == "Chemistry"
    assert rows[0]["due_at"] == "2026-08-05T23:59:00Z"


def test_get_active_manual_assignments_orders_by_due_date_nulls_last(db):
    no_due_id = db.add_manual_assignment("No due date", None, None)
    soon_id = db.add_manual_assignment("Due soon", None, "2026-08-02T00:00:00Z")
    later_id = db.add_manual_assignment("Due later", None, "2026-08-10T00:00:00Z")

    rows = db.get_active_manual_assignments()

    assert [row["id"] for row in rows] == [soon_id, later_id, no_due_id]


def test_mark_manual_assignment_complete_is_idempotent(db):
    manual_id = db.add_manual_assignment("Worksheet 4", None, None)

    db.mark_manual_assignment_complete(manual_id)
    db.mark_manual_assignment_complete(manual_id)

    assert db.get_active_manual_assignments() == []
