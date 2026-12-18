"""Loopback-only station. The default demo uses no sensors, network or credentials."""
import argparse
import hashlib
import json
import mimetypes
import threading
import time
import uuid
from collections import OrderedDict
from dataclasses import asdict
from http.server import BaseHTTPRequestHandler, ThreadingHTTPServer
from urllib.parse import parse_qs, urlsplit

from .board import BoardLink, Busy, ROOT
from .lines import GREETINGS
from .encounter import select_question
from .eleven import MODEL, fingerprint
from .preview import Preview
from .story import BY_KEY, MODELS, RESIDENTS, Visit

APP = "knock-qingdao-v6"
WEB = ROOT / "web"
ASSETS = {"/": WEB / "index.html"}
AUDIO = WEB / "voices" / "eleven"
def approved_voices():
    try:
        manifest = json.loads((AUDIO / "cast.json").read_text("utf-8"))
    except (OSError,ValueError):
        return {}
    return manifest["lines"] if manifest.get("model")==MODEL else {}

CAST_LINES=approved_voices()
SPOKEN=[]
TOTAL=0
for name in ("camera.js", "room.css", "room.js", "studio.js", "actor.js", "effects.js", "ticket.js",
             "sound.js", "props.js", "scenes/rehearsal.png", "visit.css", "vendor/scene.js", "vendor/qr.js", "scenes/porch.webp"):
    ASSETS["/" + name] = WEB / name
for person in RESIDENTS:
    for ext, folder in (("webp", "scenes"), ("png", "portraits")):
        asset = f"{folder}/{person.key}.{ext}"
        ASSETS["/" + asset] = WEB / asset
    scripted = {**person.lines(), **{"hello_"+tag:line for tag,line in GREETINGS[person.key].items()}}
    for field,text in scripted.items():
        TOTAL+=1
        clip=person.key+"-"+field
        record=CAST_LINES.get(clip)
        path=AUDIO/(clip+".wav")
        if (record and record["script"]==fingerprint(person.key,text)
                and path.is_file() and hashlib.sha256(path.read_bytes()).hexdigest()==record["wave"]):
            ASSETS["/voices/"+clip+".wav"] = path
            SPOKEN.append(clip)
    ASSETS[f"/models/{person.key}.glb"] = ROOT / "ip设计参考" / (MODELS[person.key] + "3d模型.glb")
for icon in (WEB / "icons").glob("*.svg"):
    ASSETS["/icons/" + icon.name] = icon


class Signal(threading.Event):
    """Ephemeral microphone turn or one admitted camera frame, scoped to a live visit."""
    def __init__(self, op=None):
        super().__init__()
        self.op = op
        self.question = None
        self.marker = ""
        self.refresh = time.monotonic()
        self.started = None
        self.serial = 0
        self.checks = []
        self.latest = None
        self.last_update = 0.
        self.turn = None
        self.done = False
        self._gate = threading.RLock()

    def is_set(self):
        return super().is_set() or time.monotonic()-self.refresh > 5

    def set(self):
        super().set()
        with self._gate:
            self.latest = None
            self.checks = []

    def report(self, marker):
        if marker not in {"","ready","first","present","hold","closer","reverse","consenting",
                           "speaking","next","thinking","voicing","crowd","center","live","paused"}:
            return
        with self._gate:
            self.marker = marker
            if self.started is None and marker:
                self.started = time.monotonic()

    def audio(self, pcm):
        if self.op=="talk" and self.turn and not self.done and not self.is_set():
            self.done = self.turn.feed(pcm,self.report)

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
            if (self.op=="booth" and marker=="live" and self.checks and min(self.checks)==100
                    and isinstance(data.get("jpeg"),str) and data["jpeg"].startswith("/9j/")
                    and len(data["jpeg"])<1150000):
                self.serial += 1
                self.latest = data["jpeg"]
            elif marker=="live":
                self.marker = "paused"

    def hints(self, serial=None):
        with self._gate:
            if self.is_set():
                return {"marker":""}
            self.refresh = time.monotonic()
            info = {"marker":self.marker}
            if self.op in ("booth","talk","gesture"):
                info["elapsed"] = int(1000*(self.refresh-self.started)) if self.started else 0
                info["checks"] = self.checks
                if self.op=="talk" and self.turn is not None:
                    info["parts"] = min(3, len(self.turn.parts))
                if self.op=="booth" and self.marker=="live":
                    if self.refresh-self.last_update>.64:
                        self.latest = None
                        info["marker"] = "paused"
                    elif self.latest and str(self.serial)!=serial:
                        info.update(jpeg=self.latest,serial=self.serial)
            return info


class Station:
    def __init__(self, board=None, mode=None, conversation=None):
        self.board = board
        self.mode = mode or ("board" if board else "demo")
        self.conversation = conversation
        self.visits = OrderedDict()
        self.active = {}
        self.viewer = None
        self.recent = {}
        self.prompt = None
        self.lock = threading.Lock()

    @property
    def online(self):
        return bool(self.board and self.board.ready)

    def status(self):
        with self.lock:
            signal = next(iter(self.active.values()),None)
            last = next((v for v in reversed(self.visits.values()) if v.entry),None)
            viewer=self.viewer
            state = dict(sensor=signal.op if signal else None, marker=signal.marker if signal else None,
                         preview=bool(viewer and viewer.alive() and time.monotonic()-viewer.updated<.65),
                         lastEntry=last.entry if last else None,
                         lastResponse=last.ticket.response if last and last.ticket else None,
                         lastResident=last.resident.key if last else None,
                         lastDialogue=last.dialogue if last else None,
                         lastMotion=last.motion if last else None,
                         completed=sum(v.ticket is not None for v in self.visits.values()))
        return dict(app=APP, mode=self.mode, online=self.online, state=state,
                    speech={"model":MODEL,"clips":SPOKEN,"total":TOTAL},
                    preview=self.mode!="demo" and (isinstance(self.board,BoardLink) or hasattr(self.board,"stream")),
                    conversation=self.conversation.capability if self.conversation else "off",
                    dialogueEngine=getattr(getattr(self.conversation,"chat",None),"backend","off"),
                    canConnect=isinstance(self.board, BoardLink), residents=[dict(asdict(r),demoReply=r.lines().get("talk_exam","")) for r in RESIDENTS])

    def view(self,key,serial=None):
        with self.lock:
            stream=self.viewer
        if not stream or stream.key!=key:
            return {"closed":True}
        return stream.view(serial)

    def feedback(self, key, serial=None):
        with self.lock:
            current = self.active.get(key)
            return current.hints(serial) if current else {"marker":""}

    def act(self, action, key, resident=None, index=None):
        key = str(uuid.UUID(key))
        if action=="connect" and isinstance(self.board, BoardLink):
            return {"event":"connected" if self.board.reconnect() else "unavailable"}
        if resident is not None and (resident not in BY_KEY or self.mode!="demo"):
            raise ValueError("Invalid rehearsal")
        with self.lock:
            if action=="unview":
                if self.viewer and self.viewer.key==key:
                    if key in self.active:
                        self.active[key].set()
                    self.viewer.close()
                if self.prompt and self.prompt[0]==key:
                    self.prompt=None
                return {"event":"closed"}
            if action=="cancel":
                if key in self.active:
                    self.active[key].set()
                return {"event":"cancelled"}
            if key in self.active:
                raise Busy
            if key not in self.visits:
                if action not in ("tap","listen","demo","view"):
                    raise ValueError
                if len(self.visits)>=128:
                    oldest = next((k for k in self.visits if k not in self.active and
                                   not (self.viewer and self.viewer.alive() and k==self.viewer.key)),None)
                    if not oldest:
                        raise Busy
                    self.visits.pop(oldest)
                self.visits[key] = Visit(BY_KEY.get(resident))
            visit = self.visits[key]
            self.visits.move_to_end(key)
            if action=="view":
                if (not self.online or self.mode=="demo" or visit.camera_declined or visit.entry=="demo"
                    or not (isinstance(self.board,BoardLink) or hasattr(self.board,"stream"))):
                    return {"event":"unavailable"}
                if self.viewer and self.viewer.alive():
                    if self.viewer.key!=key:
                        raise Busy
                    return {"event":"view"}
                if self.active and key not in self.active:raise Busy
                self.viewer=Preview(self.board,key)
                self.viewer.worker.start()
                return {"event":"view"}
            if action in ("photo","peace"):
                return {"event":"consent_required"}
            if visit.ticket:
                return dict(event="ticket",ticket=asdict(visit.ticket))
            if action in ("tap","demo") or (action=="listen" and visit.entry):
                source = "demo" if action=="demo" else "touch"
                return dict(event="open",resident=visit.knock(source).key,entry=visit.entry)
            if action=="choose" and visit.entry:
                return dict(event="chosen",index=visit.choose(index))
            if action in ("skip","touch","simulate") and visit.entry:
                if action=="simulate" and visit.entry!="demo":
                    raise ValueError
                return dict(event="ticket",ticket=asdict(visit.finish("demo" if action=="simulate" else action)))
            if action!="listen" and not (action in {"party","talk","gesture","booth"} and visit.entry):
                raise ValueError
            if not self.online or visit.entry=="demo":
                return {"event":"unavailable"}
            if self.active:
                raise Busy
            if action=="talk" and visit.answer is not None:
                return {"event":"chosen","index":visit.answer}
            if action in ("booth","party","gesture") and visit.camera_declined:
                return {"event":"consent_required"}
            viewer=self.viewer
            if viewer and viewer.alive() and viewer.key!=key:
                raise Busy
            if action=="booth":
                if visit.answer is None or visit.photo_done:
                    return {"event":"consent_required"}
                visit.photo_done = True
            stop = self.active[key] = Signal(action)
            if action=="talk" and self.prompt and self.prompt[0]==key:
                stop.question=self.prompt[1]
                self.prompt=None
        try:
            if action=="talk" and self.conversation:
                stop.turn = self.conversation.listen(visit.party)
            op = visit.resident.gesture if action=="gesture" else action
            if viewer and viewer.key==key:
                if not viewer.alive():
                    return {"event":"unavailable"}
                result=viewer.sense(op,stop)
            else:
                result = self.board.sense(op,stop)
            if stop.is_set():
                return {"event":"cancelled"}
            if action=="talk" and stop.turn is not None:
                texts = stop.turn.finish(stop)
                result = self.conversation.reply(visit.resident,texts,visit.party,stop)
                texts.clear()
            with self.lock:
                if stop.is_set():
                    return {"event":"cancelled"}
                event = result["event"]
                if action=="listen" and event=="double_knock":
                    found = visit.knock("microphone")
                    return dict(event="open",resident=found.key,entry=visit.entry)
                if action=="party" and event=="group":
                    visit.party = result["count"] if result.get("count") in (1,2,3) else 0
                    person=visit.resident
                    field,line=select_question(person,visit.party,result,self.recent.get(person.key))
                    self.recent[person.key]=field
                    self.prompt=(key,line) if field.startswith("hello_") else None
                    return dict(event="group",count=visit.party,field=field,line=line)
                if action=="talk":
                    if event=="declined":
                        visit.photo_done = True
                        visit.camera_declined = bool(result.get("noCamera"))
                        if visit.camera_declined and viewer and viewer.key==key:
                            viewer.close()
                        visit.dialogue = "silent"
                        visit.choose(2)
                        return {"event":"declined","noCamera":visit.camera_declined}
                    if event=="answered":
                        result["index"] = visit.choose(result["index"])
                        visit.dialogue = result["engine"]
                        if result.get("field"):
                            result["line"] = visit.resident.lines()[result["field"]]
                        return result
                    visit.dialogue = "silent" if event=="timeout" else "unavailable"
                if action=="gesture":
                    if event=="hand":
                        visit.motion = "recognized"
                        return dict(event="ticket",ticket=asdict(visit.finish("hand")))
                    visit.motion = "incomplete" if result.get("seen") else "no_hand"
                return {"event":event if event in ("timeout","cancelled") else "unavailable"}
        except Busy:
            with self.lock:
                if action=="booth":
                    visit.photo_done = False
            raise
        except Exception as exc:
            print("Sensor unavailable:",action,type(exc).__name__,flush=True)
            return {"event":"unavailable"}
        finally:
            stop.set()
            stop.turn = None
            with self.lock:
                self.active.pop(key,None)


class Handler(BaseHTTPRequestHandler):
    def log_message(self, *args):
        pass

    def respond(self, data, status=200, kind="application/json", cache=False):
        payload = data if isinstance(data, bytes) else json.dumps(data).encode()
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
        path = urlsplit(self.path).path
        if path == "/api/status":
            self.respond(self.server.station.status())
        elif path.startswith("/api/view/"):
            serial = parse_qs(urlsplit(self.path).query).get("n",[None])[0]
            self.respond(self.server.station.view(path.removeprefix("/api/view/"),serial))
        elif path.startswith("/api/feedback/"):
            serial = parse_qs(urlsplit(self.path).query).get("n",[None])[0]
            self.respond(self.server.station.feedback(path.removeprefix("/api/feedback/"), serial))
        elif path in ASSETS and ASSETS[path].is_file():
            file = ASSETS[path]
            kind = {".js": "text/javascript", ".wav": "audio/wav", ".webp": "image/webp",
                    ".glb": "model/gltf-binary", ".svg": "image/svg+xml"}.get(file.suffix)
            self.respond(file.read_bytes(), kind=kind or mimetypes.guess_type(file.name)[0],
                         cache=file.suffix in (".png", ".svg", ".webp", ".glb"))
        else:
            self.respond({}, 404)

    def do_POST(self):
        if (not self.local_host() or self.headers.get("Origin") != "http://" + self.headers["Host"]
                or self.headers.get_content_type() != "application/json"):
            return self.respond({}, 403)
        if self.path != "/api/action":
            return self.respond({}, 404)
        try:
            self.connection.settimeout(4)
            length = int(self.headers.get("Content-Length", "0"))
            if not 1 <= length <= 512:
                raise ValueError
            args = json.loads(self.rfile.read(length))
            if not all(isinstance(args[name], str) for name in ("id", "action")):
                raise ValueError
            if args["action"] == "photo" and args.get("consent") is not True:
                return self.respond({"event": "consent_required"}, 403)
            result = self.server.station.act(args["action"], args["id"], args.get("resident"), args.get("index"))
            if result.get("event") == "consent_required":
                return self.respond(result,403)
        except (ValueError, TypeError, KeyError, TimeoutError):
            return self.respond({"event": "invalid"}, 400)
        except Busy:
            return self.respond({"event": "busy"}, 409)
        self.respond(result)


def serve(port=8765, board=None, mode=None, *, dialogue=None):
    with ThreadingHTTPServer(("127.0.0.1", port), Handler) as server:
        from .dialogue import Conversation
        if board and dialogue is None:
            dialogue = Conversation()
            threading.Thread(target=dialogue.prepare,daemon=True).start()
        server.station = Station(board, mode, dialogue)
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


def parser():
    cli = argparse.ArgumentParser(description=__doc__)
    cli.add_argument("--port", type=int)
    group = cli.add_mutually_exclusive_group()
    group.add_argument("--board", action="store_true", help="Use PineaCAM for sound and gestures")
    group.add_argument("--desktop", action="store_true", help="Enable local microphone and camera gestures")
    cli.add_argument("--host", default="10.6.178.1")
    cli.add_argument("--camera", type=int, default=0)
    return cli


def config(args):
    mode = "board" if args.board else "desktop" if args.desktop else "demo"
    return mode, args.port or {"demo":8765, "desktop":8766, "board":8767}[mode]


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
    serve(port, device(args), mode)
