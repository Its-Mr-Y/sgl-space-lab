"""Rocket propulsion, Tsiolkovsky staging, atmospheric drag, and 2D ascent simulation.

Key physics:
  - Tsiolkovsky Rocket Equation:
        delta_v = Isp * g0 * ln(m_initial / m_final)
  - Exhaust velocity:
        v_e = Isp * g0
  - Thrust-to-Weight Ratio (TWR):
        TWR = Thrust / (m * g_local)
  - Aerodynamic drag:
        F_drag = -0.5 * rho(h) * |v|^2 * Cd * A * v_hat
  - Dynamic pressure (Max-Q):
        q = 0.5 * rho(h) * |v|^2
"""
from __future__ import annotations

import math
from dataclasses import dataclass, field
from typing import List, Optional, Tuple

from spacelab.core.constants import BODIES, G0, CelestialBody
from spacelab.core.orbital import OrbitalElements, state_to_elements
from spacelab.core.vec import Vec2


def tsiolkovsky_delta_v(isp_s: float, m_initial: float, m_final: float, g0: float = G0) -> float:
    """Ideal vacuum delta-v (m/s) from the Tsiolkovsky rocket equation."""
    if isp_s <= 0.0:
        raise ValueError("Specific impulse Isp must be positive")
    if m_final <= 0.0 or m_initial < m_final:
        raise ValueError("Require m_initial >= m_final > 0")
    if m_initial == m_final:
        return 0.0
    return isp_s * g0 * math.log(m_initial / m_final)


def mass_ratio_for_delta_v(delta_v: float, isp_s: float, g0: float = G0) -> float:
    """Required initial-to-final mass ratio m0/mf to achieve delta_v."""
    if isp_s <= 0.0:
        raise ValueError("Specific impulse Isp must be positive")
    return math.exp(delta_v / (isp_s * g0))


def propellant_mass_needed(
    final_mass: float, delta_v: float, isp_s: float, g0: float = G0
) -> float:
    """Propellant mass required to push `final_mass` (dry + payload) by `delta_v`."""
    ratio = mass_ratio_for_delta_v(delta_v, isp_s, g0=g0)
    return final_mass * (ratio - 1.0)


def atmosphere_density(altitude_m: float, body: CelestialBody) -> float:
    """Atmospheric density rho (kg/m^3) at altitude_m above body's surface.

    Uses a multi-layer US Standard Atmosphere 1976 approximation for Earth,
    and an exponential scale-height model for other atmospheric worlds.
    """
    if not body.has_atmosphere or altitude_m >= body.atmosphere_top:
        return 0.0
    h = max(0.0, altitude_m)
    if body.name == "Earth":
        # Piecewise exponential layers calibrated to US Standard Atmosphere 1976
        layers = (
            (0.0, 1.2250, 8500.0),
            (11_000.0, 0.3639, 6340.0),
            (25_000.0, 0.04008, 6680.0),
            (47_000.0, 0.001427, 7970.0),
            (71_000.0, 0.0000742, 6000.0),
            (95_000.0, 1.39e-6, 5400.0),
        )
        base_h, base_rho, scale_h = layers[0]
        for lh, lrho, lscale in layers:
            if h >= lh:
                base_h, base_rho, scale_h = lh, lrho, lscale
            else:
                break
        return base_rho * math.exp(-(h - base_h) / scale_h)
    return body.sea_level_density * math.exp(-h / max(1.0, body.scale_height))


def dynamic_pressure(speed_mps: float, altitude_m: float, body: CelestialBody) -> float:
    """Dynamic pressure q = 0.5 * rho * v^2 in Pascals (Pa)."""
    rho = atmosphere_density(altitude_m, body)
    return 0.5 * rho * speed_mps * speed_mps


def drag_force(
    velocity: Vec2, altitude_m: float, cd: float, area_m2: float, body: CelestialBody
) -> Vec2:
    """Aerodynamic drag vector opposing velocity (Newtons)."""
    speed = velocity.mag()
    if speed == 0.0:
        return Vec2(0.0, 0.0)
    q = dynamic_pressure(speed, altitude_m, body)
    return velocity * (-q * cd * area_m2 / speed)


@dataclass
class StageSpec:
    """Single rocket stage definition (SI units)."""

    name: str
    dry_mass: float  # structural + engine mass (kg)
    propellant_mass: float  # usable fuel + oxidizer (kg)
    thrust_n: float  # engine thrust (N)
    isp_vac: float  # vacuum specific impulse (s)
    isp_sl: Optional[float] = None  # sea-level Isp (s); defaults to 0.88 * isp_vac
    cd: float = 0.32  # drag coefficient
    area_m2: float = 10.5  # cross-sectional area (m^2)

    @property
    def effective_isp_sl(self) -> float:
        return self.isp_sl if self.isp_sl is not None else self.isp_vac * 0.88

    @property
    def mass_flow_rate(self) -> float:
        """Propellant mass burned per second: m_dot = Thrust / (Isp_vac * g0) (kg/s)."""
        return self.thrust_n / (self.isp_vac * G0)

    @property
    def burn_time(self) -> float:
        """Full-throttle burn duration (s)."""
        mdot = self.mass_flow_rate
        return self.propellant_mass / mdot if mdot > 0.0 else 0.0

    def isp_at_altitude(self, altitude_m: float, body: CelestialBody) -> float:
        """Interpolate Isp between sea level and vacuum using local air density."""
        if not body.has_atmosphere or body.sea_level_density <= 0.0:
            return self.isp_vac
        atm_frac = min(1.0, atmosphere_density(altitude_m, body) / body.sea_level_density)
        return self.isp_vac - atm_frac * (self.isp_vac - self.effective_isp_sl)


@dataclass
class MultiStageRocket:
    """Stack of stages from bottom (index 0 = first stage) to top, plus payload."""

    name: str
    payload_mass: float
    stages: List[StageSpec]

    def total_mass(self) -> float:
        return self.payload_mass + sum(s.dry_mass + s.propellant_mass for s in self.stages)

    def stage_breakdown(self) -> List[dict]:
        """Compute per-stage initial mass, final mass, delta-v, burn time, and liftoff TWR."""
        results = []
        upper_mass = self.payload_mass
        # Iterate from top stage down to first stage to accumulate upper mass cleanly
        reversed_rows = []
        for idx in range(len(self.stages) - 1, -1, -1):
            st = self.stages[idx]
            m_final = upper_mass + st.dry_mass
            m_init = m_final + st.propellant_mass
            dv = tsiolkovsky_delta_v(st.isp_vac, m_init, m_final)
            twr = st.thrust_n / (m_init * G0)
            reversed_rows.append(
                {
                    "stage_index": idx + 1,
                    "name": st.name,
                    "m_initial": m_init,
                    "m_final": m_final,
                    "delta_v": dv,
                    "burn_time": st.burn_time,
                    "twr_initial": twr,
                    "twr_burnout": st.thrust_n / (m_final * G0),
                    "isp_vac": st.isp_vac,
                }
            )
            upper_mass = m_init
        results = list(reversed(reversed_rows))
        return results

    def total_delta_v(self) -> float:
        return sum(row["delta_v"] for row in self.stage_breakdown())


def default_two_stage_leo_rocket() -> MultiStageRocket:
    """Educational two-stage orbital launch vehicle (Falcon-9-inspired proportions, ~10.3 km/s vac dv)."""
    return MultiStageRocket(
        name="SGL-Orbital-II",
        payload_mass=4_500.0,
        stages=[
            StageSpec(
                name="Stage 1 Booster",
                dry_mass=24_000.0,
                propellant_mass=380_000.0,
                thrust_n=6_800_000.0,
                isp_vac=312.0,
                isp_sl=282.0,
                cd=0.30,
                area_m2=10.8,
            ),
            StageSpec(
                name="Stage 2 Upper",
                dry_mass=4_000.0,
                propellant_mass=96_000.0,
                thrust_n=934_000.0,
                isp_vac=348.0,
                isp_sl=260.0,
                cd=0.25,
                area_m2=10.8,
            ),
        ],
    )


@dataclass
class AscentTelemetry:
    """Snapshot of a 2D curved-planet orbital ascent simulation."""

    time: float
    altitude: float
    speed: float
    downrange: float
    pitch_deg: float  # angle from local horizontal (90 = straight up, 0 = horizon)
    stage_index: int  # 0-based active stage (-1 if all burned out)
    stage_fuel_frac: float
    total_mass: float
    throttle: float
    dynamic_pressure_pa: float
    max_q_pa: float
    gravity_loss: float
    drag_loss: float
    delta_v_used: float
    apoapsis_alt: float
    periapsis_alt: float
    status: str  # "ASCENT", "MECO", "COAST", "SECO_ORBIT", "CRASHED", "SUBORBITAL"
    pos: Vec2
    vel: Vec2


class AscentSimulator:
    """2D curved-Earth gravity-turn rocket launch simulator.

    Simulates liftoff from the north pole (0, R_earth) with Earth's rotational
    boost optional, aerodynamic drag, altitude-dependent Isp, automatic stage
    separation, pitch-over gravity turn, and orbital circularization cut-off.
    """

    def __init__(
        self,
        rocket: Optional[MultiStageRocket] = None,
        body: Optional[CelestialBody] = None,
        target_orbit_alt: float = 220_000.0,
        turn_start_alt: float = 1_200.0,
        turn_end_alt: float = 75_000.0,
        turn_exponent: float = 0.62,
        earth_rotation_boost: float = 400.0,
    ) -> None:
        self.rocket = rocket or default_two_stage_leo_rocket()
        self.body = body or BODIES["earth"]
        self.target_orbit_alt = target_orbit_alt
        self.turn_start_alt = turn_start_alt
        self.turn_end_alt = turn_end_alt
        self.turn_exponent = turn_exponent
        self.earth_rotation_boost = earth_rotation_boost
        self.reset()

    def reset(self) -> None:
        self.time = 0.0
        self.pos = Vec2(0.0, self.body.radius + 1.0)
        self.vel = Vec2(self.earth_rotation_boost, 0.0)
        self.stage_idx = 0
        self.stage_fuels = [s.propellant_mass for s in self.rocket.stages]
        self.throttle = 1.0
        self.max_q_pa = 0.0
        self.gravity_loss = 0.0
        self.drag_loss = 0.0
        self.delta_v_used = 0.0
        self.status = "ASCENT"
        self.events: List[Tuple[float, str]] = [(0.0, "LIFTOFF")]
        self.trail: List[Vec2] = [self.pos]
        self.last_telemetry = self.snapshot()

    def current_mass(self) -> float:
        m = self.rocket.payload_mass
        for i in range(self.stage_idx, len(self.rocket.stages)):
            m += self.rocket.stages[i].dry_mass + self.stage_fuels[i]
        return m

    def altitude(self) -> float:
        return self.pos.mag() - self.body.radius

    def _pitch_from_horizontal_rad(self, alt: float) -> float:
        """Smooth pitch program from 90 deg (vertical) to 0 deg (horizontal)."""
        if alt <= self.turn_start_alt:
            return math.pi * 0.5
        if alt >= self.turn_end_alt:
            return 0.0
        frac = (alt - self.turn_start_alt) / max(1.0, self.turn_end_alt - self.turn_start_alt)
        return math.pi * 0.5 * (1.0 - frac ** self.turn_exponent)

    def _orbital_apsides(self) -> Tuple[float, float]:
        if self.vel.mag_sq() < 1.0:
            alt = self.altitude()
            return alt, -self.body.radius
        elems: OrbitalElements = state_to_elements(self.pos, self.vel, self.body.mu)
        apo = (elems.apoapsis - self.body.radius) if elems.apoapsis is not None else float("inf")
        peri = elems.periapsis - self.body.radius
        return apo, peri

    def step(self, dt: float = 0.2) -> AscentTelemetry:
        if self.status in ("CRASHED", "SECO_ORBIT"):
            self.last_telemetry = self.snapshot()
            return self.last_telemetry

        alt = self.altitude()
        if alt < 0.0 and self.time > 2.0:
            self.status = "CRASHED"
            self.events.append((self.time, "IMPACT"))
            self.last_telemetry = self.snapshot()
            return self.last_telemetry

        r_mag = self.pos.mag()
        local_up = self.pos.normalized()
        local_east = Vec2(local_up.y, -local_up.x)  # clockwise tangential around (0, 0)

        # Gravity acceleration toward planet center
        a_grav = local_up * (-self.body.mu / (r_mag * r_mag))

        # Check apoapsis & periapsis for smart upper-stage cutoff / coast / circularization
        apo_alt, peri_alt = self._orbital_apsides()
        has_fuel = self.stage_idx < len(self.rocket.stages) and self.stage_fuels[self.stage_idx] > 0.0

        # Guidance: throttle down if target apoapsis reached while still climbing to circularize near apoapsis
        if peri_alt >= self.target_orbit_alt * 0.85 and apo_alt >= self.target_orbit_alt * 0.90:
            self.throttle = 0.0
            self.status = "SECO_ORBIT"
            self.events.append((self.time, f"SECO ORBIT ({peri_alt/1000:.0f}x{apo_alt/1000:.0f} km)"))
        elif has_fuel:
            if apo_alt >= self.target_orbit_alt and alt < self.target_orbit_alt * 0.92 and self.stage_idx > 0:
                self.throttle = 0.0
                if self.status != "COAST":
                    self.status = "COAST"
                    self.events.append((self.time, f"COAST TO APOAPSIS ({apo_alt/1000:.0f} km)"))
            else:
                self.throttle = 1.0
                if self.status == "COAST":
                    self.status = "ASCENT"
                    self.events.append((self.time, "CIRCULARIZATION BURN"))
        else:
            self.throttle = 0.0

        pitch = self._pitch_from_horizontal_rad(alt)
        if self.status == "ASCENT" and alt > self.turn_end_alt and peri_alt < self.target_orbit_alt:
            # Fine horizontal alignment near orbital insertion
            radial_v = self.vel.dot(local_up)
            pitch = max(-0.18, min(0.35, -radial_v / 2500.0))

        thrust_dir = (local_east * math.cos(pitch) + local_up * math.sin(pitch)).normalized()
        mass = self.current_mass()

        # Thrust & propellant consumption
        a_thrust = Vec2(0.0, 0.0)
        if has_fuel and self.throttle > 0.0:
            st = self.rocket.stages[self.stage_idx]
            isp_now = st.isp_at_altitude(alt, self.body)
            thrust_mag = st.thrust_n * self.throttle * (isp_now / st.isp_vac)
            mdot = st.mass_flow_rate * self.throttle
            burned = min(self.stage_fuels[self.stage_idx], mdot * dt)
            eff_dt = burned / mdot if mdot > 0.0 else dt
            self.stage_fuels[self.stage_idx] -= burned
            a_thrust = thrust_dir * (thrust_mag / max(1.0, mass)) * (eff_dt / dt)
            self.delta_v_used += a_thrust.mag() * dt

            # Auto-stage when current stage empties
            if self.stage_fuels[self.stage_idx] <= 1e-6:
                self.events.append((self.time, f"STAGE {self.stage_idx + 1} SEPARATION"))
                self.stage_idx += 1
                if self.stage_idx >= len(self.rocket.stages):
                    self.throttle = 0.0
                    self.status = "SUBORBITAL" if peri_alt < self.body.atmosphere_top else "SECO_ORBIT"

        # Aerodynamic drag (relative to surface velocity)
        v_air = self.vel - local_east * self.earth_rotation_boost
        active_stage = self.rocket.stages[min(self.stage_idx, len(self.rocket.stages) - 1)]
        q_pa = dynamic_pressure(v_air.mag(), alt, self.body)
        if q_pa > self.max_q_pa:
            self.max_q_pa = q_pa
        f_drag = drag_force(v_air, alt, active_stage.cd, active_stage.area_m2, self.body)
        a_drag = f_drag / max(1.0, mass)

        # Track gravity & drag delta-v losses while thrusting
        if a_thrust.mag_sq() > 0.0:
            self.gravity_loss += abs(a_grav.dot(thrust_dir)) * dt
            self.drag_loss += a_drag.mag() * dt

        # Semi-implicit Euler step (short dt=0.2s gives smooth, responsive real-time ascent)
        a_total = a_grav + a_thrust + a_drag
        self.vel = self.vel + a_total * dt
        self.pos = self.pos + self.vel * dt
        self.time += dt

        if len(self.trail) == 0 or self.pos.distance_to(self.trail[-1]) > 4_000.0:
            self.trail.append(self.pos)
            if len(self.trail) > 600:
                del self.trail[: len(self.trail) - 600]

        self.last_telemetry = self.snapshot(pitch_deg=math.degrees(pitch), q_pa=q_pa)
        return self.last_telemetry

    def snapshot(self, pitch_deg: Optional[float] = None, q_pa: Optional[float] = None) -> AscentTelemetry:
        alt = self.altitude()
        if pitch_deg is None:
            pitch_deg = math.degrees(self._pitch_from_horizontal_rad(alt))
        if q_pa is None:
            q_pa = dynamic_pressure(self.vel.mag(), alt, self.body)
        apo_alt, peri_alt = self._orbital_apsides()
        # Downrange arc distance along planet surface from north pole
        angle = math.atan2(self.pos.x, self.pos.y)
        downrange = abs(angle) * self.body.radius
        fuel_frac = 0.0
        if self.stage_idx < len(self.rocket.stages):
            cap = self.rocket.stages[self.stage_idx].propellant_mass
            fuel_frac = self.stage_fuels[self.stage_idx] / cap if cap > 0.0 else 0.0
        return AscentTelemetry(
            time=self.time,
            altitude=alt,
            speed=self.vel.mag(),
            downrange=downrange,
            pitch_deg=pitch_deg,
            stage_index=self.stage_idx if self.stage_idx < len(self.rocket.stages) else -1,
            stage_fuel_frac=fuel_frac,
            total_mass=self.current_mass(),
            throttle=self.throttle,
            dynamic_pressure_pa=q_pa,
            max_q_pa=self.max_q_pa,
            gravity_loss=self.gravity_loss,
            drag_loss=self.drag_loss,
            delta_v_used=self.delta_v_used,
            apoapsis_alt=apo_alt,
            periapsis_alt=peri_alt,
            status=self.status,
            pos=self.pos,
            vel=self.vel,
        )
