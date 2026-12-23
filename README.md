# sgl-space-lab

A **space simulation, astrodynamics, control engineering, and Linux flight-software learning suite** built specifically for your **Lenovo Yoga Slim 7x (83QR) running Space Grade Linux (SGL) + `/opt/alpine` + Cosmic Blue Xfce**.

> **Zero GPU acceleration required. Zero audio required. Zero `apk add` required for the core suite.**

---

## Quickstart on Your Yoga 83QR (Space Grade Linux)

Open `xfce4-terminal` as user `yoga` (no root required):

```sh
# 1. Download the repository directly into your shared $HOME
sgl-alpine git clone https://github.com/Its-Mr-Y/sgl-space-lab.git ~/sgl-space-lab
cd ~/sgl-space-lab

# 2. Verify your environment (Python, GTK3+Cairo, IPC socket dir, Yoga sysfs)
./space-lab doctor

# 3. Open the Cosmic Blue Mission Control Hub GUI
./space-lab

# 4. Launch a 3-window auto-tiled Mission Control workspace (for sgl-quadrants!)
./space-lab mission orbital
```

Want a Super-key (`xfce4-appfinder`) shortcut with a Cosmic Blue icon?
```sh
./scripts/install-desktop.sh   # writes only to ~/.local/share/, no root needed
```

---

## Why It's Built Specifically for Your Yoga 83QR

| Yoga 83QR Setup Detail | How `sgl-space-lab` Fits Right In |
| --- | --- |
| **No GPU acceleration** (`modesetting`, `AccelMethod "none"`) | All 6 interactive simulators render with crisp CPU-drawn **GTK3 + Cairo** vector graphics (including a 3D wireframe satellite projected onto 2D Cairo!). |
| **No internal sound yet** | 100% visual, vector-overlay, and telemetry HUD design. |
| **SGL + `/opt/alpine` (`sgl-alpine`)** | `./space-lab` is a smart POSIX `/bin/sh` launcher that automatically detects SGL and wraps itself in `sgl-alpine`, reusing the `python3`, `py3-gobject3`, `py3-cairo`, and `gtk+3.0` packages already installed for `host/desktop`. |
| **Isolated `/tmp` per `sgl-alpine` window** | The Unix Domain Socket telemetry bus lives in `${XDG_RUNTIME_DIR:-$HOME/.cache}/sgl-space-lab/bus.sock` (which `sgl-alpine` bind-mounts across every window!), enabling live multi-window telemetry and telecommands. |
| **`sgl-quadrants` auto-tiling + Cosmic Blue Xfce** | Matches your exact `#0b1226` / `#0f1730` / `#4f86f7` / `#dbe6ff` palette and uses resizable normal windows with scrollable control sidebars so 2-, 3-, and 4-quadrant workspaces tile cleanly. |
| **Safe by construction** | Never modifies `/etc`, LUKS, kernels, or boot files. |

---

## What's Inside

### 1. Six Interactive Zero-GPU Simulators (GTK3 + Cairo)
Every simulator connects to the live Unix socket telemetry bus and accepts real-time telecommands from your terminal!

| Command | Simulator | What You Learn |
| --- | --- | --- |
| `./space-lab vectors` | **Thrust, Vectors & Forces Lab** | $F = ma$, vector decomposition, dot product (power), cross product (torque), drag & TWR |
| `./space-lab orbit` | **Orbital Mechanics & Integrator Race** | Keplerian elements, prograde/radial burns, Hohmann transfers, **Euler vs Verlet vs RK4 race** |
| `./space-lab nbody` | **N-Body Gravity & Slingshot Sandbox** | Solar System, Lagrange $L_4/L_5$ Trojans, Figure-8 3-body, gravity-assist slingshots, click-to-spawn |
| `./space-lab lander` | **Powered Descent Lander** | Moon/Mars/Earth gravity + drag, manual flight, live-tunable **PID** & **Suicide-Burn** autopilots |
| `./space-lab attitude` | **Spacecraft ADCS & 3D Wireframe Satellite** | Quaternions (no gimbal lock!), reaction wheel saturation, cold-gas **RCS momentum desaturation** |
| `./space-lab rocket` | **Multi-Stage Rocket & Ascent to LEO** | Tsiolkovsky equation, stage builder, Max-Q, gravity/drag losses, curved-Earth gravity turn |

### 2. Multi-Window Mission Control & Terminal Dashboards
Works both tiled alongside GUIs in `xfce4-terminal` (`JetBrains Mono 12`) AND over SSH / `tty2` without X11:

- `./space-lab mission orbital|lander|nbody|attitude|rocket|vectors` — launches Simulator + Telemetry/Telecommand Console + Yoga Health Monitor together for `sgl-quadrants`.
- `./space-lab dash` (`--gui` option too) — live Unix socket telemetry monitor with Braille sparklines and interactive telecommand prompt (e.g. `orbit burn prograde 250`, `lander autopilot suicide`, `attitude target 30 -15 45`).
- `./space-lab send <target> <cmd...>` — fire a one-shot telecommand straight from any shell prompt!
- `./space-lab health` (`--once` / `--gui`) — live `/proc` + `/sys` monitor showing all 12 Snapdragon CPU core loads & GHz scaling clusters, RAM, thermals, and Yoga `qcom-battmgr-bat` battery wattage!
- `./space-lab ascii-orbit` — pure-terminal Unicode Braille interactive orbital simulator (zero X11 needed!).
- `./space-lab record` / `./space-lab replay` — gzipped black-box Flight Data Recorder (`.jsonl.gz`) and bus playback.
- `./space-lab fdir` — live Linux POSIX signals (`SIGUSR1`, `SIGHUP`, `SIGTERM`) & Watchdog Fault-Detection/Isolation/Recovery drill.
- `./space-lab jitter` — Linux monotonic-clock real-time control-loop jitter profiler (`p50`/`p95`/`p99`/`max` µs).

### 3. Progressive 12-Lab Curriculum & 6 Mission Anomaly Challenges
- **12 Self-Paced Labs (`./space-lab lab list`, `./space-lab lab 1`..`12`):** From Linux `/proc`/`/sys` & `sgl-alpine` internals -> pipes/sockets/signals -> Python physics -> vectors -> numerical integrators -> Kepler -> Hohmann -> N-body slingshots -> Tsiolkovsky rockets -> PID landers -> 3D quaternions/ADCS -> real-time C11 flight kernels. See [`curriculum/README.md`](curriculum/README.md).
- **6 Mission Anomaly Debugging Challenges (`./space-lab anomaly list`, `./space-lab check`):** Real aerospace bugs planted in `anomalies/*/mission.py` (Mars Climate Orbiter unit mismatch, spiraling Euler orbit, broken Hohmann burn, unstable lunar lander PID, forgotten stage dry-mass jettison, corrupted CCSDS CRC-16 frame). Fix the code and pass the automated flight verifier!

### 4. Optional Native ARM64 C11 Flight Kernels (`c_kernels/`)
Unlock 20x–60x faster C11 Velocity Verlet N-body integration (seamlessly loaded via `ctypes`), zero-allocation C11 PID/Kalman + CCSDS framing, and a C11 `<stdatomic.h>` lock-free `mmap` shared-memory ring-buffer IPC demo:

```sh
# Optional one-time install of gcc, musl-dev, make, py3-numpy, py3-pytest inside Alpine `box`:
su -
box
/home/yoga/sgl-space-lab/scripts/yoga-setup-extras.sh
exit
exit

# Build & run native C11 tests + benchmark Python vs ARM64 C11:
cd ~/sgl-space-lab
sgl-alpine make c-kernels
sgl-alpine make test-c
./space-lab bench
```

---

## Running Tests

```sh
# Pure-Python stdlib test suite (zero extra dependencies)
sgl-alpine make test-python

# Full suite including C11 kernels (once gcc/make are installed in box)
sgl-alpine make test
```
