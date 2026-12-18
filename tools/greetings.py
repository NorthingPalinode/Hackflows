"""Render the optional colour greetings locally. Never invokes the platform API."""
import argparse
import base64
from difflib import SequenceMatcher
import hashlib
import io
import json
from pathlib import Path
import sys
import wave
import numpy as np

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT))
from knock.dialogue import Conversation, RATE, VOICE_REFERENCE, clean
from knock.lines import GREETINGS
from knock.story import BY_KEY


def similarity(engine, data, text):
    with wave.open(io.BytesIO(data)) as wav:
        samples = np.frombuffer(wav.readframes(wav.getnframes()), "<i2") / 32768.
        samples = np.interp(np.arange(0,len(samples),wav.getframerate()/RATE),
                            np.arange(len(samples)),samples)
    heard = engine.transcribe(np.pad(samples,(1600,4800)).astype(np.float32))
    return SequenceMatcher(None,clean(text),heard).ratio(), heard


def main():
    cli = argparse.ArgumentParser(description=__doc__)
    cli.add_argument("--publish", action="store_true", help="Copy checked studio output to web/voices")
    cli.add_argument("--line", help="Re-render one item such as wind-blue")
    args = cli.parse_args()
    dest = ROOT/".local"/"greetings"
    dest.mkdir(parents=True,exist_ok=True)
    engine = Conversation()
    manifest = {}
    try:
        for key, lines in GREETINGS.items():
            for colour, line in lines.items():
                name = key+"-hello_"+colour
                path = dest/(name+".wav")
                if not path.exists() or args.line==key+"-"+colour:
                    takes = []
                    for _ in range(3):
                        audio = base64.b64decode(engine.voice(BY_KEY[key],line))
                        score, heard = similarity(engine,audio,line)
                        takes.append((score,audio,heard))
                        if score>=.90:
                            break
                    score,audio,heard = max(takes,key=lambda t:t[0])
                    print(name,round(score,2),heard,flush=True)
                    path.write_bytes(audio)
                manifest[name] = {"reference":VOICE_REFERENCE[key][0], "text":line,
                                  "wave":hashlib.sha256(path.read_bytes()).hexdigest()}
        if args.publish:
            public = ROOT/"web"/"voices"
            for name in manifest:
                (public/(name+".wav")).write_bytes((dest/(name+".wav")).read_bytes())
            (public/"greetings.json").write_text(json.dumps(manifest,ensure_ascii=False,indent=2)+"\n",encoding="utf8")
    finally:
        engine.close()


if __name__=="__main__":
    main()
