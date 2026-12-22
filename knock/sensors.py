"""Ephemeral PineaCAM worker. The foreground preview uses live_worker.py."""
import array
import base64
import json
import math
import os
import select
import signal
import statistics
import sys
import time
from contextlib import contextmanager


class DoubleKnock:
    """A 10 ms envelope, two isolated attacks, then a quiet tail."""

    def __init__(self):
        self.samples = []
        self.floor = None
        self.first = None
        self.peak = 0
        self.previous = 0
        self.start = None
        self.last_loud = -100
        self.tick = 0

    def feed(self, rms):
        self.tick += 1
        if self.first and self.tick-self.first[0] > 80 and self.start is None:
            self.first = None
        if self.floor is None:
            self.samples.append(rms)
            if len(self.samples) == 45:
                self.floor = max(35, statistics.median(self.samples))
            return False
        high = max(1000, self.floor * 6.5)
        low = max(300, self.floor * 2.4)
        if rms >= high and self.start is None and rms > self.previous * 2.4:
            self.start = self.tick
            self.peak = rms
        self.previous = rms
        if self.start is None:
            self.floor = max(35, self.floor * 0.96 + 0.04 * min(rms, high))
        elif rms > low:
            self.last_loud = self.tick
            self.peak = max(self.peak, rms)
        elif self.tick - self.last_loud >= 4:
            start, self.start = self.start, None
            if self.last_loud - start > 12:
                self.first = None
            elif (self.first is None or start - self.first[0] > 80 or
                  min(self.peak, self.first[1]) < 0.48 * max(self.peak, self.first[1])):
                self.first = (start, self.peak)
            elif start - self.first[0] >= 19:
                self.first = None
                return True
        return False


def cancelled():
    # The PC closes the SSH channel's input side to request cancellation.
    return bool(select.select([sys.stdin], [], [], 0)[0])


class BoardFeedback:
    def __init__(self):
        self.last = ""

    def report(self, marker):
        if marker != self.last:
            print("KNOCK_HINT " + marker, flush=True)
            self.last = marker


def listen(seconds=90):
    from maix import audio
    mic = audio.Recorder(sample_rate=16000, channel=1, block=False)
    start = time.monotonic()
    gate = DoubleKnock()
    hint = BoardFeedback()
    event, maximum = "timeout", 0
    buf = bytearray()
    while time.monotonic() - start < seconds:
        if cancelled():
            event = "cancelled"
            break
        buf.extend(bytes(mic.record()))
        while len(buf) >= 320:
            frame = array.array("h", buf[:320])
            del buf[:320]
            avg = sum(frame) // len(frame)
            rms = math.isqrt(sum((x - avg)**2 for x in frame) // len(frame))
            maximum = max(maximum, rms)
            if gate.feed(rms):
                event = "double_knock"
                break
            hint.report("first" if gate.first else "ready" if gate.floor else "")
        if event == "double_knock":
            break
        time.sleep(0.005)
    if not gate.tick and event != "cancelled":
        raise RuntimeError("No microphone input")
    return dict(event=event, peak_rms=maximum, floor=round(gate.floor or 0),
                elapsed_ms=round((time.monotonic() - start) * 1000))


def unpack_hand(points):
    """MaixPy returns 8 box coordinates, then 21 triples of x, y, depth."""
    if len(points) < 71:
        return []
    return [(points[i], points[i + 1]) for i in range(8, 71, 3)]


def hand_shape(xy):
    """Classify a hand in image pixels without using left/right handedness."""
    if len(xy) != 21:
        return "", 0
    def dist(a, b):
        return math.dist(xy[a], xy[b])

    palm = dist(0, 9)
    if palm < 18:
        return "", 0
    reach = [(dist(0, tip)-dist(0, tip-2))/palm for tip in (8,12,16,20)]
    extended = [r > .24 for r in reach]
    # OK: thumb and bent index meet away from the palm, other fingers open.
    if (extended == [False, True, True, True] and dist(4,8) <= .23*palm
            and dist(8,9) > .32*palm and dist(6,8) > .18*palm):
        return "ok", palm
    if sum(extended) >= 3:
        return "palm", palm
    thumb_up = dist(0,4) > 1.28*palm and dist(4,9) > .75*palm
    if not any(extended) and not thumb_up and sum(r < .03 for r in reach) >= 3:
        return "fist", palm
    # A small, angled V can span only .46 palm lengths on the Maix NPU.
    # Both shorter fingers must actually curl back, not just be foreshortened.
    if (extended == [True, True, False, False] and dist(8,12) > .40*palm
            and max(reach[2:]) < -.06 and not thumb_up):
        return "peace", palm
    return "", palm


def is_palm(points):
    return hand_shape(unpack_hand(points))[0] == "palm"


from .party import ACTION, HOLD, Booth, attendance, hands_to_faces, split_party


class Gesture:
    """Motion first, then a full three seconds of the target hand shape."""
    def __init__(self, action):
        self.action = action
        self.track = []
        self.shape = self.marker = ""
        self.percent = 0
        self.since = None
        self.motion = False
        self.missed = False

    def feed(self, xy, now):
        shape, size = hand_shape(xy)
        track = self.track
        step = max(80,size*1.68) if self.action=="wave" else max(38,size*1.6)
        if (self.action in ("wave","push") and not self.motion and track and
                now-track[-1][0]<=.19 and (not xy or abs(track[-1][1]-xy[9][0])>step)):
            # A momentary switch to a bystander's hand cannot supply a reversal.
            return
        if not xy and self.since is not None and track and now-track[-1][0] <= .18:
            # Keep the gauge still during a brief detector miss, never advance it.
            self.missed = True
            return
        if (not shape or self.shape != shape or (track and
            (now-track[-1][0] > (.29 if self.missed else .4)
             or abs(track[-1][1]-xy[9][0]) > step
             or abs(track[-1][3]-xy[9][1]) > max(50,size*1.55)))):
            track.clear()
            self.since = None
            self.motion = False
        elif self.missed and self.since is not None:
            self.since += now-track[-1][0]
        self.missed = False
        self.shape = shape
        self.percent = 0
        self.marker = "present" if xy else "ready"
        if not shape:
            return
        track.append((now, xy[9][0], size, xy[9][1]))
        while now - track[0][0] > 2.2:
            track.pop(0)
        if self.action=="choice":
            if shape not in ("palm","fist"):
                return
        elif self.action in ("wave","push"):
            if shape!="palm":
                return
            if not self.motion:
                self.marker = "closer" if self.action=="push" else "reverse"
                if len(track)<4 or now-track[0][0]<.24:
                    return
                if self.action=="push":
                    self.motion = min(p[2] for p in track[:-2])*1.14 < min(track[-1][2],track[-2][2])
                else:
                    xs = [p[1] for p in track]
                    reach = max(28, size*.66)
                    self.motion = (max(xs)-max(xs[0],xs[-1])>reach or min(xs[0],xs[-1])-min(xs)>reach)
                if not self.motion:
                    return
        elif self.action!=shape:
            return
        if self.since is None:
            self.since = now
        self.marker = "consenting" if self.action=="peace" else "hold"
        self.percent = min(100,int((now-self.since)/HOLD*100))
        if now-self.since < HOLD or len(track)<4:
            return
        if self.action=="choice":
            return "first" if shape=="fist" else "second"
        return "consent" if self.action=="peace" else "hand"


def principal_hand(marks, width, height, previous=None):
    # Stay with one foreground hand instead of switching to a passing spectator.
    options = [(xy,hand_shape(xy)[1]) for xy in marks if len(xy)==21 and
        .1*width <= xy[9][0] <= .9*width and .02*height <= xy[9][1] <= .96*height]
    options = [(xy,size) for xy,size in options if size>=max(18,.045*height)]
    if previous and options:
        xy,size = min(options,key=lambda e:math.dist(e[0][9],previous[9]))
        if math.dist(xy[9],previous[9]) < size*1.25:
            return xy
    return max(options,key=lambda e:e[1]*(1-.62*abs(e[0][9][0]/width-.5)),default=([],0))[0]


def call_for_voice(seconds=38):
    """Only speech-stage audio crosses the direct USB connection, in 64 ms packets."""
    from maix import audio
    mic = audio.Recorder(sample_rate=16000,channel=1,block=False)
    start = time.monotonic()
    buf = bytearray()
    while time.monotonic()-start < seconds:
        if cancelled():
            return {"event":"ended"}
        buf.extend(bytes(mic.record()))
        while len(buf)>=2048:
            print("KNOCK_PCM "+base64.b64encode(buf[:2048]).decode("ascii"),flush=True)
            del buf[:2048]
        time.sleep(.008)
    return {"event":"ended"}


def faces_in(model, image):
    w,h=image.width(),image.height()
    data = image if image.format()==model.input_format() else image.to_format(model.input_format())
    boxes = model.detect(data, conf_th=.51, iou_th=.42)
    return [((b.x+b.w/2)/w,(b.y+b.h/2)/h,b.w/w,b.h/h) for b in boxes]


def accent_colour(boxes, pixel):
    """Read a small colour grid below a single centred face, return only a palette word.

    The caller provides a normalized-coordinate RGB reader. Ignore mixed colours,
    weakly lit areas, occlusion, bystanders and samples near the edge of the frame.
    """
    group, others = split_party(boxes)
    if len(group)!=1 or others:
        return ""
    x,y,w,h = group[0]
    if y+h*1.67 > .965 or not .30<x<.70 or x-w*.42<.03 or x+w*.42>.97:
        return ""
    def classify(px,py):
        r,g,b = (int(t) for t in pixel(px,py))
        if max(r,g,b)<78 or max(r,g,b)-min(r,g,b)<55:
            return ""
        if r > g*1.86 and r > b*1.62:
            return "red"
        if b > r*1.43 and b > g*1.18:
            return "blue"
        if g > r*1.30 and g > b*1.25:
            return "green"
        if r >= g*.99 and g >= r*.69 and b < r*.38 and r>110:
            return "gold"
        return ""

    swatches = [classify(x+i*w,y+j*h) for i in (-.42,-.21,0,.21,.42)
                for j in (1.07,1.27,1.47,1.67)]
    colour = max(set(swatches), key=swatches.count)
    if not colour or swatches.count(colour)<15:
        return ""
    # A solid backdrop can dominate a small torso sample. Check both sides.
    background = [classify(px,y+j*h) for px in (x-w*1.9,x+w*1.9) if .01<px<.99
                  for j in (1.07,1.37,1.67)]
    return colour if len(background)>=3 and background.count(colour)<len(background)*.5 else ""


def arrival_summary(frames, palette):
    """A small, transient greeting cue. No pictures or coordinates leave this step."""
    count = attendance(frames)
    cue = ""
    if count==1 and len(palette)>=5:
        cue = next((key for key in ("blue","red","green","gold")
                    if palette.count(key)>=max(5,len(frames)*.75)), "")
    return {"event":"group","count":count,"cue":cue}


def board_colour(frame, boxes):
    # The colour cue is optional, so an unsupported pixel format never blocks entry.
    if len(boxes)!=1:
        return ""
    try:
        from maix import image as pixels
        rgb = frame if frame.format()==pixels.Format.FMT_RGB888 else frame.to_format(pixels.Format.FMT_RGB888)
        w,h = rgb.width(),rgb.height()
        return accent_colour(boxes, lambda x,y:rgb.get_pixel(int(x*w),int(y*h),True))
    except (ValueError, TypeError, AttributeError, RuntimeError):
        return ""


def hands_in(model, image):
    data = image if image.format()==model.input_format() else image.to_format(model.input_format())
    return [unpack_hand(h.points) for h in model.detect(data)]


def marks_for_photo(marks, w, h):
    return [(xy[9][0]/w,xy[9][1]/h) for xy in marks if hand_shape(xy)[0]=="peace"]


def photo_signs(model, frame, boxes, marks=None):
    """Recover small hands near each face in a group using a second, closer crop."""
    group,_=split_party(boxes)
    w,h = frame.width(),frame.height()
    if not 1<=len(group)<=3:
        return []
    signs = marks_for_photo(hands_in(model,frame) if marks is None else marks,w,h)
    for i,(cx,cy,fw,fh) in enumerate(group):
        if i in hands_to_faces(group,signs):
            continue
        side=min(w,h,max(228,int(fw*w*5.2)))
        left=max(0,min(w-side,int(cx*w)-side//2))
        top=max(0,min(h-side,int((cy+.42*fh)*h)-side//2))
        patch=frame.crop(left,top,side,side).resize(416,416)
        for px,py in marks_for_photo(hands_in(model,patch),416,416):
            point=((left+px*side)/w,(top+py*side)/h)
            if i in hands_to_faces(group,[point]) and all(math.dist(point,p)>.065 for p in signs):
                signs.append(point)
    return signs


class PhotoBooth(Booth):
    """Sandwich AR gestures share the existing detector and V-sign consent gate.

    Work in raw camera coordinates (y down). Send the current selection, not
    one-shot events, so a missed feedback poll cannot lose a wave or a like.
    """
    def __init__(self):
        super().__init__()
        self.waves = self.likes = 0
        self.wave_path = []
        self.wave_after = self.like_after = 0.
        self.like_start = self.palm = None
        self.palm_seen = 0.

    def _gestures(self, marks, w, h, now):
        palms, upright, thumb = [], [], False
        for p in marks:
            shape, size = hand_shape(p)
            if not size or shape == "peace" or not (0 < p[9][0] < w and 0 < p[9][1] < h):
                continue
            def extended(i):
                return math.dist(p[i], p[0]) > math.dist(p[i-3], p[0]) * 1.32
            dx, dy = p[12][0]-p[0][0], p[12][1]-p[0][1]
            if all(extended(i) for i in (8,12,16)):
                if abs(dx) >= abs(dy)*.75 and dy <= abs(dx)*.35:
                    palms.append((size, p))
                elif -dy > abs(dx)*.9 and extended(20):
                    upright.append((size, p[9][0]/w))
            elif (p[4][1] < min(p[3][1], p[5][1], p[9][1]) - .18*size
                  and math.dist(p[4],p[9]) > .75*size
                  and all(math.dist(p[i],p[0]) < 1.14*math.dist(p[i-2],p[0]) for i in (8,12,16,20))):
                thumb = True

        if palms:
            _, p = max(palms, key=lambda item:item[0])
            anchor = [(.45*p[9][i]+.30*p[5][i]+.25*p[0][i])/dim for i,dim in enumerate((w,h))]
            anchor[1] -= .035
            span = math.hypot((p[12][0]-p[0][0])/w, (p[12][1]-p[0][1])/h)
            anchor.append(max(.85, min(1.25, span/.28)))
            if self.palm and now-self.palm_seen < .35:
                k = 1-math.exp(-14*(now-self.palm_seen))
                anchor = [old+k*(new-old) for old,new in zip(self.palm,anchor)]
            self.palm = [round(v,4) for v in anchor]
            self.palm_seen = now
        elif now-self.palm_seen > .8:
            self.palm = None

        if upright and now >= self.wave_after:
            x = max(upright)[1]
            if self.wave_path and abs(x-self.wave_path[-1][1]) > .25:
                self.wave_path.clear()
            self.wave_path = [(t,u) for t,u in self.wave_path if now-t <= .65]
            self.wave_path.append((now,x))
            xs = [u for _,u in self.wave_path]
            if len(xs) >= 3 and max(xs)-min(xs) >= .16:
                self.waves += 1
                self.wave_after = now+1.8
                self.wave_path.clear()
        else:
            self.wave_path.clear()

        if not thumb:
            self.like_start = None
        elif self.like_start is None:
            self.like_start = now
        elif now >= self.like_after and now-self.like_start >= .55:
            self.likes += 1
            self.like_after = now+1.8
            self.like_start = float("inf")  # release before another selection

    def observe(self, boxes, marks, signs, w, h, now):
        was_live = self.approved is not None
        gap = self.last is not None and now-self.last > .45
        state = self.feed(boxes, signs, now)
        if state == "timeout":
            return {"result":{"event":"timeout"}}
        if state in ("center","crowd") or gap or (was_live and state != "live"):
            self.palm = self.like_start = None
            self.wave_path.clear()
        if state in ("ready", "consenting", "live"):
            self._gestures(marks,w,h,now)
        return {"marker":state, "checks":list(reversed(self.progress)),
                "ar":{"waves":self.waves,"likes":self.likes,"palm":self.palm}}


def send_state(marker, checks=(), jpeg=None, ar=None):
    # No image is ever sent during headcount or while asking for agreement.
    data = {"marker":marker, "checks":list(reversed(checks))}
    if ar is not None:
        data["ar"] = ar
    if marker=="live" and jpeg:
        data["jpeg"] = base64.b64encode(jpeg).decode("ascii")
    print("KNOCK_POSE "+json.dumps(data,separators=(",",":")),flush=True)


def safe_image(image, masks):
    from maix import image as pixels
    w,h=image.width(),image.height()
    for x,y,mw,mh in masks:
        image.draw_rect(int(x*w),int(y*h),max(1,int(mw*w)),max(1,int(mh*h)),pixels.COLOR_BLACK,-1)
    return bytes(image.to_jpeg(quality=87).to_bytes())


def see(action, seconds=ACTION):
    from maix import camera,nn
    headcount = action=="party"
    booth = PhotoBooth() if action=="booth" else None
    faces = nn.YOLOv8(model="/root/models/yolov8n_face.mud",dual_buff=False) if headcount or booth else None
    hands = None if headcount else nn.HandLandmarks(model="/root/models/hand_landmarks.mud")
    fmt = (faces or hands).input_format()
    cam = camera.Camera(640,480,fmt)
    start = None
    tracker = Gesture(action)
    previous = None
    frames, seen, samples, palette = 0, False, [], []
    deadline, last_update, last_state = None, -100, ""
    try:
        while True:
            if cancelled():
                return {"event":"cancelled"}
            frame = cam.read(block_ms=1000)
            if frame is None:
                raise RuntimeError("No camera frame")
            now = time.monotonic()
            if start is None:
                start,deadline = now,now+seconds
            frames += 1
            if headcount:
                if frames>=3:
                    samples.append(faces_in(faces,frame))
                    palette.append(board_colour(frame,samples[-1]))
                if len(samples)>=10 or now-start>1.6:
                    return arrival_summary(samples,palette)
                continue
            if booth:
                boxes = faces_in(faces,frame)
                marks = hands_in(hands,frame) if booth.approved is None else []
                signs = photo_signs(hands,frame,boxes,marks) if booth.approved is None else []
                packet = booth.observe(boxes,marks,signs,640,480,now)
                if "result" in packet:
                    break
                state = packet["marker"]
                if now-last_update>=(.052 if state=="live" else .085) or state!="live" and last_state=="live":
                    jpeg = safe_image(frame,booth.background) if state=="live" else None
                    send_state(state,booth.progress,jpeg,packet["ar"])
                    last_update = now
                    last_state = state
                continue
            xy = principal_hand(hands_in(hands,frame),640,480,previous)
            previous = xy or None
            seen |= bool(xy)
            event = tracker.feed(xy,now)
            if tracker.since is not None:
                deadline = min(start+seconds+HOLD, max(deadline, tracker.since+HOLD+.3))
            if now-last_update>=.08:
                send_state(tracker.marker,[tracker.percent])
                last_update = now
            if event:
                return {"event":event}
            if now>=deadline:
                break
    finally:
        cam.close()
    return {"event":"timeout","seen":seen,"frames":frames}


def _marker_owner_alive(pid):
    if not isinstance(pid, int) or pid <= 0:
        return False
    try:
        os.kill(pid, 0)
        return True
    except ProcessLookupError:
        return False
    except PermissionError:
        return True


@contextmanager
def board_busy(path="/maixapp/modelbest/run/busy"):
    """Reserve the session marker; a marker left by a dead worker is stale."""
    marker = None
    for _ in range(8):
        try:
            marker = open(path, "x", encoding="ascii")
            break
        except FileExistsError:
            try:
                with open(path, "r", encoding="ascii", errors="ignore") as held:
                    pid = int(held.read().strip())
            except (OSError, ValueError):
                # A marker that is not a PID may belong to another runtime.
                # Leave it untouched instead of guessing that it is stale.
                raise FileExistsError(path)
            if _marker_owner_alive(pid):
                raise
            try:
                os.unlink(path)
            except FileNotFoundError:
                pass
    if marker is None:
        raise FileExistsError(path)
    try:
        marker.write(str(os.getpid()))
        marker.close()
        yield
    finally:
        try:
            with open(path, "r", encoding="ascii") as held:
                owned = held.read().strip() == str(os.getpid())
            if owned:
                os.unlink(path)
        except (FileNotFoundError, OSError):
            pass


def stop_worker(signum, frame):
    raise SystemExit(128+signum)


if __name__ == "__main__":
    signal.signal(signal.SIGTERM, stop_worker)
    signal.signal(signal.SIGHUP, stop_worker)
    op = sys.argv[1]
    with board_busy():
        if op == "test-mic":
            result = listen(1)
        elif op == "test-camera":
            result = see("palm", .5)
        elif op == "talk":
            result = call_for_voice()
        elif op == "listen":
            result = listen()
        else:
            result = see(op)
    print("KNOCK_EVENT " + json.dumps(result), flush=True)
