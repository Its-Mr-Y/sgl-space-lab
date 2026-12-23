"""Simulator 3: N-Body Gravity, Lagrange Points & Slingshot Sandbox (GTK3 + Cairo).

Presets:
  1. figure8    - Famous Chenciner-Montgomery 3-body figure-8 choreography
  2. lagrange   - Planet + Moon + Trojan asteroids at L4 & L5 Lagrange points
  3. slingshot  - Gravity-assist flyby around a moving giant planet
  4. solar      - Inner Solar System (Sun + Mercury/Venus/Earth/Mars)
  5. binary     - Twin binary stars with a circumbinary planet

Click and drag anywhere on the canvas to sling-launch new bodies!
Automatically accelerates with C11 `libspacelab.so` when compiled.
"""
from __future__ import annotations

import math
from collections import deque
from typing import Deque, List, Optional, Tuple

from spacelab.bus.client import BusClient
from spacelab.core.c_bridge import has_c_kernels, nbody_verlet_steps_fast
from spacelab.core.integrators import NBody, nbody_angular_momentum, nbody_energy, step_nbody_verlet
from spacelab.core.vec import Vec2
from spacelab.ui.canvas import (
    Viewport2D,
    draw_arrow,
    draw_hud_box,
    draw_planet,
    draw_space_background,
    draw_sparkline,
    generate_starfield,
)
from spacelab.ui.theme import COLORS, apply_cosmic_theme, require_gtk


class NBodySandboxState:
    """Testable N-Body simulation state supporting 5 astrophysical presets."""

    def __init__(self, preset: str = "lagrange") -> None:
        self.stars = generate_starfield(190, seed=314)
        self.viewport = Viewport2D()
        self.paused = False
        self.backend = "c11" if has_c_kernels() else "python"
        self.drag_start: Optional[Tuple[float, float]] = None
        self.drag_curr: Optional[Tuple[float, float]] = None
        self.spawn_mass = 0.05
        self.load_preset(preset)

    def load_preset(self, preset: str) -> None:
        self.preset = preset
        self.time = 0.0
        self.g_const = 1.0
        self.softening = 0.03
        self.dt = 0.008
        self.substeps = 4
        self.bodies: List[NBody] = []
        self.probe_speed_hist: Deque[float] = deque(maxlen=150)

        if preset == "figure8":
            # Chenciner & Montgomery (2000) exact initial conditions (G=1, m=1)
            x0, y0 = 0.97000436, -0.24308753
            vx3, vy3 = -0.93240737, -0.86473146
            self.softening = 0.0
            self.dt = 0.004
            self.substeps = 6
            self.bodies = [
                NBody("Star A", 1.0, Vec2(x0, y0), Vec2(-0.5 * vx3, -0.5 * vy3), 10.0, COLORS["accent_hi"]),
                NBody("Star B", 1.0, Vec2(-x0, -y0), Vec2(-0.5 * vx3, -0.5 * vy3), 10.0, COLORS["mint"]),
                NBody("Star C", 1.0, Vec2(0.0, 0.0), Vec2(vx3, vy3), 10.0, COLORS["amber"]),
            ]
            self.viewport = Viewport2D(Vec2(0.0, 0.0), scale_px_per_unit=200.0)

        elif preset == "lagrange":
            # Two-body primary + secondary + Trojan probes at L4 (+60 deg) and L5 (-60 deg)
            m1, m2 = 100.0, 1.2
            r = 10.0
            m_tot = m1 + m2
            r1 = -r * (m2 / m_tot)
            r2 = r * (m1 / m_tot)
            omega = math.sqrt(self.g_const * m_tot / (r ** 3))
            self.softening = 0.05
            self.dt = 0.012
            self.substeps = 4
            # L4 and L5 form equilateral triangles with M1 and M2
            l4 = Vec2(r1 + r * math.cos(math.pi / 3.0), r * math.sin(math.pi / 3.0))
            l5 = Vec2(r1 + r * math.cos(-math.pi / 3.0), r * math.sin(-math.pi / 3.0))
            v_l4 = Vec2(-omega * l4.y, omega * l4.x)
            v_l5 = Vec2(-omega * l5.y, omega * l5.x)
            self.bodies = [
                NBody("Planet", m1, Vec2(r1, 0.0), Vec2(0.0, omega * r1), 18.0, COLORS["accent"]),
                NBody("Moon", m2, Vec2(r2, 0.0), Vec2(0.0, omega * r2), 8.0, COLORS["text"]),
                NBody("L4-Trojan", 1e-4, l4, v_l4, 4.5, COLORS["mint"]),
                NBody("L5-Trojan", 1e-4, l5, v_l5, 4.5, COLORS["amber"]),
            ]
            self.viewport = Viewport2D(Vec2(0.0, 0.0), scale_px_per_unit=20.0)

        elif preset == "slingshot":
            # Sun + Giant Planet moving counter-clockwise + Probe executing trailing flyby!
            m_sun = 400.0
            m_jup = 16.0
            r_jup = 13.0
            v_jup = math.sqrt(m_sun / r_jup)
            self.softening = 0.12
            self.dt = 0.006
            self.substeps = 5
            self.bodies = [
                NBody("Star", m_sun, Vec2(0.0, 0.0), Vec2(0.0, 0.0), 18.0, COLORS["gold"]),
                NBody("Giant", m_jup, Vec2(r_jup * 0.55, r_jup * 0.835), Vec2(-v_jup * 0.835, v_jup * 0.55), 11.0, COLORS["amber"]),
                NBody("Voyager", 1e-5, Vec2(-15.5, 4.0), Vec2(5.1, 3.6), 4.5, COLORS["mint"]),
            ]
            self.viewport = Viewport2D(Vec2(0.0, 2.0), scale_px_per_unit=14.0)

        elif preset == "binary":
            # Twin stars orbiting common barycenter + outer circumbinary planet
            m_star = 35.0
            sep = 3.2
            v_star = math.sqrt(m_star / (4.0 * (sep / 2.0)))
            r_pl = 13.5
            v_pl = math.sqrt((2.0 * m_star) / r_pl)
            self.softening = 0.06
            self.dt = 0.008
            self.substeps = 4
            self.bodies = [
                NBody("Alpha", m_star, Vec2(-sep / 2, 0.0), Vec2(0.0, -v_star), 12.0, COLORS["amber"]),
                NBody("Beta", m_star, Vec2(sep / 2, 0.0), Vec2(0.0, v_star), 12.0, COLORS["accent_hi"]),
                NBody("Tatooine", 0.08, Vec2(r_pl, 0.0), Vec2(0.0, v_pl), 6.0, COLORS["mint"]),
            ]
            self.viewport = Viewport2D(Vec2(0.0, 0.0), scale_px_per_unit=17.0)

        else:  # "solar" scaled Inner Solar System (AU, solar mass = 1, G = 4*pi^2 -> year=1!)
            self.g_const = 4.0 * math.pi * math.pi
            self.softening = 0.005
            self.dt = 0.0015
            self.substeps = 3
            self.bodies = [
                NBody("Sun", 1.0, Vec2(0.0, 0.0), Vec2(0.0, 0.0), 16.0, COLORS["gold"]),
                NBody("Mercury", 1.66e-7, Vec2(0.387, 0.0), Vec2(0.0, math.sqrt(self.g_const / 0.387)), 4.0, (0.7, 0.7, 0.75)),
                NBody("Venus", 2.45e-6, Vec2(0.723, 0.0), Vec2(0.0, math.sqrt(self.g_const / 0.723)), 5.5, (0.93, 0.78, 0.52)),
                NBody("Earth", 3.00e-6, Vec2(1.000, 0.0), Vec2(0.0, math.sqrt(self.g_const / 1.000)), 6.0, COLORS["accent"]),
                NBody("Mars", 3.23e-7, Vec2(1.524, 0.0), Vec2(0.0, math.sqrt(self.g_const / 1.524)), 5.0, COLORS["coral"]),
            ]
            self.viewport = Viewport2D(Vec2(0.0, 0.0), scale_px_per_unit=160.0)

        _, _, self.e0 = nbody_energy(self.bodies, g_const=self.g_const, softening=self.softening)
        self.l0 = nbody_angular_momentum(self.bodies)

    def spawn_body(self, pos: Vec2, vel: Vec2, mass: float) -> None:
        idx = len(self.bodies) + 1
        self.bodies.append(NBody(f"Body-{idx}", mass, pos, vel, 5.0, COLORS["violet"]))
        _, _, self.e0 = nbody_energy(self.bodies, g_const=self.g_const, softening=self.softening)
        self.l0 = nbody_angular_momentum(self.bodies)

    def step_frame(self) -> None:
        if self.paused or not self.bodies:
            return
        if has_c_kernels() and not any(b.fixed for b in self.bodies):
            self.backend = nbody_verlet_steps_fast(
                self.bodies, self.dt, steps=self.substeps, g_const=self.g_const, softening=self.softening
            )
            for b in self.bodies:
                b.trail.append(b.pos)
                if len(b.trail) > 320:
                    del b.trail[: len(b.trail) - 320]
        else:
            self.backend = "python"
            for _ in range(self.substeps):
                step_nbody_verlet(self.bodies, self.dt, g_const=self.g_const, softening=self.softening, max_trail=320)

        self.time += self.dt * self.substeps
        if len(self.bodies) >= 3:
            self.probe_speed_hist.append(self.bodies[-1].vel.mag())

    def handle_command(self, cmd: str, args: List[str]) -> str:
        c = cmd.lower()
        if c == "preset" and args:
            self.load_preset(args[0].lower())
            return f"preset={self.preset}"
        if c == "pause":
            self.paused = True
            return "paused"
        if c == "resume":
            self.paused = False
            return "resumed"
        if c == "reset":
            self.load_preset(self.preset)
            return "reset"
        return f"unknown command: {cmd}"

    def telemetry(self) -> dict:
        ke, pe, tot = nbody_energy(self.bodies, g_const=self.g_const, softening=self.softening)
        drift = abs((tot - self.e0) / max(1e-9, abs(self.e0))) * 100.0
        probe_v = self.bodies[-1].vel.mag() if self.bodies else 0.0
        return {
            "preset": self.preset,
            "bodies": len(self.bodies),
            "time": round(self.time, 3),
            "backend": self.backend,
            "energy_total": round(tot, 4),
            "energy_drift_pct": round(drift, 5),
            "speed_mps": round(probe_v, 3),
        }

    def render(self, ctx, width: float, height: float) -> None:
        draw_space_background(ctx, width, height, self.stars)

        # Draw trails first
        for b in self.bodies:
            if len(b.trail) >= 2:
                ctx.save()
                ctx.set_line_width(1.6)
                ctx.set_source_rgba(*b.color_rgb, 0.55)
                for i, p in enumerate(b.trail):
                    sx, sy = self.viewport.world_to_screen(p, width, height)
                    ctx.move_to(sx, sy) if i == 0 else ctx.line_to(sx, sy)
                ctx.stroke()
                ctx.restore()

        # Draw bodies
        for b in self.bodies:
            sx, sy = self.viewport.world_to_screen(b.pos, width, height)
            draw_planet(ctx, sx, sy, b.radius_px, b.color_rgb, atmosphere=(b.radius_px >= 9.0), label=b.name)

        # Sling-launch preview arrow
        if self.drag_start is not None and self.drag_curr is not None:
            draw_arrow(
                ctx,
                self.drag_start[0],
                self.drag_start[1],
                self.drag_curr[0],
                self.drag_curr[1],
                COLORS["violet"],
                width=2.2,
                label="Launch v",
            )

        t = self.telemetry()
        hud = [
            (f"Preset  : {self.preset.upper():<12}  Bodies: {t['bodies']}", COLORS["accent_hi"]),
            (f"Backend : {self.backend.upper():<12}  Time  : {t['time']:.2f}", COLORS["mint"]),
            (f"E_tot   : {t['energy_total']:+10.4f}  Drift : {t['energy_drift_pct']:.4f}%", COLORS["amber"]),
            (f"Last |v|: {t['speed_mps']:8.3f} (click & drag to spawn!)", COLORS["text"]),
        ]
        draw_hud_box(ctx, 14, 14, hud, title="N-BODY GRAVITY & SLINGSHOT")
        if self.probe_speed_hist:
            draw_sparkline(
                ctx,
                14,
                height - 92,
                250,
                76,
                list(self.probe_speed_hist),
                COLORS["mint"],
                title=f"Speed |v| of {self.bodies[-1].name}",
            )


def run_nbody_sandbox(use_bus: bool = True) -> int:
    Gtk, Gdk, GLib, cairo = require_gtk()
    apply_cosmic_theme()

    state = NBodySandboxState("lagrange")
    bus: Optional[BusClient] = None
    if use_bus:
        bus = BusClient(source="nbody_sandbox", subscribe_prefixes=["cmd.nbody"])
        bus.connect(timeout=0.15)

    win = Gtk.Window(title="Space Lab 3 :: N-Body Gravity & Slingshot Sandbox")
    win.set_default_size(1080, 680)
    win.set_resizable(True)

    hbox = Gtk.Box(orientation=Gtk.Orientation.HORIZONTAL, spacing=0)
    win.add(hbox)

    area = Gtk.DrawingArea()
    area.set_hexpand(True)
    area.set_vexpand(True)
    area.add_events(
        Gdk.EventMask.BUTTON_PRESS_MASK
        | Gdk.EventMask.BUTTON_RELEASE_MASK
        | Gdk.EventMask.POINTER_MOTION_MASK
        | Gdk.EventMask.SCROLL_MASK
    )
    hbox.pack_start(area, True, True, 0)

    side_scroll = Gtk.ScrolledWindow()
    side_scroll.set_policy(Gtk.PolicyType.NEVER, Gtk.PolicyType.AUTOMATIC)
    side_scroll.set_size_request(255, -1)
    side = Gtk.Box(orientation=Gtk.Orientation.VERTICAL, spacing=8)
    side.get_style_context().add_class("cosmic-sidebar")
    side_scroll.add(side)
    hbox.pack_end(side_scroll, False, False, 0)

    lbl = Gtk.Label(xalign=0.0, label="ASTROPHYSICAL PRESETS")
    lbl.get_style_context().add_class("cosmic-section")
    side.pack_start(lbl, False, False, 0)

    for key, name in (
        ("lagrange", "Lagrange L4/L5 Trojans"),
        ("slingshot", "Gravity-Assist Slingshot"),
        ("figure8", "Figure-8 Three-Body"),
        ("solar", "Inner Solar System"),
        ("binary", "Binary Star + Planet"),
    ):
        b = Gtk.Button(label=name)
        b.connect("clicked", lambda _w, k=key: state.load_preset(k))
        side.pack_start(b, False, False, 0)

    lbl2 = Gtk.Label(xalign=0.0, label="SPAWN & CONTROLS")
    lbl2.get_style_context().add_class("cosmic-section")
    side.pack_start(lbl2, False, False, 0)

    m_lbl = Gtk.Label(xalign=0.0, label=f"Spawn Mass: {state.spawn_mass:.2f}")
    m_sc = Gtk.Scale.new_with_range(Gtk.Orientation.HORIZONTAL, 0.01, 20.0, 0.1)
    m_sc.set_value(0.5)
    m_sc.set_draw_value(False)

    def on_m(sc):
        state.spawn_mass = sc.get_value()
        m_lbl.set_text(f"Spawn Mass: {state.spawn_mass:.2f}")

    m_sc.connect("value-changed", on_m)
    side.pack_start(m_lbl, False, False, 0)
    side.pack_start(m_sc, False, False, 0)

    b_pause = Gtk.Button(label="Pause / Resume [Space]")
    b_pause.connect("clicked", lambda *_: setattr(state, "paused", not state.paused))
    b_reset = Gtk.Button(label="Reset Preset [R]")
    b_reset.get_style_context().add_class("cosmic-primary")
    b_reset.connect("clicked", lambda *_: state.load_preset(state.preset))
    side.pack_start(b_pause, False, False, 0)
    side.pack_start(b_reset, False, False, 0)

    tip = Gtk.Label(
        xalign=0.0,
        label="Click & drag on canvas to launch a new body.\nScroll wheel zooms in/out.",
    )
    tip.set_line_wrap(True)
    tip.set_max_width_chars(28)
    tip.get_style_context().add_class("cosmic-subtitle")
    side.pack_end(tip, False, False, 0)

    def on_press(_w, ev):
        if ev.button == 1:
            state.drag_start = (ev.x, ev.y)
            state.drag_curr = (ev.x, ev.y)
        return True

    def on_motion(_w, ev):
        if state.drag_start is not None:
            state.drag_curr = (ev.x, ev.y)
        return True

    def on_release(_w, ev):
        if ev.button == 1 and state.drag_start is not None:
            alloc = area.get_allocation()
            p0 = state.viewport.screen_to_world(state.drag_start[0], state.drag_start[1], alloc.width, alloc.height)
            p1 = state.viewport.screen_to_world(ev.x, ev.y, alloc.width, alloc.height)
            vel = (p1 - p0) * 1.2
            state.spawn_body(p0, vel, state.spawn_mass)
            state.drag_start = None
            state.drag_curr = None
        return True

    def on_scroll(_w, ev):
        if ev.direction == Gdk.ScrollDirection.UP:
            state.viewport.scale *= 1.15
        elif ev.direction == Gdk.ScrollDirection.DOWN:
            state.viewport.scale /= 1.15
        return True

    def on_key(_w, ev):
        k = (Gdk.keyval_name(ev.keyval) or "").lower()
        if k == "space":
            state.paused = not state.paused
        elif k == "r":
            state.load_preset(state.preset)
        return False

    area.connect("button-press-event", on_press)
    area.connect("motion-notify-event", on_motion)
    area.connect("button-release-event", on_release)
    area.connect("scroll-event", on_scroll)
    win.connect("key-press-event", on_key)
    area.connect("draw", lambda _w, ctx: (state.render(ctx, area.get_allocation().width, area.get_allocation().height), False)[1])

    tick_counter = [0]

    def tick():
        state.step_frame()
        tick_counter[0] += 1
        if bus is not None:
            for msg in bus.poll():
                p = msg.get("payload", {})
                state.handle_command(str(p.get("command", "")), [str(a) for a in p.get("args", [])])
            if tick_counter[0] % 3 == 0:
                bus.publish("telem.nbody", state.telemetry())
        area.queue_draw()
        return True

    GLib.timeout_add(33, tick)

    def on_destroy(*_args):
        if bus is not None:
            bus.close()
        Gtk.main_quit()

    win.connect("destroy", on_destroy)
    win.show_all()
    Gtk.main()
    return 0
