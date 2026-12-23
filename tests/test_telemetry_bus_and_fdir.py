"""Tests for Unix Domain Socket Telemetry Broker, CCSDS framing, FlightRecorder, and FDIR."""
import tempfile
import time
import unittest
from pathlib import Path

from spacelab.bus.broker import TelemetryBroker, is_broker_running
from spacelab.bus.client import BusClient
from spacelab.bus.protocol import pack_ccsds_frame, unpack_ccsds_frame
from spacelab.bus.recorder import FlightRecorder, FlightReplay
from spacelab.bus.watchdog import run_fdir_drill
from spacelab.core.c_bridge import crc16_ccitt


class TestTelemetryBusAndFDIR(unittest.TestCase):
    def test_crc16_and_ccsds_framing(self) -> None:
        # Standard CRC-16/CCITT-FALSE test vector: "123456789" -> 0x29B1
        self.assertEqual(crc16_ccitt(b"123456789"), 0x29B1)

        frame = pack_ccsds_frame(apid=0x105, seq=99, payload=b"SGL-TELEM-OK")
        apid, seq, payload, crc_ok = unpack_ccsds_frame(frame)
        self.assertEqual(apid, 0x105)
        self.assertEqual(seq, 99)
        self.assertEqual(payload, b"SGL-TELEM-OK")
        self.assertTrue(crc_ok)

        # Flip 1 bit -> must detect corruption
        bad = bytearray(frame)
        bad[12] ^= 0x08
        _, _, _, bad_ok = unpack_ccsds_frame(bytes(bad))
        self.assertFalse(bad_ok)

    def test_unix_socket_broker_pubsub_and_recorder(self) -> None:
        with tempfile.TemporaryDirectory(prefix="sglbus_") as td:
            sock_path = Path(td) / "bus.sock"
            broker = TelemetryBroker(socket_path=sock_path, quiet=True)
            self.assertTrue(broker.start_in_thread())
            try:
                self.assertTrue(is_broker_running(sock_path))

                sub = BusClient("test-sub", subscribe_prefixes=["telem.", "cmd."], socket_path=sock_path)
                pub = BusClient("test-pub", socket_path=sock_path)
                self.assertTrue(sub.connect(timeout=1.0))
                self.assertTrue(pub.connect(timeout=1.0))
                time.sleep(0.08)

                self.assertTrue(pub.publish("telem.orbit", {"altitude_km": 420.5}))
                self.assertTrue(pub.send_command("orbit", "burn", ["prograde", "150"]))
                # Topic outside subscription prefix should be filtered out
                self.assertTrue(pub.publish("other.noise", {"x": 1}))

                received = []
                deadline = time.monotonic() + 1.5
                while time.monotonic() < deadline and len(received) < 2:
                    received.extend(sub.poll())
                    time.sleep(0.03)

                topics = [m["topic"] for m in received]
                self.assertIn("telem.orbit", topics)
                self.assertIn("cmd.orbit", topics)
                self.assertNotIn("other.noise", topics)
                self.assertTrue(all(m.get("_crc_ok", False) for m in received))

                # Black-box flight recorder + replay round-trip
                rec_path = Path(td) / "flight.jsonl.gz"
                rec = FlightRecorder(rec_path)
                for m in received:
                    rec.write_frame(m)
                rec.close()

                rep = FlightReplay(rec_path)
                summary = rep.summary()
                self.assertEqual(summary["frames"], len(received))
                self.assertIn("telem.orbit", summary["topics"])

                sub.close()
                pub.close()
            finally:
                broker.stop()

    def test_fdir_signal_watchdog_recovery(self) -> None:
        with tempfile.TemporaryDirectory(prefix="sglfdir_") as td:
            rep = run_fdir_drill(
                timeout_s=0.45,
                heartbeat_s=0.08,
                inject_fault_after_s=0.25,
                total_duration_s=2.8,
                socket_path=Path(td) / "bus.sock",
                verbose=False,
            )
            self.assertGreaterEqual(rep.heartbeats_received, 3)
            self.assertGreaterEqual(rep.faults_detected, 1)
            self.assertGreaterEqual(rep.recoveries_completed, 1)


if __name__ == "__main__":
    unittest.main()
