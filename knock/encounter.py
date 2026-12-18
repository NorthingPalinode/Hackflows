"""Choose one authored topic from the current scene, retaining no visitor features."""
from secrets import choice
from .lines import GREETINGS

POSES = {"wave","fist","palm","peace"}
COLOURS = {"red","green","blue","gold"}


def select_question(person, group, hints, previous=None):
    options = {"hello":person.hello, "pair":person.pair, "trio":person.trio}
    options.update({"hello_"+tag:line for tag,line in GREETINGS[person.key].items()})
    preferred = []
    if group in (1,2,3) and hints.get("pose") in POSES:
        preferred.append("hello_"+hints["pose"])
    if group==1 and hints.get("cue") in COLOURS:
        preferred.append("hello_"+hints["cue"])
    if group in (2,3):
        preferred.extend(["pair" if group==2 else "trio","hello_company"])
    candidates = [k for k in ("hello","hello_other","hello_story") if k!=previous]
    field = next((k for k in preferred if k!=previous),None) or choice(candidates)
    return field, options[field]
