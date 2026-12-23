"""Anomaly 05: Fix the rocket stage-separation dry-mass bug!

Run `./space-lab check 5` after editing this file.
"""
from spacelab.core.constants import G0
from spacelab.core.propulsion import StageSpec, tsiolkovsky_delta_v


def compute_two_stage_delta_v(payload_mass: float, stage1: StageSpec, stage2: StageSpec) -> float:
    """Compute total vacuum delta-v (m/s) for a two-stage launch vehicle."""
    # Stage 1 lifts everything (payload + stage2 wet + stage1 wet)
    stage2_wet = stage2.dry_mass + stage2.propellant_mass
    m1_final = payload_mass + stage2_wet + stage1.dry_mass
    m1_initial = m1_final + stage1.propellant_mass
    dv1 = tsiolkovsky_delta_v(stage1.isp_vac, m1_initial, m1_final, G0)

    # BUG: Forgot to jettison stage1.dry_mass at stage separation!
    m2_final = payload_mass + stage2.dry_mass + stage1.dry_mass
    m2_initial = m2_final + stage2.propellant_mass
    dv2 = tsiolkovsky_delta_v(stage2.isp_vac, m2_initial, m2_final, G0)

    return dv1 + dv2
