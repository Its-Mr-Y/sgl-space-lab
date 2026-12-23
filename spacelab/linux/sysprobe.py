"""Linux /proc and /sys hardware telemetry probe tailored to the Lenovo Yoga 83QR.

Reads pure Linux kernel virtual filesystems with zero external commands:
  - /proc/stat        -> total & per-core CPU utilization
  - /proc/meminfo     -> RAM usage
  - /proc/loadavg     -> 1m / 5m / 15m scheduler load averages
  - /proc/uptime      -> system uptime
  - /sys/devices/system/cpu/cpu*/cpufreq/ -> Qualcomm X2E-80-100 cluster frequencies
  - /sys/class/power_supply/qcom-battmgr-bat (or any BAT*) -> battery %, watts, thermal
  - /sys/class/thermal/thermal_zone* -> SoC & board temperatures
"""
from __future__ import annotations

import os
import platform
from dataclasses import dataclass, field
from pathlib import Path
from typing import Dict, List, Optional, Tuple


@dataclass
class BatteryInfo:
    device: str = "none"
    present: bool = False
    capacity_pct: Optional[int] = None
    status: str = "Unknown"
    power_watts: Optional[float] = None
    energy_wh: Optional[float] = None
    energy_full_wh: Optional[float] = None
    remaining_min: Optional[int] = None
    temp_c: Optional[float] = None
    cycle_count: Optional[int] = None


@dataclass
class CoreMetrics:
    cpu_id: int
    usage_pct: float = 0.0
    freq_mhz: Optional[float] = None
    max_freq_mhz: Optional[float] = None


@dataclass
class SystemSnapshot:
    hostname: str
    kernel: str
    arch: str
    environment: str
    uptime_s: float
    load_avg: Tuple[float, float, float]
    cpu_total_pct: float
    cores: List[CoreMetrics]
    mem_total_mb: float
    mem_used_mb: float
    mem_avail_mb: float
    battery: BatteryInfo
    thermals_c: Dict[str, float] = field(default_factory=dict)

    @property
    def mem_pct(self) -> float:
        return (self.mem_used_mb / self.mem_total_mb * 100.0) if self.mem_total_mb > 0 else 0.0

    def to_telemetry_dict(self) -> dict:
        return {
            "hostname": self.hostname,
            "arch": self.arch,
            "cpu_total_pct": round(self.cpu_total_pct, 1),
            "mem_pct": round(self.mem_pct, 1),
            "load_1m": self.load_avg[0],
            "battery_pct": self.battery.capacity_pct,
            "battery_watts": round(self.battery.power_watts, 2) if self.battery.power_watts is not None else None,
            "battery_status": self.battery.status,
            "max_core_mhz": max((c.freq_mhz or 0.0 for c in self.cores), default=0.0),
            "core_count": len(self.cores),
        }


def _read_text(path: Path) -> str:
    try:
        return path.read_text(encoding="utf-8", errors="replace").strip()
    except OSError:
        return ""


def _read_int(path: Path) -> Optional[int]:
    txt = _read_text(path)
    if not txt:
        return None
    try:
        return int(txt)
    except ValueError:
        return None


class SystemProbe:
    """Stateful Linux /proc and /sys reader (tracks /proc/stat deltas between samples)."""

    def __init__(self, proc_root: Path = Path("/proc"), sys_root: Path = Path("/sys")) -> None:
        self.proc_root = proc_root
        self.sys_root = sys_root
        self._prev_cpu: Dict[str, Tuple[int, int]] = {}
        # Prime baseline deltas
        self._read_cpu_usages()

    def _read_cpu_usages(self) -> Tuple[float, Dict[int, float]]:
        stat_txt = _read_text(self.proc_root / "stat")
        total_pct = 0.0
        per_core: Dict[int, float] = {}
        for line in stat_txt.splitlines():
            if not line.startswith("cpu"):
                continue
            parts = line.split()
            key = parts[0]
            nums = [int(x) for x in parts[1:] if x.isdigit()]
            if len(nums) < 4:
                continue
            idle = nums[3] + (nums[4] if len(nums) > 4 else 0)
            total = sum(nums)
            prev = self._prev_cpu.get(key)
            self._prev_cpu[key] = (total, idle)
            if prev is not None:
                dt_tot = total - prev[0]
                dt_idle = idle - prev[1]
                pct = max(0.0, min(100.0, (1.0 - dt_idle / dt_tot) * 100.0)) if dt_tot > 0 else 0.0
            else:
                pct = 0.0
            if key == "cpu":
                total_pct = pct
            elif key[3:].isdigit():
                per_core[int(key[3:])] = pct
        return total_pct, per_core

    def _read_meminfo(self) -> Tuple[float, float, float]:
        txt = _read_text(self.proc_root / "meminfo")
        vals: Dict[str, int] = {}
        for line in txt.splitlines():
            parts = line.split()
            if len(parts) >= 2 and parts[0].endswith(":") and parts[1].isdigit():
                vals[parts[0][:-1]] = int(parts[1])  # KiB
        total_kb = vals.get("MemTotal", 0)
        avail_kb = vals.get("MemAvailable", vals.get("MemFree", 0))
        used_kb = max(0, total_kb - avail_kb)
        return total_kb / 1024.0, used_kb / 1024.0, avail_kb / 1024.0

    def _read_loadavg(self) -> Tuple[float, float, float]:
        parts = _read_text(self.proc_root / "loadavg").split()
        if len(parts) >= 3:
            try:
                return (float(parts[0]), float(parts[1]), float(parts[2]))
            except ValueError:
                pass
        return (0.0, 0.0, 0.0)

    def _read_uptime(self) -> float:
        parts = _read_text(self.proc_root / "uptime").split()
        if parts:
            try:
                return float(parts[0])
            except ValueError:
                pass
        return 0.0

    def _read_battery(self) -> BatteryInfo:
        ps_dir = self.sys_root / "class" / "power_supply"
        if not ps_dir.exists():
            return BatteryInfo()

        # Prefer Lenovo Yoga 83QR Qualcomm battmgr device first, then any Battery type
        candidates: List[Path] = []
        qcom = ps_dir / "qcom-battmgr-bat"
        if qcom.exists():
            candidates.append(qcom)
        for entry in sorted(ps_dir.iterdir()):
            if entry != qcom and _read_text(entry / "type").lower() == "battery":
                candidates.append(entry)

        if not candidates:
            return BatteryInfo()

        dev = candidates[0]
        cap = _read_int(dev / "capacity")
        status = _read_text(dev / "status") or "Unknown"
        power_uw = _read_int(dev / "power_now")
        energy_uwh = _read_int(dev / "energy_now")
        full_uwh = _read_int(dev / "energy_full")
        temp_deci = _read_int(dev / "temp")
        cycles = _read_int(dev / "cycle_count")

        # Fallback: compute power from voltage_now * current_now (microvolts * microamps)
        if power_uw is None:
            v_uv = _read_int(dev / "voltage_now")
            i_ua = _read_int(dev / "current_now")
            if v_uv is not None and i_ua is not None:
                power_uw = abs(v_uv * i_ua) // 1_000_000

        watts = abs(power_uw) / 1e6 if power_uw is not None else None
        e_wh = energy_uwh / 1e6 if energy_uwh is not None else None
        full_wh = full_uwh / 1e6 if full_uwh is not None else None
        rem_min: Optional[int] = None
        if watts and watts > 0.05 and e_wh is not None and full_wh is not None:
            left_wh = (full_wh - e_wh) if status == "Charging" else e_wh
            rem_min = int(max(0.0, left_wh / watts) * 60.0)

        return BatteryInfo(
            device=dev.name,
            present=True,
            capacity_pct=cap,
            status=status,
            power_watts=watts,
            energy_wh=e_wh,
            energy_full_wh=full_wh,
            remaining_min=rem_min,
            temp_c=(temp_deci / 10.0) if temp_deci is not None else None,
            cycle_count=cycles,
        )

    def _read_thermals(self) -> Dict[str, float]:
        t_dir = self.sys_root / "class" / "thermal"
        out: Dict[str, float] = {}
        if not t_dir.exists():
            return out
        for zone in sorted(t_dir.glob("thermal_zone*")):
            milli = _read_int(zone / "temp")
            if milli is None or milli <= -100_000 or milli > 200_000:
                continue
            label = _read_text(zone / "type") or zone.name
            out[label] = milli / 1000.0
            if len(out) >= 8:
                break
        return out

    def sample(self) -> SystemSnapshot:
        total_pct, per_core = self._read_cpu_usages()
        cpu_count = len(per_core) if per_core else (os.cpu_count() or 1)
        cores: List[CoreMetrics] = []
        cpu_base = self.sys_root / "devices" / "system" / "cpu"
        for cid in range(cpu_count):
            cur_khz = _read_int(cpu_base / f"cpu{cid}" / "cpufreq" / "scaling_cur_freq")
            max_khz = _read_int(cpu_base / f"cpu{cid}" / "cpufreq" / "cpuinfo_max_freq")
            cores.append(
                CoreMetrics(
                    cpu_id=cid,
                    usage_pct=per_core.get(cid, 0.0),
                    freq_mhz=(cur_khz / 1000.0) if cur_khz is not None else None,
                    max_freq_mhz=(max_khz / 1000.0) if max_khz is not None else None,
                )
            )

        mem_tot, mem_used, mem_avail = self._read_meminfo()
        alpine = _read_text(Path("/etc/alpine-release"))
        env_label = f"SGL / Alpine {alpine}" if alpine else platform.system()

        return SystemSnapshot(
            hostname=platform.node() or "sgl-node",
            kernel=platform.release(),
            arch=platform.machine(),
            environment=env_label,
            uptime_s=self._read_uptime(),
            load_avg=self._read_loadavg(),
            cpu_total_pct=total_pct,
            cores=cores,
            mem_total_mb=mem_tot,
            mem_used_mb=mem_used,
            mem_avail_mb=mem_avail,
            battery=self._read_battery(),
            thermals_c=self._read_thermals(),
        )
