"""Telemetry wire protocols (NDJSON + CCSDS-inspired binary frames) and shared paths.

Critical SGL / Alpine detail:
  On the Lenovo Yoga 83QR, `sgl-alpine` mounts a fresh tmpfs at `/tmp` per
  window, while bind-mounting `$XDG_RUNTIME_DIR` (`/run/user/1000`) and `$HOME`
  across every invocation. Placing the Unix domain socket in `$XDG_RUNTIME_DIR`
  (falling back to `$HOME/.cache`) allows multiple tiled windows — simulators,
  terminal dashboards, and scripts — to talk seamlessly over the same socket!
"""
from __future__ import annotations

import json
import os
import struct
import time
from dataclasses import dataclass, field
from pathlib import Path
from typing import Any, Dict, Tuple

from spacelab.core.c_bridge import crc16_ccitt

CCSDS_SYNC = 0x1ACFFC1D  # Classic CCSDS Attached Sync Marker (ASM)
CCSDS_HEADER_FMT = ">IHHH"  # sync(4), apid_flags(2), seq(2), length(2)
CCSDS_HEADER_SIZE = struct.calcsize(CCSDS_HEADER_FMT)
CCSDS_CRC_SIZE = 2


def get_runtime_dir() -> Path:
    """Return a shared, writable runtime directory safe for Unix sockets (sun_path < 108B)."""
    override = os.environ.get("SPACELAB_RUNTIME_DIR")
    if override:
        p = Path(override)
        p.mkdir(parents=True, exist_ok=True)
        return p

    candidates = []
    xdg_run = os.environ.get("XDG_RUNTIME_DIR")
    if xdg_run and os.access(xdg_run, os.W_OK):
        candidates.append(Path(xdg_run) / "sgl-space-lab")

    home_cache = Path.home() / ".cache" / "sgl-space-lab"
    if len(str(home_cache / "bus.sock")) < 96:
        candidates.append(home_cache)

    uid = os.getuid() if hasattr(os, "getuid") else 0
    candidates.append(Path(f"/tmp/sgl-space-lab-{uid}"))

    for cand in candidates:
        try:
            cand.mkdir(parents=True, exist_ok=True)
            try:
                os.chmod(cand, 0o700)
            except OSError:
                pass
            if os.access(cand, os.W_OK):
                return cand
        except OSError:
            continue

    raise RuntimeError("Could not locate a writable runtime directory for sgl-space-lab")


def get_socket_path() -> Path:
    return get_runtime_dir() / "bus.sock"


def get_recordings_dir() -> Path:
    rec = Path.home() / ".cache" / "sgl-space-lab" / "recordings"
    rec.mkdir(parents=True, exist_ok=True)
    return rec


@dataclass
class TelemetryEnvelope:
    """Human-inspectable JSON message carried over the Unix domain socket bus."""

    topic: str
    source: str
    payload: Dict[str, Any]
    seq: int = 0
    ts: float = field(default_factory=time.time)
    op: str = "pub"

    def to_wire_bytes(self) -> bytes:
        body = {
            "op": self.op,
            "topic": self.topic,
            "source": self.source,
            "seq": self.seq,
            "ts": round(self.ts, 4),
            "payload": self.payload,
        }
        raw = json.dumps(body, separators=(",", ":"), sort_keys=True).encode("utf-8")
        crc = crc16_ccitt(raw)
        body["crc"] = f"{crc:04x}"
        return (json.dumps(body, separators=(",", ":")) + "\n").encode("utf-8")

    @staticmethod
    def from_wire_bytes(line: bytes) -> Tuple[Dict[str, Any], bool]:
        """Parse an NDJSON message and verify its optional CRC-16 checksum."""
        data = json.loads(line.decode("utf-8"))
        claimed_crc = data.get("crc")
        if claimed_crc is None:
            return data, True
        check_copy = {k: v for k, v in data.items() if k != "crc"}
        raw = json.dumps(check_copy, separators=(",", ":"), sort_keys=True).encode("utf-8")
        expected = f"{crc16_ccitt(raw):04x}"
        return data, (str(claimed_crc).lower() == expected)


def pack_ccsds_frame(apid: int, seq: int, payload: bytes) -> bytes:
    """Pack a compact binary CCSDS-style telemetry frame with CRC-16-CCITT.

    Layout (big-endian / network byte order):
      [0..3]   0x1ACFFC1D  Attached Sync Marker
      [4..5]   apid        11-bit Application Process ID (0..2047)
      [6..7]   seq         14-bit packet sequence counter (0..16383)
      [8..9]   length      payload byte length (0..65535)
      [10..]   payload     raw binary telemetry payload
      [-2..]   crc16       CRC-16/CCITT-FALSE over header[4:] + payload
    """
    if not (0 <= apid <= 0x07FF):
        raise ValueError("APID must fit in 11 bits (0..2047)")
    if len(payload) > 65535:
        raise ValueError("Payload exceeds 65535 bytes")
    seq_masked = seq & 0x3FFF
    header = struct.pack(CCSDS_HEADER_FMT, CCSDS_SYNC, apid, seq_masked, len(payload))
    crc_input = header[4:] + payload
    crc = crc16_ccitt(crc_input)
    return header + payload + struct.pack(">H", crc)


def unpack_ccsds_frame(frame: bytes) -> Tuple[int, int, bytes, bool]:
    """Unpack and verify a CCSDS-style binary frame.

    Returns (apid, seq, payload, crc_valid).
    """
    if len(frame) < CCSDS_HEADER_SIZE + CCSDS_CRC_SIZE:
        raise ValueError("Frame too short")
    sync, apid, seq, length = struct.unpack(CCSDS_HEADER_FMT, frame[:CCSDS_HEADER_SIZE])
    if sync != CCSDS_SYNC:
        raise ValueError(f"Bad sync marker: 0x{sync:08X} (expected 0x{CCSDS_SYNC:08X})")
    expected_len = CCSDS_HEADER_SIZE + length + CCSDS_CRC_SIZE
    if len(frame) != expected_len:
        raise ValueError(f"Frame length mismatch: got {len(frame)}, header says {expected_len}")
    payload = frame[CCSDS_HEADER_SIZE : CCSDS_HEADER_SIZE + length]
    (received_crc,) = struct.unpack(">H", frame[-CCSDS_CRC_SIZE:])
    computed_crc = crc16_ccitt(frame[4 : CCSDS_HEADER_SIZE + length])
    return apid & 0x07FF, seq & 0x3FFF, payload, (received_crc == computed_crc)
