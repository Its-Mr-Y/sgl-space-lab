"""End-to-end tests for all 6 simulator states, Cairo rendering, Mission Anomalies, C bridge & CLI."""
import math
import subprocess
import sys
import types
import unittest
from pathlib import Path

from anomalies import verifier
from spacelab.core.c_bridge import has_c_kernels, nbody_verlet_steps_fast, run_benchmark
from spacelab.core.constants import G0
from spacelab.core.integrators import NBody, step_nbody_verlet, step_velocity_verlet
from spacelab.core.propulsion import tsiolkovsky_delta_v
from spacelab.core.vec import Vec2
from spacelab.sims.attitude_lab import AttitudeLabState
from spacelab.sims.lander_sim import LanderSimState
from spacelab.sims.nbody_sandbox import NBodySandboxState
from spacelab.sims.orbital_lab import OrbitalLabState
from spacelab.sims.rocket_designer import RocketDesignerState
from spacelab.sims.vector_sandbox import VectorSandboxState

REPO_ROOT = Path(__file__).resolve().parent.parent


class TestSimulatorsAnomaliesAndCLI(unittest.TestCase):
    def test_all_six_sim_states_and_commands(self) -> None:
        # 1. Vector Sandbox
        vs = VectorSandboxState()
        vs.handle_command("thrust", ["200", "100"])
        for _ in range(20):
            vs.step(0.033)
        self.assertGreater(vs.telemetry()["thrust_n"], 200.0)

        # 2. Orbital Lab
        osim = OrbitalLabState("earth")
        osim.handle_command("burn", ["prograde", "400"])
        for _ in range(15):
            osim.step_frame()
        self.assertGreater(osim.telemetry()["eccentricity"], 0.05)

        # 3. N-Body Sandbox
        nb = NBodySandboxState("slingshot")
        for _ in range(20):
            nb.step_frame()
        self.assertEqual(nb.telemetry()["bodies"], 3)

        # 4. Lander Sim: BOTH PID_AUTO and SUICIDE_BURN must safely land on Moon & Mars!
        for world in ("moon", "mars"):
            for mode in ("PID_AUTO", "SUICIDE_BURN"):
                ls = LanderSimState(world)
                ls.mode = mode
                for _ in range(4000):
                    ls.step(0.033)
                    if ls.status != "FLYING":
                        break
                self.assertEqual(
                    ls.status,
                    "LANDED",
                    f"Lander failed {mode} on {world}: {ls.status_detail}",
                )

        # 5. Attitude Lab
        att = AttitudeLabState()
        att.handle_command("target", ["15", "-10", "20"])
        for _ in range(200):
            att.step(0.033)
        self.assertLess(att.telemetry()["pointing_error_deg"], 10.0)

        # 6. Rocket Designer
        rd = RocketDesignerState()
        rd.handle_command("launch", [])
        for _ in range(25):
            rd.step_frame()
        self.assertGreater(rd.telemetry()["altitude_km"], 0.5)

    def test_headless_cairo_rendering_when_available(self) -> None:
        """Render all 6 simulators to offscreen Cairo surfaces (runs in Alpine CI & Yoga!)."""
        try:
            import cairo  # type: ignore
        except ImportError:
            self.skipTest("pycairo not installed in this environment")

        sims = [
            VectorSandboxState(),
            OrbitalLabState("earth"),
            NBodySandboxState("lagrange"),
            LanderSimState("moon"),
            AttitudeLabState(),
            RocketDesignerState(),
        ]
        for sim in sims:
            surf = cairo.ImageSurface(cairo.FORMAT_ARGB32, 800, 560)
            ctx = cairo.Context(surf)
            sim.render(ctx, 800.0, 560.0)
            # Confirm image buffer is non-empty (rendered pixels!)
            data = bytes(surf.get_data())
            self.assertGreater(sum(data[:2000]), 0, f"{sim.__class__.__name__} rendered blank frame")

    def test_all_six_starter_anomalies_fail_and_fixes_pass(self) -> None:
        # Every shipped starter anomaly must FAIL until the learner fixes it
        for aid, slug, _title, _fn in verifier.REGISTRY:
            ok, label, _msg = verifier.verify_single(aid)
            self.assertFalse(ok, f"Starter anomaly {label} ({slug}) should fail before user fixes it")

        # Verify reference solutions pass every verifier cleanly!
        # Fix 01
        m1 = types.ModuleType("fix01")
        m1.thruster_impulse_newton_seconds = lambda x: x * 4.4482216152605
        m1.apply_trajectory_correction = lambda x, m: (x * 4.4482216152605) / m
        self.assertTrue(verifier.verify_01(m1)[0])

        # Fix 02
        m2 = types.ModuleType("fix02")

        def prop_fix(r0, v0, mu, duration_s):
            def g(r, _v, _t):
                d = r.mag()
                return r * (-mu / (d * d * d))
            dt = 5.0
            r, v, t = r0, v0, 0.0
            for _ in range(int(duration_s / dt)):
                r, v = step_velocity_verlet(r, v, t, dt, g)
                t += dt
            if duration_s - t > 1e-9:
                r, v = step_velocity_verlet(r, v, t, duration_s - t, g)
            return r, v

        m2.propagate_orbit = prop_fix
        self.assertTrue(verifier.verify_02(m2)[0])

        # Fix 03
        m3 = types.ModuleType("fix03")

        def hoh_fix(r1, r2, mu):
            a = 0.5 * (r1 + r2)
            dv1 = math.sqrt(mu * (2.0 / r1 - 1.0 / a)) - math.sqrt(mu / r1)
            dv2 = math.sqrt(mu / r2) - math.sqrt(mu * (2.0 / r2 - 1.0 / a))
            return dv1, dv2, abs(dv1) + abs(dv2)

        m3.plan_hohmann_burns = hoh_fix
        self.assertTrue(verifier.verify_03(m3)[0])

        # Fix 04
        m4 = types.ModuleType("fix04")

        class GoodPID:
            def __init__(self):
                self.i = 0.0
                self.pe = 0.0
                self.init = False

            def compute_throttle(self, target_vy, current_vy, dt, gravity, max_accel):
                err = target_vy - current_vy
                self.i = max(-5.0, min(5.0, self.i + err * dt))
                de = 0.0 if not self.init else (err - self.pe) / dt
                self.init = True
                self.pe = err
                return max(0.0, min(1.0, (gravity / max_accel) + 0.25 * err + 0.02 * self.i + 0.06 * de))

        m4.LanderVerticalPID = GoodPID
        self.assertTrue(verifier.verify_04(m4)[0])

        # Fix 05
        m5 = types.ModuleType("fix05")

        def stage_fix(payload, s1, s2):
            m2_f = payload + s2.dry_mass
            m2_0 = m2_f + s2.propellant_mass
            dv2 = tsiolkovsky_delta_v(s2.isp_vac, m2_0, m2_f, G0)
            m1_f = m2_0 + s1.dry_mass
            m1_0 = m1_f + s1.propellant_mass
            dv1 = tsiolkovsky_delta_v(s1.isp_vac, m1_0, m1_f, G0)
            return dv1 + dv2

        m5.compute_two_stage_delta_v = stage_fix
        self.assertTrue(verifier.verify_05(m5)[0])

        # Fix 06
        from spacelab.bus.protocol import unpack_ccsds_frame

        m6 = types.ModuleType("fix06")

        def frame_fix(frame: bytes) -> bool:
            try:
                _, _, _, ok = unpack_ccsds_frame(frame)
                return ok
            except ValueError:
                return False

        m6.verify_telemetry_frame = frame_fix
        self.assertTrue(verifier.verify_06(m6)[0])

    def test_c_bridge_parity_and_benchmark(self) -> None:
        bench = run_benchmark(n_bodies=10, steps=60)
        self.assertGreater(bench["python_ms"], 0.0)
        if has_c_kernels():
            self.assertTrue(bench["c11_available"])
            self.assertLess(bench["max_pos_diff"], 1e-10)
            b_py = [NBody("S", 100.0, Vec2(), Vec2()), NBody("P", 1.0, Vec2(10.0, 0.0), Vec2(0.0, 3.16))]
            b_c = [NBody("S", 100.0, Vec2(), Vec2()), NBody("P", 1.0, Vec2(10.0, 0.0), Vec2(0.0, 3.16))]
            for _ in range(50):
                step_nbody_verlet(b_py, 0.01, g_const=1.0, max_trail=0)
            backend = nbody_verlet_steps_fast(b_c, 0.01, steps=50, g_const=1.0)
            self.assertEqual(backend, "c11")
            self.assertLess(b_py[1].pos.distance_to(b_c[1].pos), 1e-10)

    def test_cli_smoke_commands(self) -> None:
        for cmd in (
            [sys.executable, str(REPO_ROOT / "scripts/doctor.py")],
            [sys.executable, "-m", "spacelab", "lab", "list"],
            [sys.executable, "-m", "spacelab", "lab", "1"],
            [sys.executable, "-m", "spacelab", "anomaly", "list"],
            [sys.executable, "-m", "spacelab", "health", "--once"],
            [sys.executable, "-m", "spacelab", "ascii-orbit", "--snapshot"],
            [sys.executable, "-m", "spacelab", "jitter", "--duration", "0.2"],
            [sys.executable, "-m", "spacelab", "bench", "--bodies", "8", "--steps", "40"],
        ):
            res = subprocess.run(cmd, cwd=str(REPO_ROOT), capture_output=True, text=True, timeout=15)
            self.assertEqual(res.returncode, 0, f"Command {cmd} failed: {res.stderr}\n{res.stdout}")


if __name__ == "__main__":
    unittest.main()
