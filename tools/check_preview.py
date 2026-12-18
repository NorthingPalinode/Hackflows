"""Use only synthetic knocks and a public three-person fixture in the USB worker."""
import sys
from pathlib import Path
import threading
import time
from types import SimpleNamespace

sys.path.insert(0,str(Path(__file__).resolve().parents[1]))
from knock.preview import SOURCE, Preview
from knock.board import CameraBoard
from knock.__main__ import Signal
from tools.check_stream import SYNTHETIC, USBFixture, Check, parties

STUB=SYNTHETIC.split("class TestMic:")[0].replace("sys.stdin.buffer.read(640*480*3)", "readraw(640*480*3)")+r'''
def readraw(length):
    data=bytearray()
    while len(data)<length:
        buf=os.read(0,length-len(data))
        if not buf:raise EOFError
        data.extend(buf)
    return bytes(data)
class TestMic:
    def __init__(self,**kw):
        self.tick=0
    def record(self):
        self.tick+=1
        value=3900 if self.tick in (10,16) else 110
        return array.array('h',[value,-value]*480).tobytes()
'''
def check(board):
    fixture=next(im for n,m,im in parties() if n==3 and not m)
    shim=SimpleNamespace(ssh=USBFixture(board.ssh,fixture.tobytes()))
    source=STUB+SOURCE.replace('from maix import camera, nn, audio','from maix import nn')
    source=source.replace('camera.Camera(','TestCamera(').replace('audio.Recorder(','TestMic(')
    assert 'camera.Camera(' not in source and 'audio.Recorder(' not in source
    preview=Preview(None,"test")
    def stream():
        try:preview._usb(shim,source)
        finally:preview.close()
    reader=threading.Thread(target=stream,daemon=True)
    reader.start()
    def touch():
        serial=0
        while not preview.closed:
            serial=preview.view(str(serial)).get("serial",serial)
    heartbeat=threading.Thread(target=touch,daemon=True)
    heartbeat.start()
    try:
        start=time.monotonic()
        while not preview.serial and not preview.closed and time.monotonic()-start<10:
            time.sleep(.03)
        assert preview.serial and preview.frame.startswith("/9j/")
        print("door preview in",round(time.monotonic()-start,2))
        for op in ("listen","party","talk","booth","listen"):
            turn=Check(op)
            turn.count=24576 if op=="talk" else 0
            t=time.monotonic()
            before=preview.serial
            result=preview.sense(op,turn)
            print(op, result.get("event"),preview.serial-before,"frames",round(time.monotonic()-t,2),"seconds")
            assert preview.serial>before
            if op=="listen":assert result.get("event")=="double_knock"
            if op=="party":assert result.get("count")==3
            if op=="talk":assert len(turn.recorded)>=turn.count
            if op=="booth":
                assert turn.frames>=12 and turn.count==3
                assert turn.live-turn.since>=2.98
                print("3 confirmations in",round(turn.live-turn.since,2))
            turn.set()
    finally:
        preview.close()
        reader.join(4)
        assert not reader.is_alive() and preview.frame is None

if __name__=="__main__":
    board=CameraBoard("10.6.178.1")
    try:check(board)
    finally:board.close()
