"""Event-driven Unix Domain Socket telemetry pub/sub broker (Space ROS / F Prime inspired).

Architecture note (great Linux systems study!):
  Instead of spawning one thread per client, this broker uses Python's
  `selectors` module (wrapping Linux `epoll`!) to multiplex dozens of
  publishers, subscribers, simulators, and terminal consoles inside a single
  low-CPU event loop.
"""
from __future__ import annotations

import json
import os
import selectors
import signal
import socket
import threading
import time
from dataclasses import dataclass, field
from pathlib import Path
from typing import Dict, List, Optional, Tuple

from spacelab.bus.protocol import get_socket_path


@dataclass
class _ClientConn:
    sock: socket.socket
    recv_buf: bytearray = field(default_factory=bytearray)
    send_buf: bytearray = field(default_factory=bytearray)
    prefixes: Tuple[str, ...] = ("",)  # empty prefix matches every topic
    is_subscriber: bool = False
    name: str = "anon"


def is_broker_running(socket_path: Optional[Path] = None, timeout: float = 0.25) -> bool:
    """Return True if a live TelemetryBroker responds to ping on socket_path."""
    path = socket_path or get_socket_path()
    if not path.exists():
        return False
    s = socket.socket(socket.AF_UNIX, socket.SOCK_STREAM)
    s.settimeout(timeout)
    try:
        s.connect(str(path))
        s.sendall(b'{"op":"ping"}\n')
        resp = s.recv(1024)
        return b"pong" in resp
    except OSError:
        return False
    finally:
        s.close()


class TelemetryBroker:
    """Single-process epoll/select Unix Domain Socket pub/sub broker."""

    def __init__(self, socket_path: Optional[Path] = None, quiet: bool = False) -> None:
        self.socket_path = socket_path or get_socket_path()
        self.quiet = quiet
        self.sel = selectors.DefaultSelector()
        self.server_sock: Optional[socket.socket] = None
        self.clients: Dict[int, _ClientConn] = {}
        self.running = False
        self.messages_routed = 0
        self.started_at = 0.0
        self._thread: Optional[threading.Thread] = None

    def _log(self, msg: str) -> None:
        if not self.quiet:
            print(f"[bus] {msg}", flush=True)

    def bind(self) -> bool:
        """Bind the Unix socket. Returns False if another live broker already owns it."""
        if is_broker_running(self.socket_path):
            self._log(f"broker already running at {self.socket_path}")
            return False

        self.socket_path.parent.mkdir(parents=True, exist_ok=True)
        if self.socket_path.exists():
            try:
                self.socket_path.unlink()
            except OSError:
                pass

        srv = socket.socket(socket.AF_UNIX, socket.SOCK_STREAM)
        srv.bind(str(self.socket_path))
        try:
            os.chmod(self.socket_path, 0o600)
        except OSError:
            pass
        srv.listen(32)
        srv.setblocking(False)
        self.server_sock = srv
        self.sel.register(srv, selectors.EVENT_READ, data=None)
        self.started_at = time.time()
        self._log(f"listening on {self.socket_path}")
        return True

    def _accept(self) -> None:
        assert self.server_sock is not None
        try:
            conn, _ = self.server_sock.accept()
        except OSError:
            return
        conn.setblocking(False)
        cc = _ClientConn(sock=conn)
        self.clients[conn.fileno()] = cc
        self.sel.register(conn, selectors.EVENT_READ, data=cc)

    def _drop(self, cc: _ClientConn) -> None:
        fd = cc.sock.fileno()
        try:
            self.sel.unregister(cc.sock)
        except Exception:
            pass
        self.clients.pop(fd, None)
        try:
            cc.sock.close()
        except OSError:
            pass

    def _queue_send(self, cc: _ClientConn, data: bytes) -> None:
        # Cap per-slow-subscriber buffer at 256 KiB so a stalled reader can't OOM the broker
        if len(cc.send_buf) > 262_144:
            return
        cc.send_buf.extend(data)
        try:
            self.sel.modify(cc.sock, selectors.EVENT_READ | selectors.EVENT_WRITE, data=cc)
        except Exception:
            pass

    def _handle_line(self, cc: _ClientConn, raw_line: bytes) -> None:
        if not raw_line.strip():
            return
        try:
            msg = json.loads(raw_line.decode("utf-8"))
        except (UnicodeDecodeError, json.JSONDecodeError):
            return

        op = msg.get("op", "pub")
        if op == "ping":
            reply = json.dumps(
                {
                    "op": "pong",
                    "clients": len(self.clients),
                    "messages": self.messages_routed,
                    "uptime_s": round(time.time() - self.started_at, 2),
                }
            ).encode("utf-8") + b"\n"
            self._queue_send(cc, reply)
            return

        if op == "sub":
            prefixes = msg.get("prefixes")
            if isinstance(prefixes, list) and prefixes:
                cc.prefixes = tuple(str(p) for p in prefixes)
            else:
                cc.prefixes = ("",)
            cc.is_subscriber = True
            cc.name = str(msg.get("name", cc.name))
            ack = json.dumps({"op": "sub_ack", "prefixes": list(cc.prefixes)}).encode("utf-8") + b"\n"
            self._queue_send(cc, ack)
            return

        if op == "pub":
            topic = str(msg.get("topic", ""))
            self.messages_routed += 1
            wire = raw_line if raw_line.endswith(b"\n") else raw_line + b"\n"
            for peer in list(self.clients.values()):
                if not peer.is_subscriber or peer is cc:
                    continue
                if any(topic.startswith(pref) for pref in peer.prefixes):
                    self._queue_send(peer, wire)

    def _service_client(self, cc: _ClientConn, mask: int) -> None:
        if mask & selectors.EVENT_READ:
            try:
                chunk = cc.sock.recv(8192)
            except BlockingIOError:
                chunk = b""
            except OSError:
                self._drop(cc)
                return
            if not chunk and (mask & selectors.EVENT_READ):
                self._drop(cc)
                return
            cc.recv_buf.extend(chunk)
            while True:
                nl = cc.recv_buf.find(b"\n")
                if nl < 0:
                    break
                line = bytes(cc.recv_buf[:nl])
                del cc.recv_buf[: nl + 1]
                self._handle_line(cc, line)

        if (mask & selectors.EVENT_WRITE) and cc.sock.fileno() in self.clients:
            if cc.send_buf:
                try:
                    sent = cc.sock.send(cc.send_buf)
                    del cc.send_buf[:sent]
                except BlockingIOError:
                    pass
                except OSError:
                    self._drop(cc)
                    return
            if not cc.send_buf and cc.sock.fileno() in self.clients:
                try:
                    self.sel.modify(cc.sock, selectors.EVENT_READ, data=cc)
                except Exception:
                    pass

    def serve_forever(self, install_signals: bool = True) -> None:
        if self.server_sock is None:
            if not self.bind():
                return

        self.running = True
        if install_signals and threading.current_thread() is threading.main_thread():
            def _stop(_signum: int, _frame: object) -> None:
                self.running = False

            signal.signal(signal.SIGINT, _stop)
            signal.signal(signal.SIGTERM, _stop)

        try:
            while self.running:
                events = self.sel.select(timeout=0.1)
                for key, mask in events:
                    if key.data is None:
                        self._accept()
                    else:
                        self._service_client(key.data, mask)
        finally:
            self.close()

    def start_in_thread(self) -> bool:
        """Start the broker in a background daemon thread (returns True if started)."""
        if not self.bind():
            return False
        self._thread = threading.Thread(
            target=self.serve_forever, kwargs={"install_signals": False}, daemon=True
        )
        self._thread.start()
        return True

    def stop(self) -> None:
        self.running = False
        if self._thread is not None:
            self._thread.join(timeout=1.5)
            self._thread = None

    def close(self) -> None:
        self.running = False
        for cc in list(self.clients.values()):
            self._drop(cc)
        if self.server_sock is not None:
            try:
                self.sel.unregister(self.server_sock)
            except Exception:
                pass
            try:
                self.server_sock.close()
            except OSError:
                pass
            self.server_sock = None
        try:
            self.sel.close()
        except Exception:
            pass
        if self.socket_path.exists():
            try:
                self.socket_path.unlink()
            except OSError:
                pass
        self._log("shutdown complete")
