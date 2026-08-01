import customtkinter as ctk

from ui.recommendation_card import RecommendationCard


def _root():
    root = ctk.CTk()
    root.withdraw()
    return root


def _recommendation(next_step=None, html_url="https://canvas.example.edu/x"):
    return {
        "assignment": {
            "name": "AP Physics Lab Report",
            "due_at": "2026-08-05T23:59:00Z",
            "html_url": html_url,
        },
        "estimate_low": 60,
        "estimate_high": 90,
        "why": "This is your highest-priority upcoming assignment.",
        "next_step": next_step,
    }


def test_renders_core_fields_and_view_button():
    root = _root()
    try:
        card = RecommendationCard(root, _recommendation())
        card.update_idletasks()

        texts = []
        for w in card.winfo_children():
            try:
                texts.append(w.cget("text"))
            except:
                pass
        assert any("AP Physics Lab Report" in t for t in texts)
        assert any("60" in t and "90" in t for t in texts)
        assert any("highest-priority" in t for t in texts)
        assert any(t == "View Assignment" for t in texts)
    finally:
        root.destroy()


def test_hides_next_step_when_none():
    root = _root()
    try:
        card = RecommendationCard(root, _recommendation(next_step=None))
        card.update_idletasks()

        texts = []
        for w in card.winfo_children():
            try:
                texts.append(w.cget("text"))
            except:
                pass
        assert not any("Next step" in t for t in texts)
    finally:
        root.destroy()


def test_shows_next_step_when_present():
    root = _root()
    try:
        card = RecommendationCard(root, _recommendation(next_step="Spend the next 30 minutes on an outline."))
        card.update_idletasks()

        texts = []
        for w in card.winfo_children():
            try:
                texts.append(w.cget("text"))
            except:
                pass
        assert any("Next step" in t and "outline" in t for t in texts)
    finally:
        root.destroy()


def test_hides_view_button_when_no_html_url():
    root = _root()
    try:
        card = RecommendationCard(root, _recommendation(html_url=None))
        card.update_idletasks()

        texts = []
        for w in card.winfo_children():
            try:
                texts.append(w.cget("text"))
            except:
                pass
        assert not any(t == "View Assignment" for t in texts)
    finally:
        root.destroy()
