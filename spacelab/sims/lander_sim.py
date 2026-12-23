"""Simulator 4: Powered Descent Lander (Manual, PID Autopilot & Suicide Burn).

Teaches:
  - Thrust-to-Weight Ratio (TWR) & propellant mass depletion
  - Feedback control: outer-loop position/velocity PID -> inner-loop attitude PD
  - Gravity losses vs. hover-slam ("suicide burn") stopping distance:
        d_stop = v_down^2 / (2 * (a_max - g))
  - Comparing Moon (1.62 m/s^2, vacuum), Mars (3.72 m/s^2, thin air), and Earth (9.81 m/s^2)
"""
from __future__ import annotations

import math
from collections import deque
from typing import Deque, List, Optional, Tuple

from spacelab.bus.client import BusClient
from spacelab.core.attitude import PIDController
from spacelab.core.constants import BODIES, G0, CelestialBody
from spacelab.core.propulsion import drag_force
from spacelab.core.vec import Vec2
from spacelab.ui.canvas import (
    draw_arrow,
    draw_hud_box,
    draw_space_background,
    draw_sparkline,
    generate_starfield,
)
from spacelab.ui.theme import COLORS, apply_cosmic_theme, require_gtk


class LanderSimState:
    """Pure-Python 2D Powered Descent Lander physics & autopilot (headless-testable)."""

    def __init__(self, body_key: str = "moon") -> None:
        self.stars = generate_starfield(150, seed=69)
        self.body_key = body_key
        self.body: CelestialBody = BODIES[body_key]
        self.mode = "PID_AUTO"  # "MANUAL", "PID_AUTO", "SUICIDE_BURN"
        self.paused = False
        self.pid_vy = PIDController(kp=0.22, ki=0.025, kd=0.08, out_min=-1.0, out_max=1.0, integral_limit=5.0)
        self.pid_x = PIDController(kp=0.008, ki=0.0, kd=0.032, out_min=-0.42, out_max=0.42)
        self.reset(body_key)

    def reset(self, body_key: Optional[str] = None) -> None:
        if body_key and body_key in BODIES:
            self.body_key = body_key
            self.body = BODIES[body_key]

        self.time = 0.0
        self.dry_mass = 1_800.0  # kg
        self.fuel_mass = 1_400.0  # kg
        self.max_fuel = self.fuel_mass
        self.isp = 315.0  # s
        # Size engine for comfortable ~2.6 TWR at full mass on whichever world is chosen
        g = self.body.surface_gravity
        self.max_thrust = (self.dry_mass + self.fuel_mass) * g * 2.6
        self.inertia = 2_400.0  # kg*m^2
        self.rcs_torque = 2_800.0  # N*m

        # Start 420 m up, offset horizontally with initial drift
        self.pos = Vec2(-120.0, 420.0)
        self.vel = Vec2(16.0, -14.0)
        self.angle = -0.18  # rad from vertical (0 = upright, + = tilted right/CW? Let +angle = tilt CCW left)
        self.omega = 0.0  # rad/s
        self.throttle = 0.0
        self.rcs_cmd = 0.0  # -1..+1
        self.pad_x = 0.0
        self.pad_half_w = 34.0
        self.status = "FLYING"  # "FLYING", "LANDED", "CRASHED"
        self.status_detail = "Powered descent active"
        self.suicide_ignited = False
        self.pid_vy.reset()
        self.pid_x.reset()
        self.trail: Deque[Vec2] = deque(maxlen=360)
        self.vy_hist: Deque[float] = deque(maxlen=140)
        self.trail.append(self.pos)

    @property
    def total_mass(self) -> float:
        return self.dry_mass + self.fuel_mass

    def _run_autopilot(self, dt: float) -> Tuple[float, float]:
        g = self.body.surface_gravity
        mass = self.total_mass
        a_max = self.max_thrust / max(1.0, mass)
        alt = max(0.0, self.pos.y)
        a_net_up = max(0.5, a_max * 0.85 - g)

        # Horizontal PD guidance scaled to local gravity/thrust authority:
        # center over LZ-ALPHA high up, then null vx completely before final flare
        err_x = self.pad_x - self.pos.x
        target_vx = max(-12.0, min(12.0, err_x * 0.11)) if alt > 55.0 else 0.0
        desired_ax = (target_vx - self.vel.x) * 1.15
        a_ref = max(g, a_max * 0.5)
        max_tilt = 0.50 if alt > 14.0 else 0.22 if alt > 4.0 else 0.04
        sin_cmd = max(-0.55, min(0.55, desired_ax / max(0.5, a_ref)))
        desired_angle = max(-max_tilt, min(max_tilt, -math.asin(sin_cmd)))

        # Inner attitude PD controller
        ang_err = desired_angle - self.angle
        rcs_out = max(-1.0, min(1.0, ang_err * 5.5 - self.omega * 3.4))

        hover_thr = (g * mass) / max(1.0, self.max_thrust * max(0.45, math.cos(self.angle)))

        if self.mode == "SUICIDE_BURN":
            a_net = max(0.5, a_max * max(0.5, math.cos(self.angle)) - g)
            v_down = max(0.0, -self.vel.y)
            d_stop = (v_down * v_down) / (2.0 * a_net)
            if alt <= d_stop * 1.45 + 14.0 or alt < 42.0:
                self.suicide_ignited = True

            if not self.suicide_ignited:
                return (0.20 if abs(self.vel.x) > 2.5 and alt > 70.0 else 0.0), rcs_out

            target_vy = -(math.sqrt(max(0.0, 2.0 * a_net * 0.58 * max(0.0, alt - 1.5))) + 1.0)
            thr = hover_thr + self.pid_vy.update(target_vy - self.vel.y, dt) * 1.4
            return max(0.0, min(1.0, thr)), rcs_out

        # Smooth physics-scaled square-root braking curve (leaves 50% deceleration margin!)
        target_vy = -min(22.0, math.sqrt(max(0.0, 2.0 * a_net_up * 0.42 * max(0.0, alt - 1.5))) + 1.1)
        thr = hover_thr + self.pid_vy.update(target_vy - self.vel.y, dt) * 1.4
        return max(0.0, min(1.0, thr)), rcs_out

    def step(self, dt: float = 0.033) -> None:
        if self.paused or self.status != "FLYING":
            return

        if self.mode in ("PID_AUTO", "SUICIDE_BURN"):
            self.throttle, self.rcs_cmd = self._run_autopilot(dt)

        if self.fuel_mass <= 0.0:
            self.throttle = 0.0

        mass = self.total_mass
        g = self.body.surface_gravity

        # Thrust direction: angle=0 is straight up (+y), +angle is CCW (tilted left)
        thrust_dir = Vec2(-math.sin(self.angle), math.cos(self.angle))
        thrust_mag = self.max_thrust * max(0.0, min(1.0, self.throttle))
        if thrust_mag > 0.0 and self.fuel_mass > 0.0:
            mdot = thrust_mag / (self.isp * G0)
            burned = min(self.fuel_mass, mdot * dt)
            self.fuel_mass -= burned
            if burned < mdot * dt and mdot > 0.0:
                thrust_mag *= burned / (mdot * dt)

        f_thrust = thrust_dir * thrust_mag
        f_grav = Vec2(0.0, -mass * g)
        f_drag = drag_force(self.vel, max(0.0, self.pos.y), cd=0.85, area_m2=8.0, body=self.body)
        accel = (f_thrust + f_grav + f_drag) / max(1.0, mass)

        # Rotational dynamics
        alpha = (self.rcs_cmd * self.rcs_torque) / self.inertia
        self.omega += alpha * dt
        self.angle += self.omega * dt
        # Wrap angle to [-pi, pi]
        self.angle = (self.angle + math.pi) % (2.0 * math.pi) - math.pi

        # Semi-implicit Euler translation
        self.vel = self.vel + accel * dt
        self.pos = self.pos + self.vel * dt
        self.time += dt

        self.trail.append(self.pos)
        self.vy_hist.append(self.vel.y)

        # Ground contact check
        if self.pos.y <= 0.0:
            self.pos = Vec2(self.pos.x, 0.0)
            self.throttle = 0.0
            on_pad = abs(self.pos.x - self.pad_x) <= self.pad_half_w
            safe_v = abs(self.vel.y) <= 3.5 and abs(self.vel.x) <= 2.5
            safe_ang = abs(math.degrees(self.angle)) <= 12.0
            if safe_v and safe_ang:
                self.status = "LANDED"
                pad_tag = "ON PAD!" if on_pad else f"{abs(self.pos.x):.0f}m off pad"
                self.status_detail = f"SAFE TOUCHDOWN ({pad_tag}) vy={self.vel.y:.2f} m/s, fuel={self.fuel_mass:.0f} kg"
            else:
                self.status = "CRASHED"
                self.status_detail = f"HARD IMPACT vy={self.vel.y:.1f} m/s, vx={self.vel.x:.1f} m/s, tilt={math.degrees(self.angle):.1f} deg"
            self.vel = Vec2()
            self.omega = 0.0

    def handle_command(self, cmd: str, args: List[str]) -> str:
        c = cmd.lower()
        if c == "autopilot" and args:
            a = args[0].lower()
            self.mode = "PID_AUTO" if a in ("on", "pid", "1", "true") else "SUICIDE_BURN" if a == "suicide" else "MANUAL"
            return f"mode={self.mode}"
        if c == "mode" and args:
            m = args[0].upper()
            if m in ("MANUAL", "PID_AUTO", "SUICIDE_BURN"):
                self.mode = m
                return f"mode={self.mode}"
        if c == "throttle" and args:
            self.mode = "MANUAL"
            self.throttle = max(0.0, min(1.0, float(args[0])))
            return f"throttle={self.throttle:.2f}"
        if c == "reset":
            self.reset(args[0].lower() if args else self.body_key)
            return f"reset ({self.body.name})"
        if c == "pause":
            self.paused = True
            return "paused"
        if c == "resume":
            self.paused = False
            return "resumed"
        return f"unknown command: {cmd}"

    def telemetry(self) -> dict:
        g = self.body.surface_gravity
        twr = (self.max_thrust * self.throttle) / max(1.0, self.total_mass * g)
        return {
            "body": self.body.name,
            "mode": self.mode,
            "status": self.status,
            "time_s": round(self.time, 2),
            "altitude_m": round(self.pos.y, 2),
            "x_m": round(self.pos.x, 2),
            "vx_mps": round(self.vel.x, 2),
            "vy_mps": round(self.vel.y, 2),
            "tilt_deg": round(math.degrees(self.angle), 2),
            "throttle_pct": round(self.throttle * 100.0, 1),
            "fuel_kg": round(self.fuel_mass, 1),
            "twr": round(twr, 2),
        }

    def render(self, ctx, width: float, height: float) -> None:
        import cairo  # type: ignore

        draw_space_background(ctx, width, height, self.stars)

        # Map world coordinates: ground at height - 70, x=0 at center, y=460 near top
        ground_y = height - 72.0
        scale = min((width - 80.0) / 480.0, (ground_y - 45.0) / 480.0)
        scale = max(0.55, scale)

        def w2s(pt: Vec2) -> Tuple[float, float]:
            return (width * 0.5 + pt.x * scale, ground_y - pt.y * scale)

        # Terrain surface
        ctx.save()
        surf_col = self.body.color_rgb
        ctx.set_source_rgb(surf_col[0] * 0.30, surf_col[1] * 0.30, surf_col[2] * 0.35)
        ctx.rectangle(0, ground_y, width, height - ground_y)
        ctx.fill()
        ctx.set_source_rgba(surf_col[0], surf_col[1], surf_col[2], 0.85)
        ctx.set_line_width(2.0)
        ctx.move_to(0, ground_y)
        ctx.line_to(width, ground_y)
        ctx.stroke()

        # Landing pad
        px0, _ = w2s(Vec2(self.pad_x - self.pad_half_w, 0.0))
        px1, _ = w2s(Vec2(self.pad_x + self.pad_half_w, 0.0))
        ctx.set_source_rgb(*COLORS["mint"])
        ctx.set_line_width(5.0)
        ctx.move_to(px0, ground_y)
        ctx.line_to(px1, ground_y)
        ctx.stroke()
        ctx.select_font_face("DejaVu Sans Mono", cairo.FONT_SLANT_NORMAL, cairo.FONT_WEIGHT_BOLD)
        ctx.set_font_size(10.0)
        ctx.move_to((px0 + px1) * 0.5 - 32, ground_y + 18)
        ctx.show_text("LZ-ALPHA")
        ctx.restore()

        # Flight trail
        if len(self.trail) >= 2:
            ctx.save()
            ctx.set_source_rgba(*COLORS["accent_hi"], 0.65)
            ctx.set_line_width(1.6)
            for i, p in enumerate(self.trail):
                sx, sy = w2s(p)
                ctx.move_to(sx, sy) if i == 0 else ctx.line_to(sx, sy)
            ctx.stroke()
            ctx.restore()

        # Lander geometry
        lx, ly = w2s(self.pos)
        ctx.save()
        ctx.translate(lx, ly - 10.0)
        ctx.rotate(-self.angle)

        # Exhaust plume
        if self.throttle > 0.01 and self.fuel_mass > 0.0 and self.status == "FLYING":
            plume_len = 14.0 + 42.0 * self.throttle
            ctx.set_source_rgba(*COLORS["amber"], 0.88)
            ctx.move_to(-6, 9)
            ctx.line_to(0, 9 + plume_len)
            ctx.line_to(6, 9)
            ctx.close_path()
            ctx.fill()
            ctx.set_source_rgba(1.0, 0.96, 0.80, 0.9)
            ctx.move_to(-3, 9)
            ctx.line_to(0, 9 + plume_len * 0.55)
            ctx.line_to(3, 9)
            ctx.close_path()
            ctx.fill()

        # Landing legs
        ctx.set_source_rgb(*COLORS["text_muted"])
        ctx.set_line_width(2.0)
        ctx.move_to(-8, 4)
        ctx.line_to(-15, 13)
        ctx.move_to(8, 4)
        ctx.line_to(15, 13)
        ctx.stroke()

        # Descent stage + ascent cabin
        ctx.set_source_rgb(*COLORS["gold"])
        ctx.rectangle(-9, -2, 18, 10)
        ctx.fill()
        ctx.set_source_rgb(*COLORS["text"])
        ctx.move_to(-7, -2)
        ctx.line_to(-5, -12)
        ctx.line_to(5, -12)
        ctx.line_to(7, -2)
        ctx.close_path()
        ctx.fill()
        ctx.restore()

        # Vector HUD around lander
        if self.vel.mag() > 0.3:
            draw_arrow(ctx, lx, ly - 10, lx + self.vel.x * 2.8, ly - 10 - self.vel.y * 2.8, COLORS["mint"], width=2.0, label="v")
        if self.throttle > 0.02 and self.status == "FLYING":
            td = Vec2(-math.sin(self.angle), math.cos(self.angle))
            tlen = 48.0 * self.throttle
            draw_arrow(ctx, lx, ly - 10, lx + td.x * tlen, ly - 10 - td.y * tlen, COLORS["amber"], width=2.2, label="T")

        # Telemetry HUD
        t = self.telemetry()
        stat_col = COLORS["green"] if self.status == "LANDED" else COLORS["coral"] if self.status == "CRASHED" else COLORS["accent_hi"]
        hud = [
            (f"Status  : {self.status:<10}  Mode: {self.mode}", stat_col),
            (f"Alt     : {t['altitude_m']:7.1f} m    X : {t['x_m']:+6.1f} m", COLORS["text"]),
            (f"Vel     : vx={t['vx_mps']:+5.1f}  vy={t['vy_mps']:+6.1f} m/s", COLORS["mint"]),
            (f"Tilt    : {t['tilt_deg']:+6.1f} deg   Thr: {t['throttle_pct']:5.1f}%  TWR: {t['twr']:.2f}", COLORS["amber"]),
            (f"Fuel    : {self.fuel_mass:6.0f} / {self.max_fuel:.0f} kg  (g={self.body.surface_gravity:.2f} m/s^2)", COLORS["violet"]),
            (f"{self.status_detail}", COLORS["text_muted"]),
        ]
        draw_hud_box(ctx, 14, 14, hud, title=f"POWERED DESCENT LANDER :: {self.body.name.upper()}")
        draw_sparkline(ctx, 14, height - 155, 230, 70, list(self.vy_hist), COLORS["mint"], title="Vertical Speed vy (m/s)")


def run_lander_sim(use_bus: bool = True) -> int:
    Gtk, Gdk, GLib, cairo = require_gtk()
    apply_cosmic_theme()

    state = LanderSimState("moon")
    bus: Optional[BusClient] = None
    if use_bus:
        bus = BusClient(source="lander_sim", subscribe_prefixes=["cmd.lander"])
        bus.connect(timeout=0.15)

    win = Gtk.Window(title="Space Lab 4 :: Powered Descent Lander (PID & Suicide Burn)")
    win.set_default_size(1080, 680)
    win.set_resizable(True)

    hbox = Gtk.Box(orientation=Gtk.Orientation.HORIZONTAL, spacing=0)
    win.add(hbox)

    area = Gtk.DrawingArea()
    area.set_hexpand(True)
    area.set_vexpand(True)
    hbox.pack_start(area, True, True, 0)

    side_scroll = Gtk.ScrolledWindow()
    side_scroll.set_policy(Gtk.PolicyType.NEVER, Gtk.PolicyType.AUTOMATIC)
    side_scroll.set_size_request(260, -1)
    side = Gtk.Box(orientation=Gtk.Orientation.VERTICAL, spacing=8)
    side.get_style_context().add_class("cosmic-sidebar")
    side_scroll.add(side)
    hbox.pack_end(side_scroll, False, False, 0)

    def add_section(txt: str) -> None:
        l = Gtk.Label(xalign=0.0, label=txt)
        l.get_style_context().add_class("cosmic-section")
        side.pack_start(l, False, False, 0)

    add_section("WORLD & FLIGHT MODE")
    world_cb = Gtk.ComboBoxText()
    for k, lbl in (("moon", "Moon (1.62 m/s^2, Vacuum)"), ("mars", "Mars (3.72 m/s^2, Thin Air)"), ("earth", "Earth (9.81 m/s^2, Dense Air)")):
        world_cb.append(k, lbl)
    world_cb.set_active_id("moon")
    world_cb.connect("changed", lambda cb: state.reset(cb.get_active_id() or "moon"))
    side.pack_start(world_cb, False, False, 0)

    mode_cb = Gtk.ComboBoxText()
    for k, lbl in (("PID_AUTO", "PID Smooth Autopilot"), ("SUICIDE_BURN", "Suicide Burn (Hover-Slam)"), ("MANUAL", "Manual Pilot (W/S/A/D)")):
        mode_cb.append(k, lbl)
    mode_cb.set_active_id("PID_AUTO")
    mode_cb.connect("changed", lambda cb: setattr(state, "mode", cb.get_active_id() or "PID_AUTO"))
    side.pack_start(mode_cb, False, False, 0)

    add_section("VERTICAL PID TUNING")
    for name, attr, lo, hi, step in (("Kp", "kp", 0.02, 0.80, 0.02), ("Ki", "ki", 0.0, 0.15, 0.005), ("Kd", "kd", 0.0, 0.30, 0.01)):
        lbl = Gtk.Label(xalign=0.0, label=f"{name}: {getattr(state.pid_vy, attr):.3f}")
        sc = Gtk.Scale.new_with_range(Gtk.Orientation.HORIZONTAL, lo, hi, step)
        sc.set_value(getattr(state.pid_vy, attr))
        sc.set_draw_value(False)

        def on_val(s, a=attr, l=lbl, n=name):
            setattr(state.pid_vy, a, s.get_value())
            l.set_text(f"{n}: {s.get_value():.3f}")

        sc.connect("value-changed", on_val)
        side.pack_start(lbl, False, False, 0)
        side.pack_start(sc, False, False, 0)

    add_section("CONTROLS")
    b_pause = Gtk.Button(label="Pause / Resume [Space]")
    b_pause.connect("clicked", lambda *_: setattr(state, "paused", not state.paused))
    b_reset = Gtk.Button(label="Drop Again [R]")
    b_reset.get_style_context().add_class("cosmic-primary")
    b_reset.connect("clicked", lambda *_: state.reset(state.body_key))
    side.pack_start(b_pause, False, False, 0)
    side.pack_start(b_reset, False, False, 0)

    tip = Gtk.Label(
        xalign=0.0,
        label="Manual keys:\n  W / Up   : Throttle up\n  S / Down : Throttle down\n  A / D    : Tilt left / right\nSafe landing: |vy|<=3.5, |vx|<=2.5, tilt<=12 deg.",
    )
    tip.set_line_wrap(True)
    tip.set_max_width_chars(28)
    tip.get_style_context().add_class("cosmic-subtitle")
    side.pack_end(tip, False, False, 0)

    keys = set()

    def on_key_press(_w, ev):
        k = (Gdk.keyval_name(ev.keyval) or "").lower()
        if k == "space":
            state.paused = not state.paused
            return True
        if k == "r":
            state.reset(state.body_key)
            return True
        keys.add(k)
        return False

    def on_key_release(_w, ev):
        keys.discard((Gdk.keyval_name(ev.keyval) or "").lower())
        return False

    win.connect("key-press-event", on_key_press)
    win.connect("key-release-event", on_key_release)
    area.connect("draw", lambda _w, ctx: (state.render(ctx, area.get_allocation().width, area.get_allocation().height), False)[1])

    tick_counter = [0]

    def tick():
        if state.mode == "MANUAL":
            if "w" in keys or "up" in keys:
                state.throttle = min(1.0, state.throttle + 0.04)
            if "s" in keys or "down" in keys:
                state.throttle = max(0.0, state.throttle - 0.04)
            state.rcs_cmd = (1.0 if ("a" in keys or "left" in keys) else 0.0) - (
                1.0 if ("d" in keys or "right" in keys) else 0.0
            )
        state.step(0.033)
        tick_counter[0] += 1
        if bus is not None:
            for msg in bus.poll():
                p = msg.get("payload", {})
                state.handle_command(str(p.get("command", "")), [str(a) for a in p.get("args", [])])
                mode_cb.set_active_id(state.mode)
            if tick_counter[0] % 3 == 0:
                bus.publish("telem.lander", state.telemetry())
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
