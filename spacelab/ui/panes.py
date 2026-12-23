"""Cosmic Blue GTK3 companion panes for multi-window sgl-quadrants Mission Control.

Provides GUI equivalents of the terminal Telemetry Dashboard (`dash --gui`) and
Yoga 83QR Flight Computer Health Monitor (`health --gui`) so clicking
"Mission Control Workspace" from the Hub GUI opens 3 cleanly tiled windows
even inside `sgl-alpine` where host `xfce4-terminal` isn't directly visible.
"""
from __future__ import annotations

import json
import shlex
from collections import deque
from typing import Deque, Dict, List

from spacelab.bus.client import BusClient
from spacelab.bus.protocol import get_socket_path
from spacelab.linux.sysprobe import SystemProbe
from spacelab.ui.canvas import draw_sparkline
from spacelab.ui.theme import COLORS, apply_cosmic_theme, require_gtk


def run_telemetry_console_gui() -> int:
    Gtk, Gdk, GLib, cairo = require_gtk()
    apply_cosmic_theme()

    win = Gtk.Window(title="Mission Control :: Telemetry & Telecommand")
    win.set_default_size(640, 440)
    win.set_resizable(True)

    bus = BusClient(
        source="gui-telemetry-console",
        subscribe_prefixes=["telem.", "cmd.", "fdir.", "sys."],
        auto_broker=True,
    )
    bus.connect(timeout=0.3)

    latest_by_topic: Dict[str, dict] = {}
    spark_values: Deque[float] = deque(maxlen=120)
    spark_label = ["Signal"]
    log_lines: Deque[str] = deque(maxlen=80)
    msg_count = [0]

    vbox = Gtk.Box(orientation=Gtk.Orientation.VERTICAL, spacing=6)
    vbox.set_margin_top(8)
    vbox.set_margin_bottom(8)
    vbox.set_margin_start(8)
    vbox.set_margin_end(8)
    win.add(vbox)

    header = Gtk.Label(xalign=0.0)
    header.get_style_context().add_class("cosmic-title")
    header.set_text(f"Telemetry Bus :: {get_socket_path()}")
    vbox.pack_start(header, False, False, 0)

    status_lbl = Gtk.Label(xalign=0.0)
    status_lbl.get_style_context().add_class("cosmic-subtitle")
    vbox.pack_start(status_lbl, False, False, 0)

    chart = Gtk.DrawingArea()
    chart.set_size_request(-1, 90)
    vbox.pack_start(chart, False, False, 0)

    def on_draw(_widget, ctx):
        alloc = chart.get_allocation()
        draw_sparkline(
            ctx,
            0,
            0,
            alloc.width,
            alloc.height,
            list(spark_values),
            COLORS["mint"],
            title=f"Live Telemetry Trace: {spark_label[0]}",
        )
        return False

    chart.connect("draw", on_draw)

    tv = Gtk.TextView()
    tv.set_editable(False)
    tv.set_cursor_visible(False)
    tv.set_monospace(True)
    tv.get_style_context().add_class("cosmic-mono")
    sw = Gtk.ScrolledWindow()
    sw.set_policy(Gtk.PolicyType.AUTOMATIC, Gtk.PolicyType.AUTOMATIC)
    sw.add(tv)
    vbox.pack_start(sw, True, True, 0)

    # Telecommand bar
    cmd_row = Gtk.Box(orientation=Gtk.Orientation.HORIZONTAL, spacing=6)
    target_combo = Gtk.ComboBoxText()
    for t in ("orbit", "lander", "attitude", "rocket", "nbody", "vectors"):
        target_combo.append_text(t)
    target_combo.set_active(0)
    cmd_row.pack_start(target_combo, False, False, 0)

    entry = Gtk.Entry()
    entry.set_placeholder_text("Telecommand (e.g. burn prograde 200 | hohmann 2.5 | autopilot on | pause)")
    cmd_row.pack_start(entry, True, True, 0)

    send_btn = Gtk.Button(label="Transmit")
    send_btn.get_style_context().add_class("cosmic-primary")
    cmd_row.pack_start(send_btn, False, False, 0)
    vbox.pack_start(cmd_row, False, False, 0)

    def send_cmd(*_args):
        raw = entry.get_text().strip()
        if not raw:
            return
        parts = shlex.split(raw)
        target = target_combo.get_active_text() or "orbit"
        ok = bus.send_command(target, parts[0], parts[1:])
        log_lines.append(f"TX -> cmd.{target}: {raw} [{'OK' if ok else 'NO BUS'}]")
        entry.set_text("")

    send_btn.connect("clicked", send_cmd)
    entry.connect("activate", send_cmd)

    def tick():
        msgs = bus.poll(64)
        for m in msgs:
            msg_count[0] += 1
            topic = m.get("topic", "?")
            payload = m.get("payload", {})
            latest_by_topic[topic] = payload
            # Extract a primary scalar for live sparkline
            for key in ("altitude_km", "altitude_m", "speed_mps", "pointing_error_deg", "energy_drift_pct", "cpu_total_pct"):
                if key in payload and isinstance(payload[key], (int, float)):
                    spark_values.append(float(payload[key]))
                    spark_label[0] = f"{topic}.{key} = {payload[key]:.2f}"
                    break
            if topic.startswith("cmd.") or topic.startswith("fdir."):
                log_lines.append(f"RX {topic}: {json.dumps(payload)}")

        conn = "CONNECTED" if bus.connected else "WAITING FOR BUS"
        status_lbl.set_text(
            f"Link: {conn}   |   Frames: {msg_count[0]}   |   Active topics: {', '.join(sorted(latest_by_topic)) or 'none'}"
        )

        lines: List[str] = []
        for topic in sorted(latest_by_topic):
            lines.append(f"=== {topic} ===")
            p = latest_by_topic[topic]
            for k, v in p.items():
                lines.append(f"  {k:<22}: {v}")
        if log_lines:
            lines.append("")
            lines.append("--- Command & Event Log ---")
            lines.extend(list(log_lines)[-12:])
        if not lines:
            lines = [
                "Waiting for telemetry frames...",
                "",
                "Start any simulator with --bus (or from Mission Control) and live",
                "JSON + CRC-16 telemetry will stream here over the Unix domain socket.",
                "",
                "Try telecommands above:",
                "  orbit    -> burn prograde 250 | burn retrograde 150 | hohmann 2.5 | reset",
                "  lander   -> autopilot on | autopilot off | reset mars | reset moon",
                "  attitude -> target 25 -15 40 | mode detumble | mode desaturate",
                "  rocket   -> launch | reset",
            ]
        tv.get_buffer().set_text("\n".join(lines))
        chart.queue_draw()
        return True

    GLib.timeout_add(120, tick)

    def on_destroy(*_args):
        bus.close()
        Gtk.main_quit()

    win.connect("destroy", on_destroy)
    win.show_all()
    Gtk.main()
    return 0


def run_health_monitor_gui() -> int:
    Gtk, Gdk, GLib, cairo = require_gtk()
    apply_cosmic_theme()

    probe = SystemProbe()
    bus = BusClient(source="gui-health-monitor")
    bus.connect(timeout=0.2)

    win = Gtk.Window(title="Yoga 83QR :: Flight Computer Health")
    win.set_default_size(560, 420)
    win.set_resizable(True)

    area = Gtk.DrawingArea()
    win.add(area)

    snap_box = [probe.sample()]
    cpu_hist: Deque[float] = deque(maxlen=90)

    def on_draw(_widget, ctx):
        alloc = area.get_allocation()
        w, h = float(alloc.width), float(alloc.height)
        s = snap_box[0]

        ctx.set_source_rgb(*COLORS["bg_dark"])
        ctx.rectangle(0, 0, w, h)
        ctx.fill()

        ctx.select_font_face("DejaVu Sans", cairo.FONT_SLANT_NORMAL, cairo.FONT_WEIGHT_BOLD)
        ctx.set_font_size(14.0)
        ctx.set_source_rgb(*COLORS["accent_hi"])
        ctx.move_to(14, 26)
        ctx.show_text(f"FLIGHT COMPUTER HEALTH :: {s.hostname} ({s.arch})")

        ctx.select_font_face("DejaVu Sans Mono", cairo.FONT_SLANT_NORMAL, cairo.FONT_WEIGHT_NORMAL)
        ctx.set_font_size(11.0)
        ctx.set_source_rgb(*COLORS["text_muted"])
        ctx.move_to(14, 44)
        ctx.show_text(f"{s.environment}  |  Linux {s.kernel}  |  Load {s.load_avg[0]:.2f} {s.load_avg[1]:.2f} {s.load_avg[2]:.2f}")

        # Summary bar: CPU, RAM, Battery
        y = 60.0
        batt = s.battery
        if batt.present:
            watts_str = f"{batt.power_watts:.1f}W" if batt.power_watts is not None else "?W"
            batt_txt = f"BAT {batt.capacity_pct or '?'}% ({batt.status}, {watts_str}) [{batt.device}]"
        else:
            batt_txt = "BAT: no sysfs battery (VM/WSL/AC)"

        ctx.set_source_rgb(*COLORS["mint"])
        ctx.move_to(14, y + 12)
        ctx.show_text(f"CPU {s.cpu_total_pct:5.1f}%   RAM {s.mem_used_mb:.0f}/{s.mem_total_mb:.0f} MiB ({s.mem_pct:.1f}%)   {batt_txt}")

        # CPU history sparkline
        draw_sparkline(ctx, 14, y + 22, w - 28, 66, list(cpu_hist), COLORS["accent"], title="Total CPU Utilization %")

        # Per-core bars (2 columns, handles 12-core Yoga 83QR cleanly!)
        y_cores = y + 104
        cols = 2 if len(s.cores) > 4 else 1
        col_w = (w - 28 - (cols - 1) * 14) / cols
        row_h = 20.0
        for idx, c in enumerate(s.cores):
            col = idx % cols
            row = idx // cols
            bx = 14 + col * (col_w + 14)
            by = y_cores + row * row_h
            if by + 16 > h - 30:
                break
            freq_txt = f"{c.freq_mhz / 1000.0:.2f}GHz" if c.freq_mhz else "  --  "
            ctx.set_source_rgb(*COLORS["text"])
            ctx.move_to(bx, by + 12)
            ctx.show_text(f"C{c.cpu_id:02d} {c.usage_pct:4.0f}% {freq_txt}")

            bar_x = bx + 118
            bar_w = max(20.0, col_w - 122)
            ctx.set_source_rgb(*COLORS["bg_panel"])
            ctx.rectangle(bar_x, by + 2, bar_w, 11)
            ctx.fill()
            fill_c = COLORS["coral"] if c.usage_pct > 80 else COLORS["amber"] if c.usage_pct > 50 else COLORS["accent"]
            ctx.set_source_rgb(*fill_c)
            ctx.rectangle(bar_x, by + 2, bar_w * min(1.0, c.usage_pct / 100.0), 11)
            ctx.fill()

        # Thermals footer
        if s.thermals_c:
            th_str = "  ".join(f"{k}:{v:.0f}C" for k, v in list(s.thermals_c.items())[:5])
            ctx.set_source_rgb(*COLORS["amber"])
            ctx.move_to(14, h - 10)
            ctx.show_text(f"Thermals: {th_str}")
        return False

    area.connect("draw", on_draw)

    def tick():
        s = probe.sample()
        snap_box[0] = s
        cpu_hist.append(s.cpu_total_pct)
        bus.publish("sys.health", s.to_telemetry_dict())
        area.queue_draw()
        return True

    GLib.timeout_add(750, tick)

    def on_destroy(*_args):
        bus.close()
        Gtk.main_quit()

    win.connect("destroy", on_destroy)
    win.show_all()
    Gtk.main()
    return 0
