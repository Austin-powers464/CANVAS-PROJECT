"""Synthesizes a short trumpet-ish victory fanfare and plays it via the
stdlib `winsound` module. Generated in code (a few stacked sine harmonics
per note, additive-synthesis style) and cached to disk on first use, so
there's no audio file to bundle, download, or license.
"""

import math
import os
import struct
import wave

import winsound

from config import APP_DATA_DIR

_SAMPLE_RATE = 44100
_FANFARE_PATH = os.path.join(APP_DATA_DIR, "fanfare.wav")

# (frequency Hz, duration seconds) -- a short ascending "ta-da" run
# ending on a held note, like a brass victory sting.
_NOTES = [
    (523.25, 0.14),  # C5
    (659.25, 0.14),  # E5
    (783.99, 0.14),  # G5
    (1046.50, 0.45),  # C6, held
]


def _brass_sample(t: float, freq: float) -> float:
    """A few stacked harmonics approximate a brassy timbre better than a
    single sine tone."""
    value = (
        math.sin(2 * math.pi * freq * t)
        + 0.5 * math.sin(2 * math.pi * freq * 2 * t)
        + 0.3 * math.sin(2 * math.pi * freq * 3 * t)
    )
    return value / 1.8


def _envelope(t: float, duration: float) -> float:
    """Fast attack, held sustain, short release -- avoids clicks at the
    start/end of each note."""
    attack = 0.01
    release = 0.05
    if t < attack:
        return t / attack
    if t > duration - release:
        return max(0.0, (duration - t) / release)
    return 1.0


def _generate_fanfare(path: str) -> None:
    with wave.open(path, "w") as wav_file:
        wav_file.setnchannels(1)
        wav_file.setsampwidth(2)
        wav_file.setframerate(_SAMPLE_RATE)

        for freq, duration in _NOTES:
            frame_count = int(_SAMPLE_RATE * duration)
            for i in range(frame_count):
                t = i / _SAMPLE_RATE
                sample = _brass_sample(t, freq) * _envelope(t, duration)
                amplitude = int(max(-1.0, min(1.0, sample)) * 32767 * 0.8)
                wav_file.writeframesraw(struct.pack("<h", amplitude))


def play_fanfare() -> None:
    try:
        if not os.path.exists(_FANFARE_PATH):
            _generate_fanfare(_FANFARE_PATH)
        winsound.PlaySound(_FANFARE_PATH, winsound.SND_FILENAME | winsound.SND_ASYNC)
    except Exception:
        # A sound failure shouldn't take down the celebration animation.
        pass
