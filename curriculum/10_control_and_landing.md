# Lab 10: Feedback Control, PID Autopilots & Powered Descent Landing

## Mission Goal
Learn how spacecraft land themselves: closed-loop feedback control, Proportional–Integral–Derivative (PID) tuning, integral anti-windup, and Falcon-9-style suicide-burn ("hover-slam") guidance.

---

## 1. PID Control Intuition
A **PID controller** drives error $e(t) = \text{setpoint} - \text{measurement}$ to zero using three terms:
$$u(t) = \underbrace{K_p\,e(t)}_{\text{Present}} + \underbrace{K_i\!\int e(t)\,dt}_{\text{Past}} + \underbrace{K_d\,\frac{de}{dt}}_{\text{Future}}$$
- **$K_p$ (Proportional):** Pushes harder the farther you are from the target. Too high -> violent oscillation!
- **$K_i$ (Integral):** Eliminates steady-state sag (like hovering against constant gravity). Must be clamped (**anti-windup**) so it doesn't accumulate unboundedly when the engine is maxed out!
- **$K_d$ (Derivative):** Acts like a shock absorber (damping) opposing rapid rate of change, preventing overshoot.

## 2. Hover Descent vs. Suicide Burn (Hover-Slam)
To land with minimum propellant, you want to minimize time spent hovering against gravity (gravity loss = $g \cdot t_{\text{burn}}$!).
A **suicide burn** computes your exact vertical stopping distance at max upward deceleration $a_{\text{net}} = a_{\max} - g$:
$$d_{\text{stop}} = \frac{v_{\text{down}}^2}{2(a_{\max} - g)}$$
The lander free-falls with engine off until altitude $\approx d_{\text{stop}}$, then lights the engine near full throttle to reach $v_y \approx 0$ right at touchdown!

## 3. Hands-On Experiments
Launch Simulator 4:
```sh
./space-lab lander
```
1. **Compare Fuel Efficiency:** Run `PID Smooth Autopilot` on the **Moon** and note remaining `Fuel (kg)` at touchdown. Now switch mode to **`Suicide Burn (Hover-Slam)`**, hit `[R]` to drop again, and compare remaining fuel!
2. **Break & Re-Tune PID Live:** In `PID Smooth Autopilot`, crank `Kp` all the way up and set `Kd = 0` -> watch the vertical velocity sparkline oscillate wildly! Add `Kd` back to damp the oscillation smoothly.
3. **World Hopping:** Switch from **Moon** (`1.62 m/s^2`, vacuum) to **Mars** (`3.72 m/s^2`, thin air) to **Earth** (`9.81 m/s^2`, dense drag) and try flying **`Manual Pilot`** with `W/S/A/D`!

## 4. Hands-On: Solve Mission Anomaly 04!
Our lunar lander's PID controller has an inverted derivative sign and runaway integral windup causing it to slam into the regolith:
```sh
./space-lab anomaly 4
./space-lab check 4
```
