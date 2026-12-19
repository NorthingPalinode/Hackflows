"""
Unit tests for LocalAiServer/pineacam_bridge.py.

Covers:
  1. FRAME line base64 decoding & JPEG SOI/EOI + dimension validation
  2. Remote script safety guarantees (busy lock write/remove, cam.close() in finally)
  3. HTTP routes: GET /health (CORS + telemetry), GET /frame.jpg (503 when disconnected,
     200 JPEG bytes when ready), GET /preview, GET /mjpeg
  4. ASCII / UTF-8 without BOM hygiene on pineacam_bridge.py
"""

from __future__ import annotations

import base64
import io
import json
import sys
import threading
import time
import unittest
from pathlib import Path
from urllib.error import HTTPError
from urllib.request import Request, urlopen

from PIL import Image

REPO_ROOT = Path(__file__).resolve().parent.parent
SERVER_DIR = REPO_ROOT / "LocalAiServer"
if str(SERVER_DIR) not in sys.path:
    sys.path.insert(0, str(SERVER_DIR))

import pineacam_bridge as pb  # noqa: E402


def make_jpeg_bytes(
    size: tuple[int, int] = (320, 240),
    color: tuple[int, int, int] = (45, 130, 210),
) -> bytes:
    img = Image.new("RGB", size, color)
    buf = io.BytesIO()
    img.save(buf, format="JPEG", quality=75)
    return buf.getvalue()


class TestPineaCamBridge(unittest.TestCase):
    def setUp(self) -> None:
        self.store = pb.FrameStore()
        self.stop_event = threading.Event()
        self.httpd = pb.BridgeHTTPServer(
            ("127.0.0.1", 0), store=self.store, stop_event=self.stop_event
        )
        self.port = self.httpd.server_address[1]
        self.base_url = f"http://127.0.0.1:{self.port}"
        self.server_thread = threading.Thread(
            target=self.httpd.serve_forever,
            kwargs={"poll_interval": 0.05},
            daemon=True,
        )
        self.server_thread.start()

    def tearDown(self) -> None:
        self.stop_event.set()
        self.store.wake_all()
        self.httpd.shutdown()
        self.httpd.server_close()
        self.server_thread.join(timeout=2.0)

    def test_01_parse_frame_line_valid_and_invalid(self) -> None:
        sample = make_jpeg_bytes((640, 480))
        b64 = base64.b64encode(sample).decode("ascii")

        parsed = pb.parse_frame_line(f"FRAME {b64}\n")
        self.assertEqual(parsed, sample)

        ok, w, h, reason = pb.validate_jpeg(parsed)
        self.assertTrue(ok, reason)
        self.assertEqual((w, h), (640, 480))

        # Control / non-frame lines return None
        self.assertIsNone(pb.parse_frame_line("READY\n"))
        self.assertIsNone(pb.parse_frame_line("CLOSED\n"))
        self.assertIsNone(pb.parse_frame_line("   "))

        # Malformed base64 or non-JPEG payload raises ValueError
        with self.assertRaises(ValueError):
            pb.parse_frame_line("FRAME ")
        with self.assertRaises(ValueError):
            pb.parse_frame_line("FRAME !!!not-base64!!!")
        bad_b64 = base64.b64encode(b"NOT_A_JPEG_FILE").decode("ascii")
        with self.assertRaises(ValueError):
            pb.parse_frame_line(f"FRAME {bad_b64}")

    def test_02_remote_script_contains_safety_cleanup(self) -> None:
        script = pb.build_remote_script(width=640, height=480, quality=75, max_frames=1)
        self.assertIn("/maixapp/modelbest/run/busy", script)
        self.assertIn("cam.close()", script)
        self.assertIn("select.select([sys.stdin]", script)
        self.assertIn("os.remove(BUSY_PATH)", script)
        self.assertIn("finally:", script)

        cmd = pb.build_remote_command(script)
        self.assertTrue(cmd.startswith("python3 -u -c "))
        self.assertNotIn("\n", cmd)

    def test_03_disconnected_state_health_and_frame_503(self) -> None:
        self.store.set_disconnected("No board attached")

        with urlopen(f"{self.base_url}/health", timeout=3.0) as resp:
            self.assertEqual(resp.status, 200)
            self.assertEqual(resp.headers.get("Access-Control-Allow-Origin"), "*")
            data = json.loads(resp.read().decode("utf-8"))

        self.assertTrue(data["ok"])
        self.assertFalse(data["connected"])
        self.assertEqual(data["frame_seq"], 0)
        self.assertEqual(data["last_error"], "No board attached")
        for key in ("ok", "connected", "host", "width", "height", "fps", "frame_seq", "last_error"):
            self.assertIn(key, data)

        with self.assertRaises(HTTPError) as ctx:
            urlopen(f"{self.base_url}/frame.jpg", timeout=3.0)
        self.assertEqual(ctx.exception.code, 503)
        self.assertEqual(ctx.exception.headers.get("Access-Control-Allow-Origin"), "*")
        err_body = json.loads(ctx.exception.read().decode("utf-8"))
        self.assertFalse(err_body["ok"])

    def test_04_frame_jpg_and_health_when_streaming(self) -> None:
        sample = make_jpeg_bytes((640, 480), (15, 190, 120))
        self.store.set_connected("10.6.178.1")
        t0 = time.monotonic()
        self.store.update_frame(sample, width=640, height=480, now=t0)
        self.store.update_frame(sample, width=640, height=480, now=t0 + 0.1)

        with urlopen(f"{self.base_url}/frame.jpg", timeout=3.0) as resp:
            self.assertEqual(resp.status, 200)
            self.assertEqual(resp.headers.get("Content-Type"), "image/jpeg")
            self.assertEqual(resp.headers.get("Cache-Control"), "no-store")
            self.assertEqual(resp.headers.get("Access-Control-Allow-Origin"), "*")
            self.assertEqual(resp.headers.get("X-Frame-Seq"), "2")
            body = resp.read()
            self.assertEqual(body, sample)
            self.assertTrue(body.startswith(b"\xff\xd8"))
            self.assertTrue(body.endswith(b"\xff\xd9"))

        with urlopen(f"{self.base_url}/health", timeout=3.0) as resp:
            data = json.loads(resp.read().decode("utf-8"))
        self.assertTrue(data["ok"])
        self.assertTrue(data["connected"])
        self.assertEqual(data["host"], "10.6.178.1")
        self.assertEqual(data["width"], 640)
        self.assertEqual(data["height"], 480)
        self.assertEqual(data["frame_seq"], 2)
        self.assertGreater(data["fps"], 0.0)

    def test_05_preview_and_mjpeg_routes(self) -> None:
        with urlopen(f"{self.base_url}/preview", timeout=3.0) as resp:
            self.assertEqual(resp.status, 200)
            self.assertIn("text/html", resp.headers.get("Content-Type", ""))
            html = resp.read().decode("utf-8")
            self.assertIn("/mjpeg", html)
            self.assertIn("/health", html)

        sample = make_jpeg_bytes((160, 120), (220, 80, 40))
        self.store.set_connected("10.6.178.1")
        self.store.update_frame(sample, width=160, height=120)

        req = Request(f"{self.base_url}/mjpeg")
        with urlopen(req, timeout=3.0) as resp:
            self.assertEqual(resp.status, 200)
            self.assertIn("multipart/x-mixed-replace", resp.headers.get("Content-Type", ""))
            boundary = resp.readline()
            ctype = resp.readline()
            clen_line = resp.readline()
            blank = resp.readline()
            self.assertEqual(boundary, b"--frame\r\n")
            self.assertEqual(ctype, b"Content-Type: image/jpeg\r\n")
            self.assertTrue(clen_line.startswith(b"Content-Length: "))
            self.assertEqual(blank, b"\r\n")
            part_len = int(clen_line.decode("ascii").split(":", 1)[1].strip())
            payload = resp.read(part_len)
            self.assertEqual(payload, sample)

    def test_06_bridge_file_is_pure_ascii_no_bom(self) -> None:
        bridge_path = SERVER_DIR / "pineacam_bridge.py"
        raw = bridge_path.read_bytes()
        self.assertFalse(raw.startswith(b"\xef\xbb\xbf"), "pineacam_bridge.py must not have UTF-8 BOM")
        text = raw.decode("utf-8")
        self.assertTrue(text.isascii(), "pineacam_bridge.py must be pure ASCII English")


if __name__ == "__main__":
    suite = unittest.defaultTestLoader.loadTestsFromTestCase(TestPineaCamBridge)
    runner = unittest.TextTestRunner(verbosity=2)
    result = runner.run(suite)
    sys.exit(0 if result.wasSuccessful() else 1)
