"""Continuous preview tests with in-memory events. Never open a camera or a browser."""
import array
import threading
import time
import unittest
import uuid
from concurrent.futures import ThreadPoolExecutor
from unittest.mock import Mock, patch

from knock.__main__ import Station, Signal, Busy
from knock.live_worker import VisualTurn
from knock.preview import Preview, SOURCE
from knock.script import SCRIPTS


class StreamDevice:
    """Synthetic stream also used with real JPEG fixtures by tools/graphics/live_screens."""
    ready = True

    def __init__(self):
        self.frames = ["/9j/first", "/9j/second"]
        self.stopped = False
        self.admit = False
        self.enter = False
        self.break_view = False
        self.decline = False
        self.counter = 0
        self.count = 3
        self.offering = threading.Event()

    def stream(self, session):
        while session.alive():
            seq, op = session.command()
            self.counter += 1
            packet = {"seq": seq, "jpeg": self.frames[self.counter % 2]}
            if op == "listen":
                packet["marker"] = "ready"
                if self.enter:
                    packet["result"] = {"event": "double_knock"}
            elif op == "party":
                packet["result"] = {"event": "group", "count": self.count, "pose": "wave"}
            elif op == "talk":
                packet["result"] = {"event": "answered", "heard": ["关掉摄像头" if self.decline else "随便"]}
            elif op == "booth":
                packet.update(marker="live" if self.admit else "consenting",
                              checks=[100]*(self.count-1) + [100 if self.admit else 35])
            elif op in {"push", "fist", "palm", "wave"}:
                packet.update(marker="hold", checks=[100], result={"event": "hand"})
            if not self.break_view:
                session.accept(packet)
                if op == "booth":
                    self.offering.set()
            time.sleep(.015)
        self.stopped = True


class PreviewTests(unittest.TestCase):
    def setUp(self):
        self.key, self.sid = str(uuid.uuid4()), str(uuid.uuid4())
        self.device = StreamDevice()
        self.app = Station(self.device, "board")
        self.addCleanup(self.close)

    def act(self, op, **extra):
        return self.app.act(op, self.key, self.sid, **extra)

    def close(self):
        viewer = self.app.viewer
        self.act("reset")
        if viewer:
            viewer.worker.join(1)
            self.assertFalse(viewer.worker.is_alive())

    def test_latest_frame_only_stale_seq_and_close(self):
        p = Preview(None, "abc")
        p.accept({"seq": 0, "jpeg": "/9j/first"})
        p.accept({"seq": 0, "jpeg": "/9j/last"})
        p.accept({"seq": 7, "jpeg": "/9j/other"})
        self.assertEqual(p.view(None), dict(jpeg="/9j/last", serial=2))
        p.updated -= 1
        self.assertEqual(p.view(None), {"waiting": True})
        p.close()
        self.assertTrue(p.view(None)["closed"])
        self.assertIsNone(p.frame)

    def test_one_viewer_only_and_camera_opt_out(self):
        self.assertEqual(self.act("view"), {"event": "view"})
        other = str(uuid.uuid4())
        self.assertTrue(self.app.view(other)["closed"])
        with self.assertRaises(Busy):
            self.app.act("view", other, str(uuid.uuid4()))  # another group's page
        self.act("tap")
        self.device.decline = True
        flags = {"noCamera": True, "noPhoto": True}
        self.assertEqual(self.act("talk", round=1), {"event": "declined", **flags, "session": flags})
        self.assertTrue(self.app.view(self.key)["closed"])
        self.assertEqual(self.act("view")["event"], "unavailable")
        self.assertNotIn("jpeg", str(self.app.status()))
        for op in ("gesture", "booth"):
            self.assertEqual(self.act(op)["event"], "consent_required")
        self.assertEqual(self.act("party")["count"], 0)
        self.act("stamp")
        # The next resident of this group never turns the camera back on.
        following = str(uuid.uuid4())
        self.assertEqual(self.app.act("view", following, self.sid)["event"], "unavailable")
        self.device.enter = True
        self.assertEqual(self.app.act("tap", following, self.sid)["session"], flags)
        self.assertIsNone(self.app.viewer and self.app.viewer.alive() or None)

    def test_dropped_preview_falls_back_to_board_capture(self):
        self.device.sense = Mock(return_value={"event": "answered", "heard": ["随便"]})
        self.act("view")
        self.act("tap")
        viewer = self.app.viewer
        viewer.touched -= 10  # the page stopped polling the preview
        result = self.act("talk", round=0)
        self.assertEqual(result["event"], "answered")
        self.assertEqual(self.device.sense.call_args[0][0], "talk")
        self.assertIsNone(self.app.viewer)
        self.assertFalse(viewer.worker.is_alive())
        self.assertEqual(self.act("view"), {"event": "view"})
        self.assertIsNot(self.app.viewer, viewer)

    def test_door_preview_replaces_previous_visit_without_busy(self):
        self.act("view")
        self.act("tap")
        self.act("talk", round=0, choice=2)
        old = self.app.viewer
        # A cancelled sensor of the previous visit may still be winding down.
        lingering = Signal("gesture")
        lingering.set()
        self.app.active[self.key] = lingering
        door = str(uuid.uuid4())
        self.assertEqual(self.app.act("outside", door, self.sid), {"event": "outside"})
        self.assertEqual(self.app.act("view", door, self.sid), {"event": "view"})
        self.assertTrue(old.closed)
        self.assertEqual(self.app.viewer.key, door)
        self.device.enter = True
        self.assertEqual(self.app.act("listen", door, self.sid)["event"], "open")
        self.app.active.pop(self.key)
        self.key = door

    def test_preview_knock_greeting_talk_and_gesture(self):
        self.act("view")
        self.device.enter = True
        opened = self.act("listen")
        self.assertEqual(opened["entry"], "microphone")
        self.assertEqual(self.act("party")["opening"]["id"], "trio")
        for index in range(3):
            reply = self.act("talk", round=index)
            self.assertIn(reply["card"], SCRIPTS[opened["resident"]]["cards"])
        self.assertEqual(self.act("gesture"), {"event": "done"})
        self.assertEqual(self.act("stamp")["stamp"]["response"], "hand")
        self.assertTrue(self.app.view(self.key)["closed"])
        self.assertEqual(self.act("view")["event"], "unavailable")

    def test_visible_before_agreement_and_expires_without_shutter(self):
        self.act("view")
        self.act("tap")
        self.act("talk", round=1, choice=2)
        with ThreadPoolExecutor(1) as worker:
            pending = worker.submit(self.act, "booth")
            try:
                self.assertTrue(self.device.offering.wait(1))
                self.assertIn("jpeg", self.app.view(self.key))
                self.assertNotIn("jpeg", self.app.feedback(self.key))
                self.device.admit = True
                end = time.monotonic() + 1
                while "jpeg" not in (packet := self.app.feedback(self.key)) and time.monotonic() < end:
                    time.sleep(.01)
                self.assertEqual(packet["checks"], [100]*3)
                self.assertIn("jpeg", packet)
                self.assertNotIn("jpeg", self.app.feedback(str(uuid.uuid4())))
                self.assertNotIn("jpeg", str(self.app.status()))
                self.device.break_view = True
                time.sleep(.75)
                self.assertEqual(self.app.feedback(self.key)["marker"], "paused")
                self.assertTrue(self.app.view(self.key)["waiting"])
            finally:
                self.act("unview")
            self.assertEqual(pending.result(timeout=1), {"event": "cancelled"})
        self.assertEqual(self.app.feedback(self.key), {"marker": ""})
        self.assertTrue(self.app.view(self.key)["closed"])
        self.assertNotIn("/9j/", repr(self.app.visits))

    def test_reset_closes_stream_and_active_listener(self):
        self.act("view")
        viewer = self.app.viewer
        with ThreadPoolExecutor(1) as worker:
            pending = worker.submit(self.act, "listen")
            end = time.monotonic() + 1
            while not self.app.feedback(self.key)["marker"] and time.monotonic() < end:
                time.sleep(.01)
            self.act("reset")
            self.assertEqual(pending.result(timeout=1), {"event": "cancelled"})
        viewer.worker.join(1)
        self.assertTrue(self.device.stopped)
        self.assertIsNone(viewer.frame)
        self.assertFalse(self.app.visits)
        self.assertFalse(self.app.sessions)

    def test_stable_pose_required_and_not_attributed_to_spectator(self):
        for total, extra, ok in [(4, False, False), (9, False, True), (12, True, False)]:
            turn = VisualTurn("party")
            boxes = [(.5, .38, .15, .2)] + ([(.05, .15, .06, .09)] if extra else [])
            pts = [(330, 215)]*21
            shapes = [("palm" if i < total else "", 50) for i in range(12)]
            with patch("knock.live_worker.principal_hand", return_value=pts), \
                    patch("knock.live_worker.hand_shape", side_effect=shapes):
                for i in range(12):
                    data = turn.update(boxes, [], [], "", 640, 480, i*.09)
            self.assertEqual(data["result"].get("pose") == "palm", ok)

    def test_combined_worker_compiles_without_local_package_on_board(self):
        compile(SOURCE, "stage", "exec")
        self.assertNotIn("from .party import ACTION, HOLD, Booth, attendance", SOURCE)
        self.assertIn("def privacy_masks(", SOURCE)


class FeedbackTests(unittest.TestCase):
    def test_level_captions_and_cancellation(self):
        signal = Signal("talk")
        turn = signal.turn = Mock(parts=[])
        turn.feed.return_value = False
        signal.report("speaking")
        for value, expected in [(0, 0.), (2000, .5), (15000, 1.)]:
            signal.audio(array.array("h", [value, -value]*512).tobytes())
            self.assertAlmostEqual(signal.hints()["level"], expected)
        signal.caption("<|zh|>" + "青岛！"*20)
        self.assertEqual(signal.hints()["heard"], "青岛"*15)
        signal.caption("我的手机号123456")
        self.assertEqual(signal.hints()["heard"], "")
        signal.report("thinking")
        self.assertEqual(signal.hints()["level"], 0)
        signal.set()
        signal.caption("迟到的转写")
        signal.audio(bytes(2048))
        self.assertEqual(signal.hints(), {"marker": ""})
        self.assertEqual(signal.heard, "")
        self.assertEqual(turn.feed.call_count, 3)
        for op in ("listen", "party", "booth", "gesture"):
            signal = Signal(op)
            signal.caption("不能显示")
            self.assertNotIn("heard", signal.hints())
            self.assertNotIn("level", signal.hints())

    def test_live_caption_scoped_to_active_visit_never_in_status_or_visit(self):
        arrived, release = threading.Event(), threading.Event()

        def listen(op, stop):
            stop.report("speaking")
            stop.caption("你好青岛！")
            arrived.set()
            release.wait(1)
            return {"event": "answered", "heard": ["你好青岛"]}

        app = Station(Mock(ready=True, sense=listen))
        key, sid = str(uuid.uuid4()), str(uuid.uuid4())
        app.act("tap", key, sid)
        with ThreadPoolExecutor(1) as worker:
            pending = worker.submit(app.act, "talk", key, sid, round=0)
            try:
                self.assertTrue(arrived.wait(1))
                self.assertEqual(app.feedback(key)["heard"], "你好青岛")
                self.assertNotIn("heard", app.feedback(sid))
                self.assertNotIn("你好青岛", str(app.status()))
            finally:
                release.set()
            self.assertEqual(pending.result(timeout=2)["heard"], ["你好青岛"])
        self.assertEqual(app.feedback(key), {"marker": ""})
        self.assertNotIn("你好青岛", repr((app.sessions, app.visits)))


class StreamBrowser:
    """Lazy adapter for the separate live_screens tool; no Edge dependency for backend tests."""
    @classmethod
    def setUpClass(cls):
        from tests.test_browser import BrowserTests
        cls.base = BrowserTests
        cls.base.setUpClass()

    @classmethod
    def tearDownClass(cls):
        cls.base.tearDownClass()

    def __new__(cls, _scenario):
        return cls.base()
