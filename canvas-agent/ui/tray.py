"""System tray icon: lets the window be minimized to the tray instead of
closed, with Show / Refresh Now / Quit actions."""

import threading

import pystray
from PIL import Image, ImageDraw


def _build_icon_image() -> Image.Image:
    size = 64
    image = Image.new("RGBA", (size, size), (0, 0, 0, 0))
    draw = ImageDraw.Draw(image)
    draw.ellipse((4, 4, size - 4, size - 4), fill=(229, 72, 77, 255))
    draw.text((20, 16), "C", fill="white")
    return image


class TrayIcon:
    def __init__(self, on_show, on_refresh, on_quit):
        self._on_show = on_show
        self._on_refresh = on_refresh
        self._on_quit = on_quit
        self._icon = pystray.Icon(
            "canvas_agent",
            _build_icon_image(),
            "Canvas Agent",
            menu=pystray.Menu(
                pystray.MenuItem("Show", self._handle_show, default=True),
                pystray.MenuItem("Refresh now", self._handle_refresh),
                pystray.MenuItem("Quit", self._handle_quit),
            ),
        )

    def _handle_show(self, icon, item):
        self._on_show()

    def _handle_refresh(self, icon, item):
        self._on_refresh()

    def _handle_quit(self, icon, item):
        self._icon.stop()
        self._on_quit()

    def run_detached(self) -> None:
        """Runs the tray icon's event loop on a background thread so it
        doesn't block the customtkinter main loop."""
        threading.Thread(target=self._icon.run, daemon=True).start()

    def stop(self) -> None:
        self._icon.stop()
