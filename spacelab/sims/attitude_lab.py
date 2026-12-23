"""Simulator 5: Spacecraft ADCS & 3D Wireframe Satellite (Zero-GPU 2D Cairo).

Projects a full 3D CubeSat / SmallSat (bus, gridded solar wings, dish antenna,
body axes, and target ghost orientation) directly onto 2D Cairo without OpenGL!

Teaches:
  - 3D attitude representation with unit Quaternions (no gimbal lock!)
  - Reaction wheels vs. RCS cold-gas thrusters
  - Angular momentum conservation & wheel saturation under disturbance torque
  - Momentum desaturation ("dumping") using external RCS thrusters
"""
from __future__ import annotations

import math
from collections import deque
from typing import Deque, List, Optional, Tuple

from spacelab.bus.client import BusClient
from spacelab.core.attitude import SpacecraftADCS
from spacelab.core.vec import Quaternion, Vec3
from spacelab.ui.canvas import (
    draw_hud_box,
    draw_space_background,
    draw_sparkline,
    generate_starfield,
)
from spacelab.ui.theme import COLORS, apply_cosmic_theme, require_gtk


def _box_edges(cx: float, cy: float, cz: float, sx: float, sy: float, sz: float) -> List[Tuple[Vec3, Vec3]]:
    hx, hy, hz = sx * 0.5, sy * 0.5, sz * 0.5
    verts = [
        Vec3(cx + dx, cy + dy, cz + dz)
        for dx in (-hx, hx)
        for dy in (-hy, hy)
        for dz in (-hz, hz)
    ]
    idx_pairs = [
        (0, 1), (0, 2), (0, 4), (1, 3), (1, 5), (2, 3),
        (2, 6), (3, 7), (4, 5), (4, 6), (5, 7), (6, 7),
    ]
    return [(verts[a], verts[b]) for a, b in idx_pairs]


class AttitudeLabState:
    """Pure-Python 3D ADCS simulator + zero-GPU perspective wireframe renderer."""

    def __init__(self) -> None:
        self.stars = generate_starfield(150, seed=512)
        self.adcs = SpacecraftADCS()
        self.paused = False
        self.disturbance_on = False
        self.target_euler_deg = [20.0, -15.0, 35.0]
        self.err_hist: Deque[float] = deque(maxlen=140)
        self.bus_edges = _box_edges(0.0, 0.0, 0.0, 1.0, 1.15, 0.9)
        self.wing_l = _box_edges(-1.7, 0.0, 0.0, 2.0, 0.75, 0.06)
        self.wing_r = _box_edges(1.7, 0.0, 0.0, 2.0, 0.75, 0.06)
        self.reset()

    def reset(self) -> None:
        self.adcs = SpacecraftADCS()
        self.adcs.omega = Vec3(0.45, -0.35, 0.50)
        self.set_target_deg(*self.target_euler_deg)
        self.err_hist.clear()

    def set_target_deg(self, roll: float, pitch: float, yaw: float) -> None:
        self.target_euler_deg = [roll, pitch, yaw]
        self.adcs.target = Quaternion.from_euler_zyx(
            math.radians(roll), math.radians(pitch), math.radians(yaw)
        )

    def inject_tumble(self) -> None:
        self.adcs.omega = self.adcs.omega + Vec3(0.85, -0.65, 0.95)

    def step(self, dt: float = 0.033) -> dict:
        if self.paused:
            return self.telemetry()
        self.adcs.disturbance_torque = Vec3(0.014, -0.010, 0.012) if self.disturbance_on else Vec3()
        telem = self.adcs.step(dt)
        self.err_hist.append(telem["pointing_error_deg"])
        return telem

    def handle_command(self, cmd: str, args: List[str]) -> str:
        c = cmd.lower()
        if c == "target" and len(args) >= 3:
            self.set_target_deg(float(args[0]), float(args[1]), float(args[2]))
            return f"target={self.target_euler_deg}"
        if c == "mode" and args:
            m = args[0].upper()
            if m in ("MANUAL", "RW_POINT", "DETUMBLE", "DESATURATE"):
                self.adcs.mode = m
                return f"mode={m}"
        if c == "tumble":
            self.inject_tumble()
            return "tumble injected"
        if c == "reset":
            self.reset()
            return "reset"
        return f"unknown command: {cmd}"

    def telemetry(self) -> dict:
        roll, pitch, yaw = self.adcs.attitude.to_euler_zyx()
        sat = self.adcs.wheel_saturation_fracs()
        return {
            "mode": self.adcs.mode,
            "pointing_error_deg": round(self.adcs.pointing_error_deg(), 2),
            "roll_deg": round(math.degrees(roll), 1),
            "pitch_deg": round(math.degrees(pitch), 1),
            "yaw_deg": round(math.degrees(yaw), 1),
            "rw_sat_pct": [round(s * 100.0, 1) for s in sat],
            "rcs_fuel_kg": round(self.adcs.rcs_fuel_kg, 3),
            "disturbance": self.disturbance_on,
        }

    def _project(self, v: Vec3, width: float, height: float) -> Tuple[float, float, float]:
        """Simple perspective projection from camera at (0, 0, +6.5)."""
        cam_dist = 6.5
        focal = min(width, height) * 0.42
        z_rel = max(1.0, cam_dist - v.z)
        px = width * 0.52 + (v.x * focal) / z_rel
        py = height * 0.50 - (v.y * focal) / z_rel
        return px, py, v.z

    def _draw_wireframe(
        self,
        ctx,
        q: Quaternion,
        edges: List[Tuple[Vec3, Vec3]],
        color: Tuple[float, float, float],
        width: float,
        height: float,
        line_w: float = 1.8,
        alpha: float = 0.9,
        dashed: bool = False,
    ) -> None:
        ctx.save()
        if dashed:
            ctx.set_dash([4.0, 4.0])
        ctx.set_line_width(line_w)
        for a, b in edges:
            ra = q.rotate_vec3(a)
            rb = q.rotate_vec3(b)
            xa, ya, za = self._project(ra, width, height)
            xb, yb, zb = self._project(rb, width, height)
            depth_fade = max(0.35, min(1.0, 0.72 + (za + zb) * 0.14))
            ctx.set_source_rgba(color[0], color[1], color[2], alpha * depth_fade)
            ctx.move_to(xa, ya)
            ctx.line_to(xb, yb)
            ctx.stroke()
        ctx.restore()

    def render(self, ctx, width: float, height: float) -> None:
        import cairo  # type: ignore

        draw_space_background(ctx, width, height, self.stars)

        # Target ghost orientation
        self._draw_wireframe(ctx, self.adcs.target, self.bus_edges, COLORS["violet"], width, height, line_w=1.2, alpha=0.42, dashed=True)
        self._draw_wireframe(ctx, self.adcs.target, self.wing_l + self.wing_r, COLORS["violet"], width, height, line_w=1.0, alpha=0.28, dashed=True)

        # Spacecraft bus & solar wings
        q = self.adcs.attitude
        self._draw_wireframe(ctx, q, self.wing_l + self.wing_r, COLORS["accent"], width, height, line_w=1.8, alpha=0.92)
        self._draw_wireframe(ctx, q, self.bus_edges, COLORS["text"], width, height, line_w=2.4, alpha=0.95)

        # Dish antenna on +Y face
        dish_base = q.rotate_vec3(Vec3(0.0, 0.58, 0.0))
        dish_tip = q.rotate_vec3(Vec3(0.0, 1.05, 0.0))
        x0, y0, _ = self._project(dish_base, width, height)
        x1, y1, _ = self._project(dish_tip, width, height)
        ctx.set_source_rgb(*COLORS["gold"])
        ctx.set_line_width(2.2)
        ctx.move_to(x0, y0)
        ctx.line_to(x1, y1)
        ctx.stroke()
        ctx.arc(x1, y1, 7.0, 0, 2.0 * math.pi)
        ctx.stroke()

        # Body axes (X=coral, Y=mint, Z=sky)
        ox, oy, _ = self._project(Vec3(), width, height)
        for axis, col, name in ((Vec3(1.5, 0, 0), COLORS["coral"], "+X"), (Vec3(0, 1.5, 0), COLORS["mint"], "+Y"), (Vec3(0, 0, 1.5), COLORS["accent_hi"], "+Z")):
            tx, ty, _ = self._project(q.rotate_vec3(axis), width, height)
            ctx.set_source_rgba(*col, 0.85)
            ctx.set_line_width(1.6)
            ctx.move_to(ox, oy)
            ctx.line_to(tx, ty)
            ctx.stroke()
            ctx.select_font_face("DejaVu Sans Mono", cairo.FONT_SLANT_NORMAL, cairo.FONT_WEIGHT_BOLD)
            ctx.set_font_size(10.0)
            ctx.move_to(tx + 4, ty)
            ctx.show_text(name)

        # Glowing RCS thruster plumes if RCS firing
        rcs = self.adcs.last_rcs_torque
        if rcs.mag() > 0.005:
            for sign_val, pos_b in ((rcs.z, Vec3(0.55, 0.55, 0.0)), (rcs.x, Vec3(0.0, 0.55, 0.50)), (rcs.y, Vec3(0.55, 0.0, 0.50))):
                if abs(sign_val) > 0.005:
                    p0 = q.rotate_vec3(pos_b)
                    p1 = q.rotate_vec3(pos_b + Vec3(0.0, 0.0, 0.55 if sign_val > 0 else -0.55))
                    ax0, ay0, _ = self._project(p0, width, height)
                    ax1, ay1, _ = self._project(p1, width, height)
                    ctx.set_source_rgba(*COLORS["amber"], 0.92)
                    ctx.set_line_width(4.0)
                    ctx.move_to(ax0, ay0)
                    ctx.line_to(ax1, ay1)
                    ctx.stroke()

        # HUD + Reaction Wheel Saturation gauges
        t = self.telemetry()
        qw, qx, qy, qz = self.adcs.attitude.as_tuple()
        hud = [
            (f"ADCS Mode : {self.adcs.mode:<12}  Err: {t['pointing_error_deg']:5.1f} deg", COLORS["accent_hi"]),
            (f"Euler ZYX : R={t['roll_deg']:+5.1f} P={t['pitch_deg']:+5.1f} Y={t['yaw_deg']:+5.1f} deg", COLORS["mint"]),
            (f"Quat (wxyz): ({qw:+.2f}, {qx:+.2f}, {qy:+.2f}, {qz:+.2f})", COLORS["text"]),
            (f"RCS Fuel  : {t['rcs_fuel_kg']:.3f} kg   Disturb: {'ON' if self.disturbance_on else 'OFF'}", COLORS["amber"]),
        ]
        draw_hud_box(ctx, 14, 14, hud, title="SPACECRAFT ADCS :: 3D QUATERNION LAB")

        # Reaction wheel saturation bars (bottom-right)
        bx, by, bw = 14.0, height - 180.0, 240.0
        ctx.save()
        ctx.select_font_face("DejaVu Sans Mono", cairo.FONT_SLANT_NORMAL, cairo.FONT_WEIGHT_BOLD)
        ctx.set_font_size(10.0)
        ctx.set_source_rgb(*COLORS["text_muted"])
        ctx.move_to(bx, by)
        ctx.show_text("REACTION WHEEL SATURATION (X/Y/Z)")
        sat = self.adcs.wheel_saturation_fracs()
        for i, (axis_lbl, frac) in enumerate(zip(("RW-X", "RW-Y", "RW-Z"), sat)):
            ry = by + 8 + i * 20
            ctx.set_source_rgb(*COLORS["bg_panel"])
            ctx.rectangle(bx + 44, ry, bw - 50, 12)
            ctx.fill()
            col = COLORS["coral"] if abs(frac) > 0.85 else COLORS["amber"] if abs(frac) > 0.6 else COLORS["mint"]
            mid = bx + 44 + (bw - 50) * 0.5
            ctx.set_source_rgb(*col)
            bar_w = (bw - 50) * 0.5 * frac
            ctx.rectangle(min(mid, mid + bar_w), ry, abs(bar_w), 12)
            ctx.fill()
            ctx.set_source_rgb(*COLORS["text"])
            ctx.move_to(bx, ry + 10)
            ctx.show_text(f"{axis_lbl}")
        ctx.restore()

        draw_sparkline(ctx, 14, height - 92, 240, 76, list(self.err_hist), COLORS["violet"], title="Pointing Error (deg)")


def run_attitude_lab(use_bus: bool = True) -> int:
    Gtk, Gdk, GLib, cairo = require_gtk()
    apply_cosmic_theme()

    state = AttitudeLabState()
    bus: Optional[BusClient] = None
    if use_bus:
        bus = BusClient(source="attitude_lab", subscribe_prefixes=["cmd.attitude"])
        bus.connect(timeout=0.15)

    win = Gtk.Window(title="Space Lab 5 :: Spacecraft ADCS & 3D Wireframe Satellite")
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

    add_section("ADCS CONTROLLER MODE")
    mode_cb = Gtk.ComboBoxText()
    for m, lbl in (
        ("RW_POINT", "Reaction Wheel Pointing"),
        ("DETUMBLE", "Rate Detumble (omega -> 0)"),
        ("DESATURATE", "RCS Momentum Desaturation"),
        ("MANUAL", "Free Drift / Torque-Free"),
    ):
        mode_cb.append(m, lbl)
    mode_cb.set_active_id("RW_POINT")
    mode_cb.connect("changed", lambda cb: setattr(state.adcs, "mode", cb.get_active_id() or "RW_POINT"))
    side.pack_start(mode_cb, False, False, 0)

    add_section("TARGET ATTITUDE (DEG)")
    scales = []
    for idx, name in enumerate(("Roll X", "Pitch Y", "Yaw Z")):
        lbl = Gtk.Label(xalign=0.0, label=f"{name}: {state.target_euler_deg[idx]:+.0f} deg")
        sc = Gtk.Scale.new_with_range(Gtk.Orientation.HORIZONTAL, -180, 180, 5)
        sc.set_value(state.target_euler_deg[idx])
        sc.set_draw_value(False)
        scales.append((sc, lbl, name))

        def on_ang(s, i=idx, l=lbl, n=name):
            state.target_euler_deg[i] = s.get_value()
            l.set_text(f"{n}: {s.get_value():+.0f} deg")
            state.set_target_deg(*state.target_euler_deg)

        sc.connect("value-changed", on_ang)
        side.pack_start(lbl, False, False, 0)
        side.pack_start(sc, False, False, 0)

    add_section("DISTURBANCE & EVENTS")
    dist_chk = Gtk.CheckButton(label="Solar/Gravity-Gradient Torque")
    dist_chk.set_tooltip_text("Slowly saturates reaction wheels so you can practice RCS momentum dumping!")
    dist_chk.connect("toggled", lambda c: setattr(state, "disturbance_on", c.get_active()))
    side.pack_start(dist_chk, False, False, 0)

    b_tumble = Gtk.Button(label="Inject Tumble Impulse")
    b_tumble.connect("clicked", lambda *_: state.inject_tumble())
    b_pause = Gtk.Button(label="Pause / Resume [Space]")
    b_pause.connect("clicked", lambda *_: setattr(state, "paused", not state.paused))
    b_reset = Gtk.Button(label="Reset Satellite [R]")
    b_reset.get_style_context().add_class("cosmic-primary")
    b_reset.connect("clicked", lambda *_: state.reset())
    for b in (b_tumble, b_pause, b_reset):
        side.pack_start(b, False, False, 0)

    win.connect(
        "key-press-event",
        lambda _w, ev: (
            setattr(state, "paused", not state.paused) if (Gdk.keyval_name(ev.keyval) or "").lower() == "space"
            else state.reset() if (Gdk.keyval_name(ev.keyval) or "").lower() == "r" else None,
            False,
        )[1],
    )
    area.connect("draw", lambda _w, ctx: (state.render(ctx, area.get_allocation().width, area.get_allocation().height), False)[1])

    tick_counter = [0]

    def tick():
        telem = state.step(0.033)
        tick_counter[0] += 1
        if bus is not None:
            for msg in bus.poll():
                p = msg.get("payload", {})
                state.handle_command(str(p.get("command", "")), [str(a) for a in p.get("args", [])])
                mode_cb.set_active_id(state.adcs.mode)
            if tick_counter[0] % 3 == 0:
                bus.publish("telem.attitude", telem)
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
