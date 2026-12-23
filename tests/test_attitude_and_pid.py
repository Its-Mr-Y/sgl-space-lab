"""Tests for PID controller, 1D Kalman filter, and 3-axis Spacecraft ADCS."""
import math
import unittest

from spacelab.core.attitude import KalmanFilter1D, PIDController, SpacecraftADCS
from spacelab.core.vec import Quaternion, Vec3


class TestAttitudeAndControl(unittest.TestCase):
    def test_pid_convergence_and_anti_windup(self) -> None:
        pid = PIDController(kp=2.0, ki=0.2, kd=1.2, out_min=-10.0, out_max=10.0, integral_limit=2.0)
        x, v = 0.0, 0.0
        target = 5.0
        dt = 0.02
        for _ in range(500):
            u = pid.update(target - x, dt)
            self.assertLessEqual(abs(pid.integral), 2.0 + 1e-9)
            v += u * dt
            x += v * dt
        self.assertAlmostEqual(x, target, delta=0.05)

    def test_kalman_filter_tracks_noisy_ramp(self) -> None:
        kf = KalmanFilter1D(x=0.0, v=0.0, r_meas=0.2)
        true_x, true_v, dt = 0.0, 3.0, 0.05
        for i in range(180):
            true_x += true_v * dt
            kf.predict(dt)
            kf.update(true_x + (0.4 if i % 2 == 0 else -0.4))
        self.assertAlmostEqual(kf.x, true_x, delta=0.25)
        self.assertAlmostEqual(kf.v, true_v, delta=0.25)

    def test_adcs_slew_saturation_and_desaturation(self) -> None:
        adcs = SpacecraftADCS()
        adcs.target = Quaternion.from_euler_zyx(math.radians(30), math.radians(-20), math.radians(40))
        adcs.mode = "RW_POINT"
        for _ in range(600):
            adcs.step(0.03)
        self.assertLess(adcs.pointing_error_deg(), 2.0)

        # Saturate X reaction wheel and verify DESATURATE mode dumps momentum via RCS
        adcs.wheel_h = Vec3(adcs.wheel_max_h * 0.95, 0.0, 0.0)
        fuel_before = adcs.rcs_fuel_kg
        adcs.mode = "DESATURATE"
        for _ in range(300):
            adcs.step(0.03)
        self.assertLess(abs(adcs.wheel_h.x), adcs.wheel_max_h * 0.3)
        self.assertLess(adcs.rcs_fuel_kg, fuel_before)


if __name__ == "__main__":
    unittest.main()
