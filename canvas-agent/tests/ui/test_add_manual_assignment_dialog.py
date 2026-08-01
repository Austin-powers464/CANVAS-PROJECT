from datetime import datetime, timezone

import customtkinter as ctk

from ui.add_manual_assignment_dialog import AddManualAssignmentDialog


def _root():
    root = ctk.CTk()
    root.withdraw()
    return root


def test_add_with_name_only_calls_on_add_with_none_course_and_due_date():
    root = _root()
    try:
        calls = []
        dialog = AddManualAssignmentDialog(root, on_add=lambda *args: calls.append(args))
        dialog.name_entry.insert(0, "Worksheet 4")

        dialog._handle_add()

        assert calls == [("Worksheet 4", None, None)]
    finally:
        root.destroy()


def test_add_with_course_and_due_date_converts_local_time_to_utc():
    root = _root()
    try:
        calls = []
        dialog = AddManualAssignmentDialog(root, on_add=lambda *args: calls.append(args))
        dialog.name_entry.insert(0, "Worksheet 4")
        dialog.course_entry.insert(0, "Chemistry")
        dialog.due_entry.insert(0, "2026-08-05 23:59")

        dialog._handle_add()

        expected_due_at = (
            datetime.strptime("2026-08-05 23:59", "%Y-%m-%d %H:%M")
            .astimezone(timezone.utc)
            .strftime("%Y-%m-%dT%H:%M:%SZ")
        )
        assert calls == [("Worksheet 4", "Chemistry", expected_due_at)]
    finally:
        root.destroy()


def test_add_without_name_shows_error_and_does_not_call_on_add():
    root = _root()
    try:
        calls = []
        dialog = AddManualAssignmentDialog(root, on_add=lambda *args: calls.append(args))

        dialog._handle_add()

        assert calls == []
        assert "required" in dialog.error_label.cget("text").lower()
    finally:
        root.destroy()


def test_add_with_malformed_due_date_shows_error_and_does_not_call_on_add():
    root = _root()
    try:
        calls = []
        dialog = AddManualAssignmentDialog(root, on_add=lambda *args: calls.append(args))
        dialog.name_entry.insert(0, "Worksheet 4")
        dialog.due_entry.insert(0, "not a date")

        dialog._handle_add()

        assert calls == []
        assert dialog.error_label.cget("text") != ""
    finally:
        root.destroy()
