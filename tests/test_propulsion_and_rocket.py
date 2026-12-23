"""Tests for Tsiolkovsky rocket equation, multi-stage optimization, drag, and LEO ascent."""
import math
import unittest

from spacelab.core.constants import BODIES, G0
from spacelab.core.propulsion import (
    AscentSimulator,
    atmosphere_density,
    default_two_stage_leo_rocket,
    drag_force,
    mass_ratio_for_delta_v,
    propellant_mass_needed,
    tsiolkovsky_delta_v,
)
from spacelab.core.vec import Vec2


class TestPropulsionAndAscent(unittest.TestCase):
    def test_tsiolkovsky_identities(self) -> None:
        dv = tsiolkovsky_delta_v(isp_s=350.0, m_initial=10_000.0, m_final=2_000.0)
        expected = 350.0 * G0 * math.log(5.0)
        self.assertAlmostEqual(dv, expected, places=6)
        self.assertAlmostEqual(mass_ratio_for_delta_v(dv, 350.0), 5.0, places=6)
        self.assertAlmostEqual(propellant_mass_needed(2_000.0, dv, 350.0), 8_000.0, places=4)

    def test_atmosphere_and_drag(self) -> None:
        earth = BODIES["earth"]
        rho0 = atmosphere_density(0.0, earth)
        rho20 = atmosphere_density(20_000.0, earth)
        rho_vac = atmosphere_density(200_000.0, earth)
        self.assertAlmostEqual(rho0, 1.225, places=3)
        self.assertLess(rho20, rho0)
        self.assertEqual(rho_vac, 0.0)

        v = Vec2(100.0, 50.0)
        fd = drag_force(v, 5_000.0, cd=0.3, area_m2=10.0, body=earth)
        self.assertLess(fd.dot(v), 0.0, "Drag must oppose velocity")

    def test_default_two_stage_rocket_reaches_leo(self) -> None:
        rocket = default_two_stage_leo_rocket()
        self.assertGreater(rocket.total_delta_v(), 9_500.0)
        sim = AscentSimulator(rocket, BODIES["earth"], target_orbit_alt=220_000.0)
        for _ in range(3600):
            t = sim.step(dt=0.25)
            if t.status in ("SECO_ORBIT", "CRASHED", "SUBORBITAL"):
                break
        self.assertEqual(sim.status, "SECO_ORBIT", f"Expected LEO orbit, ended in {sim.status}: {sim.last_telemetry}")
        self.assertGreater(sim.last_telemetry.periapsis_alt, 140_000.0)
        self.assertGreater(sim.max_q_pa, 5_000.0)


if __name__ == "__main__":
    unittest.main()
