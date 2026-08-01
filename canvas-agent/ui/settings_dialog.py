"""Settings popup: mock mode toggle, Canvas URL/token, refresh interval,
notification preferences. The access token is never displayed back and is
stored via the OS credential store (see storage/credentials.py), not here.
"""

from typing import Callable

import customtkinter as ctk


class SettingsDialog(ctk.CTkToplevel):
    def __init__(
        self,
        master,
        current_settings: dict,
        has_token: bool,
        on_save: Callable[[dict, str | None], None],
    ):
        super().__init__(master)
        self._on_save = on_save
        self._has_token = has_token

        self.title("Settings")
        self.geometry("380x480")
        self.resizable(False, False)
        self.transient(master)
        self.grab_set()

        label_opts = {"font": ctk.CTkFont(size=11), "text_color": "gray", "anchor": "w"}
        section_pad = {"padx": 20, "pady": (14, 0)}

        ctk.CTkLabel(self, text="Canvas Connection", font=ctk.CTkFont(size=15, weight="bold")).pack(
            anchor="w", padx=20, pady=(18, 0)
        )

        self.mock_switch = ctk.CTkSwitch(
            self, text="Use sample data (mock mode)", command=self._update_field_states
        )
        self.mock_switch.pack(anchor="w", **section_pad)
        if current_settings.get("use_mock_canvas", "True") == "True":
            self.mock_switch.select()

        ctk.CTkLabel(self, text="Canvas URL", **label_opts).pack(fill="x", **section_pad)
        self.url_entry = ctk.CTkEntry(self, placeholder_text="https://yourschool.instructure.com")
        self.url_entry.pack(fill="x", padx=20, pady=(2, 0))
        self.url_entry.insert(0, current_settings.get("canvas_url", ""))

        token_hint = "Access token (already saved — leave blank to keep it)" if has_token else "Access token"
        ctk.CTkLabel(self, text=token_hint, **label_opts).pack(fill="x", **section_pad)
        self.token_entry = ctk.CTkEntry(self, show="•", placeholder_text="Paste your Canvas access token")
        self.token_entry.pack(fill="x", padx=20, pady=(2, 0))

        ctk.CTkLabel(self, text="Refresh & Notifications", font=ctk.CTkFont(size=15, weight="bold")).pack(
            anchor="w", padx=20, pady=(18, 0)
        )

        ctk.CTkLabel(self, text="Refresh interval (minutes)", **label_opts).pack(fill="x", **section_pad)
        self.interval_entry = ctk.CTkEntry(self, width=100)
        self.interval_entry.pack(anchor="w", padx=20, pady=(2, 0))
        self.interval_entry.insert(0, str(current_settings.get("refresh_interval_minutes", 10)))

        self.notif_switch = ctk.CTkSwitch(self, text="Desktop notifications")
        self.notif_switch.pack(anchor="w", **section_pad)
        if current_settings.get("notifications_enabled", "True") == "True":
            self.notif_switch.select()

        ctk.CTkLabel(self, text="Notify when due within (hours)", **label_opts).pack(fill="x", **section_pad)
        self.notify_hours_entry = ctk.CTkEntry(self, width=100)
        self.notify_hours_entry.pack(anchor="w", padx=20, pady=(2, 0))
        self.notify_hours_entry.insert(0, str(current_settings.get("notify_due_within_hours", 24)))

        self.error_label = ctk.CTkLabel(self, text="", text_color="#e5484d", wraplength=340)
        self.error_label.pack(fill="x", padx=20, pady=(10, 0))

        button_row = ctk.CTkFrame(self, fg_color="transparent")
        button_row.pack(pady=16)
        ctk.CTkButton(button_row, text="Cancel", fg_color="gray40", command=self.destroy).pack(
            side="left", padx=6
        )
        ctk.CTkButton(button_row, text="Save", command=self._handle_save).pack(side="left", padx=6)

        self._update_field_states()

    def _update_field_states(self) -> None:
        # Canvas URL/token only matter once mock mode is off.
        state = "disabled" if self.mock_switch.get() else "normal"
        self.url_entry.configure(state=state)
        self.token_entry.configure(state=state)

    def _handle_save(self) -> None:
        use_mock = bool(self.mock_switch.get())
        canvas_url = self.url_entry.get().strip()
        token = self.token_entry.get().strip()
        interval_text = self.interval_entry.get().strip()
        notify_hours_text = self.notify_hours_entry.get().strip()
        notifications_enabled = bool(self.notif_switch.get())

        if not interval_text.isdigit() or int(interval_text) < 1:
            self.error_label.configure(text="Refresh interval must be a whole number of minutes (1 or more).")
            return
        if not notify_hours_text.isdigit():
            self.error_label.configure(text="Notify-within must be a whole number of hours.")
            return
        if not use_mock:
            if not canvas_url:
                self.error_label.configure(text="Canvas URL is required when mock mode is off.")
                return
            if not token and not self._has_token:
                self.error_label.configure(text="Access token is required when mock mode is off.")
                return

        settings = {
            "use_mock_canvas": use_mock,
            "canvas_url": canvas_url,
            "refresh_interval_minutes": int(interval_text),
            "notifications_enabled": notifications_enabled,
            "notify_due_within_hours": int(notify_hours_text),
        }
        self._on_save(settings, token or None)
        self.destroy()
