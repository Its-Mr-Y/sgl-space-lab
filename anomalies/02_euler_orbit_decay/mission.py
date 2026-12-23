"""Anomaly 02: Fix the spiraling LEO satellite integrator bug!

Run `./space-lab check 2` after editing this file.
"""
from typing import Tuple

from spacelab.core.integrators import step_euler, step_rk4, step_velocity_verlet  # noqa: F401
from spacelab.core.vec import Vec2


def propagate_orbit(r0: Vec2, v0: Vec2, mu: float, duration_s: float) -> Tuple[Vec2, Vec2]:
    """Propagate a two-body spacecraft state (r0, v0) forward by duration_s seconds."""
    def gravity(r: Vec2, _v: Vec2, _t: float) -> Vec2:
        d = r.mag()
        return r * (-mu / (d * d * d))

    # BUG: Explicit Forward Euler + huge 120s step pumps artificial energy into the orbit!
    dt = 120.0
    steps = int(duration_s / dt)
    r, v = r0, v0
    t = 0.0
    for _ in range(steps):
        r, v = step_euler(r, v, t, dt, gravity)
        t += dt
    rem = duration_s - t
    if rem > 1e-9:
        r, v = step_euler(r, v, t, rem, gravity)
    return r, v
