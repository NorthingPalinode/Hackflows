"""Test NPU face counts and V detection with public static fixtures. Does not open camera."""
from pathlib import Path
import argparse
import hashlib
import json
import shlex
import sys
from urllib.request import urlopen

from PIL import Image, ImageOps

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0,str(ROOT))
from knock.board import CameraBoard, SENSORS
from tools.check_cam import examples

WORKER = SENSORS.split('if __name__ == "__main__":')[0] + """
def verify():
    from maix import nn, image
    fm = nn.YOLOv8(model='/root/models/yolov8n_face.mud',dual_buff=False)
    hm = nn.HandLandmarks(model='/root/models/hand_landmarks.mud')
    print('GROUP_READY',flush=True)
    while True:
        data=sys.stdin.buffer.read(640*480*3)
        if not data:break
        frame=image.from_bytes(640,480,image.Format.FMT_RGB888,data)
        t=time.monotonic()
        faces=faces_in(fm,frame)
        hands=hands_in(hm,frame)
        signs=photo_signs(hm,frame,faces)
        group, spectators=split_party(faces)
        consent=hands_to_faces(group,signs)
        encoded=safe_image(frame,privacy_masks(spectators))
        print('GROUP '+json.dumps([len(group),len(spectators),len(consent),len(encoded)>2000,round(1000*(time.monotonic()-t))]),flush=True)
signal.signal(signal.SIGTERM,stop_worker)
signal.signal(signal.SIGHUP,stop_worker)
with board_busy():verify()
"""


def fixture():
    p=ROOT/".local/fixtures/portrait_small.jpg"
    if not p.exists():
        p.parent.mkdir(parents=True,exist_ok=True)
        p.write_bytes(urlopen("https://storage.googleapis.com/mediapipe-assets/"+p.name,timeout=20).read())
    if hashlib.sha256(p.read_bytes()).hexdigest()!="873a1a5e4cc86c040101362c5dea6a71cf524563b0700640175e5c3763a4246a":
        raise ValueError("Unexpected public portrait")
    return Image.open(p).convert("RGB")


def parties():
    portrait=fixture()
    victory=examples()["victory"]
    for count,others in [(1,0),(2,0),(3,0),(1,1),(0,1),(4,0)]:
        im=Image.new("RGB",(640,480),"#999584")
        distance=206 if count<4 else 156
        for i in range(count):
            cx=320+int(distance*(i-(count-1)/2))
            head=ImageOps.contain(portrait,(distance,260))
            im.paste(head,(cx-head.width//2,110))
            if count<=3:
                sign=ImageOps.contain(victory,(112,151))
                im.paste(sign,(cx+22,167))
        if others:
            im.paste(ImageOps.contain(portrait,(90,130)),(0,30))
        yield count,others,im


def test_groups(board):
    cmd="timeout -k 2 45 python3 -Bu -c "+shlex.quote(WORKER)
    inp,out,err=board.ssh.exec_command(cmd,timeout=50)
    def get(prefix):
        while True:
            line=out.readline()
            if not line:
                info=err.read().decode(errors="replace")
                raise RuntimeError("Fixture failed. "+info[-350:])
            if line.startswith(prefix):
                return line[len(prefix):].strip()
    try:
        get("GROUP_READY")
        failures=[]
        for count,others,im in parties():
            inp.write(im.tobytes())
            inp.flush()
            actual,extras,signs,jpeg,ms=json.loads(get("GROUP "))
            print("Expected",count,others,"NPU",actual,extras,"V",signs,"JPEG",jpeg,"in",ms,"ms")
            if actual!=count or others!=extras or not jpeg or (count<=3 and signs!=count):
                failures.append((count,others,actual,extras,signs))
        inp.channel.shutdown_write()
        out.read()
        if failures: raise AssertionError(failures)
    finally:
        out.channel.close()


if __name__=="__main__":
    cli=argparse.ArgumentParser(description=__doc__)
    cli.add_argument("--host",default="10.6.178.1")
    device=CameraBoard(cli.parse_args().host)
    try:
        test_groups(device)
    finally:
        device.close()