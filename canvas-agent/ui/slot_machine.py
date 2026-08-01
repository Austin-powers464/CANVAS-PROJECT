"""A 3-reel slot machine embedded in the celebration view. The prize is
phone time (5-25 minutes) -- higher amounts are weighted to come up less
often, so it actually feels like a rare win when they do.
"""

import random
from typing import Callable

import customtkinter as ctk

# (minutes, relative weight) -- lower weight = rarer.
_REWARDS = [
    (5, 40),
    (10, 25),
    (15, 15),
    (20, 12),
    (25, 8),
]
_REEL_SYMBOLS = [f"{minutes}m" for minutes, _weight in _REWARDS]

# Reels stop one after another, left to right, for a bit of suspense.
_REEL_STOP_DELAYS_MS = [1600, 2100, 2600]
_RESULT_HOLD_MS = 1400
_MIN_TICK_MS = 60
_SLOWDOWN_WINDOW_MS = 400

TOTAL_DURATION_MS = _REEL_STOP_DELAYS_MS[-1] + _RESULT_HOLD_MS


def _pick_reward_minutes() -> int:
    minutes_options = [minutes for minutes, _weight in _REWARDS]
    weights = [weight for _minutes, weight in _REWARDS]
    return random.choices(minutes_options, weights=weights, k=1)[0]


class SlotMachine(ctk.CTkFrame):
    def __init__(self, master, on_finished: Callable[[int], None] | None = None, scale: float = 1.0, **kwargs):
        kwargs.setdefault("fg_color", "#1b1024")
        kwargs.setdefault("corner_radius", round(16 * scale))
        super().__init__(master, **kwargs)
        self.pack_propagate(False)  # keep the fixed size instead of shrinking to fit its children
        self._on_finished = on_finished
        self._reward_minutes = _pick_reward_minutes()
        self._result_symbol = f"{self._reward_minutes}m"
        self._reels_stopped = 0

        def px(value: float) -> int:
            return max(1, round(value * scale))

        ctk.CTkLabel(
            self, text="Bonus Spin!", font=ctk.CTkFont(size=px(18), weight="bold"), text_color="white"
        ).pack(pady=(px(16), px(4)))

        reel_row = ctk.CTkFrame(self, fg_color="transparent")
        reel_row.pack(pady=px(8))

        self._reel_labels = [
            ctk.CTkLabel(
                reel_row,
                text=random.choice(_REEL_SYMBOLS),
                width=px(90),
                height=px(70),
                font=ctk.CTkFont(size=px(26), weight="bold"),
                fg_color="#2c1b3d",
                text_color="white",
                corner_radius=px(10),
            )
            for _ in range(3)
        ]
        for label in self._reel_labels:
            label.pack(side="left", padx=px(8))

        self._result_label = ctk.CTkLabel(
            self, text="", font=ctk.CTkFont(size=px(16), weight="bold"), text_color="#f7d716"
        )
        self._result_label.pack(pady=(px(10), px(16)))

        for label, stop_delay_ms in zip(self._reel_labels, _REEL_STOP_DELAYS_MS):
            self._spin_reel(label, elapsed_ms=0, stop_after_ms=stop_delay_ms)

    def _spin_reel(self, label: ctk.CTkLabel, elapsed_ms: int, stop_after_ms: int) -> None:
        if elapsed_ms >= stop_after_ms:
            label.configure(text=self._result_symbol)
            self._handle_reel_stopped()
            return

        label.configure(text=random.choice(_REEL_SYMBOLS))

        remaining_ms = stop_after_ms - elapsed_ms
        tick_ms = _MIN_TICK_MS
        if remaining_ms < _SLOWDOWN_WINDOW_MS:
            tick_ms += int((_SLOWDOWN_WINDOW_MS - remaining_ms) * 0.6)

        self.after(tick_ms, lambda: self._spin_reel(label, elapsed_ms + tick_ms, stop_after_ms))

    def _handle_reel_stopped(self) -> None:
        self._reels_stopped += 1
        if self._reels_stopped == len(self._reel_labels):
            self._result_label.configure(text=f"You won {self._reward_minutes} minutes of phone time!")
            self.after(_RESULT_HOLD_MS, self._finish)

    def _finish(self) -> None:
        if self._on_finished:
            self._on_finished(self._reward_minutes)
