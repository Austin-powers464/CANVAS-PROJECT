import customtkinter as ctk

from ui.grade_section import GradeSection


def _root():
    root = ctk.CTk()
    root.withdraw()
    return root


def test_grade_section_renders_header_and_rows():
    root = _root()
    try:
        section = GradeSection(
            root,
            course_grade={
                "course_id": 1001, "course_name": "Physics 101",
                "current_score": 91.4, "current_grade": "A-",
            },
            assignment_grades=[
                {"name": "Lab Report 3", "score": 45, "points_possible": 50, "html_url": "https://x"},
            ],
        )
        section.update_idletasks()

        assert len(section.winfo_children()) == 2  # header label + 1 assignment row
    finally:
        root.destroy()


def test_grade_section_shows_placeholder_when_no_grades_yet():
    root = _root()
    try:
        section = GradeSection(
            root,
            course_grade={
                "course_id": 1001, "course_name": "Physics 101",
                "current_score": None, "current_grade": None,
            },
            assignment_grades=[],
        )
        section.update_idletasks()

        assert len(section.winfo_children()) == 2  # header label + placeholder label
    finally:
        root.destroy()
