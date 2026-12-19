import json
import threading
import os
import time
import tempfile
from pathlib import Path
import unittest
import uuid
from concurrent.futures import ThreadPoolExecutor
from http.client import HTTPConnection
from unittest.mock import patch

from knock.__main__ import APP, ASSETS, Handler, Station, StationServer, asset
from knock.board import Busy
from knock.sensors import DoubleKnock, Gesture, board_busy, is_palm
from knock.script import SCRIPTS, RING
from tools.launch import running


class Signals(unittest.TestCase):
    def test_two_hits_only(self):
        def run(pattern):
            gate = DoubleKnock()
            return sum(gate.feed(x) for x in [120]*60 + pattern + [150]*20)

        hit = [2900, 1800, 800]
        self.assertEqual(run(hit + [120]*34 + hit), 1)
        for pattern in ([], hit, [1700]*250, hit+[100]*5+hit, hit+[100]*84+hit,
                        [14000]+[100]*40+hit, [2000]*22+[120]*32+hit):
            self.assertEqual(run(pattern), 0)

    def test_palm_landmark_geometry(self):
        pts = [0]*71
        pts[8+3*9+1] = 46
        for tip in (8, 12, 16, 20):
            pts[8+(tip-2)*3+1] = 60
            pts[8+tip*3+1] = 92
        self.assertTrue(is_palm(pts))
        for tip in (8, 12, 16):
            pts[8+tip*3+1] = 38
        self.assertFalse(is_palm(pts))
        self.assertFalse(is_palm([]))


def landmarks(kind="palm", x=100, scale=1):
    coords=[(x,200)]*21
    coords[9]=(x,200-50*scale)
    for j,tip in enumerate((8,12,16,20)):
        extended=kind=="palm" or (kind=="peace" and j<2)
        offset=(j-1.5)*14*scale
        coords[tip-2]=(x+offset,200-58*scale)
        if kind=="peace" and extended:
            offset=(j-.5)*36*scale
        coords[tip]=(x+offset,200-(91 if extended else 42)*scale)
    return coords


class MotionTests(unittest.TestCase):
    def test_lost_frames_do_not_count_or_transfer_a_hold(self):
        g=Gesture("palm")
        palm=landmarks()
        for n in range(30):
            self.assertIsNone(g.feed(palm,n*.1))
        self.assertIsNone(g.feed([],3.0))
        self.assertIsNone(g.feed(palm,3.1))
        self.assertLess(g.percent,100)
        self.assertEqual(g.feed(palm,3.22),"hand")
        g=Gesture("fist")
        fist=landmarks("fist")
        for n in range(30):
            self.assertIsNone(g.feed(fist,n*.1))
        self.assertIsNone(g.feed([(x,y+180) for x,y in fist],3.0))
        self.assertEqual(g.percent,0)

    def test_static_and_moving_hands(self):
        def recognize(action, samples):
            pattern=Gesture(action)
            return [event for i,hand in enumerate(samples) if (event:=pattern.feed(hand,i*.1))]

        palm, fist, v_sign=landmarks(),landmarks("fist"),landmarks("peace")
        for op,hand in (("fist",fist),("palm",palm)):
            self.assertNotIn("hand",recognize(op,[hand]*30))
            self.assertIn("hand",recognize(op,[hand]*31))
            self.assertEqual(recognize(op,[hand]*3),[])
            self.assertEqual(recognize(op,[hand]*3+[[]]+[hand]*3),[])
        self.assertEqual(recognize("fist",[palm]*10),[])
        self.assertIn("first",recognize("choice",[fist]*32))
        self.assertIn("second",recognize("choice",[palm]*32))
        self.assertEqual(recognize("push",[palm]*15),[])
        self.assertIn("hand",recognize("push",[landmarks(scale=k) for k in [1,1.03,1.09,1.18,1.21]+[1.21]*31]))
        self.assertEqual(recognize("wave",[landmarks(x=k) for k in range(100,200,10)]),[])
        self.assertIn("hand",recognize("wave",[landmarks(x=k) for k in (100,120,155,132,108)+(108,)*32]))
        for hand in (palm,fist,[]):
            self.assertEqual(recognize("peace",[hand]*20),[])
        self.assertEqual(recognize("peace",[v_sign]*10),[])
        self.assertEqual(recognize("peace",[v_sign]*30),[])
        self.assertIn("consent",recognize("peace",[v_sign]*31))
        distant=landmarks("peace")
        distant[8],distant[12]=(88.5,109),(111.5,109)
        self.assertIn("consent",recognize("peace",[distant]*31))
        closed=landmarks("peace")
        closed[8],closed[12]=(94,109),(106,109)
        self.assertFalse(recognize("peace",[closed]*25))
        thumbs=landmarks("fist")
        thumbs[4]=(38,135)
        self.assertFalse(recognize("fist",[thumbs]*12))
        self.assertFalse(recognize("peace",[landmarks("peace",x) for x in (100,350)*15]))

    def test_busy_marker_is_owned_and_released(self):
        with tempfile.TemporaryDirectory() as directory:
            path=Path(directory)/"busy"
            with self.assertRaises(RuntimeError):
                with board_busy(path):
                    self.assertEqual(path.read_text(),str(os.getpid()))
                    raise RuntimeError
            self.assertFalse(path.exists())
            path.write_text("foreign")
            with self.assertRaises(FileExistsError):
                with board_busy(path):
                    pass
            self.assertEqual(path.read_text(),"foreign")
            path.unlink()
            with board_busy(path):
                path.write_text("new_owner")
            self.assertEqual(path.read_text(),"new_owner")


def uid():
    return str(uuid.uuid4())


class Simulated:
    ready = True

    def __init__(self):
        self.calls = []
        self.heard = []
        self.motion = {"event": "hand"}
        self.count = 2

    def sense(self, action, stop):
        self.calls.append(action)
        if action == "listen":
            return {"event": "double_knock"}
        if action == "party":
            return {"event": "group", "count": self.count, "pose": "wave", "cue": "blue"}
        if action == "talk":
            return {"event": "answered", "heard": self.heard}
        if action == "booth":
            return {"event": "timeout"}
        return self.motion


class SessionTests(unittest.TestCase):
    def setUp(self):
        self.sid, self.key = uid(), uid()
        self.sensor = Simulated()
        self.live = Station(self.sensor, "desktop")
        self.demo = Station()

    def test_ring_from_every_start_including_last_to_first(self):
        self.assertEqual(RING, ["gull", "wind", "taoist", "brewer"])
        for start in range(4):
            sid = uid()
            order = RING[start:]+RING[:start]
            with patch("knock.encounter.secrets.choice", return_value=order[0]) as pick:
                for i, resident in enumerate(order):
                    key = uid()
                    entry = self.demo.act("demo", key, sid)
                    self.assertEqual(entry["resident"], resident)
                    self.assertEqual(entry["from"], order[i-1] if i else None)
                    self.assertIs(entry["first"], i == 0)
                    self.assertEqual(self.demo.act("tap", key, sid), entry)
                    party = self.demo.act("party", key, sid)
                    self.assertEqual(party["opening"]["id"], "from."+order[i-1] if i else "hello")
                    for n in range(3):
                        result = self.demo.act("talk", key, sid, round=n)
                        self.assertEqual(result["event"], "answered")
                    stamp = self.demo.act("stamp", key, sid)
                    self.assertEqual(stamp["session"]["met"], order[:i+1])
                    self.assertEqual(len(set(stamp["session"]["cards"])), (i+1)*3)
                    self.assertEqual(stamp["next"], order[i+1] if i < 3 else None)
                    self.assertIs(stamp["finale"], i == 3)
                    if i < 3:
                        self.demo.act("outside", uid(), sid)
                pick.assert_called_once_with(RING)
                with self.assertRaises(ValueError):
                    self.demo.act("tap", uid(), sid)
            self.demo.act("reset", key, sid)
            self.assertNotIn(sid, self.demo.sessions)
            self.assertFalse(self.demo.visits)

    def test_manual_jump_skips_previously_met_residents(self):
        for requested, expected, following in (("wind", "wind", "taoist"), ("gull", "gull", "taoist"),
                                                ("wind", "taoist", "brewer")):
            key = uid()
            entry = self.demo.act("tap", key, self.sid, resident=requested)
            self.assertEqual(entry["resident"], expected)
            self.assertEqual(self.demo.act("stamp", key, self.sid)["next"], following)

    def test_party_openings_and_referral_override(self):
        for n, tag in ((0, "hello"), (1, "hello"), (2, "pair"), (3, "trio"), (4, "hello"), (True, "hello")):
            sid, key = uid(), uid()
            self.sensor.count = n
            entry = self.live.act("listen", key, sid)
            self.assertEqual(entry["entry"], "microphone")
            group = self.live.act("party", key, sid)
            self.assertEqual(group["count"], n if type(n) is int and n in range(4) else 0)
            self.assertEqual(group["opening"]["id"], tag)
            self.live.act("stamp", key, sid)
            key = uid()
            self.live.act("tap", key, sid)
            group = self.live.act("party", key, sid)
            self.assertEqual(group["opening"]["id"], "from."+entry["resident"])

    def test_rehearsal_and_manual_answers_do_not_use_hardware(self):
        demo = Station(self.sensor, "demo")
        for key in RING:
            visit, sid = uid(), uid()
            demo.act("demo", visit, sid, resident=key)
            demo.act("party", visit, sid)
            for i, item in enumerate(SCRIPTS[key]["rounds"]):
                for choice, word in enumerate(item["choices"]):
                    result = demo.act("talk", visit, sid, round=i, choice=choice)
                    self.assertEqual(result["heard"], [word])
                    self.assertIn(result["path"], ("branch", "quiz"))
                self.assertEqual(demo.act("talk", visit, sid, round=i, choice=2)["path"], "silent")
            self.assertEqual(demo.act("gesture", visit, sid)["event"], "done")
            self.assertEqual(demo.act("booth", visit, sid)["event"], "unavailable")
            self.assertEqual(demo.act("stamp", visit, sid)["stamp"]["response"], "demo")
        self.assertEqual(demo.act("listen", uid(), uid())["event"], "unavailable")
        self.assertFalse(self.sensor.calls)

    def test_validation_and_session_isolation(self):
        key, sid = self.key, self.sid
        for op in ("party", "stamp", "gesture", "booth", "talk"):
            with self.assertRaises(ValueError):
                self.live.act(op, key, sid, round=0)
        self.assertFalse(self.live.sessions)
        for op in ("demo", "tap"):
            with self.assertRaises(ValueError):
                self.live.act(op, key, sid, resident="wind")
        self.live.act("tap", key, sid)
        for op in ("tap", "party", "stamp", "cancel", "unview", "outside"):
            with self.assertRaises(ValueError):
                self.live.act(op, key, uid())
        for bad in (True, -1, 3, 1.5, "1"):
            with self.assertRaises(ValueError):
                self.live.act("talk", key, sid, round=bad)
            with self.assertRaises(ValueError):
                self.live.act("talk", key, sid, round=1, choice=bad)
        with self.assertRaises(ValueError):
            self.live.act("talk", key, sid)
        with self.assertRaises(ValueError):
            self.live.act("party", key, sid, choice=0)
        self.assertFalse(self.sensor.calls)

    def test_reset_only_clears_this_group_and_rejects_late_stamp(self):
        self.demo.act("tap", self.key, self.sid)
        other_key, other_sid = uid(), uid()
        self.demo.act("tap", other_key, other_sid)
        self.demo.act("talk", self.key, self.sid, round=1)
        self.demo.act("stamp", self.key, self.sid)
        self.demo.act("reset", uid(), self.sid)
        self.assertEqual(list(self.demo.sessions), [other_sid])
        self.assertEqual(list(self.demo.visits), [other_key])
        self.assertEqual(self.demo.status()["state"]["completed"], 0)
        with self.assertRaises(ValueError):
            self.demo.act("stamp", self.key, self.sid)
        self.assertTrue(self.demo.act("tap", self.key, self.sid)["first"])

    def test_outside_starts_after_farewell_and_retries_do_not_extend_it(self):
        app, key, sid = self.demo, self.key, self.sid
        next_visit = uid()
        with patch("knock.__main__.time.monotonic", return_value=50) as now:
            app.act("tap", key, sid, resident="gull")
            receipt = app.act("stamp", key, sid)
            now.return_value = 170
            app.cleanup()
            self.assertIn(sid, app.sessions)
            self.assertEqual(app.act("outside", next_visit, sid), {"event": "outside"})
            now.return_value = 259.99
            app.act("outside", next_visit, sid)
            app.act("view", next_visit, sid)
            app.act("listen", next_visit, sid)
            app.act("tap", key, sid)
            self.assertEqual(app.act("stamp", key, sid), receipt)
            now.return_value = 260
            app.cleanup()
            self.assertFalse(app.visits)
            self.assertFalse(app.sessions)

    def test_knocking_before_expiry_stops_countdown_and_abandoned_visit_expires(self):
        with patch("knock.__main__.time.monotonic", return_value=10) as now:
            self.demo.act("tap", self.key, self.sid, resident="brewer")
            self.demo.act("stamp", self.key, self.sid)
            self.demo.act("outside", uid(), self.sid)
            now.return_value = 99
            self.assertEqual(self.demo.act("tap", uid(), self.sid)["resident"], "gull")
            now.return_value = 250
            self.demo.cleanup()
            self.assertIn(self.sid, self.demo.sessions)
            now.return_value = 99 + self.demo.IDLE_SECONDS
            self.demo.cleanup()
            self.assertFalse(self.demo.sessions)
            self.assertFalse(self.demo.visits)

    def test_bounded_history_and_late_retries(self):
        self.demo.MAX_SESSIONS = 2
        self.demo.MAX_VISITS = 2
        self.demo.act("tap", self.key, self.sid)
        for _ in range(4):
            self.demo.act("tap", uid(), uid())
        self.assertEqual(len(self.demo.sessions), 2)
        self.assertEqual(len(self.demo.visits), 2)
        with self.assertRaises(ValueError):
            self.demo.act("stamp", self.key, self.sid)

    def test_stamp_is_atomic_and_snapshots_cards_and_notes(self):
        key, sid = self.key, self.sid
        self.demo.act("tap", key, sid, resident="wind")
        for choice in (0, 1, 1):
            self.demo.act("talk", key, sid, round=2, choice=choice)
        with ThreadPoolExecutor(6) as workers:
            results = list(workers.map(lambda _: self.demo.act("stamp", key, sid), range(24)))
        self.assertTrue(all(result == results[0] for result in results))
        stamp = results[0]["stamp"]
        self.assertRegex(stamp["code"], "^QD-[A-F0-9]{6}$")
        self.assertRegex(stamp["date"], r"^\d{4}-\d{2}-\d{2}$")
        self.assertEqual(stamp["resident"], "wind")
        self.assertEqual(stamp["note"], SCRIPTS["wind"]["stamp"]["notes"][1])
        self.demo.act("demo", uid(), sid)
        self.assertEqual(self.demo.act("stamp", key, sid)["session"],
                         {"met": ["wind"], "cards": ["wind-3h"], "noCamera": False, "noPhoto": False})
        self.assertEqual(self.demo.status()["state"]["completed"], 1)
        with self.assertRaises(ValueError):
            self.demo.act("talk", key, sid, round=1)

    def test_motion_mapping_and_stamp_result(self):
        for resident in RING:
            for seen in (True, False, None):
                key, sid = uid(), uid()
                with patch("knock.encounter.secrets.choice", return_value=resident):
                    self.live.act("tap", key, sid)
                self.sensor.motion = {"event": "timeout", "seen": seen} if seen is not None else {"event": "hand"}
                response = self.live.act("gesture", key, sid)
                self.assertEqual(self.sensor.calls[-1], SCRIPTS[resident]["gesture"])
                self.assertEqual(response, self.sensor.motion if seen is not None else {"event": "done"})
                self.assertEqual(self.live.act("stamp", key, sid)["stamp"]["response"],
                                 "skip" if seen is not None else "hand")

    def test_decline_any_round_and_manual_skip_do_not_restore_consent(self):
        for n in range(3):
            for no_camera in (False, True):
                key, sid = uid(), uid()
                self.live.act("tap", key, sid)
                self.sensor.heard = ["关掉摄像头" if no_camera else "不拍照"]
                flags = {"noCamera": no_camera, "noPhoto": True}
                self.assertEqual(self.live.act("talk", key, sid, round=n),
                                 {"event": "declined", **flags, "session": flags})
                self.assertEqual(self.live.act("talk", key, sid, round=n, choice=2)["path"], "silent")
                for op in ("photo", "peace", "booth"):
                    self.assertEqual(self.live.act(op, key, sid)["event"], "consent_required")
                self.assertEqual(self.live.act("gesture", key, sid)["event"],
                                 "consent_required" if no_camera else "done")
                calls = len(self.sensor.calls)
                party = self.live.act("party", key, sid)
                self.assertEqual(party["event"], "group")
                self.assertEqual(party["session"], flags)
                # Without a camera the greeting still comes, but nobody is counted.
                self.assertEqual(len(self.sensor.calls), calls + (0 if no_camera else 1))
                if no_camera:
                    self.assertEqual((party["count"], party["opening"]["id"]), (0, "hello"))
                self.sensor.heard = ["继续聊"]
                self.assertEqual(self.live.act("talk", key, sid, round=0)["event"], "answered")
                self.assertNotIn("继续聊", repr(self.live.visits))
                self.assertNotIn("继续聊", repr(self.live.sessions))

    def test_privacy_choice_covers_every_later_resident(self):
        for no_camera in (False, True):
            sid, first = uid(), uid()
            flags = {"noCamera": no_camera, "noPhoto": True}
            self.assertEqual(self.live.act("tap", first, sid)["session"], {"noCamera": False, "noPhoto": False})
            self.sensor.heard = ["关一下摄像头" if no_camera else "我们不想被拍"]
            self.live.act("talk", first, sid, round=0)
            self.sensor.heard = ["继续"]
            self.assertEqual(self.live.act("stamp", first, sid)["session"], dict(
                met=self.live.sessions[sid].met, cards=[], **flags))
            self.live.act("outside", uid(), sid)
            second = uid()
            opened = self.live.act("tap", second, sid)
            self.assertEqual(opened["session"], flags)
            calls = len(self.sensor.calls)
            party = self.live.act("party", second, sid)
            self.assertEqual(party["session"], flags)
            self.assertEqual(len(self.sensor.calls), calls + (0 if no_camera else 1))
            self.live.act("talk", second, sid, round=0, choice=2)
            self.assertEqual(self.live.act("booth", second, sid)["event"], "consent_required")
            self.assertEqual(self.live.act("gesture", second, sid)["event"],
                             "consent_required" if no_camera else "done")
            # Nobody can talk the group back into a photo with a later answer.
            self.sensor.heard = ["拍照吧"]
            self.live.act("talk", second, sid, round=1)
            self.assertEqual(self.live.act("stamp", second, sid)["session"]["noPhoto"], True)
            self.assertNotIn("booth", self.sensor.calls)
            self.live.act("reset", second, sid)

    def test_paused_knock_never_skips_or_introduces_an_unseen_resident(self):
        for pause_with_new_id in (False, True):
            sid = uid()
            with patch("knock.encounter.secrets.choice", return_value="gull"):
                first = uid()
                self.demo.act("tap", first, sid)
                self.demo.act("party", first, sid)
                self.demo.act("stamp", first, sid)
            self.demo.act("outside", uid(), sid)
            ghost = uid()
            # The door opens, but the page is hidden before the reply arrives.
            self.assertEqual(self.demo.act("tap", ghost, sid)["resident"], "wind")
            self.assertEqual(self.demo.sessions[sid].met, ["gull"])
            key = uid() if pause_with_new_id else ghost
            again = self.demo.act("tap", key, sid)
            self.assertEqual((again["resident"], again["from"]), ("wind", "gull"))
            if pause_with_new_id:
                with self.assertRaises(ValueError):
                    self.demo.act("party", ghost, sid)
            self.demo.act("party", key, sid)
            self.assertEqual(self.demo.sessions[sid].met, ["gull", "wind"])
            self.assertEqual(self.demo.act("stamp", key, sid)["next"], "taoist")

    def test_fourth_resident_reachable_after_a_ghost_and_listen_reports_complete(self):
        sid = uid()
        with patch("knock.encounter.secrets.choice", return_value="gull"):
            for _ in range(3):
                key = uid()
                self.live.act("listen", key, sid)
                self.live.act("talk", key, sid, round=0, choice=2)
                self.live.act("stamp", key, sid)
        ghost = uid()
        self.assertEqual(self.live.act("listen", ghost, sid)["resident"], "brewer")
        last = uid()
        opened = self.live.act("listen", last, sid)
        self.assertEqual((opened["resident"], opened["from"]), ("brewer", "taoist"))
        self.live.act("party", last, sid)
        self.assertTrue(self.live.act("stamp", last, sid)["finale"])
        calls = len(self.sensor.calls)
        done = self.live.act("listen", uid(), sid)
        self.assertEqual((done["event"], done["complete"]), ("unavailable", True))
        self.assertEqual(done["session"]["met"], RING)
        self.assertEqual(len(self.sensor.calls), calls)
        with self.assertRaises(ValueError):
            self.live.act("tap", uid(), sid)

    def test_relay_retells_one_authored_branch_to_the_next_resident(self):
        sid, first = uid(), uid()
        self.sensor.count = 2
        with patch("knock.encounter.secrets.choice", return_value="gull"):
            self.live.act("tap", first, sid)
        self.assertIsNone(self.live.act("party", first, sid)["relay"])
        self.sensor.heard = ["我带了大虾和小鱼干"]
        self.assertEqual(self.live.act("talk", first, sid, round=0)["reply"]["id"], "talk_seafood")
        self.sensor.heard = ["冬天"]
        self.assertEqual(self.live.act("talk", first, sid, round=2)["reply"]["id"], "r3.winter")
        self.live.act("stamp", first, sid)
        self.assertEqual(self.live.sessions[sid].relay, {"from": "gull", "tag": "talk_seafood"})
        for state in (self.live.visits, self.live.sessions):
            self.assertNotIn("大虾", repr(state))
            self.assertNotIn("小鱼干", repr(state))
        second = uid()
        self.live.act("tap", second, sid)
        party = self.live.act("party", second, sid)
        self.assertEqual(party["opening"]["id"], "from.gull")
        self.assertIn(party["relay"]["text"], [t.format(name="阿白", you="你们", phrase="想带海鲜去野餐")
                                               for t in SCRIPTS["wind"]["relay"]["reactions"]])
        self.assertEqual(self.live.act("party", second, sid), party)
        # Free talk leaves nothing to retell; the next resident just greets.
        self.sensor.heard = ["想去一条开满花的小巷"]
        self.assertEqual(self.live.act("talk", second, sid, round=0)["path"], "free")
        self.live.act("talk", second, sid, round=2, choice=2)
        self.live.act("stamp", second, sid)
        third = uid()
        self.live.act("tap", third, sid)
        self.assertIsNone(self.live.act("party", third, sid)["relay"])

    def test_booth_requires_turn_and_cannot_replay(self):
        self.live.act("tap", self.key, self.sid)
        self.assertEqual(self.live.act("booth", self.key, self.sid)["event"], "consent_required")
        self.live.act("talk", self.key, self.sid, round=0, choice=2)
        self.assertEqual(self.live.act("booth", self.key, self.sid)["event"], "timeout")
        self.assertEqual(self.live.act("booth", self.key, self.sid)["event"], "consent_required")
        self.assertEqual(self.sensor.calls, ["booth"])

    def test_cancel_reset_and_expiry_discard_late_sensor_results(self):
        for operation in ("cancel", "reset", "expire"):
            started = threading.Event()

            def listen(action, signal):
                signal.report("first")
                started.set()
                signal.wait(2)
                return {"event": "double_knock"}

            app = Station(Simulated())
            app.board.sense = listen
            key, sid = uid(), uid()
            if operation == "expire":
                old = uid()
                app.act("tap", old, sid)
                app.act("stamp", old, sid)
                app.act("outside", key, sid)
            with ThreadPoolExecutor(1) as worker:
                pending = worker.submit(app.act, "listen", key, sid)
                self.assertTrue(started.wait(1))
                self.assertEqual(app.feedback(key), {"marker": "first"})
                with self.assertRaises(Busy):
                    app.act("tap", key, sid)
                if operation == "expire":
                    app.sessions[sid].touched -= 91
                    app.cleanup()
                else:
                    app.act(operation, key, sid)
                self.assertEqual(pending.result(timeout=2)["event"], "cancelled")
            self.assertEqual(app.feedback(key), {"marker": ""})
            if operation == "cancel":
                self.assertTrue(app.act("tap", key, sid)["first"])
            else:
                self.assertNotIn(sid, app.sessions)
                self.assertNotIn(key, app.visits)


class HTTPTests(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        cls.server = StationServer(("127.0.0.1", 0), Handler)
        cls.port = cls.server.server_port
        cls.origin = f"http://127.0.0.1:{cls.port}"
        cls.thread = threading.Thread(target=cls.server.serve_forever, args=(.02,), daemon=True)
        cls.thread.start()

    @classmethod
    def tearDownClass(cls):
        cls.server.shutdown()
        cls.server.server_close()
        cls.thread.join(2)

    def setUp(self):
        self.server.station = Station()
        self.payload = dict(id=uid(), session=uid(), action="tap")

    def request(self, path, data=None, **headers):
        conn = HTTPConnection("127.0.0.1", self.port, timeout=3)
        try:
            if data is None:
                conn.request("GET", path, headers=headers)
            else:
                options = {"Origin": self.origin, "Content-Type": "application/json", **headers}
                conn.request("POST", path, data if isinstance(data, bytes) else json.dumps(data), options)
            response = conn.getresponse()
            return response.status, response.headers, response.read()
        finally:
            conn.close()

    def test_version_status_launch_and_headers(self):
        status, headers, raw = self.request("/api/status")
        self.assertEqual(status, 200)
        info = json.loads(raw)
        self.assertEqual(info["app"], "knock-qingdao-v7")
        self.assertEqual(APP, info["app"])
        self.assertEqual(info["ring"], RING)
        self.assertEqual(info["script"], SCRIPTS)
        self.assertFalse(info["online"])
        self.assertEqual(info["conversation"], "off")
        self.assertNotIn("speech", info)
        self.assertTrue(running(self.port, "demo"))
        self.assertFalse(running(self.port, "desktop"))
        self.assertEqual(headers["Cache-Control"], "no-store")
        self.assertEqual(headers["X-Content-Type-Options"], "nosniff")
        self.assertEqual(headers["Permissions-Policy"], "camera=(), microphone=(), geolocation=()")
        self.assertIn("frame-ancestors 'none'", headers["Content-Security-Policy"])

    def test_http_rehearsal_and_outside(self):
        for action, extra, event in (
                ("demo", {"resident": "wind"}, "open"), ("party", {}, "group"),
                ("talk", {"round": 2, "choice": 1}, "answered"), ("stamp", {}, "stamp"),
                ("outside", {"id": uid()}, "outside"), ("reset", {}, "reset")):
            status, headers, raw = self.request("/api/action", dict(self.payload, action=action, **extra))
            self.assertEqual(status, 200)
            self.assertEqual(headers["Cache-Control"], "no-store")
            value = json.loads(raw)
            self.assertEqual(value["event"], event)
            if event == "answered":
                self.assertEqual(value["card"], "wind-3h")
        self.assertFalse(self.server.station.sessions)

    def test_seedream_cannot_upload_arbitrary_images_or_use_a_demo_visit(self):
        self.assertFalse(self.server.station.status()["seedream"])
        self.request("/api/action", self.payload)
        data = dict(self.payload, jpeg="/9j/AAAA", consent=True)
        for extra in ({"Origin": "https://example.invalid"}, {}):
            status, headers, body = self.request("/api/seedream", data, **extra)
            self.assertEqual(status,403)
            self.assertEqual(headers["Cache-Control"],"no-store")
            self.assertNotIn(b"/9j/",body)
        data["consent"] = False
        self.assertEqual(self.request("/api/seedream",data)[0],403)
        self.assertEqual(self.request("/api/seedream",data,**{"Content-Length":"2000000"})[0],400)

    def test_feedback_http_while_listening_then_erased(self):
        ready, release = threading.Event(), threading.Event()

        def listen(action, signal):
            signal.report("speaking")
            signal.caption("<|zh|>你好，青岛！")
            ready.set()
            release.wait(2)
            return {"event": "answered", "heard": ["你好青岛"]}

        device = Simulated()
        device.sense = listen
        self.server.station = Station(device, "desktop")
        self.assertEqual(self.request("/api/action", self.payload)[0], 200)
        path = "/api/feedback/" + self.payload["id"] + "?n=1"
        with ThreadPoolExecutor(1) as worker:
            future = worker.submit(self.request, "/api/action", dict(self.payload, action="talk", round=0))
            try:
                self.assertTrue(ready.wait(1))
                status, headers, data = self.request(path)
                self.assertEqual(status, 200)
                self.assertEqual(headers["Cache-Control"], "no-store")
                packet = json.loads(data)
                self.assertEqual(packet["heard"], "你好青岛")
                self.assertEqual(packet["level"], 0)
                self.assertIn("elapsed", packet)
                self.assertNotIn("heard", json.loads(self.request("/api/feedback/"+uid())[2]))
            finally:
                release.set()
            self.assertEqual(json.loads(future.result(timeout=2)[2])["heard"], ["你好青岛"])
        self.assertEqual(json.loads(self.request(path)[2]), {"marker": ""})

    def test_invalid_origin_host_content_length_and_payload(self):
        path = "/api/action"
        self.assertEqual(self.request("/api/status", Host="example.invalid")[0], 403)
        for headers in ({"Host": "example.invalid"}, {"Origin": "null"}, {"Origin": self.origin+".bad"},
                        {"Content-Type": "text/plain"}, {"Origin": ""}):
            self.assertEqual(self.request(path, self.payload, **headers)[0], 403)
        for data in (b"{", b"\xff", b"x"*513, {}, [], {"action": "demo", "id": uid()},
                     dict(self.payload, session="wrong"), dict(self.payload, id=None),
                     dict(self.payload, resident=[]), dict(self.payload, action="other")):
            self.assertEqual(self.request(path, data)[0], 400)
        self.assertFalse(self.server.station.visits)
        self.assertEqual(self.request(path, self.payload)[0], 200)
        for consent in (False, True):
            self.assertEqual(self.request(path, dict(self.payload, action="photo", consent=consent))[0], 403)

    def test_static_allowlist_and_normalization(self):
        with tempfile.TemporaryDirectory() as tmp, patch("knock.__main__.WEB", Path(tmp)/"web"):
            root = Path(tmp)/"web"
            (root/"art/test").mkdir(parents=True)
            (root/"voices").mkdir()
            for name in ("index.html", "art/test/a b.webp", "art/test/a.WOFF2", "app.js", ".hidden.js",
                         "voices/old.wav", "secret.txt", "../outside.js"):
                (root/name).write_bytes(b"asset")
            for path, mime in (("/", "text/html"), ("/app.js?v=7", "text/javascript"),
                               ("/art/test/a%20b.webp", "image/webp"), ("/art/test/a.WOFF2", "font/woff2")):
                status, headers, raw = self.request(path)
                self.assertEqual((status, raw), (200, b"asset"))
                self.assertEqual(headers.get_content_type(), mime)
            for path in ("/art/", "/art/test", "/secret.txt", "/.hidden.js", "/not-found.png",
                         "/../outside.js", "/%2e%2E/outside.js", "/art/../app.js", "/art%2f..%2fapp.js",
                         "/..%5coutside.js", "/%252e%252e/outside.js", "/app.js%00.png",
                         "/C:/outside.js", "/%5c%5clocalhost%5cshare/a.js", "/a.js:app.js", "/NUL.js",
                         "/voices/old.wav", "/VOICES/old.wav", "/%FF.js", "/art//test/a.WOFF2",
                         "/models/other.glb", "/%2e/app.js", "/%2e%2e%20/outside.js"):
                self.assertEqual(self.request(path)[0], 404, path)
            self.assertIsNone(asset("app.js"))

    def test_resolved_file_must_remain_under_web(self):
        with tempfile.TemporaryDirectory() as tmp, patch("knock.__main__.WEB", Path(tmp)/"web"):
            root = Path(tmp)/"web"
            root.mkdir()
            outside = Path(tmp)/"outside.js"
            outside.write_bytes(b"outside")
            try:
                (root/"link.js").symlink_to(outside)
            except OSError:
                # Windows without developer mode: simulate the resolved junction target.
                resolve = Path.resolve
                with patch.object(Path, "resolve", lambda path, **kw:
                                  outside if path.name == "link.js" else resolve(path, **kw)):
                    self.assertIsNone(asset("/link.js"))
            else:
                self.assertIsNone(asset("/link.js"))

    def test_explicit_model_mapping(self):
        self.assertEqual(set(ASSETS), {f"/models/{k}.glb" for k in RING})
        for url, path in ASSETS.items():
            self.assertEqual(asset(url), path)
            self.assertEqual(path.parent.name, "ip设计参考")
            self.assertTrue(path.is_file())

    def test_service_cleans_up_without_requests(self):
        app = self.server.station
        sid, key = uid(), uid()
        app.act("demo", key, sid)
        app.act("stamp", key, sid)
        app.act("outside", uid(), sid)
        app.sessions[sid].touched -= app.OUTSIDE_SECONDS
        end = time.monotonic() + 2
        while sid in app.sessions and time.monotonic() < end:
            time.sleep(.02)
        self.assertFalse(app.visits)
        self.assertFalse(app.sessions)
