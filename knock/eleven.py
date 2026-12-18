"""NextRouter ElevenLabs speech. No browser-facing proxy, task URLs or credentials in logs."""
import hashlib
import json
import re
import time
import urllib.request
import urllib.error
from pathlib import Path
from urllib.parse import urlsplit

MODEL = "eleven_v4"
ENDPOINT = "https://api.openai-next.com/elevenlabs/v1/tasks"
CAST = json.loads(Path(__file__).with_name("cast.json").read_text(encoding="utf-8"))
SPEED = {"brewer":1.0, "gull":1.05, "taoist":.95, "wind":.95}


class NoRedirect(urllib.request.HTTPRedirectHandler):
    def redirect_request(self, *args, **kwargs):
        return None


def body(person, line):
    return {"model": MODEL+"/text-to-speech", "input": {
        "text":line, "voice_id":CAST[person]["id"], "language_code":"zh",
        "voice_settings":{"speed": SPEED[person], "stability":.5}}}


def fingerprint(person, line):
    return hashlib.sha256(json.dumps(body(person,line),sort_keys=True).encode()).hexdigest()


class SpeechError(Exception):
    pass


def synthesize(key, person, line, timeout=150, *, receipt=None):
    if not key or not line or len(line)>120:
        raise SpeechError("invalid input")
    deadline = time.monotonic()+timeout
    def fetch(url, payload=None, auth=True):
        remaining = deadline-time.monotonic()
        if remaining<=0:
            raise TimeoutError
        if urlsplit(url).scheme!="https":
            raise SpeechError("non-HTTPS")
        headers = {"User-Agent":"Hackflows/6"}
        if auth:
            headers.update({"Authorization":"Bearer "+key,"Content-Type":"application/json"})
        req = urllib.request.Request(url,data=payload,headers=headers)
        with urllib.request.build_opener(NoRedirect).open(req,timeout=min(remaining,20)) as response:
            raw = response.read(4000001)
        if not raw or len(raw)>4000000:
            raise SpeechError("bad response size")
        return json.loads(raw) if auth else raw
    if receipt and receipt.is_file():
        task=receipt.read_text("ascii").strip()
    else:
        submission = fetch(ENDPOINT,json.dumps(body(person,line),ensure_ascii=False).encode())
        state = submission.get("data") or submission
        task = state.get("task_id") or state.get("id")
    if not re.fullmatch("[A-Za-z0-9_-]{1,180}",str(task or "")):
        raise SpeechError("missing task")
    if receipt:
        receipt.write_text(task,encoding="ascii")
    while True:
        time.sleep(1.5)
        try:
            info = fetch(ENDPOINT+"/"+task)
        except urllib.error.HTTPError:
            raise
        except (OSError,TimeoutError):
            if time.monotonic()>=deadline:
                raise
            continue
        result = info.get("data") or info
        status = str(result.get("status","")).lower()
        if status in ("failed","error","cancelled","canceled"):
            if receipt:
                receipt.unlink(missing_ok=True)
            raise SpeechError("task failed")
        if status in ("completed","succeeded","success"):
            outputs = result.get("outputs") or []
            item = outputs[0] if isinstance(outputs,list) and outputs else outputs
            url = item if isinstance(item,str) else (item.get("url") or item.get("audio_url") if item else None)
            if not url:
                raise SpeechError("missing audio")
            return fetch(url,auth=False)
