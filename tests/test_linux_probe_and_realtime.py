"""Tests for Linux /proc & Yoga 83QR /sys probe, real-time jitter, and Braille TUI."""
import tempfile
import time
import unittest
from pathlib import Path

from spacelab.linux.realtime import measure_loop_jitter
from spacelab.linux.sysprobe import SystemProbe
from spacelab.tui import BrailleCanvas, progress_bar, render_braille_sparkline
from spacelab.tui.health_monitor import format_health_snapshot


class TestLinuxProbeAndTUI(unittest.TestCase):
    def test_live_proc_probe(self) -> None:
        probe = SystemProbe()
        time.sleep(0.05)
        snap = probe.sample()
        self.assertGreaterEqual(len(snap.cores), 1)
        self.assertGreater(snap.mem_total_mb, 0.0)
        text = format_health_snapshot(snap)
        self.assertIn("FLIGHT COMPUTER HEALTH", text)

    def test_synthetic_yoga_83qr_sysfs_probe(self) -> None:
        """Verify exact Lenovo Yoga 83QR qcom-battmgr-bat and 12-core cpufreq parsing."""
        with tempfile.TemporaryDirectory(prefix="sglyoga_") as td:
            root = Path(td)
            proc = root / "proc"
            sysfs = root / "sys"
            proc.mkdir()
            (proc / "stat").write_text(
                "cpu  100 0 50 850 0 0 0 0\n"
                + "".join(f"cpu{i} 10 0 5 85 0 0 0 0\n" for i in range(12)),
                encoding="utf-8",
            )
            (proc / "meminfo").write_text("MemTotal: 32768000 kB\nMemAvailable: 28000000 kB\n", encoding="utf-8")
            (proc / "loadavg").write_text("0.42 0.31 0.25 1/180 1234\n", encoding="utf-8")
            (proc / "uptime").write_text("7200.5 14000.0\n", encoding="utf-8")

            # Qualcomm X2E-80-100 12-core clusters (3.42 GHz & 4.03 GHz)
            for i in range(12):
                cf = sysfs / "devices" / "system" / "cpu" / f"cpu{i}" / "cpufreq"
                cf.mkdir(parents=True)
                freq = 3420000 if i < 6 else 4030000
                (cf / "scaling_cur_freq").write_text(f"{freq}\n", encoding="utf-8")
                (cf / "cpuinfo_max_freq").write_text(f"{freq}\n", encoding="utf-8")

            # Yoga 83QR battery device
            bat = sysfs / "class" / "power_supply" / "qcom-battmgr-bat"
            bat.mkdir(parents=True)
            (bat / "type").write_text("Battery\n", encoding="utf-8")
            (bat / "capacity").write_text("84\n", encoding="utf-8")
            (bat / "status").write_text("Discharging\n", encoding="utf-8")
            (bat / "power_now").write_text("7500000\n", encoding="utf-8")  # 7.5 W
            (bat / "energy_now").write_text("58800000\n", encoding="utf-8")  # 58.8 Wh
            (bat / "energy_full").write_text("70000000\n", encoding="utf-8")
            (bat / "cycle_count").write_text("12\n", encoding="utf-8")

            probe = SystemProbe(proc_root=proc, sys_root=sysfs)
            snap = probe.sample()
            self.assertEqual(len(snap.cores), 12)
            self.assertAlmostEqual(snap.cores[0].freq_mhz or 0.0, 3420.0)
            self.assertAlmostEqual(snap.cores[11].freq_mhz or 0.0, 4030.0)
            self.assertTrue(snap.battery.present)
            self.assertEqual(snap.battery.device, "qcom-battmgr-bat")
            self.assertEqual(snap.battery.capacity_pct, 84)
            self.assertAlmostEqual(snap.battery.power_watts or 0.0, 7.5)
            self.assertEqual(snap.battery.cycle_count, 12)

    def test_realtime_jitter_measurement(self) -> None:
        stats = measure_loop_jitter(target_hz=100.0, duration_s=0.25)
        self.assertGreaterEqual(stats.samples, 20)
        self.assertIn("Real-Time Control Loop Jitter Report", stats.format_report())

    def test_braille_canvas_and_sparkline(self) -> None:
        c = BrailleCanvas(10, 4)
        c.draw_circle(10, 8, 5)
        lines = c.render_lines()
        self.assertEqual(len(lines), 4)
        self.assertTrue(any(ord(ch) > 0x2800 for line in lines for ch in line))
        sp = render_braille_sparkline([1.0, 3.0, 2.0, 5.0, 4.0], 20, 3)
        self.assertEqual(len(sp), 3)
        self.assertEqual(len(progress_bar(0.5, 10)), 10)


if __name__ == "__main__":
    unittest.main()
