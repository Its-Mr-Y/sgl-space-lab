"""Terminal Unicode Braille plotting engine and Cosmic Blue ANSI/curses helpers."""
from __future__ import annotations

from typing import List, Sequence

# Unicode Braille 2x4 dot bitmasks:
#   (0,0)=0x01  (1,0)=0x08
#   (0,1)=0x02  (1,1)=0x10
#   (0,2)=0x04  (1,2)=0x20
#   (0,3)=0x40  (1,3)=0x80
_DOT_BITS = (
    (0x01, 0x08),
    (0x02, 0x10),
    (0x04, 0x20),
    (0x40, 0x80),
)


class BrailleCanvas:
    """High-resolution sub-character plotting grid (2x4 pixels per terminal cell)."""

    def __init__(self, char_width: int, char_height: int) -> None:
        self.cw = max(4, char_width)
        self.ch = max(2, char_height)
        self.px_w = self.cw * 2
        self.px_h = self.ch * 4
        self._cells = [[0] * self.cw for _ in range(self.ch)]

    def clear(self) -> None:
        for row in self._cells:
            for i in range(self.cw):
                row[i] = 0

    def set_pixel(self, x: int, y: int) -> None:
        if 0 <= x < self.px_w and 0 <= y < self.px_h:
            cx, dx = divmod(x, 2)
            cy, dy = divmod(y, 4)
            self._cells[cy][cx] |= _DOT_BITS[dy][dx]

    def draw_line(self, x0: int, y0: int, x1: int, y1: int) -> None:
        """Bresenham line rasterizer on the Braille subpixel grid."""
        dx = abs(x1 - x0)
        dy = -abs(y1 - y0)
        sx = 1 if x0 < x1 else -1
        sy = 1 if y0 < y1 else -1
        err = dx + dy
        x, y = x0, y0
        while True:
            self.set_pixel(x, y)
            if x == x1 and y == y1:
                break
            e2 = 2 * err
            if e2 >= dy:
                err += dy
                x += sx
            if e2 <= dx:
                err += dx
                y += sy

    def draw_circle(self, cx: int, cy: int, radius: int, filled: bool = False) -> None:
        if radius <= 0:
            self.set_pixel(cx, cy)
            return
        if filled:
            r2 = radius * radius
            for dy in range(-radius, radius + 1):
                for dx in range(-radius, radius + 1):
                    if dx * dx + dy * dy <= r2:
                        self.set_pixel(cx + dx, cy + dy)
        else:
            x, y = radius, 0
            err = 1 - radius
            while x >= y:
                for px, py in (
                    (cx + x, cy + y), (cx + y, cy + x), (cx - y, cy + x), (cx - x, cy + y),
                    (cx - x, cy - y), (cx - y, cy - x), (cx + y, cy - x), (cx + x, cy - y),
                ):
                    self.set_pixel(px, py)
                y += 1
                if err < 0:
                    err += 2 * y + 1
                else:
                    x -= 1
                    err += 2 * (y - x + 1)

    def render_lines(self) -> List[str]:
        return ["".join(chr(0x2800 | bits) for bits in row) for row in self._cells]


def render_braille_sparkline(values: Sequence[float], char_width: int = 44, char_height: int = 5) -> List[str]:
    """Render a scalar time series into a multi-row Braille strip chart."""
    canvas = BrailleCanvas(char_width, char_height)
    if len(values) < 2:
        return canvas.render_lines()
    vmin = min(values)
    vmax = max(values)
    span = (vmax - vmin) if abs(vmax - vmin) > 1e-12 else 1.0
    prev_x, prev_y = 0, 0
    n = len(values)
    for i, v in enumerate(values):
        x = int(round((canvas.px_w - 1) * i / (n - 1)))
        y = int(round((canvas.px_h - 1) * (1.0 - (v - vmin) / span)))
        if i > 0:
            canvas.draw_line(prev_x, prev_y, x, y)
        else:
            canvas.set_pixel(x, y)
        prev_x, prev_y = x, y
    return canvas.render_lines()


def progress_bar(frac: float, width: int = 20) -> str:
    """Crisp Unicode block meter for terminal dashboards."""
    f = max(0.0, min(1.0, frac))
    filled = int(round(f * width))
    return "█" * filled + "░" * (width - filled)
