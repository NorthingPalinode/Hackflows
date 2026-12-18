import json
import threading
import os
import tempfile
from pathlib import Path
import unittest
import uuid
from concurrent.futures import ThreadPoolExecutor
from http.client import HTTPConnection
from http.server import ThreadingHTTPServer

from knock.__main__ import ASSETS, Handler, Station
from knock.board import Busy
from knock.party import Booth, attendance, hands_to_faces, split_party
from knock.sensors import DoubleKnock, Gesture, board_busy, is_palm
from knock.story import RESIDENTS, Visit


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


class Simulated:
    ready = True

    def sense(self, action, stop):
        if action=="booth":
            return dict(event="timeout")
        if action=="party":
            return dict(event="group",count=2)
        return dict(event="double_knock" if action=="listen" else "hand")


class Visits(unittest.TestCase):
    def setUp(self):
        self.station = Station(Simulated())
        self.key = str(uuid.uuid4())

    def test_assets_and_characters(self):
        self.assertEqual({r.key for r in RESIDENTS},{"brewer","gull","taoist","wind"})
        self.assertEqual(len({r.gift for r in RESIDENTS}), 4)
        self.assertEqual(len({r.gesture for r in RESIDENTS}), 4)
        self.assertTrue(all(path.is_file() for path in ASSETS.values()))
        for r in RESIDENTS:
            with self.subTest(key=r.key):
                visit = Visit(r)
                self.assertRaises(RuntimeError, visit.finish, "skip")
                self.assertEqual(visit.knock("touch"), visit.knock("microphone"))
                self.assertEqual(visit.finish("skip").gift, r.gift)
                self.assertIs(visit.finish("skip"), visit.finish("hand"))
                for file in (f"/scenes/{r.key}.webp",f"/models/{r.key}.glb",f"/portraits/{r.key}.png",
                             *(f"/voices/{r.key}-{field}.wav" for field in r.lines())):
                    self.assertTrue(ASSETS[file].is_file())

    def test_one_resident_three_routes_no_sensor_side_effects(self):
        for person in RESIDENTS:
            notes=set()
            for index in range(3):
                s=Station()
                key=str(uuid.uuid4())
                first=s.act("demo",key,person.key)
                self.assertEqual(first,s.act("demo",key,"brewer"))
                self.assertEqual(first,s.act("tap",key))
                self.assertEqual(s.act("choose",key,index=index),s.act("choose",key,index=(index+1)%3))
                response=s.act("simulate",key)
                ticket=response["ticket"]
                self.assertEqual(ticket["resident"],person.name)
                self.assertEqual(ticket["choice"],person.routes[index].label)
                notes.add(ticket["note"])
                self.assertEqual(ticket["response"],"demo")
                self.assertEqual(s.act("skip",key),response)
                self.assertEqual(s.act("peace",key)["event"],"consent_required")
            self.assertEqual(len(notes),3)

    def test_rehearsal_never_captures(self):
        self.station.act("demo",self.key)
        for action in ("talk","gesture","booth","party"):
            self.assertEqual(self.station.act(action,self.key)["event"],"unavailable")
        self.station.act("simulate",self.key)
        self.assertEqual(self.station.act("photo",self.key)["event"],"consent_required")

    def test_late_requests_do_not_reopen_evicted_visit(self):
        self.station.act("tap",self.key)
        for _ in range(130):
            self.station.act("tap",str(uuid.uuid4()))
        self.assertEqual(len(self.station.visits),128)
        self.assertRaises(ValueError,self.station.act,"skip",self.key)
        self.assertRaises(ValueError,self.station.act,"choose",self.key)

    def test_reject_invalid_route(self):
        self.station.act("tap",self.key)
        for value in (True,-1,3,1.25,"1",None):
            with self.assertRaises(ValueError):
                self.station.act("choose",self.key,index=value)
        self.assertIsNone(self.station.visits[self.key].answer)

    def test_ticket_is_unique_across_parallel_retries(self):
        s = self.station
        meeting = s.act("listen", self.key)
        self.assertEqual(meeting["entry"], "microphone")
        self.assertEqual(meeting, s.act("tap", self.key))
        with ThreadPoolExecutor(6) as pool:
            responses = list(pool.map(lambda _:s.act("touch", self.key), range(24)))
        self.assertEqual(len({r["ticket"]["code"] for r in responses}), 1)
        self.assertEqual(s.act("skip", self.key), responses[0])
        self.assertEqual(responses[0]["ticket"]["delivery"], "digital_only")

    def test_photo_requires_live_confirmation_no_stale_capture(self):
        s = self.station
        for invalid in ("booth", "gesture", "skip", "hand"):
            self.assertRaises(ValueError,s.act,invalid,self.key)
        s.act("tap",self.key)
        self.assertEqual(s.act("party",self.key)["count"],2)
        self.assertEqual(s.act("booth",self.key)["event"],"consent_required")
        s.act("choose",self.key,index=2)
        self.assertEqual(s.act("booth",self.key)["event"],"timeout")
        for op in ("booth","photo","peace"):
            self.assertEqual(s.act(op,self.key)["event"],"consent_required")
        ticket=s.act("gesture",self.key)
        self.assertEqual(ticket["ticket"]["response"],"hand")
        self.assertEqual(s.act("touch",self.key),ticket)
        self.assertNotIn("jpeg",repr(vars(s.visits[self.key])))

    def test_no_board(self):
        s = Station()
        self.assertFalse(s.online)
        self.assertEqual(s.act("listen", self.key)["event"], "unavailable")
        s.act("tap", self.key)
        self.assertEqual(s.act("gesture", self.key)["event"], "unavailable")
        self.assertEqual(s.act("skip", self.key)["ticket"]["response"], "skip")

    def test_cancel_and_retry(self):
        entered = threading.Event()

        def wait(action, stop):
            stop.report("first")
            entered.set()
            stop.wait(2)
            return dict(event="double_knock")
        s = self.station
        s.board.sense = wait
        with ThreadPoolExecutor(1) as worker:
            pending = worker.submit(s.act, "listen", self.key)
            self.assertTrue(entered.wait(1))
            self.assertEqual(s.feedback(self.key),{"marker":"first"})
            self.assertRaises(Busy, s.act, "listen", self.key)
            s.act("cancel", self.key)
            self.assertEqual(pending.result(timeout=2)["event"], "cancelled")
            self.assertEqual(s.feedback(self.key),{"marker":""})
            self.assertIsNone(s.visits[self.key].entry)
            self.assertEqual(s.act("tap", self.key)["entry"], "touch")

    def test_local_consent_gate(self):
        with ThreadingHTTPServer(("127.0.0.1", 0), Handler) as server:
            server.station = self.station
            thread = threading.Thread(target=server.serve_forever, daemon=True)
            thread.start()
            try:
                port = server.server_port
                origin = f"http://127.0.0.1:{port}"
                self.station.act("tap", self.key)
                self.station.act("skip", self.key)
                self.station.act("peace", self.key)
                for site, consent, status in (("null",True,403),(origin,False,403),
                                              (origin,True,403),(origin,True,403)):
                    data = json.dumps(dict(id=self.key,action="photo",consent=consent))
                    conn = HTTPConnection("127.0.0.1", port, timeout=3)
                    conn.request("POST", "/api/action", data,
                                 {"Content-Type":"application/json","Origin":site})
                    res = conn.getresponse()
                    self.assertEqual(res.status, status)
                    self.assertEqual(res.getheader("Cache-Control"), "no-store")
                    res.read()
                    conn.close()
            finally:
                server.shutdown()
                thread.join(2)


if __name__ == "__main__":
    unittest.main()
