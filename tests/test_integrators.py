"""Tests for numerical integrators (Euler, Semi-Implicit, Verlet, RK4, RK45) and N-Body."""
import math
import unittest

from spacelab.core.constants import BODIES
from spacelab.core.integrators import (
    NBody,
    nbody_angular_momentum,
    nbody_energy,
    step_euler,
    step_nbody_verlet,
    step_rk4,
    step_rk45_adaptive,
    step_semi_implicit_euler,
    step_velocity_verlet,
)
from spacelab.core.orbital import circular_velocity
from spacelab.core.vec import Vec2


class TestIntegrators(unittest.TestCase):
    def setUp(self) -> None:
        self.earth = BODIES["earth"]
        self.r0_mag = self.earth.radius + 500_000.0
        self.v0_mag = circular_velocity(self.r0_mag, self.earth.mu)
        self.period = 2.0 * math.pi * math.sqrt((self.r0_mag ** 3) / self.earth.mu)
        self.e0 = 0.5 * self.v0_mag ** 2 - self.earth.mu / self.r0_mag

    def _grav(self, r: Vec2, _v: Vec2, _t: float) -> Vec2:
        d = r.mag()
        return r * (-self.earth.mu / (d * d * d))

    def test_euler_gains_energy_while_verlet_and_rk4_conserve(self) -> None:
        dt = 25.0
        steps = int((2.0 * self.period) / dt)

        def run(fn):
            r, v, t = Vec2(self.r0_mag, 0.0), Vec2(0.0, self.v0_mag), 0.0
            for _ in range(steps):
                r, v = fn(r, v, t, dt, self._grav)
                t += dt
            e = 0.5 * v.mag_sq() - self.earth.mu / r.mag()
            return abs((e - self.e0) / abs(self.e0)), e - self.e0

        euler_rel, euler_signed = run(step_euler)
        symp_rel, _ = run(step_semi_implicit_euler)
        verlet_rel, _ = run(step_velocity_verlet)
        rk4_rel, _ = run(step_rk4)

        self.assertGreater(euler_signed, 0.0, "Explicit Euler must artificially gain orbital energy")
        self.assertGreater(euler_rel, 0.02)
        self.assertLess(symp_rel, 0.01)
        self.assertLess(verlet_rel, 1e-4)
        self.assertLess(rk4_rel, 1e-6)

    def test_adaptive_rk45_accuracy(self) -> None:
        r, v = Vec2(self.r0_mag, 0.0), Vec2(0.0, self.v0_mag)
        t = 0.0
        dt = 40.0
        while t < self.period:
            step_dt = min(dt, self.period - t)
            r, v, used, next_dt = step_rk45_adaptive(r, v, t, step_dt, self._grav, tol=1e-7)
            t += used
            dt = next_dt
        e1 = 0.5 * v.mag_sq() - self.earth.mu / r.mag()
        self.assertLess(abs((e1 - self.e0) / abs(self.e0)), 1e-5)

    def test_nbody_figure8_conserves_energy_and_angular_momentum(self) -> None:
        x0, y0 = 0.97000436, -0.24308753
        vx3, vy3 = -0.93240737, -0.86473146
        bodies = [
            NBody("A", 1.0, Vec2(x0, y0), Vec2(-0.5 * vx3, -0.5 * vy3)),
            NBody("B", 1.0, Vec2(-x0, -y0), Vec2(-0.5 * vx3, -0.5 * vy3)),
            NBody("C", 1.0, Vec2(0.0, 0.0), Vec2(vx3, vy3)),
        ]
        _, _, e0 = nbody_energy(bodies, g_const=1.0)
        l0 = nbody_angular_momentum(bodies)
        for _ in range(400):
            step_nbody_verlet(bodies, 0.005, g_const=1.0, max_trail=0)
        _, _, e1 = nbody_energy(bodies, g_const=1.0)
        l1 = nbody_angular_momentum(bodies)
        self.assertLess(abs((e1 - e0) / abs(e0)), 1e-4)
        self.assertLess(abs(l1 - l0), 1e-6)


if __name__ == "__main__":
    unittest.main()
