"""The main always-open Canvas Assignments window."""

import ctypes
import ctypes.wintypes
from datetime import datetime
from typing import Callable

import customtkinter as ctk

from resources import resource_path

from core.recommendation import recommend
from ui.assignment_card import AssignmentCard
from ui.celebration_canvas import CelebrationCanvas
from ui.grade_section import GradeSection
from ui.recommendation_card import RecommendationCard
from ui.sidebar import Sidebar
from ui.slot_machine import SlotMachine, TOTAL_DURATION_MS as SLOT_MACHINE_DURATION_MS

_NAV_ITEMS = [
    ("Assignments", "📋", "Assignments"),
    ("Grades", "🎓", "Grades"),
    ("Recommend", "✨", "Recommend"),
]

ctk.set_appearance_mode("dark")
ctk.set_default_color_theme("blue")

_CORNER_MARGIN = 16
_SPI_GETWORKAREA = 0x0030


def _get_work_area() -> tuple[int, int, int, int]:
    """The screen area excluding the taskbar, so the window doesn't get
    tucked behind or overlap it."""
    rect = ctypes.wintypes.RECT()
    ctypes.windll.user32.SystemParametersInfoW(_SPI_GETWORKAREA, 0, ctypes.byref(rect), 0)
    return rect.left, rect.top, rect.right, rect.bottom


class MainWindow(ctk.CTk):
    def __init__(
        self,
        on_refresh_requested: Callable[[], None],
        on_minimize_to_tray: Callable[[], None],
        on_open_settings: Callable[[], None],
        on_test_celebration: Callable[[], None],
        on_add_manual_assignment: Callable[[], None],
        on_toggle_manual_complete: Callable[[int], None],
        always_on_top: bool = False,
    ):
        super().__init__()

        self._on_refresh_requested = on_refresh_requested
        self._on_minimize_to_tray = on_minimize_to_tray
        self._on_open_settings = on_open_settings
        self._on_test_celebration = on_test_celebration
        self._on_add_manual_assignment = on_add_manual_assignment
        self._on_toggle_manual_complete = on_toggle_manual_complete

        self._cached_assignments: list[dict] = []
        self._cached_course_grades: list[dict] = []
        self._cached_assignment_grades: list[dict] = []
        self._active_tab = "Assignments"
        self._time_available_minutes: int | None = None

        self.title("Canvas Assignments")
        self.iconbitmap(resource_path("assets/app_icon.ico"))
        self.geometry("440x540")
        self.minsize(340, 320)
        self.attributes("-topmost", always_on_top)

        self.protocol("WM_DELETE_WINDOW", self._handle_close)

        self._build_layout()

        # Lock the window to a screen corner: pin it there now, and snap
        # it back any time something tries to move it (e.g. a drag), while
        # still allowing it to be resized.
        self._corner_lock_enabled = True
        self._pre_celebration_geometry: str | None = None
        self._celebration_frame: ctk.CTkFrame | None = None
        self.update_idletasks()
        self._lock_to_corner()
        self.bind("<Configure>", self._handle_configure)

    # ---- corner locking ----------------------------------------------

    def _lock_to_corner(self) -> None:
        _, _, work_right, work_bottom = _get_work_area()
        width, height = self.winfo_width(), self.winfo_height()
        target_x = work_right - width - _CORNER_MARGIN
        target_y = work_bottom - height - _CORNER_MARGIN
        if (self.winfo_x(), self.winfo_y()) != (target_x, target_y):
            self.geometry(f"+{target_x}+{target_y}")

    def _handle_configure(self, event) -> None:
        if event.widget is self and self._corner_lock_enabled:
            self._lock_to_corner()

    # ---- celebration mode ---------------------------------------------

    def enter_celebration_mode(self) -> None:
        self.show_and_focus()
        self._pre_celebration_geometry = self.geometry()
        self._corner_lock_enabled = False
        self.attributes("-fullscreen", True)

    def exit_celebration_mode(self) -> None:
        self.attributes("-fullscreen", False)
        if self._pre_celebration_geometry:
            self.geometry(self._pre_celebration_geometry)
        self._corner_lock_enabled = True
        self.update_idletasks()
        self._lock_to_corner()

    def show_celebration(self, completed_names: list[str]) -> None:
        """Takes over the window's normal content with the celebration
        view: the dancing banana filling the background, a banner naming
        what got completed, and a bonus slot-machine spin -- all inside
        this same window rather than a separate overlay window."""
        self.sidebar.grid_remove()
        self.main_container.grid_remove()

        self.update_idletasks()
        width, height = self.winfo_width(), self.winfo_height()

        self._celebration_frame = ctk.CTkFrame(self, fg_color="black")
        self._celebration_frame.grid(row=0, column=0, columnspan=2, sticky="nsew")

        CelebrationCanvas(self._celebration_frame, width=width, height=height, active_ms=SLOT_MACHINE_DURATION_MS).place(
            x=0, y=0, relwidth=1, relheight=1
        )

        message = ", ".join(completed_names) + " completed!"
        ctk.CTkLabel(
            self._celebration_frame,
            text=message,
            font=ctk.CTkFont(size=26, weight="bold"),
            text_color="white",
            fg_color="#1b1024",
            corner_radius=12,
            padx=24,
            pady=12,
            wraplength=min(width - 80, 800),
        ).place(relx=0.5, rely=0.15, anchor="center")

        # Bottom-center, clear of the banana in the middle of the frame.
        SlotMachine(self._celebration_frame, width=315, height=210, scale=0.75).place(relx=0.5, rely=0.97, anchor="s")

    def hide_celebration(self) -> None:
        if self._celebration_frame is not None:
            self._celebration_frame.destroy()
            self._celebration_frame = None
        self.sidebar.grid()
        self.main_container.grid()

    # ---- layout ----------------------------------------------------

    def _build_layout(self) -> None:
        self.grid_columnconfigure(0, weight=0)
        self.grid_columnconfigure(1, weight=1)
        self.grid_rowconfigure(0, weight=1)

        self.sidebar = Sidebar(
            self,
            items=_NAV_ITEMS,
            on_select=self._handle_tab_change,
            initial=self._active_tab,
            actions=[
                ("settings", "⚙", "Settings", self._on_open_settings),
                ("add_manual", "➕", "Add assignment", self._on_add_manual_assignment),
            ],
        )
        self.sidebar.grid(row=0, column=0, sticky="ns", padx=(8, 0), pady=8)
        self.settings_button = self.sidebar.action_button("settings")
        self.add_manual_button = self.sidebar.action_button("add_manual")

        self.main_container = ctk.CTkFrame(self, fg_color="transparent")
        self.main_container.grid(row=0, column=1, sticky="nsew")

        self._build_header()
        self._build_assignment_list()
        self._build_footer()

    def _build_header(self) -> None:
        header = ctk.CTkFrame(self.main_container, fg_color="transparent")
        self.header_frame = header
        header.pack(fill="x", padx=10, pady=(10, 0))
        header.grid_columnconfigure(0, weight=1)

        title = ctk.CTkLabel(header, text="Canvas Assignments", font=ctk.CTkFont(size=16, weight="bold"))
        title.grid(row=0, column=0, sticky="w")

        self.refresh_button = ctk.CTkButton(header, text="Refresh", width=70, command=self._handle_refresh_click)
        self.refresh_button.grid(row=0, column=1, padx=(4, 0))

        self.test_celebration_button = ctk.CTkButton(
            header, text="🎉", width=32, fg_color="gray40", command=self._on_test_celebration
        )
        self.test_celebration_button.grid(row=0, column=2, padx=(4, 0))

        self.on_top_switch = ctk.CTkSwitch(header, text="Always on top", command=self._handle_on_top_toggle)
        self.on_top_switch.grid(row=1, column=0, columnspan=3, sticky="w", pady=(6, 0))
        if self.attributes("-topmost"):
            self.on_top_switch.select()

    def _build_assignment_list(self) -> None:
        self.list_frame = ctk.CTkScrollableFrame(self.main_container, label_text="")
        self.list_frame.pack(fill="both", expand=True, padx=10, pady=10)

    def _build_footer(self) -> None:
        footer = ctk.CTkFrame(self.main_container, fg_color="transparent")
        self.footer_frame = footer
        footer.pack(fill="x", padx=10, pady=(0, 10))

        self.status_label = ctk.CTkLabel(footer, text="Last updated: never", font=ctk.CTkFont(size=11), text_color="gray")
        self.status_label.pack(side="left")

    # ---- event handlers ---------------------------------------------

    def _handle_refresh_click(self) -> None:
        self.set_status("Refreshing...")
        self.refresh_button.configure(state="disabled")
        self._on_refresh_requested()

    def _handle_on_top_toggle(self) -> None:
        self.attributes("-topmost", bool(self.on_top_switch.get()))

    def _handle_close(self) -> None:
        self.withdraw()
        self._on_minimize_to_tray()

    # ---- public API (safe to call from the main thread only;
    #      background threads should go through app.py's `self.after`) ---

    def set_assignments(self, assignments: list[dict], update_status: bool = True) -> None:
        """`update_status=False` re-renders the list without claiming a sync
        just happened -- used by the local-only refresh after adding or
        completing a manual assignment, so it can't overwrite the last
        sync's error banner with a misleading "Last updated" timestamp."""
        self._cached_assignments = assignments
        if self._active_tab in ("Assignments", "Recommend"):
            self._render_active_tab()

        self.refresh_button.configure(state="normal")
        if update_status:
            self.set_status(f"Last updated: {datetime.now().strftime('%I:%M %p').lstrip('0')}")

    def set_grades(self, course_grades: list[dict], assignment_grades: list[dict]) -> None:
        self._cached_course_grades = course_grades
        self._cached_assignment_grades = assignment_grades
        if self._active_tab in ("Grades", "Recommend"):
            self._render_active_tab()

    def _handle_tab_change(self, value: str) -> None:
        self._active_tab = value
        self.sidebar.set_active(value)
        self._render_active_tab()

    def _render_active_tab(self) -> None:
        for child in self.list_frame.winfo_children():
            child.destroy()

        if self._active_tab == "Grades":
            self._render_grades()
        elif self._active_tab == "Recommend":
            self._render_recommend()
        else:
            self._render_assignments()

    def _render_assignments(self) -> None:
        if not self._cached_assignments:
            ctk.CTkLabel(
                self.list_frame, text="Nothing outstanding. \U0001F389", text_color="gray"
            ).pack(pady=20)
            return

        for assignment in self._cached_assignments:
            AssignmentCard(
                self.list_frame,
                assignment,
                on_toggle_manual_complete=self._on_toggle_manual_complete,
            ).pack(fill="x", pady=4)

    def _render_grades(self) -> None:
        if not self._cached_course_grades and not self._cached_assignment_grades:
            ctk.CTkLabel(self.list_frame, text="No grades yet.", text_color="gray").pack(pady=20)
            return

        assignments_by_course: dict[int, list[dict]] = {}
        for assignment in self._cached_assignment_grades:
            assignments_by_course.setdefault(assignment["course_id"], []).append(assignment)

        course_grades_by_id = {c["course_id"]: c for c in self._cached_course_grades}

        # /courses and /users/self/enrollments aren't guaranteed to return the
        # same course set, so render the union: a graded assignment whose
        # course has no enrollment entry still gets a section (without an
        # overall percentage), and a course with no graded assignments still
        # gets one (with its "No graded assignments yet" placeholder).
        course_ids = list(course_grades_by_id) + [
            course_id for course_id in assignments_by_course if course_id not in course_grades_by_id
        ]

        for course_id in course_ids:
            course_grade = course_grades_by_id.get(course_id) or {
                "course_id": course_id,
                "course_name": assignments_by_course[course_id][0].get("course_name", "Unknown Course"),
                "current_score": None,
                "current_grade": None,
            }
            GradeSection(
                self.list_frame,
                course_grade,
                assignments_by_course.get(course_id, []),
            ).pack(fill="x", pady=4)

    def _render_recommend(self) -> None:
        self._build_time_available_row()

        recommendation = recommend(
            self._cached_assignments, self._cached_course_grades, self._time_available_minutes
        )
        if recommendation is None:
            ctk.CTkLabel(
                self.list_frame,
                text="Nothing outstanding right now — you're all caught up! \U0001F389",
                text_color="gray",
            ).pack(pady=20)
            return

        RecommendationCard(self.list_frame, recommendation).pack(fill="x", pady=4)

    def _build_time_available_row(self) -> None:
        row = ctk.CTkFrame(self.list_frame, fg_color="transparent")
        row.pack(fill="x", pady=(0, 8))

        entry = ctk.CTkEntry(row, width=80, placeholder_text="minutes")
        entry.pack(side="left", padx=(0, 6))
        if self._time_available_minutes is not None:
            entry.insert(0, str(self._time_available_minutes))

        ctk.CTkButton(
            row, text="Apply", width=60, command=lambda: self._handle_apply_time_available(entry.get())
        ).pack(side="left")

    def _handle_apply_time_available(self, text: str) -> None:
        text = text.strip()
        self._time_available_minutes = int(text) if text.isdecimal() and int(text) > 0 else None
        self._render_active_tab()

    def set_status(self, text: str) -> None:
        self.status_label.configure(text=text)

    def show_error(self, message: str) -> None:
        self.set_status(f"Error: {message}")
        self.refresh_button.configure(state="normal")

    def show_and_focus(self) -> None:
        self.deiconify()
        self.lift()
        self.focus_force()
