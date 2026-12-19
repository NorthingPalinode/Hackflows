"""Loopback-only station. The default demo uses no sensors, network or credentials."""
import argparse
import array
import hashlib
import json
import os
import re
import threading
import time
import uuid
from collections import OrderedDict
from http.server import BaseHTTPRequestHandler, ThreadingHTTPServer
from pathlib import PureWindowsPath
from urllib.parse import parse_qs, unquote, urlsplit

from .board import BoardLink, Busy, ROOT
from .dialogue import answer_round, clean
from .encounter import Session, Visit
from .gifts import configured_gifts
from .minimax import MiniMaxTTS
from .preview import Preview
from .script import RING, SCRIPTS
from .seedream import Seedream

APP = "knock-qingdao-v7"
_DEFAULT = object()
WEB = ROOT / "web"
ASSETS = {f"/models/{k}.glb": ROOT / "ip设计参考" / (r["name"] + "3d模型.glb")
          for k, r in SCRIPTS.items()}
TYPES = {
    ".html": "text/html; charset=utf-8", ".css": "text/css; charset=utf-8",
    ".js": "text/javascript; charset=utf-8", ".mjs": "text/javascript; charset=utf-8",
    ".json": "application/json", ".svg": "image/svg+xml", ".png": "image/png",
    ".webp": "image/webp", ".jpg": "image/jpeg", ".jpeg": "image/jpeg",
    ".gif": "image/gif", ".avif": "image/avif", ".ico": "image/x-icon",
    ".woff": "font/woff", ".woff2": "font/woff2", ".ttf": "font/ttf",
    ".wav": "audio/wav", ".ogg": "audio/ogg", ".mp3": "audio/mpeg",
    ".glb": "model/gltf-binary", ".wasm": "application/wasm",
}


def asset(path):
    """Only explicitly mapped models or regular web files, including on Windows."""
    if path in ASSETS:
        return ASSETS[path]
    if not path.startswith("/"):
        return None
    try:
        path = unquote(path, errors="strict")
    except UnicodeDecodeError:
        return None
    parts = path[1:].split("/") if path != "/" else ["index.html"]
    if parts[0].casefold() in ("models", "voices"):
        return None
    if any(not p or p.startswith(".") or p.endswith((" ", ".")) or
           re.search(r'[\x00-\x1f\\:%?"*<>|]', p) or PureWindowsPath(p).is_reserved()
           for p in parts):
        return None
    candidate = WEB.joinpath(*parts)
    if candidate.suffix.lower() not in TYPES:
        return None
    try:
        target = candidate.resolve(strict=True)
        relative = target.relative_to(WEB.resolve(strict=True))
        if (relative.parts and relative.parts[0].casefold() not in ("models", "voices")
                and not any(part.startswith(".") for part in relative.parts)
                and target.is_file() and target.suffix.lower() == candidate.suffix.lower()):
            return target
    except (OSError, ValueError, RuntimeError):
        pass  # Missing file, invalid path, escaping symlink or link cycle.
    return None


class Signal(threading.Event):
    """Ephemeral microphone turn or one admitted camera frame, scoped to a live visit."""
    def __init__(self, op=None):
        super().__init__()
        self.op = op
        self.marker = ""
        self.refresh = time.monotonic()
        self.started = None
        self.serial = 0
        self.checks = []
        self.latest = None
        self.displayed = None
        self.ar = {}
        self.last_update = 0.
        self.turn = None
        self.heard = ""
        self.level = 0.
        self.done = False
        self._gate = threading.RLock()

    def is_set(self):
        return super().is_set() or time.monotonic()-self.refresh > 5

    def set(self):
        super().set()
        with self._gate:
            self.latest = None
            self.displayed = None
            self.ar = {}
            self.checks = []
            self.heard = ""
            self.level = 0.

    def caption(self, text):
        with self._gate:
            if self.op == "talk" and not self.is_set():
                self.heard = clean(text)[:30]

    def report(self, marker):
        if marker not in {"","ready","first","present","hold","closer","reverse","consenting",
                           "speaking","next","thinking","crowd","center","live","paused"}:
            return
        with self._gate:
            if self.is_set():
                return
            self.marker = marker
            if marker == "thinking":
                self.level = 0.
            if self.started is None and marker:
                self.started = time.monotonic()

    def audio(self, pcm):
        turn = self.turn
        if self.op == "talk" and turn and not self.done and not self.is_set():
            samples = array.array("h", pcm[:len(pcm)//2*2])
            if samples:
                rms = (sum(x*x for x in samples) / len(samples)) ** .5
                with self._gate:
                    if self.is_set():
                        return
                    self.level = round(min(1., rms / 4000), 3)
            self.done = turn.feed(pcm, self.report, self.caption)

    def pose(self, data):
        with self._gate:
            if self.is_set():
                return
            marker = data["marker"]
            self.report(marker)
            self.latest = None
            raw = data.get("checks", [])
            valid = isinstance(raw, (tuple, list)) and 1 <= len(raw) <= 3 and all(
                type(x) is int and 0 <= x <= 100 for x in raw)
            self.checks = list(raw) if valid else []
            self.last_update = time.monotonic()
            ar = data.get("ar")
            if isinstance(ar, dict):
                waves, likes = ar.get("waves"), ar.get("likes")
                palm = ar.get("palm")
                if (type(waves) is int and waves >= 0 and type(likes) is int and likes >= 0
                        and (palm is None or (isinstance(palm, list) and len(palm) == 3
                                              and all(isinstance(x, (int, float)) for x in palm)))):
                    self.ar = {"waves": waves, "likes": likes, "palm": palm}
            if (self.op=="booth" and marker=="live" and self.checks and 100 in self.checks
                    and isinstance(data.get("jpeg"),str) and data["jpeg"].startswith("/9j/")
                    and len(data["jpeg"])<1150000):
                self.serial += 1
                self.latest = data["jpeg"]
            elif marker=="live":
                self.marker = "paused"
            if self.marker != "live":
                self.displayed = None

    def shutter(self):
        """Bind cloud opt-in to the last frame sent to the countdown, never a later frame."""
        with self._gate:
            if self.is_set() or self.op != "booth" or self.marker != "live" or not self.displayed:
                return None
            jpeg, count, timestamp = self.displayed
            now = time.monotonic()
            if now - timestamp > 1.5:
                return None
            return hashlib.sha256(jpeg.encode()).digest(), count, now + 25

    def hints(self, serial=None):
        with self._gate:
            if self.is_set():
                return {"marker":""}
            self.refresh = time.monotonic()
            info = {"marker":self.marker}
            if self.op in ("booth","talk","gesture","ok"):
                info["elapsed"] = int(1000*(self.refresh-self.started)) if self.started else 0
                info["checks"] = self.checks
                if self.op == "talk":
                    info["heard"] = self.heard
                    info["level"] = self.level
                    if self.turn is not None:
                        info["parts"] = min(3, len(self.turn.parts))
                if self.op=="booth" and self.marker=="live":
                    if self.refresh-self.last_update>.64:
                        self.latest = None
                        self.displayed = None
                        info["marker"] = "paused"
                    elif self.latest and str(self.serial)!=serial:
                        info.update(jpeg=self.latest,serial=self.serial)
                        self.displayed = self.latest, len(self.checks), self.last_update
                if self.op == "booth" and self.ar:
                    info["ar"] = dict(self.ar)
            return info


class Station:
    MAX_VISITS = 128
    MAX_SESSIONS = 64
    OUTSIDE_SECONDS = 90
    IDLE_SECONDS = 15 * 60  # abandoned in the middle of a visit
    RELEASE_SECONDS = 3  # a closing preview hands the board back within this

    def __init__(self, board=None, mode=None, conversation=None, gifts=None, tts=_DEFAULT, seedream=_DEFAULT):
        self.board = board
        self.mode = mode or ("board" if board else "demo")
        self.conversation = conversation
        self.gifts = gifts
        self.tts = MiniMaxTTS() if tts is _DEFAULT else tts
        self.seedream = None
        if self.mode in ("desktop", "board"):
            self.seedream = Seedream() if seedream is _DEFAULT else seedream
        self.visits = OrderedDict()
        self.sessions = OrderedDict()
        # A journey is the full four-resident route. The first completed
        # journey keeps the original script, and the next one unlocks the
        # expanded random topic pool.
        self.completed_journeys = 0
        self.active = {}
        self.viewer = None
        self.lock = threading.Lock()

    @property
    def online(self):
        return bool(self.board and self.board.ready)

    def _in_use(self, key):
        return key in self.active or (self.viewer and self.viewer.key == key and self.viewer.alive())

    def _sensing(self, *, besides=None):
        """Signals still collecting. A cancelled one may linger while a device winds down."""
        return any(k != besides and not s.is_set() for k, s in self.active.items())

    def _release(self, key):
        self.visits[key].photo_proof = None
        self.visits[key].ai_photo = None
        self.visits[key].ai_photo_busy = False
        if key in self.active:
            self.active[key].set()
        if self.viewer and self.viewer.key == key:
            self.viewer.close()

    def _supersede(self, sid, key, *, opened):
        """One page shows one visit per group, so a new visit id retires stale ones.

        Their sensors and previews are always released. With ``opened`` a door
        that opened but was never entered (the page paused mid-knock and came
        back with a new id) is forgotten too, so its resident is not skipped
        and never becomes a ``from.X`` the group has not met.
        """
        for other, visit in list(self.visits.items()):
            if other == key or visit.session != sid:
                continue
            self._release(other)
            if opened and visit.entry and not visit.seen:
                del self.visits[other]

    def _reset(self, sid):
        for key, visit in list(self.visits.items()):
            if visit.session == sid:
                self._release(key)
                if self.viewer and self.viewer.key == key:
                    self.viewer = None
                del self.visits[key]
        self.sessions.pop(sid, None)

    def _expire(self, now):
        for visit in self.visits.values():
            if visit.photo_proof and visit.photo_proof[2] <= now:
                visit.photo_proof = None
        for sid, group in list(self.sessions.items()):
            if now - group.touched >= (self.OUTSIDE_SECONDS if group.outside else self.IDLE_SECONDS):
                self._reset(sid)

    def cleanup(self):
        with self.lock:
            self._expire(time.monotonic())

    def _new_visit(self, sid, key):
        if sid not in self.sessions:
            if len(self.sessions) >= self.MAX_SESSIONS:
                live = {v.session for k, v in self.visits.items() if self._in_use(k)}
                oldest = next((s for s in self.sessions if s not in live), None)
                if oldest is None:
                    raise Busy
                self._reset(oldest)
            self.sessions[sid] = Session(journey=self.completed_journeys + 1)
        if len(self.visits) >= self.MAX_VISITS:
            oldest = next((k for k in self.visits if not self._in_use(k)), None)
            if oldest is None:
                raise Busy
            del self.visits[oldest]
        self.visits[key] = Visit(sid, key=key, journey=self.sessions[sid].journey)

    def status(self):
        with self.lock:
            self._expire(time.monotonic())
            signal = next(iter(self.active.values()), None)
            last = next((v for v in reversed(self.visits.values()) if v.entry), None)
            viewer = self.viewer
            state = dict(sensor=signal.op if signal else None, marker=signal.marker if signal else None,
                         preview=bool(viewer and viewer.alive() and time.monotonic()-viewer.updated < .65),
                         lastEntry=last.entry if last else None,
                         lastResponse=last.receipt["stamp"]["response"] if last and last.receipt else None,
                         lastResident=last.resident if last else None,
                         lastDialogue=last.dialogue if last else None,
                         lastMotion=last.motion if last else None,
                         completed=sum(len(group.stamps) for group in self.sessions.values()))
        return dict(app=APP, mode=self.mode, online=self.online, state=state,
                    seedream=bool(self.seedream and self.seedream.enabled),
                    gifts=self.gifts.status() if self.gifts else {"enabled": False},
                    preview=self.mode != "demo" and (isinstance(self.board, BoardLink) or hasattr(self.board, "stream")),
                    conversation=getattr(self.conversation, "capability", "off"),
                    dialogueEngine=getattr(getattr(self.conversation, "chat", None), "backend", "off"),
                    canConnect=isinstance(self.board, BoardLink), script=SCRIPTS, ring=RING)

    def view(self, key, serial=None):
        with self.lock:
            stream = self.viewer
        if not stream or stream.key != key:
            return {"closed": True}
        return stream.view(serial)

    def feedback(self, key, serial=None):
        with self.lock:
            current = self.active.get(key)
            return current.hints(serial) if current else {"marker": ""}

    def ar_photo_metadata(self):
        path = ROOT / "photobooth" / "LocalAiServer" / "output" / "latest_photo.png"
        try:
            stat = path.stat()
            if stat.st_size > 128:
                return {"mtime_ns": stat.st_mtime_ns, "size": stat.st_size}
        except OSError:
            pass
        return {"mtime_ns": 0, "size": 0}

    def ar_photo(self, after=0):
        """Return a newer Unity AR keepsake, if the optional booth wrote one."""
        path = ROOT / "photobooth" / "LocalAiServer" / "output" / "latest_photo.png"
        try:
            stat = path.stat()
            if stat.st_mtime_ns > after and stat.st_size > 128:
                return path.read_bytes()
        except OSError:
            pass
        return None

    def _background_photo(self, key, visit, jpeg, count):
        """Start the paid image call after a qualifying pose from the idle preview.

        The worker never blocks the camera or the dialogue request. A visitor
        who says “不拍照” before the call finishes cancels the result.
        """
        with self.lock:
            group = self.sessions.get(visit.session)
            if (not self.seedream or not self.seedream.enabled or not group
                    or self.visits.get(key) is not visit or group.no_photo or group.no_camera
                    or not visit.resident or visit.entry == "demo" or visit.ai_photo is not None
                    or visit.ai_photo_busy or visit.receipt or visit.gift is not None):
                return
            visit.ai_photo_busy = True
            visit.photo_proof = (hashlib.sha256(jpeg.encode()).digest(),
                                 count if count in (1, 2, 3) else 1,
                                 time.monotonic() + 90)
            resident = visit.resident

        def generate():
            image = self.seedream.generate(jpeg, resident, count if count in (1, 2, 3) else 1)
            with self.lock:
                if self.visits.get(key) is visit and self.sessions.get(visit.session) is group \
                        and not group.no_photo and not group.no_camera and not visit.receipt:
                    visit.ai_photo = image
                visit.ai_photo_busy = False

        threading.Thread(target=generate, name="seedream-background", daemon=True).start()

    def speech(self, text, resident):
        """Synthesize one currently visible resident line in memory."""
        return self.tts.synthesize(text, resident) if self.tts else None

    def portrait(self, key, sid, jpeg, consent):
        """Return the in-flight portrait, or synchronously finish a late frame.

        The normal path has already started in the idle preview. The JPEG
        argument remains as a fallback for a visitor who reaches the postcard
        before that background request has finished.
        """
        if consent is not True:
            raise PermissionError
        if jpeg is not None and (not isinstance(jpeg, str) or not jpeg.startswith("/9j/") or len(jpeg) >= 1150000):
            raise ValueError
        with self.lock:
            self._expire(time.monotonic())
            visit = self.visits.get(key)
            group = self.sessions.get(sid)
            if (not visit or visit.session != sid or not group or group.no_photo or group.no_camera
                    or visit.entry == "demo" or visit.receipt or visit.gift is not None):
                raise PermissionError
            if not self.seedream or not self.seedream.enabled:
                raise PermissionError
            if visit.ai_photo is not None:
                image = visit.ai_photo
                visit.ai_photo = None
                visit.photo_proof = None
                return image
            if jpeg is None or visit.ai_photo_busy:
                return None
            digest = hashlib.sha256(jpeg.encode()).digest()
            if not visit.photo_proof:
                # The browser sends the exact frame that ended the live booth
                # turn. `photo_done` is set only after the server has admitted
                # that booth, so this does not open a general image proxy.
                if not visit.photo_done:
                    raise PermissionError
                visit.photo_proof = (digest,
                                     visit.party if visit.party in (1, 2, 3) else 1,
                                     time.monotonic() + 25)
            if visit.photo_proof[0] != digest:
                raise PermissionError
            visit.ai_photo_busy = True
            count = visit.photo_proof[1]
            visit.photo_proof = None
            resident = visit.resident
        image = self.seedream.generate(jpeg, resident, count)
        with self.lock:
            if (self.visits.get(key) is not visit or group.no_photo or group.no_camera
                    or visit.receipt or visit.gift is not None):
                visit.ai_photo_busy = False
                return None
            visit.ai_photo_busy = False
        return image

    def _view(self, key, visit, group):
        if (not self.online or self.mode == "demo" or group.no_camera or visit.entry == "demo" or visit.receipt
                or not (isinstance(self.board, BoardLink) or hasattr(self.board, "stream"))):
            return {"event": "unavailable", "session": group.flags()}
        # The door asks for a preview right after the previous visit. Release
        # that visit's leftovers now instead of answering 409 until they expire.
        self._supersede(visit.session, key, opened=False)
        if self.viewer and self.viewer.alive():
            if self.viewer.key != key:
                raise Busy
            return {"event": "view"}
        if self._sensing(besides=key):
            raise Busy
        # A cancelled sensor may hold the board for a moment longer. The
        # preview worker waits for it, so the door can start listening now.
        self.viewer = Preview(self.board, key,
                              lambda jpeg, count: self._background_photo(key, visit, jpeg, count))
        self.viewer.worker.start()
        return {"event": "view"}

    def act(self, action, key, session, resident=None, round=None, choice=None, topic_id=None):
        key = str(uuid.UUID(key))
        sid = str(uuid.UUID(session))
        if resident is not None and (action not in ("demo", "tap") or self.mode not in ("demo", "hardware") or resident not in SCRIPTS):
            raise ValueError("Invalid rehearsal")
        if action == "talk" and (type(round) is not int or not 0 <= round <= 2):
            raise ValueError("Invalid round")
        if choice is not None and (action != "talk" or type(choice) is not int or not 0 <= choice <= 2):
            raise ValueError("Invalid choice")
        if topic_id is not None and (action != "talk" or not isinstance(topic_id, str)):
            raise ValueError("Invalid topic")
        if action == "connect" and isinstance(self.board, BoardLink):
            return {"event": "connected" if self.board.reconnect() else "unavailable"}
        with self.lock:
            now = time.monotonic()
            self._expire(now)
            if action == "reset":
                self._reset(sid)
                return {"event": "reset"}
            visit = self.visits.get(key)
            if visit and visit.session != sid:
                raise ValueError("Visit belongs to a different session")
            if action == "outside":
                if sid in self.sessions:
                    self.sessions[sid].return_outside(now)
                return {"event": "outside"}
            if action == "shutter":
                signal = self.active.get(key)
                if not visit or not signal or signal.op != "booth":
                    return {"event": "consent_required"}
                if self.seedream and self.seedream.enabled:
                    visit.photo_proof = signal.shutter()
                signal.set()
                return {"event": "shutter", "seedream": bool(visit.photo_proof)}
            if action in ("cancel", "unview"):
                if visit and key in self.active:
                    self.active[key].set()
                if visit and action == "unview" and self.viewer and self.viewer.key == key:
                    self.viewer.close()
                return {"event": "closed" if action == "unview" else "cancelled"}
            if key in self.active:
                raise Busy
            if visit is None:
                if action not in ("tap", "listen", "demo", "view"):
                    raise ValueError("Knock before visiting")
                self._new_visit(sid, key)
                visit = self.visits[key]
            group = self.sessions[sid]
            if not visit.entry and action in ("view", "listen"):
                group.return_outside(now)
            self.visits.move_to_end(key)
            self.sessions.move_to_end(sid)
            if not group.outside and not visit.receipt:
                group.touched = now
            if action == "view":
                return self._view(key, visit, group)
            if action in ("photo", "peace"):
                return {"event": "consent_required"}
            if action in ("tap", "demo") or (action == "listen" and visit.entry):
                # The same visit id always gets the same door back.
                if not visit.entry:
                    self._supersede(sid, key, opened=True)
                source = "demo" if self.mode == "demo" or action == "demo" else "touch"
                return group.open(visit, source, resident, now)
            if action != "listen" and not visit.entry:
                raise ValueError("Knock before visiting")
            if action == "listen" and group.complete():
                # All four met, nothing to listen for. Older pages treat this as
                # "unavailable"; newer ones read ``complete`` and show the finale.
                return {"event": "unavailable", "complete": True,
                        "session": dict(met=group.met.copy(), cards=group.cards.copy(), **group.flags())}
            if action == "stamp":
                if self.viewer and self.viewer.key == key:
                    self.viewer.close()
                result = group.stamp(visit)
                if result.get("finale") and not getattr(group, "counted", False):
                    group.counted = True
                    self.completed_journeys += 1
                return result
            if action == "gift":
                if visit.receipt and visit.gift is None:
                    raise ValueError("Gift stage has ended")
                if self.viewer and self.viewer.key == key:
                    self.viewer.close()
                group.commit(visit)
                if visit.gift is None:
                    # Retain the result on this visit, including failures. HTTP
                    # retries must not repeat a physical action.
                    visit.gift = {"state": "disabled"}
                    if self.mode != "demo" and visit.entry != "demo" and self.gifts:
                        visit.gift = self.gifts.dispense(visit.resident)
                return {"event": "gift", "gift": dict(visit.gift)}
            if visit.receipt or action not in {"listen", "party", "talk", "gesture", "ok", "booth"}:
                raise ValueError("Invalid action")
            if action != "listen":
                group.commit(visit)  # the group is really with this resident now
            if action == "party" and (visit.greeting or visit.entry == "demo" or group.no_camera
                                      or self.mode == "demo" or not self.online):
                # No headcount without a camera; the greeting and relay still come.
                return group.opening(visit, 1 if visit.entry == "demo" else 0)
            selected = visit.topic(round) if action == "talk" else None
            if topic_id is not None and topic_id != (selected or {}).get("id"):
                raise ValueError("Topic does not belong to this visit")
            topic = selected
            if action == "talk" and (choice is not None or visit.entry == "demo"):
                item = topic or SCRIPTS[visit.resident]["rounds"][round]
                examples = item["choices"] + [""]
                example = item["demo"] if choice is None else examples[choice]
                result = answer_round(visit.resident, round, [example], demo=choice is None,
                                      topic=topic)
                group.collect(visit, result)
                return result
            if visit.entry == "demo":
                return {"event": "done" if action == "gesture" else "unavailable"}
            if self.mode == "demo" or not self.online:
                return {"event": "unavailable"}
            if action in ("gesture", "ok") and group.no_camera:
                return {"event": "consent_required"}
            if action == "booth" and (group.no_camera or group.no_photo):
                return {"event": "consent_required"}
            viewer = self.viewer
            if viewer and viewer.alive() and viewer.key != key:
                raise Busy
            own_preview = bool(viewer and viewer.key == key and viewer.alive() and not group.no_camera)
            # Our own preview serialises its turns; the board must be idle,
            # including a cancelled sensor that is still winding down.
            if self.active if not own_preview else self._sensing():
                raise Busy
            if action == "booth":
                if visit.dialogue is None or visit.photo_done:
                    return {"event": "consent_required"}
                visit.photo_done = True
            stop = self.active[key] = Signal(action)
        try:
            device = viewer if own_preview else self.board
            if viewer and viewer.key == key and not own_preview:
                # The preview dropped, or the camera was declined: carry on with
                # the board's own capture instead of failing the whole visit.
                self._retire(viewer)
            op = SCRIPTS[visit.resident]["gesture"] if action == "gesture" else action
            if action == "talk":
                result = self._talk(device, visit, round, stop, topic=topic)
            else:
                result = device.sense(op, stop)
            with self.lock:
                now = time.monotonic()
                self._expire(now)
                if stop.is_set():
                    return {"event": "cancelled"}
                event = result["event"]
                if action == "listen" and event == "double_knock":
                    if group.complete():
                        return {"event": "unavailable", "complete": True}
                    self._supersede(sid, key, opened=True)
                    return group.open(visit, "microphone", None, now)
                if action == "party" and event == "group":
                    return group.opening(visit, result.get("count"))
                if action == "talk":
                    if event == "declined":
                        visit.photo_done = True
                        group.decline(result.get("noCamera"))
                        if group.no_camera and self.viewer and self.viewer.key == key:
                            self.viewer.close()
                        visit.dialogue = "silent"
                        return {"event": "declined", "noCamera": group.no_camera, "noPhoto": group.no_photo,
                                "session": group.flags()}
                    if event == "answered":
                        group.collect(visit, result)
                        return result
                if action == "ok":
                    # Only the gift request may actuate. Keep the earlier motion score.
                    return {"event": "done" if event == "hand" else "timeout" if event == "timeout" else "unavailable"}
                if action == "gesture":
                    if event == "hand":
                        visit.motion = "recognized"
                        return {"event": "done"}
                    visit.motion = "incomplete" if result.get("seen") else "no_hand"
                    if event == "timeout":
                        return {"event": "timeout", "seen": bool(result.get("seen"))}
                return {"event": event if event in ("timeout", "cancelled") else "unavailable"}
        except Busy:
            if action == "booth":
                with self.lock:
                    visit.photo_done = False
            raise
        except Exception as exc:
            print("Sensor unavailable:", action, type(exc).__name__, flush=True)
            return {"event": "cancelled" if stop.is_set() else "unavailable"}
        finally:
            stop.set()
            stop.turn = None
            with self.lock:
                if self.active.get(key) is stop:
                    self.active.pop(key, None)

    def _retire(self, viewer):
        """Close a preview and give its worker a moment to hand the board back."""
        viewer.close()
        if viewer.worker.is_alive():
            viewer.worker.join(self.RELEASE_SECONDS)
        with self.lock:
            if self.viewer is viewer:
                self.viewer = None

    def _talk(self, device, visit, index, stop, topic=None):
        if self.conversation:
            if self.conversation.recognizer is None:
                return answer_round(visit.resident, index, [], topic=topic)
            stop.turn = self.conversation.listen(visit.party)
        result = device.sense("talk", stop)
        if stop.is_set() or result["event"] in ("cancelled", "unavailable", "declined"):
            return result
        texts = stop.turn.finish(stop) if stop.turn else result.get("heard", [])
        return answer_round(visit.resident, index, texts, stop=stop,
                            chat=getattr(self.conversation, "chat", None), topic=topic)


class StationServer(ThreadingHTTPServer):
    def service_actions(self):
        self.station.cleanup()


class Handler(BaseHTTPRequestHandler):
    def log_message(self, *args):
        pass

    def respond(self, data, status=200, kind="application/json", cache=False):
        payload = data if isinstance(data, bytes) else json.dumps(data, ensure_ascii=False, separators=(',', ':')).encode()
        self.send_response(status)
        self.send_header("Content-Type", kind)
        self.send_header("Content-Length", str(len(payload)))
        self.send_header("Cache-Control", "private, max-age=1800" if cache else "no-store")
        self.send_header("X-Content-Type-Options", "nosniff")
        self.send_header("Permissions-Policy", "camera=(), microphone=(), geolocation=()")
        self.send_header("Content-Security-Policy",
                         "default-src 'self'; img-src 'self' data: blob:; connect-src 'self' blob:; "
                         "frame-ancestors 'none'; object-src 'none'; base-uri 'none'; form-action 'none'")
        self.end_headers()
        try:
            self.wfile.write(payload)
        except ConnectionError:
            pass

    def local_host(self):
        port = self.server.server_port
        return self.headers.get("Host") in (f"127.0.0.1:{port}", f"localhost:{port}")

    def do_GET(self):
        if not self.local_host():
            return self.respond({}, 403)
        if not self.path.startswith("/"):
            return self.respond({}, 404)
        path = urlsplit(self.path).path
        if path == "/api/status":
            self.respond(self.server.station.status())
        elif path.startswith("/api/view/"):
            serial = parse_qs(urlsplit(self.path).query).get("n",[None])[0]
            self.respond(self.server.station.view(path.removeprefix("/api/view/"),serial))
        elif path.startswith("/api/feedback/"):
            serial = parse_qs(urlsplit(self.path).query).get("n",[None])[0]
            self.respond(self.server.station.feedback(path.removeprefix("/api/feedback/"), serial))
        elif path == "/api/ar-photo":
            try:
                after = int(parse_qs(urlsplit(self.path).query).get("after", ["0"])[0])
            except (TypeError, ValueError):
                after = 0
            image = self.server.station.ar_photo(after)
            if image:
                self.respond(image, kind="image/png")
            else:
                self.respond({"event": "pending"}, 404)
        elif path == "/api/ar-photo-meta":
            self.respond(self.server.station.ar_photo_metadata())
        else:
            try:
                file = asset(path)
                if file:
                    suffix = file.suffix.lower()
                    return self.respond(file.read_bytes(), kind=TYPES[suffix],
                                        cache=suffix not in (".html", ".css", ".js", ".mjs", ".json"))
            except (OSError, ValueError, RuntimeError):
                pass
            self.respond({}, 404)

    def do_POST(self):
        if (not self.local_host() or self.headers.get("Origin") != "http://" + self.headers["Host"]
                or self.headers.get_content_type() != "application/json"):
            return self.respond({}, 403)
        limits = {"/api/action": 512, "/api/speech": 4096, "/api/seedream": 1150512}
        if self.path not in limits:
            return self.respond({}, 404)
        try:
            self.connection.settimeout(4)
            length = int(self.headers.get("Content-Length", "0"))
            if not 1 <= length <= limits[self.path]:
                raise ValueError
            args = json.loads(self.rfile.read(length))
            if self.path == "/api/seedream":
                if not isinstance(args, dict) or not all(isinstance(args.get(k), str) for k in ("id", "session")):
                    raise ValueError
                image = self.server.station.portrait(args["id"], args["session"], args.get("jpeg"), args.get("consent"))
                if not image:
                    return self.respond({"event": "pending"}, 202)
                return self.respond(image, kind="image/png" if image.startswith(b"\x89PNG") else "image/jpeg")
            if self.path == "/api/speech":
                if not isinstance(args, dict) or not isinstance(args.get("text"), str):
                    raise ValueError
                text = args["text"].strip()
                resident = args.get("resident")
                if not text or len(text) > 1000 or resident not in SCRIPTS:
                    raise ValueError
                audio = self.server.station.speech(text, resident)
                if not audio:
                    return self.respond({"event": "unavailable"}, 503)
                return self.respond(audio, kind="audio/mpeg")
            if not all(isinstance(args[name], str) for name in ("id", "session", "action")):
                raise ValueError
            if args["action"] == "photo" and args.get("consent") is not True:
                return self.respond({"event": "consent_required"}, 403)
            result = self.server.station.act(args["action"], args["id"], args["session"],
                                             args.get("resident"), args.get("round"), args.get("choice"),
                                             args.get("topicId"))
            if result.get("event") == "consent_required":
                return self.respond(result,403)
        except PermissionError:
            return self.respond({"event": "consent_required"}, 403)
        except (ValueError, TypeError, KeyError, TimeoutError):
            return self.respond({"event": "invalid"}, 400)
        except Busy:
            return self.respond({"event": "busy"}, 409)
        self.respond(result)


def serve(port=8765, board=None, mode=None, *, dialogue=None, gifts=None):
    with StationServer(("127.0.0.1", port), Handler) as server:
        from .dialogue import Conversation
        if board and dialogue is None:
            dialogue = Conversation()
            threading.Thread(target=dialogue.prepare,daemon=True).start()
        server.station = Station(board, mode, dialogue, gifts)
        if isinstance(board, BoardLink):
            threading.Thread(target=board.reconnect, daemon=True).start()
        print(f"http://127.0.0.1:{server.server_port}/  {server.station.mode}", flush=True)
        try:
            server.serve_forever()
        except KeyboardInterrupt:
            pass
        finally:
            if server.station.viewer:
                server.station.viewer.close()
                server.station.viewer.worker.join(2)
            if board:
                board.close()
            if dialogue:
                dialogue.close()
            if gifts:
                gifts.close()


def parser():
    cli = argparse.ArgumentParser(description=__doc__)
    cli.add_argument("--port", type=int)
    group = cli.add_mutually_exclusive_group()
    group.add_argument("--board", action="store_true", help="Use PineaCAM for sound and gestures")
    group.add_argument("--desktop", action="store_true", help="Enable local microphone and camera gestures")
    group.add_argument("--hardware-test", action="store_true", help="USB servo test station without camera or dialogue models")
    cli.add_argument("--host", default="10.6.178.1")
    cli.add_argument("--camera", type=int, default=0)
    cli.add_argument("--servo-port", default=os.environ.get("KNOCK_SERVO_PORT"),
                     help="UNO USB serial port, e.g. COM3; omitted means no physical gifts")
    return cli


def config(args):
    mode = "board" if args.board else "desktop" if args.desktop else "hardware" if getattr(args, "hardware_test", False) else "demo"
    return mode, args.port or {"demo":8765, "desktop":8766, "board":8767, "hardware":8767}[mode]


def device(args):
    if args.board:
        return BoardLink(args.host)
    if args.desktop:
        from .desktop import DesktopSensors
        sensors = DesktopSensors(args.camera)
        sensors.prepare()
        return sensors
    return None


if __name__ == "__main__":
    args = parser().parse_args()
    mode, port = config(args)
    gifts = configured_gifts(args, mode)
    serve(port, device(args), mode, gifts=gifts)
