"""Optional ctypes bridge to C11 flight kernels (`c_kernels/libspacelab.so`).

Everything in sgl-space-lab works 100% in pure Python with zero compilation.
When you compile `c_kernels/` (via `make c-kernels`), this bridge loads the
native ARM64/x86_64 C11 shared library so you can accelerate N-body physics,
CRC-16 telemetry checks, and PID loops — and benchmark Python vs. C side by side!
"""
from __future__ import annotations

import ctypes
import math
import time
from pathlib import Path
from typing import List, Optional, Sequence, Tuple

from spacelab.core.constants import G
from spacelab.core.integrators import NBody, step_nbody_verlet
from spacelab.core.vec import Vec2

REPO_ROOT = Path(__file__).resolve().parent.parent.parent
DEFAULT_LIB_PATH = REPO_ROOT / "c_kernels" / "libspacelab.so"

_LIB: Optional[ctypes.CDLL] = None
_TRIED = False


def load_c_library(path: Optional[Path] = None) -> Optional[ctypes.CDLL]:
    """Load libspacelab.so if compiled; returns None cleanly if unavailable."""
    global _LIB, _TRIED
    if path is None and _TRIED:
        return _LIB
    target = path or DEFAULT_LIB_PATH
    if not target.exists():
        if path is None:
            _TRIED = True
        return None
    try:
        lib = ctypes.CDLL(str(target))
        # void sl_nbody_verlet_steps(int n, const double *m, double *x, double *y,
        #                            double *vx, double *vy, double dt, int steps,
        #                            double g_const, double softening)
        lib.sl_nbody_verlet_steps.argtypes = [
            ctypes.c_int,
            ctypes.POINTER(ctypes.c_double),
            ctypes.POINTER(ctypes.c_double),
            ctypes.POINTER(ctypes.c_double),
            ctypes.POINTER(ctypes.c_double),
            ctypes.POINTER(ctypes.c_double),
            ctypes.c_double,
            ctypes.c_int,
            ctypes.c_double,
            ctypes.c_double,
        ]
        lib.sl_nbody_verlet_steps.restype = None

        # uint16_t sl_crc16_ccitt(const uint8_t *data, size_t len)
        lib.sl_crc16_ccitt.argtypes = [ctypes.c_char_p, ctypes.c_size_t]
        lib.sl_crc16_ccitt.restype = ctypes.c_uint16

        # double sl_pid_step(double kp, double ki, double kd, double error, double dt,
        #                    double out_min, double out_max, double i_limit,
        #                    double *integral, double *prev_error, int *initialized)
        lib.sl_pid_step.argtypes = [
            ctypes.c_double,
            ctypes.c_double,
            ctypes.c_double,
            ctypes.c_double,
            ctypes.c_double,
            ctypes.c_double,
            ctypes.c_double,
            ctypes.c_double,
            ctypes.POINTER(ctypes.c_double),
            ctypes.POINTER(ctypes.c_double),
            ctypes.POINTER(ctypes.c_int),
        ]
        lib.sl_pid_step.restype = ctypes.c_double

        if path is None:
            _LIB = lib
            _TRIED = True
        return lib
    except OSError:
        if path is None:
            _TRIED = True
        return None


def has_c_kernels() -> bool:
    return load_c_library() is not None


def crc16_ccitt(data: bytes) -> int:
    """CRC-16/CCITT-FALSE (poly 0x1021, init 0xFFFF). Uses C11 kernel if available."""
    lib = load_c_library()
    if lib is not None:
        return int(lib.sl_crc16_ccitt(data, len(data)))
    crc = 0xFFFF
    for byte in data:
        crc ^= byte << 8
        for _ in range(8):
            if crc & 0x8000:
                crc = ((crc << 1) ^ 0x1021) & 0xFFFF
            else:
                crc = (crc << 1) & 0xFFFF
    return crc


def nbody_verlet_steps_fast(
    bodies: Sequence[NBody],
    dt: float,
    steps: int = 1,
    g_const: float = G,
    softening: float = 0.0,
) -> str:
    """Advance N-body system using C11 kernel when available (pure Python fallback).

    Returns backend name ("c11" or "python").
    """
    lib = load_c_library()
    n = len(bodies)
    if lib is not None and n > 0 and not any(b.fixed for b in bodies):
        arr = ctypes.c_double * n
        m = arr(*(b.mass for b in bodies))
        x = arr(*(b.pos.x for b in bodies))
        y = arr(*(b.pos.y for b in bodies))
        vx = arr(*(b.vel.x for b in bodies))
        vy = arr(*(b.vel.y for b in bodies))
        lib.sl_nbody_verlet_steps(n, m, x, y, vx, vy, dt, steps, g_const, softening)
        for i, b in enumerate(bodies):
            b.pos = Vec2(x[i], y[i])
            b.vel = Vec2(vx[i], vy[i])
        return "c11"

    for _ in range(steps):
        step_nbody_verlet(bodies, dt, g_const=g_const, softening=softening, max_trail=0)
    return "python"


def run_benchmark(n_bodies: int = 24, steps: int = 400) -> dict:
    """Benchmark pure-Python vs. C11 Velocity Verlet N-body integration."""
    def make_ring() -> List[NBody]:
        out = [NBody("Star", 1000.0, Vec2(0.0, 0.0), Vec2(0.0, 0.0))]
        for i in range(1, n_bodies):
            ang = 2.0 * math.pi * i / (n_bodies - 1)
            r = 5.0 + 0.8 * i
            v = math.sqrt(1000.0 / r)
            out.append(
                NBody(
                    f"Body-{i}",
                    0.5,
                    Vec2(r * math.cos(ang), r * math.sin(ang)),
                    Vec2(-v * math.sin(ang), v * math.cos(ang)),
                )
            )
        return out

    # Pure Python run
    py_bodies = make_ring()
    t0 = time.perf_counter()
    for _ in range(steps):
        step_nbody_verlet(py_bodies, 0.01, g_const=1.0, softening=0.05, max_trail=0)
    py_sec = time.perf_counter() - t0

    result = {
        "n_bodies": n_bodies,
        "steps": steps,
        "python_ms": py_sec * 1000.0,
        "c11_available": has_c_kernels(),
        "c11_ms": None,
        "speedup": None,
        "max_pos_diff": None,
    }

    if has_c_kernels():
        c_bodies = make_ring()
        t0 = time.perf_counter()
        nbody_verlet_steps_fast(c_bodies, 0.01, steps=steps, g_const=1.0, softening=0.05)
        c_sec = time.perf_counter() - t0
        max_diff = max(a.pos.distance_to(b.pos) for a, b in zip(py_bodies, c_bodies))
        result["c11_ms"] = c_sec * 1000.0
        result["speedup"] = py_sec / c_sec if c_sec > 0 else float("inf")
        result["max_pos_diff"] = max_diff

    return result
