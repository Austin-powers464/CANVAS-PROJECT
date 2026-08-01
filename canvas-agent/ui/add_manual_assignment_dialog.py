"""Small dialog for adding a manually-tracked (e.g. paper) assignment that
Canvas never sees. Follows the same pattern as ui/settings_dialog.py."""

from datetime import datetime, timezone
from typing import Callable

import customtkinter as ctk


class AddManualAssignmentDialog(ctk.CTkToplevel):
    def __init__(self, master, on_add: Callable[[str, str | None, str | None], None]):
        super().__init__(master)
        self._on_add = on_add

        self.title("Add Assignment")
        self.geometry("340x340")
        self.resizable(False, False)
        self.transient(master)
        self.grab_set()

        label_opts = {"font": ctk.CTkFont(size=11), "text_color": "gray", "anchor": "w"}
        section_pad = {"padx": 20, "pady": (14, 0)}

        ctk.CTkLabel(self, text="Name", **label_opts).pack(fill="x", **section_pad)
        self.name_entry = ctk.CTkEntry(self, placeholder_text="Worksheet 4")
        self.name_entry.pack(fill="x", padx=20, pady=(2, 0))

        ctk.CTkLabel(self, text="Course (optional)", **label_opts).pack(fill="x", **section_pad)
        self.course_entry = ctk.CTkEntry(self, placeholder_text="Chemistry")
        self.course_entry.pack(fill="x", padx=20, pady=(2, 0))

        ctk.CTkLabel(self, text="Due date (optional)", **label_opts).pack(fill="x", **section_pad)
        self.due_entry = ctk.CTkEntry(self, placeholder_text="YYYY-MM-DD HH:MM")
        self.due_entry.pack(fill="x", padx=20, pady=(2, 0))

        self.error_label = ctk.CTkLabel(self, text="", text_color="#e5484d", wraplength=300)
        self.error_label.pack(fill="x", padx=20, pady=(10, 0))

        button_row = ctk.CTkFrame(self, fg_color="transparent")
        button_row.pack(pady=16)
        ctk.CTkButton(button_row, text="Cancel", fg_color="gray40", command=self.destroy).pack(
            side="left", padx=6
        )
        ctk.CTkButton(button_row, text="Add", command=self._handle_add).pack(side="left", padx=6)

    def _handle_add(self) -> None:
        name = self.name_entry.get().strip()
        course_name = self.course_entry.get().strip() or None
        due_text = self.due_entry.get().strip()

        if not name:
            self.error_label.configure(text="Name is required.")
            return

        due_at = None
        if due_text:
            try:
                parsed_naive = datetime.strptime(due_text, "%Y-%m-%d %H:%M")
            except ValueError:
                self.error_label.configure(text="Due date must look like 2026-08-05 23:59.")
                return
            # A naive datetime's .astimezone(tz) treats it as local system
            # time and converts -- matching how Canvas due dates are always
            # stored/interpreted as UTC everywhere else in this codebase.
            due_at = parsed_naive.astimezone(timezone.utc).strftime("%Y-%m-%dT%H:%M:%SZ")

        self._on_add(name, course_name, due_at)
        self.destroy()
