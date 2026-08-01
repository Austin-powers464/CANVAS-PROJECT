"""Entry point. Wires together storage, Canvas sync, notifications, the
window, and the background refresh loop.

    START APP
       -> init local database
       -> build Canvas client (or run in mock mode)
       -> open window, do first sync immediately
       -> background thread refreshes every N minutes without freezing the UI
"""

import threading
import traceback

import dpi_awareness
import logging_setup

logging_setup.ensure_output_streams()
dpi_awareness.enable()

from canvas.client import CanvasClient
from canvas.mode import is_mock_mode
from core import notifications
from core.sync import assignment_key, merge_manual_assignments, sync_with_canvas
from storage import credentials, database
from ui import banana_overlay
from ui.add_manual_assignment_dialog import AddManualAssignmentDialog
from ui.celebration import celebrate
from ui.settings_dialog import SettingsDialog
from ui.tray import TrayIcon
from ui.window import MainWindow


class CanvasAgentApp:
    def __init__(self):
        database.init_db()

        self._load_settings_into_memory()
        self.client = self._build_client()

        self._stop_event = threading.Event()
        self._refresh_thread: threading.Thread | None = None
        # Guards the completion-tracking baseline and the manual-assignment
        # read that feeds it -- see _publish_assignments.
        self._state_lock = threading.RLock()
        self.tray: TrayIcon | None = None
        # None means "no baseline yet" -- avoids celebrating on the very
        # first sync, or right after a mock/real mode switch where the
        # assignment ID space changes out from under us.
        self._known_assignments: dict[int, dict] | None = None
        self._known_graded_ids: set[int] | None = None
        self._last_canvas_incomplete: list[dict] = []

        self.window = MainWindow(
            on_refresh_requested=self.request_refresh,
            on_minimize_to_tray=self.minimize_to_tray,
            on_open_settings=self.open_settings,
            on_test_celebration=self.test_celebration,
            on_add_manual_assignment=self.open_add_manual_assignment_dialog,
            on_toggle_manual_complete=self.toggle_manual_assignment_complete,
            always_on_top=self.always_on_top,
        )

        # Decoding/resizing the HD celebration banana takes a couple of
        # seconds -- do it now, in the background, so it's instant by the
        # time a celebration actually fires.
        screen_width, screen_height = self.window.winfo_screenwidth(), self.window.winfo_screenheight()
        threading.Thread(target=banana_overlay.preload, args=(screen_width, screen_height), daemon=True).start()

    def _load_settings_into_memory(self) -> None:
        settings = database.get_all_settings()
        self.refresh_interval_seconds = int(settings.get("refresh_interval_minutes", 10)) * 60
        self.notifications_enabled = settings.get("notifications_enabled", "True") == "True"
        self.notify_within_hours = int(settings.get("notify_due_within_hours", 24))
        self.always_on_top = settings.get("always_on_top", "False") == "True"

    def _build_client(self) -> CanvasClient | None:
        if is_mock_mode():
            return None

        canvas_url = database.get_setting("canvas_url")
        token = credentials.get_token()
        if not canvas_url or not token:
            return None
        return CanvasClient(canvas_url, token)

    # ---- refresh ------------------------------------------------------

    def request_refresh(self) -> None:
        """Triggered by the Refresh button or tray menu. Runs the actual
        Canvas sync on a background thread so the UI never freezes."""
        threading.Thread(target=self._refresh_once, daemon=True).start()

    def _refresh_once(self) -> None:
        try:
            if not is_mock_mode() and self.client is None:
                raise RuntimeError("Canvas URL and access token are required. Open Settings to add them.")
            sync_result = sync_with_canvas(self.client)
            canvas_incomplete = [a for a in sync_result["incomplete"] if not a.get("is_manual")]
            assignments = self._publish_assignments(canvas_incomplete)
            if self.notifications_enabled:
                notifications.check_and_notify(assignments, self.notify_within_hours)
                notifications.check_and_notify_grades(
                    self._filter_new_grades(sync_result["assignment_grades"])
                )
            self.window.after(
                0,
                lambda: self.window.set_grades(
                    sync_result["course_grades"], sync_result["assignment_grades"]
                ),
            )
        except Exception as error:
            traceback.print_exc()
            message = str(error)
            self.window.after(0, lambda: self.window.show_error(message))

    def _publish_assignments(
        self, canvas_incomplete: list[dict], update_status: bool = True
    ) -> list[dict]:
        """Merges the given Canvas-sourced incomplete list with the current
        manual-assignment table, tracks completions, and pushes the result
        to the window. Re-reads manual assignments and updates the
        completion baseline under a lock, since this is called from both
        the background sync thread and the main thread (manual add/complete
        actions) -- without the lock, a sync's queued UI update can publish
        a snapshot that predates a concurrent local action, showing stale
        data or firing a spurious/duplicate celebration."""
        with self._state_lock:
            self._last_canvas_incomplete = canvas_incomplete
            merged = merge_manual_assignments(canvas_incomplete)
            newly_completed_names = self._track_completions(merged)

        self.window.after(0, lambda: self.window.set_assignments(merged, update_status=update_status))
        if newly_completed_names:
            self.window.after(0, lambda: self.run_celebration(newly_completed_names))
        return merged

    def run_celebration(self, completed_names: list[str]) -> None:
        try:
            celebrate(self.window, completed_names)
        except Exception:
            print("CELEBRATION ERROR:")
            traceback.print_exc()

    def test_celebration(self) -> None:
        """Triggered by the header's test button -- fires the celebration
        on demand, so it can be checked without waiting on a real (or
        faked) assignment completion."""
        self.run_celebration(["Test Assignment"])

    def _track_completions(self, assignments: list[dict]) -> list[str]:
        """Returns the names of assignments that dropped off the
        incomplete list since the last sync (i.e. got submitted), and
        updates the baseline for next time."""
        current = {assignment_key(a): a for a in assignments}
        newly_completed_names = []
        if self._known_assignments is not None:
            completed_ids = self._known_assignments.keys() - current.keys()
            newly_completed_names = [self._known_assignments[i]["name"] for i in completed_ids]
        self._known_assignments = current
        return newly_completed_names

    def _filter_new_grades(self, assignment_grades: list[dict]) -> list[dict]:
        """Returns only the grades that are new since the last sync, so a
        fresh install doesn't fire a notification storm for a whole
        semester's worth of already-posted grades."""
        current_ids = {a["canvas_assignment_id"] for a in assignment_grades}
        if self._known_graded_ids is None:
            self._known_graded_ids = current_ids
            return []
        new_ids = current_ids - self._known_graded_ids
        self._known_graded_ids = current_ids
        return [a for a in assignment_grades if a["canvas_assignment_id"] in new_ids]

    def open_add_manual_assignment_dialog(self) -> None:
        AddManualAssignmentDialog(self.window, on_add=self.add_manual_assignment)

    def add_manual_assignment(self, name: str, course_name: str | None, due_at: str | None) -> None:
        database.add_manual_assignment(name, course_name, due_at)
        self._refresh_local_view()

    def toggle_manual_assignment_complete(self, manual_id: int) -> None:
        database.mark_manual_assignment_complete(manual_id)
        self._refresh_local_view()

    def _refresh_local_view(self) -> None:
        """Re-renders the Assignments tab from the last known Canvas data
        plus the current manual-assignment list, without hitting the
        Canvas API -- used right after adding or completing a manual
        assignment. Doesn't touch the "Last updated" status, since no sync
        happened -- that would paper over a failed sync's error banner."""
        self._publish_assignments(self._last_canvas_incomplete, update_status=False)

    def _background_loop(self) -> None:
        # First sync happens immediately; then wait, refresh, repeat.
        while not self._stop_event.is_set():
            self._refresh_once()
            self._stop_event.wait(self.refresh_interval_seconds)

    def start_background_refresh(self) -> None:
        self._refresh_thread = threading.Thread(target=self._background_loop, daemon=True)
        self._refresh_thread.start()

    # ---- settings -------------------------------------------------------

    def open_settings(self) -> None:
        SettingsDialog(
            self.window,
            current_settings=database.get_all_settings(),
            has_token=credentials.has_token(),
            on_save=self.save_settings,
        )

    def save_settings(self, settings: dict, token: str | None) -> None:
        for key, value in settings.items():
            database.set_setting(key, value)
        if token:
            credentials.save_token(token)

        self._load_settings_into_memory()
        self.client = self._build_client()
        self._known_assignments = None
        self._known_graded_ids = None
        self.window.attributes("-topmost", self.always_on_top)
        self.request_refresh()

    # ---- tray / lifecycle ----------------------------------------------

    def minimize_to_tray(self) -> None:
        if self.tray is None:
            self.tray = TrayIcon(
                on_show=lambda: self.window.after(0, self.window.show_and_focus),
                on_refresh=self.request_refresh,
                on_quit=lambda: self.window.after(0, self.quit),
            )
            self.tray.run_detached()

    def quit(self) -> None:
        self._stop_event.set()
        if self.tray is not None:
            self.tray.stop()
        self.window.destroy()

    def run(self) -> None:
        self.start_background_refresh()
        self.window.mainloop()


def main() -> None:
    app = CanvasAgentApp()
    app.run()


if __name__ == "__main__":
    main()
