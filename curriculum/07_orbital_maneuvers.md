# Lab 07: Orbital Maneuvers, Oberth Effect & Hohmann Transfers

## Mission Goal
Learn how to move efficiently between circular orbits using Hohmann & bi-elliptic transfers, why burning at periapsis maximizes energy gain (the Oberth effect), and how to solve a real Earth-to-Mars transfer budget.

---

## 1. The Hohmann Transfer (Two Tangential Burns)
To climb from circular orbit $r_1$ to circular orbit $r_2$:
1. **Burn 1 (at $r_1$):** Fire prograde so your new ellipse has semi-major axis $a_t = (r_1 + r_2)/2$ and apoapsis at $r_2$:
   $$\Delta v_1 = \sqrt{\frac{\mu}{r_1}}\left(\sqrt{\frac{2 r_2}{r_1 + r_2}} - 1\right)$$
2. **Coast half an ellipse:** Transfer flight time is $t_t = \pi\sqrt{a_t^3 / \mu}$.
3. **Burn 2 (at $r_2$, apoapsis):** You arrive slower than the target circular orbit, so fire prograde again to circularize:
   $$\Delta v_2 = \sqrt{\frac{\mu}{r_2}}\left(1 - \sqrt{\frac{2 r_1}{r_1 + r_2}}\right)$$

## 2. The Oberth Effect
Kinetic energy scales with $v^2$: $\Delta E = \frac{1}{2}(v + \Delta v)^2 - \frac{1}{2}v^2 = v\,\Delta v + \frac{1}{2}(\Delta v)^2$.
The **faster you are already moving**, the more orbital energy the exact same $\Delta v$ burn adds! That is why interplanetary missions burn deep in a planet's gravity well at **periapsis** rather than coasting out to apoapsis first.

## 3. Hands-On: Fly a Perfect Hohmann Transfer!
Launch Simulator 2 (or 3-pane mission `./space-lab mission orbital`):
1. Set **Target Radius Ratio** to `2.5x` (watch the dashed violet target ring).
2. Hit **`Fire Burn 1 [1]`** — watch your apoapsis touch the exact violet target ring!
3. Coast until your spacecraft reaches the amber **`Ap`** marker.
4. Hit **`Fire Burn 2 [2]`** right at `Ap` — watch eccentricity collapse back toward `e ≈ 0.00` on the higher circular orbit!
5. Try radial burns (`[D]` / `[A]`) and see how they rotate the ellipse's orientation (`omega`) while being far less efficient for changing orbit size than prograde/retrograde burns.

## 4. Hands-On: Solve Mission Anomaly 03!
A Mars transfer planner is under-calculating burn 1 and overshooting burn 2:
```sh
./space-lab anomaly 3
./space-lab check 3
```
Fix the vis-viva / Hohmann equations in `anomalies/03_hohmann_missed_burn/mission.py` and verify!
