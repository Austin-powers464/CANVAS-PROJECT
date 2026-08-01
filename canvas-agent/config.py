"""App-wide constants and default settings."""

import os

APP_NAME = "CanvasAgent"

# Where the SQLite database file lives (in the user's AppData folder,
# not inside the project folder, so it works the same way after packaging).
APP_DATA_DIR = os.path.join(os.environ.get("LOCALAPPDATA", os.getcwd()), APP_NAME)
os.makedirs(APP_DATA_DIR, exist_ok=True)
DATABASE_PATH = os.path.join(APP_DATA_DIR, "canvas_agent.db")
LOG_PATH = os.path.join(APP_DATA_DIR, "app.log")

DEFAULT_SETTINGS = {
    # True = use fake sample data instead of calling the real Canvas API.
    # Toggle from the Settings dialog once real Canvas access is available.
    "use_mock_canvas": True,
    "canvas_url": "",
    "refresh_interval_minutes": 10,
    "notifications_enabled": True,
    "always_on_top": False,
    "notify_due_within_hours": 24,
}

# keyring service name used to store the Canvas access token securely
KEYRING_SERVICE = APP_NAME
KEYRING_USERNAME = "canvas_access_token"
