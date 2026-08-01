import pytest

from app import CanvasAgentApp
from canvas import mock_data
from core import notifications


@pytest.fixture
def sent_notifications(monkeypatch):
    """Capture toasts instead of firing real Windows notifications during
    the test run."""
    sent = []
    monkeypatch.setattr(notifications, "_send", lambda title, message: sent.append((title, message)))
    return sent


def _grade_toasts(sent):
    return [message for title, message in sent if title == "New grade posted"]


def test_refresh_once_populates_grades_tab(db, sent_notifications):
    app = CanvasAgentApp()
    try:
        app._refresh_once()
        app.window.update()

        assert len(app.window._cached_course_grades) == 3
        assert len(app.window._cached_assignment_grades) >= 1
    finally:
        app.window.destroy()


def test_first_sync_does_not_fire_grade_notification_storm(db, sent_notifications):
    """A fresh install must not toast a whole semester of already-posted
    grades -- the first sync only establishes the baseline."""
    app = CanvasAgentApp()
    try:
        app._refresh_once()
        app.window.update()

        # Mock data already contains a graded assignment (5006)...
        assert any(a["canvas_assignment_id"] == 5006 for a in app.window._cached_assignment_grades)
        # ...but nothing gets announced on the first sync.
        assert _grade_toasts(sent_notifications) == []
    finally:
        app.window.destroy()


def test_second_sync_notifies_only_for_newly_graded_assignment(db, sent_notifications, monkeypatch):
    app = CanvasAgentApp()
    try:
        app._refresh_once()
        app.window.update()
        assert _grade_toasts(sent_notifications) == []

        # A second assignment gets graded between syncs.
        monkeypatch.setitem(
            mock_data._MOCK_SUBMISSIONS,
            (1003, 5007),
            {
                "workflow_state": "graded",
                "submitted_at": "2026-07-29T12:00:00Z",
                "score": 20,
                "grade": "20",
                "graded_at": "2026-07-30T12:00:00Z",
            },
        )

        app._refresh_once()
        app.window.update()

        toasts = _grade_toasts(sent_notifications)
        assert len(toasts) == 1
        assert "Discussion: Chapter 9" in toasts[0]
    finally:
        app.window.destroy()
