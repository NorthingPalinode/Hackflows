"""Content and idempotent decisions for one encounter. No device dependencies."""
from __future__ import annotations

import secrets
from .lines import TURNS
from dataclasses import dataclass
from datetime import date


@dataclass(frozen=True)
class Route:
    label: str
    reply: str
    note: str


@dataclass(frozen=True)
class Resident:
    key: str
    name: str
    place: str
    gift: str
    hello: str
    routes: tuple[Route, Route, Route]  # Two answers and a neutral path for silence.
    gesture: str
    prompt: str
    action: str
    reward: str
    encore: str
    seal: str
    invite: str
    goodbye: str
    pair: str
    trio: str
    example: str
    character: str

    def lines(self):
        return dict(hello=self.hello, action=self.action, reward=self.reward, encore=self.encore,
                    invite=self.invite, goodbye=self.goodbye, pair=self.pair, trio=self.trio,
                    **{"talk_"+k:line for k,(_,line) in TURNS[self.key].items()},
                    **{f"reply{i}": r.reply for i, r in enumerate(self.routes)})


RESIDENTS = (
    Resident("brewer", "啤酒小人", "啤酒酿造工坊", "麦浪金章",
             "哟，门敲得这么响！今天这杯，想敬谁呀？",
             (Route("自己", "这一杯，敬努力到今天的你。", "把今天的掌声，留一半给自己。"),
              Route("朋友", "朋友那杯，我多给他留点泡沫！", "把这一声碰杯，捎给想念的朋友。"),
              Route("", "这杯麦芽汽水，我请客！", "愿你一开瓶，就能听见夏天。")),
             "fist", "握拳碰杯，保持三秒", "来，握个拳，跟我碰一杯！",
             "干杯！瞧这一串金色的泡泡！", "趁泡泡还没散，送你一枚麦浪金章。", "干杯",
             "来张合影吧！想入镜的朋友，在脸旁边比个耶，数三下！",
             "下回再来，我给你留着靠窗那张桌！",
             "两位来得巧！我这锅麦芽刚煮好。想把第一杯敬给谁？",
             "三位，挤一挤，咱们刚好凑一桌！这杯想敬谁呀？",
             "我想敬一路陪我的朋友。", "热情的青岛酿酒师，喜欢用麦芽、泡沫和碰杯打比方，只请客人喝麦芽汽水"),
    Resident("gull", "海鸥阿白", "栈桥 · 回澜阁", "栈桥飞羽",
             "嘘，我是栈桥的阿白。要是一起去看海，你会带啥好吃的？",
             (Route("油条", "被你发现啦！这根脆的分你。", "把栈桥的早晨，掰一半给你。"),
              Route("面包", "面包也香，可我怀里这根更脆！", "把面包的香气，藏进一片海风里。"),
              Route("", "我呀，走到哪儿都抱着一根油条！", "栈桥的风替我捎来一根白羽毛。")),
             "palm", "张开手，保持三秒", "手心朝我，接住这根脆的！",
             "咻，差点让海风抢走啦！", "这片栈桥飞羽，替我陪你去看海。", "接福",
             "咱们合个影吧！想拍的都在脸旁边比个耶，别动，数三下！",
             "下次来栈桥，记得抬头找我呀！",
             "嘿，两位！我是阿白，你们要去栈桥野餐，会带什么呀？",
             "哇，三个人！我只有一根油条，你们还带了什么好吃的？",
             "我带了一袋刚出炉的面包。", "栈桥上爱开玩笑的海鸥阿白，抱着油条，爱和朋友们一起野餐"),
    Resident("taoist", "海豹道士", "崂山 · 海边晒阳石", "崂山云签",
             "这声敲门，把贫道的午觉都敲醒了。说吧，有什么心愿？",
             (Route("好运", "好运有点沉，得借你的掌力。", "愿你推开的每一扇门，都有好事。"),
              Route("好梦", "好梦很轻，莫让山风吹跑了。", "今夜让山间的云，替你铺一张床。"),
              Route("", "那就送你一朵崂山的云吧。", "有空来崂山，看一朵云慢慢走。")),
             "push", "向前推掌，停住三秒", "伸出手掌，向前一推，定！",
             "哎？穿过来的，怎么是贫道的午饭？", "再来！这回，崂山云签穿过来啦！", "穿墙",
             "相逢是缘，合个影吧。愿意入镜的，在脸边比个耶，停三秒。",
             "山门常开，咱们后会有期。",
             "两位有缘人，来得正好。今日上崂山，想许个什么愿？",
             "三位都来了，贫道就不打盹了。有什么心愿，说来听听？",
             "我想明天考试有好运。", "住在崂山海边一块晒阳石上的海豹道士，自称贫道，爱打盹，幽默温和，用云签祝福，不预言命运"),
    Resident("wind", "五月的风", "五四广场", "五月风笺",
             "我从五四广场吹过来啦。今天，想让我带你去哪儿？",
             (Route("大海", "好呀，带上浪花，往海边去！", "顺着这一阵风，去见那片海。"),
              Route("老城", "跟紧我，咱们飞过红屋顶！", "让风替你收藏，老城的橘色日落。"),
              Route("", "跟我绕着青岛飞一圈吧！", "把这阵风，留给下一次出发。")),
             "wave", "左右挥手，再张手停三秒", "朝我挥挥手，再把手掌停在风里。",
             "起风啦！看，整座城都亮了！", "把青岛的晚霞，折进这张五月风笺，送给你。", "追风",
             "想和风合影吗？想一起拍的，都在脸边比个耶，保持三秒。",
             "记得来五四广场，我一吹风，你就认得我啦。",
             "两位，抓稳啦！今天想坐着风，去青岛的哪儿？",
             "三位旅客，五月的风要出发啦。你们想去哪儿？",
             "我想去老城逛逛。", "五四广场上红色的五月的风，轻快俏皮，用海风、浪花、红屋顶回应游客"),
)
BY_KEY = {r.key: r for r in RESIDENTS}
MODELS = {"brewer": "啤酒小人", "gull": "海鸥阿白", "taoist": "海豹道士", "wind": "五月的风"}


@dataclass(frozen=True)
class Ticket:
    code: str
    resident: str
    gift: str
    note: str
    entry: str
    response: str
    choice: str
    issued: str
    delivery: str = "digital_only"


class Visit:
    def __init__(self, resident: Resident | None = None):
        self.resident = resident
        self.entry: str | None = None
        self.ticket: Ticket | None = None
        self.answer: int | None = None
        self.party = 0
        self.photo_done = False
        self.camera_declined = False
        self.dialogue = None
        self.motion = None

    def knock(self, source: str) -> Resident:
        if source not in {"microphone", "touch", "demo"}:
            raise ValueError("Unknown knock source")
        if self.entry is None:
            self.entry = source
            self.resident = self.resident or secrets.choice(RESIDENTS)
        return self.resident

    def choose(self, index: int) -> int:
        if self.entry is None or type(index) is not int or not 0 <= index <= 2:
            raise ValueError("Unknown choice")
        if self.answer is None:
            self.answer = index
        return self.answer

    def finish(self, response: str) -> Ticket:
        if self.entry is None:
            raise RuntimeError("Knock before collecting a ticket")
        if response not in {"hand", "skip", "touch", "demo"}:
            raise ValueError("Unknown response")
        if self.ticket is None:
            r = self.resident
            route = r.routes[self.choose(2)]
            self.ticket = Ticket("QD-" + secrets.token_hex(5).upper(), r.name, r.gift,
                                 route.note, self.entry, response, route.label, date.today().isoformat())
        return self.ticket
