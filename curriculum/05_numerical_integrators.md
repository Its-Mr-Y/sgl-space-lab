# Lab 05: Numerical Integrators — Why Euler Explodes Orbits

## Mission Goal
Discover how computers turn continuous calculus ($\vec{r}'' = -\mu \vec{r}/|\vec{r}|^3$) into discrete time steps — and why choosing the wrong numerical integrator ruins long-duration space simulations.

---

## 1. Four Classic Integrators Compared

| Method | Order | Symplectic? | Behavior on Long Orbits |
| --- | --- | --- | --- |
| **Explicit (Forward) Euler** | 1st ($O(\Delta t)$) | No | Spirals **outward** — artificially injects energy every step! |
| **Semi-Implicit Euler** | 1st ($O(\Delta t)$) | **Yes** | Energy oscillates within a tiny bound; never spirals away |
| **Velocity Verlet** | 2nd ($O(\Delta t^2)$) | **Yes** | Time-reversible, crisp energy conservation for millions of steps |
| **Classical RK4** | 4th ($O(\Delta t^4)$) | No | Ultra-accurate per step; tiny gradual drift over huge timescales |

### Why does Explicit Euler spiral outward?
On a circular orbit, velocity is tangent to the circle. Taking a straight step $\vec{r}_{n+1} = \vec{r}_n + \vec{v}_n \Delta t$ always lands slightly **outside** the circle at a larger radius $r_{n+1} > r_n$. Swapping just two lines (updating $\vec{v}$ *before* $\vec{r}$ -> Semi-Implicit Euler!) makes the update **symplectic**, preserving phase-space volume!

## 2. Hands-On: Watch the Integrator Race!
Launch Simulator 2:
```sh
./space-lab orbit
```
1. Check **"Integrator Race (Euler vs Verlet vs RK4)"** in the right sidebar.
2. Crank **Time Step `dt`** up to `45 s`.
3. Watch the **coral Explicit Euler** satellite spiral visibly away from Earth while **mint Velocity Verlet** and **sky-blue RK4** stay locked on the circular orbit!
4. Uncheck Race Mode, switch the Integrator dropdown to `Explicit Euler`, and watch the **Energy Conservation Drift %** sparkline climb steadily — then reset and compare with `Velocity Verlet`!

## 3. Hands-On: Solve Mission Anomaly 02!
A LEO Earth-observation satellite is mysteriously spiraling out of orbit in simulation:
```sh
./space-lab anomaly 2
./space-lab check 2
```
Inspect `anomalies/02_euler_orbit_decay/mission.py`, replace the broken Explicit Euler propagation with a proper symplectic or 4th-order integrator (and sensible `dt`), and pass `./space-lab check 2`!

## 4. Read the Code
Compare all 5 integrators side by side in [`spacelab/core/integrators.py`](../spacelab/core/integrators.py).
