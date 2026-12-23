"""Anomaly 01: Fix the Mars Climate Orbiter unit mismatch bug!

Run `./space-lab check 1` after editing this file.
"""

# Conversion factor: 1 pound-force (lbf) = 4.4482216152605 Newtons (N)
LBF_TO_NEWTONS = 4.4482216152605


def thruster_impulse_newton_seconds(impulse_lbf_s: float) -> float:
    """Convert thruster total impulse from lbf*s to SI Newton-seconds (N*s)."""
    # BUG: Forgot to multiply by LBF_TO_NEWTONS!
    return impulse_lbf_s


def apply_trajectory_correction(impulse_lbf_s: float, spacecraft_mass_kg: float) -> float:
    """Compute velocity change delta-v (m/s) from impulse J = m * dv."""
    impulse_ns = thruster_impulse_newton_seconds(impulse_lbf_s)
    return impulse_ns / spacecraft_mass_kg
