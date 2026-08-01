"""Must run before any Tk window is created. Without this, Windows
treats the app as DPI-unaware and silently scales down its screen-size
queries and window geometry when display scaling is above 100% -- so
winfo_screenwidth()/height() under-report the real resolution, and a
"fullscreen" window ends up covering less than the whole screen.

Deliberately uses SetProcessDPIAware() (system-DPI-aware), not the newer
per-monitor SetProcessDpiAwareness(2) -- Tcl/Tk doesn't actually rescale
its own layout for per-monitor mode, so that setting makes Tkinter
windows render shrunk into a corner instead of fixing anything.
"""

import ctypes


def enable() -> None:
    try:
        ctypes.windll.user32.SetProcessDPIAware()
    except Exception:
        pass
