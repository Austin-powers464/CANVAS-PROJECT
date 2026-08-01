"""A --windowed PyInstaller build has no console attached, so sys.stdout
and sys.stderr are None. Anything that calls print() or
traceback.print_exc() (our error-handling paths do) would then crash with
AttributeError. Redirect them to a log file whenever that's the case --
this also happens to give the packaged app a place to log to.
"""

import sys

import config


def ensure_output_streams() -> None:
    if sys.stdout is None or sys.stderr is None:
        log_file = open(config.LOG_PATH, "a", buffering=1, encoding="utf-8")
        sys.stdout = log_file
        sys.stderr = log_file
