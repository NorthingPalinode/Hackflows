"""Report which of the approved studio greetings have been published."""
from pathlib import Path
import sys

sys.path.insert(0,str(Path(__file__).resolve().parents[1]))
from knock.__main__ import SPOKEN
from knock.lines import GREETINGS

if __name__=="__main__":
    for key,topics in GREETINGS.items():
        print(key,", ".join(t for t in topics if key+"-hello_"+t in SPOKEN) or "captions")
    print("Use tools/cast.py to render or publish ElevenLabs lines.")
