# Anomaly 05: Rocket Stage Separation Mass Bug

## Incident Report
Our two-stage orbital rocket calculator reports ~1,800 m/s less $\Delta v$ than expected,
falsely claiming the vehicle cannot reach Low Earth Orbit!

## Your Mission
Open `anomalies/05_stage_separation_bug/mission.py` and inspect `compute_two_stage_delta_v(payload_mass, stage1, stage2)`:
- During Stage 1 burn, the rocket carries Stage 1 + Stage 2 + Payload (`m1_initial -> m1_final`).
- Before Stage 2 ignites, **Stage 1's empty dry tank is jettisoned**!
- Fix Stage 2's initial and final mass so Stage 1's dry mass is no longer carried during Stage 2!

Verify with:
```sh
./space-lab check 5
```
