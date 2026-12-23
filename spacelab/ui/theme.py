"""Cosmic Blue palette and GTK3 CSS matching the Lenovo Yoga 83QR Xfce theme.

Colors mirror `host/theme/gtk.css` and `host/theme/xfce4/terminalrc` from
`Its-Mr-Y/sgl-yoga-83qr` so every Space Lab window blends seamlessly with the
floating panels and Cosmic window borders.
"""
from __future__ import annotations

from typing import Dict, Tuple

RGB = Tuple[float, float, float]

HEX: Dict[str, str] = {
    "space_deep": "#070d1e",
    "bg_dark": "#0b1226",
    "bg_window": "#0f1730",
    "bg_panel": "#121b38",
    "bg_elevated": "#18244a",
    "border": "#223059",
    "border_hi": "#3a5599",
    "accent": "#4f86f7",
    "accent_hi": "#7eb3ff",
    "accent_dim": "#2c4480",
    "text": "#dbe6ff",
    "text_muted": "#7f93c4",
    "mint": "#4fe3c1",
    "amber": "#ff9f43",
    "coral": "#f26d6d",
    "violet": "#a98bff",
    "green": "#5cd68d",
    "gold": "#ffd166",
}


def _hex_to_rgb(h: str) -> RGB:
    h = h.lstrip("#")
    return (int(h[0:2], 16) / 255.0, int(h[2:4], 16) / 255.0, int(h[4:6], 16) / 255.0)


COLORS: Dict[str, RGB] = {k: _hex_to_rgb(v) for k, v in HEX.items()}

COSMIC_CSS = b"""
window, dialog, .background {
    background-color: #0f1730;
    color: #dbe6ff;
}
.cosmic-sidebar {
    background-color: #121b38;
    border-left: 1px solid #223059;
    padding: 10px;
}
.cosmic-card {
    background-color: #121b38;
    border: 1px solid #223059;
    border-radius: 8px;
    padding: 10px;
}
.cosmic-title {
    font-weight: bold;
    font-size: 15px;
    color: #dbe6ff;
}
.cosmic-subtitle {
    color: #7f93c4;
    font-size: 11px;
}
.cosmic-section {
    font-weight: bold;
    color: #7eb3ff;
    font-size: 12px;
    margin-top: 6px;
}
.cosmic-mono {
    font-family: "JetBrains Mono", "DejaVu Sans Mono", monospace;
    font-size: 11px;
    color: #dbe6ff;
}
button {
    background-image: none;
    background-color: #18244a;
    color: #dbe6ff;
    border: 1px solid #2b3d6e;
    border-radius: 6px;
    padding: 5px 10px;
}
button:hover {
    background-color: #233568;
    border-color: #4f86f7;
}
button.suggested-action, button.cosmic-primary {
    background-color: #3d6fd8;
    border-color: #4f86f7;
    color: #ffffff;
    font-weight: bold;
}
button.suggested-action:hover, button.cosmic-primary:hover {
    background-color: #4f86f7;
}
button.cosmic-danger {
    background-color: #5c2230;
    border-color: #f26d6d;
    color: #ffdce0;
}
entry, textview, textview text, combobox button {
    background-color: #0b1226;
    color: #dbe6ff;
    border: 1px solid #223059;
    border-radius: 5px;
}
scale trough {
    background-color: #0b1226;
    border: 1px solid #223059;
    min-height: 6px;
    border-radius: 3px;
}
scale highlight {
    background-color: #4f86f7;
    border-radius: 3px;
}
notebook header {
    background-color: #121b38;
    border-bottom: 1px solid #223059;
}
notebook tab {
    padding: 6px 12px;
    color: #7f93c4;
}
notebook tab:checked {
    color: #ffffff;
    border-bottom: 2px solid #4f86f7;
}
"""

_CSS_INSTALLED = False


def require_gtk():
    """Import and return (Gtk, Gdk, GLib, cairo) with a helpful error if missing."""
    import cairo  # type: ignore
    import gi  # type: ignore

    gi.require_version("Gtk", "3.0")
    gi.require_version("Gdk", "3.0")
    from gi.repository import Gdk, GLib, Gtk  # type: ignore

    return Gtk, Gdk, GLib, cairo


def apply_cosmic_theme() -> None:
    """Apply Cosmic Blue GTK3 CSS globally once per process."""
    global _CSS_INSTALLED
    if _CSS_INSTALLED:
        return
    Gtk, Gdk, _, _ = require_gtk()
    screen = Gdk.Screen.get_default()
    if screen is None:
        return
    provider = Gtk.CssProvider()
    provider.load_from_data(COSMIC_CSS)
    Gtk.StyleContext.add_provider_for_screen(
        screen, provider, Gtk.STYLE_PROVIDER_PRIORITY_APPLICATION
    )
    _CSS_INSTALLED = True
