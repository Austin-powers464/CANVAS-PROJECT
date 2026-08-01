from ui.window import MainWindow


def _make_window():
    window = MainWindow(
        on_refresh_requested=lambda: None,
        on_minimize_to_tray=lambda: None,
        on_open_settings=lambda: None,
        on_test_celebration=lambda: None,
    )
    window.withdraw()
    return window


def test_grades_tab_renders_cached_grade_sections():
    window = _make_window()
    try:
        window.set_grades(
            course_grades=[
                {"course_id": 1001, "course_name": "Physics 101", "current_score": 91.4, "current_grade": "A-"}
            ],
            assignment_grades=[
                {"canvas_assignment_id": 5002, "course_id": 1001, "course_name": "Physics 101",
                 "name": "Lab Report 3", "score": 45, "points_possible": 50, "html_url": "https://x"},
            ],
        )
        window._handle_tab_change("Grades")
        window.update_idletasks()

        assert len(window.list_frame.winfo_children()) == 1  # one GradeSection
    finally:
        window.destroy()


def test_switching_back_to_assignments_tab_restores_assignment_cards():
    from ui.assignment_card import AssignmentCard

    window = _make_window()
    try:
        window.set_assignments([
            {"canvas_assignment_id": 5001, "course_id": 1001, "course_name": "Physics 101",
             "name": "Lab Report 4", "due_at": None, "html_url": "https://x"},
        ])
        window.set_grades(course_grades=[], assignment_grades=[])

        window._handle_tab_change("Grades")
        window.update_idletasks()
        window._handle_tab_change("Assignments")
        window.update_idletasks()

        children = window.list_frame.winfo_children()
        assert len(children) == 1
        assert isinstance(children[0], AssignmentCard)
    finally:
        window.destroy()
