"""USB pipeline smoke test with a public composite and a pre-rendered studio line.
Injects the frames at the cameras' Python constructors. No real mic or camera capture.
"""
import argparse
import base64
import io
from pathlib import Path
import sys
import time
import wave
from PIL import Image

ROOT=Path(__file__).resolve().parents[1]
sys.path.insert(0,str(ROOT))
import knock.board as transport
from knock.__main__ import Signal
from tools.check_group import parties

SYNTHETIC=r'''
class TestCamera:
    def __init__(self,w,h,fmt):
        from maix import image
        self.raw = sys.stdin.buffer.read(640*480*3)
        self.frame=image.from_bytes(640,480,image.Format.FMT_RGB888,self.raw)
        if self.frame.format()!=fmt:
            self.frame=self.frame.to_format(fmt)

    def read(self,block_ms=0):
        time.sleep(.014)
        return self.frame

    def close(self):pass

class TestMic:
    def __init__(self,**kw):
        n=int.from_bytes(sys.stdin.buffer.read(4),"little")
        self.raw=sys.stdin.buffer.read(n)
        self.start=0
    def record(self):
        pos=self.start
        self.start+=2048
        return self.raw[pos:pos+2048] or bytes(2048)
'''


class USBFixture:
    def __init__(self, client, data):
        self.client=client
        self.data=data

    def get_transport(self):
        return self.client.get_transport()

    def exec_command(self, cmd, timeout):
        inp,out,err=self.client.exec_command(cmd,timeout=timeout)
        inp.write(self.data)
        inp.flush()
        return inp,out,err


class Check(Signal):
    def __init__(self,op):
        super().__init__(op)
        self.since=None
        self.live=None
        self.frames=0
        self.count=0
        self.recorded=bytearray()

    def pose(self,entry):
        self.refresh=time.monotonic()
        if self.since is None:self.since=self.refresh
        super().pose(entry)
        if self.latest:
            if self.live is None:self.live=self.refresh
            self.frames+=1
            self.count=len(self.checks)
            if self.frames>=12:self.done=True

    def audio(self,raw):
        self.refresh=time.monotonic()
        self.recorded.extend(raw)
        if len(self.recorded)>=self.count:self.done=True


def test_stream(board):
    original=transport.SENSORS
    modified=original.replace('from maix import camera,nn','from maix import nn')
    modified=modified.replace('camera.Camera(640,480,fmt)','TestCamera(640,480,fmt)')
    modified=modified.replace('mic = audio.Recorder(','mic = TestMic(')
    assert 'camera.Camera(' not in modified and 'audio.Recorder(' not in modified
    source=SYNTHETIC+modified
    transport.SENSORS=source
    client=board.ssh
    try:
        # These are hand/face test samples, never the live visitor camera.
        data=next(im.tobytes() for n,m,im in parties() if n==3 and not m)
        board.ssh=USBFixture(client,data)
        result=board.sense("party",Check("party"))
        print("group count over SSH:",result.get("count"),flush=True)
        assert result.get("count")==3
        for expected, colour in [("red","#D32B2D"),("blue","#1479D3"),("green","#249243"),("gold","#EBB92D"),("","#A29288")]:
            target=next(im for n,m,im in parties() if n==1 and not m)
            target.paste(colour,(275,211,362,308))
            board.ssh=USBFixture(client,target.tobytes())
            group=board.sense("party",Check("party"))
            assert group.get("count")==1 and group.get("cue")==expected, (expected,group)
        print("four local colour cues + neutral fallback OK",flush=True)
        board.ssh=USBFixture(client,data)
        test=Check("booth")
        reply=board.sense("booth",test)
        assert reply["event"]=="cancelled" and test.frames>=12,(reply,test.frames)
        assert test.live-test.since>=2.95 and test.count==3
        with Image.open(io.BytesIO(base64.b64decode(test.latest))) as decoded:
            decoded.load()
            print("preview",decoded.size,"check",test.count,"confirmed at",round(test.live-test.since,2),
                  "seconds,",test.frames,"frames,",round((test.frames-1)/(test.last_update-test.live),1),"fps")
        test.set()
        assert test.latest is None
        import numpy as np
        with wave.open(str(ROOT/'web/voices/wind-hello.wav')) as f:
            raw=np.frombuffer(f.readframes(f.getnframes()),'<i2')
            raw=np.interp(np.arange(0,len(raw),f.getframerate()/16000),np.arange(len(raw)),raw).astype("<i2").tobytes()
        board.ssh=USBFixture(client,len(raw).to_bytes(4,"little")+raw)
        speech=Check("talk")
        speech.count=len(raw)
        result=board.sense("talk",speech)
        assert result["event"]=="ended" and bytes(speech.recorded[:len(raw)])==raw
        print("speech",len(raw),"PCM bytes matched, audio input simulated")
    finally:
        board.ssh=client
        transport.SENSORS=original


if __name__=="__main__":
    cli=argparse.ArgumentParser(description=__doc__)
    cli.add_argument("--host",default="10.6.178.1")
    board=transport.CameraBoard(cli.parse_args().host)
    try:
        test_stream(board)
    finally:
        board.close()
