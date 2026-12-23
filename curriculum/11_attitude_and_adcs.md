# Lab 11: Spacecraft Attitude Control (ADCS), Quaternions & Reaction Wheels

## Mission Goal
Explore how satellites point cameras, solar arrays, and antennas in 3D space without propellant — using reaction wheels, Euler's rotational dynamics, momentum desaturation, and gimbal-lock-free unit quaternions.

---

## 1. Why Spacecraft Use Quaternions Instead of Euler Angles
Roll/Pitch/Yaw angles are great for humans to read, but at $\pm 90^\circ$ pitch two rotation axes align (**gimbal lock**), causing singularities in attitude controllers!
A **unit quaternion** $q = (w, x, y, z)$ with $|q| = 1$ encodes any 3D orientation smoothly with zero singularities and updates cleanly via:
$$\dot{q} = \frac{1}{2}\,q \otimes (0, \omega_x, \omega_y, \omega_z)$$

## 2. Reaction Wheels & Angular Momentum Saturation
Inside most satellites sit three spinning flywheels (**reaction wheels**). By Newton's 3rd Law, spinning a wheel faster clockwise pushes the satellite body counter-clockwise — using **only solar electricity, zero propellant!**

**The catch:** External disturbance torques (solar radiation pressure, gravity gradient, aerodynamic drag) push continuously in one direction. The wheels have to absorb that momentum until they hit **100% max RPM ("saturation")** and lose control authority!
To recover, flight software enters **Momentum Desaturation**: it brakes the wheels back toward 0 RPM while firing external **cold-gas RCS thrusters** to hold the satellite steady!

## 3. Hands-On Experiments
Launch Simulator 5 (pure zero-GPU 3D wireframe projected onto 2D Cairo!):
```sh
./space-lab attitude
```
1. **3D Slew:** Drag the **Roll / Pitch / Yaw** target sliders and watch the solid satellite slew smoothly to match the dashed violet target ghost!
2. **Detumble:** Click `Inject Tumble Impulse`, switch mode to `Rate Detumble (omega -> 0)`, and watch the reaction wheels stop the spin.
3. **Witness Saturation & Desaturation!**
   - Check **`Solar/Gravity-Gradient Torque`** in the sidebar.
   - Watch the **Reaction Wheel Saturation (X/Y/Z)** bars creep from mint -> amber -> coral red (`100%`) as the satellite absorbs external torque — once saturated, pointing error starts growing!
   - Switch ADCS Mode to **`RCS Momentum Desaturation`**! Watch amber cold-gas thruster plumes ignite on the 3D wireframe, fuel tick down slightly, and the wheel bars drain cleanly back to 0%!
4. **Live Telecommands:** Try `./space-lab send attitude target 45 -30 90` or `./space-lab send attitude mode desaturate` while the telemetry bus is running!
