"""
PineaCam (MaixCAM2) HTTP/MJPEG Video Bridge for LocalAiServer / Unity 6.

Connects to PineaCam over SSH (paramiko), runs an ephemeral in-memory MaixPy
capture loop without modifying files under /maixapp/modelbest/, manages the
/maixapp/modelbest/run/busy lock file, and guarantees cam.close() on exit.

PC-side HTTP server (default http://127.0.0.1:8768):
  - GET /health     JSON status with CORS enabled
  - GET /frame.jpg  Latest raw JPEG bytes (503 if not ready)
  - GET /mjpeg      multipart/x-mixed-replace live stream
  - GET /preview    Lightweight HTML live preview page
"""

from __future__ import annotations

import argparse
import base64
from collections import deque
import io
import json
import os
import signal
import sys
import threading
import time
from http import HTTPStatus
from http.server import BaseHTTPRequestHandler, ThreadingHTTPServer
from typing import Any, Deque, Dict, List, Optional, Tuple
from urllib.parse import urlparse

try:
    from PIL import Image
except ImportError:  # pragma: no cover
    Image = None  # type: ignore[assignment]

try:
    import paramiko
except ImportError:  # pragma: no cover
    paramiko = None  # type: ignore[assignment]


DEFAULT_HOST = "10.6.178.1"
DEFAULT_FALLBACK_HOST = "10.6.179.1"
DEFAULT_USER = "root"
# Factory default password documented in pineacam-docs/docs/04-board-dev;
# override with PINEACAM_PASSWORD env var or --password CLI flag.
DEFAULT_PASSWORD = "sipeed"
DEFAULT_LISTEN_HOST = "127.0.0.1"
DEFAULT_LISTEN_PORT = 8768
DEFAULT_WIDTH = 640
DEFAULT_HEIGHT = 480
DEFAULT_QUALITY = 75
DEFAULT_BUSY_PATH = "/maixapp/modelbest/run/busy"
FRAME_PREFIX = "FRAME "
READY_MARKER = "READY"
CLOSED_MARKER = "CLOSED"


def validate_jpeg(data: bytes) -> Tuple[bool, int, int, str]:
    """Validate JPEG SOI/EOI markers and extract image dimensions."""
    if not data or len(data) < 4:
        return False, 0, 0, "JPEG payload is empty or too short"
    if not data.startswith(b"\xff\xd8"):
        return False, 0, 0, "Missing JPEG SOI header (0xFFD8)"
    if not data.endswith(b"\xff\xd9"):
        return False, 0, 0, "Missing JPEG EOI footer (0xFFD9)"

    width = 0
    height = 0
    if Image is not None:
        try:
            with Image.open(io.BytesIO(data)) as img:
                img.load()
                width, height = img.size
        except Exception as exc:
            return False, 0, 0, f"PIL failed to decode JPEG: {exc}"
    else:
        width, height = _parse_jpeg_dimensions_fallback(data)

    return True, width, height, "ok"


def _parse_jpeg_dimensions_fallback(data: bytes) -> Tuple[int, int]:
    """Minimal JPEG SOF parser used only if Pillow is unavailable."""
    idx = 2
    n = len(data)
    while idx + 4 < n:
        if data[idx] != 0xFF:
            idx += 1
            continue
        while idx < n and data[idx] == 0xFF:
            idx += 1
        if idx >= n:
            break
        marker = data[idx]
        idx += 1
        if marker in (0xD8, 0xD9, 0x01) or (0xD0 <= marker <= 0xD7):
            continue
        if idx + 2 > n:
            break
        seg_len = int.from_bytes(data[idx : idx + 2], "big")
        if seg_len < 2 or idx + seg_len > n:
            break
        if marker in (0xC0, 0xC1, 0xC2, 0xC3) and seg_len >= 7:
            height = int.from_bytes(data[idx + 3 : idx + 5], "big")
            width = int.from_bytes(data[idx + 5 : idx + 7], "big")
            return width, height
        idx += seg_len
    return 0, 0


def parse_frame_line(line: str) -> Optional[bytes]:
    """Parse a board stdout line; return JPEG bytes for FRAME lines or None."""
    stripped = line.strip()
    if stripped == FRAME_PREFIX.strip():
        raise ValueError("Empty FRAME base64 payload")
    if not stripped.startswith(FRAME_PREFIX):
        return None
    payload = stripped[len(FRAME_PREFIX) :].strip()
    if not payload:
        raise ValueError("Empty FRAME base64 payload")
    try:
        raw = base64.b64decode(payload, validate=True)
    except Exception as exc:
        raise ValueError(f"Invalid base64 in FRAME line: {exc}") from exc
    ok, _, _, reason = validate_jpeg(raw)
    if not ok:
        raise ValueError(reason)
    return raw


def build_remote_script(
    width: int = DEFAULT_WIDTH,
    height: int = DEFAULT_HEIGHT,
    quality: int = DEFAULT_QUALITY,
    busy_path: str = DEFAULT_BUSY_PATH,
    max_frames: int = 0,
) -> str:
    """Build ephemeral Python script executed on the board via python3 -u -c."""
    return (
        "import base64, os, select, signal, sys\n"
        f"BUSY_PATH = {busy_path!r}\n"
        f"WIDTH = {int(width)}\n"
        f"HEIGHT = {int(height)}\n"
        f"QUALITY = {int(quality)}\n"
        f"MAX_FRAMES = {int(max_frames)}\n"
        "stop = False\n"
        "def _on_sig(signum, frame):\n"
        "    global stop\n"
        "    stop = True\n"
        "signal.signal(signal.SIGINT, _on_sig)\n"
        "signal.signal(signal.SIGTERM, _on_sig)\n"
        "busy_written = False\n"
        "my_pid = str(os.getpid())\n"
        "cam = None\n"
        "try:\n"
        "    busy_dir = os.path.dirname(BUSY_PATH)\n"
        "    if busy_dir:\n"
        "        os.makedirs(busy_dir, exist_ok=True)\n"
        "    with open(BUSY_PATH, 'w') as f:\n"
        "        f.write(my_pid)\n"
        "    busy_written = True\n"
        "    from maix import camera\n"
        "    cam = camera.Camera(WIDTH, HEIGHT)\n"
        f"    print({READY_MARKER!r}, flush=True)\n"
        "    sent = 0\n"
        "    while not stop:\n"
        "        rlist, _, _ = select.select([sys.stdin], [], [], 0)\n"
        "        if rlist:\n"
        "            chunk = os.read(sys.stdin.fileno(), 64)\n"
        "            if not chunk or b'q' in chunk.lower():\n"
        "                break\n"
        "        img = cam.read()\n"
        "        if img is None:\n"
        "            continue\n"
        "        jpeg = img.to_jpeg(quality=QUALITY).to_bytes()\n"
        f"        print({FRAME_PREFIX!r} + base64.b64encode(jpeg).decode('ascii'), flush=True)\n"
        "        sent += 1\n"
        "        if MAX_FRAMES > 0 and sent >= MAX_FRAMES:\n"
        "            break\n"
        "except (KeyboardInterrupt, BrokenPipeError):\n"
        "    pass\n"
        "finally:\n"
        "    if cam is not None:\n"
        "        try:\n"
        "            cam.close()\n"
        "        except Exception:\n"
        "            pass\n"
        "    if busy_written:\n"
        "        try:\n"
        "            if os.path.exists(BUSY_PATH):\n"
        "                with open(BUSY_PATH, 'r') as f:\n"
        "                    cur = f.read().strip()\n"
        "                if cur == my_pid:\n"
        "                    os.remove(BUSY_PATH)\n"
        "        except Exception:\n"
        "            pass\n"
        "    try:\n"
        f"        print({CLOSED_MARKER!r}, flush=True)\n"
        "    except Exception:\n"
        "        pass\n"
    )


def build_remote_command(remote_script: str) -> str:
    """Wrap the remote script in a single-line python3 -u -c invocation."""
    encoded = base64.b64encode(remote_script.encode("utf-8")).decode("ascii")
    return (
        "python3 -u -c "
        f"\"import base64; exec(base64.b64decode('{encoded}').decode('utf-8'))\""
    )


class FrameStore:
    """Thread-safe container for the latest JPEG frame and stream telemetry."""

    def __init__(self, fps_window_sec: float = 2.0) -> None:
        self._lock = threading.Lock()
        self._cond = threading.Condition(self._lock)
        self._fps_window_sec = fps_window_sec
        self._latest_jpeg: Optional[bytes] = None
        self._width: int = 0
        self._height: int = 0
        self._frame_seq: int = 0
        self._connected: bool = False
        self._host: str = ""
        self._last_error: str = ""
        self._frame_times: Deque[float] = deque()

    def set_connected(self, host: str) -> None:
        with self._cond:
            self._connected = True
            self._host = host
            self._last_error = ""
            self._cond.notify_all()

    def set_disconnected(self, error: str = "") -> None:
        with self._cond:
            self._connected = False
            if error:
                self._last_error = error
            self._frame_times.clear()
            self._cond.notify_all()

    def set_error(self, error: str) -> None:
        with self._cond:
            self._last_error = error
            self._cond.notify_all()

    def update_frame(
        self,
        jpeg: bytes,
        width: int = 0,
        height: int = 0,
        now: Optional[float] = None,
    ) -> int:
        ts = time.monotonic() if now is None else now
        with self._cond:
            self._latest_jpeg = jpeg
            if width > 0:
                self._width = width
            if height > 0:
                self._height = height
            self._frame_seq += 1
            self._last_error = ""
            self._frame_times.append(ts)
            cutoff = ts - self._fps_window_sec
            while self._frame_times and self._frame_times[0] < cutoff:
                self._frame_times.popleft()
            self._cond.notify_all()
            return self._frame_seq

    def _compute_fps_locked(self, now: float) -> float:
        cutoff = now - self._fps_window_sec
        while self._frame_times and self._frame_times[0] < cutoff:
            self._frame_times.popleft()
        count = len(self._frame_times)
        if count < 2:
            return 0.0
        span = self._frame_times[-1] - self._frame_times[0]
        if span <= 0.0:
            return 0.0
        return round((count - 1) / span, 2)

    def get_health(self) -> Dict[str, Any]:
        now = time.monotonic()
        with self._lock:
            return {
                "ok": True,
                "connected": self._connected,
                "host": self._host,
                "width": self._width,
                "height": self._height,
                "fps": self._compute_fps_locked(now),
                "frame_seq": self._frame_seq,
                "last_error": self._last_error,
            }

    def get_latest_frame(self) -> Tuple[Optional[bytes], int]:
        with self._lock:
            return self._latest_jpeg, self._frame_seq

    def wait_for_next_frame(
        self, last_seq: int, timeout: float = 1.0
    ) -> Tuple[Optional[bytes], int]:
        with self._cond:
            if self._frame_seq <= last_seq:
                self._cond.wait(timeout=timeout)
            return self._latest_jpeg, self._frame_seq

    def wake_all(self) -> None:
        with self._cond:
            self._cond.notify_all()


class PineaCamSSHWorker:
    """Background SSH worker that streams JPEG frames from PineaCam."""

    def __init__(
        self,
        store: FrameStore,
        hosts: List[str],
        username: str = DEFAULT_USER,
        password: str = DEFAULT_PASSWORD,
        port: int = 22,
        width: int = DEFAULT_WIDTH,
        height: int = DEFAULT_HEIGHT,
        quality: int = DEFAULT_QUALITY,
        connect_timeout: float = 5.0,
        reconnect_delay: float = 2.0,
    ) -> None:
        self.store = store
        self.hosts = [h for h in dict.fromkeys(h.strip() for h in hosts if h and h.strip())]
        self.username = username
        self.password = password
        self.port = port
        self.width = width
        self.height = height
        self.quality = quality
        self.connect_timeout = connect_timeout
        self.reconnect_delay = reconnect_delay

        self._stop_event = threading.Event()
        self._thread: Optional[threading.Thread] = None
        self._active_lock = threading.Lock()
        self._active_client: Any = None
        self._active_stdin: Any = None

    def start(self) -> None:
        if self._thread is not None and self._thread.is_alive():
            return
        self._stop_event.clear()
        self._thread = threading.Thread(
            target=self._run_loop, name="pineacam-ssh-worker", daemon=True
        )
        self._thread.start()

    def stop(self, join_timeout: float = 5.0) -> None:
        self._stop_event.set()
        self._signal_remote_stop()
        self.store.wake_all()
        if self._thread is not None and self._thread.is_alive():
            self._thread.join(timeout=join_timeout)

    def _signal_remote_stop(self) -> None:
        with self._active_lock:
            stdin = self._active_stdin
        if stdin is not None:
            try:
                stdin.write("QUIT\n")
                stdin.flush()
            except Exception:
                pass
            try:
                stdin.channel.shutdown_write()
            except Exception:
                pass

    def _connect_any_host(self) -> Tuple[Any, str]:
        if paramiko is None:
            raise RuntimeError("paramiko is not installed in the active Python environment")

        errors: List[str] = []
        for host in self.hosts:
            if self._stop_event.is_set():
                raise InterruptedError("Worker stopped")
            client = paramiko.SSHClient()
            client.set_missing_host_key_policy(paramiko.AutoAddPolicy())
            try:
                client.connect(
                    hostname=host,
                    port=self.port,
                    username=self.username,
                    password=self.password,
                    timeout=self.connect_timeout,
                    banner_timeout=self.connect_timeout,
                    auth_timeout=self.connect_timeout,
                    look_for_keys=False,
                    allow_agent=False,
                )
                return client, host
            except Exception as exc:
                errors.append(f"{host}: {exc}")
                try:
                    client.close()
                except Exception:
                    pass
        raise ConnectionError("Failed to connect to PineaCam (" + "; ".join(errors) + ")")

    def _run_loop(self) -> None:
        while not self._stop_event.is_set():
            client = None
            host = ""
            stderr_lines: List[str] = []
            try:
                client, host = self._connect_any_host()
                remote_script = build_remote_script(
                    width=self.width,
                    height=self.height,
                    quality=self.quality,
                    max_frames=0,
                )
                cmd = build_remote_command(remote_script)
                stdin, stdout, stderr = client.exec_command(cmd)

                with self._active_lock:
                    self._active_client = client
                    self._active_stdin = stdin

                stderr_thread = threading.Thread(
                    target=_drain_stream,
                    args=(stderr, stderr_lines),
                    name="pineacam-stderr-drain",
                    daemon=True,
                )
                stderr_thread.start()

                self.store.set_connected(host)
                saw_frame = False

                for raw_line in iter(stdout.readline, ""):
                    if self._stop_event.is_set():
                        self._signal_remote_stop()
                        if raw_line.strip() == CLOSED_MARKER:
                            break
                        continue
                    stripped = raw_line.strip()
                    if not stripped or stripped == READY_MARKER:
                        continue
                    if stripped == CLOSED_MARKER:
                        break
                    try:
                        jpeg = parse_frame_line(stripped)
                    except ValueError as exc:
                        self.store.set_error(str(exc))
                        continue
                    if jpeg is not None:
                        ok, w, h, reason = validate_jpeg(jpeg)
                        if ok:
                            saw_frame = True
                            self.store.update_frame(jpeg, width=w, height=h)
                        else:
                            self.store.set_error(reason)

                stderr_thread.join(timeout=1.5)
                err_text = " | ".join(stderr_lines).strip()
                if not self._stop_event.is_set():
                    if err_text:
                        self.store.set_disconnected(f"Board stream ended: {err_text}")
                    elif not saw_frame:
                        self.store.set_disconnected("Board stream ended before first frame")
                    else:
                        self.store.set_disconnected("Board stream closed")
            except InterruptedError:
                break
            except Exception as exc:
                self.store.set_disconnected(str(exc))
            finally:
                self._signal_remote_stop()
                with self._active_lock:
                    self._active_stdin = None
                    self._active_client = None
                if client is not None:
                    try:
                        client.close()
                    except Exception:
                        pass

            if not self._stop_event.is_set():
                self._stop_event.wait(timeout=self.reconnect_delay)

    def grab_one_frame(self, timeout: float = 15.0) -> Dict[str, Any]:
        """Connect, capture 1 JPEG frame, wait for cam.close() + busy cleanup, return diagnostics."""
        t0 = time.perf_counter()
        client, host = self._connect_any_host()
        stderr_lines: List[str] = []
        frame_bytes: Optional[bytes] = None
        closed_ack = False
        exit_status: Optional[int] = None
        busy_exists_after: Optional[bool] = None

        try:
            remote_script = build_remote_script(
                width=self.width,
                height=self.height,
                quality=self.quality,
                max_frames=1,
            )
            cmd = build_remote_command(remote_script)
            stdin, stdout, stderr = client.exec_command(cmd)
            stdout.channel.settimeout(timeout)

            stderr_thread = threading.Thread(
                target=_drain_stream,
                args=(stderr, stderr_lines),
                name="pineacam-test-stderr",
                daemon=True,
            )
            stderr_thread.start()

            try:
                for raw_line in iter(stdout.readline, ""):
                    stripped = raw_line.strip()
                    if not stripped or stripped == READY_MARKER:
                        continue
                    if stripped == CLOSED_MARKER:
                        closed_ack = True
                        break
                    if stripped.startswith(FRAME_PREFIX):
                        frame_bytes = parse_frame_line(stripped)
                        try:
                            stdin.write("QUIT\n")
                            stdin.flush()
                            stdin.channel.shutdown_write()
                        except Exception:
                            pass
            finally:
                try:
                    stdin.write("QUIT\n")
                    stdin.flush()
                    stdin.channel.shutdown_write()
                except Exception:
                    pass

            stderr_thread.join(timeout=2.0)
            if stdout.channel.exit_status_ready():
                exit_status = stdout.channel.recv_exit_status()
            else:
                exit_status = stdout.channel.recv_exit_status()

            # Verify /maixapp/modelbest/run/busy is released
            _, chk_out, _ = client.exec_command(
                f"test -e {DEFAULT_BUSY_PATH} && echo EXISTS || echo CLEAN"
            )
            chk_res = chk_out.read().decode("utf-8", errors="replace").strip()
            busy_exists_after = chk_res == "EXISTS"
        finally:
            try:
                client.close()
            except Exception:
                pass

        elapsed_ms = round((time.perf_counter() - t0) * 1000.0, 1)
        stderr_text = "\n".join(stderr_lines).strip()

        if frame_bytes is None:
            raise RuntimeError(
                f"No JPEG frame received from {host} in {elapsed_ms} ms "
                f"(closed_ack={closed_ack}, exit_status={exit_status}, "
                f"busy_exists_after={busy_exists_after}, stderr={stderr_text!r})"
            )

        valid, w, h, reason = validate_jpeg(frame_bytes)
        if not valid:
            raise RuntimeError(f"Captured frame failed JPEG validation: {reason}")

        return {
            "ok": True,
            "host": host,
            "bytes": len(frame_bytes),
            "width": w,
            "height": h,
            "soi_eoi_valid": frame_bytes.startswith(b"\xff\xd8")
            and frame_bytes.endswith(b"\xff\xd9"),
            "elapsed_ms": elapsed_ms,
            "closed_ack": closed_ack,
            "busy_released": busy_exists_after is False,
            "exit_status": exit_status,
            "stderr": stderr_text,
        }


def _drain_stream(stream: Any, out_lines: List[str]) -> None:
    try:
        for line in iter(stream.readline, ""):
            text = line.strip()
            if text:
                out_lines.append(text)
    except Exception:
        pass


PREVIEW_HTML = """<!DOCTYPE html>
<html lang="en">
<head>
  <meta charset="utf-8" />
  <meta name="viewport" content="width=device-width, initial-scale=1" />
  <title>PineaCam Bridge Preview</title>
  <style>
    body {
      margin: 0;
      padding: 20px;
      font-family: -apple-system, BlinkMacSystemFont, "Segoe UI", sans-serif;
      background: #11161d;
      color: #e6edf3;
    }
    .wrap { max-width: 820px; margin: 0 auto; }
    .bar {
      display: flex;
      flex-wrap: wrap;
      gap: 12px;
      align-items: center;
      margin-bottom: 12px;
      padding: 12px 16px;
      background: #1b222c;
      border-radius: 8px;
    }
    .stat { font-size: 14px; }
    .badge {
      padding: 2px 8px;
      border-radius: 999px;
      font-size: 12px;
      font-weight: 600;
      background: #30363d;
    }
    .badge.ok { background: #1f6feb; color: #fff; }
    .badge.err { background: #da3633; color: #fff; }
    button {
      margin-left: auto;
      padding: 6px 14px;
      border: 0;
      border-radius: 6px;
      background: #238636;
      color: #fff;
      font-weight: 600;
      cursor: pointer;
    }
    button:hover { background: #2ea043; }
    .stage {
      background: #000;
      border-radius: 8px;
      overflow: hidden;
      min-height: 360px;
      display: flex;
      align-items: center;
      justify-content: center;
    }
    img { max-width: 100%; height: auto; display: block; }
    .errbox { margin-top: 10px; color: #ff7b72; font-size: 13px; min-height: 18px; }
  </style>
</head>
<body>
  <div class="wrap">
    <h2>PineaCam Live Bridge</h2>
    <div class="bar">
      <span id="status" class="badge">Connecting...</span>
      <span class="stat">Host: <strong id="host">-</strong></span>
      <span class="stat">Resolution: <strong id="res">-</strong></span>
      <span class="stat">FPS: <strong id="fps">0</strong></span>
      <span class="stat">Latency: <strong id="latency">-</strong></span>
      <span class="stat">Seq: <strong id="seq">0</strong></span>
      <button id="refreshBtn" type="button">Refresh Stream</button>
    </div>
    <div class="stage">
      <img id="stream" src="/mjpeg" alt="PineaCam Live Stream" />
    </div>
    <div id="lastError" class="errbox"></div>
  </div>
  <script>
    const statusEl = document.getElementById('status');
    const hostEl = document.getElementById('host');
    const resEl = document.getElementById('res');
    const fpsEl = document.getElementById('fps');
    const latEl = document.getElementById('latency');
    const seqEl = document.getElementById('seq');
    const errEl = document.getElementById('lastError');
    const streamEl = document.getElementById('stream');

    document.getElementById('refreshBtn').addEventListener('click', () => {
      streamEl.src = '/mjpeg?t=' + Date.now();
    });

    async function pollHealth() {
      const t0 = performance.now();
      try {
        const res = await fetch('/health', { cache: 'no-store' });
        const data = await res.json();
        const rtt = Math.round(performance.now() - t0);
        statusEl.textContent = data.connected ? 'Connected' : 'Disconnected';
        statusEl.className = 'badge ' + (data.connected ? 'ok' : 'err');
        hostEl.textContent = data.host || '-';
        resEl.textContent = (data.width && data.height) ? (data.width + 'x' + data.height) : '-';
        fpsEl.textContent = String(data.fps ?? 0);
        latEl.textContent = rtt + ' ms';
        seqEl.textContent = String(data.frame_seq ?? 0);
        errEl.textContent = data.last_error || '';
      } catch (err) {
        statusEl.textContent = 'Bridge Offline';
        statusEl.className = 'badge err';
        errEl.textContent = String(err);
      }
    }

    pollHealth();
    setInterval(pollHealth, 500);
  </script>
</body>
</html>
"""


class BridgeHTTPServer(ThreadingHTTPServer):
    allow_reuse_address = True
    daemon_threads = True

    def __init__(
        self,
        server_address: Tuple[str, int],
        store: FrameStore,
        stop_event: Optional[threading.Event] = None,
    ) -> None:
        self.store = store
        self.stop_event = stop_event or threading.Event()
        super().__init__(server_address, BridgeRequestHandler)


class BridgeRequestHandler(BaseHTTPRequestHandler):
    protocol_version = "HTTP/1.1"
    server: BridgeHTTPServer

    def log_message(self, format: str, *args: Any) -> None:  # noqa: A002
        return

    def _send_cors_headers(self) -> None:
        self.send_header("Access-Control-Allow-Origin", "*")
        self.send_header("Access-Control-Allow-Methods", "GET, OPTIONS")
        self.send_header("Access-Control-Allow-Headers", "*")

    def do_OPTIONS(self) -> None:
        self.send_response(HTTPStatus.NO_CONTENT)
        self._send_cors_headers()
        self.send_header("Content-Length", "0")
        self.end_headers()

    def do_GET(self) -> None:
        path = urlparse(self.path).path
        if path == "/health":
            self._handle_health()
        elif path == "/frame.jpg":
            self._handle_frame()
        elif path == "/mjpeg":
            self._handle_mjpeg()
        elif path in ("/", "/preview"):
            self._handle_preview()
        else:
            body = json.dumps({"ok": False, "error": "Not found"}).encode("utf-8")
            self.send_response(HTTPStatus.NOT_FOUND)
            self._send_cors_headers()
            self.send_header("Content-Type", "application/json; charset=utf-8")
            self.send_header("Content-Length", str(len(body)))
            self.end_headers()
            self.wfile.write(body)

    def _handle_health(self) -> None:
        payload = json.dumps(self.server.store.get_health()).encode("utf-8")
        self.send_response(HTTPStatus.OK)
        self._send_cors_headers()
        self.send_header("Content-Type", "application/json; charset=utf-8")
        self.send_header("Cache-Control", "no-store")
        self.send_header("Content-Length", str(len(payload)))
        self.end_headers()
        self.wfile.write(payload)

    def _handle_frame(self) -> None:
        jpeg, seq = self.server.store.get_latest_frame()
        if jpeg is None:
            health = self.server.store.get_health()
            body = json.dumps(
                {
                    "ok": False,
                    "error": "No frame available yet",
                    "last_error": health["last_error"],
                }
            ).encode("utf-8")
            self.send_response(HTTPStatus.SERVICE_UNAVAILABLE)
            self._send_cors_headers()
            self.send_header("Content-Type", "application/json; charset=utf-8")
            self.send_header("Cache-Control", "no-store")
            self.send_header("Content-Length", str(len(body)))
            self.end_headers()
            self.wfile.write(body)
            return

        self.send_response(HTTPStatus.OK)
        self._send_cors_headers()
        self.send_header("Content-Type", "image/jpeg")
        self.send_header("Cache-Control", "no-store")
        self.send_header("X-Frame-Seq", str(seq))
        self.send_header("Content-Length", str(len(jpeg)))
        self.end_headers()
        self.wfile.write(jpeg)

    def _handle_mjpeg(self) -> None:
        self.send_response(HTTPStatus.OK)
        self._send_cors_headers()
        self.send_header(
            "Content-Type", "multipart/x-mixed-replace; boundary=frame"
        )
        self.send_header("Cache-Control", "no-store")
        self.send_header("Connection", "close")
        self.end_headers()
        self.close_connection = True

        last_seq = 0
        try:
            while not self.server.stop_event.is_set():
                jpeg, seq = self.server.store.wait_for_next_frame(
                    last_seq=last_seq, timeout=1.0
                )
                if jpeg is None or seq == last_seq:
                    continue
                last_seq = seq
                part_header = (
                    b"--frame\r\n"
                    b"Content-Type: image/jpeg\r\n"
                    + f"Content-Length: {len(jpeg)}\r\n\r\n".encode("ascii")
                )
                self.wfile.write(part_header)
                self.wfile.write(jpeg)
                self.wfile.write(b"\r\n")
                self.wfile.flush()
        except (BrokenPipeError, ConnectionResetError, ConnectionAbortedError, OSError):
            return

    def _handle_preview(self) -> None:
        body = PREVIEW_HTML.encode("utf-8")
        self.send_response(HTTPStatus.OK)
        self._send_cors_headers()
        self.send_header("Content-Type", "text/html; charset=utf-8")
        self.send_header("Cache-Control", "no-store")
        self.send_header("Content-Length", str(len(body)))
        self.end_headers()
        self.wfile.write(body)


def parse_args(argv: Optional[List[str]] = None) -> argparse.Namespace:
    parser = argparse.ArgumentParser(
        description="PineaCam (MaixCAM2) SSH-to-HTTP/MJPEG video bridge."
    )
    parser.add_argument(
        "--host",
        default=os.environ.get("PINEACAM_HOST", DEFAULT_HOST),
        help=f"Primary PineaCam IP/host (default: {DEFAULT_HOST} or PINEACAM_HOST)",
    )
    parser.add_argument(
        "--fallback-host",
        default=os.environ.get("PINEACAM_FALLBACK_HOST", DEFAULT_FALLBACK_HOST),
        help=f"Fallback PineaCam IP/host (default: {DEFAULT_FALLBACK_HOST} or PINEACAM_FALLBACK_HOST)",
    )
    parser.add_argument(
        "--user",
        default=os.environ.get("PINEACAM_USER", DEFAULT_USER),
        help=f"SSH username (default: {DEFAULT_USER})",
    )
    parser.add_argument(
        "--password",
        default=os.environ.get("PINEACAM_PASSWORD", DEFAULT_PASSWORD),
        help="SSH password (default: PINEACAM_PASSWORD env var or factory default)",
    )
    parser.add_argument(
        "--ssh-port",
        type=int,
        default=22,
        help="SSH port on PineaCam (default: 22)",
    )
    parser.add_argument(
        "--listen-host",
        default=DEFAULT_LISTEN_HOST,
        help=f"Local HTTP bind address (default: {DEFAULT_LISTEN_HOST})",
    )
    parser.add_argument(
        "--port",
        type=int,
        default=DEFAULT_LISTEN_PORT,
        help=f"Local HTTP port (default: {DEFAULT_LISTEN_PORT})",
    )
    parser.add_argument(
        "--width",
        type=int,
        default=DEFAULT_WIDTH,
        help=f"Camera capture width (default: {DEFAULT_WIDTH})",
    )
    parser.add_argument(
        "--height",
        type=int,
        default=DEFAULT_HEIGHT,
        help=f"Camera capture height (default: {DEFAULT_HEIGHT})",
    )
    parser.add_argument(
        "--quality",
        type=int,
        default=DEFAULT_QUALITY,
        help=f"JPEG quality 1-100 (default: {DEFAULT_QUALITY})",
    )
    parser.add_argument(
        "--test-once",
        action="store_true",
        help="Capture 1 real JPEG frame, validate SOI/EOI and dimensions, release camera, and exit.",
    )
    parser.add_argument(
        "--timeout",
        type=float,
        default=15.0,
        help="Timeout in seconds for --test-once capture (default: 15.0)",
    )
    return parser.parse_args(argv)


def main(argv: Optional[List[str]] = None) -> int:
    args = parse_args(argv)
    hosts = [args.host]
    if args.fallback_host and args.fallback_host not in hosts:
        hosts.append(args.fallback_host)

    store = FrameStore()
    worker = PineaCamSSHWorker(
        store=store,
        hosts=hosts,
        username=args.user,
        password=args.password,
        port=args.ssh_port,
        width=args.width,
        height=args.height,
        quality=args.quality,
    )

    if args.test_once:
        try:
            result = worker.grab_one_frame(timeout=args.timeout)
        except Exception as exc:
            print(f"[PineaCamBridge] TEST-ONCE FAILED: {exc}", file=sys.stderr)
            return 1
        print("[PineaCamBridge] TEST-ONCE PASS")
        print(json.dumps(result, indent=2))
        return 0

    stop_event = threading.Event()
    httpd = BridgeHTTPServer((args.listen_host, args.port), store=store, stop_event=stop_event)

    def _handle_stop(signum: int, frame: Any) -> None:
        stop_event.set()
        threading.Thread(target=httpd.shutdown, daemon=True).start()

    signal.signal(signal.SIGINT, _handle_stop)
    if hasattr(signal, "SIGTERM"):
        signal.signal(signal.SIGTERM, _handle_stop)

    print(
        f"[PineaCamBridge] Starting on http://{args.listen_host}:{args.port} "
        f"(targets={hosts}, {args.width}x{args.height} q={args.quality})",
        flush=True,
    )
    worker.start()
    try:
        httpd.serve_forever(poll_interval=0.25)
    except KeyboardInterrupt:
        pass
    finally:
        print("[PineaCamBridge] Shutting down and releasing PineaCam...", flush=True)
        stop_event.set()
        worker.stop(join_timeout=5.0)
        httpd.server_close()
        print("[PineaCamBridge] Stopped cleanly.", flush=True)
    return 0


if __name__ == "__main__":
    sys.exit(main())
