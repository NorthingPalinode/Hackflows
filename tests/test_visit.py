"""Script integrity, voice turns, privacy, and shared 1–3 person geometry."""
import re
from pathlib import Path
import unittest
from unittest.mock import Mock

from knock.__main__ import Signal
from knock.dialogue import acknowledgement, answer_round, clean, in_context
from knock.encounter import note_index
from knock.numbers import extract_number
from knock.party import Booth, attendance, hands_to_faces, split_party
from knock.script import BRANCHES, PERSONAS, RING, SCRIPTS


def faces(n):
    return [(.5+(i-(n-1)/2)*.235,.42,.119,.188) for i in range(n)]


def nearby(group):
    return [(x+.061,y+.04) for x,y,w,h in group]


class GroupTests(unittest.TestCase):
    def test_tracking_misses_bystanders_and_detached_signs(self):
        booth=Booth()
        group=faces(1)
        outer=(.04,.4,.052,.086)
        for i in range(30):
            booth.feed(group+[outer],nearby(group),i/10)
        self.assertNotEqual(booth.feed(group+[outer],[],3.),"live")
        self.assertNotEqual(booth.feed(group+[outer],nearby(group),3.1),"live")
        self.assertEqual(booth.feed(group+[outer],nearby(group),3.23),"live")
        self.assertEqual(len(booth.background),1)
        self.assertNotEqual(booth.feed(group,[],3.3),"live")
        self.assertIsNone(booth.approved)
        for i in range(30):
            booth.feed(group,nearby(group),4+i/10)
        booth.feed(group,[],7.0)
        self.assertNotEqual(booth.feed(group,nearby(group),7.23),"live")
        self.assertEqual(booth.progress,(0,))
        self.assertNotEqual(booth.feed(group,nearby(group),10.23),"live")

    def test_malformed_approval_never_releases_a_frame(self):
        signal=Signal("booth")
        for checks in ([],[100,100,100,100],[101],["100"],[True],[100,-1],None):
            signal.pose({"marker":"live","checks":checks,"jpeg":"/9j/test"})
            self.assertNotIn("jpeg",signal.hints())

    def test_only_an_unambiguous_local_colour_can_change_a_greeting(self):
        from knock.sensors import accent_colour, arrival_summary
        one=faces(1)
        blue=lambda x,y:(17,80,212) if .43<x<.57 else (125,125,125)
        self.assertEqual(accent_colour(one,blue),"blue")
        self.assertEqual(accent_colour(one,lambda x,y:(17,80,212)),"")
        self.assertEqual(accent_colour(one,lambda x,y:(210,164,124)),"")
        self.assertEqual(accent_colour(one+[(.03,.4,.04,.06)],blue),"")
        self.assertEqual(accent_colour(faces(2),blue),"")
        self.assertEqual(arrival_summary([one]*10,["blue"]*7+["red"]*3)["cue"],"")
        self.assertEqual(arrival_summary([one]*10,["blue"]*8+[""]*2)["cue"],"blue")
        self.assertEqual(arrival_summary([faces(2)]*10,["red"]*10)["cue"],"")

    def test_one_two_three_and_crowd(self):
        other=(.061,.35,.052,.084)
        for count in (1,2,3):
            people=faces(count)
            self.assertEqual(attendance([people]*6+[[]]*2),count)
            self.assertEqual(split_party(people+[other]),(people,[other]))
            self.assertEqual(hands_to_faces(people,nearby(people)),set(range(count)))
            self.assertEqual(Booth().feed(people,[],.0),"ready")
        self.assertEqual(Booth().feed([other],[(.13,.34)],.1),"center")
        self.assertEqual(Booth().feed(faces(4),nearby(faces(4)),.1),"crowd")
        self.assertEqual(attendance([faces(4)]*10),0)

    def test_peace_sign_cannot_confirm_two_people(self):
        two=faces(2)
        yes=nearby(two)
        booth=Booth()
        for x in range(40):
            self.assertNotEqual(booth.feed(two,yes[:1]*2,x/10),"live")
        self.assertEqual(booth.progress,(100,0))
        self.assertEqual(hands_to_faces(two,[(.5,.42)]),set())
        for x in range(40,70):
            self.assertNotEqual(booth.feed(two,yes[1:],x/10),"live")
        self.assertEqual(booth.feed(two,yes[1:],7.),"live")

    def test_explicit_three_seconds_and_entry_reset(self):
        booth=Booth()
        three=faces(3)
        signs=nearby(three)
        for i in range(30):
            self.assertEqual(booth.feed(three,signs,i/10),"consenting")
        self.assertEqual(booth.feed(three,signs,3.),"live")
        self.assertEqual(booth.feed(three,[],3.1),"live")
        self.assertNotEqual(booth.feed(three+[(.02,.2,.05,.09)],[],3.2),"live")
        self.assertIsNone(booth.approved)
        self.assertEqual(booth.progress,(0,0,0))
        self.assertNotEqual(booth.feed(faces(1),[],3.3),"live")

    def test_wave_goodbye_and_timeouts(self):
        booth=Booth()
        one=faces(1)
        for i in range(100):
            yes=nearby(one) if i%10<6 else []
            self.assertNotEqual(booth.feed(one,yes,i/10),"live")
        self.assertEqual(booth.feed(one,[],28.),"timeout")
        booth=Booth()
        for i in range(250):
            booth.feed(one,[],i/10)
        for i in range(250,280):
            self.assertNotEqual(booth.feed(one,nearby(one),i/10),"live")
        self.assertEqual(booth.feed(one,nearby(one),28.),"live")

    def test_unauthorized_and_stale_images_do_not_reach_page(self):
        jpg="/9j/invalidtest"
        for op in ["talk","party","gesture","listen"]:
            signal=Signal(op)
            signal.pose({"marker":"live","checks":[100],"jpeg":jpg})
            self.assertNotIn("jpeg",signal.hints())
        signal=Signal("booth")
        signal.pose({"marker":"live","checks":[100,95],"jpeg":jpg})
        self.assertNotIn("jpeg",signal.hints())
        signal.pose({"marker":"live","checks":[100,100],"jpeg":jpg})
        packet=signal.hints()
        self.assertEqual(packet["jpeg"],jpg)
        self.assertNotIn("jpeg",signal.hints(str(packet["serial"])))
        signal.last_update-=1
        self.assertEqual(signal.hints()["marker"],"paused")
        signal.set()
        self.assertIsNone(signal.latest)
        self.assertEqual(signal.hints(),{"marker":""})

    def test_missing_display_shutdown(self):
        for op in ["listen","party","talk","booth","gesture"]:
            signal=Signal(op)
            signal.refresh-=6
            self.assertTrue(signal.is_set())
            self.assertEqual(signal.hints(),{"marker":""})


class ScriptTests(unittest.TestCase):
    def test_all_lines_and_rehearsal_match_resident_tables_exactly(self):
        root = Path(__file__).resolve().parents[1] / "design/residents"
        for key, script in SCRIPTS.items():
            with self.subTest(key=key):
                doc = (root/f"{key}.md").read_text("utf8")
                rows = [[c.strip() for c in row.strip("|").split("|")]
                        for row in doc.splitlines() if row.startswith("| ")]
                lines = {}
                for row in rows:
                    # Ignore the two-column branching rules that repeat an earlier ID.
                    match = re.match(r"`([^`]+)`", row[0])
                    if match and (len(row) == 2 or match[1].startswith("talk_")):
                        lines.setdefault(match[1], row[-1])
                self.assertEqual(script["lines"], lines)
                self.assertEqual(script["prompt"], next(r[1] for r in rows if r[0] == "屏幕提示"))
                self.assertEqual(PERSONAS[key], re.search(r"^> (.+)$", doc, re.M)[1])
                examples = [r for r in rows if re.fullmatch("r[123]", r[0])]
                self.assertEqual([[r["id"], r["demo"], r.get("demoReply", "—")]
                                  for r in script["rounds"]], examples)
                self.assertEqual(len(examples), 3)
                for item in script["rounds"]:
                    self.assertEqual(item["ask"], lines[item["id"]+".ask"])
                    self.assertEqual(len(item["choices"]), 2)
                self.assertEqual(len([name for name in lines if name.startswith("ack.")]), 6)
                for other in set(RING) - {key}:
                    self.assertIn("from."+other, lines)
                    self.assertIn("refer."+other, lines)

    def test_stamp_content_matches_guide_and_all_three_notes(self):
        for key, icon in zip(RING, ("pavilion", "spiral", "peak", "mug")):
            script = SCRIPTS[key]
            stamp = script["stamp"]
            doc = (Path(__file__).resolve().parents[1]/"design/residents"/f"{key}.md").read_text("utf8")
            fields = dict(re.findall(r"^\| ([^|]+?) \| ([^|]+?) \|$", doc, re.M))
            self.assertEqual(stamp["gift"], re.search(r"^## 5\. 纪念票：(.+)$", doc, re.M)[1])
            self.assertEqual(stamp["icon"], icon)
            self.assertEqual(stamp["ring"], script["place"] + " · " + fields["印章"])
            self.assertEqual(stamp["where"], fields["去处"])
            self.assertEqual(stamp["how"], fields["交通"])
            for field in ("when", "tip", "walk"):
                self.assertTrue(stamp[field])
                self.assertIn(stamp[field], fields["小贴士"])
            notes = next(v for k, v in fields.items() if k.startswith("寄语"))
            self.assertEqual(stamp["notes"], [part.split("：")[1] for part in notes.split("／")])

    def test_card_set_and_fields(self):
        expected = {f"{key}-{n}" for key in RING for n in (1, 2, 3)} | {"wind-3h"}
        cards = {cid: card for script in SCRIPTS.values() for cid, card in script["cards"].items()}
        self.assertEqual(set(cards), expected)
        for cid, card in cards.items():
            with self.subTest(card=cid):
                for field in ("kicker", "big", "unit", "title", "body", "source"):
                    self.assertTrue(card[field].strip())
                self.assertLessEqual(len(card["body"]), 60)
                self.assertTrue(card["kicker"].endswith(cid.split("-")[1][0]+"/3"))
                self.assertEqual(card["art"], f"/art/v7/cards/{cid}.webp")
        self.assertIn("1906", cards["brewer-2"]["body"])
        self.assertEqual(cards["taoist-3"]["big"], "1132.7")

    def test_every_demo_takes_all_three_paths_without_calling_model(self):
        for key, script in SCRIPTS.items():
            chat = Mock()
            paths = []
            for i, item in enumerate(script["rounds"]):
                result = answer_round(key, i, [item["demo"]], demo=True, chat=chat)
                paths.append(result["path"])
                self.assertIn(result["card"], script["cards"])
                if result["path"] == "free":
                    self.assertEqual(result["reply"], {"id": None, "text": item["demoReply"]})
                    self.assertLessEqual(len(item["demoReply"]), 22)
                else:
                    self.assertIn(result["reply"]["id"], script["lines"])
                for fact in result["facts"]:
                    self.assertEqual(fact["text"], script["lines"][fact["id"]])
            self.assertCountEqual(paths, ["branch", "free", "quiz"])
            chat.answer.assert_not_called()


class DialogueTests(unittest.TestCase):
    def test_all_authored_keyword_branches_still_reachable(self):
        for key, rounds in BRANCHES.items():
            for i, rules in enumerate(rounds):
                for name, pattern in rules.items():
                    with self.subTest(key=key, name=name):
                        result = answer_round(key, i, [pattern.split("|")[0]])
                        self.assertEqual(result["reply"], {"id": name, "text": SCRIPTS[key]["lines"][name]})

    def test_silence_and_skip_always_go_straight_to_fixed_knowledge(self):
        chat = Mock()
        for key, script in SCRIPTS.items():
            for i, item in enumerate(script["rounds"]):
                for heard in ([], ["嗯嗯"], ["请跳过吧"], ["跳过"], ["我不想回答"]):
                    result = answer_round(key, i, heard, chat=chat)
                    self.assertEqual(result["path"], "silent")
                    self.assertEqual(result["reply"], {"id": None, "text": ""})
                    self.assertIsNone(result["verdict"])
                    self.assertEqual(result["card"], item["card"])
                    self.assertTrue(result["facts"])
                    for fact in result["facts"]:
                        self.assertEqual(fact["text"], script["lines"][fact["id"]])
        chat.answer.assert_not_called()

    def test_gull_and_wind_text_riddles(self):
        for key, text, verdict, name in (
                ("gull", "琴岛", "right", "r2.right"), ("gull", "山是青色的", "near", "r2.near"),
                ("gull", "猜不出", None, None), ("wind", "1919", "right", "r2.right"),
                ("wind", "五四运动", "right", "r2.right"), ("wind", "夕阳", None, "r2.guess")):
            result = answer_round(key, 1, [text])
            self.assertEqual((result["path"], result["verdict"], result["reply"]["id"]), ("quiz", verdict, name))
            self.assertEqual([f["id"] for f in result["facts"]], ["r2.fact", "r2.fact2"])

    def test_numeric_riddles_include_both_endpoints_and_no_guess(self):
        for key, i, cases in (
                ("brewer", 1, [("109岁", "low"), ("一百一十", "close"), ("一百二十年", "close"),
                               ("１４０岁", "close"), ("141", "high"), ("猜不到", None)]),
                ("taoist", 2, [("九百九十九", "low"), ("1000米", "close"), ("一千一百多", "close"),
                               ("1132.7米", "close"), ("一千三", "close"), ("1300.1米", "high"),
                               ("我第一次来", None)])):
            for text, verdict in cases:
                with self.subTest(text=text):
                    result = answer_round(key, i, [text])
                    self.assertEqual((result["path"], result["verdict"]), ("quiz", verdict))
                    self.assertEqual(result["reply"]["id"], f"r{i+1}.{verdict}" if verdict else None)
                    self.assertEqual([f["id"] for f in result["facts"]], [f"r{i+1}.fact", f"r{i+1}.fact2"])

    def test_number_context_and_corrections(self):
        for text, question, expected in (
                ("一千一百三十二点七米", "height", 1132.7), ("一千零二米", "height", 1002),
                ("一百二", "age", 120), ("一二〇岁", "age", 120), ("两千米", "height", 2000),
                ("1,100多米", "height", 1100), ("三十岁，猜一千米", "height", 1000),
                ("1903年建的，大概120岁", "age", 120), ("试一试，八百米，不对一千一", "height", 1100),
                ("我想一想，第一回", "age", None), ("坐3号线", "height", None),
                ("八九百米", "height", 800), ("一千一二百米", "height", 1100),
                ("五六十年", "age", 50), ("一两百年", "age", 100)):
            self.assertEqual(extract_number(text, question), expected, text)

    def test_everyday_camera_and_photo_refusals(self):
        from knock.dialogue import opt_out
        for text, intent in (("关摄像头", "no_camera"), ("关一下摄像头", "no_camera"), ("把镜头关了", "no_camera"),
                             ("不要开摄像头", "no_camera"), ("不想被拍", "no_photo"), ("不要照片", "no_photo"),
                             ("不想照", "no_photo"), ("我们不拍照", "no_photo"), ("合影就算了", "no_photo"),
                             ("我想带照顾我的妈妈去", ""), ("我想带油条", "")):
            with self.subTest(text=text):
                self.assertEqual(opt_out(text), intent)

    def test_one_skip_keeps_friends_answers(self):
        result = answer_round("gull", 0, ["跳过", "海鲜"])
        self.assertEqual(result["reply"]["id"], "talk_seafood")
        self.assertEqual(answer_round("gull", 0, ["下一题"])["path"], "silent")

    def test_conditional_facts_and_alternative_card(self):
        for key, i, words, reply, facts, card in (
                ("gull", 0, "油条", "talk_food", [], "gull-1"),
                ("gull", 0, "我不想带油条", "talk_nothing", ["r1.fact"], "gull-1"),
                ("taoist", 0, "会不会发财", None, ["r1.fact", "r1.fact2"], "taoist-1"),
                ("taoist", 1, "学过", "r2.yes", ["r2.moral"], "taoist-2"),
                ("taoist", 1, "没听过", "r2.no", ["r2.fact", "r2.fact2", "r2.moral"], "taoist-2"),
                ("wind", 2, "海边", "r3.sea", ["r3.fact.sea"], "wind-3"),
                ("wind", 2, "红瓦", "r3.house", ["r3.fact.house"], "wind-3h"),
                ("wind", 2, "都想看", None, ["r3.fact.sea", "r3.fact.house"], "wind-3")):
            result = answer_round(key, i, [words])
            self.assertEqual((result["reply"]["id"], result["card"]), (reply, card))
            self.assertEqual([f["id"] for f in result["facts"]], facts)

    def test_group_safety_and_refusals_take_priority(self):
        chat = Mock()
        for key in RING:
            for i in range(3):
                for phrase in ("不拍", "别让我入镜", "不想合照", "拍照就算了", "跳过合影", "不拍照我的手机是123456"):
                    self.assertEqual(answer_round(key, i, ["跳过", phrase], chat=chat),
                                     {"event": "declined", "noCamera": False})
                for phrase in ("关掉摄像头", "不想开摄像头", "把相机关了", "关闭镜头", "镜头关掉"):
                    self.assertEqual(answer_round(key, i, ["不拍照", phrase], chat=chat),
                                     {"event": "declined", "noCamera": True})
        for i in range(3):
            result = answer_round("brewer", i, ["我敬朋友", "我未成年"], chat=chat)
            self.assertEqual(result["reply"]["id"], "talk_alcohol")
        chat.answer.assert_not_called()

    def test_different_answers_use_group_line(self):
        for key in RING:
            result = answer_round(key, 2 if key == "brewer" else 0, ["苹果", "空手"])
            self.assertEqual(result["reply"]["id"], "talk_group")

    def test_clean_and_homophones_preserve_only_public_words(self):
        for word in ("我的手机号是123456", "１２３４５６", "密码是五次", "一二三四五六", "嗯嗯", ""):
            self.assertEqual(clean(word), "")
        self.assertEqual(clean("<|zh|>我猜，１１３２.７米！"), "我猜1132点7米")
        self.assertEqual(in_context("brewer", "我想尽那位貌雨修车的师傅"), "我想敬那位冒雨修车的师傅")
        self.assertEqual(in_context("wind", "战桥小屿山54广场"), "栈桥小鱼山五四广场")
        self.assertEqual(in_context("taoist", "一座小屿山"), "一座小屿山")

    def test_pool_by_emotion_and_note_by_answer(self):
        for key in RING:
            for text, mood in (("开心", "happy"), ("为什么", "question"), ("累了", "sad"),
                               ("听不懂", "unclear"), ("豆沙包", "other")):
                reply = acknowledgement(key, text)
                self.assertTrue(reply["id"].startswith(f"ack.{mood}."))
                self.assertEqual(reply["text"], SCRIPTS[key]["lines"][reply["id"]])
        for key, candidates in {
                "gull": [("talk_fruit", ""), ("talk_nothing", ""), (None, "")],
                "wind": [("r3.sea", ""), ("r3.house", ""), (None, "")],
                "taoist": [("talk_work", ""), ("talk_joy", ""), ("talk_love", "")],
                "brewer": [(None, "敬自己"), (None, "朋友"), ("talk_love", "女朋友")],
        }.items():
            self.assertEqual([note_index(key, *c) for c in candidates], [0, 1, 2])
