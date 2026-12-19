"""Shared live-frame analysis. The board receives this module after sensors.py."""
if __name__ != "__main__":
    import time
    import array
    import math
    import base64
    import json
    import os
    import select
    from .sensors import (DoubleKnock, Gesture, principal_hand, hand_shape, arrival_summary,
                          board_colour, photo_signs, hands_in, faces_in, safe_image)
    from .party import ACTION, HOLD, Booth, same_group, split_party, privacy_masks


class VisualTurn:
    def __init__(self, op):
        self.op = op
        self.started = None
        self.tracker = Gesture(op)
        self.booth = Booth() if op == "booth" else None
        self.frames = []
        self.colours = []
        self.poses = []
        self.last_hand = None
        self.seen = False
        self.captured = False
        self.scout = []
        self.scout_since = None

    def update(self, boxes, hands, signs, colour, w, h, now):
        if self.started is None:
            self.started = now
            self.deadline = now+ACTION
        group, extras = split_party(boxes)
        masks = privacy_masks(extras if len(group)<=3 else boxes)
        packet = {"masks":masks}
        if self.op=="party":
            self.frames.append(boxes)
            self.colours.append(colour)
            hand = principal_hand(hands,w,h,self.last_hand)
            self.last_hand = hand or None
            if hand and 1<=len(group)<=3 and not extras:
                x,y=hand[9][0]/w,hand[9][1]/h
                if any(abs(x-cx)<min(.25,fw*2.0) and cy-fh*1.15<y<cy+fh*1.25 for cx,cy,fw,fh in group):
                    self.poses.append((hand_shape(hand)[0],x))
            if len(self.frames)>=12 or now-self.started>1.45:
                result = arrival_summary(self.frames,self.colours)
                for name in ("peace","palm","fist"):
                    xs=[x for tag,x in self.poses if tag==name]
                    if len(xs)>=max(4,len(self.frames)*.5):
                        result["pose"]="wave" if name=="palm" and max(xs)-min(xs)>.125 else name
                        break
                packet["result"]=result
        elif self.op == "idle":
            group, extras = split_party(boxes)
            if 1 <= len(group) <= 3 and not extras:
                if not self.scout or not same_group(self.scout, group):
                    self.scout = group
                    self.scout_since = now
                packet["marker"] = "ready"
                if (self.scout_since is not None and now-self.scout_since >= 1.2
                        and not self.captured):
                    self.captured = True
                    packet["candidate"] = True
                    packet["count"] = len(group)
            else:
                self.scout = []
                self.scout_since = None
                packet["marker"] = "center" if boxes else "ready"
        elif self.booth:
            state=self.booth.feed(boxes,signs,now)
            if state=="timeout":
                if self.op == "idle":
                    self.booth = Booth()
                    packet["marker"] = "ready"
                else:
                    packet["result"]={"event":"timeout"}
            else:
                packet.update(marker=state,checks=list(reversed(self.booth.progress)))
                if self.op == "idle" and state == "live" and not self.captured:
                    self.captured = True
                    packet["candidate"] = True
        elif self.op in ("fist","palm","wave","push","ok"):
            xy=principal_hand(hands,w,h,self.last_hand)
            self.last_hand=xy or None
            self.seen |= bool(xy)
            result=self.tracker.feed(xy,now)
            if self.tracker.since is not None:
                self.deadline=min(self.started+ACTION+HOLD,max(self.deadline,self.tracker.since+HOLD+.3))
            packet.update(marker=self.tracker.marker,checks=[self.tracker.percent])
            if result:
                packet["result"]={"event":result}
            elif now>=self.deadline:
                packet["result"]={"event":"timeout","seen":self.seen}
        return packet


def read_mic(op, mic, buf, gate, seq):
    buf.extend(bytes(mic.record()))
    if op=="talk":
        while len(buf)>=2048:
            print("STAGE "+json.dumps({"seq":seq,"pcm":base64.b64encode(buf[:2048]).decode("ascii")}),flush=True)
            del buf[:2048]
        return {}
    while len(buf)>=320:
        frame=array.array("h",buf[:320])
        del buf[:320]
        mean=sum(frame)//len(frame)
        rms=math.isqrt(sum((x-mean)**2 for x in frame)//len(frame))
        if gate.feed(rms):
            return {"result":{"event":"double_knock"}}
    return {"marker":"first" if gate.first else "ready" if gate.floor else ""}


def run_stage():
    """Single device owner, sequence-numbered mode changes, stdin EOF closes both devices."""
    from maix import camera, nn, audio
    face=nn.YOLOv8(model="/root/models/yolov8n_face.mud",dual_buff=False)
    model=nn.HandLandmarks(model="/root/models/hand_landmarks.mud")
    cam=camera.Camera(640,480,face.input_format())
    seq=-1
    op="idle"
    turn=VisualTurn(op)
    mic=None
    buf=bytearray()
    command=b""
    try:
        while True:
            if select.select([0],[],[],0)[0]:
                chunk=os.read(0,4096)
                if not chunk:
                    return
                command+=chunk
                while b"\n" in command:
                    line,command=command.split(b"\n",1)
                    seq,op=json.loads(line)
                    turn=VisualTurn(op)
                    mic=None
                    gate=DoubleKnock()
                    buf.clear()
                    if op in ("listen","talk"):
                        mic=audio.Recorder(sample_rate=16000,channel=1,block=False)
            start=time.monotonic()
            frame=cam.read(block_ms=900)
            if frame is None:
                raise RuntimeError("No camera frame")
            boxes=faces_in(face,frame)
            signs=photo_signs(model,frame,boxes) if turn.booth and turn.booth.approved is None else []
            hands=hands_in(model,frame) if op in ("party","fist","palm","ok","push","wave","idle") else []
            colour=board_colour(frame,boxes) if op=="party" else ""
            data=turn.update(boxes,hands,signs,colour,640,480,time.monotonic())
            if mic is not None:
                data.update(read_mic(op,mic,buf,gate,seq))
            masks=data.pop("masks")
            data["seq"]=seq
            data["jpeg"]=base64.b64encode(safe_image(frame,masks)).decode("ascii")
            print("STAGE "+json.dumps(data,separators=(",",":")),flush=True)
            if "result" in data:
                op="idle"
                mic=None
                turn=VisualTurn(op)
            period=.051 if op in ("booth","snapshot") else .072
            time.sleep(max(.001,period-(time.monotonic()-start)))
    finally:
        mic=None
        cam.close()


if __name__=="__main__":
    signal.signal(signal.SIGTERM,stop_worker)
    signal.signal(signal.SIGHUP,stop_worker)
    with board_busy():
        run_stage()
