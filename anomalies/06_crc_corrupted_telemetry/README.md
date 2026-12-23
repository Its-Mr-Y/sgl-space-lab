# Anomaly 06: Corrupted CCSDS Telemetry Frame

## Incident Report
A noisy deep-space radio downlink flipped a single bit inside a binary CCSDS
telemetry packet, and our ground-station receiver **accepted** the corrupted frame!

## Your Mission
Open `anomalies/06_crc_corrupted_telemetry/mission.py` and inspect `verify_telemetry_frame(frame)`:
- Currently it only checks the 4-byte sync marker and ignores the CRC-16-CCITT validity flag!
- Use `unpack_ccsds_frame(frame)` from `spacelab.bus.protocol` and return `True` **only** when the frame unpacks cleanly AND `crc_valid` is `True`!

Verify with:
```sh
./space-lab check 6
```
