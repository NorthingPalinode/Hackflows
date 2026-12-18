"""One group's route and authored answers. Never put a transcript in a visit."""
from dataclasses import dataclass, field
from datetime import date
import re
import secrets
import time

from .numbers import extract_number
from .script import BRANCHES, RANGES, RING, SCRIPTS


def line(key, name):
    return {"id": name, "text": SCRIPTS[key]["lines"][name] if name else ""}


def decide(key, index, replies):
    """Return the path, line ID and quiz verdict. None as a free line requests a model."""
    item = SCRIPTS[key]["rounds"][index]
    branches = BRANCHES[key][index]
    text = "，".join(replies)
    if not text:
        return "silent", None, None
    if key == "brewer" and re.search(BRANCHES[key][2]["talk_alcohol"], text):
        return "branch", "talk_alcohol", None
    if item["kind"] == "quiz":
        if key in RANGES:
            low, high, question = RANGES[key]
            guess = extract_number(text, question)
            verdict = None if guess is None else "low" if guess < low else "high" if guess > high else "close"
            return "quiz", item["id"] + "." + verdict if verdict else None, verdict
        if re.search(branches["r2.right"], text) or key == "wind" and "1919" in text:
            return "quiz", "r2.right", "right"
        if key == "wind":
            return "quiz", "r2.guess", None
        if re.search(branches["r2.near"], text):
            return "quiz", "r2.near", "near"
        return "quiz", None, None

    if key == "taoist" and index == 0 and re.search("能不能|会不会|能否|算命|算一卦|预言|能.*吗|会.*吗", text):
        return "branch", None, None  # r1.fact already addresses fortune-telling
    if key == "taoist" and index == 1:
        # Negative forms contain the positive keywords (没听过、 不知道).
        yes = re.search(branches["r2.yes"], text) and not re.search(branches["r2.no"], text)
        return "branch", "r2.yes" if yes else "r2.no", None
    if key == "brewer" and index == 0 and re.search("不是|第二次|好几次|本地|青岛人|老家", text):
        return "branch", "r1.back", None
    if key == "wind" and index == 2:
        if re.search("都想|都看|都要|都喜欢|都可以", text) or all(re.search(p, text) for p in branches.values()):
            return "branch", None, None
    if len(set(replies)) > 1 and any(name.startswith("talk_") for name in branches):
        return "branch", "talk_group", None
    if key == "gull" and index == 0 and re.search("不想带|不带|没带|空手|不想吃|不要油条", text):
        return "branch", "talk_nothing", None
    for name, pattern in branches.items():
        if re.search(pattern, text):
            return "branch", name, None
    if key == "gull" and index == 2:
        return "branch", None, None
    return "free", None, None


def knowledge(key, index, reply):
    item = SCRIPTS[key]["rounds"][index]
    card = item["card"]
    rid = item["id"]
    facts = [rid + ".fact", rid + ".fact2", rid + ".moral"]
    if reply == "talk_food":
        facts = []
    elif reply == "r2.yes":
        facts = ["r2.moral"]
    elif card == "wind-3":
        if reply == "r3.house":
            card = "wind-3h"
            facts = ["r3.fact.house"]
        elif reply == "r3.sea":
            facts = ["r3.fact.sea"]
        else:
            facts = ["r3.fact.sea", "r3.fact.house"]
    return [line(key, name) for name in facts if name in SCRIPTS[key]["lines"]], card


def note_index(key, reply, heard):
    """Reduce an answer to one of three authored notes before discarding it."""
    if key == "wind":
        return {"r3.sea": 0, "r3.house": 1}.get(reply, 2)
    if key == "taoist":
        return {"talk_exam": 0, "talk_work": 0, "talk_health": 1, "talk_joy": 1}.get(reply, 2)
    if key == "gull":
        if reply == "talk_nothing":
            return 1
        if reply in BRANCHES[key][0] or re.search("带|吃|面包|吐司|包子", heard):
            return 0
    elif key == "brewer":
        if re.search("自己|我本人", heard):
            return 0
        if reply == "talk_team" or (reply != "talk_love" and re.search("朋友|伙伴|好友", heard)):
            return 1
    return 2


@dataclass
class Visit:
    session: str
    resident: str | None = None
    previous: str | None = None
    entry: str | None = None
    party: int = 0
    photo_done: bool = False
    camera_declined: bool = False
    dialogue: str | None = None
    motion: str | None = None
    note: int = 2
    receipt: dict | None = None

    def opening(self, count):
        self.party = count if type(count) is int and count in (1, 2, 3) else 0
        name = "from." + self.previous if self.previous else {2: "pair", 3: "trio"}.get(self.party, "hello")
        return dict(event="group", count=self.party, opening=line(self.resident, name))


@dataclass
class Session:
    met: list[str] = field(default_factory=list)
    cards: list[str] = field(default_factory=list)
    stamps: dict[str, dict] = field(default_factory=dict)
    touched: float = field(default_factory=time.monotonic)
    outside: bool = False

    def return_outside(self, now):
        if not self.outside and self.met:
            self.touched = now
            self.outside = True

    def next_resident(self):
        if not self.met:
            return secrets.choice(RING)
        i = RING.index(self.met[-1]) + 1
        return next((k for k in RING[i:] + RING[:i] if k not in self.met), None)

    def open(self, visit, source, requested, now=None):
        if not visit.entry:
            resident = requested if requested and requested not in self.met else self.next_resident()
            if not resident:
                raise ValueError("Session complete")
            visit.entry = source
            visit.resident = resident
            visit.previous = self.met[-1] if self.met else None
            self.met.append(resident)
            self.outside = False
            self.touched = time.monotonic() if now is None else now
        return {"event": "open", "resident": visit.resident, "from": visit.previous,
                "entry": visit.entry, "first": visit.previous is None}

    def collect(self, visit, result):
        card = result["card"]
        if card in ("wind-3", "wind-3h"):
            other = "wind-3" if card == "wind-3h" else "wind-3h"
            if other in self.cards:
                self.cards.remove(other)
        if card not in self.cards:
            self.cards.append(card)
        visit.dialogue = result["path"]
        if result["round"] == (2 if visit.resident in ("wind", "brewer") else 0):
            visit.note = note_index(visit.resident, result["reply"]["id"], "".join(result["heard"]))

    def stamp(self, visit):
        if visit.receipt is None:
            key = visit.resident
            response = "demo" if visit.entry == "demo" else "hand" if visit.motion == "recognized" else "skip"
            stamp = dict(resident=key, code="QD-" + secrets.token_hex(3).upper(), date=date.today().isoformat(),
                         note=SCRIPTS[key]["stamp"]["notes"][visit.note], response=response)
            self.stamps[key] = stamp
            following = self.next_resident()
            visit.receipt = dict(event="stamp", stamp=stamp, session=dict(met=self.met.copy(), cards=self.cards.copy()),
                                 next=following, finale=following is None)
        return visit.receipt
