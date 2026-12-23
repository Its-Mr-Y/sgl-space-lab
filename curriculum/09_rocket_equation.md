# Lab 09: The Rocket Equation, Staging & Gravity-Turn Ascent

## Mission Goal
Understand the tyranny of the Tsiolkovsky rocket equation, why orbital rockets drop empty stages, what Max-Q is, and how a gravity turn puts a satellite into Low Earth Orbit.

---

## 1. The Tsiolkovsky Rocket Equation
A rocket accelerates by throwing propellant mass backward at exhaust velocity $v_e = I_{sp} g_0$:
$$\Delta v = I_{sp}\,g_0\,\ln\!\left(\frac{m_0}{m_f}\right)$$
Notice the **logarithm**! Because you have to carry the fuel needed to lift your fuel, required propellant grows **exponentially** with $\Delta v$:
$$\frac{m_0}{m_f} = e^{\Delta v / (I_{sp} g_0)}$$

### Why Staging Saves Us
Trying to reach Earth orbit (~9,300 m/s including gravity & drag losses) in a **single stage (SSTO)** forces you to haul giant empty booster tanks all the way to 7.8 km/s! Dropping Stage 1's empty dry mass mid-flight resets the mass ratio for Stage 2, dramatically multiplying total $\Delta v$.

## 2. Why Reaching LEO Needs ~9,300 m/s (Not Just 7,800 m/s)
Circular velocity at 220 km is ~7,770 m/s, yet real launch vehicles budget ~9,200–9,500 m/s because of:
- **Gravity losses (~1,100–1,400 m/s):** Any time you thrust upward instead of horizontally, Earth's gravity steals $9.81\text{ m/s}$ every second.
- **Aerodynamic drag losses (~100–250 m/s):** Pushing through dense lower air peaks at **Max-Q** (maximum dynamic pressure $q = \frac{1}{2}\rho v^2$).
- **Gravity turn:** Pitching gently east shortly after liftoff lets gravity naturally bend the velocity vector horizontal by ~75–100 km altitude.

## 3. Hands-On Experiments
Launch Simulator 6:
```sh
./space-lab rocket
```
1. Inspect the **Tsiolkovsky Budget** on the right (`Ideal Vac dV ≈ 10,300 m/s`, `S1 TWR > 1.3`).
2. Press **`Enter`** (or click `IGNITE & LAUNCH`). Watch:
   - The **Dynamic Pressure `q (kPa)`** sparkline peak around 10–15 km (**Max-Q**) and drop to zero above 70 km!
   - **Stage 1 Separation** in the Flight Events card, coast to apoapsis, and circularization into **`SECO_ORBIT`**!
3. Now test engineering trade-offs:
   - Lower `S1 Thrust` until liftoff `TWR < 1.0` -> your rocket can't even leave the pad!
   - Double `Payload (kg)` from 4,500 kg to 18,000 kg -> watch Stage 2 $\Delta v$ plummet and see whether it still makes orbit!
   - Change `Gravity Turn End (km)` to `35 km` (too aggressive -> huge drag/crash) vs `110 km` (too steep -> huge gravity losses).

## 4. Hands-On: Solve Mission Anomaly 05!
A two-stage mission planner is under-estimating total rocket $\Delta v$ because it forgot to drop Stage 1's dry mass before Stage 2 ignites:
```sh
./space-lab anomaly 5
./space-lab check 5
```
