#!/usr/bin/env python3
"""Environment & hardware readiness check for sgl-space-lab.

Run via `./space-lab doctor` to inspect:
  - Python, OS, CPU architecture (aarch64 vs x86_64), Alpine sandbox state
  - Core GUI stack (GTK 3 + Cairo via PyGObject) — zero extra installs on Yoga SGL
  - Optional accelerators (C11 libspacelab.so, gcc, numpy, pytest)
  - IPC runtime directory writability (shared across sgl-alpine windows)
  - Yoga 83QR hardware sensors (/sys/class/power_supply, CPU freq clusters)
"""
from __future__ import annotations

import os
import platform
import shutil
import sys
from pathlib import Path

# Allow running directly as `python3 scripts/doctor.py`
REPO_ROOT = Path(__file__).resolve().parent.parent
if str(REPO_ROOT) not in sys.path:
    sys.path.insert(0, str(REPO_ROOT))


def _status(ok: bool, label: str, detail: str, optional: bool = False) -> bool:
    tag = " OK " if ok else ("OPT " if optional else "MISS")
    color = "\033[38;2;92;214;141m" if ok else ("\033[38;2;247;198;79m" if optional else "\033[38;2;242;109;109m")
    reset = "\033[0m"
    if not sys.stdout.isatty():
        color = reset = ""
    print(f"  [{color}{tag}{reset}] {label:<26} {detail}")
    return ok or optional


def main() -> int:
    print("sgl-space-lab :: Environment Doctor")
    print("=" * 64)

    all_core_ok = True

    # 1. OS & architecture
    arch = platform.machine()
    py_ver = platform.python_version()
    alpine_file = Path("/etc/alpine-release")
    alpine_ver = alpine_file.read_text().strip() if alpine_file.exists() else None
    env_desc = f"Alpine {alpine_ver}" if alpine_ver else platform.platform()
    _status(True, "Platform / Arch", f"{env_desc} ({arch})")
    all_core_ok &= _status(sys.version_info >= (3, 9), "Python 3.9+", f"Python {py_ver} ({sys.executable})")

    # 2. Core GUI dependencies (GTK3 + Cairo)
    gtk_ok = False
    gtk_detail = "not installed (CLI & terminal TUI modes still work)"
    try:
        import cairo  # type: ignore
        import gi  # type: ignore

        gi.require_version("Gtk", "3.0")
        from gi.repository import Gtk  # type: ignore

        gtk_ver = f"{Gtk.get_major_version()}.{Gtk.get_minor_version()}.{Gtk.get_micro_version()}"
        gtk_ok = True
        gtk_detail = f"GTK {gtk_ver} + pycairo {cairo.version}"
    except Exception as exc:
        gtk_detail = f"unavailable ({exc.__class__.__name__}: {exc})"
    _status(gtk_ok, "GTK3 + Cairo (GUI sims)", gtk_detail, optional=True)

    # 3. Display & terminal
    display = os.environ.get("DISPLAY") or os.environ.get("WAYLAND_DISPLAY")
    _status(bool(display), "Graphical Display", display or "none (use TUI/CLI commands)", optional=True)

    # 4. Shared IPC runtime directory
    xdg_run = os.environ.get("XDG_RUNTIME_DIR", "")
    cache_dir = Path.home() / ".cache" / "sgl-space-lab"
    runtime_dir = Path(xdg_run) / "sgl-space-lab" if xdg_run and os.access(xdg_run, os.W_OK) else cache_dir
    try:
        runtime_dir.mkdir(parents=True, exist_ok=True)
        rt_ok = os.access(runtime_dir, os.W_OK)
        rt_detail = str(runtime_dir) + (" (shared across sgl-alpine!)" if xdg_run else " ($HOME fallback)")
    except OSError as exc:
        rt_ok = False
        rt_detail = f"cannot create {runtime_dir}: {exc}"
    all_core_ok &= _status(rt_ok, "IPC Socket Directory", rt_detail)

    # 5. Optional C11 kernels & science tools
    so_path = REPO_ROOT / "c_kernels" / "libspacelab.so"
    _status(
        so_path.exists(),
        "C11 Kernels (libspacelab)",
        str(so_path) if so_path.exists() else "not built yet (optional: run `make c-kernels`)",
        optional=True,
    )
    gcc = shutil.which("gcc") or shutil.which("clang")
    _status(bool(gcc), "C Compiler (gcc/clang)", gcc or "not installed (run scripts/yoga-setup-extras.sh in box)", optional=True)

    try:
        import numpy  # type: ignore

        _status(True, "NumPy (optional)", f"numpy {numpy.__version__}", optional=True)
    except ImportError:
        _status(False, "NumPy (optional)", "not installed (pure-Python core needs zero deps)", optional=True)

    # 6. Yoga 83QR hardware probes
    batt_yoga = Path("/sys/class/power_supply/qcom-battmgr-bat")
    cpu_freq_dir = Path("/sys/devices/system/cpu/cpu0/cpufreq")
    cpus = os.cpu_count() or 1
    _status(True, "CPU Cores", f"{cpus} logical cores" + (" (cpufreq active)" if cpu_freq_dir.exists() else ""))
    if batt_yoga.exists():
        cap = (batt_yoga / "capacity").read_text().strip() if (batt_yoga / "capacity").exists() else "?"
        stat = (batt_yoga / "status").read_text().strip() if (batt_yoga / "status").exists() else "?"
        _status(True, "Yoga 83QR Battery", f"{cap}% ({stat}) via qcom-battmgr-bat")
    else:
        any_bat = list(Path("/sys/class/power_supply").glob("*")) if Path("/sys/class/power_supply").exists() else []
        _status(bool(any_bat), "Power Supply sysfs", f"{len(any_bat)} device(s)" if any_bat else "none (VM/WSL/desktop)", optional=True)

    print("-" * 64)
    if all_core_ok:
        print("Ready for flight! Next steps:")
        print("  ./space-lab                 # Launch Cosmic Blue Mission Control Hub")
        print("  ./space-lab mission orbital # 3-window auto-tiled orbital console")
        print("  ./space-lab lab list        # Start the 12-part learning track")
        print("  ./space-lab check           # Run Mission Anomaly verifier")
        return 0
    print("Some core checks failed — see MISS items above.")
    return 1


if __name__ == "__main__":
    raise SystemExit(main())
