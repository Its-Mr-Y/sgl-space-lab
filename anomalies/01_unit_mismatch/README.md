# Anomaly 01: Mars Climate Orbiter Unit Mismatch

## Incident Report
A thruster calibration subsystem reports engine impulse in **pound-force seconds (`lbf·s`)**,
while our trajectory navigation computer expects **SI Newton-seconds (`N·s`)**!
Our test probe is coming up ~4.45x short on its Mars trajectory correction burn.

## Your Mission
Edit `anomalies/01_unit_mismatch/mission.py` so that:
1. `thruster_impulse_newton_seconds(impulse_lbf_s)` converts `lbf·s` to `N·s` (`1 lbf = 4.4482216152605 N`).
2. `apply_trajectory_correction(impulse_lbf_s, spacecraft_mass_kg)` returns $\Delta v = J / m$ in `m/s`.

Verify with:
```sh
./space-lab check 1
```
