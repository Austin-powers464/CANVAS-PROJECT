"""Collapsible left-hand navigation sidebar, replacing the old segmented-
button tab strip. Owns only the nav chrome (icons, labels, the
expand/collapse toggle, and which item is highlighted) -- which section is
active and what gets rendered for it stays MainWindow's responsibility, via
the `on_select` callback.
"""

from typing import Callable

import customtkinter as ctk

_EXPANDED_WIDTH = 172
_COLLAPSED_WIDTH = 56

# Buttons sitting directly on the sidebar's frame background (i.e. every
# state except "selected") need an explicit adaptive text color -- CTkButton's
# own default text color is a near-white meant to sit on a colored fg_color,
# and is unreadable on the frame background in light mode.
_ITEM_TEXT_COLOR = ("gray10", "#DCE4EE")
_ITEM_HOVER_COLOR = ("gray78", "gray26")


class _Tooltip:
    """A small hover popup showing a section name, shown only while the
    sidebar is collapsed (i.e. while its label isn't already visible)."""

    def __init__(self, widget: ctk.CTkBaseClass, text: str):
        self._widget = widget
        self._text = text
        self._enabled = False
        self._popup: ctk.CTkToplevel | None = None
        widget.bind("<Enter>", self._on_enter, add="+")
        widget.bind("<Leave>", self._on_leave, add="+")
        widget.bind("<Destroy>", lambda _e: self._hide(), add="+")

    def set_enabled(self, enabled: bool) -> None:
        self._enabled = enabled
        if not enabled:
            self._hide()

    def _on_enter(self, _event) -> None:
        if not self._enabled or self._popup is not None:
            return
        x = self._widget.winfo_rootx() + self._widget.winfo_width() + 10
        y = self._widget.winfo_rooty() + self._widget.winfo_height() // 2 - 12
        popup = ctk.CTkToplevel(self._widget)
        popup.overrideredirect(True)
        popup.attributes("-topmost", True)
        popup.geometry(f"+{x}+{y}")
        ctk.CTkLabel(
            popup,
            text=self._text,
            fg_color=("gray20", "gray20"),
            text_color="white",
            corner_radius=6,
            font=ctk.CTkFont(size=11),
            padx=8,
            pady=4,
        ).pack()
        self._popup = popup

    def _on_leave(self, _event) -> None:
        self._hide()

    def _hide(self) -> None:
        if self._popup is not None:
            self._popup.destroy()
            self._popup = None


class Sidebar(ctk.CTkFrame):
    def __init__(
        self,
        master,
        items: list[tuple[str, str, str]],
        on_select: Callable[[str], None],
        initial: str = "",
        actions: list[tuple[str, str, str, Callable[[], None]]] | None = None,
        **kwargs,
    ):
        """`items` is a list of (key, icon, label) tuples for the navigable
        sections; `on_select` is called with the clicked item's key, and the
        caller decides whether/how to update `set_active` in response (see
        MainWindow._handle_tab_change).

        `actions` is an optional list of (key, icon, label, command) tuples
        for one-off action buttons (Settings, Add assignment, ...) pinned to
        the bottom of the sidebar. Unlike nav items they have no selected
        state -- clicking one just runs its command."""
        super().__init__(
            master,
            width=_EXPANDED_WIDTH,
            corner_radius=12,
            border_width=1,
            border_color=("gray78", "gray24"),
            **kwargs,
        )
        self.pack_propagate(False)

        self._items = items
        self._actions = actions or []
        self._on_select = on_select
        self._active_key = initial or (items[0][0] if items else "")
        self._collapsed = False
        self._buttons: dict[str, ctk.CTkButton] = {}
        self._tooltips: dict[str, _Tooltip] = {}
        self._action_buttons: dict[str, ctk.CTkButton] = {}
        self._action_tooltips: dict[str, _Tooltip] = {}

        self._build_toggle()
        self._build_actions()
        self._build_items()
        self._apply_selection()

    # ---- construction ---------------------------------------------------

    def _build_toggle(self) -> None:
        self._toggle_button = ctk.CTkButton(
            self,
            text="☰",  # hamburger icon
            width=32,
            height=32,
            corner_radius=8,
            fg_color="transparent",
            hover_color=_ITEM_HOVER_COLOR,
            text_color=_ITEM_TEXT_COLOR,
            font=ctk.CTkFont(size=14),
            command=self.toggle_collapsed,
        )
        self._toggle_button.pack(anchor="w", padx=8, pady=(10, 8))

    def _build_items(self) -> None:
        for key, icon, label in self._items:
            btn = self._make_button(icon, label, command=lambda k=key: self._on_select(k))
            btn.pack(fill="x", padx=8, pady=2)
            self._buttons[key] = btn
            self._tooltips[key] = _Tooltip(btn, label)

    def _build_actions(self) -> None:
        if not self._actions:
            return
        # Packed bottom-up, so build in reverse to end with the first action
        # closest to the nav items -- the usual Win11 nav-rail arrangement
        # (sections on top, utility actions pinned to the bottom).
        for key, icon, label, command in reversed(self._actions):
            btn = self._make_button(icon, label, command=command)
            btn.pack(side="bottom", fill="x", padx=8, pady=2)
            self._action_buttons[key] = btn
            self._action_tooltips[key] = _Tooltip(btn, label)

    def _make_button(self, icon: str, label: str, command: Callable[[], None]) -> ctk.CTkButton:
        return ctk.CTkButton(
            self,
            text=self._item_text(icon, label),
            anchor="w",
            corner_radius=8,
            height=36,
            font=ctk.CTkFont(size=13),
            fg_color="transparent",
            hover_color=_ITEM_HOVER_COLOR,
            text_color=_ITEM_TEXT_COLOR,
            command=command,
        )

    def _item_text(self, icon: str, label: str) -> str:
        return icon if self._collapsed else f"{icon}   {label}"

    # ---- public API -------------------------------------------------------

    def action_button(self, key: str) -> ctk.CTkButton:
        """The underlying CTkButton for an action item, e.g. so the caller
        can keep its usual `window.settings_button` attribute working."""
        return self._action_buttons[key]

    def set_active(self, key: str) -> None:
        if key not in self._buttons:
            return
        self._active_key = key
        self._apply_selection()

    def toggle_collapsed(self) -> None:
        self.set_collapsed(not self._collapsed)

    def set_collapsed(self, collapsed: bool) -> None:
        self._collapsed = collapsed
        self.configure(width=_COLLAPSED_WIDTH if collapsed else _EXPANDED_WIDTH)
        for key, icon, label in self._items:
            self._buttons[key].configure(
                text=self._item_text(icon, label),
                anchor="center" if collapsed else "w",
            )
            self._tooltips[key].set_enabled(collapsed)
        for key, icon, label, _command in self._actions:
            self._action_buttons[key].configure(
                text=self._item_text(icon, label),
                anchor="center" if collapsed else "w",
            )
            self._action_tooltips[key].set_enabled(collapsed)

    # ---- internals ----------------------------------------------------

    def _apply_selection(self) -> None:
        for key, btn in self._buttons.items():
            if key == self._active_key:
                # Leave fg_color/text_color at CTkButton defaults, which are
                # already the theme's accent color -- keeps the highlight in
                # sync with the app's color theme automatically.
                btn.configure(fg_color=ctk.ThemeManager.theme["CTkButton"]["fg_color"], text_color=ctk.ThemeManager.theme["CTkButton"]["text_color"])
            else:
                btn.configure(fg_color="transparent", text_color=_ITEM_TEXT_COLOR)
            btn.configure(hover_color=_ITEM_HOVER_COLOR)
