"""Preloads the HD dancing banana's frames in the background so the
celebration view (built by ui.window.MainWindow) doesn't stall the first
time it actually needs them -- decoding + resizing all 30 frames takes a
couple of seconds, too slow to do at the moment a celebration fires.

Call preload(width, height) once at app startup; get_cached_frames()
returns the result once it's ready (or (None, None) if it isn't yet, in
which case the caller should fall back to loading synchronously).
"""

import threading

from PIL import Image

from resources import resource_path
from ui.animated_gif import load_pil_frames

GIF_PATH = resource_path("assets/dancing_banana_hd.gif")

_cache_lock = threading.Lock()
_cached_pil_frames: list[Image.Image] | None = None
_cached_durations: list[int] | None = None


def preload(width: int, height: int) -> None:
    pil_frames, durations = load_pil_frames(GIF_PATH, size=(width, height), resample=Image.LANCZOS)
    global _cached_pil_frames, _cached_durations
    with _cache_lock:
        _cached_pil_frames = pil_frames
        _cached_durations = durations


def get_cached_frames() -> tuple[list[Image.Image] | None, list[int] | None]:
    with _cache_lock:
        return _cached_pil_frames, _cached_durations
