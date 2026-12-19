"""Physical output mapping, acknowledgement failures and HTTP retry behaviour."""
import unittest
import uuid
from concurrent.futures import ThreadPoolExecutor
from unittest.mock import Mock

from knock.__main__ import Station, config, parser
from knock.encounter import Session, Visit
from knock.gifts import CHANNELS, GiftController, configured_gifts


class SerialPort:
    def __init__(self, *args, **kwargs):
        self.writes = []
        self.lines = []
        self.closed = False
        self.failure = False

    def reset_input_buffer(self):
        self.lines.clear()

    def write(self, payload):
        self.writes.append(payload)
        if payload == b"help\n":
            self.lines.append(b"  4     only CH3 moves 90deg and returns\r\n")
        elif self.failure:
            self.lines.append(b"ERR return PWM write failed\r\n")
        else:
            ch = int(payload) - 1
            self.lines.extend([f"CH{ch} move 90deg\n".encode(),
                               f"CH{ch} returned to start\n".encode()])
        return len(payload)

    def flush(self):
        pass

    def readline(self):
        return self.lines.pop(0) if self.lines else b""

    def close(self):
        self.closed = True


class GiftTests(unittest.TestCase):
    def test_ok_requires_a_held_circle_and_three_extended_fingers(self):
        from knock.live_worker import VisualTurn
        points = [(300, 300)] * 21
        points[9], points[6] = (300, 200), (250, 155)
        points[4], points[8] = (242, 198), (245, 195)
        for tip in (12, 16, 20):
            points[tip-2], points[tip] = (300+tip, 170), (300+tip, 110)
        turn = VisualTurn("ok")
        def frame(i):
            return turn.update([], [points], [], None, 640, 480, i/10)
        for i in range(24):
            self.assertNotIn("result", frame(i))
        points[4] = (165, 210)
        self.assertEqual(frame(24)["checks"], [0])
        points[4] = (242, 198)
        for i in range(25, 55):
            self.assertNotIn("result", frame(i))
        self.assertEqual(frame(55)["result"]["event"], "hand")

    def test_ok_respects_camera_choice_and_uses_shared_claim(self):
        gifts = Mock()
        gifts.dispense.return_value = {"state":"completed", "channel":0}
        station, key, sid = self.visit(gifts=gifts)
        station.board = Mock(spec=["ready", "sense"], ready=True)
        station.board.sense.return_value = {"event":"hand"}
        self.assertEqual(station.act("ok", key, sid)["event"], "done")
        gifts.dispense.assert_not_called()
        station.act("gift", key, sid)
        station.act("gift", key, sid)
        gifts.dispense.assert_called_once_with("gull")
        station.sessions[sid].no_camera = True
        self.assertEqual(station.act("ok", key, sid)["event"], "consent_required")
        station.board.sense.assert_called_once()

    def controller(self):
        port = SerialPort()
        controller = GiftController("COM9", serial_factory=lambda *a, **kw: port, sleep=lambda _: None)
        self.assertTrue(controller.ready)
        return controller, port

    def visit(self, mode="board", gifts=None, resident="gull", entry="touch"):
        station = Station(mode=mode, gifts=gifts)
        sid, key = str(uuid.uuid4()), str(uuid.uuid4())
        station.sessions[sid] = Session()
        station.visits[key] = Visit(sid, key=key, resident=resident, entry=entry)
        return station, key, sid

    def test_all_four_channels_and_acknowledgements(self):
        controller, port = self.controller()
        for resident, channel in CHANNELS.items():
            self.assertEqual(controller.dispense(resident), dict(state="completed", channel=channel))
        self.assertEqual(port.writes, [b"help\n", b"1\n", b"2\n", b"3\n", b"4\n"])

    def test_error_disables_output_without_retry(self):
        controller, port = self.controller()
        port.failure = True
        self.assertEqual(controller.dispense("gull")["state"], "uncertain")
        self.assertEqual(controller.dispense("gull")["state"], "unavailable")
        self.assertEqual(port.writes, [b"help\n", b"1\n"])
        self.assertTrue(port.closed)

    def test_lost_acknowledgement_is_not_retried(self):
        controller, port = self.controller()
        controller._wait = Mock(side_effect=TimeoutError)
        self.assertEqual(controller.dispense("brewer")["state"], "uncertain")
        self.assertFalse(controller.ready)
        self.assertEqual(port.writes, [b"help\n", b"4\n"])

    def test_missing_port_or_dependency_remains_unavailable(self):
        controller = GiftController("COM9", serial_factory=Mock(side_effect=OSError))
        self.assertFalse(controller.ready)
        self.assertEqual(controller.dispense("gull")["state"], "unavailable")

    def test_concurrent_gift_retries_dispense_once_per_visit(self):
        for resident in CHANNELS:
            gifts = Mock()
            gifts.dispense.return_value = dict(state="completed", channel=CHANNELS[resident])
            station, key, sid = self.visit(gifts=gifts, resident=resident)
            with ThreadPoolExecutor(4) as pool:
                results = list(pool.map(lambda _: station.act("gift", key, sid), range(8)))
            gifts.dispense.assert_called_once_with(resident)
            self.assertTrue(all(r == results[0] for r in results))

    def test_failed_gift_is_also_retained(self):
        gifts = Mock()
        gifts.dispense.return_value = dict(state="uncertain", channel=0)
        station, key, sid = self.visit(gifts=gifts)
        self.assertEqual(station.act("gift", key, sid)["gift"]["state"], "uncertain")
        station.act("gift", key, sid)
        gifts.dispense.assert_called_once()

    def test_demo_and_disabled_never_actuate(self):
        for mode, entry, enabled in [("demo", "demo", True), ("board", "demo", True),
                                      ("board", "touch", False)]:
            gifts = Mock() if enabled else None
            station, key, sid = self.visit(mode, gifts, entry=entry)
            self.assertEqual(station.act("gift", key, sid)["gift"], {"state": "disabled"})
            if gifts:
                gifts.dispense.assert_not_called()

    def test_photo_and_stamp_never_dispense(self):
        gifts = Mock()
        station, key, sid = self.visit(gifts=gifts)
        self.assertEqual(station.act("photo", key, sid)["event"], "consent_required")
        self.assertEqual(station.act("stamp", key, sid)["event"], "stamp")
        gifts.dispense.assert_not_called()
        with self.assertRaises(ValueError):
            station.act("gift", key, sid)
        gifts.dispense.assert_not_called()

    def test_cannot_enable_servos_in_rehearsal(self):
        args = parser().parse_args(["--servo-port", "COM9"])
        with self.assertRaises(ValueError):
            configured_gifts(args, "demo")


class HardwareModeTests(unittest.TestCase):
    def test_real_resident_selection_and_gift_deduplication(self):
        args = parser().parse_args(["--hardware-test", "--servo-port", "COM5"])
        self.assertEqual(config(args), ("hardware", 8767))
        gifts = Mock()
        gifts.dispense.return_value = {"state": "completed", "channel": 0}
        station = Station(mode="hardware", gifts=gifts)
        sid, key = str(uuid.uuid4()), str(uuid.uuid4())
        opened = station.act("tap", key, sid, resident="gull")
        self.assertEqual(opened["entry"], "touch")
        self.assertEqual(opened["resident"], "gull")
        station.act("gift", key, sid)
        station.act("gift", key, sid)
        gifts.dispense.assert_called_once_with("gull")


if __name__ == "__main__":
    unittest.main()
