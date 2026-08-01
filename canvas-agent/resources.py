"""Locates bundled asset files (images, etc.) whether running from source
or from a PyInstaller-frozen .exe, where files are unpacked to a temp
directory (sys._MEIPASS) instead of living next to this file.
"""

import os
import sys


def resource_path(relative_path: str) -> str:
    base_path = getattr(sys, "_MEIPASS", os.path.dirname(os.path.abspath(__file__)))
    return os.path.join(base_path, relative_path)
