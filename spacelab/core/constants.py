"""SI physical constants and real Solar System celestial body catalog.

All values are strictly in SI base units:
  - Length: meters (m)
  - Mass:   kilograms (kg)
  - Time:   seconds (s)
  - Force:  Newtons (N = kg*m/s^2)
  - Angles: radians (rad)

Using consistent SI units everywhere prevents classic spacecraft disasters
like the 1999 Mars Climate Orbiter pound-force vs. Newton unit mismatch!
"""
from __future__ import annotations

import math
from dataclasses import dataclass
from typing import Dict, Optional, Tuple

# Universal gravitational constant (m^3 kg^-1 s^-2)
G: float = 6.67430e-11

# Standard gravity used by definition in rocket specific impulse (m/s^2)
G0: float = 9.80665

# Astronomical Unit (m)
AU: float = 1.495978707e11

# Speed of light in vacuum (m/s)
C_LIGHT: float = 299_792_458.0


@dataclass(frozen=True)
class CelestialBody:
    """Physical and orbital parameters for a celestial body (SI units)."""

    name: str
    mass: float  # kg
    radius: float  # mean equatorial/volumetric radius (m)
    mu: float  # standard gravitational parameter GM (m^3/s^2)
    color_rgb: Tuple[float, float, float]  # Cosmic-friendly display RGB (0..1)
    has_atmosphere: bool = False
    sea_level_density: float = 0.0  # kg/m^3
    scale_height: float = 1.0  # m (exponential atmosphere scale height)
    atmosphere_top: float = 0.0  # m (effective edge of drag)
    orbital_radius: float = 0.0  # mean semi-major axis around parent (m)
    parent: Optional[str] = None
    rotation_period: float = 0.0  # sidereal rotation period (s)

    @property
    def surface_gravity(self) -> float:
        """Gravitational acceleration at surface: g = GM / R^2 (m/s^2)."""
        return self.mu / (self.radius * self.radius)

    @property
    def escape_velocity(self) -> float:
        """Surface escape velocity: v_esc = sqrt(2*GM / R) (m/s)."""
        return math.sqrt(2.0 * self.mu / self.radius)

    @property
    def low_orbit_velocity(self) -> float:
        """Circular orbital velocity just above the atmosphere (or 5% radius)."""
        alt = max(self.atmosphere_top + 100_000.0, self.radius * 0.03)
        return math.sqrt(self.mu / (self.radius + alt))


BODIES: Dict[str, CelestialBody] = {
    "sun": CelestialBody(
        name="Sun",
        mass=1.98847e30,
        radius=6.9634e8,
        mu=1.32712440018e20,
        color_rgb=(1.00, 0.84, 0.36),
        rotation_period=2_192_832.0,
    ),
    "mercury": CelestialBody(
        name="Mercury",
        mass=3.3011e23,
        radius=2.4397e6,
        mu=2.2032e13,
        color_rgb=(0.68, 0.67, 0.72),
        orbital_radius=5.7909e10,
        parent="sun",
        rotation_period=5_067_014.0,
    ),
    "venus": CelestialBody(
        name="Venus",
        mass=4.8675e24,
        radius=6.0518e6,
        mu=3.24859e14,
        color_rgb=(0.93, 0.78, 0.52),
        has_atmosphere=True,
        sea_level_density=65.0,
        scale_height=15_900.0,
        atmosphere_top=250_000.0,
        orbital_radius=1.08208e11,
        parent="sun",
        rotation_period=-20_997_360.0,
    ),
    "earth": CelestialBody(
        name="Earth",
        mass=5.97219e24,
        radius=6.371e6,
        mu=3.986004418e14,
        color_rgb=(0.31, 0.56, 0.97),
        has_atmosphere=True,
        sea_level_density=1.225,
        scale_height=8_500.0,
        atmosphere_top=140_000.0,
        orbital_radius=1.49598e11,
        parent="sun",
        rotation_period=86_164.0905,
    ),
    "moon": CelestialBody(
        name="Moon",
        mass=7.342e22,
        radius=1.7374e6,
        mu=4.9048695e12,
        color_rgb=(0.76, 0.80, 0.88),
        has_atmosphere=False,
        orbital_radius=3.844e8,
        parent="earth",
        rotation_period=2_360_591.5,
    ),
    "mars": CelestialBody(
        name="Mars",
        mass=6.4171e23,
        radius=3.3895e6,
        mu=4.282837e13,
        color_rgb=(0.88, 0.44, 0.30),
        has_atmosphere=True,
        sea_level_density=0.020,
        scale_height=11_100.0,
        atmosphere_top=125_000.0,
        orbital_radius=2.27939e11,
        parent="sun",
        rotation_period=88_642.68,
    ),
    "jupiter": CelestialBody(
        name="Jupiter",
        mass=1.8982e27,
        radius=6.9911e7,
        mu=1.26686534e17,
        color_rgb=(0.86, 0.72, 0.56),
        has_atmosphere=True,
        sea_level_density=0.16,
        scale_height=27_000.0,
        atmosphere_top=1_000_000.0,
        orbital_radius=7.7857e11,
        parent="sun",
        rotation_period=35_730.0,
    ),
    "saturn": CelestialBody(
        name="Saturn",
        mass=5.6834e26,
        radius=5.8232e7,
        mu=3.7931187e16,
        color_rgb=(0.90, 0.82, 0.62),
        has_atmosphere=True,
        sea_level_density=0.19,
        scale_height=59_500.0,
        atmosphere_top=1_200_000.0,
        orbital_radius=1.4335e12,
        parent="sun",
        rotation_period=38_052.0,
    ),
}
