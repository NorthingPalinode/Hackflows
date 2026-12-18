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
import threading
import urllib.error
import wave

import numpy as np

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0,str(ROOT))
from knock.story import STUDIO_LINES

from knock.eleven import MODEL, CAST, synthesize, fingerprint
from knock.lines import GREETINGS
CACHE = ROOT / ".local/v4"
DEST = ROOT / "web/voices/eleven"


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
    for key, lines_by_id in STUDIO_LINES.items():
        greetings = {"hello_"+k: v for k, v in GREETINGS[key].items()}
        for field, line in {**lines_by_id, **greetings}.items():
            yield key+"-"+field, key, line


def recover():
    """Keep already published, verified lines on a fresh checkout."""
    CACHE.mkdir(parents=True,exist_ok=True)
    manifest=DEST/"cast.json"
    if not manifest.is_file():
        return
    data=json.loads(manifest.read_text("utf8"))
    if data.get("model")!=MODEL:
        return
    for name,role,text in lines():
        item=data["lines"].get(name,{})
        src=DEST/(name+".wav")
        digest=fingerprint(role,text)
        target=CACHE/(digest+".wav")
        if item.get("script")==digest and src.is_file() and not target.exists():
            raw=src.read_bytes()
            if hashlib.sha256(raw).hexdigest()==item.get("wave"):
                target.write_bytes(raw)


def batch(key, *, only=None):
    recover()
    blocked = threading.Event()
    def render(item):
        if blocked.is_set():
            return False
        name, voice, text = item
        target = CACHE/(fingerprint(voice,text)+".wav")
        if target.exists():
            return True
        start = time.monotonic()
        try:
            receipt = target.with_suffix(".task")
            data = normalize(synthesize(key,voice,text,receipt=receipt))
            target.with_suffix(".part").write_bytes(data)
            target.with_suffix(".part").replace(target)
            receipt.unlink(missing_ok=True)
            print(name,voice,len(text),"chars",len(data),"bytes",round(time.monotonic()-start,2),"s",flush=True)
            return True
        except urllib.error.HTTPError as e:
            if e.code in (401,402,403,429):
                blocked.set()
            print(name, "HTTP", e.code, flush=True)
        except Exception as e:
            print(name,type(e).__name__,flush=True)
        return False
    pending = [s for s in lines() if (not only or s[0] in only) and not (CACHE/(fingerprint(*s[1:])+".wav")).exists()]
    order = ["hello","trio","goodbye","action","encore","reward","pair","invite","hello_other","hello_story","hello_palm","hello_wave","hello_peace","reply2"]
    pending.sort(key=lambda x:order.index(x[0].split("-")[1]) if x[0].split("-")[1] in order else len(order))
    print("Fixed script only:",len(pending),"requests,",sum(len(i[2]) for i in pending),"characters",flush=True)
    with ThreadPoolExecutor(2) as pool:
        results = list(pool.map(render,pending))
    print("Rendered",sum(results),"of",len(pending),flush=True)
    return all(results)


def publish():
    recover()
    records = {}
    for name, voice, text in lines():
        digest = fingerprint(voice,text)
        entry = CACHE/(digest+".wav")
        if not entry.exists():
            continue
        raw = entry.read_bytes()
        records[name] = {"voice":CAST[voice]["name"],"script":digest,"wave":hashlib.sha256(raw).hexdigest()}
    DEST.mkdir(exist_ok=True,parents=True)
    for name, rec in records.items():
        (DEST/(name+".wav")).write_bytes((CACHE/(rec["script"]+".wav")).read_bytes())
    missing=[name for name,_,_ in lines() if name not in records]
    manifest={"model":MODEL,"lines":records,"missing":missing}
    (DEST/"cast.tmp").write_text(json.dumps(manifest,indent=2)+"\n",encoding="utf-8")
    (DEST/"cast.tmp").replace(DEST/"cast.json")
    print(MODEL,len(records),"ready,",len(missing),"captions only")


if __name__ == "__main__":
    args = argparse.ArgumentParser(description=__doc__)
    args.add_argument("--render",action="store_true",help="Render missing lines with project credits")
    args.add_argument("--publish",action="store_true",help="Install the complete cached cast")
    opts = args.parse_args()
    complete = not opts.render or batch(getpass("NextRouter API Key > ").strip())
    if opts.publish:
        publish()
    if not complete:
        sys.exit(1)
    if not opts.render and not opts.publish:
        print(len(list(lines())), "fixed lines,",sum(len(t) for _,_,t in lines()),"characters")
