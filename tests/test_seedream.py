"""Synthetic frames and local doubles only. Never use the exhibit's credentials."""
import base64
import io
import json
import time
import unittest
import uuid
from concurrent.futures import ThreadPoolExecutor
from threading import Event
from unittest.mock import Mock, patch

from PIL import Image

from knock.__main__ import Signal, Station
from knock.script import RING
from knock.seedream import ENDPOINT, PORTRAITS, Seedream


def two_colours():
    frame = Image.new("RGB", (80, 60), "red")
    frame.paste("blue", (0, 0, 40, 60))
    output = io.BytesIO()
    frame.save(output, format="JPEG")
    return output.getvalue()


JPEG = two_colours()
FRAME = base64.b64encode(JPEG).decode()


class SeedreamTests(unittest.TestCase):
    def test_agent_plan_receives_only_frame_and_correct_resident(self):
        opener = Mock()
        with patch("knock.seedream.setting", side_effect=lambda name, default="": default or "fixture"):
            engine = Seedream(opener=opener)
        for key in RING:
            opener.return_value = io.BytesIO(json.dumps({"data": [{"b64_json": FRAME}]}).encode())
            self.assertEqual(engine.generate(FRAME, key, 2), JPEG)
            request = opener.call_args.args[0]
            self.assertEqual(request.full_url, ENDPOINT)
            self.assertIn("/api/plan/v3/", ENDPOINT)
            self.assertEqual(request.get_header("Authorization"), "Bearer fixture")
            body = json.loads(request.data)
            self.assertEqual(body["model"], "doubao-seedream-5.5")
            self.assertEqual(body["response_format"], "b64_json")
            self.assertIn("2位游客", body["prompt"])
            visitor, ip = body["image"]
            self.assertTrue(visitor.startswith("data:image/jpeg;base64,"))
            with Image.open(io.BytesIO(base64.b64decode(visitor.split(",")[1]))) as frame:
                self.assertGreater(frame.getpixel((12, 24))[0], 240)
                self.assertGreater(frame.getpixel((68, 24))[2], 240)
            self.assertEqual(base64.b64decode(ip.split(",")[1]), (PORTRAITS / (key+".png")).read_bytes())

    def test_unconfigured_noop_and_failed_response_no_retry_or_url_fetch(self):
        opener = Mock()
        with patch("knock.seedream.setting", return_value=""):
            engine = Seedream(opener=opener)
        self.assertIsNone(engine.generate(FRAME, "gull", 1))
        opener.assert_not_called()
        engine.api_key = "fixture"
        for item in ({"url": "https://example.invalid"}, {"b64_json": "!"}, {"b64_json": "YWJj"}):
            opener.return_value = io.BytesIO(json.dumps({"data": [item]}).encode())
            self.assertIsNone(engine.generate(FRAME, "gull", 1))
        self.assertEqual(opener.call_count, 3)


class ShutterTests(unittest.TestCase):
    def setUp(self):
        self.engine = Mock(enabled=True)
        self.engine.generate.return_value = JPEG
        self.app = Station(mode="board", tts=None, seedream=self.engine)
        self.key, self.sid = str(uuid.uuid4()), str(uuid.uuid4())
        self.resident = self.app.act("tap", self.key, self.sid)["resident"]
        self.signal = self.app.active[self.key] = Signal("booth")
        self.visit = self.app.visits[self.key]

    def deliver(self, checks=(100,100)):
        self.signal.pose(dict(marker="live", jpeg=FRAME, checks=checks))
        return self.app.feedback(self.key)

    def shutter(self):
        result = self.app.act("shutter", self.key, self.sid)
        self.app.active.pop(self.key)
        return result.get("seedream")

    def draw(self):
        return self.app.portrait(self.key, self.sid, FRAME, True)

    def test_incomplete_or_stale_feedback_cannot_be_submitted(self):
        # One confirmed person is sufficient. A frame with nobody confirmed
        # remains ineligible for the countdown receipt.
        self.assertNotIn("jpeg", self.deliver([99,99]))
        self.assertIsNone(self.signal.shutter())
        self.deliver()
        self.signal.pose(dict(marker="paused"))
        self.assertIsNone(self.signal.shutter())
        self.deliver()
        with patch("knock.__main__.time.monotonic", return_value=time.monotonic()+2):
            self.assertFalse(self.shutter())
        self.assertRaises(PermissionError, self.draw)
        self.engine.generate.assert_not_called()

    def test_proof_is_one_use_and_bound_to_exact_displayed_frame(self):
        self.deliver()
        self.assertRaises(PermissionError, self.draw)
        self.signal.pose(dict(marker="live", jpeg=FRAME+"later", checks=[100,100]))
        self.assertTrue(self.shutter())
        self.assertNotIn(FRAME, str(self.app.status()))
        self.assertNotIn(FRAME, repr(self.visit))
        for sid, frame, consent in [(self.sid,FRAME,1), (self.sid,FRAME,False),
                                    ("another",FRAME,True), (self.sid,FRAME+"later",True)]:
            self.assertRaises(PermissionError, self.app.portrait, self.key, sid, frame, consent)
        self.assertEqual(self.draw(), JPEG)
        self.assertRaises(PermissionError, self.draw)
        self.engine.generate.assert_called_once_with(FRAME, self.resident, 2)

    def test_expiry_and_opt_out(self):
        self.deliver()
        self.shutter()
        self.app.sessions[self.sid].decline(False)
        self.assertRaises(PermissionError, self.draw)
        self.app._expire(time.monotonic()+30)
        self.assertIsNone(self.visit.photo_proof)
        self.engine.generate.assert_not_called()

    def test_reset_drops_slow_result_and_concurrent_duplicate(self):
        self.deliver()
        self.shutter()
        started, release = Event(), Event()

        def generate(*_):
            started.set()
            release.wait(3)
            return JPEG

        self.engine.generate.side_effect = generate
        with ThreadPoolExecutor(1) as pool:
            job = pool.submit(self.draw)
            self.assertTrue(started.wait(2))
            self.assertIsNone(self.draw())
            self.app.act("reset", self.key, self.sid)
            release.set()
            self.assertIsNone(job.result(2))
            self.engine.generate.assert_called_once()

    def test_no_generation_in_demo_or_hardware_mode(self):
        for mode in ("demo", "hardware"):
            self.assertFalse(Station(mode=mode, tts=None, seedream=self.engine).status()["seedream"])
