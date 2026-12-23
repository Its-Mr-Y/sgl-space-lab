"""Unified command-line interface for sgl-space-lab (`./space-lab <command>`)."""
from __future__ import annotations

import argparse
import os
import subprocess
import sys
import time
from pathlib import Path
from typing import List, Optional

REPO_ROOT = Path(__file__).resolve().parent.parent


def _has_gui() -> bool:
    if not (os.environ.get("DISPLAY") or os.environ.get("WAYLAND_DISPLAY")):
        return False
    try:
        import cairo  # noqa: F401
        import gi

        gi.require_version("Gtk", "3.0")
        from gi.repository import Gtk  # noqa: F401
        return True
    except Exception:
        return False


def _cmd_lab(args: argparse.Namespace) -> int:
    curr_dir = REPO_ROOT / "curriculum"
    labs = sorted(p for p in curr_dir.glob("*.md") if p.name != "README.md")
    if not args.which or args.which == "list":
        print("sgl-space-lab :: 12-Part Progressive Curriculum")
        print("=" * 64)
        for p in labs:
            first_line = p.read_text(encoding="utf-8").splitlines()[0].lstrip("# ").strip()
            num = p.name.split("_", 1)[0]
            print(f"  {num}  {first_line}")
        print("\nRead any lab with: ./space-lab lab <number>   (e.g. `./space-lab lab 1`)")
        return 0

    target_prefix = args.which.zfill(2) if args.which.isdigit() else args.which.lower()
    matches = [p for p in labs if p.name.lower().startswith(target_prefix) or target_prefix in p.name.lower()]
    if not matches:
        print(f"No lab matching '{args.which}'. Run `./space-lab lab list`.", file=sys.stderr)
        return 1
    print(matches[0].read_text(encoding="utf-8"))
    return 0


def _cmd_anomaly(args: argparse.Namespace) -> int:
    from anomalies.verifier import list_anomalies, run_verifier

    if args.cmd == "check":
        return run_verifier(only=args.which)

    anoms = list_anomalies()
    if not args.which or args.which == "list":
        print("sgl-space-lab :: Mission Anomaly Debugging Challenges")
        print("=" * 64)
        for a in anoms:
            print(f"  {a['id']}  {a['title']:<32}  ({a['path']})")
        print("\nInspect an anomaly: ./space-lab anomaly <number>")
        print("Verify your fixes : ./space-lab check [number]")
        return 0

    prefix = args.which.zfill(2) if args.which.isdigit() else args.which.lower()
    for a in anoms:
        if a["id"].startswith(prefix) or prefix in a["slug"]:
            readme = Path(a["dir"]) / "README.md"
            if readme.exists():
                print(readme.read_text(encoding="utf-8"))
            print(f"\nEdit file: {a['path']}")
            print(f"Then run : ./space-lab check {a['id']}")
            return 0
    print(f"No anomaly matching '{args.which}'.", file=sys.stderr)
    return 1


def _cmd_mission(args: argparse.Namespace) -> int:
    preset = args.preset.lower()
    mapping = {
        "orbital": "orbit",
        "orbit": "orbit",
        "lander": "lander",
        "nbody": "nbody",
        "attitude": "attitude",
        "rocket": "rocket",
        "vectors": "vectors",
    }
    if preset == "list":
        print("Mission Control 3-pane presets (auto-tiled by sgl-quadrants):")
        for k in ("orbital", "lander", "nbody", "attitude", "rocket", "vectors"):
            print(f"  ./space-lab mission {k}")
        return 0
    if preset not in mapping:
        print(f"Unknown mission preset '{preset}'. Choose from: {', '.join(sorted(set(mapping)))}", file=sys.stderr)
        return 1

    sim = mapping[preset]
    # Spawn broker, simulator, and GUI companion panes (fallback when launched inside Alpine)
    subprocess.Popen([sys.executable, "-m", "spacelab", "bus", "--quiet"], cwd=str(REPO_ROOT), start_new_session=True)
    time.sleep(0.25)
    subprocess.Popen([sys.executable, "-m", "spacelab", sim, "--bus"], cwd=str(REPO_ROOT), start_new_session=True)
    time.sleep(0.4)
    subprocess.Popen([sys.executable, "-m", "spacelab", "dash", "--gui"], cwd=str(REPO_ROOT), start_new_session=True)
    time.sleep(0.3)
    subprocess.Popen([sys.executable, "-m", "spacelab", "health", "--gui"], cwd=str(REPO_ROOT), start_new_session=True)
    print(f"Launched 3-pane Mission Control workspace for '{preset}'.")
    return 0


def build_parser() -> argparse.ArgumentParser:
    p = argparse.ArgumentParser(
        prog="space-lab",
        description="sgl-space-lab: Space simulation, physics & Linux flight-software suite for Space Grade Linux",
    )
    sub = p.add_subparsers(dest="cmd")

    sub.add_parser("gui", help="Launch the Cosmic Blue Mission Control Hub GUI")

    for name, desc in (
        ("vectors", "Sim 1: Thrust, Vectors & Forces Lab (GTK3+Cairo)"),
        ("orbit", "Sim 2: Orbital Mechanics, Hohmann Transfers & Integrator Race"),
        ("nbody", "Sim 3: N-Body Gravity, Lagrange Points & Slingshot Sandbox"),
        ("lander", "Sim 4: Powered Descent Lander (Manual + PID & Suicide Burn)"),
        ("attitude", "Sim 5: Spacecraft ADCS & 3D Wireframe Satellite"),
        ("rocket", "Sim 6: Multi-Stage Rocket Designer & 2D Ascent to LEO"),
    ):
        sp = sub.add_parser(name, help=desc)
        sp.add_argument("--bus", action="store_true", default=True, help="Connect to live telemetry bus (default: on)")
        sp.add_argument("--no-bus", dest="bus", action="store_false", help="Run standalone without telemetry bus")

    ao = sub.add_parser("ascii-orbit", help="Pure-terminal Unicode Braille orbital sandbox (no X11 required)")
    ao.add_argument("--snapshot", action="store_true", help="Print a single Braille orbit snapshot and exit")

    bp = sub.add_parser("bus", help="Run the Unix Domain Socket telemetry pub/sub broker")
    bp.add_argument("--quiet", action="store_true", help="Suppress startup/shutdown logs")

    sp_send = sub.add_parser("send", help="Send a one-shot telecommand to a running simulator")
    sp_send.add_argument("target", help="Target simulator (orbit, lander, attitude, rocket, nbody, vectors)")
    sp_send.add_argument("command", help="Command verb (e.g. burn, hohmann, autopilot, target, launch)")
    sp_send.add_argument("args", nargs="*", help="Command arguments")

    dp = sub.add_parser("dash", help="Live Telemetry & Telecommand Dashboard")
    dp.add_argument("--gui", action="store_true", help="Open Cosmic Blue GTK3 console instead of terminal curses TUI")

    hp = sub.add_parser("health", help="Yoga 83QR / Linux Flight Computer Health Monitor")
    hp.add_argument("--gui", action="store_true", help="Open Cosmic Blue GTK3 monitor instead of terminal TUI")
    hp.add_argument("--once", action="store_true", help="Print one formatted health snapshot and exit")

    rp = sub.add_parser("record", help="Record live bus telemetry to a compressed black-box .jsonl.gz log")
    rp.add_argument("--duration", type=float, default=15.0, help="Recording duration in seconds")
    rp.add_argument("--out", type=str, default=None, help="Output file path")

    pl = sub.add_parser("replay", help="Inspect or replay a recorded black-box flight file")
    pl.add_argument("file", help="Path to .jsonl.gz recording")
    pl.add_argument("--speed", type=float, default=1.0, help="Playback speed multiplier")
    pl.add_argument("--info", action="store_true", help="Print recording summary without replaying to bus")

    sub.add_parser("fdir", help="Run the Linux POSIX signal & FDIR Watchdog fault-recovery drill")

    jp = sub.add_parser("jitter", help="Measure Linux control-loop scheduling jitter (100 Hz default)")
    jp.add_argument("--hz", type=float, default=100.0, help="Target loop frequency in Hz")
    jp.add_argument("--duration", type=float, default=1.5, help="Measurement duration in seconds")
    jp.add_argument("--work", type=int, default=0, help="Synthetic math iterations per loop tick")

    bn = sub.add_parser("bench", help="Benchmark pure-Python vs. optional C11 N-body Verlet kernel")
    bn.add_argument("--bodies", type=int, default=24, help="Number of gravitating bodies")
    bn.add_argument("--steps", type=int, default=400, help="Number of Verlet integration steps")

    mp = sub.add_parser("mission", help="Launch 3-window auto-tiled Mission Control workspace")
    mp.add_argument("preset", nargs="?", default="orbital", help="orbital | lander | nbody | attitude | rocket | vectors | list")

    lp = sub.add_parser("lab", help="Browse or read the 12-part progressive curriculum")
    lp.add_argument("which", nargs="?", default="list", help="Lab number (1..12) or 'list'")

    ap = sub.add_parser("anomaly", help="Browse or inspect the 6 Mission Anomaly debugging challenges")
    ap.add_argument("which", nargs="?", default="list", help="Anomaly number (1..6) or 'list'")

    cp = sub.add_parser("check", help="Run automated Mission Anomaly flight verification tests")
    cp.add_argument("which", nargs="?", default=None, help="Optional anomaly number (1..6)")

    return p


def main(argv: Optional[List[str]] = None) -> int:
    parser = build_parser()
    args = parser.parse_args(argv)

    if args.cmd is None:
        if _has_gui():
            from spacelab.ui.launcher import run_hub_gui
            return run_hub_gui()
        parser.print_help()
        print("\nTip: No graphical DISPLAY detected — try `./space-lab ascii-orbit`, `./space-lab health --once`, or `./space-lab lab list`.")
        return 0

    if args.cmd == "gui":
        from spacelab.ui.launcher import run_hub_gui
        return run_hub_gui()
    if args.cmd == "vectors":
        from spacelab.sims.vector_sandbox import run_vector_sandbox
        return run_vector_sandbox(use_bus=args.bus)
    if args.cmd == "orbit":
        from spacelab.sims.orbital_lab import run_orbital_lab
        return run_orbital_lab(use_bus=args.bus)
    if args.cmd == "nbody":
        from spacelab.sims.nbody_sandbox import run_nbody_sandbox
        return run_nbody_sandbox(use_bus=args.bus)
    if args.cmd == "lander":
        from spacelab.sims.lander_sim import run_lander_sim
        return run_lander_sim(use_bus=args.bus)
    if args.cmd == "attitude":
        from spacelab.sims.attitude_lab import run_attitude_lab
        return run_attitude_lab(use_bus=args.bus)
    if args.cmd == "rocket":
        from spacelab.sims.rocket_designer import run_rocket_designer
        return run_rocket_designer(use_bus=args.bus)
    if args.cmd == "ascii-orbit":
        from spacelab.tui.ascii_orbit import run_ascii_orbit
        return run_ascii_orbit(snapshot=args.snapshot)
    if args.cmd == "bus":
        from spacelab.bus.broker import TelemetryBroker
        broker = TelemetryBroker(quiet=args.quiet)
        broker.serve_forever()
        return 0
    if args.cmd == "send":
        from spacelab.bus.client import BusClient
        c = BusClient(source="cli-send")
        if not c.connect(timeout=0.5):
            print("error: telemetry bus is not running. Start `./space-lab bus` or a mission first.", file=sys.stderr)
            return 1
        ok = c.send_command(args.target, args.command, args.args)
        c.close()
        print(f"Sent cmd.{args.target}: {args.command} {' '.join(args.args)}" if ok else "Failed to transmit")
        return 0 if ok else 1
    if args.cmd == "dash":
        if args.gui:
            from spacelab.ui.panes import run_telemetry_console_gui
            return run_telemetry_console_gui()
        from spacelab.tui.telemetry_dash import run_telemetry_dash_tui
        return run_telemetry_dash_tui()
    if args.cmd == "health":
        if args.gui:
            from spacelab.ui.panes import run_health_monitor_gui
            return run_health_monitor_gui()
        from spacelab.tui.health_monitor import run_health_monitor_tui
        return run_health_monitor_tui(once=args.once)
    if args.cmd == "record":
        from spacelab.bus.recorder import FlightRecorder
        rec = FlightRecorder(Path(args.out) if args.out else None)
        print(f"Recording live bus telemetry for {args.duration:.1f}s -> {rec.out_path}")
        n = rec.record_from_bus(duration_s=args.duration)
        print(f"Saved {n} frames to {rec.out_path}")
        return 0
    if args.cmd == "replay":
        from spacelab.bus.recorder import FlightReplay
        rep = FlightReplay(Path(args.file))
        info = rep.summary()
        print(f"Recording: {info['file']}  |  frames={info['frames']}  |  duration={info['duration_s']}s")
        for topic, cnt in sorted(info["topics"].items()):
            print(f"  {topic:<24} {cnt} frames")
        if not args.info:
            sent = rep.replay_to_bus(speed=args.speed)
            print(f"Replayed {sent} frames onto live bus at {args.speed}x speed.")
        return 0
    if args.cmd == "fdir":
        from spacelab.bus.watchdog import run_fdir_drill
        rep = run_fdir_drill(verbose=True)
        print(
            f"\nSummary: heartbeats={rep.heartbeats_received}, faults_detected={rep.faults_detected}, "
            f"recoveries={rep.recoveries_completed}"
        )
        return 0 if rep.recoveries_completed >= 1 else 1
    if args.cmd == "jitter":
        from spacelab.linux.realtime import measure_loop_jitter
        stats = measure_loop_jitter(target_hz=args.hz, duration_s=args.duration, work_iterations=args.work)
        print(stats.format_report())
        return 0
    if args.cmd == "bench":
        from spacelab.core.c_bridge import run_benchmark
        res = run_benchmark(n_bodies=args.bodies, steps=args.steps)
        print(f"N-Body Velocity Verlet Benchmark ({res['n_bodies']} bodies x {res['steps']} steps)")
        print(f"  Pure Python : {res['python_ms']:.2f} ms")
        if res["c11_available"]:
            print(f"  C11 Kernel  : {res['c11_ms']:.2f} ms  ({res['speedup']:.1f}x faster!, max |dr|={res['max_pos_diff']:.2e})")
        else:
            print("  C11 Kernel  : not built yet (optional: run `make c-kernels`)")
        return 0
    if args.cmd == "mission":
        return _cmd_mission(args)
    if args.cmd == "lab":
        return _cmd_lab(args)
    if args.cmd in ("anomaly", "check"):
        return _cmd_anomaly(args)

    parser.print_help()
    return 1
