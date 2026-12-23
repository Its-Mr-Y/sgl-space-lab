"""Black-Box Flight Data Recorder (.jsonl.gz) and time-scaled telemetry replay."""
from __future__ import annotations

import gzip
import json
import time
from datetime import datetime, timezone
from pathlib import Path
from typing import Any, Dict, Iterator, List, Optional

from spacelab.bus.client import BusClient
from spacelab.bus.protocol import get_recordings_dir, get_socket_path


class FlightRecorder:
    """Records live telemetry bus frames to compressed `.jsonl.gz` black-box logs."""

    def __init__(self, out_path: Optional[Path] = None) -> None:
        if out_path is None:
            stamp = datetime.now(timezone.utc).strftime("%Y%m%d_%H%M%S")
            out_path = get_recordings_dir() / f"flight_{stamp}.jsonl.gz"
        self.out_path = Path(out_path)
        self.out_path.parent.mkdir(parents=True, exist_ok=True)
        self._fh: Optional[gzip.GzipFile] = None
        self.frame_count = 0

    def open(self) -> None:
        self._fh = gzip.open(self.out_path, "wt", encoding="utf-8")

    def write_frame(self, msg: Dict[str, Any]) -> None:
        if self._fh is None:
            self.open()
        assert self._fh is not None
        self._fh.write(json.dumps(msg, separators=(",", ":")) + "\n")
        self.frame_count += 1

    def close(self) -> None:
        if self._fh is not None:
            self._fh.close()
            self._fh = None

    def record_from_bus(
        self,
        duration_s: float = 15.0,
        prefixes: Optional[List[str]] = None,
        socket_path: Optional[Path] = None,
    ) -> int:
        """Subscribe to the live bus for `duration_s` seconds and log every frame."""
        client = BusClient(
            source="fdr-recorder",
            subscribe_prefixes=prefixes or ["telem.", "cmd.", "fdir.", "sys."],
            socket_path=socket_path or get_socket_path(),
        )
        client.connect(timeout=1.0)
        self.open()
        t_end = time.monotonic() + duration_s
        try:
            while time.monotonic() < t_end:
                frames = client.poll(max_items=128)
                for f in frames:
                    self.write_frame(f)
                time.sleep(0.05)
        finally:
            client.close()
            self.close()
        return self.frame_count


class FlightReplay:
    """Loads a black-box recording and supports inspection or live bus playback."""

    def __init__(self, path: Path) -> None:
        self.path = Path(path)
        self.frames: List[Dict[str, Any]] = []
        self._load()

    def _load(self) -> None:
        opener = gzip.open if self.path.suffix == ".gz" else open
        with opener(self.path, "rt", encoding="utf-8") as fh:  # type: ignore[call-overload]
            for line in fh:
                line = line.strip()
                if not line:
                    continue
                try:
                    self.frames.append(json.loads(line))
                except json.JSONDecodeError:
                    continue

    def summary(self) -> Dict[str, Any]:
        if not self.frames:
            return {"file": str(self.path), "frames": 0, "duration_s": 0.0, "topics": {}}
        topics: Dict[str, int] = {}
        ts_vals = []
        for f in self.frames:
            t = str(f.get("topic", "unknown"))
            topics[t] = topics.get(t, 0) + 1
            if "ts" in f:
                ts_vals.append(float(f["ts"]))
        dur = (max(ts_vals) - min(ts_vals)) if len(ts_vals) >= 2 else 0.0
        return {
            "file": str(self.path),
            "frames": len(self.frames),
            "duration_s": round(dur, 3),
            "topics": topics,
        }

    def iter_frames(self, topic_prefix: str = "") -> Iterator[Dict[str, Any]]:
        for f in self.frames:
            if str(f.get("topic", "")).startswith(topic_prefix):
                yield f

    def replay_to_bus(
        self, speed: float = 1.0, socket_path: Optional[Path] = None
    ) -> int:
        """Re-publish recorded telemetry onto the live bus respecting original timestamps."""
        if not self.frames:
            return 0
        client = BusClient(
            source="fdr-replay",
            socket_path=socket_path or get_socket_path(),
            auto_broker=False,
        )
        client.connect(timeout=0.5)
        sent = 0
        prev_ts: Optional[float] = None
        try:
            for f in self.frames:
                ts = float(f.get("ts", 0.0))
                if prev_ts is not None and speed > 0.0 and ts > prev_ts:
                    gap = min(2.0, (ts - prev_ts) / speed)
                    if gap > 0.001:
                        time.sleep(gap)
                prev_ts = ts
                topic = str(f.get("topic", "telem.replay"))
                payload = f.get("payload", {})
                if isinstance(payload, dict):
                    if client.publish(topic, payload):
                        sent += 1
        finally:
            client.close()
        return sent
