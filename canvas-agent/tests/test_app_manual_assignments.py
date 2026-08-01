from app import CanvasAgentApp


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
