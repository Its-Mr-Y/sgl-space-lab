"""Automated Flight Verification Harness for the 6 Mission Anomaly challenges."""
from __future__ import annotations

import importlib.util
import json
import math
import sys
from pathlib import Path
from types import ModuleType
from typing import Callable, Dict, List, Optional, Tuple

from spacelab.bus.protocol import pack_ccsds_frame
from spacelab.core.constants import BODIES, G0
from spacelab.core.orbital import circular_velocity, hohmann_transfer
from spacelab.core.propulsion import StageSpec, tsiolkovsky_delta_v
from spacelab.core.vec import Vec2

ANOMALIES_DIR = Path(__file__).resolve().parent
REPO_ROOT = ANOMALIES_DIR.parent
PROGRESS_FILE = REPO_ROOT / ".spacelab-progress.json"


def _load_mission_module(path: Path) -> ModuleType:
    spec = importlib.util.spec_from_file_location(f"anomaly_{path.parent.name}", path)
    if spec is None or spec.loader is None:
        raise ImportError(f"Could not load {path}")
    mod = importlib.util.module_from_spec(spec)
    spec.loader.exec_module(mod)
    return mod


def verify_01(mod: ModuleType) -> Tuple[bool, str]:
    """Mars Climate Orbiter unit conversion: lbf*s -> N*s -> delta-v."""
    lbf_to_n = 4.4482216152605
    expected_ns = 100.0 * lbf_to_n
    got_ns = float(mod.thruster_impulse_newton_seconds(100.0))
    if not math.isclose(got_ns, expected_ns, rel_tol=1e-3):
        return False, f"100 lbf*s should be {expected_ns:.2f} N*s, got {got_ns:.2f} N*s (check lbf -> N conversion!)"

    dv = float(mod.apply_trajectory_correction(100.0, 500.0))
    expected_dv = expected_ns / 500.0
    if not math.isclose(dv, expected_dv, rel_tol=1e-3):
        return False, f"Expected delta-v {expected_dv:.4f} m/s for 500 kg probe, got {dv:.4f} m/s"
    return True, f"Nominal! 100 lbf*s -> {got_ns:.2f} N*s -> dv={dv:.4f} m/s"


def verify_02(mod: ModuleType) -> Tuple[bool, str]:
    """LEO satellite orbit propagation must conserve energy (<0.05% drift over 5 orbits)."""
    earth = BODIES["earth"]
    r0_mag = earth.radius + 450_000.0
    v0_mag = circular_velocity(r0_mag, earth.mu)
    r0 = Vec2(r0_mag, 0.0)
    v0 = Vec2(0.0, v0_mag)
    period = 2.0 * math.pi * math.sqrt((r0_mag ** 3) / earth.mu)

    r_end, v_end = mod.propagate_orbit(r0, v0, earth.mu, duration_s=period * 5.0)
    e0 = 0.5 * v0.mag_sq() - earth.mu / r0.mag()
    e1 = 0.5 * v_end.mag_sq() - earth.mu / r_end.mag()
    drift_pct = abs((e1 - e0) / abs(e0)) * 100.0
    r_err_km = abs(r_end.mag() - r0_mag) / 1000.0
    if drift_pct > 0.05 or r_err_km > 5.0:
        return False, f"Orbit drifted! Energy error = {drift_pct:.3f}% (need <0.05%), |dr| = {r_err_km:.1f} km"
    return True, f"Stable orbit! 5-orbit energy drift = {drift_pct:.5f}%, |dr| = {r_err_km:.3f} km"


def verify_03(mod: ModuleType) -> Tuple[bool, str]:
    """Hohmann transfer from Earth orbit (1 AU) to Mars orbit (1.524 AU)."""
    sun = BODIES["sun"]
    r1 = BODIES["earth"].orbital_radius
    r2 = BODIES["mars"].orbital_radius
    ref = hohmann_transfer(r1, r2, sun.mu)

    dv1, dv2, total_dv = mod.plan_hohmann_burns(r1, r2, sun.mu)
    if not (
        math.isclose(dv1, ref.dv1, rel_tol=1e-3)
        and math.isclose(dv2, ref.dv2, rel_tol=1e-3)
        and math.isclose(total_dv, ref.total_dv, rel_tol=1e-3)
    ):
        return (
            False,
            f"Burn mismatch! Got dv1={dv1:.1f}, dv2={dv2:.1f}, total={total_dv:.1f} m/s "
            f"(expected dv1={ref.dv1:.1f}, dv2={ref.dv2:.1f}, total={ref.total_dv:.1f} m/s)",
        )
    return True, f"Mars transfer locked! dv1={dv1:.1f} m/s, dv2={dv2:.1f} m/s, total={total_dv:.1f} m/s"


def verify_04(mod: ModuleType) -> Tuple[bool, str]:
    """1D Lunar powered descent PID controller must touch down safely (|vy| <= 2.5 m/s)."""
    g_moon = BODIES["moon"].surface_gravity
    mass = 2000.0
    max_thrust = mass * g_moon * 3.0
    alt = 300.0
    vy = -25.0
    dt = 0.05
    ctrl = mod.LanderVerticalPID()

    for _ in range(3000):
        target_vy = -max(0.8, min(20.0, 0.20 * alt + 0.8))
        throttle = float(ctrl.compute_throttle(target_vy, vy, dt, g_moon, max_thrust / mass))
        throttle = max(0.0, min(1.0, throttle))
        a = (throttle * max_thrust / mass) - g_moon
        vy += a * dt
        alt += vy * dt
        if alt <= 0.0:
            break

    if alt > 0.0:
        return False, f"Lander never reached surface (stuck hovering at alt={alt:.1f} m, vy={vy:.2f} m/s)"
    if abs(vy) > 2.5:
        return False, f"CRASH! Touchdown speed vy={vy:.2f} m/s (safe limit: |vy| <= 2.5 m/s)"
    return True, f"Soft lunar touchdown! Touchdown vy={vy:.2f} m/s"


def verify_05(mod: ModuleType) -> Tuple[bool, str]:
    """Two-stage Tsiolkovsky delta-v must drop Stage 1 dry mass before Stage 2 fires."""
    s1 = StageSpec("Booster", dry_mass=20_000.0, propellant_mass=300_000.0, thrust_n=5_500_000.0, isp_vac=310.0)
    s2 = StageSpec("Upper", dry_mass=4_000.0, propellant_mass=80_000.0, thrust_n=900_000.0, isp_vac=350.0)
    payload = 5_000.0

    # Expected exact staging math
    m2_f = payload + s2.dry_mass
    m2_0 = m2_f + s2.propellant_mass
    dv2 = tsiolkovsky_delta_v(s2.isp_vac, m2_0, m2_f, G0)

    m1_f = m2_0 + s1.dry_mass
    m1_0 = m1_f + s1.propellant_mass
    dv1 = tsiolkovsky_delta_v(s1.isp_vac, m1_0, m1_f, G0)
    expected = dv1 + dv2

    got = float(mod.compute_two_stage_delta_v(payload, s1, s2))
    if not math.isclose(got, expected, rel_tol=1e-3):
        return False, f"Got total dV={got:.1f} m/s, expected {expected:.1f} m/s (did Stage 2 drop Stage 1 dry mass?)"
    return True, f"Staging verified! Total vacuum dV = {got:.1f} m/s (S1={dv1:.0f}, S2={dv2:.0f})"


def verify_06(mod: ModuleType) -> Tuple[bool, str]:
    """Ground station must accept valid CCSDS frames and reject single-bit corruption."""
    good = pack_ccsds_frame(apid=0x42, seq=7, payload=b"ALT=408.2KM")
    corrupted = bytearray(good)
    corrupted[12] ^= 0x01  # flip 1 bit in payload

    ok_good = bool(mod.verify_telemetry_frame(good))
    ok_bad = bool(mod.verify_telemetry_frame(bytes(corrupted)))
    if not ok_good:
        return False, "Rejected a valid CCSDS telemetry frame!"
    if ok_bad:
        return False, "ACCEPTED a bit-flipped corrupted telemetry frame! Check CRC-16 verification."
    return True, "Telemetry integrity secured! Valid frame accepted, single-bit flip rejected."


REGISTRY: List[Tuple[str, str, str, Callable[[ModuleType], Tuple[bool, str]]]] = [
    ("01", "01_unit_mismatch", "Mars Climate Orbiter Unit Mismatch", verify_01),
    ("02", "02_euler_orbit_decay", "LEO Satellite Euler Orbit Decay", verify_02),
    ("03", "03_hohmann_missed_burn", "Mars Hohmann Transfer Missed Burn", verify_03),
    ("04", "04_lander_pid_oscillation", "Lunar Lander PID Instability", verify_04),
    ("05", "05_stage_separation_bug", "Rocket Stage Separation Mass Bug", verify_05),
    ("06", "06_crc_corrupted_telemetry", "Corrupted CCSDS Telemetry Frame", verify_06),
]


def list_anomalies() -> List[Dict[str, str]]:
    out = []
    for aid, slug, title, _ in REGISTRY:
        d = ANOMALIES_DIR / slug
        out.append({"id": aid, "slug": slug, "title": title, "dir": str(d), "path": str(d / "mission.py")})
    return out


def verify_single(aid_or_slug: str) -> Tuple[bool, str, str]:
    key = aid_or_slug.zfill(2) if aid_or_slug.isdigit() else aid_or_slug.lower()
    for aid, slug, title, fn in REGISTRY:
        if aid == key or key in slug:
            mission_py = ANOMALIES_DIR / slug / "mission.py"
            try:
                mod = _load_mission_module(mission_py)
                passed, msg = fn(mod)
            except Exception as exc:
                passed, msg = False, f"Exception: {exc.__class__.__name__}: {exc}"
            return passed, f"[{aid}] {title}", msg
    raise ValueError(f"Unknown anomaly: {aid_or_slug}")


def run_verifier(only: Optional[str] = None, save_progress: bool = True) -> int:
    targets = REGISTRY
    if only is not None:
        key = only.zfill(2) if only.isdigit() else only.lower()
        targets = [row for row in REGISTRY if row[0] == key or key in row[1]]
        if not targets:
            print(f"No anomaly matching '{only}'.", file=sys.stderr)
            return 1

    print("sgl-space-lab :: Mission Anomaly Flight Verifier")
    print("=" * 68)
    passed_count = 0
    progress: Dict[str, bool] = {}

    for aid, slug, title, fn in targets:
        mission_py = ANOMALIES_DIR / slug / "mission.py"
        try:
            mod = _load_mission_module(mission_py)
            ok, msg = fn(mod)
        except Exception as exc:
            ok, msg = False, f"Exception: {exc.__class__.__name__}: {exc}"
        progress[slug] = ok
        if ok:
            passed_count += 1
        tag = "PASS" if ok else "FAIL"
        print(f"  [{tag}] {aid} {title}")
        print(f"         -> {msg}")

    print("-" * 68)
    print(f"Cleared: {passed_count} / {len(targets)}")

    if save_progress and only is None:
        try:
            PROGRESS_FILE.write_text(json.dumps(progress, indent=2) + "\n", encoding="utf-8")
        except OSError:
            pass

    return 0 if passed_count == len(targets) else 1
