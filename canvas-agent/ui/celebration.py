"""Fires the completion celebration -- fullscreen takeover, the dancing
banana as a full-window background, a banner naming what got completed,
a bonus slot-machine spin, and a fanfare -- when an assignment disappears
from the incomplete list because Canvas reports it as submitted.

Everything is embedded directly in the main window (see
ui.window.MainWindow.show_celebration) rather than built from separate
overlay windows, since that's the one window we can reliably fullscreen
and render into.
"""

import threading

from core.sound import play_fanfare
from ui.slot_machine import TOTAL_DURATION_MS as SLOT_MACHINE_DURATION_MS

_CELEBRATION_DURATION_MS = SLOT_MACHINE_DURATION_MS + 1500


def celebrate(main_window, completed_names: list[str]) -> None:
    main_window.enter_celebration_mode()
    main_window.show_celebration(completed_names)
    threading.Thread(target=play_fanfare, daemon=True).start()
    main_window.after(_CELEBRATION_DURATION_MS, lambda: _end(main_window))


def _end(main_window) -> None:
    main_window.hide_celebration()
    main_window.exit_celebration_mode()
