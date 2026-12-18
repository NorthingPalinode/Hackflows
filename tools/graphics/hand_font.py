"""Rebuild web/fonts/ma-shan-zheng.woff2: keep the current glyph set, add every character
the residents can say plus full-width punctuation. Source: Ma Shan Zheng (OFL), e.g.
  .venv/Scripts/python tools/graphics/hand_font.py path/to/MaShanZheng-Regular.ttf
"""
import json
import sys
import urllib.request
from pathlib import Path

from fontTools import subset
from fontTools.ttLib import TTFont

ROOT = Path(__file__).resolve().parents[2]
TARGET = ROOT / "web" / "fonts" / "ma-shan-zheng.woff2"
PUNCTUATION = "，。！？、；：“”‘’（）《》〈〉「」『』【】…—～·　"


def strings(value):
    if isinstance(value, str):
        yield value
    elif isinstance(value, dict):
        for v in value.values():
            yield from strings(v)
    elif isinstance(value, list):
        for v in value:
            yield from strings(v)


def main(source):
    text = set(chr(c) for c in TTFont(TARGET).getBestCmap())
    text |= set(PUNCTUATION)
    try:
        status = json.load(urllib.request.urlopen("http://127.0.0.1:8765/api/status", timeout=3))
        for s in strings(status.get("script", {})):
            text |= set(s)
    except OSError:
        print("Rehearsal server not running; resident lines not re-scanned.")
    for path in (ROOT / "web").glob("*.js"):
        text |= set(path.read_text(encoding="utf-8"))
    font = TTFont(source)
    cmap = font.getBestCmap()
    keep = "".join(sorted(c for c in text if ord(c) in cmap))
    options = subset.Options()
    options.flavor = "woff2"
    options.layout_features = ["*"]
    options.name_IDs = ["*"]
    subsetter = subset.Subsetter(options)
    subsetter.populate(text=keep)
    subsetter.subset(font)
    font.flavor = "woff2"
    font.save(TARGET)
    missing = [c for c in PUNCTUATION if ord(c) not in cmap]
    print(f"{len(keep)} glyphs -> {TARGET} ({TARGET.stat().st_size // 1024} KB); not in source: {''.join(missing)}")


if __name__ == "__main__":
    main(sys.argv[1])
