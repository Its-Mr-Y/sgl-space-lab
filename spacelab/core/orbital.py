"""Keplerian orbital mechanics, transfer maneuvers, and slingshot physics.

Key equations implemented here:
  - Specific orbital energy:   eps = v^2 / 2 - mu / r = -mu / (2a)
  - Vis-viva equation:         v = sqrt(mu * (2/r - 1/a))
  - Specific angular momentum: h = r x v
  - Eccentricity vector:       e_vec = (v x h)/mu - r/|r|
  - Orbital period (Kepler 3): T = 2 * pi * sqrt(a^3 / mu)
  - Hohmann transfer dv:       two tangential impulses connecting r1 and r2
"""
from __future__ import annotations

import math
from dataclasses import dataclass
from typing import List, Optional, Tuple

from spacelab.core.integrators import step_2d
from spacelab.core.vec import Vec2


@dataclass(frozen=True)
class OrbitalElements:
    """2D classical Keplerian orbital elements derived from (r, v)."""

    a: float  # semi-major axis (m); negative for hyperbolic, inf for parabolic
    e: float  # eccentricity (0=circle, 0<e<1=ellipse, 1=parabola, >1=hyperbola)
    omega: float  # argument of periapsis (rad)
    nu: float  # true anomaly (rad)
    h: float  # specific angular momentum r x v (m^2/s)
    energy: float  # specific mechanical energy (J/kg)
    periapsis: float  # closest distance from body center (m)
    apoapsis: Optional[float]  # farthest distance from body center (m), None if unbound
    period: Optional[float]  # orbital period (s), None if unbound
    orbit_type: str  # "circular", "elliptical", "parabolic", "hyperbolic"


def circular_velocity(r: float, mu: float) -> float:
    """Velocity for a circular orbit of radius r: v_c = sqrt(mu / r)."""
    if r <= 0.0:
        raise ValueError("Orbital radius must be positive")
    return math.sqrt(mu / r)


def escape_velocity(r: float, mu: float) -> float:
    """Parabolic escape speed at radius r: v_esc = sqrt(2 * mu / r)."""
    if r <= 0.0:
        raise ValueError("Orbital radius must be positive")
    return math.sqrt(2.0 * mu / r)


def vis_viva_speed(r: float, a: float, mu: float) -> float:
    """Vis-viva equation: speed at radius r on an orbit with semi-major axis a."""
    term = mu * (2.0 / r - (0.0 if math.isinf(a) else 1.0 / a))
    return math.sqrt(max(0.0, term))


def orbital_period(a: float, mu: float) -> float:
    """Kepler's third law: T = 2 * pi * sqrt(a^3 / mu) for bound orbits (a > 0)."""
    if a <= 0.0:
        raise ValueError("Semi-major axis must be positive for a bound orbit")
    return 2.0 * math.pi * math.sqrt((a ** 3) / mu)


def state_to_elements(r: Vec2, v: Vec2, mu: float) -> OrbitalElements:
    """Convert 2D Cartesian state vector (r, v) into Keplerian orbital elements."""
    r_mag = r.mag()
    v_sq = v.mag_sq()
    if r_mag == 0.0:
        raise ValueError("Position vector cannot be zero")

    h = r.cross(v)
    energy = 0.5 * v_sq - mu / r_mag

    # 2D eccentricity vector: e_vec = ((v^2 - mu/r)*r - (r.v)*v) / mu
    rv_dot = r.dot(v)
    e_vec = (r * (v_sq - mu / r_mag) - v * rv_dot) / mu
    e = e_vec.mag()

    if abs(energy) < 1e-12 or abs(e - 1.0) < 1e-7:
        a = math.inf
        orbit_type = "parabolic"
        p = (h * h) / mu
        periapsis = 0.5 * p
        apoapsis: Optional[float] = None
        period: Optional[float] = None
    else:
        a = -mu / (2.0 * energy)
        if e < 1e-4:
            orbit_type = "circular"
        elif e < 1.0:
            orbit_type = "elliptical"
        else:
            orbit_type = "hyperbolic"

        periapsis = a * (1.0 - e) if e < 1.0 else abs(a) * (e - 1.0)
        if e < 1.0 and a > 0.0:
            apoapsis = a * (1.0 + e)
            period = orbital_period(a, mu)
        else:
            apoapsis = None
            period = None

    omega = math.atan2(e_vec.y, e_vec.x) if e > 1e-9 else 0.0

    # True anomaly nu measured from periapsis in direction of motion
    if e > 1e-9:
        cos_nu = max(-1.0, min(1.0, e_vec.dot(r) / (e * r_mag)))
        nu = math.acos(cos_nu)
        if rv_dot < 0.0:
            nu = 2.0 * math.pi - nu
        if h < 0.0:
            nu = (2.0 * math.pi - nu) % (2.0 * math.pi)
    else:
        nu = math.atan2(r.y, r.x) % (2.0 * math.pi)

    return OrbitalElements(
        a=a,
        e=e,
        omega=omega,
        nu=nu,
        h=h,
        energy=energy,
        periapsis=periapsis,
        apoapsis=apoapsis,
        period=period,
        orbit_type=orbit_type,
    )


def elements_to_state(
    a: float,
    e: float,
    nu: float,
    omega: float,
    mu: float,
    prograde_ccw: bool = True,
) -> Tuple[Vec2, Vec2]:
    """Convert 2D Keplerian elements (a, e, nu, omega) back to Cartesian (r, v)."""
    if e < 1.0:
        p = a * (1.0 - e * e)
    else:
        p = abs(a) * (e * e - 1.0)
    r_mag = p / (1.0 + e * math.cos(nu))

    # Position and velocity in perifocal frame (x points to periapsis)
    r_pf = Vec2(r_mag * math.cos(nu), r_mag * math.sin(nu))
    factor = math.sqrt(mu / p)
    sign = 1.0 if prograde_ccw else -1.0
    v_pf = Vec2(-factor * math.sin(nu) * sign, factor * (e + math.cos(nu)) * sign)

    return r_pf.rotate(omega), v_pf.rotate(omega)


def sample_orbit_points(elements: OrbitalElements, num_points: int = 180) -> List[Vec2]:
    """Sample points along the analytical conic section for crisp rendering."""
    pts: List[Vec2] = []
    e = elements.e
    omega = elements.omega

    if e < 0.999 and math.isfinite(elements.a) and elements.a > 0.0:
        p = elements.a * (1.0 - e * e)
        for i in range(num_points + 1):
            nu = (2.0 * math.pi * i) / num_points
            r_mag = p / (1.0 + e * math.cos(nu))
            pts.append(Vec2(r_mag * math.cos(nu), r_mag * math.sin(nu)).rotate(omega))
    else:
        # Hyperbolic or parabolic branch within asymptote bounds
        p = (elements.h * elements.h) / max(1e-30, abs(elements.energy) * 2.0 * abs(elements.a)) if math.isfinite(elements.a) else 2.0 * elements.periapsis
        if e > 1.0:
            nu_max = math.acos(-1.0 / e) * 0.88
        else:
            nu_max = math.pi * 0.80
        for i in range(num_points + 1):
            nu = -nu_max + (2.0 * nu_max * i) / num_points
            denom = 1.0 + e * math.cos(nu)
            if denom <= 1e-4:
                continue
            r_mag = p / denom
            pts.append(Vec2(r_mag * math.cos(nu), r_mag * math.sin(nu)).rotate(omega))
    return pts


@dataclass(frozen=True)
class HohmannPlan:
    """Two-impulse coplanar Hohmann transfer between circular radii r1 and r2."""

    r1: float
    r2: float
    v_circ1: float
    v_circ2: float
    v_trans_peri: float
    v_trans_apo: float
    dv1: float  # signed first burn along prograde (m/s)
    dv2: float  # signed second burn along prograde (m/s)
    total_dv: float  # |dv1| + |dv2| (m/s)
    transfer_a: float  # semi-major axis of transfer ellipse (m)
    transfer_time: float  # half period of transfer ellipse (s)
    required_phase_angle_rad: float  # target angle ahead of chaser at burn 1

    @property
    def required_phase_angle_deg(self) -> float:
        return math.degrees(self.required_phase_angle_rad)


def hohmann_transfer(r1: float, r2: float, mu: float) -> HohmannPlan:
    """Calculate the classic fuel-efficient Hohmann transfer between r1 and r2.

    Works for both raising (r2 > r1) and lowering (r2 < r1) transfers!
    """
    if r1 <= 0.0 or r2 <= 0.0:
        raise ValueError("Orbital radii must be positive")

    v_c1 = circular_velocity(r1, mu)
    v_c2 = circular_velocity(r2, mu)
    a_t = 0.5 * (r1 + r2)
    v_t1 = vis_viva_speed(r1, a_t, mu)
    v_t2 = vis_viva_speed(r2, a_t, mu)

    dv1 = v_t1 - v_c1
    dv2 = v_c2 - v_t2
    t_trans = math.pi * math.sqrt((a_t ** 3) / mu)

    # Angular speed of target in orbit r2: omega2 = sqrt(mu / r2^3)
    omega2 = math.sqrt(mu / (r2 ** 3))
    phase = math.pi - omega2 * t_trans
    # Wrap to (-pi, pi]
    phase = (phase + math.pi) % (2.0 * math.pi) - math.pi

    return HohmannPlan(
        r1=r1,
        r2=r2,
        v_circ1=v_c1,
        v_circ2=v_c2,
        v_trans_peri=max(v_t1, v_t2),
        v_trans_apo=min(v_t1, v_t2),
        dv1=dv1,
        dv2=dv2,
        total_dv=abs(dv1) + abs(dv2),
        transfer_a=a_t,
        transfer_time=t_trans,
        required_phase_angle_rad=phase,
    )


def bi_elliptic_transfer(
    r1: float, r2: float, r_intermediate: float, mu: float
) -> Tuple[float, float, float, float, float]:
    """Three-impulse bi-elliptic transfer: returns (dv1, dv2, dv3, total_dv, total_time).

    Fun astrodynamics fact: when r2 / r1 > 11.94, going OUT farther to
    r_intermediate before dropping to r2 actually uses LESS delta-v than a
    direct Hohmann transfer (at the cost of much longer flight time).
    """
    v_c1 = circular_velocity(r1, mu)
    v_c2 = circular_velocity(r2, mu)

    a1 = 0.5 * (r1 + r_intermediate)
    a2 = 0.5 * (r_intermediate + r2)

    dv1 = vis_viva_speed(r1, a1, mu) - v_c1
    dv2 = vis_viva_speed(r_intermediate, a2, mu) - vis_viva_speed(r_intermediate, a1, mu)
    dv3 = v_c2 - vis_viva_speed(r2, a2, mu)

    t1 = math.pi * math.sqrt((a1 ** 3) / mu)
    t2 = math.pi * math.sqrt((a2 ** 3) / mu)
    return dv1, dv2, dv3, abs(dv1) + abs(dv2) + abs(dv3), t1 + t2


def gravity_assist_exit_velocity(
    v_spacecraft_in: Vec2, v_planet: Vec2, turn_angle_rad: float
) -> Vec2:
    """Patched-conics gravity assist (slingshot) exit velocity in heliocentric frame.

    In the planet's frame, the spacecraft enters with v_inf_in = v_sc - v_planet.
    Gravity bends v_inf by `turn_angle_rad` without changing |v_inf| in the planet's
    frame — yet when we add v_planet back, the spacecraft gains (or loses!)
    heliocentric speed by stealing an imperceptible fraction of the planet's momentum.
    """
    v_inf_in = v_spacecraft_in - v_planet
    v_inf_out = v_inf_in.rotate(turn_angle_rad)
    return v_planet + v_inf_out


def predict_trajectory(
    r0: Vec2,
    v0: Vec2,
    mu: float,
    dt: float,
    steps: int,
    method: str = "verlet",
    stop_radius: float = 0.0,
) -> List[Vec2]:
    """Propagate a two-body trajectory forward for previewing burns."""
    def grav(r: Vec2, _v: Vec2, _t: float) -> Vec2:
        d = r.mag()
        if d <= 1e-6:
            return Vec2(0.0, 0.0)
        return r * (-mu / (d * d * d))

    pts = [r0]
    r, v = r0, v0
    t = 0.0
    for _ in range(steps):
        r, v = step_2d(method, r, v, t, dt, grav)
        t += dt
        pts.append(r)
        if stop_radius > 0.0 and r.mag() <= stop_radius:
            break
    return pts
