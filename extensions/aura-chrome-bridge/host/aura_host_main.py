"""AURA Chrome Bridge — native messaging host.

Spawned by Chrome when the AURA Chrome Bridge extension opens its native port.
Two legs:

* stdin/stdout — native-messaging framing to the extension service worker
  (commands out via stdout, replies in via stdin, 4-byte LE length header).
* 127.0.0.1:8766 — loopback HTTP endpoint for the AURA daemon
  (GET /health, POST /command). Token-gated so only the local daemon can drive
  the bridge; bound to loopback only.

The host exits when Chrome closes the port (stdin EOF), which makes the daemon
health check fail -> AURA falls back to the automation profile / visual loop.
"""
from __future__ import annotations

import http.server
import json
import os
import queue
import struct
import sys
import threading
import time
from pathlib import Path

HOST = "127.0.0.1"
PORT = int(os.environ.get("AURA_BRIDGE_PORT", "8766"))
TOKEN = os.environ.get("AURA_BRIDGE_TOKEN", "aura-local-dev")
MAX_MSG = 8 * 1024 * 1024  # 8 MB native-message cap

# ------------------------------------------------------------------ framing
def _encode(payload: dict) -> bytes:
    data = json.dumps(payload, ensure_ascii=False).encode("utf-8")
    return struct.pack("<I", len(data)) + data


def _read(stream) -> dict | None:
    header = stream.read(4)
    if not header or len(header) < 4:
        return None
    (length,) = struct.unpack("<I", header)
    if length > MAX_MSG:
        raise ValueError("oversized native message")
    body = stream.read(length)
    if len(body) < length:
        return None
    return json.loads(body.decode("utf-8", errors="replace"))


# ------------------------------------------------------------------ state
_out_lock = threading.Lock()
_next_seq = [0]
_pending: dict[int, "queue.Queue"] = {}
_stop = threading.Event()
_stdin_open = True


def _send_to_extension(payload: dict) -> None:
    with _out_lock:
        sys.stdout.buffer.write(_encode(payload))
        sys.stdout.buffer.flush()


def _send_command(action: str, params: dict, timeout: float) -> dict:
    """Send one command to the extension and wait for the matching reply."""
    with _out_lock:
        _next_seq[0] += 1
        seq = _next_seq[0]
        q: queue.Queue = queue.Queue(maxsize=1)
        _pending[seq] = q
        _send_to_extension({"seq": seq, "action": action, "params": params})
    try:
        item = q.get(timeout=timeout)
    except queue.Empty:
        raise TimeoutError(f"chrome bridge timed out waiting for {action!r}") from None
    finally:
        _pending.pop(seq, None)
    if isinstance(item, BaseException):
        raise item
    if not item.get("ok"):
        raise RuntimeError(str(item.get("error") or "chrome bridge action failed"))
    return item.get("data")


def _stdin_reader() -> None:
    """Consume extension replies and resolve pending command queues."""
    global _stdin_open
    try:
        while not _stop.is_set():
            try:
                msg = _read(sys.stdin.buffer)
            except Exception as exc:  # noqa: BLE001
                msg = {"ok": False, "error": f"host read error: {exc}"}
                seq = None
                _notify(seq, exc)
                break
            if msg is None:
                break
            seq = msg.get("seq")
            if seq is not None:
                _notify(seq, msg)
    finally:
        _stdin_open = False
        _stop.set()


def _notify(seq, value) -> None:
    if seq is None or seq not in _pending:
        return
    try:
        _pending[seq].put_nowait(value)
    except queue.Full:
        pass


# ------------------------------------------------------------------ http
class _Handler(http.server.BaseHTTPRequestHandler):
    protocol_version = "HTTP/1.1"

    def log_message(self, *args):  # silence default logging
        pass

    def _send_json(self, code: int, obj: dict) -> None:
        body = json.dumps(obj, ensure_ascii=False).encode("utf-8")
        self.send_response(code)
        self.send_header("Content-Type", "application/json")
        self.send_header("Content-Length", str(len(body)))
        self.end_headers()
        self.wfile.write(body)

    def do_GET(self):  # noqa: N802
        if self.path.split("?")[0] == "/health":
            self._send_json(200, {
                "ok": True,
                "pid": os.getpid(),
                "connected": _stdin_open,
                "host": HOST,
                "port": PORT,
            })
            return
        self._send_json(404, {"ok": False, "error": "not found"})

    def do_POST(self):  # noqa: N802
        if self.path.split("?")[0] != "/command":
            self._send_json(404, {"ok": False, "error": "not found"})
            return
        if not _stdin_open:
            self._send_json(503, {"ok": False, "error": "chrome bridge disconnected"})
            return
        token = self.headers.get("X-Aura-Token", "")
        if token != TOKEN:
            self._send_json(401, {"ok": False, "error": "invalid bridge token"})
            return
        try:
            length = int(self.headers.get("Content-Length", "0"))
            body = json.loads(self.rfile.read(length).decode("utf-8", errors="replace"))
        except Exception as exc:  # noqa: BLE001
            self._send_json(400, {"ok": False, "error": f"bad request: {exc}"})
            return
        action = body.get("action")
        params = body.get("params") or {}
        timeout = float(body.get("timeout", 30))
        try:
            data = _send_command(action, params, timeout)
        except TimeoutError as exc:
            self._send_json(504, {"ok": False, "error": str(exc)})
            return
        except Exception as exc:  # noqa: BLE001
            self._send_json(500, {"ok": False, "error": str(exc)})
            return
        self._send_json(200, {"ok": True, "data": data})


def main() -> int:
    server = http.server.ThreadingHTTPServer((HOST, PORT), _Handler)
    print(f"[aura-bridge-host] pid={os.getpid()} listening http://{HOST}:{PORT}", flush=True)
    reader = threading.Thread(target=_stdin_reader, name="aura-bridge-stdin", daemon=True)
    reader.start()
    try:
        server.serve_forever(poll_interval=0.2)
    except KeyboardInterrupt:
        pass
    finally:
        _stop.set()
        server.server_close()
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
