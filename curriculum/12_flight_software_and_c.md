# Lab 12: Flight Software, Telemetry Integrity, Real-Time Jitter & C11 Kernels

## Mission Goal
Tie together everything — Linux real-time scheduling, CCSDS binary framing with CRC-16, zero-copy C11 shared-memory IPC, and compiling native ARM64 C11 kernels on your Yoga 83QR to accelerate Python physics by 20x–60x!

---

## 1. Determinism & Real-Time Loop Jitter
On a spacecraft, average speed isn't enough — **worst-case timing jitter** matters! If an attitude loop runs at 100 Hz (10,000 µs period) and a garbage collection pause or scheduler preemption delays one tick by 8,000 µs, the derivative term spikes.

Run the loop jitter analyzer on your Yoga 83QR:
```sh
./space-lab jitter --hz 100 --duration 2.0
./space-lab jitter --hz 200 --duration 2.0 --work 1500
```
Compare `p50`, `p95`, `p99`, and `Max |jitter|`! Notice how Linux's standard timer slack behaves compared to heavy CPU workloads.

## 2. CCSDS Binary Framing & CRC-16 Integrity
Radio links across millions of kilometers flip bits. Real spacecraft wrap telemetry payloads in a sync marker (`0x1ACFFC1D`), header (APID, sequence counter, length), and a **CRC-16-CCITT** checksum.

Solve **Mission Anomaly 06** to practice catching single-bit telemetry corruption:
```sh
./space-lab anomaly 6
./space-lab check 6
```

## 3. Unlocking Native ARM64 C11 Flight Kernels on Your Yoga 83QR
All of `sgl-space-lab` works in pure Python out of the box, AND you can optionally compile our zero-allocation C11 kernels (`c_kernels/`) right inside Alpine to experience how real flight systems combine Python tooling with C performance:

```sh
# 1. Optional one-time Alpine dev package install inside `box` (as root on SGL):
su -
box
/home/yoga/sgl-space-lab/scripts/yoga-setup-extras.sh
exit
exit

# 2. Back as normal user `yoga`, build & test the C11 kernels:
cd ~/sgl-space-lab
sgl-alpine make c-kernels
sgl-alpine make test-c

# 3. Benchmark Pure Python vs. ARM64 C11 Velocity Verlet N-body:
./space-lab bench --bodies 32 --steps 400
```

## 4. Zero-Copy Shared-Memory IPC (`c_kernels/shm_telem.c`)
When you ran `make test-c`, it also executed `./c_kernels/shm_telem` — a C11 `<stdatomic.h>` lock-free Single-Producer / Single-Consumer ring buffer over Linux `mmap` shared memory transferring 2,000 simulated IMU frames between two forked Linux processes with microsecond latency and **zero mutexes**!

Read [`c_kernels/nbody_kernel.c`](../c_kernels/nbody_kernel.c), [`c_kernels/ccsds_frame.c`](../c_kernels/ccsds_frame.c), [`c_kernels/shm_telem.c`](../c_kernels/shm_telem.c), and [`spacelab/core/c_bridge.py`](../spacelab/core/c_bridge.py) to see how `ctypes` bridges Python directly into native ARM64 machine code!
