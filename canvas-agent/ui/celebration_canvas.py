"""A single canvas that renders the dancing banana as a background and
falls confetti in front of it. Both are drawn on the same canvas item
space (not separate overlapping widgets/windows), which sidesteps the
transparency problems a separate confetti layer would have on top of an
opaque background.
"""

import math
import random
import tkinter as tk

from PIL import Image, ImageTk

from ui import banana_overlay
from ui.animated_gif import load_pil_frames
from ui.disco_lights import DiscoLights

_COLORS = [
    "#ff5964",  # coral red
    "#ffb238",  # amber orange
    "#ffe156",  # sunflower yellow
    "#6bcf63",  # green
    "#4cc9f0",  # sky blue
    "#b185f7",  # lavender purple
    "#ff8fc7",  # pink
    "#5eead4",  # turquoise
]
_PARTICLE_COUNT = 200
_CONFETTI_FRAME_MS = 20
_DEFAULT_ACTIVE_MS = 4000  # how long fresh confetti keeps spawning before it's left to taper off


class CelebrationCanvas(tk.Canvas):
    def __init__(self, master, width: int, height: int, active_ms: int = _DEFAULT_ACTIVE_MS, **kwargs):
        super().__init__(master, width=width, height=height, highlightthickness=0, bd=0, bg="black", **kwargs)
        self._width = width
        self._height = height
        self._active_ms = active_ms
        self._elapsed_ms = 0
        self._stopped = False
        self.bind("<Destroy>", lambda _event: self._stop())

        self._setup_gif()
        self._disco_lights = DiscoLights(self, width, height)
        self._particles = [self._new_particle() for _ in range(_PARTICLE_COUNT)]
        self._animate_confetti()

    def _setup_gif(self) -> None:
        pil_frames, durations = banana_overlay.get_cached_frames()
        if pil_frames is None:
            pil_frames, durations = load_pil_frames(
                banana_overlay.GIF_PATH, size=(self._width, self._height), resample=Image.LANCZOS
            )

        self._gif_frames = [ImageTk.PhotoImage(frame) for frame in pil_frames]
        self._gif_durations = durations
        self._gif_index = 0
        self._image_item = self.create_image(0, 0, anchor="nw", image=self._gif_frames[0])
        self.after(self._gif_durations[0], self._advance_gif)

    def _advance_gif(self) -> None:
        if self._stopped:
            return
        self._gif_index = (self._gif_index + 1) % len(self._gif_frames)
        try:
            self.itemconfig(self._image_item, image=self._gif_frames[self._gif_index])
        except tk.TclError:
            return
        self.after(self._gif_durations[self._gif_index], self._advance_gif)

    def _new_particle(self) -> dict:
        x = random.uniform(0, self._width)
        y = random.uniform(-600, -20)
        size = random.uniform(6, 15)
        shape = random.choice(("rect", "oval"))
        item = self._create_shape(shape, x, y, size)
        return {
            "item": item,
            "x": x,
            "y": y,
            "vy": random.uniform(2, 5),
            "size": size,
            # a sine-driven sway/flutter instead of a straight line fall
            "sway_amplitude": random.uniform(0.6, 2.2),
            "sway_speed": random.uniform(0.02, 0.05),
            "sway_phase": random.uniform(0, math.tau),
            "flutter_speed": random.uniform(0.03, 0.07),
            "flutter_phase": random.uniform(0, math.tau),
        }

    def _create_shape(self, shape: str, x: float, y: float, size: float) -> int:
        color = random.choice(_COLORS)
        if shape == "oval":
            return self.create_oval(x, y, x + size, y + size, fill=color, width=0)
        return self.create_rectangle(x, y, x + size, y + size, fill=color, width=0)

    def _animate_confetti(self) -> None:
        if self._stopped:
            return

        self._elapsed_ms += _CONFETTI_FRAME_MS
        self._disco_lights.tick(_CONFETTI_FRAME_MS)
        still_spawning = self._elapsed_ms < self._active_ms
        survivors = []

        for particle in self._particles:
            particle["vy"] = min(particle["vy"] + 0.12, 9)
            particle["y"] += particle["vy"]
            sway = math.sin(self._elapsed_ms * particle["sway_speed"] + particle["sway_phase"])
            particle["x"] += sway * particle["sway_amplitude"]

            if particle["y"] > self._height + 20:
                if not still_spawning:
                    # taper off near the end instead of cutting off abruptly
                    try:
                        self.delete(particle["item"])
                    except tk.TclError:
                        pass
                    continue
                particle["y"] = random.uniform(-60, -20)
                particle["x"] = random.uniform(0, self._width)
                particle["vy"] = random.uniform(2, 5)

            # a width flutter mimics a piece of confetti tumbling edge-on
            flutter = 0.55 + 0.45 * abs(math.sin(self._elapsed_ms * particle["flutter_speed"] + particle["flutter_phase"]))
            width = max(2, particle["size"] * flutter)
            size = particle["size"]

            try:
                self.coords(particle["item"], particle["x"], particle["y"], particle["x"] + width, particle["y"] + size)
            except tk.TclError:
                return

            survivors.append(particle)

        self._particles = survivors
        if self._particles:
            self.after(_CONFETTI_FRAME_MS, self._animate_confetti)

    def _stop(self) -> None:
        self._stopped = True
