"""Whether the app is using fake sample data instead of the real Canvas API.

Controlled by the "use_mock_canvas" setting (toggle it from the Settings
dialog), not a code constant, so switching to real Canvas data doesn't
require editing any files.
"""

from storage import database


def is_mock_mode() -> bool:
    return database.get_setting("use_mock_canvas") != "False"
