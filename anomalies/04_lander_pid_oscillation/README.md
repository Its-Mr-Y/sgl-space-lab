# Anomaly 04: Lunar Lander PID Instability

## Incident Report
During final lunar descent from 300 m, our vertical velocity PID autopilot has the
wrong sign on its proportional/derivative feedback and misses the hover gravity
feed-forward term, causing the lander to slam hard into the Moon!

## Your Mission
Open `anomalies/04_lander_pid_oscillation/mission.py` and fix `LanderVerticalPID.compute_throttle(...)`:
1. Compute `error = target_vy - current_vy` (when falling too fast, `error > 0`, so we need **MORE** throttle!).
2. Add the gravity feed-forward `hover_throttle = g / max_accel`.
3. Clamp integral anti-windup and return `hover_throttle + kp * error + ki * integral + kd * d_err`, clamped to `[0.0, 1.0]`.

Verify with:
```sh
./space-lab check 4
```
