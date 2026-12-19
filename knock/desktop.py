"""Optional, explicitly launched Windows sensors. One foreground preview. Scene-specific microphones."""
import base64
import math
import threading
import time

from .board import Busy, ROOT
from .sensors import DoubleKnock, Gesture, PhotoBooth, marks_for_photo, principal_hand
from .sensors import accent_colour, arrival_summary
from .party import ACTION, HOLD, Booth

MODELS = ROOT / ".local/models"
HANDS = MODELS / "hand_landmarker.task"


class DesktopSensors:
    ready = True

    def __init__(self, camera=0):
        self.camera = camera
        self.lock = threading.Lock()
        self.detector = None

    def prepare(self):
        # Called by the explicit live launcher only. Model loading opens no hardware.
        import mediapipe as mp
        vision = mp.tasks.vision
        self.detector = vision.HandLandmarker.create_from_options(vision.HandLandmarkerOptions(
            base_options=mp.tasks.BaseOptions(model_asset_path=str(HANDS)),
            running_mode=vision.RunningMode.VIDEO, num_hands=6, min_hand_detection_confidence=.58,
            min_tracking_confidence=.55))

    def close(self):
        self.ready = False
        with self.lock:
            if self.detector:
                self.detector.close()
                self.detector = None

    def sense(self, action, stop):
        if not self.lock.acquire(blocking=False):
            raise Busy
        try:
            if not self.ready or stop.is_set():
                return {"event": "cancelled"}
            if action == "listen":
                return self._audio(stop)
            if action=="talk":
                if not stop.turn:
                    return {"event":"unavailable"}
                import sounddevice as sd
                with sd.RawInputStream(samplerate=16000,channels=1,dtype="int16",blocksize=1024) as stream:
                    deadline = time.monotonic()+38
                    while self.ready and not stop.is_set() and not stop.done and time.monotonic()<deadline:
                        pcm,overflow = stream.read(1024)
                        if not overflow:
                            stop.audio(bytes(pcm))
                return {"event":"ended"}
            if action in {"palm","fist","ok","push","wave","party","booth"}:
                return self._vision(action, stop)
            raise ValueError("Unsupported sensor action")
        finally:
            self.lock.release()

    def _audio(self, stop):
        import numpy as np
        import sounddevice as sd
        gate = DoubleKnock()
        count = 160
        with sd.RawInputStream(samplerate=16000, channels=1, dtype="int16", blocksize=count) as stream:
            end = time.monotonic() + 18
            while self.ready and not stop.is_set() and time.monotonic() < end:
                raw, overflow = stream.read(count)
                if overflow:
                    gate = DoubleKnock()
                    continue
                data = np.frombuffer(raw, dtype="<i2").astype(np.float32)
                if gate.feed(math.floor(float(data.std()))):
                    return {"event": "double_knock"}
                stop.report("first" if gate.first else "ready" if gate.floor else "")
        return {"event": "timeout"}

    def stream(self, session):
        """Keep a single camera handle across the foreground visit."""
        import cv2
        import mediapipe as mp
        from .live_worker import VisualTurn
        cam=cv2.VideoCapture(self.camera,cv2.CAP_DSHOW)
        cancel=threading.Event()
        thread=None
        def capture(op,seq,halt):
            class Proxy:
                turn=True
                done=False
                def is_set(self):
                    return halt.is_set() or not session.alive() or session.seq!=seq
                def audio(self,raw):
                    session.accept({"seq":seq,"pcm":base64.b64encode(raw).decode("ascii")})
                def report(self,marker):
                    session.accept({"seq":seq,"marker":marker})
            try:
                result=self.sense(op,Proxy())
            except Exception:
                result={"event":"unavailable"}
            session.accept({"seq":seq,"result":result})
        try:
            if not cam.isOpened():
                cam.open(self.camera,cv2.CAP_ANY)
            if not cam.isOpened():
                raise OSError("No desktop camera")
            cam.set(cv2.CAP_PROP_FRAME_WIDTH,640)
            cam.set(cv2.CAP_PROP_FRAME_HEIGHT,480)
            face=cv2.FaceDetectorYN.create(str(MODELS/"yunet.onnx"),"",(640,480),.66,.35,60)
            current=-1
            while self.ready and session.alive():
                seq,op=session.command()
                if seq!=current:
                    cancel.set()
                    if thread:thread.join(.5)
                    cancel=threading.Event()
                    current=seq
                    turn=VisualTurn(op)
                    if op in ("talk","listen"):
                        thread=threading.Thread(target=capture,args=(op,seq,cancel),daemon=True)
                        thread.start()
                ok,frame=cam.read()
                if not ok:raise OSError("Missing frame")
                now=time.monotonic()
                h,w=frame.shape[:2]
                face.setInputSize((w,h))
                _,found=face.detect(frame)
                boxes=[((x+bw/2)/w,(y+bh/2)/h,bw/w,bh/h) for x,y,bw,bh,*_ in found] if found is not None else []
                marks=[]
                if op in ("party","palm","fist","wave","ok","push","booth","idle"):
                    rgb=mp.Image(image_format=mp.ImageFormat.SRGB,data=cv2.cvtColor(frame,cv2.COLOR_BGR2RGB))
                    result=self.detector.detect_for_video(rgb,int(now*1000))
                    marks=[[(p.x*w,p.y*h) for p in points] for points in result.hand_landmarks]
                colour=accent_colour(boxes,lambda x,y:frame[int(y*h),int(x*w),::-1]) if op=="party" else ""
                packet=turn.update(boxes,marks,marks_for_photo(marks,w,h),colour,w,h,now)
                for x,y,mw,mh in packet.pop("masks"):
                    cv2.rectangle(frame,(int(x*w),int(y*h)),(int((x+mw)*w),int((y+mh)*h)),(0,0,0),-1)
                ok,encoded=cv2.imencode(".jpg",frame,[cv2.IMWRITE_JPEG_QUALITY,85])
                if ok:
                    packet.update(seq=seq,jpeg=base64.b64encode(encoded).decode("ascii"))
                    session.accept(packet)
                time.sleep(max(0,.053-(time.monotonic()-now)))
        finally:
            cancel.set()
            if thread:thread.join(.5)
            cam.release()

    def _vision(self, action, stop):
        import cv2
        import mediapipe as mp
        camera = cv2.VideoCapture(self.camera, cv2.CAP_DSHOW)
        try:
            if not camera.isOpened():
                camera.open(self.camera, cv2.CAP_ANY)
            if not camera.isOpened():
                raise OSError("Camera unavailable")
            width,height = 640,480
            camera.set(cv2.CAP_PROP_FRAME_WIDTH,width)
            camera.set(cv2.CAP_PROP_FRAME_HEIGHT,height)
            tracker = Gesture(action)
            booth = PhotoBooth() if action=="booth" else None
            face = cv2.FaceDetectorYN.create(str(MODELS/"yunet.onnx"),"",(width,height),.66,.35,60) \
                if action in ("party","booth") else None
            previous,start,end = None,None,None
            seen,samples,palette = False,[],[]
            while self.ready and not stop.is_set():
                ok, frame = camera.read()
                if not ok:
                    raise OSError("Missing frame")
                now = time.monotonic()
                if start is None:
                    start,end=now,now+ACTION
                h,w=frame.shape[:2]
                if face is not None:
                    face.setInputSize((w,h))
                    _,found=face.detect(frame)
                    boxes = [((x+bw/2)/w,(y+bh/2)/h,bw/w,bh/h) for x,y,bw,bh,*_ in found] if found is not None else []
                    if action=="party":
                        samples.append(boxes)
                        palette.append(accent_colour(boxes,lambda x,y:frame[int(y*h),int(x*w),::-1]))
                        if len(samples)>=12 or now-start>=1.5:
                            return arrival_summary(samples,palette)
                        continue
                marks = []
                if not booth or booth.approved is None or action == "booth":
                    rgb = mp.Image(image_format=mp.ImageFormat.SRGB, data=cv2.cvtColor(frame, cv2.COLOR_BGR2RGB))
                    found = self.detector.detect_for_video(rgb,int(time.monotonic()*1000))
                    marks = [[(p.x*w,p.y*h) for p in points] for points in found.hand_landmarks]
                if booth:
                    signs = marks_for_photo(marks, w, h) if booth.approved is None else []
                    packet = booth.observe(boxes, marks, signs, w, h, now)
                    if "result" in packet:
                        break
                    state=packet["marker"]
                    data={"marker":state,"checks":packet["checks"],"ar":packet["ar"]}
                    if state=="live":
                        for x,y,bw,bh in booth.background:
                            cv2.rectangle(frame,(int(x*w),int(y*h)),(int((x+bw)*w),int((y+bh)*h)),(0,0,0),-1)
                        ok,encoded = cv2.imencode(".jpg",frame,[cv2.IMWRITE_JPEG_QUALITY,88])
                        if not ok:
                            raise OSError("JPEG unavailable")
                        data["jpeg"]=base64.b64encode(encoded).decode("ascii")
                    stop.pose(data)
                    continue
                points=principal_hand(marks,w,h,previous)
                previous=points or None
                seen |= bool(points)
                event=tracker.feed(points,now)
                stop.pose({"marker":tracker.marker,"checks":[tracker.percent]})
                if event:
                    return {"event":event}
                if tracker.since is not None:
                    end=min(start+ACTION+HOLD,max(end,tracker.since+HOLD+.3))
                if now>=end:
                    break
            return {"event":"timeout","seen":seen}
        finally:
            camera.release()
