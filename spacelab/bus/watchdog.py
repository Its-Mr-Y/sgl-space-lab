"""Linux POSIX Signal & FDIR (Fault Detection, Isolation, and Recovery) Watchdog Lab.

Real spacecraft run hardware/software watchdogs: if an avionics process hangs
(e.g. from a cosmic-ray Single Event Upset or infinite loop), heartbeats cease,
and the FDIR supervisor isolates the faulted process and restarts it in SAFE MODE.

Demonstrates real Linux signals:
  - SIGUSR1: inject a simulated cosmic-ray hang into the flight process
  - SIGHUP:  hot-reload flight configuration without restarting
  - SIGTERM: graceful transition to safe mode and clean shutdown
"""
from __future__ import annotations

import os
import signal
import subprocess
import sys
import time
from dataclasses import dataclass, field
from pathlib import Path
from typing import List, Optional

from spacelab.bus.client import BusClient
from spacelab.bus.protocol import get_socket_path


@dataclass
class FDIREvent:
    timestamp: float
    kind: str
    detail: str


@dataclass
class FDIRReport:
    heartbeats_received: int = 0
    faults_detected: int = 0
    recoveries_completed: int = 0
    recovery_latencies_s: List[float] = field(default_factory=list)
    events: List[FDIREvent] = field(default_factory=list)


def run_flight_worker(
    heartbeat_interval: float = 0.2,
    socket_path: Optional[Path] = None,
    mode: str = "NOMINAL",
) -> int:
    """Simulated avionics worker emitting periodic heartbeats over the bus & stdout."""
    state = {"running": True, "frozen": False, "mode": mode, "reloads": 0}

    def _on_freeze(_sig: int, _frame: object) -> None:
        state["frozen"] = True

    def _on_reload(_sig: int, _frame: object) -> None:
        state["reloads"] += 1

    def _on_term(_sig: int, _frame: object) -> None:
        state["running"] = False

    signal.signal(signal.SIGUSR1, _on_freeze)
    signal.signal(signal.SIGHUP, _on_reload)
    signal.signal(signal.SIGTERM, _on_term)

    client = BusClient(source="avionics-worker", socket_path=socket_path or get_socket_path())
    client.connect(timeout=0.3)

    seq = 0
    try:
        while state["running"]:
            if state["frozen"]:
                # Simulate a deadlocked flight task (stops heartbeating!)
                time.sleep(0.05)
                continue
            seq += 1
            payload = {
                "pid": os.getpid(),
                "seq": seq,
                "mode": state["mode"],
                "reloads": state["reloads"],
            }
            client.publish("fdir.heartbeat", payload)
            print(f"HB {os.getpid()} {seq} {state['mode']} {state['reloads']}", flush=True)
            time.sleep(heartbeat_interval)
    finally:
        client.close()
    return 0


def run_fdir_drill(
    timeout_s: float = 0.6,
    heartbeat_s: float = 0.12,
    inject_fault_after_s: float = 0.45,
    total_duration_s: float = 2.0,
    socket_path: Optional[Path] = None,
    verbose: bool = True,
) -> FDIRReport:
    """Run an end-to-end Linux process FDIR fault-injection & recovery drill.

    1. Launches the avionics worker subprocess.
    2. Verifies nominal heartbeats over stdout pipe (and bus if running).
    3. Sends SIGUSR1 to simulate a hung flight computer task.
    4. Detects missed heartbeat deadline -> kills hung worker -> restarts in SAFE_MODE!
    """
    report = FDIRReport()
    sock = socket_path or get_socket_path()

    def log(kind: str, detail: str) -> None:
        ev = FDIREvent(time.monotonic(), kind, detail)
        report.events.append(ev)
        if verbose:
            print(f"[FDIR {kind:<16}] {detail}", flush=True)

    def spawn(mode: str) -> subprocess.Popen:
        cmd = [
            sys.executable,
            "-c",
            (
                "from pathlib import Path; "
                "from spacelab.bus.watchdog import run_flight_worker; "
                f"raise SystemExit(run_flight_worker({heartbeat_s!r}, Path({str(sock)!r}), {mode!r}))"
            ),
        ]
        env = os.environ.copy()
        repo_root = str(Path(__file__).resolve().parent.parent.parent)
        env["PYTHONPATH"] = repo_root + (":" + env["PYTHONPATH"] if env.get("PYTHONPATH") else "")
        return subprocess.Popen(
            cmd,
            stdout=subprocess.PIPE,
            stderr=subprocess.DEVNULL,
            text=True,
            env=env,
        )

    proc = spawn("NOMINAL")
    log("BOOT", f"started avionics worker pid={proc.pid} mode=NOMINAL")

    import select

    start = time.monotonic()
    last_hb = start
    fault_injected = False
    fault_time = 0.0
    recovered = False

    try:
        while (time.monotonic() - start) < total_duration_s:
            now = time.monotonic()

            if not fault_injected and (now - start) >= inject_fault_after_s and report.heartbeats_received >= 2:
                fault_injected = True
                fault_time = now
                os.kill(proc.pid, signal.SIGUSR1)
                log("FAULT_INJECT", f"sent SIGUSR1 (simulated SEU hang) to pid={proc.pid}")

            if proc.stdout is not None:
                ready, _, _ = select.select([proc.stdout], [], [], 0.05)
                if ready:
                    line = proc.stdout.readline().strip()
                    if line.startswith("HB "):
                        report.heartbeats_received += 1
                        last_hb = time.monotonic()
                        if fault_injected and not recovered and "SAFE_MODE" in line:
                            recovered = True
                            report.recoveries_completed += 1
                            lat = last_hb - fault_time
                            report.recovery_latencies_s.append(lat)
                            log("RECOVERED", f"first SAFE_MODE heartbeat in {lat:.3f}s ({line})")
                            break

            if (time.monotonic() - last_hb) > timeout_s:
                report.faults_detected += 1
                log("TIMEOUT", f"no heartbeat for >{timeout_s:.2f}s -> isolating pid={proc.pid}")
                proc.terminate()
                try:
                    proc.wait(timeout=0.3)
                except subprocess.TimeoutExpired:
                    proc.kill()
                    proc.wait(timeout=0.3)
                if proc.stdout is not None:
                    proc.stdout.close()
                proc = spawn("SAFE_MODE")
                last_hb = time.monotonic()
                log("RESTART", f"respawned avionics worker pid={proc.pid} mode=SAFE_MODE")
    finally:
        if proc.poll() is None:
            proc.terminate()
            try:
                proc.wait(timeout=0.5)
            except subprocess.TimeoutExpired:
                proc.kill()
                proc.wait(timeout=0.3)
        if proc.stdout is not None:
            proc.stdout.close()
    return report
