"""Simulator 2: Orbital Mechanics, Hohmann Transfers & Integrator Race (GTK3 + Cairo).

Teaches:
  - Keplerian elements (a, e, Pe, Ap, T, orbital energy)
  - Prograde / Retrograde / Radial burns & the counter-intuitive orbital mechanics
    ("burn forward to go higher and slower!")
  - Hohmann transfer two-burn planning & vis-viva delta-v
  - Integrator Race: watch Explicit Euler spiral out of orbit while Velocity Verlet
    and RK4 conserve energy!
"""
from __future__ import annotations

import math
from collections import deque
from typing import Deque, List, Optional

from spacelab.bus.client import BusClient
from spacelab.core.constants import BODIES, CelestialBody
from spacelab.core.integrators import step_2d
from spacelab.core.orbital import (
    HohmannPlan,
    OrbitalElements,
    circular_velocity,
    hohmann_transfer,
    sample_orbit_points,
    state_to_elements,
)
from spacelab.core.vec import Vec2, eci_to_lvlh_basis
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


class OrbitalLabState:
    """Testable simulation engine for orbital maneuvers & integrator comparisons."""

    def __init__(self, body_key: str = "earth") -> None:
        self.stars = generate_starfield(170, seed=108)
        self.viewport = Viewport2D()
        self.body_key = body_key
        self.body: CelestialBody = BODIES[body_key]
        self.integrator = "verlet"  # "euler", "semi_implicit", "verlet", "rk4"
        self.sim_dt = 8.0  # physics dt per substep (s)
        self.substeps_per_frame = 4
        self.target_ratio = 2.4  # target orbit radius / initial orbit radius for Hohmann
        self.race_mode = False
        self.paused = False
        self.reset(body_key)

    def reset(self, body_key: Optional[str] = None) -> None:
        if body_key and body_key in BODIES:
            self.body_key = body_key
            self.body = BODIES[body_key]

        r0 = self.body.radius * 1.45
        v0 = circular_velocity(r0, self.body.mu)
        self.r = Vec2(r0, 0.0)
        self.v = Vec2(0.0, v0)
        self.initial_r = r0
        self.initial_energy = 0.5 * v0 * v0 - self.body.mu / r0
        self.time = 0.0
        self.total_dv_spent = 0.0
        self.crashed = False
        self.last_event = "Circular parking orbit established"
        self.trail: Deque[Vec2] = deque(maxlen=420)
        self.trail.append(self.r)
        self.drift_hist: Deque[float] = deque(maxlen=140)
        self.hohmann: Optional[HohmannPlan] = hohmann_transfer(r0, r0 * self.target_ratio, self.body.mu)

        # Ghost spacecraft for Integrator Race (Euler vs Verlet vs RK4)
        self.race_ships = {
            "euler": [Vec2(r0, 0.0), Vec2(0.0, v0), deque([Vec2(r0, 0.0)], maxlen=360)],
            "verlet": [Vec2(r0, 0.0), Vec2(0.0, v0), deque([Vec2(r0, 0.0)], maxlen=360)],
            "rk4": [Vec2(r0, 0.0), Vec2(0.0, v0), deque([Vec2(r0, 0.0)], maxlen=360)],
        }
        self.viewport.center = Vec2(0.0, 0.0)
        self.viewport.scale = 180.0 / (r0 * 1.65)

    def _accel(self, r: Vec2, _v: Vec2, _t: float) -> Vec2:
        d = r.mag()
        if d <= 1.0:
            return Vec2()
        return r * (-self.body.mu / (d * d * d))

    def apply_burn(self, direction: str, dv_mps: float) -> None:
        if self.crashed:
            return
        radial, prograde = eci_to_lvlh_basis(self.r, self.v)
        d = direction.lower()
        if d == "prograde":
            vec = prograde * dv_mps
        elif d == "retrograde":
            vec = prograde * (-dv_mps)
        elif d == "radial_out" or d == "radial":
            vec = radial * dv_mps
        elif d == "radial_in":
            vec = radial * (-dv_mps)
        else:
            return
        self.v = self.v + vec
        self.total_dv_spent += abs(dv_mps)
        # Re-anchor reference energy after deliberate burn
        self.initial_energy = 0.5 * self.v.mag_sq() - self.body.mu / self.r.mag()
        self.drift_hist.clear()
        self.last_event = f"Burn {d} {dv_mps:+.0f} m/s"

    def update_hohmann_plan(self, ratio: float) -> HohmannPlan:
        self.target_ratio = max(1.15, min(6.0, ratio))
        r1 = self.r.mag()
        r2 = self.initial_r * self.target_ratio
        self.hohmann = hohmann_transfer(r1, r2, self.body.mu)
        self.last_event = f"Hohmann planned: dv1={self.hohmann.dv1:+.0f}, dv2={self.hohmann.dv2:+.0f} m/s"
        return self.hohmann

    def step_frame(self) -> None:
        if self.paused or self.crashed:
            return
        dt = self.sim_dt * (2.5 if self.race_mode else 1.0)
        for _ in range(self.substeps_per_frame):
            self.r, self.v = step_2d(self.integrator, self.r, self.v, self.time, dt, self._accel)
            self.time += dt
            if self.r.mag() <= self.body.radius:
                self.crashed = True
                self.last_event = f"SURFACE IMPACT on {self.body.name}!"
                break

            if self.race_mode:
                for method, ship in self.race_ships.items():
                    nr, nv = step_2d(method, ship[0], ship[1], self.time, dt, self._accel)
                    ship[0], ship[1] = nr, nv
                    ship[2].append(nr)

        self.trail.append(self.r)
        cur_e = 0.5 * self.v.mag_sq() - self.body.mu / max(1.0, self.r.mag())
        drift_pct = abs((cur_e - self.initial_energy) / max(1e-9, abs(self.initial_energy))) * 100.0
        self.drift_hist.append(drift_pct)

    def elements(self) -> OrbitalElements:
        return state_to_elements(self.r, self.v, self.body.mu)

    def handle_command(self, cmd: str, args: List[str]) -> str:
        c = cmd.lower()
        if c == "burn" and len(args) >= 2:
            self.apply_burn(args[0], float(args[1]))
            return self.last_event
        if c == "hohmann":
            ratio = float(args[0]) if args else self.target_ratio
            self.update_hohmann_plan(ratio)
            return self.last_event
        if c == "hohmann1" and self.hohmann:
            self.apply_burn("prograde", self.hohmann.dv1)
            return self.last_event
        if c == "hohmann2" and self.hohmann:
            self.apply_burn("prograde", self.hohmann.dv2)
            return self.last_event
        if c == "integrator" and args:
            m = args[0].lower()
            if m in ("euler", "semi_implicit", "verlet", "rk4"):
                self.integrator = m
                self.last_event = f"Integrator -> {m}"
                return self.last_event
        if c == "race":
            self.race_mode = (args[0].lower() in ("on", "1", "true")) if args else (not self.race_mode)
            return f"race_mode={self.race_mode}"
        if c == "pause":
            self.paused = True
            return "paused"
        if c == "resume":
            self.paused = False
            return "resumed"
        if c == "reset":
            self.reset(args[0].lower() if args else self.body_key)
            return "reset"
        return f"unknown command: {cmd}"

    def telemetry(self) -> dict:
        el = self.elements()
        alt_km = (self.r.mag() - self.body.radius) / 1000.0
        pe_km = (el.periapsis - self.body.radius) / 1000.0
        ap_km = ((el.apoapsis - self.body.radius) / 1000.0) if el.apoapsis is not None else -1.0
        drift = self.drift_hist[-1] if self.drift_hist else 0.0
        return {
            "body": self.body.name,
            "time_s": round(self.time, 1),
            "altitude_km": round(alt_km, 1),
            "speed_mps": round(self.v.mag(), 1),
            "periapsis_km": round(pe_km, 1),
            "apoapsis_km": round(ap_km, 1),
            "eccentricity": round(el.e, 4),
            "period_min": round(el.period / 60.0, 2) if el.period else None,
            "orbit_type": el.orbit_type,
            "integrator": self.integrator,
            "dv_spent_mps": round(self.total_dv_spent, 1),
            "energy_drift_pct": round(drift, 5),
        }

    def render(self, ctx, width: float, height: float) -> None:
        import cairo  # type: ignore

        draw_space_background(ctx, width, height, self.stars)
        cx, cy = self.viewport.world_to_screen(Vec2(0.0, 0.0), width, height)

        # Target circular orbit ring for Hohmann planning
        if self.hohmann is not None and not self.race_mode:
            target_r_px = self.hohmann.r2 * self.viewport.scale
            ctx.save()
            ctx.set_dash([6.0, 6.0])
            ctx.set_line_width(1.2)
            ctx.set_source_rgba(*COLORS["violet"], 0.45)
            ctx.arc(cx, cy, target_r_px, 0, 2.0 * math.pi)
            ctx.stroke()
            ctx.restore()

        # Analytical Keplerian orbit preview
        el = self.elements()
        if not self.race_mode:
            pts = sample_orbit_points(el, num_points=160)
            if len(pts) >= 2:
                ctx.save()
                ctx.set_source_rgba(*COLORS["accent"], 0.55)
                ctx.set_line_width(1.5)
                for i, p in enumerate(pts):
                    px, py = self.viewport.world_to_screen(p, width, height)
                    if i == 0:
                        ctx.move_to(px, py)
                    else:
                        ctx.line_to(px, py)
                ctx.stroke()
                ctx.restore()

            # Periapsis and Apoapsis markers
            pe_pos = Vec2.from_polar(el.periapsis, el.omega)
            px, py = self.viewport.world_to_screen(pe_pos, width, height)
            ctx.set_source_rgb(*COLORS["mint"])
            ctx.arc(px, py, 4.0, 0, 2.0 * math.pi)
            ctx.fill()
            ctx.select_font_face("DejaVu Sans Mono", cairo.FONT_SLANT_NORMAL, cairo.FONT_WEIGHT_BOLD)
            ctx.set_font_size(10.0)
            ctx.move_to(px + 6, py - 4)
            ctx.show_text(f"Pe {(el.periapsis - self.body.radius)/1000:.0f}km")

            if el.apoapsis is not None and el.e > 0.02:
                ap_pos = Vec2.from_polar(el.apoapsis, el.omega + math.pi)
                ax, ay = self.viewport.world_to_screen(ap_pos, width, height)
                ctx.set_source_rgb(*COLORS["amber"])
                ctx.arc(ax, ay, 4.0, 0, 2.0 * math.pi)
                ctx.fill()
                ctx.move_to(ax + 6, ay - 4)
                ctx.show_text(f"Ap {(el.apoapsis - self.body.radius)/1000:.0f}km")

        # Central planet
        planet_r_px = max(14.0, self.body.radius * self.viewport.scale)
        draw_planet(ctx, cx, cy, planet_r_px, self.body.color_rgb, atmosphere=self.body.has_atmosphere, label=self.body.name)

        if self.race_mode:
            ctx.select_font_face("DejaVu Sans Mono", cairo.FONT_SLANT_NORMAL, cairo.FONT_WEIGHT_BOLD)
            ctx.set_font_size(10.0)
            race_colors = {"euler": COLORS["coral"], "verlet": COLORS["mint"], "rk4": COLORS["accent_hi"]}
            for method, ship in self.race_ships.items():
                col = race_colors[method]
                pts = list(ship[2])
                if len(pts) >= 2:
                    ctx.save()
                    ctx.set_source_rgba(*col, 0.78)
                    ctx.set_line_width(1.8)
                    for i, p in enumerate(pts):
                        sx, sy = self.viewport.world_to_screen(p, width, height)
                        ctx.move_to(sx, sy) if i == 0 else ctx.line_to(sx, sy)
                    ctx.stroke()
                    ctx.restore()
                sx, sy = self.viewport.world_to_screen(ship[0], width, height)
                ctx.set_source_rgb(*col)
                ctx.arc(sx, sy, 5.0, 0, 2.0 * math.pi)
                ctx.fill()
                ctx.move_to(sx + 7, sy + 3)
                ctx.show_text(method.upper())
        else:
            # Main spacecraft trail
            pts = list(self.trail)
            if len(pts) >= 2:
                ctx.save()
                ctx.set_line_width(2.0)
                ctx.set_source_rgba(*COLORS["accent_hi"], 0.85)
                for i, p in enumerate(pts):
                    sx, sy = self.viewport.world_to_screen(p, width, height)
                    ctx.move_to(sx, sy) if i == 0 else ctx.line_to(sx, sy)
                ctx.stroke()
                ctx.restore()

            sx, sy = self.viewport.world_to_screen(self.r, width, height)
            v_hat = self.v.normalized()
            r_hat = self.r.normalized()
            draw_arrow(ctx, sx, sy, sx + v_hat.x * 46, sy - v_hat.y * 46, COLORS["mint"], width=2.2, label="v")
            draw_arrow(ctx, sx, sy, sx - r_hat.x * 34, sy + r_hat.y * 34, COLORS["coral"], width=2.0, label="g")

            ctx.set_source_rgb(*COLORS["text"])
            ctx.arc(sx, sy, 5.5, 0, 2.0 * math.pi)
            ctx.fill()

        # HUD
        t = self.telemetry()
        ap_str = f"{t['apoapsis_km']:.0f} km" if t["apoapsis_km"] >= 0 else "ESCAPE"
        per_str = f"{t['period_min']:.1f} min" if t["period_min"] is not None else "Unbound"
        hud = [
            (f"Orbit : {t['orbit_type'].upper():<10}  e = {t['eccentricity']:.4f}", COLORS["accent_hi"]),
            (f"Alt   : {t['altitude_km']:8.1f} km   |v| = {t['speed_mps']:7.1f} m/s", COLORS["mint"]),
            (f"Pe/Ap : {t['periapsis_km']:7.0f} km / {ap_str}", COLORS["amber"]),
            (f"Period: {per_str:<11}  dV spent: {t['dv_spent_mps']:.0f} m/s", COLORS["text"]),
            (f"Method: {self.integrator:<12}  E-drift: {t['energy_drift_pct']:.4f}%", COLORS["violet"]),
            (f"Note  : {self.last_event}", COLORS["text_muted"]),
        ]
        if self.hohmann and not self.race_mode:
            hud.append(
                (
                    f"Hohmann -> {self.target_ratio:.1f}x: dv1={self.hohmann.dv1:+.0f}, dv2={self.hohmann.dv2:+.0f} m/s",
                    COLORS["violet"],
                )
            )
        draw_hud_box(ctx, 14, 14, hud, title=f"ORBITAL LAB :: {self.body.name.upper()}")
        draw_sparkline(
            ctx,
            14,
            height - 92,
            260,
            76,
            list(self.drift_hist),
            COLORS["coral"] if self.integrator == "euler" else COLORS["mint"],
            title=f"Energy Conservation Drift % ({self.integrator})",
        )


def run_orbital_lab(use_bus: bool = True) -> int:
    Gtk, Gdk, GLib, cairo = require_gtk()
    apply_cosmic_theme()

    state = OrbitalLabState("earth")
    bus: Optional[BusClient] = None
    if use_bus:
        bus = BusClient(source="orbital_lab", subscribe_prefixes=["cmd.orbit"])
        bus.connect(timeout=0.15)

    win = Gtk.Window(title="Space Lab 2 :: Orbital Mechanics & Integrator Race")
    win.set_default_size(1100, 700)
    win.set_resizable(True)

    hbox = Gtk.Box(orientation=Gtk.Orientation.HORIZONTAL, spacing=0)
    win.add(hbox)

    area = Gtk.DrawingArea()
    area.set_hexpand(True)
    area.set_vexpand(True)
    area.add_events(Gdk.EventMask.SCROLL_MASK)
    hbox.pack_start(area, True, True, 0)

    side_scroll = Gtk.ScrolledWindow()
    side_scroll.set_policy(Gtk.PolicyType.NEVER, Gtk.PolicyType.AUTOMATIC)
    side_scroll.set_size_request(265, -1)
    side = Gtk.Box(orientation=Gtk.Orientation.VERTICAL, spacing=7)
    side.get_style_context().add_class("cosmic-sidebar")
    side_scroll.add(side)
    hbox.pack_end(side_scroll, False, False, 0)

    def add_section(txt: str) -> None:
        l = Gtk.Label(xalign=0.0, label=txt)
        l.get_style_context().add_class("cosmic-section")
        side.pack_start(l, False, False, 0)

    add_section("CENTRAL BODY & INTEGRATOR")
    body_cb = Gtk.ComboBoxText()
    for key in ("earth", "moon", "mars"):
        body_cb.append(key, BODIES[key].name)
    body_cb.set_active_id("earth")
    body_cb.connect("changed", lambda cb: state.reset(cb.get_active_id() or "earth"))
    side.pack_start(body_cb, False, False, 0)

    int_cb = Gtk.ComboBoxText()
    for key, lbl in (
        ("verlet", "Velocity Verlet (Symplectic)"),
        ("rk4", "Classical RK4 (4th Order)"),
        ("semi_implicit", "Semi-Implicit Euler"),
        ("euler", "Explicit Euler (Watch it explode!)"),
    ):
        int_cb.append(key, lbl)
    int_cb.set_active_id("verlet")
    int_cb.connect("changed", lambda cb: setattr(state, "integrator", cb.get_active_id() or "verlet"))
    side.pack_start(int_cb, False, False, 0)

    dt_lbl = Gtk.Label(xalign=0.0, label=f"Time Step dt: {state.sim_dt:.0f} s")
    dt_sc = Gtk.Scale.new_with_range(Gtk.Orientation.HORIZONTAL, 1.0, 60.0, 1.0)
    dt_sc.set_value(state.sim_dt)
    dt_sc.set_draw_value(False)

    def on_dt(sc):
        state.sim_dt = sc.get_value()
        dt_lbl.set_text(f"Time Step dt: {state.sim_dt:.0f} s")

    dt_sc.connect("value-changed", on_dt)
    side.pack_start(dt_lbl, False, False, 0)
    side.pack_start(dt_sc, False, False, 0)

    race_chk = Gtk.CheckButton(label="Integrator Race (Euler vs Verlet vs RK4)")
    race_chk.connect("toggled", lambda c: setattr(state, "race_mode", c.get_active()))
    side.pack_start(race_chk, False, False, 0)

    add_section("IMPULSIVE MANEUVER BURNS")
    dv_lbl = Gtk.Label(xalign=0.0, label="Burn Impulse: 250 m/s")
    dv_sc = Gtk.Scale.new_with_range(Gtk.Orientation.HORIZONTAL, 25, 1500, 25)
    dv_sc.set_value(250)
    dv_sc.set_draw_value(False)
    dv_sc.connect("value-changed", lambda sc: dv_lbl.set_text(f"Burn Impulse: {sc.get_value():.0f} m/s"))
    side.pack_start(dv_lbl, False, False, 0)
    side.pack_start(dv_sc, False, False, 0)

    burn_grid = Gtk.Grid(column_spacing=6, row_spacing=6)
    burn_grid.set_column_homogeneous(True)
    for idx, (lbl, d) in enumerate((("Prograde [W]", "prograde"), ("Retro [S]", "retrograde"), ("Rad-Out [D]", "radial_out"), ("Rad-In [A]", "radial_in"))):
        b = Gtk.Button(label=lbl)
        b.connect("clicked", lambda _w, dr=d: state.apply_burn(dr, dv_sc.get_value()))
        burn_grid.attach(b, idx % 2, idx // 2, 1, 1)
    side.pack_start(burn_grid, False, False, 0)

    add_section("HOHMANN TRANSFER PLANNER")
    ratio_lbl = Gtk.Label(xalign=0.0, label="Target Radius Ratio: 2.4x")
    ratio_sc = Gtk.Scale.new_with_range(Gtk.Orientation.HORIZONTAL, 1.3, 4.5, 0.1)
    ratio_sc.set_value(2.4)
    ratio_sc.set_draw_value(False)

    def on_ratio(sc):
        val = sc.get_value()
        ratio_lbl.set_text(f"Target Radius Ratio: {val:.1f}x")
        state.update_hohmann_plan(val)

    ratio_sc.connect("value-changed", on_ratio)
    side.pack_start(ratio_lbl, False, False, 0)
    side.pack_start(ratio_sc, False, False, 0)

    h_row = Gtk.Box(orientation=Gtk.Orientation.HORIZONTAL, spacing=6)
    b_h1 = Gtk.Button(label="Fire Burn 1 [1]")
    b_h1.get_style_context().add_class("cosmic-primary")
    b_h1.connect("clicked", lambda *_: state.hohmann and state.apply_burn("prograde", state.hohmann.dv1))
    b_h2 = Gtk.Button(label="Fire Burn 2 [2]")
    b_h2.connect("clicked", lambda *_: state.hohmann and state.apply_burn("prograde", state.hohmann.dv2))
    h_row.pack_start(b_h1, True, True, 0)
    h_row.pack_start(b_h2, True, True, 0)
    side.pack_start(h_row, False, False, 0)

    add_section("SIMULATION")
    b_pause = Gtk.Button(label="Pause / Resume [Space]")
    b_pause.connect("clicked", lambda *_: setattr(state, "paused", not state.paused))
    b_reset = Gtk.Button(label="Reset Orbit [R]")
    b_reset.connect("clicked", lambda *_: state.reset(state.body_key))
    side.pack_start(b_pause, False, False, 0)
    side.pack_start(b_reset, False, False, 0)

    def on_scroll(_w, ev):
        if ev.direction == Gdk.ScrollDirection.UP:
            state.viewport.scale *= 1.15
        elif ev.direction == Gdk.ScrollDirection.DOWN:
            state.viewport.scale /= 1.15
        return True

    def on_key(_w, ev):
        k = (Gdk.keyval_name(ev.keyval) or "").lower()
        dv = dv_sc.get_value()
        if k == "w":
            state.apply_burn("prograde", dv)
        elif k == "s":
            state.apply_burn("retrograde", dv)
        elif k == "d":
            state.apply_burn("radial_out", dv)
        elif k == "a":
            state.apply_burn("radial_in", dv)
        elif k == "1" and state.hohmann:
            state.apply_burn("prograde", state.hohmann.dv1)
        elif k == "2" and state.hohmann:
            state.apply_burn("prograde", state.hohmann.dv2)
        elif k == "space":
            state.paused = not state.paused
        elif k == "r":
            state.reset(state.body_key)
        return False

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
                bus.publish("telem.orbit", state.telemetry())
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
