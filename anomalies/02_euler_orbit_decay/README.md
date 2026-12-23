# Anomaly 02: LEO Satellite Euler Orbit Decay

## Incident Report
Flight dynamics reports that our simulated 450 km Earth-observation satellite is
spiraling outward and gaining artificial mechanical energy over 5 orbits!

## Your Mission
Open `anomalies/02_euler_orbit_decay/mission.py`:
- Notice it currently uses `step_euler` (Explicit Forward Euler) with a giant `dt = 120.0` seconds!
- Switch to a symplectic or 4th-order integrator (`step_velocity_verlet` or `step_rk4` from `spacelab.core.integrators`) and use a clean timestep (e.g. `dt = 5.0` or `10.0` seconds) so 5-orbit energy drift stays under `0.05%` and radius stays within `5 km`.

Verify with:
```sh
./space-lab check 2
```
