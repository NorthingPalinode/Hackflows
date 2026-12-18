"""Report which of the approved studio greetings have been published."""
import json
from pathlib import Path
import sys

sys.path.insert(0,str(Path(__file__).resolve().parents[1]))
from knock.lines import GREETINGS

if __name__=="__main__":
    folder = Path(__file__).resolve().parents[1] / "web/voices/eleven"
    manifest = folder / "cast.json"
    published = json.loads(manifest.read_text("utf8"))["lines"] if manifest.is_file() else {}
    for key,topics in GREETINGS.items():
        print(key,", ".join(t for t in topics if key+"-hello_"+t in published) or "captions")
    print("Use tools/cast.py to render or publish ElevenLabs lines.")
