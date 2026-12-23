"""Anomaly 03: Fix the broken Hohmann transfer vis-viva calculation!

Run `./space-lab check 3` after editing this file.
"""
import math
from typing import Tuple


def plan_hohmann_burns(r1: float, r2: float, mu: float) -> Tuple[float, float, float]:
    """Return (dv1, dv2, total_dv) in m/s for a coplanar Hohmann transfer from r1 to r2."""
    v_circ1 = math.sqrt(mu / r1)
    v_circ2 = math.sqrt(mu / r2)

    # BUG 1: Semi-major axis of transfer ellipse should be (r1 + r2) / 2.0, not r1 + r2!
    a_transfer = r1 + r2

    # BUG 2: Vis-viva equation uses (2.0 / r - 1.0 / a_transfer), not (1.0 / r)!
    v_trans_peri = math.sqrt(max(0.0, mu * (1.0 / r1 - 1.0 / a_transfer)))
    v_trans_apo = math.sqrt(max(0.0, mu * (1.0 / r2 - 1.0 / a_transfer)))

    dv1 = v_trans_peri - v_circ1
    dv2 = v_circ2 - v_trans_apo
    return dv1, dv2, abs(dv1) + abs(dv2)
