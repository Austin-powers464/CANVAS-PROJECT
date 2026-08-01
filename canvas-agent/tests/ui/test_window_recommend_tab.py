from ui.window import MainWindow


def _make_window():
    window = MainWindow(
        on_refresh_requested=lambda: None,
        on_minimize_to_tray=lambda: None,
        on_open_settings=lambda: None,
        on_test_celebration=lambda: None,
        on_add_manual_assignment=lambda: None,
        on_toggle_manual_complete=lambda manual_id: None,
    )
    window.withdraw()
    return window


def _canvas_assignment(name="Reading Quiz 3", due_at=None, submission_types=None):
    return {
        "canvas_assignment_id": 5001,
        "course_id": 1001,
        "course_name": "Physics 101",
        "name": name,
        "due_at": due_at,
        "html_url": "https://canvas.example.edu/x",
        "submission_status": "not_started",
        "priority_score": 0,
        "last_checked": "2026-08-01T00:00:00+00:00",
        "submission_types": submission_types or ["online_quiz"],
    }


def test_recommend_tab_renders_a_card_when_assignments_exist():
    window = _make_window()
    try:
        window.set_assignments([_canvas_assignment()])
        window.set_grades(course_grades=[], assignment_grades=[])

        window._handle_tab_change("Recommend")
        window.update_idletasks()

        from ui.recommendation_card import RecommendationCard
        cards = [c for c in window.list_frame.winfo_children() if isinstance(c, RecommendationCard)]
        assert len(cards) == 1
    finally:
        window.destroy()


def test_recommend_tab_shows_empty_state_when_no_assignments():
    window = _make_window()
    try:
        window.set_assignments([])
        window.set_grades(course_grades=[], assignment_grades=[])

        window._handle_tab_change("Recommend")
        window.update_idletasks()

        from ui.recommendation_card import RecommendationCard
        cards = [c for c in window.list_frame.winfo_children() if isinstance(c, RecommendationCard)]
        assert cards == []
    finally:
        window.destroy()


def test_applying_time_available_changes_the_next_step_text():
    window = _make_window()
    try:
        window.set_assignments([_canvas_assignment(submission_types=["online_text_entry"])])
        window.set_grades(course_grades=[], assignment_grades=[])

        window._handle_tab_change("Recommend")
        window.update_idletasks()

        window._handle_apply_time_available("20")
        window.update_idletasks()

        assert window._time_available_minutes == 20

        from ui.recommendation_card import RecommendationCard
        card = next(c for c in window.list_frame.winfo_children() if isinstance(c, RecommendationCard))
        texts = []
        for w in card.winfo_children():
            try:
                texts.append(w.cget("text"))
            except ValueError:
                pass
        assert any("You have 20 minutes" in t for t in texts)
    finally:
        window.destroy()
