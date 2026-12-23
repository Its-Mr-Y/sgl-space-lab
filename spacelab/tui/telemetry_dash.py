"""Live Mission Control Telemetry & Telecommand TUI (`./space-lab dash`).

Subscribes to the shared Unix Domain Socket bus in `$XDG_RUNTIME_DIR/sgl-space-lab/`
so you can watch live telemetry from any GTK3 simulator AND send real-time
flight telecommands (e.g. `orbit burn prograde 250`) straight from `xfce4-terminal`!
"""
from __future__ import annotations

import curses
import shlex
import time
from collections import deque
from typing import Deque, Dict, List

from spacelab.bus.client import BusClient
from spacelab.bus.protocol import get_socket_path
from spacelab.tui import render_braille_sparkline


def _safe_addstr(stdscr, y: int, x: int, text: str, attr: int = 0) -> None:
    h, w = stdscr.getmaxyx()
    if y < 0 or y >= h or x >= w:
        return
    clipped = text[: max(0, w - x - 1)]
    try:
        stdscr.addstr(y, x, clipped, attr)
    except curses.error:
        pass


def _dash_main(stdscr) -> int:
    curses.curs_set(1)
    stdscr.nodelay(True)
    stdscr.timeout(100)
    if curses.has_colors():
        curses.start_color()
        curses.use_default_colors()
        curses.init_pair(1, curses.COLOR_CYAN, -1)
        curses.init_pair(2, curses.COLOR_GREEN, -1)
        curses.init_pair(3, curses.COLOR_YELLOW, -1)
        curses.init_pair(4, curses.COLOR_RED, -1)
        curses.init_pair(5, curses.COLOR_BLUE, -1)

    bus = BusClient(
        source="tui-telemetry-dash",
        subscribe_prefixes=["telem.", "cmd.", "fdir.", "sys."],
        auto_broker=True,
    )
    bus.connect(timeout=0.3)

    latest: Dict[str, dict] = {}
    spark: Deque[float] = deque(maxlen=120)
    spark_name = "waiting..."
    log_buf: Deque[str] = deque(maxlen=16)
    cmd_buf = ""
    frames = 0

    try:
        while True:
            for msg in bus.poll(64):
                frames += 1
                topic = str(msg.get("topic", "?"))
                payload = msg.get("payload", {})
                crc_ok = msg.get("_crc_ok", True)
                latest[topic] = payload
                if not crc_ok:
                    log_buf.append(f"[WARN] CRC mismatch on {topic}")
                for key in ("altitude_km", "altitude_m", "speed_mps", "pointing_error_deg", "energy_drift_pct", "cpu_total_pct"):
                    if key in payload and isinstance(payload[key], (int, float)):
                        spark.append(float(payload[key]))
                        spark_name = f"{topic}.{key} = {payload[key]:.2f}"
                        break
                if topic.startswith("cmd.") or topic.startswith("fdir."):
                    log_buf.append(f"RX {topic}: {payload}")

            stdscr.erase()
            h, w = stdscr.getmaxyx()

            c_cyan = curses.color_pair(1) | curses.A_BOLD
            c_green = curses.color_pair(2)
            c_yellow = curses.color_pair(3)
            c_red = curses.color_pair(4)

            link = "CONNECTED" if bus.connected else "WAITING"
            _safe_addstr(stdscr, 0, 1, f"SGL MISSION CONTROL :: TELEMETRY BUS [{link}]  frames={frames}", c_cyan)
            _safe_addstr(stdscr, 1, 1, f"Socket: {get_socket_path()}   (type '<sim> <cmd...>' + Enter, or 'quit')", curses.A_DIM)
            _safe_addstr(stdscr, 2, 0, "-" * max(1, w - 1), curses.A_DIM)

            row = 3
            if not latest:
                _safe_addstr(stdscr, row, 2, "Waiting for live telemetry... Start a sim (e.g. `./space-lab orbit --bus`).", c_yellow)
                row += 2
                _safe_addstr(stdscr, row, 2, "Telecommand examples:", c_cyan)
                row += 1
                for ex in (
                    "  orbit burn prograde 250       (raise apoapsis)",
                    "  orbit hohmann 2.5             (plan Hohmann transfer)",
                    "  orbit integrator euler        (watch orbit drift!)",
                    "  lander autopilot suicide      (hover-slam touchdown)",
                    "  attitude target 30 -15 45     (slew 3D satellite)",
                    "  rocket launch                 (ignite multi-stage ascent)",
                ):
                    _safe_addstr(stdscr, row, 2, ex)
                    row += 1
            else:
                for topic in sorted(latest):
                    if row >= h - 10:
                        break
                    _safe_addstr(stdscr, row, 1, f"[{topic}]", c_cyan)
                    row += 1
                    p = latest[topic]
                    items = list(p.items())
                    # Print two key-value pairs per row for compact quadrant display
                    for i in range(0, len(items), 2):
                        if row >= h - 10:
                            break
                        k1, v1 = items[i]
                        col1 = f"  {k1:<18}: {str(v1):<16}"
                        if i + 1 < len(items):
                            k2, v2 = items[i + 1]
                            col2 = f"  {k2:<18}: {v2}"
                        else:
                            col2 = ""
                        _safe_addstr(stdscr, row, 1, col1 + col2, c_green)
                        row += 1

            # Braille sparkline
            spark_top = max(row + 1, h - 10)
            if spark_top + 6 < h - 2 and len(spark) >= 2:
                _safe_addstr(stdscr, spark_top, 1, f"Trace: {spark_name}", c_yellow)
                chart_lines = render_braille_sparkline(list(spark), char_width=max(20, min(72, w - 4)), char_height=4)
                for idx, line in enumerate(chart_lines):
                    _safe_addstr(stdscr, spark_top + 1 + idx, 2, line, c_green)

            # Command log tail
            if log_buf and h - 4 > spark_top + 5:
                _safe_addstr(stdscr, h - 4, 1, f"Last: {log_buf[-1]}", curses.A_DIM)

            # Telecommand input prompt at bottom
            _safe_addstr(stdscr, h - 2, 0, "-" * max(1, w - 1), curses.A_DIM)
            prompt = f"CMD> {cmd_buf}"
            _safe_addstr(stdscr, h - 1, 1, prompt, c_cyan)
            try:
                stdscr.move(h - 1, min(w - 2, 1 + len(prompt)))
            except curses.error:
                pass
            stdscr.refresh()

            ch = stdscr.getch()
            if ch == -1:
                continue
            if ch in (3, 27):  # Ctrl+C or Esc
                break
            elif ch in (10, 13):  # Enter
                raw = cmd_buf.strip()
                cmd_buf = ""
                if raw.lower() in ("q", "quit", "exit"):
                    break
                if raw:
                    try:
                        parts = shlex.split(raw)
                        if len(parts) >= 2:
                            target, command, args = parts[0], parts[1], parts[2:]
                            ok = bus.send_command(target, command, args)
                            log_buf.append(f"TX cmd.{target} -> {command} {' '.join(args)} [{'OK' if ok else 'ERR'}]")
                        else:
                            log_buf.append("Usage: <target> <command> [args...] (e.g. orbit burn prograde 200)")
                    except ValueError as exc:
                        log_buf.append(f"Parse error: {exc}")
            elif ch in (curses.KEY_BACKSPACE, 127, 8):
                cmd_buf = cmd_buf[:-1]
            elif 32 <= ch <= 126:
                cmd_buf += chr(ch)
    finally:
        bus.close()
    return 0


def run_telemetry_dash_tui() -> int:
    try:
        return curses.wrapper(_dash_main)
    except KeyboardInterrupt:
        return 0
