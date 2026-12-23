"""Reusable zero-GPU Cairo drawing primitives & pan/zoom space canvas.

All rendering uses pure CPU-side anti-aliased Cairo vector drawing so every
simulator runs smoothly under Xorg `AccelMethod "none"` on the Yoga 83QR.
"""
from __future__ import annotations

import math
import random
from typing import List, Sequence, Tuple

from spacelab.core.vec import Vec2
from spacelab.ui.theme import COLORS

RGB = Tuple[float, float, float]


def generate_starfield(count: int = 160, seed: int = 83) -> List[Tuple[float, float, float, float]]:
    """Precompute normalized star positions (nx, ny, radius, alpha) once."""
    rng = random.Random(seed)
    stars = []
    for _ in range(count):
        stars.append(
            (
                rng.random(),
                rng.random(),
                rng.choice((0.7, 0.9, 1.1, 1.5)),
                rng.uniform(0.22, 0.85),
            )
        )
    return stars


def draw_space_background(
    ctx, width: float, height: float, stars: Sequence[Tuple[float, float, float, float]]
) -> None:
    """Deep Cosmic Blue space backdrop with subtle gradient and crisp starfield."""
    import cairo  # type: ignore

    grad = cairo.LinearGradient(0, 0, width * 0.4, height)
    grad.add_color_stop_rgb(0.0, 0.024, 0.038, 0.095)
    grad.add_color_stop_rgb(0.65, 0.040, 0.068, 0.160)
    grad.add_color_stop_rgb(1.0, 0.062, 0.105, 0.235)
    ctx.set_source(grad)
    ctx.rectangle(0, 0, width, height)
    ctx.fill()

    for nx, ny, r, a in stars:
        ctx.set_source_rgba(0.82, 0.89, 1.0, a)
        ctx.arc(nx * width, ny * height, r, 0, 2.0 * math.pi)
        ctx.fill()


def draw_grid(
    ctx, width: float, height: float, cx: float, cy: float, spacing_px: float = 60.0
) -> None:
    """Subtle coordinate reference grid centered on (cx, cy)."""
    if spacing_px < 12.0:
        return
    ctx.save()
    ctx.set_line_width(1.0)
    ctx.set_source_rgba(0.31, 0.52, 0.97, 0.09)

    x = cx % spacing_px
    while x < width:
        ctx.move_to(x, 0)
        ctx.line_to(x, height)
        x += spacing_px
    y = cy % spacing_px
    while y < height:
        ctx.move_to(0, y)
        ctx.line_to(width, y)
        y += spacing_px
    ctx.stroke()

    # Principal axes
    ctx.set_source_rgba(0.49, 0.70, 1.0, 0.18)
    ctx.move_to(0, cy)
    ctx.line_to(width, cy)
    ctx.move_to(cx, 0)
    ctx.line_to(cx, height)
    ctx.stroke()
    ctx.restore()


def draw_planet(
    ctx,
    x: float,
    y: float,
    radius_px: float,
    color: RGB,
    atmosphere: bool = True,
    label: str = "",
) -> None:
    """Draw a glowing celestial body with optional atmosphere halo."""
    import cairo  # type: ignore

    ctx.save()
    r = max(3.0, radius_px)
    if atmosphere:
        halo = cairo.RadialGradient(x, y, r * 0.85, x, y, r * 1.38)
        halo.add_color_stop_rgba(0.0, color[0], color[1], color[2], 0.36)
        halo.add_color_stop_rgba(1.0, color[0], color[1], color[2], 0.0)
        ctx.set_source(halo)
        ctx.arc(x, y, r * 1.38, 0, 2.0 * math.pi)
        ctx.fill()

    body_grad = cairo.RadialGradient(x - r * 0.28, y - r * 0.28, r * 0.1, x, y, r)
    body_grad.add_color_stop_rgb(0.0, min(1.0, color[0] + 0.22), min(1.0, color[1] + 0.22), min(1.0, color[2] + 0.22))
    body_grad.add_color_stop_rgb(0.75, color[0], color[1], color[2])
    body_grad.add_color_stop_rgb(1.0, color[0] * 0.38, color[1] * 0.38, color[2] * 0.45)
    ctx.set_source(body_grad)
    ctx.arc(x, y, r, 0, 2.0 * math.pi)
    ctx.fill()

    ctx.set_source_rgba(min(1.0, color[0] + 0.3), min(1.0, color[1] + 0.3), 1.0, 0.55)
    ctx.set_line_width(1.2)
    ctx.arc(x, y, r, 0, 2.0 * math.pi)
    ctx.stroke()

    if label:
        ctx.select_font_face("DejaVu Sans", cairo.FONT_SLANT_NORMAL, cairo.FONT_WEIGHT_BOLD)
        ctx.set_font_size(11.0)
        ctx.set_source_rgba(*COLORS["text"], 0.85)
        ctx.move_to(x + r + 6, y + 4)
        ctx.show_text(label)
    ctx.restore()


def draw_arrow(
    ctx,
    x0: float,
    y0: float,
    x1: float,
    y1: float,
    color: RGB,
    width: float = 2.2,
    head_len: float = 9.0,
    label: str = "",
    alpha: float = 0.95,
) -> None:
    """Draw an anti-aliased physics vector arrow with optional text label."""
    import cairo  # type: ignore

    dx = x1 - x0
    dy = y1 - y0
    length = math.hypot(dx, dy)
    if length < 2.0:
        return
    ang = math.atan2(dy, dx)
    ctx.save()
    ctx.set_source_rgba(color[0], color[1], color[2], alpha)
    ctx.set_line_width(width)
    ctx.set_line_cap(cairo.LINE_CAP_ROUND)
    ctx.move_to(x0, y0)
    ctx.line_to(x1, y1)
    ctx.stroke()

    hl = min(head_len, length * 0.45)
    a1 = ang + math.pi * 0.82
    a2 = ang - math.pi * 0.82
    ctx.move_to(x1, y1)
    ctx.line_to(x1 + hl * math.cos(a1), y1 + hl * math.sin(a1))
    ctx.line_to(x1 + hl * math.cos(a2), y1 + hl * math.sin(a2))
    ctx.close_path()
    ctx.fill()

    if label:
        ctx.select_font_face("DejaVu Sans Mono", cairo.FONT_SLANT_NORMAL, cairo.FONT_WEIGHT_BOLD)
        ctx.set_font_size(10.5)
        ctx.move_to(x1 + 6, y1 - 4)
        ctx.show_text(label)
    ctx.restore()


def draw_hud_box(
    ctx,
    x: float,
    y: float,
    lines: Sequence[Tuple[str, RGB]],
    title: str = "",
    min_width: float = 210.0,
) -> None:
    """Translucent Cosmic Blue HUD telemetry overlay card."""
    import cairo  # type: ignore

    ctx.save()
    ctx.select_font_face("DejaVu Sans Mono", cairo.FONT_SLANT_NORMAL, cairo.FONT_WEIGHT_NORMAL)
    ctx.set_font_size(11.0)

    line_h = 16.0
    pad = 10.0
    max_w = min_width
    for text, _ in lines:
        ext = ctx.text_extents(text)
        max_w = max(max_w, ext.width + pad * 2.2)
    if title:
        ext = ctx.text_extents(title)
        max_w = max(max_w, ext.width + pad * 2.4)

    box_h = pad * 2 + len(lines) * line_h + (20.0 if title else 0.0)

    # Rounded rectangle
    r = 7.0
    ctx.new_sub_path()
    ctx.arc(x + max_w - r, y + r, r, -math.pi / 2, 0)
    ctx.arc(x + max_w - r, y + box_h - r, r, 0, math.pi / 2)
    ctx.arc(x + r, y + box_h - r, r, math.pi / 2, math.pi)
    ctx.arc(x + r, y + r, r, math.pi, 3 * math.pi / 2)
    ctx.close_path()

    ctx.set_source_rgba(0.055, 0.088, 0.195, 0.82)
    ctx.fill_preserve()
    ctx.set_source_rgba(0.31, 0.52, 0.97, 0.42)
    ctx.set_line_width(1.2)
    ctx.stroke()

    cur_y = y + pad + 11.0
    if title:
        ctx.select_font_face("DejaVu Sans", cairo.FONT_SLANT_NORMAL, cairo.FONT_WEIGHT_BOLD)
        ctx.set_font_size(11.5)
        ctx.set_source_rgba(*COLORS["accent_hi"], 0.95)
        ctx.move_to(x + pad, cur_y)
        ctx.show_text(title)
        cur_y += 20.0
        ctx.select_font_face("DejaVu Sans Mono", cairo.FONT_SLANT_NORMAL, cairo.FONT_WEIGHT_NORMAL)
        ctx.set_font_size(11.0)

    for text, color in lines:
        ctx.set_source_rgba(color[0], color[1], color[2], 0.95)
        ctx.move_to(x + pad, cur_y)
        ctx.show_text(text)
        cur_y += line_h
    ctx.restore()


def draw_sparkline(
    ctx,
    x: float,
    y: float,
    w: float,
    h: float,
    values: Sequence[float],
    color: RGB,
    title: str = "",
) -> None:
    """Compact live telemetry strip chart rendered directly on Cairo."""
    import cairo  # type: ignore

    ctx.save()
    ctx.set_source_rgba(0.043, 0.071, 0.15, 0.85)
    ctx.rectangle(x, y, w, h)
    ctx.fill()
    ctx.set_source_rgba(0.22, 0.33, 0.58, 0.6)
    ctx.set_line_width(1.0)
    ctx.rectangle(x, y, w, h)
    ctx.stroke()

    if title:
        ctx.select_font_face("DejaVu Sans Mono", cairo.FONT_SLANT_NORMAL, cairo.FONT_WEIGHT_BOLD)
        ctx.set_font_size(9.5)
        ctx.set_source_rgba(*COLORS["text_muted"], 0.9)
        ctx.move_to(x + 6, y + 12)
        ctx.show_text(title)

    if len(values) >= 2:
        vmin = min(values)
        vmax = max(values)
        span = vmax - vmin if abs(vmax - vmin) > 1e-12 else 1.0
        ctx.set_source_rgba(*color, 0.95)
        ctx.set_line_width(1.6)
        top_pad = 16.0 if title else 5.0
        plot_h = max(4.0, h - top_pad - 5.0)
        for i, v in enumerate(values):
            px = x + 4.0 + (w - 8.0) * i / (len(values) - 1)
            py = y + top_pad + plot_h * (1.0 - (v - vmin) / span)
            if i == 0:
                ctx.move_to(px, py)
            else:
                ctx.line_to(px, py)
        ctx.stroke()
    ctx.restore()


class Viewport2D:
    """World <-> screen coordinate transform with Y-up physics coordinates."""

    def __init__(self, center: Vec2 = Vec2(), scale_px_per_unit: float = 1.0) -> None:
        self.center = center
        self.scale = scale_px_per_unit

    def world_to_screen(self, pt: Vec2, width: float, height: float) -> Tuple[float, float]:
        sx = width * 0.5 + (pt.x - self.center.x) * self.scale
        sy = height * 0.5 - (pt.y - self.center.y) * self.scale
        return sx, sy

    def screen_to_world(self, sx: float, sy: float, width: float, height: float) -> Vec2:
        wx = self.center.x + (sx - width * 0.5) / self.scale
        wy = self.center.y - (sy - height * 0.5) / self.scale
        return Vec2(wx, wy)
