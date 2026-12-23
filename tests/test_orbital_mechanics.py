"""Tests for Keplerian orbital elements, Hohmann/bi-elliptic transfers, and slingshots."""
import math
import unittest

from spacelab.core.constants import BODIES
from spacelab.core.orbital import (
    bi_elliptic_transfer,
    circular_velocity,
    elements_to_state,
    escape_velocity,
    gravity_assist_exit_velocity,
    hohmann_transfer,
    sample_orbit_points,
    state_to_elements,
)
from spacelab.core.vec import Vec2


class TestOrbitalMechanics(unittest.TestCase):
    def test_elements_state_roundtrip(self) -> None:
        mu = BODIES["earth"].mu
        r, v = elements_to_state(a=10_000_000.0, e=0.25, nu=0.9, omega=0.4, mu=mu)
        el = state_to_elements(r, v, mu)
        self.assertAlmostEqual(el.a, 10_000_000.0, delta=1.0)
        self.assertAlmostEqual(el.e, 0.25, places=6)
        self.assertAlmostEqual(el.omega, 0.4, places=5)
        self.assertEqual(el.orbit_type, "elliptical")
        self.assertGreater(len(sample_orbit_points(el, 60)), 50)

    def test_escape_velocity_is_sqrt2_circular(self) -> None:
        mu = BODIES["earth"].mu
        r = BODIES["earth"].radius + 400_000.0
        self.assertAlmostEqual(escape_velocity(r, mu) / circular_velocity(r, mu), math.sqrt(2.0), places=9)

    def test_hohmann_leo_to_geo_reference(self) -> None:
        earth = BODIES["earth"]
        r_leo = earth.radius + 200_000.0
        r_geo = 42_164_000.0
        plan = hohmann_transfer(r_leo, r_geo, earth.mu)
        # Classic aerospace benchmark: LEO (200 km) -> GEO takes ~3.93 km/s total delta-v
        self.assertAlmostEqual(plan.total_dv, 3935.0, delta=35.0)
        self.assertAlmostEqual(plan.transfer_time / 3600.0, 5.26, delta=0.05)

    def test_bi_elliptic_beats_hohmann_for_large_ratio(self) -> None:
        mu = BODIES["earth"].mu
        r1 = 7_000_000.0
        r2 = r1 * 20.0  # ratio 20 > 11.94
        hoh = hohmann_transfer(r1, r2, mu)
        _, _, _, bi_dv, _ = bi_elliptic_transfer(r1, r2, r1 * 60.0, mu)
        self.assertLess(bi_dv, hoh.total_dv)

    def test_gravity_assist_gains_heliocentric_speed(self) -> None:
        v_planet = Vec2(0.0, 13_000.0)
        v_in = Vec2(10_000.0, 5_000.0)
        v_out = gravity_assist_exit_velocity(v_in, v_planet, turn_angle_rad=math.radians(65.0))
        # |v_inf| must be strictly conserved in planet rest frame
        self.assertAlmostEqual((v_in - v_planet).mag(), (v_out - v_planet).mag(), places=6)
        # Heliocentric speed should increase for trailing-side turn
        self.assertGreater(v_out.mag(), v_in.mag())


if __name__ == "__main__":
    unittest.main()
