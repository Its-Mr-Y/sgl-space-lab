"""Client library for publishing telemetry, subscribing to topics, and sending telecommands."""
from __future__ import annotations

import json
import os
import queue
import socket
import threading
import time
from pathlib import Path
from typing import Any, Dict, Iterable, List, Optional

from spacelab.bus.broker import TelemetryBroker, is_broker_running
from spacelab.bus.protocol import TelemetryEnvelope, get_runtime_dir, get_socket_path


class BusClient:
    """Thread-safe, auto-reconnecting Unix Domain Socket client for simulators & TUIs."""

    def __init__(
        self,
        source: str,
        subscribe_prefixes: Optional[Iterable[str]] = None,
        socket_path: Optional[Path] = None,
        auto_broker: bool = False,
    ) -> None:
        self.source = source
        self.socket_path = socket_path or get_socket_path()
        self.prefixes: Optional[List[str]] = (
            list(subscribe_prefixes) if subscribe_prefixes is not None else None
        )
        self._sock: Optional[socket.socket] = None
        self._lock = threading.Lock()
        self._inbox: "queue.Queue[Dict[str, Any]]" = queue.Queue(maxsize=512)
        self._seq = 0
        self._stop_evt = threading.Event()
        self._reader_thread: Optional[threading.Thread] = None
        self._local_broker: Optional[TelemetryBroker] = None
        self._last_reconnect_try = 0.0

        if auto_broker and not is_broker_running(self.socket_path):
            broker = TelemetryBroker(socket_path=self.socket_path, quiet=True)
            if broker.start_in_thread():
                self._local_broker = broker

    @property
    def connected(self) -> bool:
        return self._sock is not None

    def connect(self, timeout: float = 0.5) -> bool:
        """Connect to the broker and optionally start background reader for subscriptions."""
        with self._lock:
            if self._sock is not None:
                return True
            if not self.socket_path.exists():
                return False
            s = socket.socket(socket.AF_UNIX, socket.SOCK_STREAM)
            s.settimeout(timeout)
            try:
                s.connect(str(self.socket_path))
            except OSError:
                s.close()
                return False
            s.settimeout(0.25)
            self._sock = s
            if self.prefixes is not None:
                sub_msg = json.dumps(
                    {"op": "sub", "prefixes": self.prefixes, "name": self.source}
                ).encode("utf-8") + b"\n"
                try:
                    self._sock.sendall(sub_msg)
                except OSError:
                    self._close_locked()
                    return False

        if self.prefixes is not None and (
            self._reader_thread is None or not self._reader_thread.is_alive()
        ):
            self._stop_evt.clear()
            self._reader_thread = threading.Thread(target=self._reader_loop, daemon=True)
            self._reader_thread.start()
        return True

    def _close_locked(self) -> None:
        if self._sock is not None:
            try:
                self._sock.close()
            except OSError:
                pass
            self._sock = None

    def _reader_loop(self) -> None:
        buf = bytearray()
        while not self._stop_evt.is_set():
            sock = self._sock
            if sock is None:
                time.sleep(0.2)
                continue
            try:
                chunk = sock.recv(4096)
            except socket.timeout:
                continue
            except OSError:
                with self._lock:
                    self._close_locked()
                continue
            if not chunk:
                with self._lock:
                    self._close_locked()
                continue
            buf.extend(chunk)
            while True:
                nl = buf.find(b"\n")
                if nl < 0:
                    break
                line = bytes(buf[:nl])
                del buf[: nl + 1]
                try:
                    msg, crc_ok = TelemetryEnvelope.from_wire_bytes(line)
                    msg["_crc_ok"] = crc_ok
                    if msg.get("op") == "pub":
                        try:
                            self._inbox.put_nowait(msg)
                        except queue.Full:
                            try:
                                self._inbox.get_nowait()
                                self._inbox.put_nowait(msg)
                            except queue.Empty:
                                pass
                except Exception:
                    continue

    def publish(self, topic: str, payload: Dict[str, Any]) -> bool:
        """Publish a telemetry or command frame to the bus (auto-reconnects lazily)."""
        now = time.monotonic()
        if self._sock is None:
            if now - self._last_reconnect_try < 1.0:
                return False
            self._last_reconnect_try = now
            if not self.connect(timeout=0.15):
                return False

        self._seq += 1
        env = TelemetryEnvelope(topic=topic, source=self.source, payload=payload, seq=self._seq)
        wire = env.to_wire_bytes()
        with self._lock:
            if self._sock is None:
                return False
            try:
                self._sock.sendall(wire)
                return True
            except OSError:
                self._close_locked()
                return False

    def send_command(self, target: str, command: str, args: Optional[List[str]] = None) -> bool:
        """Send a flight telecommand to topic `cmd.<target>` (e.g. `burn prograde 150`)."""
        return self.publish(
            f"cmd.{target}",
            {"command": command, "args": args or [], "raw": " ".join([command, *(args or [])])},
        )

    def poll(self, max_items: int = 64) -> List[Dict[str, Any]]:
        """Non-blocking drain of received subscribed messages (ideal for GTK/curses loops)."""
        if self._sock is None and (time.monotonic() - self._last_reconnect_try) >= 1.5:
            self._last_reconnect_try = time.monotonic()
            self.connect(timeout=0.1)
        items: List[Dict[str, Any]] = []
        for _ in range(max_items):
            try:
                items.append(self._inbox.get_nowait())
            except queue.Empty:
                break
        return items

    def close(self) -> None:
        self._stop_evt.set()
        with self._lock:
            self._close_locked()
        if self._reader_thread is not None:
            self._reader_thread.join(timeout=0.6)
        if self._local_broker is not None:
            self._local_broker.stop()
            self._local_broker = None


def create_telemetry_fifo(name: str = "telem.fifo") -> Path:
    """Create a POSIX named pipe (FIFO) in the shared runtime dir for Lab 02 IPC drills."""
    fifo_path = get_runtime_dir() / name
    if fifo_path.exists():
        fifo_path.unlink()
    os.mkfifo(fifo_path, 0o600)
    return fifo_path
