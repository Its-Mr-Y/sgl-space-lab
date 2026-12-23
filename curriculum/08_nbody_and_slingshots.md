# Lab 08: N-Body Gravity, Lagrange Points & Gravity-Assist Slingshots

## Mission Goal
Step beyond clean two-body ellipses into multi-body astrophysics: chaotic three-body orbits, Lagrange points ($L_1$–$L_5$) where JWST and Trojan asteroids live, and how Voyager used Jupiter as a cosmic slingshot.

---

## 1. Beyond Two Bodies
With 2 bodies, Newton's gravity yields exact closed ellipses. With $N \ge 3$ bodies, there is **no general closed-form solution**! Every body pulls on every other body:
$$\vec{a}_i = \sum_{j \ne i} \frac{G m_j (\vec{r}_j - \vec{r}_i)}{|\vec{r}_j - \vec{r}_i|^3}$$
Still, total mechanical energy $E = K + U$ and total angular momentum $\vec{L} = \sum \vec{r}_i \times m_i \vec{v}_i$ remain strictly conserved — making them our ultimate sanity check for any N-body simulator!

## 2. Lagrange Points ($L_4$ and $L_5$)
In a rotating planet–moon (or Sun–Jupiter) system, five special equilibrium points exist where gravity and centrifugal force balance:
- $L_1, L_2, L_3$ (collinear): unstable saddle points (JWST halo-orbits Sun–Earth $L_2$ with tiny station-keeping burns!).
- **$L_4$ (+60° ahead) and $L_5$ (−60° behind)**: naturally stable whenever $m_1 / m_2 > 24.96$! Thousands of Jupiter Trojan asteroids sit stably in Sun–Jupiter $L_4$ and $L_5$.

## 3. How Gravity-Assist Slingshots Really Work
Doesn't energy conservation forbid getting "free speed" from a planet?
- In the **planet's rest frame**, speed $|\vec{v}_\infty|$ does NOT change — gravity only bends the probe's direction by turn angle $\delta$.
- In the **Sun's frame**, the planet is racing forward at $\vec{v}_p$! Passing **behind** the moving planet bends your velocity vector closer to $\vec{v}_p$, boosting your heliocentric speed while slowing the planet by an imperceptible $10^{-23}$ m/s!

## 4. Hands-On Experiments
Launch Simulator 3:
```sh
./space-lab nbody
```
1. **Lagrange L4/L5 Trojans:** Watch `L4-Trojan` and `L5-Trojan` maintain their equilateral 60° triangles with the Planet and Moon!
2. **Gravity-Assist Slingshot:** Click `Gravity-Assist Slingshot` and watch the **Speed `|v|` of Voyager** sparkline jump sharply right as it whips behind the moving Giant planet!
3. **Figure-8 Three-Body:** Watch three equal-mass stars chase each other along a single figure-8 loop — then click & drag to toss a tiny 4th body in and see deterministic chaos unfold!
4. **Solar System & Binary Stars:** Try `Inner Solar System` and `Binary Star + Planet`, watching `Energy Drift %` stay tiny under Velocity Verlet!
