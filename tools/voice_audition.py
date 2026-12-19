"""Make a portable, offline comparison of MiniMax system voices for the cast."""
from __future__ import annotations

import argparse
import base64
import hashlib
import json
from pathlib import Path
import re
import sys
import time
import unicodedata
from urllib.request import Request, urlopen

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT))
from knock.minimax import MiniMaxTTS
from knock.script import SCRIPTS

OUT = ROOT / ".local" / "voice-audition"
GUIDE = "https://platform.minimax.cn/docs/guides/speech-voice-management"
QUERY = "https://api.minimax.cn/v1/get_voice"
LINE = "你好，我是青岛的一位小住客，很高兴和你见面。"


def post(url, key, payload):
    request = Request(url, data=json.dumps(payload).encode(), headers={
        "Authorization": f"Bearer {key}", "Content-Type": "application/json",
    })
    for delay in (2, 5, 15, 0):
        with urlopen(request, timeout=30) as response:
            body = json.load(response)
        code = body["base_resp"]["status_code"]
        if code == 0:
            return body
        if code not in (1002, 1039) or not delay:
            raise RuntimeError(f"MiniMax API status {code}")
        time.sleep(delay)


def match_id(value):
    # The two Cantonese host IDs differ in spacing and parenthesis width.
    # Match the guide, but always synthesize with the ID from get_voice.
    return unicodedata.normalize("NFKC", value.strip()).replace(" (", "(")


def catalog(guide, system):
    by_id = {match_id(item["voice_id"]): item for item in system}
    rows = []
    for line in guide.splitlines():
        if not re.match(r"^\|\s*\d+\s*\|", line):
            continue
        number, lang, doc_id, name = (p.strip(" " + chr(96)) for p in line.split("|")[1:-1])
        voice = by_id.pop(match_id(doc_id), None)
        if voice:
            rows.append(dict(index=number.zfill(2), language=lang, voice_id=voice["voice_id"],
                             voice_name=voice.get("voice_name") or name, doc_name=name))
    if not rows or by_id or len(rows) != len(system):
        raise ValueError("官方表与账号清单未能完全匹配，已停止合成，请核对音色编号。")
    return rows


def write_catalog(rows):
    lines = ["# MiniMax 系统音色清单", "",
             f"共 {len(rows)} 个系统音色。编号与语种沿用[官方音色表]({GUIDE}#system-voice-list)，"
             "名称和 Voice ID 采用[当前账号的查询结果](https://platform.minimax.cn/docs/api-reference/voice-management-get)。"]
    previous = None
    for row in rows:
        if previous != row["language"]:
            previous = row["language"]
            lines.extend(["", "## " + previous, "", "| 编号 | 名称 | Voice ID |", "| --- | --- | --- |"])
        name = row["voice_name"]
        if name != row["doc_name"]:
            name += f"（文档名 {row['doc_name']}）"
        lines.append(f"| {row['index']} | {name} | {chr(96)}{row['voice_id']}{chr(96)} |")
    (OUT / "catalog.md").write_text("\n".join(lines) + "\n", encoding="utf-8")


def request_body(model, voice_id):
    return {
        "model": model, "text": LINE, "stream": False, "output_format": "hex",
        "language_boost": "Chinese,Yue" if voice_id.startswith("Cantonese_") else "Chinese",
        "text_normalization_mode": "basic",
        "voice_setting": {"voice_id": voice_id, "speed": 1, "vol": 1, "pitch": 0},
        "audio_setting": {"sample_rate": 32000, "bitrate": 128000, "format": "mp3", "channel": 1},
    }


def audio_path(row, payload):
    fingerprint = hashlib.sha256(json.dumps(payload, sort_keys=True).encode()).hexdigest()[:12]
    return OUT / f"{row['index']}_{fingerprint}.mp3"


def build_player(rows, engine):
    clips = []
    for row in rows:
        payload = request_body(engine.model, row["voice_id"])
        path = audio_path(row, payload)
        if not path.exists():
            result = post(engine.endpoint, engine.api_key, payload)
            audio = bytes.fromhex(result["data"]["audio"])
            if len(audio) < 1024 or not (audio.startswith(b"ID3") or audio[0] == 255):
                raise ValueError(f"无效的 MP3，编号 {row['index']}")
            temp = path.with_suffix(".part")
            temp.write_bytes(audio)
            temp.replace(path)
            print(f"Generated {row['index']}", flush=True)
        row["audio"] = path.name
        clips.append(base64.b64encode(path.read_bytes()).decode("ascii"))
    info = dict(text=LINE, model=engine.model, roles=[s["name"] for s in SCRIPTS.values()], voices=rows)
    (OUT / "manifest.json").write_text(json.dumps(info, ensure_ascii=False, indent=2), encoding="utf-8")
    template = Path(__file__).with_suffix(".html").read_text(encoding="utf-8")
    data = json.dumps(dict(**info, clips=clips), ensure_ascii=False).replace("<", r"\u003c")
    (OUT / "index.html").write_text(template.replace("/*DATA*/", data), encoding="utf-8")


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--all", action="store_true", help="also synthesize non-Chinese system voices")
    args = parser.parse_args()
    engine = MiniMaxTTS()
    if not engine.enabled:
        raise SystemExit("缺少 MINIMAX_API_KEY")
    OUT.mkdir(parents=True, exist_ok=True)
    system = post(QUERY, engine.api_key, {"voice_type": "system"})["system_voice"]
    with urlopen(GUIDE + ".md", timeout=30) as response:
        rows = catalog(response.read().decode("utf-8"), system)
    write_catalog(rows)
    selected = [r for r in rows if args.all or r["language"].startswith("中文")]
    # An older system voice still in the exhibit is a reference, not a catalog entry.
    if engine.voice("taoist") == "audiobook_male_2" and not any(
            r["voice_id"] == "audiobook_male_2" for r in rows):
        selected.append(dict(index="X1", language="项目对照", voice_id="audiobook_male_2",
                             voice_name="有声书男声 2"))
    for row in selected:
        row["current"] = [s["name"] for key, s in SCRIPTS.items() if engine.voice(key) == row["voice_id"]]
    build_player(selected, engine)
    print(f"{len(selected)} clips in {OUT / 'index.html'}")


if __name__ == "__main__":
    main()
