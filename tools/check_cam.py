"""Optional PineaCam NPU check. No camera, mic, visitor data or cloud inference."""
import argparse
import hashlib
import json
import shlex
import sys
from pathlib import Path
from urllib.request import urlopen

from PIL import Image, ImageOps

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT))
from knock.board import CameraBoard, SENSORS

PUBLIC = {
    "cats_and_dogs":"a2eaa7ad3a1aae4e623dd362a5f737e8a88d122597ecd1a02b3e1444db56df9c",
    "fist":"43fa1cabf3f90d574accc9a56986e2ee48638ce59fc65af1846487f73bb2ef24",
    "pointing_up":"ecf8ca2611d08fa25948a4fc10710af9120e88243a54da6356bacea17ff3e36e",
    "right_hands":"4b5134daa4cb60465535239535f9f74c2842aba3aa5fd30bf04ef5678f93d87f",
    "thumb_up":"5d673c081ab13b8a1812269ff57047066f9c33c07db5f4178089e8cb3fdc0291",
    "victory":"84cb8853e3df614e0cb5c93a25e3e2f38ea5e4f92fd428ee7d867ed3479d5764",
}

def examples():
    folder = ROOT / ".local" / "fixtures"
    folder.mkdir(exist_ok=True, parents=True)
    images={}
    for name, expected in PUBLIC.items():
        path=folder/(name+".jpg")
        if not path.exists():
            with urlopen("https://storage.googleapis.com/mediapipe-assets/"+path.name,timeout=25) as response:
                data=response.read()
            if hashlib.sha256(data).hexdigest()!=expected:
                raise ValueError("Unexpected fixture for "+name)
            path.write_bytes(data)
        if hashlib.sha256(path.read_bytes()).hexdigest()!=expected:
            raise ValueError("Unverified fixture for "+name)
        images[name]=Image.open(path).convert("RGB")
    return images


def cases(photos):
    def frame(name,size,dx=0):
        im=ImageOps.contain(photos[name],(int(size*1.29),size))
        sheet=Image.new("RGB",(640,480),"#a09989")
        sheet.paste(im,((640-im.width)//2+dx,(480-im.height)//2))
        return sheet.tobytes()
    for name in photos:
        for size in (416,225):
            expected={"fist":"fist","victory":"peace","right_hands":"palm"}.get(name,"")
            yield f"{name}-{size}", "shape", expected, [frame(name,size)]
    for name,mode,expected in (("fist","choice","first"),("right_hands","choice","second"),
                               ("fist","fist","hand"),("right_hands","palm","hand"),
                               ("victory","peace","consent"),("thumb_up","fist",""),
                               ("pointing_up","peace","")):
        yield name+"-"+mode, mode, expected, [frame(name,360)]
    yield "scaled palm","push","hand",[frame("right_hands",n) for n in (240,250,270,300,320,340)]
    yield "moving palm","wave","hand",[frame("right_hands",330,x) for x in (-75,-40,10,70,30,-25,-75)]
    for name in ("wave","push","peace"):
        yield "stationary-"+name,name,"",[frame("right_hands",315)]


WORKER = SENSORS.split('if __name__ == "__main__":')[0] + """
def fixture_test():
    from maix import image,nn
    model=nn.HandLandmarks(model="/root/models/hand_landmarks.mud")
    print("SAMPLE_READY",flush=True)
    while True:
        line=sys.stdin.buffer.readline()
        if not line:break
        mode,count=json.loads(line)
        frames=[]
        for _ in range(count):
            data=sys.stdin.buffer.read(640*480*3)
            im=image.from_bytes(640,480,image.Format.FMT_RGB888,data)
            if im.format()!=model.input_format():
                im=im.to_format(model.input_format())
            hands=[unpack_hand(h.points) for h in model.detect(im)]
            # Follow the leftmost hand consistently in translated two-hand fixtures.
            xy=min(hands,key=lambda hand:hand[9][0],default=[])
            if mode=='peace' and len(hands)!=1:xy=[]
            frames.append(xy)
        if mode=="shape":
            found=hand_shape(frames[0])[0]
        else:
            tracker=Gesture(mode)
            found=""
            for i,frame in enumerate((frames+[frames[-1]]*35) if count>1 else frames*35):
                result=tracker.feed(frame,i*.1)
                if result:
                    found=result
                    break
        print("SAMPLE_RESULT "+json.dumps(found),flush=True)
signal.signal(signal.SIGTERM,stop_worker)
signal.signal(signal.SIGHUP,stop_worker)
try:
    with board_busy():fixture_test()
except FileExistsError:
    print("SAMPLE_BUSY",flush=True)
"""


def test_board(board, photos):
    command="timeout -k 2 45 python3 -Bu -c "+shlex.quote(WORKER)
    inp,out,err=board.ssh.exec_command(command,timeout=48)
    def response(prefix):
        while True:
            line=out.readline()
            if line.startswith("SAMPLE_BUSY"):
                raise RuntimeError("Pause the live display (F1) before checking the NPU.")
            if line.startswith(prefix):
                return line[len(prefix):].strip()
            if not line:
                raise RuntimeError("The sample worker did not finish.")
    bad=[]
    count=0
    try:
        response("SAMPLE_READY")
        for name, mode, expected, frames in cases(photos):
            inp.write((json.dumps([mode,len(frames)])+"\n").encode())
            for frame in frames:inp.write(frame)
            inp.flush()
            actual=json.loads(response("SAMPLE_RESULT "))
            count+=1
            if actual!=expected:
                bad.append((name,expected,actual))
            print(name,actual or "no trigger","OK" if expected==actual else "MISMATCH")
        inp.channel.shutdown_write()
        out.read()
        if out.channel.recv_exit_status()!=0:
            raise RuntimeError("The sample worker exited abnormally.")
    finally:
        out.channel.close()
    print(count,"checks,",len(bad),"mismatches")
    if bad:
        raise AssertionError(bad)


if __name__=="__main__":
    cli=argparse.ArgumentParser(description=__doc__)
    cli.add_argument("--host",default="10.6.178.1")
    photos=examples()
    device=CameraBoard(cli.parse_args().host)
    try:
        test_board(device,photos)
    finally:
        device.close()
