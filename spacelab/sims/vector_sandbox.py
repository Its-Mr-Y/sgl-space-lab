"""Simulator 1: Thrust, Vectors & Forces Lab (GTK3 + Cairo).

Teaches:
  - Vectors (magnitude, direction, components)
  - Newton's Second Law (F_net = m * a)
  - Thrust-to-Weight Ratio (TWR)
  - Dot product (F_thrust . v_hat -> instantaneous power / speed change)
  - Cross product (r x F -> torque / turning curvature)
  - Drag vs. vacuum motion
"""
from __future__ import annotations

import math
from collections import deque
from typing import Deque, List, Optional, Tuple

from spacelab.bus.client import BusClient
from spacelab.core.vec import Vec2
from spacelab.ui.canvas import (
    Viewport2D,
    draw_arrow,
    draw_grid,
    draw_hud_box,
    draw_planet,
    draw_space_background,
    draw_sparkline,
    generate_starfield,
)
from spacelab.ui.theme import COLORS, apply_cosmic_theme, require_gtk


class VectorSandboxState:
    """Pure-Python simulation state for the Thrust & Vectors Lab (headless-testable)."""

    def __init__(self) -> None:
        self.stars = generate_starfield(130, seed=41)
        self.viewport = Viewport2D(center=Vec2(0.0, 0.0), scale_px_per_unit=14.0)
        self.reset()

    def reset(self) -> None:
        self.time = 0.0
        self.mass = 120.0  # kg
        self.pos = Vec2(-12.0, 0.0)
        self.vel = Vec2(0.0, 5.5)
        self.thrust = Vec2(0.0, 0.0)  # N
        self.max_thrust = 900.0  # N
        self.gravity_mode = "central"  # "off", "down", "central"
        self.gravity_strength = 450.0  # mu for central, or g*45 for down
        self.drag_coeff = 0.0
        self.paused = False
        self.show_components = True
        self.trail: Deque[Vec2] = deque(maxlen=260)
        self.speed_hist: Deque[float] = deque(maxlen=120)
        self.last_f_grav = Vec2()
        self.last_f_drag = Vec2()
        self.last_f_net = Vec2()
        self.trail.append(self.pos)

    def compute_forces(self) -> Tuple[Vec2, Vec2, Vec2]:
        # Gravity
        if self.gravity_mode == "down":
            f_grav = Vec2(0.0, -self.mass * 9.81 * (self.gravity_strength / 450.0))
        elif self.gravity_mode == "central":
            r_sq = self.pos.mag_sq() + 1.8  # softened core so spacecraft never divides by zero
            r = math.sqrt(r_sq)
            f_grav = self.pos * (-self.mass * self.gravity_strength / (r_sq * r))
        else:
            f_grav = Vec2(0.0, 0.0)

        # Quadratic aerodynamic drag: F_d = -c * |v| * v
        speed = self.vel.mag()
        f_drag = self.vel * (-self.drag_coeff * speed) if self.drag_coeff > 0.0 else Vec2()

        f_net = self.thrust + f_grav + f_drag
        return f_grav, f_drag, f_net

    def step(self, dt: float) -> None:
        if self.paused:
            return
        f_grav, f_drag, f_net = self.compute_forces()
        accel = f_net / max(1.0, self.mass)
        # Semi-implicit Euler
        self.vel = self.vel + accel * dt
        self.pos = self.pos + self.vel * dt
        self.time += dt

        # Soft arena wrap only when gravity is off/down and far away
        if self.gravity_mode != "central":
            lim = 32.0
            x, y = self.pos.x, self.pos.y
            vx, vy = self.vel.x, self.vel.y
            if abs(x) > lim:
                x = math.copysign(lim, x)
                vx = -vx * 0.7
            if abs(y) > 20.0:
                y = math.copysign(20.0, y)
                vy = -vy * 0.7
            self.pos, self.vel = Vec2(x, y), Vec2(vx, vy)

        self.last_f_grav = f_grav
        self.last_f_drag = f_drag
        self.last_f_net = f_net
        self.trail.append(self.pos)
        self.speed_hist.append(self.vel.mag())

    def handle_command(self, cmd: str, args: List[str]) -> str:
        c = cmd.lower()
        if c == "thrust" and len(args) >= 2:
            self.thrust = Vec2(float(args[0]), float(args[1])).clamp_mag(self.max_thrust * 2.0)
            return f"thrust set to {self.thrust}"
        if c == "gravity" and args:
            mode = args[0].lower()
            if mode in ("off", "down", "central"):
                self.gravity_mode = mode
                return f"gravity={mode}"
        if c == "pause":
            self.paused = True
            return "paused"
        if c == "resume":
            self.paused = False
            return "resumed"
        if c == "reset":
            self.reset()
            return "reset"
        return f"unknown command: {cmd}"

    def telemetry(self) -> dict:
        speed = self.vel.mag()
        v_hat = self.vel.normalized()
        power_w = self.thrust.dot(self.vel)
        prograde_f = self.thrust.dot(v_hat) if speed > 1e-6 else 0.0
        torque_z = self.pos.cross(self.last_f_net)
        twr = self.thrust.mag() / max(1e-6, self.last_f_grav.mag()) if self.last_f_grav.mag() > 1e-6 else 0.0
        return {
            "time_s": round(self.time, 2),
            "speed_mps": round(speed, 3),
            "mass_kg": round(self.mass, 1),
            "thrust_n": round(self.thrust.mag(), 1),
            "net_force_n": round(self.last_f_net.mag(), 1),
            "accel_mps2": round(self.last_f_net.mag() / max(1.0, self.mass), 3),
            "power_w": round(power_w, 1),
            "prograde_thrust_n": round(prograde_f, 1),
            "torque_nm": round(torque_z, 1),
            "twr": round(twr, 2),
            "gravity_mode": self.gravity_mode,
        }

    def render(self, ctx, width: float, height: float) -> None:
        import cairo  # type: ignore

        draw_space_background(ctx, width, height, self.stars)
        cx, cy = self.viewport.world_to_screen(Vec2(0.0, 0.0), width, height)
        draw_grid(ctx, width, height, cx, cy, spacing_px=self.viewport.scale * 4.0)

        if self.gravity_mode == "central":
            draw_planet(ctx, cx, cy, radius_px=26.0, color=COLORS["accent"], atmosphere=True, label="Gravity Well")

        # Trajectory trail
        if len(self.trail) >= 2:
            ctx.save()
            ctx.set_line_width(1.8)
            pts = list(self.trail)
            for i in range(1, len(pts)):
                alpha = 0.12 + 0.65 * (i / len(pts))
                ctx.set_source_rgba(*COLORS["accent_hi"], alpha)
                x0, y0 = self.viewport.world_to_screen(pts[i - 1], width, height)
                x1, y1 = self.viewport.world_to_screen(pts[i], width, height)
                ctx.move_to(x0, y0)
                ctx.line_to(x1, y1)
                ctx.stroke()
            ctx.restore()

        sx, sy = self.viewport.world_to_screen(self.pos, width, height)

        # Force vector scaling (pixels per Newton)
        f_scale = 0.095
        v_scale = 8.5

        f_grav, f_drag, f_net = self.compute_forces()

        # Draw component decomposition of thrust if enabled
        if self.show_components and self.thrust.mag() > 1.0:
            ctx.save()
            ctx.set_dash([4.0, 4.0])
            ctx.set_line_width(1.2)
            ctx.set_source_rgba(*COLORS["amber"], 0.55)
            tx = sx + self.thrust.x * f_scale
            ty = sy - self.thrust.y * f_scale
            ctx.move_to(sx, sy)
            ctx.line_to(tx, sy)
            ctx.line_to(tx, ty)
            ctx.stroke()
            ctx.restore()

        # Gravity vector (coral)
        if f_grav.mag() > 1.0:
            draw_arrow(
                ctx, sx, sy, sx + f_grav.x * f_scale, sy - f_grav.y * f_scale,
                COLORS["coral"], width=2.2, label=f"Fg {f_grav.mag():.0f}N",
            )
        # Drag vector (violet)
        if f_drag.mag() > 1.0:
            draw_arrow(
                ctx, sx, sy, sx + f_drag.x * f_scale, sy - f_drag.y * f_scale,
                COLORS["violet"], width=2.0, label=f"Fd {f_drag.mag():.0f}N",
            )
        # Thrust vector (amber)
        if self.thrust.mag() > 1.0:
            draw_arrow(
                ctx, sx, sy, sx + self.thrust.x * f_scale, sy - self.thrust.y * f_scale,
                COLORS["amber"], width=2.8, label=f"Ft {self.thrust.mag():.0f}N",
            )
        # Net force resultant (gold)
        if f_net.mag() > 1.0:
            draw_arrow(
                ctx, sx, sy, sx + f_net.x * f_scale, sy - f_net.y * f_scale,
                COLORS["gold"], width=2.4, label=f"Fnet {f_net.mag():.0f}N",
            )
        # Velocity vector (mint)
        if self.vel.mag() > 0.05:
            draw_arrow(
                ctx, sx, sy, sx + self.vel.x * v_scale, sy - self.vel.y * v_scale,
                COLORS["mint"], width=2.4, label=f"v {self.vel.mag():.1f}m/s",
            )

        # Spacecraft marker
        ctx.save()
        ctx.translate(sx, sy)
        heading = self.thrust.angle() if self.thrust.mag() > 1.0 else self.vel.angle()
        ctx.rotate(-heading)
        # Thruster plume
        if self.thrust.mag() > 5.0:
            plume = 10.0 + 18.0 * min(1.0, self.thrust.mag() / self.max_thrust)
            ctx.set_source_rgba(*COLORS["amber"], 0.85)
            ctx.move_to(-9, -4)
            ctx.line_to(-9 - plume, 0)
            ctx.line_to(-9, 4)
            ctx.close_path()
            ctx.fill()
        ctx.set_source_rgb(*COLORS["text"])
        ctx.move_to(11, 0)
        ctx.line_to(-8, -7)
        ctx.line_to(-5, 0)
        ctx.line_to(-8, 7)
        ctx.close_path()
        ctx.fill()
        ctx.restore()

        # Telemetry HUD
        t = self.telemetry()
        ke = 0.5 * self.mass * self.vel.mag_sq()
        hud_lines = [
            (f"r = ({self.pos.x:+6.2f}, {self.pos.y:+6.2f}) m", COLORS["text"]),
            (f"v = ({self.vel.x:+6.2f}, {self.vel.y:+6.2f}) m/s  (|v|={t['speed_mps']:.2f})", COLORS["mint"]),
            (f"F_thrust = {t['thrust_n']:6.1f} N   F_net = {t['net_force_n']:6.1f} N", COLORS["amber"]),
            (f"a = F/m  = {t['accel_mps2']:6.2f} m/s^2  (m={self.mass:.0f} kg)", COLORS["gold"]),
            (f"Dot (Ft.v)  Power = {t['power_w']:+8.1f} W", COLORS["accent_hi"]),
            (f"Cross (rxF) Torque= {t['torque_nm']:+8.1f} N*m", COLORS["violet"]),
            (f"KE = 0.5*m*v^2    = {ke:8.1f} J   TWR={t['twr']:.2f}", COLORS["text_muted"]),
            ("Drag canvas or WASD/Arrows to aim thrust", COLORS["text_muted"]),
        ]
        draw_hud_box(ctx, 14, 14, hud_lines, title="VECTORS & FORCES (F = ma)")
        draw_sparkline(ctx, 14, height - 92, 240, 76, list(self.speed_hist), COLORS["mint"], title="Speed |v| (m/s)")


def run_vector_sandbox(use_bus: bool = True) -> int:
    Gtk, Gdk, GLib, cairo = require_gtk()
    apply_cosmic_theme()

    state = VectorSandboxState()
    bus: Optional[BusClient] = None
    if use_bus:
        bus = BusClient(source="vector_sandbox", subscribe_prefixes=["cmd.vectors"])
        bus.connect(timeout=0.15)

    win = Gtk.Window(title="Space Lab 1 :: Thrust, Vectors & Forces")
    win.set_default_size(1060, 680)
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

    # Sidebar (scrollable for quadrant tiling!)
    side_scroll = Gtk.ScrolledWindow()
    side_scroll.set_policy(Gtk.PolicyType.NEVER, Gtk.PolicyType.AUTOMATIC)
    side_scroll.set_size_request(255, -1)
    side = Gtk.Box(orientation=Gtk.Orientation.VERTICAL, spacing=8)
    side.get_style_context().add_class("cosmic-sidebar")
    side_scroll.add(side)
    hbox.pack_end(side_scroll, False, False, 0)

    def add_section(text: str) -> None:
        lbl = Gtk.Label(xalign=0.0, label=text)
        lbl.get_style_context().add_class("cosmic-section")
        side.pack_start(lbl, False, False, 0)

    add_section("SPACECRAFT MASS & DRAG")
    mass_lbl = Gtk.Label(xalign=0.0, label="Mass: 120 kg")
    mass_scale = Gtk.Scale.new_with_range(Gtk.Orientation.HORIZONTAL, 20, 600, 10)
    mass_scale.set_value(state.mass)
    mass_scale.set_draw_value(False)

    def on_mass(sc):
        state.mass = sc.get_value()
        mass_lbl.set_text(f"Mass: {state.mass:.0f} kg")

    mass_scale.connect("value-changed", on_mass)
    side.pack_start(mass_lbl, False, False, 0)
    side.pack_start(mass_scale, False, False, 0)

    drag_lbl = Gtk.Label(xalign=0.0, label="Drag Coeff: 0.00 (Vacuum)")
    drag_scale = Gtk.Scale.new_with_range(Gtk.Orientation.HORIZONTAL, 0.0, 4.0, 0.1)
    drag_scale.set_value(0.0)
    drag_scale.set_draw_value(False)

    def on_drag(sc):
        state.drag_coeff = sc.get_value()
        tag = "Vacuum" if state.drag_coeff == 0 else "Atmosphere"
        drag_lbl.set_text(f"Drag Coeff: {state.drag_coeff:.1f} ({tag})")

    drag_scale.connect("value-changed", on_drag)
    side.pack_start(drag_lbl, False, False, 0)
    side.pack_start(drag_scale, False, False, 0)

    add_section("GRAVITY FIELD")
    grav_combo = Gtk.ComboBoxText()
    for g_id, g_name in (("central", "Central Planet (1/r^2)"), ("down", "Uniform Downward (g)"), ("off", "Deep Space (Zero-G)")):
        grav_combo.append(g_id, g_name)
    grav_combo.set_active_id("central")
    grav_combo.connect("changed", lambda cb: setattr(state, "gravity_mode", cb.get_active_id() or "central"))
    side.pack_start(grav_combo, False, False, 0)

    add_section("QUICK MANEUVERS")
    b_pro = Gtk.Button(label="Pulse Prograde (+v)")
    b_pro.connect("clicked", lambda *_: setattr(state, "vel", state.vel + state.vel.normalized() * 1.5))
    b_ret = Gtk.Button(label="Pulse Retrograde (-v)")
    b_ret.connect("clicked", lambda *_: setattr(state, "vel", state.vel - state.vel.normalized() * 1.5))
    b_zero = Gtk.Button(label="Cut Thrust (0 N)")
    b_zero.connect("clicked", lambda *_: setattr(state, "thrust", Vec2()))
    b_pause = Gtk.Button(label="Pause / Resume")
    b_pause.connect("clicked", lambda *_: setattr(state, "paused", not state.paused))
    b_reset = Gtk.Button(label="Reset Sandbox")
    b_reset.get_style_context().add_class("cosmic-primary")
    b_reset.connect("clicked", lambda *_: state.reset())

    for b in (b_pro, b_ret, b_zero, b_pause, b_reset):
        side.pack_start(b, False, False, 0)

    comp_chk = Gtk.CheckButton(label="Show Fx / Fy components")
    comp_chk.set_active(True)
    comp_chk.connect("toggled", lambda chk: setattr(state, "show_components", chk.get_active()))
    side.pack_start(comp_chk, False, False, 0)

    tip = Gtk.Label(
        xalign=0.0,
        label="Mouse: click/drag on space canvas to aim continuous thrust.\nKeys: W/A/S/D or Arrows fire thrust, Space pauses, R resets.",
    )
    tip.set_line_wrap(True)
    tip.set_max_width_chars(28)
    tip.get_style_context().add_class("cosmic-subtitle")
    side.pack_end(tip, False, False, 0)

    # Mouse dragging sets thrust vector from spacecraft to cursor
    dragging = [False]
    pressed_keys = set()

    def update_drag_thrust(x: float, y: float) -> None:
        alloc = area.get_allocation()
        sx, sy = state.viewport.world_to_screen(state.pos, alloc.width, alloc.height)
        vec = Vec2((x - sx) / 0.095, -(y - sy) / 0.095).clamp_mag(state.max_thrust)
        state.thrust = vec

    def on_press(_w, ev):
        if ev.button == 1:
            dragging[0] = True
            update_drag_thrust(ev.x, ev.y)
        return True

    def on_motion(_w, ev):
        if dragging[0]:
            update_drag_thrust(ev.x, ev.y)
        return True

    def on_release(_w, ev):
        if ev.button == 1:
            dragging[0] = False
        return True

    def on_scroll(_w, ev):
        if ev.direction == Gdk.ScrollDirection.UP:
            state.viewport.scale = min(40.0, state.viewport.scale * 1.12)
        elif ev.direction == Gdk.ScrollDirection.DOWN:
            state.viewport.scale = max(5.0, state.viewport.scale / 1.12)
        return True

    area.connect("button-press-event", on_press)
    area.connect("motion-notify-event", on_motion)
    area.connect("button-release-event", on_release)
    area.connect("scroll-event", on_scroll)

    def on_key_press(_w, ev):
        name = Gdk.keyval_name(ev.keyval) or ""
        if name == "space":
            state.paused = not state.paused
            return True
        if name.lower() == "r":
            state.reset()
            return True
        pressed_keys.add(name.lower())
        return False

    def on_key_release(_w, ev):
        name = (Gdk.keyval_name(ev.keyval) or "").lower()
        pressed_keys.discard(name)
        if not dragging[0] and not (pressed_keys & {"w", "a", "s", "d", "up", "down", "left", "right"}):
            state.thrust = Vec2()
        return False

    win.connect("key-press-event", on_key_press)
    win.connect("key-release-event", on_key_release)
    area.connect("draw", lambda _w, ctx: (state.render(ctx, area.get_allocation().width, area.get_allocation().height), False)[1])

    tick_counter = [0]

    def tick():
        if not dragging[0]:
            kx = (1.0 if ("d" in pressed_keys or "right" in pressed_keys) else 0.0) - (
                1.0 if ("a" in pressed_keys or "left" in pressed_keys) else 0.0
            )
            ky = (1.0 if ("w" in pressed_keys or "up" in pressed_keys) else 0.0) - (
                1.0 if ("s" in pressed_keys or "down" in pressed_keys) else 0.0
            )
            if kx != 0.0 or ky != 0.0:
                state.thrust = Vec2(kx, ky).normalized() * (state.max_thrust * 0.75)

        state.step(1.0 / 30.0)
        tick_counter[0] += 1
        if bus is not None:
            for msg in bus.poll():
                p = msg.get("payload", {})
                state.handle_command(str(p.get("command", "")), [str(a) for a in p.get("args", [])])
            if tick_counter[0] % 3 == 0:
                bus.publish("telem.vectors", state.telemetry())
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
