import customtkinter as ctk

from ui import grade_section as grade_section_module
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


def test_grade_section_header_says_no_grade_posted_when_course_total_hidden():
    """Teachers can hide the course total, in which case Canvas returns a
    null score AND a null letter. That must not render as "Physics 101 - -"
    in the amber colour that implies a 70-89 grade."""
    root = _root()
    try:
        section = GradeSection(
            root,
            course_grade={
                "course_id": 1001, "course_name": "Physics 101",
                "current_score": None, "current_grade": None,
            },
            assignment_grades=[
                {"name": "Lab Report 3", "score": 45, "points_possible": 50, "html_url": "https://x"},
            ],
        )
        section.update_idletasks()

        header = section.winfo_children()[0]
        assert header.cget("text") == "Physics 101 — no grade posted"
        assert header.cget("text_color") == grade_section_module._NO_GRADE_COLOR
        assert header.cget("text_color") != grade_section_module._MID_COLOR
    finally:
        root.destroy()


def test_grade_section_header_keeps_letter_when_only_score_is_hidden():
    """A null score with a letter still present is a different state from
    "no grade posted at all" -- keep showing the letter."""
    root = _root()
    try:
        section = GradeSection(
            root,
            course_grade={
                "course_id": 1001, "course_name": "Physics 101",
                "current_score": None, "current_grade": "A-",
            },
            assignment_grades=[],
        )
        section.update_idletasks()

        assert section.winfo_children()[0].cget("text") == "Physics 101 — A-"
    finally:
        root.destroy()


def test_grade_section_renders_excused_assignment_without_none():
    root = _root()
    try:
        section = GradeSection(
            root,
            course_grade={
                "course_id": 1001, "course_name": "Physics 101",
                "current_score": 91.4, "current_grade": "A-",
            },
            assignment_grades=[
                {"name": "Essay Draft 2", "score": None, "points_possible": 50, "html_url": "https://x"},
            ],
        )
        section.update_idletasks()

        row_text = section.winfo_children()[1].cget("text")
        assert "None" not in row_text
        assert row_text == "Essay Draft 2 — Excused / not scored"
    finally:
        root.destroy()


def test_grade_section_renders_float_scores_without_trailing_zeros():
    root = _root()
    try:
        section = GradeSection(
            root,
            course_grade={
                "course_id": 1001, "course_name": "Physics 101",
                "current_score": 91.4, "current_grade": "A-",
            },
            assignment_grades=[
                {"name": "Lab Report 3", "score": 45.0, "points_possible": 50.0, "html_url": "https://x"},
            ],
        )
        section.update_idletasks()

        assert section.winfo_children()[1].cget("text") == "Lab Report 3 — 45/50"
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
