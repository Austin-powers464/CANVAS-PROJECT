"""A single assignment row shown in the main window."""

import webbrowser

import customtkinter as ctk

from core import dates

_URGENT_COLOR = "#e5484d"   # overdue / due today
_SOON_COLOR = "#f5a623"     # due tomorrow / within 3 days
_LATER_COLOR = "#2ecc71"    # everything else


def _urgency_color(due_at_str: str | None) -> str:
    due_at = dates.parse_due_at(due_at_str)
    if due_at is None:
        return _LATER_COLOR
    if dates.is_overdue(due_at) or dates.is_due_today(due_at):
        return _URGENT_COLOR
    if dates.is_due_within_days(due_at, 3):
        return _SOON_COLOR
    return _LATER_COLOR


class AssignmentCard(ctk.CTkFrame):
    def __init__(self, master, assignment: dict, **kwargs):
        super().__init__(master, corner_radius=8, **kwargs)
        self.assignment = assignment

        self.grid_columnconfigure(1, weight=1)

        color = _urgency_color(assignment["due_at"])
        dot = ctk.CTkLabel(self, text="●", text_color=color, font=ctk.CTkFont(size=16))
        dot.grid(row=0, column=0, rowspan=2, padx=(10, 6), pady=8, sticky="n")

        course_label = ctk.CTkLabel(
            self, text=assignment["course_name"], font=ctk.CTkFont(size=12, weight="bold"), anchor="w"
        )
        course_label.grid(row=0, column=1, sticky="w", pady=(8, 0))

        name_label = ctk.CTkLabel(self, text=assignment["name"], font=ctk.CTkFont(size=13), anchor="w")
        name_label.grid(row=1, column=1, sticky="w")

        due_label = ctk.CTkLabel(
            self,
            text=dates.format_due_label(assignment["due_at"]),
            font=ctk.CTkFont(size=11),
            text_color=color,
            anchor="w",
        )
        due_label.grid(row=2, column=1, sticky="w", pady=(0, 8))

        open_button = ctk.CTkButton(
            self, text="Open", width=60, height=24, command=self._open_in_canvas
        )
        open_button.grid(row=0, column=2, rowspan=3, padx=10, pady=8)

        # Clicking anywhere on the card (not just the button) opens Canvas too.
        for widget in (self, dot, course_label, name_label, due_label):
            widget.bind("<Button-1>", lambda _event: self._open_in_canvas())
            widget.configure(cursor="hand2")

    def _open_in_canvas(self) -> None:
        url = self.assignment.get("html_url")
        if url:
            webbrowser.open(url)
