"""Yoga 83QR Spacecraft Computer Health Monitor TUI (`./space-lab health`).

Live visualization of Linux `/proc` & `/sys` metrics:
  - Total & per-core CPU load bars + live GHz scaling (shows Qualcomm big.LITTLE
    3.42 GHz & 4.03 GHz clusters directly on the Yoga 83QR!)
  - Memory usage & load averages
  - Yoga `qcom-battmgr-bat` battery %, live wattage, remaining time & cycle count
  - Thermal zones
  - Publishes `sys.health` onto the telemetry bus while running
"""
from __future__ import annotations

import curses
import time

from spacelab.bus.client import BusClient
from spacelab.linux.sysprobe import SystemProbe, SystemSnapshot
from spacelab.tui import progress_bar


def format_health_snapshot(snap: SystemSnapshot) -> str:
    """Plain-text snapshot formatter for `--once` CLI mode and tests."""
    lines = [
        f"FLIGHT COMPUTER HEALTH :: {snap.hostname} ({snap.arch}) — {snap.environment}",
        f"Kernel {snap.kernel}  |  Uptime {snap.uptime_s / 3600.0:.1f} h  |  Load {snap.load_avg[0]:.2f} {snap.load_avg[1]:.2f} {snap.load_avg[2]:.2f}",
        "-" * 74,
        f"  CPU Total : {progress_bar(snap.cpu_total_pct / 100.0, 24)} {snap.cpu_total_pct:5.1f}%  ({len(snap.cores)} cores)",
        f"  RAM Used  : {progress_bar(snap.mem_pct / 100.0, 24)} {snap.mem_used_mb:6.0f} / {snap.mem_total_mb:.0f} MiB ({snap.mem_pct:.1f}%)",
    ]
    b = snap.battery
    if b.present:
        pct = b.capacity_pct if b.capacity_pct is not None else 0
        w_str = f"{b.power_watts:.1f} W" if b.power_watts is not None else "? W"
        rem_str = f"  ~{b.remaining_min // 60}h {b.remaining_min % 60:02d}m" if b.remaining_min is not None else ""
        cyc_str = f"  cycles={b.cycle_count}" if b.cycle_count is not None else ""
        lines.append(
            f"  Battery   : {progress_bar(pct / 100.0, 24)} {pct:3d}% ({b.status}, {w_str}{rem_str}{cyc_str}) [{b.device}]"
        )
    else:
        lines.append("  Battery   : (no /sys/class/power_supply battery detected — VM/WSL/desktop)")

    lines.append("")
    lines.append("  Per-Core Utilization & Frequency Scaling:")
    for i in range(0, len(snap.cores), 2):
        c1 = snap.cores[i]
        f1 = f"{c1.freq_mhz / 1000.0:.2f} GHz" if c1.freq_mhz else "   --   "
        left = f"    cpu{c1.cpu_id:02d} [{progress_bar(c1.usage_pct / 100.0, 12)}] {c1.usage_pct:4.0f}% {f1}"
        if i + 1 < len(snap.cores):
            c2 = snap.cores[i + 1]
            f2 = f"{c2.freq_mhz / 1000.0:.2f} GHz" if c2.freq_mhz else "   --   "
            right = f"   cpu{c2.cpu_id:02d} [{progress_bar(c2.usage_pct / 100.0, 12)}] {c2.usage_pct:4.0f}% {f2}"
        else:
            right = ""
        lines.append(left + right)

    if snap.thermals_c:
        th = "  ".join(f"{k}={v:.1f}C" for k, v in snap.thermals_c.items())
        lines.append("")
        lines.append(f"  Thermals  : {th}")
    return "\n".join(lines)


def _health_curses_main(stdscr) -> int:
    curses.curs_set(0)
    stdscr.nodelay(True)
    stdscr.timeout(250)
    if curses.has_colors():
        curses.start_color()
        curses.use_default_colors()
        curses.init_pair(1, curses.COLOR_CYAN, -1)
        curses.init_pair(2, curses.COLOR_GREEN, -1)
        curses.init_pair(3, curses.COLOR_YELLOW, -1)

    probe = SystemProbe()
    bus = BusClient(source="tui-health-monitor")
    bus.connect(timeout=0.2)
    last_sample = 0.0
    snap = probe.sample()

    try:
        while True:
            now = time.monotonic()
            if now - last_sample >= 0.75:
                snap = probe.sample()
                bus.publish("sys.health", snap.to_telemetry_dict())
                last_sample = now

            stdscr.erase()
            h, w = stdscr.getmaxyx()
            text = format_health_snapshot(snap)
            for idx, line in enumerate(text.splitlines()):
                if idx >= h - 2:
                    break
                attr = curses.color_pair(1) | curses.A_BOLD if idx == 0 else curses.color_pair(2) if "CPU" in line or "Battery" in line else 0
                try:
                    stdscr.addstr(idx, 1, line[: max(0, w - 2)], attr)
                except curses.error:
                    pass
            try:
                stdscr.addstr(h - 1, 1, "Press 'q' to quit  |  Publishing live sys.health telemetry", curses.A_DIM)
            except curses.error:
                pass
            stdscr.refresh()

            ch = stdscr.getch()
            if ch in (ord("q"), ord("Q"), 3, 27):
                break
    finally:
        bus.close()
    return 0


def run_health_monitor_tui(once: bool = False) -> int:
    if once:
        probe = SystemProbe()
        time.sleep(0.12)
        print(format_health_snapshot(probe.sample()))
        return 0
    try:
        return curses.wrapper(_health_curses_main)
    except KeyboardInterrupt:
        return 0
