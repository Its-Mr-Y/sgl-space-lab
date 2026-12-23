# Lab 06: Gravity, Vis-Viva & Keplerian Orbits

## Mission Goal
Master Newton's Law of Universal Gravitation, specific orbital energy, the vis-viva equation, circular vs. escape velocity, and how a snapshot `(r, v)` uniquely defines an entire conic-section orbit.

---

## 1. Orbiting Is Falling — and Continuously Missing!
Gravity doesn't stop in space: at the ISS altitude of 400 km, Earth's gravity is still **~89% as strong** as on the ground! Astronauts float because both they and the station are in perpetual free fall around Earth's curve.

For a circular orbit at radius $r$ from the planet's center (with $\mu = GM$):
$$v_{\text{circ}} = \sqrt{\frac{\mu}{r}}, \qquad v_{\text{esc}} = \sqrt{\frac{2\mu}{r}} = \sqrt{2}\,v_{\text{circ}}$$

## 2. The Vis-Viva Equation (Your Orbital Swiss Army Knife)
Energy conservation in a central gravity field gives the single most useful formula in astrodynamics:
$$v = \sqrt{\mu\left(\frac{2}{r} - \frac{1}{a}\right)}$$
where $a$ is the orbit's **semi-major axis** (half the longest diameter of the ellipse):
- **Circular:** $e = 0$, $a = r$, $\varepsilon = -\mu/(2a) < 0$
- **Elliptical:** $0 < e < 1$, $a > 0$, $\varepsilon < 0$, period $T = 2\pi\sqrt{a^3/\mu}$ (Kepler's 3rd Law!)
- **Parabolic (exact escape):** $e = 1$, $a = \infty$, $\varepsilon = 0$
- **Hyperbolic (interplanetary escape):** $e > 1$, $a < 0$, $\varepsilon > 0$

## 3. Hands-On Experiments
Try BOTH the graphical lab and the pure-terminal Braille sandbox:
```sh
./space-lab orbit
# Or without X11 / over SSH / tty2:
./space-lab ascii-orbit
```
1. Start in circular Earth orbit (`e ≈ 0.000`). Notice `|v|` stays completely constant.
2. Tap **Prograde `[W]`** (+250 m/s) twice. Watch how:
   - Your **Periapsis (`Pe`)** stays right where you burned, while **Apoapsis (`Ap`)** shoots out on the **opposite side** of Earth!
   - As the spacecraft climbs toward `Ap`, speed **drops** (trading kinetic energy for gravitational potential energy — Kepler's 2nd Law!).
3. Keep tapping `[W]` until `e >= 1.0` — watch the ellipse snap open into a **HYPERBOLIC** escape trajectory!
4. Reset (`[R]`) and switch the Central Body from **Earth** to **Moon** — notice how much lower orbital velocity and $\Delta v$ are around the Moon!

## 4. Quick Python Calculation in Your Terminal
```sh
sgl-alpine python3 -c "
from spacelab.core.constants import BODIES
from spacelab.core.orbital import circular_velocity, escape_velocity, orbital_period
e = BODIES['earth']
r_iss = e.radius + 420_000
print(f'ISS v_circ = {circular_velocity(r_iss, e.mu):.1f} m/s')
print(f'ISS v_esc  = {escape_velocity(r_iss, e.mu):.1f} m/s')
print(f'ISS period = {orbital_period(r_iss, e.mu)/60:.1f} min')
"
```
