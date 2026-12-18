"""Privacy, time limits, speaker turns, and the shared 1–3 person geometry."""
import base64
import hashlib
import json
from pathlib import Path
import threading
import time
import unittest
import uuid
import wave

from knock.__main__ import Signal, Station
from knock.dialogue import ASR, Conversation, VOICE_FILES, branch, clean, RATE
from knock.lines import cast_reply
from knock.party import Booth, attendance, hands_to_faces, split_party
from knock.story import BY_KEY, RESIDENTS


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


class DialogueTests(unittest.TestCase):
    def test_voice_files_match_script(self):
        from tools.cast import lines, fingerprint, DEST
        manifest=json.loads((DEST/"cast.json").read_text("utf8"))
        self.assertEqual(len(manifest["lines"]),len(list(lines())))
        self.assertEqual(len(set(voice for _,voice,_ in lines())),4)
        for name,voice,text in lines():
            clip=DEST/(name+".wav")
            record=manifest["lines"][name]
            self.assertEqual(record["script"],fingerprint(voice,text))
            self.assertEqual(record["wave"],hashlib.sha256(clip.read_bytes()).hexdigest())
            with wave.open(str(clip)) as audio:
                self.assertLess(audio.getnframes()/audio.getframerate(),18)
                self.assertGreater(audio.getnframes()/audio.getframerate(),.5)
                self.assertEqual(len(audio.readframes(audio.getnframes())),audio.getnframes()*2)

    def test_colour_lines_exist_and_the_cue_is_not_kept(self):
        from knock.__main__ import ASSETS
        from knock.lines import GREETINGS
        manifest=json.loads((Path(__file__).resolve().parents[1]/"web/voices/greetings.json").read_text("utf8"))
        for key,lines in GREETINGS.items():
            for colour,text in lines.items():
                name=key+"-hello_"+colour
                audio=ASSETS["/voices/"+name+".wav"]
                self.assertEqual(manifest[name]["text"],text)
                self.assertEqual(manifest[name]["wave"],hashlib.sha256(audio.read_bytes()).hexdigest())
        class Arrival:
            ready=True
            def sense(self,action,stop):
                return {"event":"group","count":1,"cue":"blue"}
        session=Station(Arrival(),"board")
        visit=str(uuid.uuid4())
        key=session.act("tap",visit)["resident"]
        greeting=session.act("party",visit)
        self.assertEqual(greeting["line"],GREETINGS[key]["blue"])
        self.assertEqual(greeting["field"],"hello_blue")
        self.assertNotIn("hello_blue",str(session.status()))
        self.assertNotIn("blue",vars(session.visits[visit]).values())

    def test_personal_style_and_no_answer(self):
        samples={"taoist":"希望我明天能通过考试","brewer":"我想敬我的好队友",
                 "gull":"我想带几个烤地瓜去野餐","wind":"我想去看海边的日出"}
        engine=Conversation()
        try:
            for key,words in samples.items():
                r=BY_KEY[key]
                result=engine.reply(r,[words],1,Signal())
                self.assertEqual(result["engine"],"cast")
                self.assertTrue(result["field"].startswith("talk_"))
                self.assertIn(result["field"],r.lines())
                self.assertEqual(engine.reply(r,["跳过"],1,Signal())["event"],"timeout")
                self.assertEqual(engine.reply(r,[],3,Signal())["event"],"timeout")
                self.assertIsNone(cast_reply(r,["不要","换一个"]))
            self.assertEqual(branch(BY_KEY["gull"],["面包","油条"]),2)
        finally:
            engine.close()

    def test_specific_stories_are_not_overridden_by_keywords(self):
        r=BY_KEY["brewer"]
        self.assertIsNone(cast_reply(r,["我想把这杯敬给帮我修好相机的师傅"]))
        self.assertEqual(cast_reply(r,["我想敬我的老师"]),"talk_teacher")
        self.assertIsNone(cast_reply(BY_KEY["wind"],["我想去崂山还有五四广场"]))
        self.assertEqual(branch(BY_KEY["gull"],["我不想吃面包"]),2)
        engine=Conversation()
        try:
            for phrase in ["跳过","跳过吧","请跳过一下","我不想回答"]:
                self.assertEqual(engine.reply(r,[phrase],1,Signal())["event"],"timeout")
        finally:
            engine.close()

    def test_city_homophones_are_role_aware(self):
        from knock.dialogue import in_context
        brew=BY_KEY["brewer"]
        self.assertEqual(in_context(brew,"我想尽那位貌雨修车的师傅"),"我想敬那位冒雨修车的师傅")
        self.assertEqual(in_context(brew,"我想尽快回家"),"我想尽快回家")
        self.assertEqual(in_context(BY_KEY["wind"],"从战桥到小屿山再去54广场"),"从栈桥到小鱼山再去五四广场")
        self.assertEqual(in_context(BY_KEY["taoist"],"我想要一座小屿山"),"我想要一座小屿山")

    def test_group_refusals_and_short_commands(self):
        engine=Conversation()
        try:
            person=BY_KEY["gull"]
            for phrase in ["不拍","别让我入镜","不想合照","拍照就算了","跳过合影","我不拍我的电话是123456"]:
                answer=engine.reply(person,["一起去看海",phrase,"我带饼干"],3,Signal())
                self.assertEqual(answer,{"event":"declined","noCamera":False},phrase)
            for phrase in ["不想开摄像头","把相机关了","关闭镜头","镜头关掉"]:
                answer=engine.reply(person,["不拍照",phrase],2,Signal())
                self.assertEqual(answer,{"event":"declined","noCamera":True},phrase)
            self.assertEqual(engine.reply(person,["不想带面包"],1,Signal())["field"],"talk_nothing")
        finally:
            engine.close()

    def test_warming_model_does_not_hold_up_the_visitor(self):
        from knock.local_chat import LocalChat
        model=LocalChat()
        acquired=threading.Event()
        release=threading.Event()
        def loading():
            with model.lock:
                acquired.set()
                release.wait(3)
        worker=threading.Thread(target=loading)
        worker.start()
        try:
            self.assertTrue(acquired.wait(2))
            start=time.monotonic()
            self.assertEqual(model.answer(BY_KEY["gull"],["带一小包松子"],1),"")
            self.assertLess(time.monotonic()-start,.5)
        finally:
            release.set()
            worker.join(2)
            model.close()

    def test_dialogue_keeps_distinct_answers_and_has_no_sample_guests(self):
        from knock.local_chat import shared_line,prompt_for
        for key,topics in (("brewer",("老师","队友","自己")),("wind",("看日出","小鱼山","奥帆中心")),
                           ("gull",("苹果","面包")),("taoist",("健康","旅游","上岸"))):
            answer=shared_line(key,topics)
            for topic in topics:
                self.assertIn(topic,answer)
        self.assertEqual(shared_line("taoist",["想找个工作","不想去旅游"]),"")
        self.assertEqual(shared_line("gull",["苹果","去打网球"]),"")
        prompt=prompt_for(BY_KEY["gull"],["今天去看海"],1)
        self.assertEqual([m["content"] for m in prompt if m["role"]=="user"],["今天去看海"])
        self.assertNotIn("草莓",str(prompt))

    def test_no_return_of_personal_data(self):
        for text in ["我的手机号是12345678901","我的密码是五次","嗯嗯","我家住址和身份证",""]:
            self.assertEqual(clean(text),"")
        self.assertEqual(clean("<|zh|>我想去大海。"),"我想去大海")

    def test_declining_preview_blocks_camera_even_on_retry(self):
        class Refusal:
            ready=True
            def sense(self,action,stop):
                if action!="talk":
                    raise AssertionError("Unexpected camera use")
                return {"event":"declined","noCamera":True}
        key=str(uuid.uuid4())
        station=Station(Refusal(),"board")
        station.act("tap",key)
        self.assertTrue(station.act("talk",key)["noCamera"])
        for op in ("booth","gesture","party"):
            self.assertEqual(station.act(op,key)["event"],"consent_required")
        self.assertEqual(station.act("skip",key)["event"],"ticket")
        engine=Conversation()
        try:
            self.assertEqual(engine.reply(RESIDENTS[0],["不用拍照"],1,Signal()),{"event":"declined","noCamera":False})
            self.assertTrue(engine.reply(RESIDENTS[0],["关掉摄像头"],1,Signal())["noCamera"])
        finally:engine.close()

    def test_image_stream_restricted_to_its_visit(self):
        arrived=threading.Event()
        class Sensor:
            ready=True
            def sense(self,action,stop):
                if action=="booth":
                    stop.pose({"marker":"live","checks":[100],"jpeg":"/9j/placeholder"})
                    arrived.set()
                    stop.wait(1.8)
                return {"event":"timeout"}
        station=Station(Sensor(),"board")
        visit=str(uuid.uuid4())
        station.act("tap",visit)
        station.act("choose",visit,index=2)
        task=threading.Thread(target=station.act,args=("booth",visit))
        task.start()
        self.assertTrue(arrived.wait(1))
        self.assertIn("jpeg",station.feedback(visit))
        self.assertNotIn("jpeg",station.feedback(str(uuid.uuid4())))
        self.assertNotIn("placeholder",json.dumps(station.status()))
        station.act("cancel",visit)
        task.join(2)
        self.assertNotIn("jpeg",station.feedback(visit))
        self.assertNotIn("placeholder",repr(vars(station.visits[visit])))


@unittest.skipUnless((ASR/"model.int8.onnx").is_file() and all(p.is_file() for p in VOICE_FILES),"Optional speech models")
class AudioTests(unittest.TestCase):
    def test_tiny_trailing_burst_is_not_a_second_syllable(self):
        from knock.dialogue import release_tail
        import numpy as np
        base=np.ones(24000,dtype=np.float32)*.1
        tail=np.concatenate([base,np.zeros(1200),np.ones(1300)*.15])
        self.assertEqual(len(release_tail(tail,24000)),25200)
        longer=np.concatenate([base,np.zeros(1600),np.ones(3600)*.2])
        self.assertEqual(len(release_tail(longer,24000)),len(longer))

    def test_live_reply_voice_is_conditioned_only_on_the_character(self):
        import io
        import numpy as np
        engine=Conversation()
        try:
            for resident in RESIDENTS:
                text,reference,rate,speed=engine.reference(resident.key)
                self.assertIn(text,resident.lines().values())
                self.assertEqual(rate,24000)
                self.assertGreater(len(reference),rate)
                signal=Signal("talk")
                # No browser is polling the test harness while the CPU renders PCM.
                signal.refresh=time.monotonic()+40
                result=engine.reply(resident,[{"wind":"栈桥","brewer":"老师","taoist":"好梦","gull":"苹果"}[resident.key],
                    {"wind":"崂山","brewer":"队友","taoist":"健康","gull":"西瓜"}[resident.key]],2,signal)
                self.assertEqual(result["engine"],"local")
                with wave.open(io.BytesIO(base64.b64decode(result["wave"]))) as stream:
                    x=np.frombuffer(stream.readframes(stream.getnframes()),"<i2")
                    self.assertTrue(1 < len(x)/stream.getframerate() < 16)
                    self.assertTrue(1000 < np.abs(x).max() < 32000)
        finally:
            engine.close()

    def test_real_vad_late_speaker_group_and_silence(self):
        import numpy as np
        engine=Conversation()
        def clip(name):
            p=Path(__file__).resolve().parents[1]/"web/voices"/(name+".wav")
            with wave.open(str(p)) as w:
                x=np.frombuffer(w.readframes(w.getnframes()),"<i2")
                return np.interp(np.arange(0,len(x),w.getframerate()/RATE),np.arange(len(x)),x).astype("<i2").tobytes()
        def hear(n,pcm):
            v=engine.listen(n)
            signal=Signal("talk")
            for i in range(0,len(pcm),2048):
                if v.feed(pcm[i:i+2048],signal.report):break
            return v.finish(signal)
        try:
            silence=bytes(24*RATE*2)
            self.assertEqual(hear(1,silence),[])
            words=hear(1,bytes(21*RATE*2)+clip("taoist-trio")+silence)
            self.assertTrue(words)
            self.assertIn("心愿",words[0])
            words=hear(3,bytes(RATE)+bytes(36000).join(clip(n) for n in
                ("brewer-reply0","wind-reply0","gull-reply0"))+silence)
            self.assertEqual(len(words),3)
        finally:
            engine.close()
