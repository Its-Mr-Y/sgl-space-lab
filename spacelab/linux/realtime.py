"""Real-time control-loop timing & jitter laboratory.

Spacecraft guidance and attitude loops run at fixed cadences (e.g. 50 Hz - 500 Hz).
On a general-purpose Linux kernel, timer coalescing, scheduler preemption, and
CPU frequency scaling introduce timing jitter (deviation from the ideal period).
Measuring p50/p95/p99/max wake-up jitter teaches why Space Grade Linux cares so
much about determinism!
"""
from __future__ import annotations

import math
import time
from dataclasses import dataclass
from typing import List


@dataclass
class JitterStats:
    target_hz: float
    target_period_us: float
    samples: int
    mean_err_us: float
    min_err_us: float
    p50_abs_us: float
    p95_abs_us: float
    p99_abs_us: float
    max_abs_us: float
    missed_deadlines: int
    errors_us: List[float]

    def format_report(self) -> str:
        lines = [
            f"Real-Time Control Loop Jitter Report ({self.target_hz:.0f} Hz, target = {self.target_period_us:.0f} us)",
            "-" * 66,
            f"  Samples          : {self.samples}",
            f"  Mean error       : {self.mean_err_us:+.1f} us",
            f"  Median |jitter|  : {self.p50_abs_us:.1f} us",
            f"  p95    |jitter|  : {self.p95_abs_us:.1f} us",
            f"  p99    |jitter|  : {self.p99_abs_us:.1f} us",
            f"  Max    |jitter|  : {self.max_abs_us:.1f} us",
            f"  Missed deadlines : {self.missed_deadlines} (period > 1.5x target)",
        ]
        # Simple 5-bucket ASCII histogram of |jitter|
        buckets = [50, 150, 500, 1500, float("inf")]
        labels = ["  < 50 us ", "50-150 us ", "150-500us ", "0.5-1.5ms ", " > 1.5 ms "]
        counts = [0] * len(buckets)
        for e in self.errors_us:
            ae = abs(e)
            for idx, bound in enumerate(buckets):
                if ae <= bound:
                    counts[idx] += 1
                    break
        lines.append("")
        lines.append("  |Jitter| Distribution:")
        peak = max(counts) or 1
        for lbl, cnt in zip(labels, counts):
            bar_len = int(round(32 * cnt / peak))
            lines.append(f"    {lbl} | {'#' * bar_len:<32} ({cnt})")
        return "\n".join(lines)


def _percentile(sorted_vals: List[float], pct: float) -> float:
    if not sorted_vals:
        return 0.0
    idx = min(len(sorted_vals) - 1, max(0, int(math.ceil(pct / 100.0 * len(sorted_vals))) - 1))
    return sorted_vals[idx]


def measure_loop_jitter(
    target_hz: float = 100.0,
    duration_s: float = 1.5,
    work_iterations: int = 0,
) -> JitterStats:
    """Run a monotonic-clock fixed-rate loop and measure wake-up timing jitter."""
    period_ns = int(1_000_000_000 / target_hz)
    period_us = period_ns / 1000.0
    total_steps = max(5, int(target_hz * duration_s))

    errors_us: List[float] = []
    missed = 0
    next_tick = time.monotonic_ns() + period_ns

    for _ in range(total_steps):
        now = time.monotonic_ns()
        rem_ns = next_tick - now
        if rem_ns > 0:
            time.sleep(rem_ns / 1_000_000_000.0)
        actual = time.monotonic_ns()
        err_us = (actual - next_tick) / 1000.0
        errors_us.append(err_us)
        if err_us > period_us * 0.5:
            missed += 1

        # Optional synthetic flight-math workload inside each control frame
        acc = 0.0
        for k in range(work_iterations):
            acc += math.sin(k * 0.01)
        _ = acc

        next_tick += period_ns
        if actual > next_tick + period_ns:
            # Resync if we fell more than a full period behind
            next_tick = actual + period_ns

    abs_sorted = sorted(abs(e) for e in errors_us)
    return JitterStats(
        target_hz=target_hz,
        target_period_us=period_us,
        samples=len(errors_us),
        mean_err_us=sum(errors_us) / len(errors_us),
        min_err_us=min(errors_us),
        p50_abs_us=_percentile(abs_sorted, 50.0),
        p95_abs_us=_percentile(abs_sorted, 95.0),
        p99_abs_us=_percentile(abs_sorted, 99.0),
        max_abs_us=abs_sorted[-1] if abs_sorted else 0.0,
        missed_deadlines=missed,
        errors_us=errors_us,
    )
