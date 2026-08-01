"""A tkinter Label that loops through an animated GIF's frames.

Plain tkinter, not customtkinter -- CTkImage only wraps a single static
image, it has no concept of animation.
"""

import tkinter as tk

from PIL import Image, ImageTk


def load_pil_frames(
    gif_path: str, size: tuple[int, int] | None = None, resample: int = Image.LANCZOS
) -> tuple[list[Image.Image], list[int]]:
    """Decodes and resizes every frame of a GIF into plain PIL Images
    (thread-safe -- these aren't Tk objects) plus each frame's duration
    in ms. Do the slow part (this) off the main thread when possible;
    only converting to PhotoImage needs to happen on the Tk thread.
    """
    image = Image.open(gif_path)
    frames: list[Image.Image] = []
    durations: list[int] = []
    try:
        while True:
            frame = image.convert("RGBA")
            if size:
                frame = frame.resize(size, resample)
            frames.append(frame)
            durations.append(image.info.get("duration", 100) or 100)
            image.seek(image.tell() + 1)
    except EOFError:
        pass
    return frames, durations


class AnimatedGifLabel(tk.Label):
    def __init__(
        self,
        master,
        gif_path: str | None = None,
        size: tuple[int, int] | None = None,
        resample: int = Image.LANCZOS,
        pil_frames: list[Image.Image] | None = None,
        durations: list[int] | None = None,
        **kwargs,
    ):
        super().__init__(master, **kwargs)

        if pil_frames is None:
            pil_frames, durations = load_pil_frames(gif_path, size, resample)

        # Tk isn't thread-safe, so PhotoImage objects must be created on
        # the main thread -- but that's a cheap conversion once frames
        # are already decoded/resized, unlike the work above.
        self._frames: list[ImageTk.PhotoImage] = [ImageTk.PhotoImage(frame) for frame in pil_frames]
        self._durations: list[int] = durations or []

        self._frame_index = 0
        self._stopped = False
        self.bind("<Destroy>", lambda _event: self.stop())

        if self._frames:
            self.configure(image=self._frames[0])
            self.after(self._durations[0], self._advance)

    def _advance(self) -> None:
        if self._stopped:
            return
        self._frame_index = (self._frame_index + 1) % len(self._frames)
        try:
            self.configure(image=self._frames[self._frame_index])
        except tk.TclError:
            return
        self.after(self._durations[self._frame_index], self._advance)

    def stop(self) -> None:
        self._stopped = True
