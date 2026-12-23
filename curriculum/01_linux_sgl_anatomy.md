# Lab 01: Linux & Space Grade Linux Anatomy on Your Yoga 83QR

## Mission Goal
Understand how Linux exposes hardware through virtual files (`/proc` and `/sys`), why your Yoga 83QR pairs Space Grade Linux with `/opt/alpine` via `bubblewrap`, and how `./space-lab` bridges both automatically.

---

## 1. Two Worlds, One Kernel
Your Lenovo Yoga Slim 7x (83QR) runs a single **Linux kernel** on a 12-core ARM64 Qualcomm Snapdragon processor (`aarch64`). On top of that kernel sit two userland trees:

- **Host SGL (`/`)**: minimal, mission-focused Yocto/meta-sgl root filesystem with systemd, LUKS2 encryption, Xorg, and your Cosmic Blue Xfce desktop. It deliberately omits a package manager (`apk`/`apt`), `sudo`, and compilers to keep the flight base small and auditable.
- **Alpine Tree (`/opt/alpine`)**: a compact musl-libc userland with `apk`, `python3`, `git`, `gtk+3.0`, and `cairo`. When you run `sgl-alpine <cmd>`, **`bubblewrap` (`bwrap`)** uses Linux mount namespaces so that program sees `/opt/alpine` as `/` while still sharing your real `$HOME`, `/proc`, `/sys`, X11 socket (`/tmp/.X11-unix`), and `$XDG_RUNTIME_DIR`!

> **Key Linux insight:** Processes in `sgl-alpine` are NOT inside a slow VM — they run natively on the exact same ARM64 CPU cores and Linux kernel as every other process!

## 2. Everything Is a File (`/proc` and `/sys`)
Linux lets you inspect live kernel state by simply reading plain text files — no special API required:

```sh
# CPU architecture & Linux kernel release
uname -a

# Real-time scheduler load average (1 min, 5 min, 15 min)
cat /proc/loadavg

# Memory details
head -n 6 /proc/meminfo

# Yoga 83QR battery telemetry directly from the Qualcomm battmgr kernel driver!
cat /sys/class/power_supply/qcom-battmgr-bat/capacity
cat /sys/class/power_supply/qcom-battmgr-bat/status
cat /sys/class/power_supply/qcom-battmgr-bat/power_now

# Live CPU frequency of core 0 (in kHz — divide by 1,000,000 for GHz!)
cat /sys/devices/system/cpu/cpu0/cpufreq/scaling_cur_freq
```

## 3. Hands-On Experiments
1. Run the environment probe and inspect every check:
   ```sh
   ./space-lab doctor
   ```
2. Launch the Flight Computer Health Monitor (reads `/proc/stat`, `cpufreq`, and `qcom-battmgr-bat` directly in pure Python):
   ```sh
   ./space-lab health --once
   ./space-lab health          # interactive live monitor (press q to quit)
   ```
3. Watch your two Qualcomm CPU clusters scale up when you run a simulation or benchmark:
   ```sh
   ./space-lab bench --bodies 28 --steps 400
   ```

## 4. Read the Code
Open [`spacelab/linux/sysprobe.py`](../spacelab/linux/sysprobe.py) and [`space-lab`](../space-lab):
- Notice how `SystemProbe._read_cpu_usages()` computes per-core CPU percentage by taking the **difference** between two reads of `/proc/stat` (because `/proc/stat` stores cumulative CPU jiffies since boot!).
- Notice how `./space-lab` checks `[ -f /etc/alpine-release ]` to know whether it is on host SGL or inside Alpine.

## 5. Checkpoint
- Why does `sgl-space-lab` store its Unix socket in `$XDG_RUNTIME_DIR` instead of `/tmp`? *(Hint: read `/usr/local/bin/sgl-alpine`!)*
- What is the maximum frequency (in GHz) of core 0 vs. core 11 on your Yoga?
