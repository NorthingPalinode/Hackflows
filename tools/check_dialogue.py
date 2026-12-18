"""End-to-end voice rehearsal with invented guest lines only.

The optional USB path substitutes a byte fixture for both device constructors.
No microphone, real camera, upload, interactive customer input or API key.
"""
import argparse
import base64
import io
import json
from pathlib import Path
import subprocess
import sys
import threading
import time
import wave

import numpy as np

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0,str(ROOT))
from knock.__main__ import Signal
from knock.dialogue import Conversation, RATE, in_context
from knock.story import BY_KEY

SCRIPTS = {
    "brewer": ("我想敬那位冒雨帮我修自行车的师傅。",),
    "gull": ("我想带一碗热气腾腾的馄饨。",),
    "taoist": ("我希望每一只流浪猫，都能有一个温暖的家。",),
    "wind": ("我想去栈桥。","我想去小鱼山。","我想去五四广场。"),
}
OUT = ROOT / ".local" / "dialogue-check"


def make_fixtures():
    OUT.mkdir(parents=True,exist_ok=True)
    # Build test audio into files, not the system speaker or a recording device.
    script = """
Add-Type -AssemblyName System.Speech
$voice = New-Object System.Speech.Synthesis.SpeechSynthesizer
try {
    $voice.SelectVoiceByHints([System.Speech.Synthesis.VoiceGender]::Female, [System.Speech.Synthesis.VoiceAge]::Adult, 0, [System.Globalization.CultureInfo]::GetCultureInfo('zh-CN'))
    $voice.Rate = 0
"""
    for key,answers in SCRIPTS.items():
        for n,phrase in enumerate(answers):
            name = str(OUT/f"{key}-{n}.wav").replace("'","''")
            script += f"    $voice.SetOutputToWaveFile('{name}')\n"
            script += f"    $voice.Speak('{phrase}')\n    $voice.SetOutputToNull()\n"
    script += "} finally { $voice.Dispose() }\n"
    command = base64.b64encode(script.encode("utf-16-le")).decode("ascii")
    subprocess.run(["powershell.exe","-NoProfile","-NonInteractive","-EncodedCommand",command],
                   check=True,creationflags=getattr(subprocess,"CREATE_NO_WINDOW",0),timeout=45)


def pcm(wav,rate):
    with wave.open(io.BytesIO(wav),"rb") as f:
        assert (f.getnchannels(),f.getsampwidth())==(1,2)
        x = np.frombuffer(f.readframes(f.getnframes()),"<i2")
        if f.getframerate()!=rate:
            x = np.interp(np.arange(0,len(x),f.getframerate()/rate),np.arange(len(x)),x)
        return np.asarray(x,dtype="<i2").tobytes()


def feed_synthetic(raw,signal,board):
    if board is None:
        for start in range(0,len(raw),2048):
            signal.audio(raw[start:start+2048])
            if signal.done:
                return
        return
    import knock.board as transport
    from tools.check_stream import USBFixture,SYNTHETIC
    original,client = transport.SENSORS,board.ssh
    simulated = original.replace("from maix import camera,nn","from maix import nn")
    simulated = simulated.replace("camera.Camera(640,480,fmt)","TestCamera(640,480,fmt)")
    simulated = simulated.replace("mic = audio.Recorder(","mic = TestMic(")
    if "camera.Camera(" in simulated or "audio.Recorder(" in simulated:
        raise RuntimeError("Input substitution failed")
    try:
        transport.SENSORS=SYNTHETIC+simulated
        board.ssh=USBFixture(client,len(raw).to_bytes(4,"little")+raw)
        result=board.sense("talk",signal)
        if result.get("event")!="ended":
            raise RuntimeError("No synthetic speech result")
    finally:
        board.ssh=client
        transport.SENSORS=original


def run(engine, board=None):
    make_fixtures()
    report = []
    output = bytearray()
    for key,phrases in SCRIPTS.items():
        r=BY_KEY[key]
        count=len(phrases)
        # One recording per test guest, with a short gap for the next person.
        guests=[(OUT/f"{key}-{i}.wav").read_bytes() for i in range(count)]
        sample=bytes(RATE)+bytes(int(RATE*1.25)*2).join(pcm(x,RATE) for x in guests)+bytes(10*RATE)
        signal=Signal("talk")
        signal.turn=engine.listen(count)
        finished=threading.Event()
        def keep_active():
            while not finished.wait(.25):
                signal.hints()
        feedback=threading.Thread(target=keep_active,daemon=True)
        feedback.start()
        try:
            feed_synthetic(sample,signal,board)
            t=time.monotonic()
            heard=signal.turn.finish(signal)
            answer=engine.reply(r,heard,count,signal)
            elapsed=round(time.monotonic()-t,2)
        finally:
            signal.set()
            finished.set()
            feedback.join(1)
        if answer.get("event")!="answered" or len(heard)!=count:
            raise AssertionError((key,heard,answer.get("event")))
        said=answer.get("line") or r.lines()[answer["field"]]
        def recording(field):
            path=ROOT/"web/voices/eleven"/f"{key}-{field}.wav"
            return path.read_bytes() if path.is_file() else None
        response=recording(answer.get("field"))
        greeting={1:"hello",2:"pair",3:"trio"}[count]
        act=recording(greeting)
        entry=dict(role=r.name, greeting=r.lines()[greeting], guests=phrases, heard=heard,
                   normalized=[in_context(r,x) for x in heard],
                   answer=said, engine=answer["engine"], seconds=elapsed)
        print(entry,flush=True)
        report.append(entry)
        if response:(OUT/f"reply-{key}.wav").write_bytes(response)
        output.extend(bytes(48000))
        output.extend(bytes(22560).join(pcm(x,24000) for x in [act,*guests,response] if x))
        output.extend(bytes(19200))
    with wave.open(str(OUT/"dialogue.wav"),"wb") as f:
        f.setparams((1,2,24000,0,"NONE","NONE"))
        f.writeframes(output)
    (OUT/"report.json").write_text(json.dumps(report,ensure_ascii=False,indent=2),encoding="utf8")
    return report


if __name__=="__main__":
    cli=argparse.ArgumentParser(description=__doc__)
    cli.add_argument("--board",action="store_true",help="Exercise the real USB transport with synthetic audio")
    cli.add_argument("--host",default="10.6.178.1")
    cli.add_argument("--fixtures-only",action="store_true")
    opts=cli.parse_args()
    if opts.fixtures_only:
        make_fixtures()
        raise SystemExit
    from knock.board import CameraBoard
    camera=CameraBoard(opts.host) if opts.board else None
    model=Conversation()
    try:
        model.prepare()
        if model.capability!="local":
            raise RuntimeError("Prepare local dialogue models first")
        run(model,camera)
    finally:
        model.close()
        if camera:
            camera.close()
