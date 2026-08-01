from app import CanvasAgentApp


def test_refresh_once_populates_grades_tab(db):
    app = CanvasAgentApp()
    try:
        app._refresh_once()
        app.window.update()

        assert len(app.window._cached_course_grades) == 3
        assert len(app.window._cached_assignment_grades) >= 1
    finally:
        app.window.destroy()
