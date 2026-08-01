"""One course's grade summary: overall grade header + graded assignment
rows underneath it, shown in the main window's Grades tab."""

import webbrowser

import customtkinter as ctk

from core.grade_format import format_score

_HIGH_COLOR = "#2ecc71"    # >= 90
_MID_COLOR = "#f5a623"     # 70-89, or a letter grade with the score hidden
_LOW_COLOR = "#e5484d"     # < 70
_NO_GRADE_COLOR = "gray"   # no course total posted at all


def _grade_color(current_score: float | None) -> str:
    if current_score is None:
        return _MID_COLOR
    if current_score >= 90:
        return _HIGH_COLOR
    if current_score >= 70:
        return _MID_COLOR
    return _LOW_COLOR


class GradeSection(ctk.CTkFrame):
    def __init__(self, master, course_grade: dict, assignment_grades: list[dict], **kwargs):
        super().__init__(master, corner_radius=8, **kwargs)
        self.grid_columnconfigure(0, weight=1)

        score = course_grade.get("current_score")
        letter = course_grade.get("current_grade")
        course_name = course_grade["course_name"]

        if score is None and letter is None:
            # Teachers can hide the course total, which nulls both fields.
            # Say so plainly in a neutral colour rather than rendering an
            # em-dash in amber, which reads as a 70-89 grade. This is about
            # the course total only -- individual assignments below may well
            # have scores.
            header_text = f"{course_name} — no grade posted"
            header_color = _NO_GRADE_COLOR
        else:
            header_text = f"{course_name} — {letter or '—'} ({score:.1f}%)" if score is not None \
                else f"{course_name} — {letter}"
            header_color = _grade_color(score)

        header = ctk.CTkLabel(
            self,
            text=header_text,
            font=ctk.CTkFont(size=13, weight="bold"),
            text_color=header_color,
            anchor="w",
        )
        header.grid(row=0, column=0, sticky="w", padx=10, pady=(8, 4))

        if not assignment_grades:
            ctk.CTkLabel(
                self, text="No graded assignments yet", text_color="gray", anchor="w"
            ).grid(row=1, column=0, sticky="w", padx=20, pady=(0, 8))
            return

        for row, assignment in enumerate(assignment_grades, start=1):
            self._add_assignment_row(row, assignment)

    def _add_assignment_row(self, row: int, assignment: dict) -> None:
        label = ctk.CTkLabel(
            self,
            text=f'{assignment["name"]} — {format_score(assignment["score"], assignment["points_possible"])}',
            font=ctk.CTkFont(size=12),
            anchor="w",
            cursor="hand2",
        )
        label.grid(row=row, column=0, sticky="w", padx=20, pady=(0, 4))
        url = assignment.get("html_url")
        if url:
            label.bind("<Button-1>", lambda _event, u=url: webbrowser.open(u))
