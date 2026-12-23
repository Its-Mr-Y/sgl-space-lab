"""Numerical integrators for orbital mechanics and N-body physics.

Why this module matters:
  Differential equations like r'' = -mu * r / |r|^3 rarely have closed-form
  solutions once you add drag, thrust, or a third gravitational body.
  Choosing the right integrator determines whether your simulated satellite
  stays in orbit for 10,000 revolutions or spirals into deep space!

Included methods:
  1. Explicit Euler       (1st-order, non-symplectic -> gains energy in orbits!)
  2. Semi-Implicit Euler  (1st-order, symplectic     -> bounded energy error)
  3. Velocity Verlet      (2nd-order, symplectic     -> rock-solid long-term orbits)
  4. Classical RK4        (4th-order, non-symplectic -> ultra-accurate per step)
  5. Adaptive RK45        (Dormand-Prince embedded   -> adjusts dt automatically)
"""
from __future__ import annotations

import math
from dataclasses import dataclass
from typing import Callable, List, Sequence, Tuple

from spacelab.core.constants import G
from spacelab.core.vec import Vec2

AccelFn2D = Callable[[Vec2, Vec2, float], Vec2]


def step_euler(r: Vec2, v: Vec2, t: float, dt: float, accel: AccelFn2D) -> Tuple[Vec2, Vec2]:
    """Explicit (Forward) Euler: uses old velocity to update position.

    Educational note: On a circular orbit, moving straight along the tangent
    always pushes the spacecraft slightly OUTSIDE the circle, artificially
    pumping mechanical energy into the orbit every single step.
    """
    a = accel(r, v, t)
    return r + v * dt, v + a * dt


def step_semi_implicit_euler(
    r: Vec2, v: Vec2, t: float, dt: float, accel: AccelFn2D
) -> Tuple[Vec2, Vec2]:
    """Symplectic (Semi-Implicit) Euler: updates velocity FIRST, then position.

    Swapping those two lines makes the method symplectic (area-preserving in
    phase space), so orbital energy oscillates around the true value instead
    of exploding!
    """
    a = accel(r, v, t)
    v_next = v + a * dt
    r_next = r + v_next * dt
    return r_next, v_next


def step_velocity_verlet(
    r: Vec2, v: Vec2, t: float, dt: float, accel: AccelFn2D
) -> Tuple[Vec2, Vec2]:
    """Velocity Verlet (2nd-order symplectic, time-reversible).

    The workhorse of molecular dynamics and long-term Solar System simulations.
    """
    a0 = accel(r, v, t)
    r_next = r + v * dt + a0 * (0.5 * dt * dt)
    v_half = v + a0 * (0.5 * dt)
    a1 = accel(r_next, v_half, t + dt)
    v_next = v + (a0 + a1) * (0.5 * dt)
    return r_next, v_next


def step_rk4(r: Vec2, v: Vec2, t: float, dt: float, accel: AccelFn2D) -> Tuple[Vec2, Vec2]:
    """Classical 4th-order Runge-Kutta (RK4).

    Samples four slopes across [t, t + dt] and takes a weighted average
    (1/6, 2/6, 2/6, 1/6). Local truncation error scales as O(dt^5).
    """
    k1_r = v
    k1_v = accel(r, v, t)

    r2 = r + k1_r * (0.5 * dt)
    v2 = v + k1_v * (0.5 * dt)
    k2_r = v2
    k2_v = accel(r2, v2, t + 0.5 * dt)

    r3 = r + k2_r * (0.5 * dt)
    v3 = v + k2_v * (0.5 * dt)
    k3_r = v3
    k3_v = accel(r3, v3, t + 0.5 * dt)

    r4 = r + k3_r * dt
    v4 = v + k3_v * dt
    k4_r = v4
    k4_v = accel(r4, v4, t + dt)

    r_next = r + (k1_r + k2_r * 2.0 + k3_r * 2.0 + k4_r) * (dt / 6.0)
    v_next = v + (k1_v + k2_v * 2.0 + k3_v * 2.0 + k4_v) * (dt / 6.0)
    return r_next, v_next


def step_rk45_adaptive(
    r: Vec2,
    v: Vec2,
    t: float,
    dt: float,
    accel: AccelFn2D,
    tol: float = 1e-6,
    min_dt: float = 1e-4,
    max_dt: float = 3600.0,
) -> Tuple[Vec2, Vec2, float, float]:
    """Adaptive step-doubling RK45-style integrator (returns r_next, v_next, dt_used, dt_next).

    Takes one full step of `dt` and two half-steps of `dt/2`, uses Richardson
    extrapolation for 5th-order accuracy, and shrinks `dt` near periapsis
    (high curvature/gravity) while stretching `dt` near apoapsis!
    """
    cur_dt = max(min_dt, min(max_dt, dt))
    for _ in range(12):
        r_full, v_full = step_rk4(r, v, t, cur_dt, accel)
        r_mid, v_mid = step_rk4(r, v, t, 0.5 * cur_dt, accel)
        r_half, v_half = step_rk4(r_mid, v_mid, t + 0.5 * cur_dt, 0.5 * cur_dt, accel)

        err_r = (r_half - r_full).mag() / max(1.0, r_half.mag())
        err_v = (v_half - v_full).mag() / max(1.0, v_half.mag())
        err = max(err_r, err_v)

        if err <= tol or cur_dt <= min_dt:
            # 5th-order Richardson extrapolation
            r_ext = r_half + (r_half - r_full) * (1.0 / 15.0)
            v_ext = v_half + (v_half - v_full) * (1.0 / 15.0)
            if err == 0.0:
                next_dt = min(max_dt, cur_dt * 2.0)
            else:
                factor = 0.9 * (tol / err) ** 0.2
                next_dt = max(min_dt, min(max_dt, cur_dt * max(0.25, min(2.5, factor))))
            return r_ext, v_ext, cur_dt, next_dt

        factor = 0.85 * (tol / err) ** 0.25
        cur_dt = max(min_dt, cur_dt * max(0.1, min(0.5, factor)))

    r_fallback, v_fallback = step_rk4(r, v, t, cur_dt, accel)
    return r_fallback, v_fallback, cur_dt, cur_dt


INTEGRATORS = {
    "euler": step_euler,
    "semi_implicit": step_semi_implicit_euler,
    "verlet": step_velocity_verlet,
    "rk4": step_rk4,
}


def step_2d(
    method: str, r: Vec2, v: Vec2, t: float, dt: float, accel: AccelFn2D
) -> Tuple[Vec2, Vec2]:
    """Dispatch helper for selecting an integrator by name."""
    fn = INTEGRATORS.get(method.lower())
    if fn is None:
        raise ValueError(f"Unknown integrator '{method}'. Choose from: {', '.join(INTEGRATORS)}")
    return fn(r, v, t, dt, accel)


# ---------------------------------------------------------------------------
# N-Body gravitational system
# ---------------------------------------------------------------------------


@dataclass
class NBody:
    """A gravitating body in 2D space (SI or scaled units depending on g_const)."""

    name: str
    mass: float
    pos: Vec2
    vel: Vec2
    radius_px: float = 5.0
    color_rgb: Tuple[float, float, float] = (0.55, 0.78, 1.0)
    fixed: bool = False
    trail: List[Vec2] = None  # type: ignore[assignment]

    def __post_init__(self) -> None:
        if self.trail is None:
            self.trail = []


def compute_nbody_accelerations(
    positions: Sequence[Vec2],
    masses: Sequence[float],
    g_const: float = G,
    softening: float = 0.0,
) -> List[Vec2]:
    """Compute pairwise Newtonian gravitational accelerations a_i = sum_{j!=i} G m_j r_ij / |r_ij|^3."""
    n = len(positions)
    ax = [0.0] * n
    ay = [0.0] * n
    soft_sq = softening * softening

    for i in range(n):
        xi, yi = positions[i].x, positions[i].y
        mi = masses[i]
        for j in range(i + 1, n):
            dx = positions[j].x - xi
            dy = positions[j].y - yi
            dist_sq = dx * dx + dy * dy + soft_sq
            if dist_sq == 0.0:
                continue
            inv_dist = 1.0 / math.sqrt(dist_sq)
            inv_dist3 = inv_dist * inv_dist * inv_dist
            f_i = g_const * masses[j] * inv_dist3
            f_j = g_const * mi * inv_dist3
            ax[i] += dx * f_i
            ay[i] += dy * f_i
            ax[j] -= dx * f_j
            ay[j] -= dy * f_j

    return [Vec2(ax[i], ay[i]) for i in range(n)]


def step_nbody_verlet(
    bodies: Sequence[NBody],
    dt: float,
    g_const: float = G,
    softening: float = 0.0,
    max_trail: int = 300,
) -> None:
    """Advance an N-body system in-place using symplectic Velocity Verlet."""
    positions = [b.pos for b in bodies]
    masses = [b.mass for b in bodies]
    acc0 = compute_nbody_accelerations(positions, masses, g_const=g_const, softening=softening)

    next_positions: List[Vec2] = []
    for b, a0 in zip(bodies, acc0):
        if b.fixed:
            next_positions.append(b.pos)
        else:
            next_positions.append(b.pos + b.vel * dt + a0 * (0.5 * dt * dt))

    acc1 = compute_nbody_accelerations(next_positions, masses, g_const=g_const, softening=softening)

    for b, r_next, a0, a1 in zip(bodies, next_positions, acc0, acc1):
        if not b.fixed:
            b.pos = r_next
            b.vel = b.vel + (a0 + a1) * (0.5 * dt)
        if max_trail > 0:
            b.trail.append(b.pos)
            if len(b.trail) > max_trail:
                del b.trail[: len(b.trail) - max_trail]


def nbody_energy(
    bodies: Sequence[NBody], g_const: float = G, softening: float = 0.0
) -> Tuple[float, float, float]:
    """Return (kinetic_energy, potential_energy, total_energy) of an N-body system."""
    ke = 0.0
    pe = 0.0
    soft_sq = softening * softening
    n = len(bodies)
    for i in range(n):
        bi = bodies[i]
        ke += 0.5 * bi.mass * bi.vel.mag_sq()
        for j in range(i + 1, n):
            bj = bodies[j]
            dx = bj.pos.x - bi.pos.x
            dy = bj.pos.y - bi.pos.y
            dist = math.sqrt(dx * dx + dy * dy + soft_sq)
            if dist > 0.0:
                pe -= g_const * bi.mass * bj.mass / dist
    return ke, pe, ke + pe


def nbody_angular_momentum(bodies: Sequence[NBody]) -> float:
    """Return total scalar angular momentum L_z = sum(m_i * (r_i x v_i))."""
    return sum(b.mass * b.pos.cross(b.vel) for b in bodies)
