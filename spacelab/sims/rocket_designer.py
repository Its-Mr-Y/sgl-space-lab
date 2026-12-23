"""Simulator 6: Multi-Stage Rocket Designer & 2D Gravity-Turn Ascent to LEO.

Teaches:
  - Tsiolkovsky Rocket Equation: dv = Isp * g0 * ln(m0 / mf)
  - Why staging beats single-stage-to-orbit (shedding empty tank dry mass!)
  - Gravity losses, aerodynamic drag losses, and Max-Q dynamic pressure
  - Pitch-over gravity turn and achieving stable Low Earth Orbit (~9.3 km/s total dv)
"""
from __future__ import annotations

import math
from collections import deque
from typing import Deque, List, Optional

from spacelab.bus.client import BusClient
from spacelab.core.constants import BODIES
from spacelab.core.propulsion import (
    AscentSimulator,
    MultiStageRocket,
    StageSpec,
    default_two_stage_leo_rocket,
)
from spacelab.ui.canvas import (
    draw_hud_box,
    draw_space_background,
    draw_sparkline,
    generate_starfield,
)
from spacelab.ui.theme import COLORS, apply_cosmic_theme, require_gtk


class RocketDesignerState:
    """Interactive Multi-Stage Rocket builder + curved-Earth ascent simulation state."""

    def __init__(self) -> None:
        self.stars = generate_starfield(160, seed=9001)
        self.rocket: MultiStageRocket = default_two_stage_leo_rocket()
        self.target_alt_km = 220.0
        self.turn_end_km = 75.0
        self.sim = AscentSimulator(self.rocket, BODIES["earth"], target_orbit_alt=self.target_alt_km * 1000.0)
        self.launched = False
        self.paused = False
        self.time_warp = 4
        self.q_hist: Deque[float] = deque(maxlen=150)

    def rebuild(self) -> None:
        self.sim = AscentSimulator(
            self.rocket,
            BODIES["earth"],
            target_orbit_alt=self.target_alt_km * 1000.0,
            turn_end_alt=self.turn_end_km * 1000.0,
        )
        self.launched = False
        self.q_hist.clear()

    def launch(self) -> None:
        self.rebuild()
        self.launched = True
        self.paused = False

    def step_frame(self) -> None:
        if not self.launched or self.paused:
            return
        for _ in range(self.time_warp):
            telem = self.sim.step(dt=0.25)
            if telem.status in ("SECO_ORBIT", "CRASHED"):
                break
        self.q_hist.append(self.sim.last_telemetry.dynamic_pressure_pa / 1000.0)

    def handle_command(self, cmd: str, args: List[str]) -> str:
        c = cmd.lower()
        if c == "launch":
            self.launch()
            return "launched"
        if c == "reset":
            self.rebuild()
            return "reset on pad"
        if c == "pause":
            self.paused = True
            return "paused"
        if c == "resume":
            self.paused = False
            return "resumed"
        return f"unknown command: {cmd}"

    def telemetry(self) -> dict:
        t = self.sim.last_telemetry
        return {
            "status": t.status if self.launched else "ON_PAD",
            "time_s": round(t.time, 1),
            "altitude_km": round(t.altitude / 1000.0, 2),
            "downrange_km": round(t.downrange / 1000.0, 1),
            "speed_mps": round(t.speed, 1),
            "stage": t.stage_index + 1 if t.stage_index >= 0 else 0,
            "stage_fuel_pct": round(t.stage_fuel_frac * 100.0, 1),
            "q_kpa": round(t.dynamic_pressure_pa / 1000.0, 2),
            "max_q_kpa": round(t.max_q_pa / 1000.0, 2),
            "apoapsis_km": round(t.apoapsis_alt / 1000.0, 1) if math.isfinite(t.apoapsis_alt) else -1.0,
            "periapsis_km": round(t.periapsis_alt / 1000.0, 1),
            "dv_budget_mps": round(self.rocket.total_delta_v(), 0),
        }

    def render(self, ctx, width: float, height: float) -> None:
        import cairo  # type: ignore

        draw_space_background(ctx, width, height, self.stars)

        # Curved Earth view: zoom dynamically as rocket climbs to orbital altitudes
        t = self.sim.last_telemetry
        body_r = self.sim.body.radius
        max_extent = max(900_000.0, t.altitude * 2.8, t.downrange * 1.45)
        scale = min(width, height) * 0.65 / max_extent
        # Center Earth below the bottom-left so launch arcs cleanly up and right
        earth_cx = width * 0.28
        earth_cy = height * 0.80 + body_r * scale

        # Atmosphere glow shell (140 km)
        atm_r = (body_r + self.sim.body.atmosphere_top) * scale
        e_r = body_r * scale
        ctx.save()
        grad = cairo.RadialGradient(earth_cx, earth_cy, max(1.0, e_r * 0.995), earth_cx, earth_cy, max(2.0, atm_r))
        grad.add_color_stop_rgba(0.0, 0.30, 0.58, 1.0, 0.38)
        grad.add_color_stop_rgba(1.0, 0.30, 0.58, 1.0, 0.0)
        ctx.set_source(grad)
        ctx.arc(earth_cx, earth_cy, atm_r, 0, 2.0 * math.pi)
        ctx.fill()

        # Earth limb
        ctx.set_source_rgb(0.04, 0.11, 0.28)
        ctx.arc(earth_cx, earth_cy, e_r, 0, 2.0 * math.pi)
        ctx.fill()
        ctx.set_source_rgba(*COLORS["accent_hi"], 0.85)
        ctx.set_line_width(2.0)
        ctx.arc(earth_cx, earth_cy, e_r, 0, 2.0 * math.pi)
        ctx.stroke()

        # Target LEO orbit ring
        tgt_r = (body_r + self.target_alt_km * 1000.0) * scale
        ctx.set_dash([6.0, 6.0])
        ctx.set_source_rgba(*COLORS["mint"], 0.45)
        ctx.set_line_width(1.3)
        ctx.arc(earth_cx, earth_cy, tgt_r, 0, 2.0 * math.pi)
        ctx.stroke()
        ctx.restore()

        def p2s(p) -> tuple:
            return (earth_cx + p.x * scale, earth_cy - p.y * scale)

        # Ascent trajectory trail
        if len(self.sim.trail) >= 2:
            ctx.save()
            ctx.set_source_rgba(*COLORS["amber"], 0.88)
            ctx.set_line_width(2.2)
            for i, pt in enumerate(self.sim.trail):
                sx, sy = p2s(pt)
                ctx.move_to(sx, sy) if i == 0 else ctx.line_to(sx, sy)
            ctx.stroke()
            ctx.restore()

        # Rocket icon
        rx, ry = p2s(t.pos)
        ctx.save()
        ctx.set_source_rgb(*COLORS["text"])
        ctx.arc(rx, ry, 5.0, 0, 2.0 * math.pi)
        ctx.fill()
        if t.throttle > 0.0 and self.launched:
            ctx.set_source_rgba(*COLORS["amber"], 0.9)
            ctx.arc(rx, ry, 9.0, 0, 2.0 * math.pi)
            ctx.stroke()
        ctx.restore()

        # Stage Tsiolkovsky breakdown + Flight HUD
        telem = self.telemetry()
        st_col = COLORS["green"] if telem["status"] == "SECO_ORBIT" else COLORS["coral"] if telem["status"] == "CRASHED" else COLORS["accent_hi"]
        ap_s = f"{telem['apoapsis_km']:.0f} km" if telem["apoapsis_km"] >= 0 else "ESC"
        hud = [
            (f"Status : {telem['status']:<12}  T+{telem['time_s']:5.1f} s", st_col),
            (f"Alt    : {telem['altitude_km']:7.1f} km   Downrange: {telem['downrange_km']:6.0f} km", COLORS["text"]),
            (f"Speed  : {telem['speed_mps']:7.0f} m/s  Pitch    : {t.pitch_deg:5.1f} deg", COLORS["mint"]),
            (f"Orbit  : Pe={telem['periapsis_km']:+6.0f} km   Ap={ap_s}", COLORS["amber"]),
            (f"Losses : Grav={t.gravity_loss:5.0f} m/s  Drag={t.drag_loss:4.0f} m/s  Max-Q={telem['max_q_kpa']:.1f} kPa", COLORS["violet"]),
            (f"Budget : Ideal Tsiolkovsky dV = {telem['dv_budget_mps']:.0f} m/s (LEO needs ~9300)", COLORS["text_muted"]),
        ]
        draw_hud_box(ctx, 14, 14, hud, title=f"ROCKET ASCENT :: {self.rocket.name}")

        # Event log card (top right)
        ev_lines = [(f"T+{et:5.1f}s  {msg}", COLORS["text"]) for et, msg in self.sim.events[-6:]]
        draw_hud_box(ctx, max(14.0, width - 310.0), 14, ev_lines, title="FLIGHT EVENTS", min_width=290.0)

        draw_sparkline(ctx, 14, height - 92, 250, 76, list(self.q_hist), COLORS["amber"], title="Dynamic Pressure q (kPa)")


def run_rocket_designer(use_bus: bool = True) -> int:
    Gtk, Gdk, GLib, cairo = require_gtk()
    apply_cosmic_theme()

    state = RocketDesignerState()
    bus: Optional[BusClient] = None
    if use_bus:
        bus = BusClient(source="rocket_designer", subscribe_prefixes=["cmd.rocket"])
        bus.connect(timeout=0.15)

    win = Gtk.Window(title="Space Lab 6 :: Multi-Stage Rocket & Ascent to LEO")
    win.set_default_size(1100, 700)
    win.set_resizable(True)

    hbox = Gtk.Box(orientation=Gtk.Orientation.HORIZONTAL, spacing=0)
    win.add(hbox)

    area = Gtk.DrawingArea()
    area.set_hexpand(True)
    area.set_vexpand(True)
    hbox.pack_start(area, True, True, 0)

    side_scroll = Gtk.ScrolledWindow()
    side_scroll.set_policy(Gtk.PolicyType.NEVER, Gtk.PolicyType.AUTOMATIC)
    side_scroll.set_size_request(275, -1)
    side = Gtk.Box(orientation=Gtk.Orientation.VERTICAL, spacing=6)
    side.get_style_context().add_class("cosmic-sidebar")
    side_scroll.add(side)
    hbox.pack_end(side_scroll, False, False, 0)

    summary_lbl = Gtk.Label(xalign=0.0)
    summary_lbl.get_style_context().add_class("cosmic-mono")
    summary_lbl.set_line_wrap(True)

    def refresh_summary() -> None:
        rows = state.rocket.stage_breakdown()
        lines = [f"Total Mass : {state.rocket.total_mass()/1000:.1f} t", f"Ideal Vac dV: {state.rocket.total_delta_v():.0f} m/s"]
        for r in rows:
            lines.append(f"S{r['stage_index']}: dV={r['delta_v']:.0f} m/s  TWR={r['twr_initial']:.2f}  t={r['burn_time']:.0f}s")
        summary_lbl.set_text("\n".join(lines))

    def add_section(txt: str) -> None:
        l = Gtk.Label(xalign=0.0, label=txt)
        l.get_style_context().add_class("cosmic-section")
        side.pack_start(l, False, False, 0)

    add_section("TSIOLKOVSKY BUDGET")
    side.pack_start(summary_lbl, False, False, 0)

    def add_slider(label: str, lo: float, hi: float, step: float, val: float, cb):
        l = Gtk.Label(xalign=0.0, label=f"{label}: {val:.0f}")
        s = Gtk.Scale.new_with_range(Gtk.Orientation.HORIZONTAL, lo, hi, step)
        s.set_value(val)
        s.set_draw_value(False)

        def on_ch(sc):
            v = sc.get_value()
            l.set_text(f"{label}: {v:.0f}")
            cb(v)
            if not state.launched:
                state.rebuild()
            refresh_summary()

        s.connect("value-changed", on_ch)
        side.pack_start(l, False, False, 0)
        side.pack_start(s, False, False, 0)

    add_section("STAGE 1 BOOSTER")
    s1 = state.rocket.stages[0]
    add_slider("S1 Propellant (t)", 120, 520, 10, s1.propellant_mass / 1000.0, lambda v: setattr(s1, "propellant_mass", v * 1000.0))
    add_slider("S1 Thrust (kN)", 3500, 9500, 100, s1.thrust_n / 1000.0, lambda v: setattr(s1, "thrust_n", v * 1000.0))
    add_slider("S1 Isp Vac (s)", 250, 380, 5, s1.isp_vac, lambda v: setattr(s1, "isp_vac", v))

    add_section("STAGE 2 UPPER & PAYLOAD")
    s2 = state.rocket.stages[1]
    add_slider("S2 Propellant (t)", 30, 160, 5, s2.propellant_mass / 1000.0, lambda v: setattr(s2, "propellant_mass", v * 1000.0))
    add_slider("S2 Isp Vac (s)", 290, 455, 5, s2.isp_vac, lambda v: setattr(s2, "isp_vac", v))
    add_slider("Payload (kg)", 500, 20000, 500, state.rocket.payload_mass, lambda v: setattr(state.rocket, "payload_mass", v))

    add_section("FLIGHT PROFILE")
    add_slider("Gravity Turn End (km)", 35, 110, 5, state.turn_end_km, lambda v: setattr(state, "turn_end_km", v))

    b_launch = Gtk.Button(label="IGNITE & LAUNCH [Enter]")
    b_launch.get_style_context().add_class("cosmic-primary")
    b_launch.connect("clicked", lambda *_: state.launch())
    b_pause = Gtk.Button(label="Pause / Resume [Space]")
    b_pause.connect("clicked", lambda *_: setattr(state, "paused", not state.paused))
    b_reset = Gtk.Button(label="Reset to Pad [R]")
    b_reset.connect("clicked", lambda *_: state.rebuild())
    for b in (b_launch, b_pause, b_reset):
        side.pack_start(b, False, False, 0)

    refresh_summary()

    def on_key(_w, ev):
        k = (Gdk.keyval_name(ev.keyval) or "").lower()
        if k in ("return", "kp_enter"):
            state.launch()
        elif k == "space":
            state.paused = not state.paused
        elif k == "r":
            state.rebuild()
        return False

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
                bus.publish("telem.rocket", state.telemetry())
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
