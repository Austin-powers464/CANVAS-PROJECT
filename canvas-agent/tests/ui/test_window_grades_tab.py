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


def test_grades_tab_renders_courses_missing_from_course_grades():
    """/courses and /users/self/enrollments aren't guaranteed to return the
    same course set. A graded assignment whose course has no course_grades
    entry must still be rendered, not silently dropped."""
    window = _make_window()
    try:
        window.set_grades(
            course_grades=[
                {"course_id": 1001, "course_name": "Physics 101", "current_score": 91.4, "current_grade": "A-"}
            ],
            assignment_grades=[
                {"canvas_assignment_id": 5002, "course_id": 1001, "course_name": "Physics 101",
                 "name": "Lab Report 3", "score": 45, "points_possible": 50, "html_url": "https://x"},
                {"canvas_assignment_id": 5006, "course_id": 1003, "course_name": "English Literature",
                 "name": "Essay Draft 2", "score": 48, "points_possible": 50, "html_url": "https://y"},
            ],
        )
        window._handle_tab_change("Grades")
        window.update_idletasks()

        sections = window.list_frame.winfo_children()
        assert len(sections) == 2
        headers = [s.winfo_children()[0].cget("text") for s in sections]
        assert any("English Literature" in h for h in headers)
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
