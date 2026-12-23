# Mission Anomaly Debugging Challenges

Real space software engineering is 50% building simulations and 50% hunting subtle physics, math, and telemetry bugs before they crash a mission!

Each folder below contains a broken flight-software module (`mission.py`) modeled after real aerospace failure modes.

## Workflow
```sh
# 1. See all 6 anomalies and your current pass/fail status
./space-lab anomaly list
./space-lab check

# 2. Read an incident briefing (e.g., Anomaly 01)
./space-lab anomaly 1

# 3. Edit the buggy code in anomalies/01_unit_mismatch/mission.py
# 4. Run the automated flight verifier
./space-lab check 1
```

## Anomaly Catalog
1. `01_unit_mismatch` — **Mars Climate Orbiter** pound-force vs. Newton impulse bug
2. `02_euler_orbit_decay` — LEO satellite spiraling outward due to explicit Euler + huge `dt`
3. `03_hohmann_missed_burn` — Mars Hohmann transfer missing target orbit (vis-viva math error)
4. `04_lander_pid_oscillation` — Lunar lander crashing due to inverted derivative gain & integral windup
5. `05_stage_separation_bug` — Multi-stage rocket under-reporting $\Delta v$ by forgetting to jettison Stage 1 dry mass
6. `06_crc_corrupted_telemetry` — Ground station accepting bit-flipped binary telemetry packets
