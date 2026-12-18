"""Offline inputs only. No device capture, TTS, API keys or model downloads."""
import array
import importlib.util
import os
from pathlib import Path
import subprocess
import sys
import threading
import time
import unittest
from unittest.mock import MagicMock, Mock, patch
from uuid import uuid4
import wave

from knock.__main__ import Signal, Station, config, device, parser
from knock.desktop import DesktopSensors, HANDS
from knock.dialogue import ASR, Conversation, RATE, REPLY_TIMEOUT, SILERO, answer_round
from knock.local_chat import EXE, WEIGHTS, LocalChat, prompt_for, spoken_line
from knock.script import PERSONAS, SCRIPTS

ROOT = Path(__file__).resolve().parents[1]
SAMPLE = ROOT / "samples/qingdao.wav"
HAS_ASR = (all(path.is_file() for path in (ASR/"model.int8.onnx", ASR/"tokens.txt", SILERO, SAMPLE))
           and all(importlib.util.find_spec(name) for name in ("numpy", "sherpa_onnx")))


class RuntimeTests(unittest.TestCase):
    def test_no_runtime_import_of_authoring_or_sensor_packages_in_demo(self):
        # A fresh interpreter catches imports even when another test has already cached them.
        code = """
import sys
from knock.__main__ import Station
from tools.launch import APP
from uuid import uuid4
app = Station()
app.status()
v, sid = str(uuid4()), str(uuid4())
app.act('demo', v, sid)
for i in range(3):
    app.act('talk', v, sid, round=i)
app.act('stamp', v, sid)
for module in ('knock.eleven', 'knock.story', 'knock.lines', 'tools.voices', 'tools.cast',
               'qwen_tts', 'TTS', 'sherpa_onnx', 'vosk', 'paramiko', 'sounddevice', 'mediapipe'):
    assert module not in sys.modules, module
"""
        subprocess.run([sys.executable, "-S", "-c", code], cwd=ROOT, check=True, timeout=10)

    def test_local_prompt_has_only_this_question_and_this_group(self):
        for key, script in SCRIPTS.items():
            question = script["rounds"][0]["ask"]
            messages = prompt_for(key, ["小猫", "小狗"], question)
            self.assertTrue(messages[0]["content"].startswith(PERSONAS[key]))
            self.assertIn("禁止陈述任何事实", messages[0]["content"])
            self.assertEqual(messages[1:], [{"role": "assistant", "content": question},
                                            {"role": "user", "content": "小猫；小狗"}])

    def test_model_text_length_and_single_sentence(self):
        self.assertEqual(spoken_line("“我也喜欢小猫呀！”"), "我也喜欢小猫呀！")
        self.assertEqual(spoken_line("<think>无关</think>愿你一路顺风"), "愿你一路顺风。")
        self.assertEqual(len(spoken_line("我也想" + "飞" * 18)), 22)
        for text in (None, "我也想" + "飞"*19, "我也想！我也想！", "（抱抱）", "hello", "好呀\n给我"):
            self.assertEqual(spoken_line(text), "", text)

    def test_facts_cannot_be_used_as_model_replies(self):
        for text in ("一九零三年开厂。", "青岛是海滨城市。", "海水是咸的！", "太阳从东方升起。",
                     "好呀，鲸鱼生活在海里。", "海鸥喜欢吃油条。", "五四广场在海边。", "我想去北京。",
                     "我保证你会考上！", "留下你的手机号。", "我请你喝酒！", "我也想去，海拔1132米。"):
            self.assertEqual(spoken_line(text), "", text)
            chat = Mock()
            chat.answer.return_value = text
            answer = answer_round("wind", 0, ["我想去公园"], chat=chat)
            self.assertEqual(answer["reply"]["id"], "ack.other.0")
            self.assertEqual(answer["facts"][0]["text"], SCRIPTS["wind"]["lines"]["r1.fact"])

    def test_success_uses_model_for_free_turn_only(self):
        chat = Mock()
        chat.answer.return_value = "好呀，我也想去！"
        result = answer_round("wind", 0, ["花园"], chat=chat)
        self.assertEqual(result["reply"], {"id": None, "text": "好呀，我也想去！"})
        for i, words in enumerate((["栈桥"], ["五四"], ["跳过"])):
            answer_round("wind", i, words, chat=chat)
        chat.answer.assert_called_once_with("wind", ["花园"], SCRIPTS["wind"]["rounds"][0]["ask"])

    def test_error_and_deadline_use_authored_pool(self):
        chat = Mock()
        chat.answer.side_effect = RuntimeError
        self.assertEqual(answer_round("gull", 0, ["好累"], chat=chat)["reply"]["id"], "ack.sad.0")
        release = threading.Event()
        chat.answer.side_effect = lambda *_: release.wait(2) and "我也想去。"
        self.assertEqual(REPLY_TIMEOUT, 6)
        try:
            started = time.monotonic()
            with patch("knock.dialogue.REPLY_TIMEOUT", .035):
                result = answer_round("gull", 0, ["你猜呢"], chat=chat)
            self.assertLess(time.monotonic() - started, 1)
            self.assertTrue(result["reply"]["id"].startswith("ack."))
        finally:
            release.set()

    def test_cancel_during_local_inference(self):
        stop = Signal("talk")
        chat = Mock()
        chat.answer.side_effect = lambda *_: stop.set()
        self.assertEqual(answer_round("gull", 0, ["包子"], chat=chat, stop=stop), {"event": "cancelled"})

    def test_warming_does_not_wait_for_startup_lock(self):
        model = LocalChat()
        self.addCleanup(model.close)
        complete = threading.Event()
        with model.lock:
            worker = threading.Thread(target=lambda: (model.answer("wind", ["花园"], "去哪？"), complete.set()))
            worker.start()
            self.assertTrue(complete.wait(1))
        worker.join(1)

    def test_watchdog_restarts_a_crashed_or_hung_model_with_backoff(self):
        class Process:
            def __init__(self):
                self.code = None
            def poll(self):
                return self.code
            def terminate(self):
                if self.code is None:
                    self.code = -1
            kill = terminate
            def wait(self, timeout=None):
                return self.code

        model = LocalChat()
        self.addCleanup(model.close)
        model.WATCH_SECONDS, model.BACKOFF = .02, (.05, .25)
        launches, healthy = [], threading.Event()
        healthy.set()

        def launch(exe, weights, accelerator):
            launches.append(time.monotonic())
            if len(launches) == 2:
                raise OSError("first restart fails")
            model.proc = Process()
            model.backend, model.loaded = "cpu-2b", True

        def wait_for(condition):
            end = time.monotonic() + 3
            while not condition() and time.monotonic() < end:
                time.sleep(.01)
            self.assertTrue(condition())

        present = Mock(is_file=Mock(return_value=True))
        with patch("knock.local_chat.EXE", present), patch("knock.local_chat.WEIGHTS", present), \
                patch("knock.local_chat.graphics_option", return_value=None), \
                patch.object(model, "_launch", side_effect=launch), \
                patch.object(model, "healthy", side_effect=lambda: model.proc.poll() is None and healthy.is_set()):
            model.start()
            model.watch()
            model.watch()  # one watchdog only
            crashed = time.monotonic()
            model.proc.code = 1
            started = time.monotonic()
            self.assertEqual(model.answer("wind", ["花园"], "去哪？"), "")
            self.assertLess(time.monotonic() - started, .05)
            wait_for(lambda: model.restarts == 1 and model.loaded)
            self.assertEqual(len(launches), 3)
            self.assertGreaterEqual(launches[1] - crashed, .05)
            self.assertGreaterEqual(launches[2] - launches[1], .25)  # the pause grows after a failure
            self.assertEqual(model.backend, "cpu-2b")
            # A live but unresponsive server is replaced after repeated failed checks.
            hung = model.proc
            healthy.clear()
            wait_for(lambda: hung.code is not None)
            healthy.set()
            wait_for(lambda: model.restarts == 2 and model.loaded)
        model.close()
        self.assertFalse(model.watcher.is_alive())
        self.assertEqual(model.backend, "off")

    def test_missing_speech_files_do_not_try_to_start_a_model(self):
        engine = Conversation()
        self.addCleanup(engine.close)
        with patch("knock.dialogue.ASR", ROOT/"missing-model"), patch.object(engine.chat, "start") as start:
            engine.prepare()
        self.assertEqual(engine.capability, "off")
        start.assert_not_called()


class DesktopTests(unittest.TestCase):
    def test_desktop_launch_does_not_open_devices(self):
        args = parser().parse_args(["--desktop", "--camera", "2", "--port", "8775"])
        self.assertEqual(config(args), ("desktop", 8775))
        with patch.object(DesktopSensors, "prepare") as prepare:
            sensors = device(args)
        self.addCleanup(sensors.close)
        prepare.assert_called_once_with()
        self.assertEqual(sensors.camera, 2)
        state = Station(sensors, "desktop").status()
        self.assertTrue(state["preview"])
        self.assertFalse(state["canConnect"])

    @unittest.skipUnless(importlib.util.find_spec("numpy"), "Optional desktop NumPy missing")
    def test_synthetic_desktop_knock_and_turn_through_station(self):
        sensor = DesktopSensors()
        self.addCleanup(sensor.close)
        engine = Mock(recognizer=True, chat=None)
        turn = engine.listen.return_value
        turn.parts = []
        turn.feed.return_value = True
        turn.finish.return_value = ["我带西瓜"]
        app = Station(sensor, "desktop", engine)
        key, sid = str(uuid4()), str(uuid4())
        sounddevice = MagicMock()
        stream = sounddevice.RawInputStream.return_value.__enter__.return_value
        amplitudes = [120]*60 + [2900, 1800, 800] + [120]*34 + [2900, 1800, 800] + [120]*20
        stream.read.side_effect = [(array.array("h", [a, -a]*80).tobytes(), False) for a in amplitudes]
        with patch.dict(sys.modules, {"sounddevice": sounddevice}), \
                patch("knock.encounter.secrets.choice", return_value="gull"):
            self.assertEqual(app.act("listen", key, sid)["entry"], "microphone")
            stream.read.side_effect = [(bytes(2048), False)]
            result = app.act("talk", key, sid, round=0)
        self.assertEqual(result["reply"]["id"], "talk_fruit")
        self.assertEqual(result["heard"], ["我带西瓜"])
        self.assertEqual(app.act("stamp", key, sid)["stamp"]["response"], "skip")
        self.assertFalse(sensor.lock.locked())

    @unittest.skipUnless(all(importlib.util.find_spec(pkg) for pkg in ("cv2", "mediapipe", "numpy")),
                         "Optional desktop vision dependencies missing")
    def test_stream_and_standalone_party_with_synthetic_camera(self):
        import numpy as np
        sensor = DesktopSensors()
        self.addCleanup(sensor.close)
        sensor.detector = Mock()
        sensor.detector.detect_for_video.return_value.hand_landmarks = []
        app = Station(sensor, "desktop")
        key, sid = str(uuid4()), str(uuid4())
        with patch("cv2.VideoCapture") as camera, patch("cv2.FaceDetectorYN") as detector, \
                patch("knock.encounter.secrets.choice", return_value="gull"):
            cam = camera.return_value
            cam.read.return_value = (True, np.zeros((480, 640, 3), np.uint8))
            detector.create.return_value.detect.return_value = (True, [[260, 100, 120, 150]])
            app.act("tap", key, sid)
            self.assertEqual(app.act("party", key, sid)["count"], 1)
            self.assertEqual(app.act("view", key, sid)["event"], "view")
            viewer = app.viewer
            try:
                result = app.act("party", key, sid)
                self.assertEqual(result["opening"]["id"], "hello")  # one greeting per visit
                end = time.monotonic() + 3
                while "jpeg" not in (frame := app.view(key)) and time.monotonic() < end:
                    time.sleep(.02)
                self.assertIn("jpeg", frame)
                self.assertEqual(app.act("talk", key, sid, round=2, choice=0)["path"], "branch")
            finally:
                app.act("reset", key, sid)
                viewer.worker.join(2)
            self.assertFalse(viewer.worker.is_alive())
            self.assertEqual(cam.release.call_count, 2)

    @unittest.skipUnless(HANDS.is_file() and importlib.util.find_spec("mediapipe")
                         and importlib.util.find_spec("numpy"), "Optional desktop hand model missing")
    def test_blank_synthetic_image_has_no_hands(self):
        import mediapipe as mp
        import numpy as np
        sensors = DesktopSensors()
        self.addCleanup(sensors.close)
        sensors.prepare()
        image = mp.Image(image_format=mp.ImageFormat.SRGB, data=np.zeros((480, 640, 3), np.uint8))
        self.assertFalse(sensors.detector.detect_for_video(image, 1).hand_landmarks)


@unittest.skipUnless(HAS_ASR, "Optional local SenseVoice or Silero model or sample missing")
class LocalSpeechTests(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        import numpy as np
        cls.engine = Conversation()
        cls.addClassCleanup(cls.engine.close)
        cls.engine.ensure_recognizer()
        with wave.open(str(SAMPLE)) as f:
            audio = np.frombuffer(f.readframes(f.getnframes()), "<i2")
            cls.clip = np.interp(np.arange(0, len(audio), f.getframerate()/RATE),
                                 np.arange(len(audio)), audio).astype("<i2").tobytes()

    def test_live_caption_before_final_recognition(self):
        signal = Signal("talk")
        turn = signal.turn = self.engine.listen(1)
        self.addCleanup(signal.set)
        raw = bytes(RATE) + self.clip + bytes(2*RATE)
        for i in range(0, len(raw), 2048):
            signal.audio(raw[i:i+2048])
            if turn.partial:
                turn.partial.join(2)
            if "青岛" in signal.hints()["heard"]:
                break
        self.assertIn("青岛", signal.hints()["heard"])
        self.assertIn("青岛", "".join(turn.finish(signal)))

    def test_vad_late_speech_group_and_silence(self):
        def hear(n, pcm):
            signal = Signal("talk")
            turn = self.engine.listen(n)
            for i in range(0, len(pcm), 2048):
                if turn.feed(pcm[i:i+2048], signal.report):
                    break
            return turn.finish(signal)

        silence = bytes(22*RATE*2)
        self.assertEqual(hear(1, silence), [])
        self.assertIn("青岛", "".join(hear(1, bytes(16*RATE*2)+self.clip+silence)))
        words = hear(3, bytes(RATE)+bytes(38400).join([self.clip]*3)+silence)
        self.assertEqual(len(words), 3)
        self.assertTrue(all("青岛" in word for word in words))


@unittest.skipUnless(os.name == "nt" and EXE.is_file() and WEIGHTS.is_file(),
                     "Optional Windows llama.cpp and Qwen model missing")
class LocalChatTests(unittest.TestCase):
    def test_local_cpu_completion(self):
        chat = LocalChat()
        self.addCleanup(chat.close)
        with patch.dict(os.environ, {"KNOCK_CPU_ONLY": "1"}):
            chat.start()
        # Exercise real inference, allowing valid rejection of a non-conforming answer.
        with patch.object(chat, "_request", wraps=chat._request) as request:
            text = chat.answer("gull", ["我想带一盒豆沙包"], SCRIPTS["gull"]["rounds"][0]["ask"])
        self.assertEqual(request.call_args.kwargs["timeout"], 6)
        self.assertIn("阿白也想", request.call_args.args[1]["grammar"])
        self.assertLessEqual(len(text), 22)
        self.assertEqual(spoken_line(text), text)
