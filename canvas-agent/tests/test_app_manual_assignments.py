import threading

import pytest

import app as app_module
from app import CanvasAgentApp
from core import notifications
from core.sync import assignment_key, merge_manual_assignments


@pytest.fixture(autouse=True)
def _silence_toasts(monkeypatch):
    """Never fire real Windows notifications during the test run."""
    monkeypatch.setattr(notifications, "_send", lambda title, message: None)


def _canvas_assignment(canvas_assignment_id=5001, name="Lab Report 4"):
    return {
        "canvas_assignment_id": canvas_assignment_id,
        "course_id": 1001,
        "course_name": "Physics 101",
        "name": name,
        "due_at": "2026-09-10T00:00:00Z",
        "html_url": "https://canvas.example.edu/x",
        "submission_status": "not_started",
        "priority_score": 0,
        "last_checked": "2026-08-01T00:00:00+00:00",
    }


def test_add_manual_assignment_appears_in_window_without_a_sync(db):
    app = CanvasAgentApp()
    try:
        app.add_manual_assignment("Worksheet 4", "Chemistry", None)
        app.window.update()

        names = [a["name"] for a in app.window._cached_assignments]
        assert "Worksheet 4" in names
        assert len(db.get_active_manual_assignments()) == 1
    finally:
        app.window.destroy()


def test_toggle_manual_assignment_complete_removes_it_immediately(db):
    app = CanvasAgentApp()
    try:
        app.add_manual_assignment("Worksheet 4", "Chemistry", None)
        app.window.update()
        manual_id = next(
            a["manual_id"] for a in app.window._cached_assignments if a["name"] == "Worksheet 4"
        )

        app.toggle_manual_assignment_complete(manual_id)
        app.window.update()

        names = [a["name"] for a in app.window._cached_assignments]
        assert "Worksheet 4" not in names
        assert db.get_active_manual_assignments() == []
    finally:
        app.window.destroy()


def test_manual_assignment_survives_a_real_sync(db):
    app = CanvasAgentApp()
    try:
        app.add_manual_assignment("Worksheet 4", "Chemistry", None)
        app.window.update()

        app._refresh_once()
        app.window.update()

        names = [a["name"] for a in app.window._cached_assignments]
        assert "Worksheet 4" in names
    finally:
        app.window.destroy()


def test_publish_assignments_is_safe_to_call_from_many_threads(db):
    """_publish_assignments does a read-modify-write on _known_assignments
    and is reached from both the background sync thread (_refresh_once) and
    the main thread (manual add/complete -> _refresh_local_view)."""
    app = CanvasAgentApp()
    try:
        # Tk calls from worker threads block on the (not running) main loop,
        # so capture the scheduled UI callbacks instead of executing them.
        scheduled = []
        app.window.after = lambda delay, callback: scheduled.append(callback)

        db.add_manual_assignment("Worksheet 4", "Chemistry", None)
        canvas_incomplete = [_canvas_assignment()]
        app._last_canvas_incomplete = canvas_incomplete
        # Establish the completion baseline before the threads start, so any
        # torn read-modify-write would surface as a spurious celebration.
        app._publish_assignments(canvas_incomplete)

        errors = []
        celebrations = []
        app.run_celebration = lambda names: celebrations.append(names)

        def worker():
            try:
                for _ in range(25):
                    app._publish_assignments(canvas_incomplete)
            except Exception as error:  # pragma: no cover - failure path
                errors.append(error)

        threads = [threading.Thread(target=worker) for _ in range(8)]
        for thread in threads:
            thread.start()
        for thread in threads:
            thread.join()

        assert errors == []
        expected_keys = {assignment_key(a) for a in merge_manual_assignments(canvas_incomplete)}
        assert set(app._known_assignments) == expected_keys
        assert celebrations == []
    finally:
        app.window.destroy()


def test_publish_assignments_holds_the_state_lock_while_tracking(db):
    """Both the sync path and the local-only path must do their
    merge/track/publish work under the shared lock -- re-reading the manual
    table inside the lock is what stops a sync from publishing a snapshot
    that predates a concurrent local action."""
    app = CanvasAgentApp()
    try:
        lock_was_held = []
        original_track = app._track_completions

        def spy(assignments):
            # RLock is reentrant, so probe from a *different* thread: a
            # failed non-blocking acquire proves the lock is genuinely held.
            acquired = []

            def probe():
                acquired.append(app._state_lock.acquire(blocking=False))
                if acquired[0]:
                    app._state_lock.release()

            thread = threading.Thread(target=probe)
            thread.start()
            thread.join()
            lock_was_held.append(not acquired[0])
            return original_track(assignments)

        app._track_completions = spy

        app._refresh_local_view()
        app.window.update()
        assert lock_was_held == [True], "_refresh_local_view did not hold the lock"

        app._refresh_once()
        app.window.update()
        assert lock_was_held == [True, True], "_refresh_once did not hold the lock"
    finally:
        app.window.destroy()


def test_adding_a_manual_assignment_after_a_failed_sync_keeps_the_error(db, monkeypatch):
    app = CanvasAgentApp()
    try:
        def boom(client):
            raise RuntimeError("Canvas is unreachable")

        monkeypatch.setattr(app_module, "sync_with_canvas", boom)

        app._refresh_once()
        app.window.update()
        assert "Canvas is unreachable" in app.window.status_label.cget("text")

        app.add_manual_assignment("Worksheet 4", "Chemistry", None)
        app.window.update()

        status = app.window.status_label.cget("text")
        assert "Canvas is unreachable" in status
        assert "Last updated" not in status
        # The manual assignment still shows up, error banner or not.
        assert "Worksheet 4" in [a["name"] for a in app.window._cached_assignments]
    finally:
        app.window.destroy()
