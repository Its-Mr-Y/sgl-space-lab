# Lab 02: Shell, Pipes, Unix Domain Sockets & POSIX Signals

## Mission Goal
Learn how real spacecraft flight software (Space ROS, NASA F Prime, cFS) splits a mission into independent cooperating Linux processes communicating over pipes, sockets, and signals.

---

## 1. Why Split Flight Software into Multiple Processes?
On a spacecraft, you never put the star-tracker driver, orbital propagator, radio downlink, and telemetry logger in one giant fragile function. If a telemetry plotter crashes, the guidance computer must keep flying! Linux gives us three classic Inter-Process Communication (IPC) mechanisms:

1. **Pipes (`|`) & Named Pipes (FIFOs)**: one-way byte streams between processes.
2. **Unix Domain Sockets (`AF_UNIX`)**: fast, zero-network-overhead, bidirectional sockets represented as a file path (like `/run/user/1000/sgl-space-lab/bus.sock`). Unlike TCP/IP, data stays inside the kernel's memory!
3. **POSIX Signals (`SIGTERM`, `SIGHUP`, `SIGUSR1`)**: asynchronous kernel notifications sent to a PID to request graceful shutdown, config reload, or fault injection.

## 2. Hands-On: Command a Spacecraft From Your Terminal!
Launch a 3-pane Mission Control workspace (auto-tiled by `sgl-quadrants`):
```sh
./space-lab mission orbital
```
Now try **both** ways of sending real-time telecommands over the Unix Domain Socket:

- **Inside the Telemetry Dashboard (`CMD>` prompt):**
  ```text
  orbit burn prograde 250
  orbit hohmann 2.5
  orbit hohmann1
  ```
- **From any other terminal using the CLI:**
  ```sh
  ./space-lab send orbit burn retrograde 150
  ./space-lab send orbit integrator euler
  ```
Watch the GTK3+Cairo spacecraft in the neighboring tiled window ignite its engine the instant your packet crosses the Unix socket!

## 3. Hands-On: Black-Box Flight Recorder & Replay
While any simulator is running with `--bus`:
```sh
# Record 10 seconds of live telemetry into a gzipped .jsonl.gz flight log
./space-lab record --duration 10 --out /tmp/my_flight.jsonl.gz

# Inspect what topics & frames were recorded
./space-lab replay /tmp/my_flight.jsonl.gz --info
```
*(Note: inside `sgl-alpine`, save under `$HOME` like `~/my_flight.jsonl.gz` so it persists after the command exits!)*

## 4. Hands-On: FDIR Fault-Injection & Watchdog Drill
Run our live Linux process Watchdog lab:
```sh
./space-lab fdir
```
Watch what happens in real time:
1. A supervisor spawns a child flight worker (`NOMINAL` mode) emitting heartbeats.
2. The supervisor sends `SIGUSR1` to freeze the worker (simulating a cosmic-ray Single Event Upset).
3. Heartbeats stop -> watchdog detects the missed deadline -> sends `SIGTERM` -> restarts a fresh worker in `SAFE_MODE`!

## 5. Read the Code
- [`spacelab/bus/broker.py`](../spacelab/bus/broker.py): single-threaded `selectors` (`epoll`) event loop routing JSON + CRC-16 messages to every subscribed window.
- [`spacelab/bus/watchdog.py`](../spacelab/bus/watchdog.py): real `signal.signal()` handlers + `subprocess.Popen` supervision.
