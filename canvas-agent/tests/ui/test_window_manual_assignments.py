from ui.window import MainWindow


def _make_window(on_add_manual_assignment=lambda: None, on_toggle_manual_complete=lambda manual_id: None):
    window = MainWindow(
        on_refresh_requested=lambda: None,
        on_minimize_to_tray=lambda: None,
        on_open_settings=lambda: None,
        on_test_celebration=lambda: None,
        on_add_manual_assignment=on_add_manual_assignment,
        on_toggle_manual_complete=on_toggle_manual_complete,
    )
    window.withdraw()
    return window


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


def test_add_button_triggers_callback():
    calls = []
    window = _make_window(on_add_manual_assignment=lambda: calls.append(True))
    try:
        window.add_manual_button.invoke()
        assert calls == [True]
    finally:
        window.destroy()


def test_rendered_manual_card_toggle_calls_window_callback():
    calls = []
    window = _make_window(on_toggle_manual_complete=lambda manual_id: calls.append(manual_id))
    try:
        window.set_assignments([
            {
                "is_manual": True,
                "manual_id": 7,
                "course_id": None,
                "course_name": "Chemistry",
                "name": "Worksheet 4",
                "due_at": None,
                "html_url": None,
            }
        ])
        window.update_idletasks()

        card = window.list_frame.winfo_children()[0]
        card._handle_toggle_complete()

        assert calls == [7]
    finally:
        window.destroy()


def test_set_assignments_without_status_update_preserves_an_error():
    """A local-only re-render (adding a manual assignment) must not stamp a
    fresh "Last updated" over the last sync's error banner."""
    window = _make_window()
    try:
        window.show_error("Canvas is unreachable")

        window.set_assignments([_manual_assignment()], update_status=False)
        window.update_idletasks()

        status = window.status_label.cget("text")
        assert "Canvas is unreachable" in status
        assert "Last updated" not in status
        # The list itself still re-rendered.
        assert window._cached_assignments[0]["name"] == "Worksheet 4"
    finally:
        window.destroy()


def test_set_assignments_updates_status_by_default():
    window = _make_window()
    try:
        window.show_error("Canvas is unreachable")

        window.set_assignments([_manual_assignment()])
        window.update_idletasks()

        assert "Last updated" in window.status_label.cget("text")
    finally:
        window.destroy()
