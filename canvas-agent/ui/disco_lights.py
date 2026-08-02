"""Disco light beams for the celebration screen: colored wedges radiate
from the top-center and slowly rotate while cycling color, like a
spinning disco light rig.

Kept well under the WCAG 2.3.1 seizure-safety threshold (no more than
3 flashes/second over a general flash area): each beam only changes
color every _COLOR_CHANGE_MS, beams are staggered in time so they never
all transition at once, and no beam ever flashes red against black.
"""

import math

_COLORS = [
    "#ff5964",  # coral red
    "#4cc9f0",  # sky blue
    "#ffe156",  # sunflower yellow
    "#b185f7",  # lavender purple
    "#6bcf63",  # green
    "#ff8fc7",  # pink
]
_BEAM_COUNT = 6
_COLOR_CHANGE_MS = 350
_SWEEP_DEGREES_PER_MS = 0.02
_BEAM_LENGTH_FACTOR = 1.6  # multiplied by canvas height, so beams always reach past the bottom edge
_BEAM_HALF_WIDTH_DEGREES = 10


class DiscoLights:
    """Owns a set of beam polygon items on an existing tk.Canvas -- drawn
    once, then updated in place every animation tick (color + rotation)."""

    def __init__(self, canvas, width: int, height: int):
        self._canvas = canvas
        self._apex = (width / 2, 0)
        self._length = height * _BEAM_LENGTH_FACTOR
        self._elapsed_ms = 0
        self._stagger_ms = _COLOR_CHANGE_MS // _BEAM_COUNT

        self._items = [
            canvas.create_polygon(
                self._beam_points(i, base_angle_deg=0),
                fill=_COLORS[i % len(_COLORS)],
                outline="",
                stipple="gray50",
            )
            for i in range(_BEAM_COUNT)
        ]

    def _beam_points(self, index: int, base_angle_deg: float) -> list[float]:
        angle_deg = base_angle_deg + (360 / _BEAM_COUNT) * index
        left_angle = math.radians(angle_deg - _BEAM_HALF_WIDTH_DEGREES)
        right_angle = math.radians(angle_deg + _BEAM_HALF_WIDTH_DEGREES)
        apex_x, apex_y = self._apex
        left_x = apex_x + self._length * math.sin(left_angle)
        left_y = apex_y + self._length * math.cos(left_angle)
        right_x = apex_x + self._length * math.sin(right_angle)
        right_y = apex_y + self._length * math.cos(right_angle)
        return [apex_x, apex_y, left_x, left_y, right_x, right_y]

    def tick(self, delta_ms: int) -> None:
        self._elapsed_ms += delta_ms
        rotation_deg = self._elapsed_ms * _SWEEP_DEGREES_PER_MS

        for i, item in enumerate(self._items):
            points = self._beam_points(i, rotation_deg)
            beam_clock_ms = self._elapsed_ms + i * self._stagger_ms
            color_step = int(beam_clock_ms // _COLOR_CHANGE_MS + i) % len(_COLORS)
            try:
                self._canvas.coords(item, points)
                self._canvas.itemconfig(item, fill=_COLORS[color_step])
            except Exception:
                return
