"""Pure-terminal Unicode Braille Orbital Sandbox (`./space-lab ascii-orbit`).

Runs anywhere — over SSH, on tty2, or inside xfce4-terminal — with zero X11
or GTK dependencies. Uses the exact same OrbitalLabState physics engine!
"""
from __future__ import annotations

import curses
import math

from spacelab.core.orbital import sample_orbit_points
from spacelab.core.vec import Vec2
from spacelab.sims.orbital_lab import OrbitalLabState
from spacelab.tui import BrailleCanvas


def render_orbit_braille(state: OrbitalLabState, char_w: int = 62, char_h: int = 20) -> str:
    """Render current orbital state + predicted conic onto a Braille canvas."""
    canvas = BrailleCanvas(char_w, char_h)
    cx = canvas.px_w // 2
    cy = canvas.px_h // 2

    el = state.elements()
    max_r = max(state.r.mag() * 1.35, state.body.radius * 2.5)
    if el.apoapsis is not None and math.isfinite(el.apoapsis):
        max_r = max(max_r, min(el.apoapsis * 1.15, state.body.radius * 8.0))
    scale = min(canvas.px_w * 0.44, canvas.px_h * 0.44) / max_r

    def w2p(p: Vec2) -> tuple:
        return int(round(cx + p.x * scale)), int(round(cy - p.y * scale))

    # Draw central planet
    pr = max(3, int(round(state.body.radius * scale)))
    canvas.draw_circle(cx, cy, pr, filled=True)

    # Draw analytical orbit
    pts = sample_orbit_points(el, num_points=120)
    for i in range(1, len(pts)):
        x0, y0 = w2p(pts[i - 1])
        x1, y1 = w2p(pts[i])
        canvas.draw_line(x0, y0, x1, y1)

    # Draw spacecraft as small hollow marker
    sx, sy = w2p(state.r)
    canvas.draw_circle(sx, sy, 2, filled=False)

    t = state.telemetry()
    ap_str = f"{t['apoapsis_km']:.0f} km" if t["apoapsis_km"] >= 0 else "ESCAPE"
    header = (
        f"SGL BRAILLE ORBIT [{t['body']}]  {t['orbit_type'].upper()}  "
        f"Alt={t['altitude_km']:.0f}km  |v|={t['speed_mps']:.0f}m/s  "
        f"Pe={t['periapsis_km']:.0f}km  Ap={ap_str}  "
        f"Method={t['integrator']}  dE={t['energy_drift_pct']:.4f}%"
    )
    footer = "[w] Prograde +250m/s  [s] Retro -250m/s  [h/j] Hohmann 1/2  [e] Euler/Verlet  [r] Reset  [q] Quit"
    return "\n".join([header, *canvas.render_lines(), footer])


def _ascii_orbit_main(stdscr) -> int:
    curses.curs_set(0)
    stdscr.nodelay(True)
    stdscr.timeout(50)
    state = OrbitalLabState("earth")

    while True:
        state.step_frame()
        stdscr.erase()
        h, w = stdscr.getmaxyx()
        cw = max(24, min(78, w - 2))
        ch = max(10, min(28, h - 4))
        frame = render_orbit_braille(state, char_w=cw, char_h=ch)
        for idx, line in enumerate(frame.splitlines()):
            if idx >= h:
                break
            try:
                stdscr.addstr(idx, 1, line[: max(0, w - 2)])
            except curses.error:
                pass
        stdscr.refresh()

        ch_in = stdscr.getch()
        if ch_in in (ord("q"), ord("Q"), 3, 27):
            break
        elif ch_in == ord("w"):
            state.apply_burn("prograde", 250.0)
        elif ch_in == ord("s"):
            state.apply_burn("retrograde", 250.0)
        elif ch_in == ord("h") and state.hohmann:
            state.apply_burn("prograde", state.hohmann.dv1)
        elif ch_in == ord("j") and state.hohmann:
            state.apply_burn("prograde", state.hohmann.dv2)
        elif ch_in == ord("e"):
            state.integrator = "euler" if state.integrator != "euler" else "verlet"
        elif ch_in == ord(" "):
            state.paused = not state.paused
        elif ch_in == ord("r"):
            state.reset("earth")
    return 0


def run_ascii_orbit(snapshot: bool = False) -> int:
    if snapshot:
        state = OrbitalLabState("earth")
        state.apply_burn("prograde", 650.0)
        for _ in range(12):
            state.step_frame()
        print(render_orbit_braille(state, char_w=60, char_h=18))
        return 0
    try:
        return curses.wrapper(_ascii_orbit_main)
    except KeyboardInterrupt:
        return 0
