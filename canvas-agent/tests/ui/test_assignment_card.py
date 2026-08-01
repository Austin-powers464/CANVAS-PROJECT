import customtkinter as ctk

from ui.assignment_card import AssignmentCard


def _root():
    root = ctk.CTk()
    root.withdraw()
    return root


def _canvas_assignment():
    return {
        "canvas_assignment_id": 5001,
        "course_id": 1001,
        "course_name": "Physics 101",
        "name": "Lab Report 4",
        "due_at": None,
        "html_url": "https://canvas.example.edu/courses/1001/assignments/5001",
    }


def _manual_assignment():
    return {
        "is_manual": True,
        "manual_id": 7,
        "course_id": None,
        "course_name": "Chemistry",
        "name": "Worksheet 4",
        "due_at": None,
        "html_url": None,
    }


def test_canvas_card_still_shows_open_button_not_checkbox():
    root = _root()
    try:
        card = AssignmentCard(root, _canvas_assignment())
        card.update_idletasks()

        assert not hasattr(card, "complete_checkbox")
        assert hasattr(card, "assignment")
    finally:
        root.destroy()


def test_manual_card_shows_checkbox_not_open_button():
    root = _root()
    try:
        card = AssignmentCard(root, _manual_assignment())
        card.update_idletasks()

        assert hasattr(card, "complete_checkbox")
    finally:
        root.destroy()


def test_manual_card_checkbox_toggle_calls_callback_with_manual_id():
    root = _root()
    try:
        calls = []
        card = AssignmentCard(
            root, _manual_assignment(), on_toggle_manual_complete=lambda manual_id: calls.append(manual_id)
        )
        card.update_idletasks()

        card._handle_toggle_complete()

        assert calls == [7]
    finally:
        root.destroy()
