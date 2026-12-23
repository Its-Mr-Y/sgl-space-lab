"""Anomaly 06: Fix the ground-station CCSDS CRC-16 verification bug!

Run `./space-lab check 6` after editing this file.
"""
from spacelab.bus.protocol import CCSDS_SYNC, unpack_ccsds_frame


def verify_telemetry_frame(frame: bytes) -> bool:
    """Return True iff `frame` is a well-formed CCSDS packet with a valid CRC-16."""
    try:
        _apid, _seq, _payload, crc_valid = unpack_ccsds_frame(frame)
    except ValueError:
        return False

    # BUG: Only checks the sync marker and ignores `crc_valid`!
    _ = crc_valid
    return frame[:4] == CCSDS_SYNC.to_bytes(4, "big")
