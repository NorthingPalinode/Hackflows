"""One group's route and authored answers. Never put a transcript in a visit."""
from dataclasses import dataclass, field
from datetime import date
import random
import re
import secrets
import time

from .numbers import extract_number
from .script import BRANCHES, RANGES, RING, SCRIPTS


def line(key, name):
    return {"id": name, "text": SCRIPTS[key]["lines"][name] if name else ""}


def _authored_topic(topic):
    return topic if topic and not topic.get("legacy") else None


def _topic_index(topic, fallback):
    if topic and topic.get("legacy"):
        match = re.fullmatch(r"r([123])", topic.get("id", ""))
        if match:
            return int(match[1]) - 1
    return fallback


def decide(key, index, replies, topic=None):
    """Return the path, line ID and quiz verdict. None as a free line requests a model."""
    authored = _authored_topic(topic)
    base_index = _topic_index(topic, index)
    item = topic or SCRIPTS[key]["rounds"][base_index]
    branches = authored.get("rules", {}) if authored else BRANCHES[key][base_index]
    text = "，".join(replies)
    if not text:
        return "silent", None, None
    if not authored and key == "brewer" and re.search(BRANCHES[key][2]["talk_alcohol"], text):
        return "branch", "talk_alcohol", None
    if authored and item["kind"] == "quiz":
        for choice, (name, pattern) in enumerate(branches.items()):
            if re.search(pattern, text):
                verdict = "right" if choice == item.get("answer") else "near"
                return "quiz", name, verdict
        return "quiz", None, None
    if not authored and item["kind"] == "quiz":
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

    if not authored and key == "taoist" and base_index == 0 and re.search("能不能|会不会|能否|算命|算一卦|预言|能.*吗|会.*吗", text):
        return "branch", None, None  # r1.fact already addresses fortune-telling
    if not authored and key == "taoist" and base_index == 1:
        # Negative forms contain the positive keywords (没听过、 不知道).
        yes = re.search(branches["r2.yes"], text) and not re.search(branches["r2.no"], text)
        return "branch", "r2.yes" if yes else "r2.no", None
    if not authored and key == "brewer" and base_index == 0 and re.search("不是|第二次|好几次|本地|青岛人|老家", text):
        return "branch", "r1.back", None
    if not authored and key == "wind" and base_index == 2:
        if re.search("都想|都看|都要|都喜欢|都可以", text) or all(re.search(p, text) for p in branches.values()):
            return "branch", None, None
    if len(set(replies)) > 1 and any(name.startswith("talk_") for name in branches):
        return "branch", "talk_group", None
    if not authored and key == "gull" and base_index == 0 and re.search("不想带|不带|没带|空手|不想吃|不要油条", text):
        return "branch", "talk_nothing", None
    for name, pattern in branches.items():
        if re.search(pattern, text):
            return "branch", name, None
    if not authored and key == "gull" and base_index == 2:
        return "branch", None, None
    return "free", None, None


def knowledge(key, index, reply, topic=None):
    authored = _authored_topic(topic)
    if authored:
        return [dict(fact) for fact in authored.get("facts", [])], authored["id"]
    base_index = _topic_index(topic, index)
    item = topic or SCRIPTS[key]["rounds"][base_index]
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
        if reply in ("talk_team", "talk_friend") or (reply != "talk_love" and re.search("朋友|伙伴|好友", heard)):
            return 1
    return 2


def relay_text(source, tag, resident, party, seed):
    """Compose one authored “传话” sentence from branch tags only, or None."""
    if not source or source == resident or source not in SCRIPTS or resident not in SCRIPTS:
        return None
    phrase = SCRIPTS[source]["relay"]["phrases"].get(tag)
    own = SCRIPTS[resident]["relay"]
    if not phrase or source not in own["names"]:
        return None
    # A visit always gets the same reaction, so retries are byte-for-byte stable.
    template = own["reactions"][seed % len(own["reactions"])]
    you = "你们" if party in (2, 3) else "你"
    return template.format(name=own["names"][source], you=you, phrase=phrase)


@dataclass
class Visit:
    session: str
    key: str = ""
    resident: str | None = None
    previous: str | None = None
    entry: str | None = None
    # A resident counts as met only once the visit really starts (party, talk,
    # gesture, booth or stamp). An opened door that nobody saw is not a visit.
    seen: bool = False
    party: int = 0
    photo_done: bool = False
    # One-time shutter receipt (digest, people, expiry). Never store the image here.
    photo_proof: tuple[bytes, int, float] | None = field(default=None, repr=False)
    # A qualifying frame may be painted while the visitor is still talking.
    # The generated image stays in memory for this visit only and is cleared
    # when it is delivered or the visit is reset.
    ai_photo: bytes | None = field(default=None, repr=False)
    ai_photo_busy: bool = field(default=False, repr=False)
    dialogue: str | None = None
    motion: str | None = None
    note: int = 2
    receipt: dict | None = None
    gift: dict | None = None
    # Branch tag (never words) that the next resident may retell.
    relay_tag: str | None = None
    # Snapshot at the door: the referrer's tag; the composed line after party.
    relay_source: dict | None = None
    relay: dict | None = None
    greeting: dict | None = None
    # Three authored topic IDs are selected once when the door opens. Storing
    # IDs keeps retries stable without retaining any visitor transcript.
    topic_ids: tuple[str, ...] = field(default_factory=tuple)
    # The station assigns one journey number to a group. The first complete
    # journey keeps the authored three-question route. Later journeys can
    # explore the larger topic pool.
    journey: int = 1

    def seed(self):
        digits = self.key.replace("-", "")
        return int(digits, 16) if digits and all(c in "0123456789abcdef" for c in digits) else 0

    def select_topics(self):
        if self.topic_ids or not self.resident:
            return self.topic_ids
        script = SCRIPTS[self.resident]
        if self.journey <= 1:
            # Preserve the original first-run experience for every resident.
            pool = script["rounds"]
            self.topic_ids = tuple(item["id"] for item in pool[:3])
            return self.topic_ids
        pool = script.get("topics", script["rounds"])
        count = min(3, len(pool))
        rng = random.Random(self.seed())
        quizzes = [item for item in pool if item.get("kind") == "quiz"]
        if count == 3 and quizzes and len(pool) >= 3:
            quiz = rng.choice(quizzes)
            others = [item for item in pool if item is not quiz]
            selected = [quiz, *rng.sample(others, 2)]
            rng.shuffle(selected)
        else:
            selected = rng.sample(pool, count)
        self.topic_ids = tuple(item["id"] for item in selected)
        return self.topic_ids

    def topic(self, index):
        self.select_topics()
        if not self.resident or not 0 <= index < len(self.topic_ids):
            return None
        topic_id = self.topic_ids[index]
        return next((item for item in SCRIPTS[self.resident].get("topics", [])
                     if item["id"] == topic_id), None)

    def opening(self, count):
        if self.greeting is None:
            self.party = count if type(count) is int and count in (1, 2, 3) else 0
            name = "from." + self.previous if self.previous else {2: "pair", 3: "trio"}.get(self.party, "hello")
            source = self.relay_source or {}
            text = relay_text(source.get("from"), source.get("tag"), self.resident, self.party, self.seed())
            self.relay = {"text": text} if text else None
            self.greeting = dict(event="group", count=self.party, opening=line(self.resident, name), relay=self.relay)
        return dict(self.greeting)


@dataclass
class Session:
    met: list[str] = field(default_factory=list)
    cards: list[str] = field(default_factory=list)
    stamps: dict[str, dict] = field(default_factory=dict)
    touched: float = field(default_factory=time.monotonic)
    outside: bool = False
    # Privacy choices belong to the whole group, not one resident.
    no_camera: bool = False
    no_photo: bool = False
    # {"from": resident, "tag": branch id}. Never a transcript.
    relay: dict | None = None
    counted: bool = False
    # Number of the complete route this group is taking on the station.
    journey: int = 1

    def flags(self):
        return {"noCamera": self.no_camera, "noPhoto": self.no_photo}

    def decline(self, camera):
        # Turning the camera off also rules out the photo.
        self.no_camera |= bool(camera)
        self.no_photo = True

    def return_outside(self, now):
        if not self.outside and self.met:
            self.touched = now
            self.outside = True

    def next_resident(self):
        if not self.met:
            return secrets.choice(RING)
        i = RING.index(self.met[-1]) + 1
        return next((k for k in RING[i:] + RING[:i] if k not in self.met), None)

    def complete(self):
        return len(self.met) >= len(RING)

    def commit(self, visit):
        if not visit.seen:
            visit.seen = True
            if visit.resident not in self.met:
                self.met.append(visit.resident)
        self.outside = False

    def open(self, visit, source, requested, now=None):
        if not visit.entry:
            resident = requested if requested and requested not in self.met else self.next_resident()
            if not resident:
                raise ValueError("Session complete")
            visit.entry = source
            visit.resident = resident
            visit.select_topics()
            visit.previous = self.met[-1] if self.met else None
            if self.relay and self.relay.get("from") == visit.previous:
                visit.relay_source = dict(self.relay)
            self.outside = False  # a door opened: stop the outside countdown
            self.touched = time.monotonic() if now is None else now
        return {"event": "open", "resident": visit.resident, "from": visit.previous,
                "entry": visit.entry, "first": visit.previous is None,
                "journey": self.journey, "topicMode": "original" if self.journey <= 1 else "random",
                "topicIds": list(visit.topic_ids), "session": self.flags()}

    def opening(self, visit, count):
        self.commit(visit)
        return dict(visit.opening(count), session=self.flags())

    def collect(self, visit, result):
        self.commit(visit)
        card = result["card"]
        if card in ("wind-3", "wind-3h"):
            other = "wind-3" if card == "wind-3h" else "wind-3h"
            if other in self.cards:
                self.cards.remove(other)
        if card not in self.cards:
            self.cards.append(card)
        visit.dialogue = result["path"]
        tag = result["reply"]["id"]
        if tag in SCRIPTS[visit.resident]["relay"]["phrases"] and (
                visit.relay_tag is None or tag.startswith("talk_")):
            visit.relay_tag = tag
            self.relay = {"from": visit.resident, "tag": tag}
        if result["round"] == (2 if visit.resident in ("wind", "brewer") else 0):
            visit.note = note_index(visit.resident, result["reply"]["id"], "".join(result["heard"]))

    def stamp(self, visit):
        if visit.receipt is None:
            self.commit(visit)
            key = visit.resident
            response = "demo" if visit.entry == "demo" else "hand" if visit.motion == "recognized" else "skip"
            stamp = dict(resident=key, code="QD-" + secrets.token_hex(3).upper(), date=date.today().isoformat(),
                         note=SCRIPTS[key]["stamp"]["notes"][visit.note], response=response)
            self.stamps[key] = stamp
            following = self.next_resident()
            visit.receipt = dict(event="stamp", stamp=stamp, session=dict(met=self.met.copy(), cards=self.cards.copy()),
                                 next=following, finale=following is None)
        # Flags may change after the stamp (a later decline is still honoured).
        return dict(visit.receipt, session=dict(visit.receipt["session"], **self.flags()))
