"""Author fixed lines through NextRouter. No visitor inputs, no runtime key."""
import argparse
from concurrent.futures import ThreadPoolExecutor
from getpass import getpass
import hashlib
import io
import json
from pathlib import Path
import sys
import time
import urllib.error
import wave

import numpy as np

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0,str(ROOT))
from knock.story import RESIDENTS

from knock.eleven import MODEL, CAST, synthesize, fingerprint
from knock.lines import GREETINGS
CACHE = ROOT / ".local/v4"
DEST = ROOT / "web/voices"


def normalize(raw):
    if raw[:4] != b"RIFF":
        import imageio_ffmpeg
        import subprocess
        raw = subprocess.run([imageio_ffmpeg.get_ffmpeg_exe(),"-loglevel","error","-i","pipe:0",
            "-ac","1","-ar","24000","-f","wav","pipe:1"],input=raw,stdout=subprocess.PIPE,
            check=True,timeout=12).stdout
    with wave.open(io.BytesIO(raw)) as w:
        if (w.getnchannels(),w.getsampwidth()) != (1,2):
            raise ValueError("Expected mono PCM")
        rate = w.getframerate()
        x = np.frombuffer(w.readframes(rate*20),"<i2").astype(np.float32)/32768
    if not rate*.5 < len(x) < rate*18 or np.max(abs(x))<.02:
        raise ValueError("Missing line")
    a,b = np.flatnonzero(abs(x) > .007)[[0,-1]]
    x = x[max(0,a-int(rate*.075)):b+int(rate*.18)].copy()
    x *= min(.91/abs(x).max(), .126/np.sqrt(np.mean(x*x)))
    x[-int(rate*.014):] *= np.linspace(1,0,int(rate*.014))
    dest = io.BytesIO()
    with wave.open(dest,"wb") as out:
        out.setnchannels(1)
        out.setframerate(rate)
        out.setsampwidth(2)
        out.writeframes(np.round(x*32767).astype("<i2").tobytes())
    return dest.getvalue()


def lines():
    for r in RESIDENTS:
        for field, line in {**r.lines(), **{"hello_"+k:v for k,v in GREETINGS[r.key].items()}}.items():
            yield r.key+"-"+field, r.key, line


def batch(key, *, only=None):
    CACHE.mkdir(parents=True, exist_ok=True)
    def render(item):
        name, voice, text = item
        target = CACHE/(fingerprint(voice,text)+".wav")
        if target.exists():
            return True
        start = time.monotonic()
        try:
            data = normalize(synthesize(key,voice,text))
            target.write_bytes(data)
            print(name,voice,len(text),"chars",len(data),"bytes",round(time.monotonic()-start,2),"s",flush=True)
            return True
        except urllib.error.HTTPError as e:
            print(name, "HTTP", e.code, flush=True)
        except Exception as e:
            print(name,type(e).__name__,flush=True)
        return False
    pending = [s for s in lines() if (not only or s[0] in only) and not (CACHE/(fingerprint(*s[1:])+".wav")).exists()]
    print("Fixed script only:",len(pending),"requests,",sum(len(i[2]) for i in pending),"characters",flush=True)
    with ThreadPoolExecutor(3) as pool:
        results = list(pool.map(render,pending))
    print("Rendered",sum(results),"of",len(pending),flush=True)
    return all(results)


def publish():
    records = {}
    for name, voice, text in lines():
        digest = fingerprint(voice,text)
        raw = (CACHE/(digest+".wav")).read_bytes()
        records[name] = {"voice":CAST[voice]["name"],"script":digest,"wave":hashlib.sha256(raw).hexdigest()}
    DEST.mkdir(exist_ok=True,parents=True)
    for name, rec in records.items():
        (DEST/(name+".wav")).write_bytes((CACHE/(rec["script"]+".wav")).read_bytes())
    greetings = {k+"-hello_"+cue:{"text":line,"wave":records[k+"-hello_"+cue]["wave"],"model":MODEL}
                 for k, group in GREETINGS.items() for cue,line in group.items()}
    (DEST/"greetings.json").write_text(json.dumps(greetings,ensure_ascii=False,indent=2)+"\n",encoding="utf-8")
    (DEST/"cast.json").write_text(json.dumps({"model":MODEL,"lines":records},indent=2)+"\n",encoding="utf-8")


if __name__ == "__main__":
    args = argparse.ArgumentParser(description=__doc__)
    args.add_argument("--render",action="store_true",help="Render missing lines with project credits")
    args.add_argument("--publish",action="store_true",help="Install the complete cached cast")
    opts = args.parse_args()
    if opts.render:
        if not batch(getpass("NextRouter API Key > ").strip()):
            sys.exit(1)
    if opts.publish:
        publish()
    if not opts.render and not opts.publish:
        print(len(list(lines())), "fixed lines,",sum(len(t) for _,_,t in lines()),"characters")
