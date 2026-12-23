"""Cosmic Blue Mission Control Hub GUI (`./space-lab` or `./space-lab gui`).

One-click launcher for:
  - All 6 zero-GPU GTK3+Cairo space simulators
  - 3-window auto-tiled Mission Control layouts (designed for sgl-quadrants!)
  - Built-in reader for all 12 hands-on learning labs
  - Interactive Mission Anomaly debugging status & verifier runner
  - Linux systems tools (Doctor, Loop Jitter, FDIR Watchdog, C11 Benchmark)
"""
from __future__ import annotations

import subprocess
import sys
import threading
from pathlib import Path
from typing import List, Tuple

from spacelab.core.c_bridge import has_c_kernels, run_benchmark
from spacelab.linux.realtime import measure_loop_jitter
from spacelab.ui.theme import apply_cosmic_theme, require_gtk

REPO_ROOT = Path(__file__).resolve().parent.parent.parent

SIM_CATALOG: List[Tuple[str, str, str, str]] = [
    (
        "vectors",
        "1. Thrust, Vectors & Forces Lab",
        "Add/drag force vectors, see live F = ma net resultant, rocket thrust-to-weight, drag, and dot/cross products.",
        "Labs 04",
    ),
    (
        "orbit",
        "2. Orbital Mechanics & Integrator Race",
        "Fire prograde/retrograde/radial burns, plot Hohmann transfers, and race Euler vs RK4 vs Verlet energy conservation.",
        "Labs 05–07",
    ),
    (
        "nbody",
        "3. N-Body Gravity & Slingshot Sandbox",
        "Solar System, Earth-Moon Lagrange points (L1-L5), Figure-8 three-body, gravity-assist slingshot + click-to-spawn!",
        "Lab 08",
    ),
    (
        "lander",
        "4. Powered Descent Lander (PID & Suicide Burn)",
        "Fly manual gimbaled thrust & RCS on Moon/Mars/Earth or toggle live PID + suicide-burn autopilot with vector HUD.",
        "Lab 10",
    ),
    (
        "attitude",
        "5. Spacecraft ADCS & 3D Wireframe Satellite",
        "3D projected CubeSat on pure 2D Cairo: quaternions, reaction wheels with saturation, RCS momentum desaturation.",
        "Lab 11",
    ),
    (
        "rocket",
        "6. Multi-Stage Rocket & Ascent to LEO",
        "Interactive Tsiolkovsky stage designer + curved-Earth 2D gravity-turn launch with Max-Q, drag/gravity losses & orbit.",
        "Lab 09",
    ),
]


def _spawn_module(args: List[str]) -> None:
    subprocess.Popen(
        [sys.executable, "-m", "spacelab", *args],
        cwd=str(REPO_ROOT),
        start_new_session=True,
    )


def run_hub_gui() -> int:
    Gtk, Gdk, GLib, cairo = require_gtk()
    apply_cosmic_theme()

    win = Gtk.Window(title="Space Lab (SGL) :: Mission Control Hub")
    win.set_default_size(980, 660)
    win.set_resizable(True)

    root_box = Gtk.Box(orientation=Gtk.Orientation.VERTICAL, spacing=8)
    root_box.set_margin_top(10)
    root_box.set_margin_bottom(10)
    root_box.set_margin_start(12)
    root_box.set_margin_end(12)
    win.add(root_box)

    # Top banner
    banner = Gtk.Box(orientation=Gtk.Orientation.HORIZONTAL, spacing=10)
    title_col = Gtk.Box(orientation=Gtk.Orientation.VERTICAL, spacing=2)
    t_lbl = Gtk.Label(xalign=0.0)
    t_lbl.set_markup("<span size='x-large' weight='bold' foreground='#dbe6ff'>SGL SPACE LAB</span>  <span foreground='#4f86f7'>Mission Control Hub</span>")
    s_lbl = Gtk.Label(xalign=0.0)
    s_lbl.get_style_context().add_class("cosmic-subtitle")
    c11_tag = "C11 kernels active" if has_c_kernels() else "Pure-Python zero-install mode"
    s_lbl.set_text(f"Lenovo Yoga 83QR Space Grade Linux Edition  •  Zero-GPU Cairo  •  {c11_tag}")
    title_col.pack_start(t_lbl, False, False, 0)
    title_col.pack_start(s_lbl, False, False, 0)
    banner.pack_start(title_col, True, True, 0)

    btn_dash = Gtk.Button(label="Telemetry Console")
    btn_dash.connect("clicked", lambda *_: _spawn_module(["dash", "--gui"]))
    btn_health = Gtk.Button(label="Yoga Health Monitor")
    btn_health.connect("clicked", lambda *_: _spawn_module(["health", "--gui"]))
    banner.pack_end(btn_health, False, False, 0)
    banner.pack_end(btn_dash, False, False, 0)
    root_box.pack_start(banner, False, False, 0)

    notebook = Gtk.Notebook()
    root_box.pack_start(notebook, True, True, 0)

    # ---------------- TAB 1: SIMULATORS ----------------
    sim_scroll = Gtk.ScrolledWindow()
    sim_scroll.set_policy(Gtk.PolicyType.NEVER, Gtk.PolicyType.AUTOMATIC)
    sim_grid = Gtk.Grid(column_spacing=10, row_spacing=10)
    sim_grid.set_margin_top(10)
    sim_grid.set_margin_bottom(10)
    sim_grid.set_margin_start(6)
    sim_grid.set_margin_end(6)
    sim_grid.set_column_homogeneous(True)
    sim_scroll.add(sim_grid)

    for idx, (cmd, name, desc, lab_ref) in enumerate(SIM_CATALOG):
        card = Gtk.Box(orientation=Gtk.Orientation.VERTICAL, spacing=6)
        card.get_style_context().add_class("cosmic-card")

        lbl_name = Gtk.Label(xalign=0.0)
        lbl_name.get_style_context().add_class("cosmic-title")
        lbl_name.set_text(name)
        card.pack_start(lbl_name, False, False, 0)

        lbl_desc = Gtk.Label(xalign=0.0)
        lbl_desc.set_line_wrap(True)
        lbl_desc.set_max_width_chars(46)
        lbl_desc.get_style_context().add_class("cosmic-subtitle")
        lbl_desc.set_text(f"{desc}\n[{lab_ref}]")
        card.pack_start(lbl_desc, True, True, 0)

        btn_row = Gtk.Box(orientation=Gtk.Orientation.HORIZONTAL, spacing=6)
        b_solo = Gtk.Button(label="Launch Simulator")
        b_solo.get_style_context().add_class("cosmic-primary")
        b_solo.connect("clicked", lambda _b, c=cmd: _spawn_module([c, "--bus"]))

        b_mission = Gtk.Button(label="3-Pane Mission")
        b_mission.set_tooltip_text("Opens Simulator + Telemetry Console + Health Monitor for sgl-quadrants tiling")

        def launch_3pane(_b, c=cmd):
            _spawn_module(["bus", "--quiet"])
            GLib.timeout_add(250, lambda: (_spawn_module([c, "--bus"]), False)[1])
            GLib.timeout_add(650, lambda: (_spawn_module(["dash", "--gui"]), False)[1])
            GLib.timeout_add(1000, lambda: (_spawn_module(["health", "--gui"]), False)[1])

        b_mission.connect("clicked", launch_3pane)
        btn_row.pack_start(b_solo, True, True, 0)
        btn_row.pack_start(b_mission, False, False, 0)
        card.pack_end(btn_row, False, False, 0)

        sim_grid.attach(card, idx % 2, idx // 2, 1, 1)

    notebook.append_page(sim_scroll, Gtk.Label(label="Simulators (6)"))

    # ---------------- TAB 2: 12-LAB CURRICULUM ----------------
    curr_pane = Gtk.Paned(orientation=Gtk.Orientation.HORIZONTAL)
    curr_pane.set_position(270)

    lab_list_box = Gtk.ListBox()
    lab_list_scroll = Gtk.ScrolledWindow()
    lab_list_scroll.set_policy(Gtk.PolicyType.NEVER, Gtk.PolicyType.AUTOMATIC)
    lab_list_scroll.add(lab_list_box)
    curr_pane.pack1(lab_list_scroll, False, False)

    lab_view = Gtk.TextView()
    lab_view.set_editable(False)
    lab_view.set_wrap_mode(Gtk.WrapMode.WORD_CHAR)
    lab_view.set_left_margin(12)
    lab_view.set_right_margin(12)
    lab_view.set_top_margin(10)
    lab_view.get_style_context().add_class("cosmic-mono")
    lab_view_scroll = Gtk.ScrolledWindow()
    lab_view_scroll.add(lab_view)
    curr_pane.pack2(lab_view_scroll, True, False)

    curr_dir = REPO_ROOT / "curriculum"
    lab_files = sorted(p for p in curr_dir.glob("*.md") if p.name != "README.md") if curr_dir.exists() else []
    row_to_path = {}
    for p in lab_files:
        row = Gtk.ListBoxRow()
        lbl = Gtk.Label(xalign=0.0, label=p.stem.replace("_", " ").title())
        lbl.set_margin_top(6)
        lbl.set_margin_bottom(6)
        lbl.set_margin_start(8)
        row.add(lbl)
        lab_list_box.add(row)
        row_to_path[row] = p

    def on_lab_selected(_box, row):
        if row is None:
            return
        path = row_to_path.get(row)
        if path and path.exists():
            lab_view.get_buffer().set_text(path.read_text(encoding="utf-8"))

    lab_list_box.connect("row-selected", on_lab_selected)
    if lab_files:
        lab_list_box.select_row(lab_list_box.get_row_at_index(0))

    notebook.append_page(curr_pane, Gtk.Label(label="Curriculum (12 Labs)"))

    # ---------------- TAB 3: MISSION ANOMALIES ----------------
    anom_box = Gtk.Box(orientation=Gtk.Orientation.VERTICAL, spacing=8)
    anom_box.set_margin_top(10)
    anom_box.set_margin_start(8)
    anom_box.set_margin_end(8)

    anom_hdr = Gtk.Box(orientation=Gtk.Orientation.HORIZONTAL, spacing=8)
    anom_info = Gtk.Label(
        xalign=0.0,
        label="Fix real spacecraft bugs in anomalies/*/mission.py, then click Verify All Missions.",
    )
    anom_btn = Gtk.Button(label="Verify All Missions")
    anom_btn.get_style_context().add_class("cosmic-primary")
    anom_hdr.pack_start(anom_info, True, True, 0)
    anom_hdr.pack_end(anom_btn, False, False, 0)
    anom_box.pack_start(anom_hdr, False, False, 0)

    anom_out = Gtk.TextView()
    anom_out.set_editable(False)
    anom_out.set_monospace(True)
    anom_out.get_style_context().add_class("cosmic-mono")
    anom_sw = Gtk.ScrolledWindow()
    anom_sw.add(anom_out)
    anom_box.pack_start(anom_sw, True, True, 0)

    def run_anomalies(*_args):
        anom_out.get_buffer().set_text("Running Mission Anomaly verifier...")

        def worker():
            res = subprocess.run(
                [sys.executable, "-m", "spacelab", "check"],
                cwd=str(REPO_ROOT),
                capture_output=True,
                text=True,
            )
            txt = (res.stdout or "") + (res.stderr or "")
            GLib.idle_add(lambda: anom_out.get_buffer().set_text(txt))

        threading.Thread(target=worker, daemon=True).start()

    anom_btn.connect("clicked", run_anomalies)
    anom_out.get_buffer().set_text(
        "Mission Anomaly Debugging Challenges:\n"
        "  01_unit_mismatch           - Mars Climate Orbiter lbf vs Newton thrust bug\n"
        "  02_euler_orbit_decay       - Satellite spiraling out of LEO (integrator bug)\n"
        "  03_hohmann_missed_burn     - Mars transfer misses target (vis-viva bug)\n"
        "  04_lander_pid_oscillation  - Lunar lander crashes (inverted derivative / windup)\n"
        "  05_stage_separation_bug    - Two-stage rocket fails to shed dry stage mass\n"
        "  06_crc_corrupted_telemetry - Ground station accepts corrupted binary frames\n\n"
        "Click 'Verify All Missions' above or run `./space-lab check` in terminal."
    )
    notebook.append_page(anom_box, Gtk.Label(label="Anomalies (6)"))

    # ---------------- TAB 4: LINUX & BENCHMARK TOOLS ----------------
    tools_box = Gtk.Box(orientation=Gtk.Orientation.VERTICAL, spacing=8)
    tools_box.set_margin_top(10)
    tools_box.set_margin_start(8)
    tools_box.set_margin_end(8)

    btn_bar = Gtk.Box(orientation=Gtk.Orientation.HORIZONTAL, spacing=6)
    tools_out = Gtk.TextView()
    tools_out.set_editable(False)
    tools_out.set_monospace(True)
    tools_out.get_style_context().add_class("cosmic-mono")
    tools_sw = Gtk.ScrolledWindow()
    tools_sw.add(tools_out)

    def run_bg(label: str, fn):
        tools_out.get_buffer().set_text(f"Running {label}...")

        def w():
            try:
                text = fn()
            except Exception as exc:
                text = f"Error: {exc}"
            GLib.idle_add(lambda: tools_out.get_buffer().set_text(text))

        threading.Thread(target=w, daemon=True).start()

    def do_doctor():
        r = subprocess.run([sys.executable, str(REPO_ROOT / "scripts/doctor.py")], capture_output=True, text=True)
        return r.stdout + r.stderr

    def do_jitter():
        return measure_loop_jitter(target_hz=100.0, duration_s=1.2).format_report()

    def do_bench():
        b = run_benchmark(n_bodies=24, steps=350)
        lines = [
            f"N-Body Velocity Verlet Benchmark ({b['n_bodies']} bodies x {b['steps']} steps)",
            "-" * 60,
            f"  Pure Python : {b['python_ms']:.2f} ms",
        ]
        if b["c11_available"]:
            lines.append(f"  C11 Kernel  : {b['c11_ms']:.2f} ms")
            lines.append(f"  Speedup     : {b['speedup']:.1f}x faster!")
            lines.append(f"  Max |dr|    : {b['max_pos_diff']:.3e}")
        else:
            lines.append("  C11 Kernel  : not built yet (optional: `make c-kernels` after `yoga-setup-extras.sh`)")
        return "\n".join(lines)

    def do_fdir():
        r = subprocess.run([sys.executable, "-m", "spacelab", "fdir"], cwd=str(REPO_ROOT), capture_output=True, text=True)
        return r.stdout + r.stderr

    for lbl, fn in (
        ("Run Doctor", do_doctor),
        ("100 Hz Loop Jitter", do_jitter),
        ("FDIR Watchdog Drill", do_fdir),
        ("Python vs C11 Bench", do_bench),
    ):
        b = Gtk.Button(label=lbl)
        b.connect("clicked", lambda _w, l=lbl, f=fn: run_bg(l, f))
        btn_bar.pack_start(b, False, False, 0)

    tools_box.pack_start(btn_bar, False, False, 0)
    tools_box.pack_start(tools_sw, True, True, 0)
    tools_out.get_buffer().set_text("Select a Linux / Flight-Software diagnostic above to run it live.")
    notebook.append_page(tools_box, Gtk.Label(label="Linux & Tools"))

    win.connect("destroy", Gtk.main_quit)
    win.show_all()
    Gtk.main()
    return 0
