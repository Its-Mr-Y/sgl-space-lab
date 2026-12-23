# Lab 04: Vectors, Thrust & Newton's Laws in Space

## Mission Goal
Build deep visual intuition for 2D/3D vectors, force superposition ($\vec{F}_{\text{net}} = \sum \vec{F} = m\vec{a}$), dot products (why burning *along* velocity adds the most energy), cross products (torque & angular momentum), and Thrust-to-Weight Ratio (TWR).

---

## 1. Space Has No Brakes
On Earth, friction hides Newton's First Law — stop pushing a car and it stops. In vacuum, with $\vec{F}_{\text{drag}} = \vec{0}$, your velocity vector $\vec{v}$ stays **forever unchanged** unless a net force acts on you:

$$\vec{a} = \frac{\vec{F}_{\text{net}}}{m} = \frac{\vec{F}_{\text{thrust}} + \vec{F}_{\text{gravity}} + \vec{F}_{\text{drag}}}{m}$$

## 2. Dot Product vs. Cross Product — Physical Meaning!
- **Dot Product** ($\vec{F} \cdot \vec{v} = |\vec{F}||\vec{v}|\cos\theta$): Equals **instantaneous mechanical power** (Watts, J/s)!
  - Thrust parallel to $\vec{v}$ ($\theta = 0^\circ$, *prograde*): maximum positive power -> kinetic energy climbs fastest.
  - Thrust perpendicular to $\vec{v}$ ($\theta = 90^\circ$, *radial*): zero power -> curves your path without changing speed!
  - Thrust opposite to $\vec{v}$ ($\theta = 180^\circ$, *retrograde*): negative power -> slows you down.
- **Cross Product** ($\vec{r} \times \vec{F}$): Produces **torque** (changing angular momentum). Because gravity points directly along $-\vec{r}$, $\vec{r} \times \vec{F}_{\text{grav}} = 0$, which is **why angular momentum $\vec{h} = \vec{r} \times \vec{v}$ is conserved in every Keplerian orbit!**

## 3. Hands-On Experiments
Launch Simulator 1:
```sh
./space-lab vectors
```
Try each experiment and watch the live HUD vectors & numbers:
1. **Zero-G Coasting:** Switch Gravity Field to `Deep Space (Zero-G)` and Drag to `0.0`. Drag a brief thrust vector, release, and confirm $\vec{v}$ never decays.
2. **Drag & Terminal Velocity:** Switch Gravity to `Uniform Downward (g)` and Drag to `1.5`. Watch the purple $\vec{F}_d$ arrow grow until $|\vec{F}_d| = |\vec{F}_g|$ and $\vec{F}_{\text{net}} \to 0$ (terminal velocity!).
3. **Prograde Power vs. Radial Turning:** Switch Gravity to `Central Planet (1/r^2)`. Click `Pulse Prograde (+v)` vs. dragging thrust perpendicular to $\vec{v}$, and compare `Dot (Ft.v) Power` in the HUD!
4. **Mass & Inertia:** Double the `Mass` slider from `120 kg` to `240 kg` while keeping thrust constant -> watch $|\vec{a}| = |\vec{F}|/m$ drop in half!

## 4. Read the Code
Inspect [`spacelab/core/vec.py`](../spacelab/core/vec.py) and [`spacelab/sims/vector_sandbox.py`](../spacelab/sims/vector_sandbox.py). Notice how `eci_to_lvlh_basis(r, v)` builds the spacecraft's own local coordinate frame (`radial_out` and `prograde`).
