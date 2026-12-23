# sgl-space-lab Curriculum: From Linux & Vectors to Orbital Flight Software

This 12-lab track takes you step by step from understanding your Space Grade Linux Lenovo Yoga 83QR workstation all the way to designing multi-stage rockets, tuning landing autopilots, and writing zero-allocation C11 flight kernels.

## Best Way to Learn on Your Yoga 83QR (`sgl-quadrants`)

Your Xfce desktop automatically tiles up to 4 windows per workspace! Try this layout on Workspace 2 (`Alt+2`):

1. **Left Half:** Run a simulator (`./space-lab orbit`, `./space-lab lander`, etc.)
2. **Top-Right Quarter:** Open a terminal running `./space-lab lab <N>` (or the Hub's Curriculum tab)
3. **Bottom-Right Quarter:** Open a second terminal to experiment with Python, `./space-lab dash`, or edit an Anomaly challenge (`anomalies/*/mission.py`)

## Lab Map

| # | Lab | Focus | Companion Tool / Anomaly |
| --- | --- | --- | --- |
| 01 | [Linux & SGL Anatomy](01_linux_sgl_anatomy.md) | SGL vs `/opt/alpine`, `bwrap`, `/proc`, `/sys`, Yoga hardware | `./space-lab doctor`, `./space-lab health` |
| 02 | [Shell, Pipes & IPC](02_shell_pipes_and_ipc.md) | Streams, FIFOs, Unix sockets, POSIX signals, telemetry bus | `./space-lab mission orbital`, `./space-lab fdir` |
| 03 | [Python for Physics](03_python_for_physics.md) | SI units, floats, dataclasses, deterministic sim loops | Anomaly 01 (`01_unit_mismatch`) |
| 04 | [Vectors & Thrust](04_vectors_and_thrust.md) | Vectors, dot/cross products, $F=ma$, TWR, reference frames | `./space-lab vectors` |
| 05 | [Numerical Integrators](05_numerical_integrators.md) | Euler vs RK4 vs Velocity Verlet & energy conservation | `./space-lab orbit` (Race Mode) + Anomaly 02 |
| 06 | [Gravity & Kepler](06_gravity_and_kepler.md) | $F=GMm/r^2$, vis-viva, orbital elements, escape velocity | `./space-lab orbit`, `./space-lab ascii-orbit` |
| 07 | [Orbital Maneuvers](07_orbital_maneuvers.md) | Prograde/radial burns, Oberth effect, Hohmann & bi-elliptic | `./space-lab orbit` + Anomaly 03 |
| 08 | [N-Body & Slingshots](08_nbody_and_slingshots.md) | 3-body chaos, Lagrange L1–L5, gravity assists | `./space-lab nbody` |
| 09 | [The Rocket Equation](09_rocket_equation.md) | Tsiolkovsky $\Delta v$, $I_{sp}$, staging, Max-Q, gravity turn | `./space-lab rocket` + Anomaly 05 |
| 10 | [Control & Landing](10_control_and_landing.md) | Feedback loops, PID tuning, anti-windup, suicide burns | `./space-lab lander` + Anomaly 04 |
| 11 | [Attitude & ADCS](11_attitude_and_adcs.md) | Inertia, reaction wheels, saturation, RCS, quaternions | `./space-lab attitude` |
| 12 | [Flight Software & C11](12_flight_software_and_c.md) | CCSDS CRC-16, jitter, shared memory, C11 kernels & ctypes | `./space-lab jitter`, `./space-lab bench` + Anomaly 06 |
