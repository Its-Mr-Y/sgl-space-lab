# Lab 03: Python Engineering for Physics & Space Software

## Mission Goal
Learn the coding habits that separate reliable scientific & flight software from subtle bugs: strict SI units, IEEE-754 floating-point awareness, immutable value types, and separating physics state from rendering.

---

## 1. Golden Rule #1: SI Units Everywhere Inside Physics
In 1999, NASA lost the $125M **Mars Climate Orbiter** because one software module output thrust impulse in **pound-force seconds (lbf·s)** while navigation code expected **Newton-seconds (N·s)** — a factor of `4.44822`!

In `sgl-space-lab`, every physics calculation uses strict SI base units (`m`, `kg`, `s`, `N`, `rad`). Only the UI/HUD converts to `km`, `deg`, or `kPa` at display time!

## 2. Golden Rule #2: Floating-Point Numbers Are Not Real Numbers
Run this quick Python one-liner in your terminal:
```sh
sgl-alpine python3 -c "print(0.1 + 0.2 == 0.3, repr(0.1 + 0.2))"
```
IEEE-754 64-bit `float` has 53 bits of significand (~15–17 decimal digits). Consequences in space simulation:
- Never compare physics floats with `==`; always check `abs(a - b) < tol` (`math.isclose`).
- Beware **catastrophic cancellation**: subtracting two huge nearly-equal numbers (like `r_earth + 1.0 - r_earth`) throws away precision!
- Keep `dt` fixed (or adaptively controlled) rather than plugging wild OS frame-time spikes directly into your physics integrator.

## 3. Golden Rule #3: Separate Simulation State From UI
Look at any simulator in `spacelab/sims/`, for example [`spacelab/sims/orbital_lab.py`](../spacelab/sims/orbital_lab.py):
- `OrbitalLabState` holds pure math and state (`r`, `v`, `step_frame()`, `apply_burn()`). It imports **nothing** from GTK!
- `run_orbital_lab()` wires GTK buttons, timers, and Cairo drawing onto `OrbitalLabState`.
- **Why?** Because we can run hundreds of automated physics tests in milliseconds on headless Linux without needing a monitor or clicking buttons!

## 4. Hands-On: Solve Mission Anomaly 01!
Your first real debugging mission awaits:
```sh
./space-lab anomaly 1
./space-lab check 1
```
Inspect `anomalies/01_unit_mismatch/mission.py`, find the Mars Climate Orbiter unit conversion bug, fix it, and re-run `./space-lab check 1` until it reports `PASS`!
