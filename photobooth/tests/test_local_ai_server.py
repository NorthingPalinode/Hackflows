"""
QingdaoDoorHouse LocalAiServer Automated Acceptance & Stress Test Suite
Covers:
  1. Smoke test: /health, /api/talk (JSON + multipart), /api/photo (doodle_2d + plush_3d), /static & /output
     across all 7 IPs (including maywind)
  2. Gemini REST adapter contract test (URL, x-goog-api-key, 2x inlineData, responseModalities, thought-part skipping)
  3. Dual-timeout & network failure fallback test (talk 2.5s / photo 18s hard timeout, ar_fallback_photo & framed fallback, never 500)
  4. 20-shot burst stress test + concurrent 06 newspaper reader verifying atomic .tmp -> os.replace() writes
     (isolated in a temporary output directory so real LocalAiServer/output/latest_photo.png is never overwritten)
  5. Full-repo compliance redline & security hygiene scanner across LocalAiServer/, UnityApp/Assets/Scripts/, UnityApp/Assets/Editor/
"""

from __future__ import annotations

import asyncio
import base64
import io
import json
import os
import re
import sys
import tempfile
import threading
import time
import unittest
from pathlib import Path
from typing import Any, Dict, List
from unittest.mock import patch

import httpx
from fastapi.testclient import TestClient
from PIL import Image

REPO_ROOT = Path(__file__).resolve().parent.parent
SERVER_DIR = REPO_ROOT / "LocalAiServer"
if str(SERVER_DIR) not in sys.path:
    sys.path.insert(0, str(SERVER_DIR))

import server  # noqa: E402

EXPECTED_IPS = ("azhu", "laozhou", "maiya", "abai", "xuanqing", "zhanggui", "maywind")

# Constructed via escapes so this test file itself stays clean
FORBIDDEN_BRAND_AND_DIALECT = (
    "\u6760\u8d5b",
    "\u9752\u5c9b\u5564\u9152",
    "\x74\x73\x69\x6e\x67\x74\x61\x6f",
    "\u5d02\u5c71\u5564\u9152",
    "\u96ea\u82b1\u5564\u9152",
    "\u767e\u5a01",
    "\u559c\u529b",
)

FORTUNE_KEYWORDS = ("算命", "占卜", "抽签", "求签", "测吉凶", "卜卦", "看相", "八字")
FORTUNE_NEGATIONS = ("不算命", "绝不算命", "严禁算命", "禁止算命", "严禁", "绝不", "不问吉凶", "不必问吉凶")


def make_test_image_bytes(color: tuple[int, int, int] = (120, 170, 210), size: tuple[int, int] = (640, 480), fmt: str = "JPEG") -> bytes:
    img = Image.new("RGB", size, color)
    buf = io.BytesIO()
    img.save(buf, format=fmt)
    return buf.getvalue()


class TestLocalAiServer(unittest.TestCase):
    @classmethod
    def setUpClass(cls) -> None:
        # Isolate OUTPUT_DIR in a temp directory so automated tests NEVER overwrite LocalAiServer/output/latest_photo.png
        cls._orig_output_dir = server.OUTPUT_DIR
        cls._tmp_output_ctx = tempfile.TemporaryDirectory(prefix="qd_test_output_")
        server.OUTPUT_DIR = Path(cls._tmp_output_ctx.name)
        cls.client = TestClient(server.app)
        cls.sample_jpg = make_test_image_bytes((110, 160, 205), (640, 480), "JPEG")
        cls.sample_ar_png = make_test_image_bytes((35, 195, 95), (512, 512), "PNG")

    @classmethod
    def tearDownClass(cls) -> None:
        server.OUTPUT_DIR = cls._orig_output_dir
        cls._tmp_output_ctx.cleanup()

    def setUp(self) -> None:
        os.environ["AI_PROVIDER"] = "mock"
        os.environ["TALK_TIMEOUT_SEC"] = "2.5"
        os.environ["PHOTO_TIMEOUT_SEC"] = "18.0"

    # ------------------------------------------------------------------
    # 1. Smoke Tests (All 7 IPs including maywind)
    # ------------------------------------------------------------------
    def test_01_health_and_assets_ready(self) -> None:
        resp = self.client.get("/health")
        self.assertEqual(resp.status_code, 200)
        data = resp.json()
        self.assertEqual(data["status"], "ok")
        self.assertEqual(data["provider"], "mock")
        self.assertEqual(data["timeouts"], {"talk": 2.5, "photo": 18.0})
        self.assertEqual(data["disclaimer"], "文旅互动纪念，非新闻报道")
        self.assertEqual(data["ai_label"], "AI 创意互动合影")

        ready_ips = data["ready_ips"]
        self.assertEqual(set(ready_ips.keys()), set(EXPECTED_IPS))
        for ip_id in EXPECTED_IPS:
            entry = ready_ips[ip_id]
            self.assertTrue(entry["ref_ready"], f"{ip_id} ref_ready should be True")
            self.assertTrue(entry["audio_ready"], f"{ip_id} audio_ready should be True")
            self.assertTrue(entry["fallback_photo_ready"], f"{ip_id} fallback_photo_ready should be True")
            audio_resp = self.client.get(entry["audio_url"])
            self.assertEqual(audio_resp.status_code, 200, f"Static audio fetch failed for {ip_id}")
            self.assertGreater(len(audio_resp.content), 100)

        # Explicit check on maywind metadata
        self.assertEqual(ready_ips["maywind"]["ip_name"], "五月的风")
        self.assertIn("五四广场", ready_ips["maywind"]["landmark"])

    def test_02_audio_mp3_preferred_over_wav(self) -> None:
        tmp_mp3 = server.FALLBACK_AUDIO_DIR / "azhu.mp3"
        try:
            tmp_mp3.write_bytes(b"ID3-dummy-mp3")
            path, url = server.resolve_fallback_audio("azhu")
            self.assertIsNotNone(path)
            self.assertEqual(url, "/static/fallback_audio/azhu.mp3")
        finally:
            if tmp_mp3.exists():
                tmp_mp3.unlink()
        path_after, url_after = server.resolve_fallback_audio("azhu")
        self.assertIsNotNone(path_after)
        self.assertEqual(url_after, "/static/fallback_audio/azhu.wav")

    def test_03_talk_json_and_multipart_all_ips(self) -> None:
        for ip_id in EXPECTED_IPS:
            # JSON mode
            r_json = self.client.post("/api/talk", json={"ip_id": ip_id})
            self.assertEqual(r_json.status_code, 200)
            body = r_json.json()
            self.assertEqual(body["ip_id"], ip_id)
            self.assertTrue(body["is_fallback"])
            self.assertEqual(body["disclaimer"], "文旅互动纪念，非新闻报道")
            self.assertTrue(body["audio_url"].startswith("/static/fallback_audio/"))
            self.assertTrue(len(body["speech_text"]) >= 10)
            self.assertTrue(len(body["newspaper_quote"]) >= 5)
            if ip_id == "abai":
                self.assertIn("道具油条，请勿投喂野生海鸥", body["speech_text"])
            if ip_id == "maywind":
                self.assertEqual(body["ip_name"], "五月的风")
                self.assertEqual(body["audio_url"], "/static/fallback_audio/maywind.wav")

            # Multipart mode with optional frame
            r_form = self.client.post(
                "/api/talk",
                data={"ip_id": ip_id},
                files={"frame": ("frame.jpg", self.sample_jpg, "image/jpeg")},
            )
            self.assertEqual(r_form.status_code, 200)
            self.assertEqual(r_form.json()["ip_id"], ip_id)

        # Invalid ip_id returns 400
        r_bad = self.client.post("/api/talk", json={"ip_id": "nonexistent"})
        self.assertEqual(r_bad.status_code, 400)

    def test_04_photo_both_styles_and_output_endpoints(self) -> None:
        for target_ip, quote in (("abai", "今日栈桥海风正好"), ("maywind", "橘色晚霞映海湾")):
            for style in ("doodle_2d", "plush_3d"):
                resp = self.client.post(
                    "/api/photo",
                    data={"ip_id": target_ip, "style": style, "quote": quote},
                    files={"photo": ("visitor.jpg", self.sample_jpg, "image/jpeg")},
                )
                self.assertEqual(resp.status_code, 200)
                body = resp.json()
                self.assertFalse(body["is_fallback"])
                self.assertEqual(body["style"], style)
                self.assertEqual(body["ip_id"], target_ip)
                self.assertEqual(body["disclaimer"], "文旅互动纪念，非新闻报道")
                self.assertEqual(body["ai_label"], "AI 创意互动合影")

                img_bytes = base64.b64decode(body["image_base64"])
                with Image.open(io.BytesIO(img_bytes)) as img:
                    self.assertEqual(img.format, "PNG")
                    self.assertGreaterEqual(img.width, 320)

                out_img_resp = self.client.get("/output/latest_photo.png")
                self.assertEqual(out_img_resp.status_code, 200)
                with Image.open(io.BytesIO(out_img_resp.content)) as out_img:
                    self.assertEqual(out_img.format, "PNG")

                out_meta_resp = self.client.get("/output/latest_meta.json")
                self.assertEqual(out_meta_resp.status_code, 200)
                meta = out_meta_resp.json()
                for required_key in ("ip_id", "ip_name", "quote", "style", "is_fallback", "timestamp", "disclaimer", "ai_label"):
                    self.assertIn(required_key, meta)
                self.assertEqual(meta["ip_id"], target_ip)
                self.assertEqual(meta["style"], style)

    # ------------------------------------------------------------------
    # 2. Gemini REST Contract & Thought-Part Skipping Test
    # ------------------------------------------------------------------
    def test_05_gemini_photo_rest_contract_and_thought_skip(self) -> None:
        captured: Dict[str, Any] = {}
        expected_png = make_test_image_bytes((240, 120, 40), (256, 256), "PNG")
        thought_png = make_test_image_bytes((10, 10, 10), (64, 64), "PNG")

        class FakeResponse:
            def raise_for_status(self) -> None:
                return None

            def json(self) -> Dict[str, Any]:
                return {
                    "candidates": [
                        {
                            "content": {
                                "parts": [
                                    {
                                        "thought": True,
                                        "inlineData": {
                                            "mimeType": "image/png",
                                            "data": base64.b64encode(thought_png).decode("ascii"),
                                        },
                                    },
                                    {
                                        "inline_data": {
                                            "mime_type": "image/png",
                                            "data": base64.b64encode(expected_png).decode("ascii"),
                                        }
                                    },
                                ]
                            }
                        }
                    ]
                }

        class FakeAsyncClient:
            def __init__(self, *args: Any, **kwargs: Any) -> None:
                pass

            async def __aenter__(self) -> "FakeAsyncClient":
                return self

            async def __aexit__(self, *args: Any) -> None:
                return None

            async def post(self, url: str, headers: Dict[str, str], json: Dict[str, Any]) -> FakeResponse:
                captured["url"] = url
                captured["headers"] = headers
                captured["json"] = json
                return FakeResponse()

        os.environ["GEMINI_API_KEY"] = "test-dummy-key"
        os.environ["GEMINI_IMAGE_MODEL"] = "gemini-2.5-flash-image"
        try:
            ref_bytes = (server.IP_REFS_DIR / "maywind.png").read_bytes()
            with patch.object(httpx, "AsyncClient", FakeAsyncClient):
                out_png = asyncio.run(
                    server.generate_photo_gemini(
                        self.sample_jpg, "image/jpeg", ref_bytes, "test prompt", "maywind", "doodle_2d"
                    )
                )
        finally:
            os.environ.pop("GEMINI_API_KEY", None)

        self.assertEqual(
            captured["url"],
            "https://generativelanguage.googleapis.com/v1beta/models/gemini-2.5-flash-image:generateContent",
        )
        self.assertEqual(captured["headers"]["x-goog-api-key"], "test-dummy-key")
        parts = captured["json"]["contents"][0]["parts"]
        self.assertEqual(len(parts), 3)
        self.assertIn("text", parts[0])
        self.assertIn("inlineData", parts[1])
        self.assertIn("inlineData", parts[2])
        self.assertEqual(captured["json"]["generationConfig"], {"responseModalities": ["IMAGE"]})

        # Verify we skipped the 64x64 thought image and got the 256x256 output image
        with Image.open(io.BytesIO(out_png)) as img:
            self.assertEqual(img.size, (256, 256))
            self.assertEqual(img.getpixel((10, 10)), (240, 120, 40))

    # ------------------------------------------------------------------
    # 3. Dual-Timeout & Network Failure Fallback Tests
    # ------------------------------------------------------------------
    def test_06_talk_timeout_and_network_error_fallback(self) -> None:
        os.environ["AI_PROVIDER"] = "gemini"
        os.environ["TALK_TIMEOUT_SEC"] = "0.15"

        async def slow_talk(*args: Any, **kwargs: Any):
            await asyncio.sleep(0.8)
            return ("late", "late")

        for target_ip in ("xuanqing", "maywind"):
            t0 = time.perf_counter()
            with patch.object(server, "generate_talk_gemini", slow_talk):
                resp = self.client.post("/api/talk", json={"ip_id": target_ip})
            dt = time.perf_counter() - t0

            self.assertEqual(resp.status_code, 200)
            body = resp.json()
            self.assertTrue(body["is_fallback"])
            self.assertIn("timeout", body["fallback_reason"])
            self.assertLess(dt, 0.7, f"Talk hard timeout did not trigger fast enough: {dt:.2f}s")
            self.assertEqual(body["speech_text"], server.PROMPTS_CONFIG["ips"][target_ip]["fallback_speech"])

        async def offline_talk(*args: Any, **kwargs: Any):
            raise httpx.ConnectError("Simulated network down")

        with patch.object(server, "generate_talk_gemini", offline_talk):
            resp2 = self.client.post("/api/talk", json={"ip_id": "laozhou"})
        self.assertEqual(resp2.status_code, 200)
        self.assertTrue(resp2.json()["is_fallback"])
        self.assertIn("ConnectError", resp2.json()["fallback_reason"])

    def test_07_photo_timeout_and_error_fallback_never_500(self) -> None:
        os.environ["AI_PROVIDER"] = "gemini"
        os.environ["PHOTO_TIMEOUT_SEC"] = "0.2"

        async def slow_photo(*args: Any, **kwargs: Any) -> bytes:
            await asyncio.sleep(1.2)
            return self.sample_ar_png

        # Case A: timeout with ar_fallback_photo provided -> returns ar_fallback_photo (tested with maywind)
        t0 = time.perf_counter()
        with patch.object(server, "generate_photo_gemini", slow_photo):
            resp = self.client.post(
                "/api/photo",
                data={"ip_id": "maywind", "style": "doodle_2d"},
                files={
                    "photo": ("visitor.jpg", self.sample_jpg, "image/jpeg"),
                    "ar_fallback_photo": ("ar.png", self.sample_ar_png, "image/png"),
                },
            )
        dt = time.perf_counter() - t0
        self.assertEqual(resp.status_code, 200)
        body = resp.json()
        self.assertTrue(body["is_fallback"])
        self.assertIn("timeout", body["fallback_reason"])
        self.assertLess(dt, 0.9, f"Photo hard timeout did not trigger fast enough: {dt:.2f}s")
        decoded = base64.b64decode(body["image_base64"])
        with Image.open(io.BytesIO(decoded)) as img:
            self.assertEqual(img.size, (512, 512))
            self.assertEqual(img.getpixel((100, 100)), (35, 195, 95))

        # Case B: network error without ar_fallback_photo -> returns framed original photo, never 500
        async def broken_photo(*args: Any, **kwargs: Any) -> bytes:
            raise httpx.ConnectError("Simulated offline")

        for target_ip in ("maiya", "maywind"):
            with patch.object(server, "generate_photo_gemini", broken_photo):
                resp2 = self.client.post(
                    "/api/photo",
                    data={"ip_id": target_ip, "style": "plush_3d"},
                    files={"photo": ("visitor.jpg", self.sample_jpg, "image/jpeg")},
                )
            self.assertEqual(resp2.status_code, 200)
            body2 = resp2.json()
            self.assertTrue(body2["is_fallback"])
            self.assertIn("ConnectError", body2["fallback_reason"])
            with Image.open(io.BytesIO(base64.b64decode(body2["image_base64"]))) as img2:
                self.assertEqual(img2.format, "PNG")

    # ------------------------------------------------------------------
    # 4. 20-Shot Burst Stress Test + Concurrent 06 Reader Atomic Verification
    # ------------------------------------------------------------------
    def test_08_twenty_shot_burst_and_atomic_output(self) -> None:
        stop_event = threading.Event()
        reader_errors: List[str] = []
        reads_completed = [0]

        def printer_06_reader() -> None:
            photo_path = server.OUTPUT_DIR / "latest_photo.png"
            meta_path = server.OUTPUT_DIR / "latest_meta.json"
            while not stop_event.is_set():
                try:
                    if meta_path.is_file():
                        raw_meta = meta_path.read_text(encoding="utf-8")
                        meta_obj = json.loads(raw_meta)
                        if "ip_id" not in meta_obj or "disclaimer" not in meta_obj:
                            reader_errors.append("Incomplete meta JSON read")
                    if photo_path.is_file():
                        raw_png = photo_path.read_bytes()
                        with Image.open(io.BytesIO(raw_png)) as im:
                            im.verify()
                    reads_completed[0] += 1
                except PermissionError:
                    # Windows brief handle lock during os.replace is benign; retry next loop
                    pass
                except Exception as exc:
                    reader_errors.append(f"{type(exc).__name__}: {exc}")
                time.sleep(0.005)

        reader_thread = threading.Thread(target=printer_06_reader, daemon=True)
        reader_thread.start()

        latencies_ms: List[float] = []
        last_ip = ""
        last_quote = ""
        try:
            for idx in range(20):
                ip_id = EXPECTED_IPS[idx % len(EXPECTED_IPS)]
                style = "doodle_2d" if idx % 2 == 0 else "plush_3d"
                quote = f"连拍压测第{idx + 1}号记忆"
                last_ip = ip_id
                last_quote = quote
                t0 = time.perf_counter()
                resp = self.client.post(
                    "/api/photo",
                    data={"ip_id": ip_id, "style": style, "quote": quote},
                    files={"photo": (f"shot_{idx}.jpg", self.sample_jpg, "image/jpeg")},
                )
                latencies_ms.append((time.perf_counter() - t0) * 1000.0)
                self.assertEqual(resp.status_code, 200, f"Burst shot #{idx + 1} failed")
        finally:
            stop_event.set()
            reader_thread.join(timeout=2.0)

        self.assertEqual(reader_errors, [], f"06 reader encountered corrupt/partial files: {reader_errors}")
        self.assertGreater(reads_completed[0], 0)

        # Verify no leftover .tmp files
        leftover_tmp = list(server.OUTPUT_DIR.glob("*.tmp"))
        self.assertEqual(leftover_tmp, [], f"Leftover temp files found: {leftover_tmp}")

        # Verify final persisted state matches shot #20
        final_meta = self.client.get("/output/latest_meta.json").json()
        self.assertEqual(final_meta["ip_id"], last_ip)
        self.assertEqual(final_meta["quote"], last_quote)
        self.assertEqual(final_meta["disclaimer"], "文旅互动纪念，非新闻报道")
        self.assertEqual(final_meta["ai_label"], "AI 创意互动合影")

        latencies_sorted = sorted(latencies_ms)
        avg_ms = sum(latencies_ms) / len(latencies_ms)
        p95_ms = latencies_sorted[int(len(latencies_sorted) * 0.95) - 1]
        max_ms = latencies_sorted[-1]
        print(
            f"\n[STRESS 20-SHOT] 20/20 OK (7 IPs incl. maywind) | avg={avg_ms:.1f}ms p95={p95_ms:.1f}ms max={max_ms:.1f}ms "
            f"| 06_reader_checks={reads_completed[0]} errors=0"
        )

    # ------------------------------------------------------------------
    # 5. Compliance Redline & Full-Repo Static Hygiene Scanner
    # ------------------------------------------------------------------
    def test_09_compliance_redlines_and_hygiene(self) -> None:
        prompts_path = SERVER_DIR / "prompts.json"
        self.assertFalse(prompts_path.read_bytes().startswith(b"\xef\xbb\xbf"), "prompts.json must not have UTF-8 BOM")
        prompts_data = json.loads(prompts_path.read_text(encoding="utf-8"))

        # Check all 7 IPs + guide xiaowei exist
        self.assertEqual(set(prompts_data["ips"].keys()), set(EXPECTED_IPS))
        self.assertEqual(prompts_data["guide"]["ip_id"], "xiaowei")
        self.assertEqual(prompts_data["guide"]["ip_name"], "报童小纬")

        # Check mandatory redline statements
        self.assertEqual(prompts_data["compliance"]["disclaimer"], "文旅互动纪念，非新闻报道")
        self.assertEqual(prompts_data["compliance"]["ai_label"], "AI 创意互动合影")
        self.assertEqual(prompts_data["compliance"]["seagull_tip"], "道具油条，请勿投喂野生海鸥")
        self.assertIn("道具油条，请勿投喂野生海鸥", prompts_data["ips"]["abai"]["fallback_speech"])
        self.assertIn("绝不算命", prompts_data["ips"]["xuanqing"]["persona"])
        self.assertIn("登州路现打散啤", prompts_data["ips"]["maiya"]["fallback_speech"])
        self.assertEqual(prompts_data["ips"]["maywind"]["ip_name"], "五月的风")
        self.assertNotIn("?", prompts_data["ips"]["maywind"]["fallback_speech"])

        # Ensure all asset filenames in LocalAiServer are pure ASCII (English paths)
        for path in SERVER_DIR.rglob("*"):
            if "venv" in path.parts:
                continue
            rel = str(path.relative_to(SERVER_DIR))
            self.assertTrue(rel.isascii(), f"Non-ASCII path found under LocalAiServer/: {rel}")

    def test_10_repo_wide_static_compliance_scan(self) -> None:
        scan_dirs = [
            SERVER_DIR,
            REPO_ROOT / "UnityApp" / "Assets" / "Scripts",
            REPO_ROOT / "UnityApp" / "Assets" / "Editor",
        ]
        text_exts = {".py", ".json", ".cs", ".bat", ".txt", ".example", ".asmdef"}
        skip_dirs = {"venv", "__pycache__", ".git", "output"}

        disclaimer_hits = 0
        seagull_tip_hits = 0
        scanned_files = 0

        for root_dir in scan_dirs:
            if not root_dir.exists():
                continue
            for tf in root_dir.rglob("*"):
                if not tf.is_file():
                    continue
                if any(part in skip_dirs for part in tf.parts):
                    continue
                if tf.name == ".env":
                    continue
                if tf.suffix.lower() not in text_exts and tf.name != ".env.example":
                    continue
                scanned_files += 1
                raw = tf.read_bytes()
                rel = str(tf.relative_to(REPO_ROOT))
                self.assertFalse(raw.startswith(b"\xef\xbb\xbf"), f"UTF-8 BOM found in {rel}")
                text = raw.decode("utf-8")
                low = text.lower()

                for bad in FORBIDDEN_BRAND_AND_DIALECT:
                    self.assertNotIn(bad, low, f"Forbidden beer brand or dialect term found in {rel}")

                self.assertIsNone(
                    re.search(r"AIza[0-9A-Za-z_\-]{20,}", text),
                    f"Potential hardcoded Google API key found in {rel}",
                )
                self.assertIsNone(
                    re.search(r"sk-[0-9A-Za-z]{20,}", text),
                    f"Potential hardcoded secret key found in {rel}",
                )

                for lineno, line in enumerate(text.splitlines(), 1):
                    for kw in FORTUNE_KEYWORDS:
                        if kw in line:
                            is_negation = any(neg in line for neg in FORTUNE_NEGATIONS)
                            self.assertTrue(
                                is_negation,
                                f"Unnegated fortune-telling keyword '{kw}' found in {rel}:{lineno}: {line.strip()}",
                            )

                if "文旅互动纪念，非新闻报道" in text:
                    disclaimer_hits += 1
                if "请勿投喂" in text:
                    seagull_tip_hits += 1

        self.assertGreaterEqual(scanned_files, 15)
        self.assertGreaterEqual(disclaimer_hits, 2, "Compliance disclaimer missing from backend/frontend")
        self.assertGreaterEqual(seagull_tip_hits, 2, "Abai seagull tip missing from backend/frontend")


if __name__ == "__main__":
    suite = unittest.defaultTestLoader.loadTestsFromTestCase(TestLocalAiServer)
    runner = unittest.TextTestRunner(verbosity=2)
    result = runner.run(suite)
    sys.exit(0 if result.wasSuccessful() else 1)
