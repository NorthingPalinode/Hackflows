"""Continuous preview and camera-driven topics. No camera, network TTS or real people."""
import base64
import io
from pathlib import Path
import time
import unittest
import uuid
from unittest.mock import patch

from knock.__main__ import Station, Signal, Busy, WEB
from knock.preview import Preview
from knock.dialogue import Conversation
from knock.encounter import select_question
from knock.story import RESIDENTS, BY_KEY
from knock.lines import GREETINGS
from knock.local_chat import prompt_for
from knock.live_worker import VisualTurn
from knock.eleven import body, synthesize
import test_browser


class StreamDevice:
    ready=True
    def __init__(self):
        from PIL import Image, ImageDraw
        self.frames=[]
        with Image.open(WEB/"scenes/rehearsal.png") as im:
            for red in [32,208]:
                plate=im.convert("RGB").resize((640,480))
                ImageDraw.Draw(plate).rectangle((12,12,45,45),fill=(red,92,54))
                buf=io.BytesIO()
                plate.save(buf,"JPEG")
                self.frames.append(base64.b64encode(buf.getvalue()).decode())
        self.stopped=False
        self.admit=False
        self.enter=False
        self.break_view=False
        self.decline=False
        self.counter=0
        self.count=3

    def stream(self,session):
        seq=-1
        while session.alive():
            number,op=session.command()
            if seq!=number:
                seq=number
                start=time.monotonic()
            self.counter+=1
            t=time.monotonic()-start
            pkt={"seq":seq,"jpeg":self.frames[self.counter%2]}
            if op=="listen":
                pkt["marker"]="ready"
                if self.enter:pkt["result"]={"event":"double_knock"}
            if op=="party":
                pkt["result"]={"event":"group","count":self.count,"pose":"wave"}
            if op=="talk":
                pkt["marker"]="speaking"
                if t>.8:
                    pkt["result"]=({"event":"declined","noCamera":True} if self.decline else
                        {"event":"answered","line":"听见啦，送你一朵云。","parts":self.count,"index":2,"engine":"local"})
            if op=="booth":
                pkt.update(marker="live" if self.admit else "consenting",checks=[100]*(self.count-1)+[100 if self.admit else 35])
            if op in {"push","fist","palm","wave"}:
                pkt.update(marker="hold",checks=[45])
                if t>1.6:pkt["result"]={"event":"hand"}
            if not self.break_view:session.accept(pkt)
            time.sleep(.075)
        self.stopped=True


class PreviewTests(unittest.TestCase):
    def test_latest_frame_only_stale_seq_and_close(self):
        p=Preview(None,"abc")
        p.accept({"seq":0,"jpeg":"/9j/first"})
        p.accept({"seq":0,"jpeg":"/9j/last"})
        p.accept({"seq":7,"jpeg":"/9j/other"})
        self.assertEqual(p.view(None),dict(jpeg="/9j/last",serial=2))
        p.updated-=1
        self.assertEqual(p.view(None),{"waiting":True})
        p.close()
        self.assertTrue(p.view(None)["closed"])
        self.assertIsNone(p.frame)

    def test_one_visitor_only_and_opt_out(self):
        device=StreamDevice()
        app=Station(device,"board")
        key,other=str(uuid.uuid4()),str(uuid.uuid4())
        app.act("view",key)
        self.assertTrue(app.view(other)["closed"])
        self.assertRaises(Busy,app.act,"view",other)
        app.act("tap",key)
        device.decline=True
        self.assertTrue(app.act("talk",key)["noCamera"])
        self.assertTrue(app.view(key)["closed"])
        self.assertEqual(app.act("view",key)["event"],"unavailable")
        self.assertNotIn("jpeg",str(app.status()))

    def test_stable_pose_required_and_not_attributed_to_spectator(self):
        for total,extra,ok in [(4,False,False),(9,False,True),(12,True,False)]:
            t=VisualTurn("party")
            boxes=[(.5,.38,.15,.2)]+([(.05,.15,.06,.09)] if extra else [])
            pts=[(330,215)]*21
            with patch("knock.live_worker.principal_hand",return_value=pts),patch("knock.live_worker.hand_shape",side_effect=[("palm" if i<total else "",50) for i in range(12)]):
                for i in range(12):
                    data=t.update(boxes,[],[],"",640,480,i*.09)
            self.assertEqual(data["result"].get("pose")=="palm",ok)

    def test_camera_changes_question_and_reply_context(self):
        for r in RESIDENTS:
            field,line=select_question(r,1,{"pose":"wave","cue":"blue"})
            self.assertEqual(line,GREETINGS[r.key]["wave"])
            field2,line2=select_question(r,1,{"pose":"wave","cue":"blue"},field)
            self.assertNotEqual(line,line2)
            self.assertNotIn("blue",select_question(r,2,{"cue":"blue"})[0])
            self.assertEqual(select_question(r,3,{},'trio')[0],"hello_company")
            self.assertEqual(prompt_for(r,["海边"],1,line)[1]["content"],line)
        engine=Conversation()
        signal=Signal("talk")
        signal.question=GREETINGS["gull"]["peace"]
        try:
            with patch.object(engine.chat,"answer",return_value="咱们飞去崂山看海吧！") as answer:
                result=engine.reply(BY_KEY["gull"],["我想飞去崂山"],1,signal)
                self.assertEqual(answer.call_args.args[-1],signal.question)
                self.assertEqual(result["index"],2)
                self.assertNotIn("wave",result)
        finally:engine.close()

    def test_eleven_requests_have_no_guests_and_download_has_no_token(self):
        import json
        calls=[]
        class Mock:
            def open(self,req,timeout):
                calls.append(req)
                return io.BytesIO([b'{"data":{"task_id":"sample"}}',
                    b'{"data":{"status":"completed","outputs":[{"url":"https://cdn.invalid/sample"}]}}',
                    b'MP3'][len(calls)-1])
        with patch("knock.eleven.urllib.request.build_opener",return_value=Mock()),patch("knock.eleven.time.sleep"):
            self.assertEqual(synthesize("fake","wind","海风吹来啦"),b"MP3")
        self.assertEqual(json.loads(calls[0].data),body("wind","海风吹来啦"))
        self.assertEqual(json.loads(calls[0].data)["model"],"eleven_v4/text-to-speech")
        self.assertNotIn("Authorization",calls[-1].headers)


@unittest.skipIf(test_browser.sync_playwright is None,"Requires Edge")
class StreamBrowser(unittest.TestCase):
    base=test_browser.BrowserTests
    setUpClass=classmethod(base.setUpClass.__func__)
    tearDownClass=classmethod(base.tearDownClass.__func__)
    setUp,tearDown=base.setUp,base.tearDown
    observe,phase,start=base.observe,base.phase,base.start
    observe_selector,assert_untouched=base.observe_selector,base.assert_untouched
    def test_visible_before_agreement_and_expires_without_shutter(self):
        d=StreamDevice()
        self.server.station=Station(d,"board")
        self.start()
        self.observe_selector("#mini.receiving:not([hidden])")
        self.assertEqual(self.observe("document.getElementById('monitor').width"),640)
        d.enter=True
        self.phase("intro")
        self.assertTrue(self.observe("!document.getElementById('mini').hidden"))
        self.phase("invite",20000)
        self.observe_selector("#mirror:not([hidden]) #viewfinder[width='1600']")
        self.assertTrue(self.observe("document.getElementById('mini').hidden"))
        self.phase("offer")
        self.observe_selector("#checks>div:nth-child(3)")
        self.assertTrue(self.observe("!document.getElementById('mirror').hidden"))
        self.assertEqual(self.observe("getComputedStyle(document.getElementById('photoSave')).display"),"none")
        d.admit=True
        self.phase("pose")
        d.admit=False
        self.phase("offer")
        d.break_view=True
        self.observe_selector("#viewfinder[width='1']",3000)
        d.break_view=False
        self.observe_selector("#viewfinder[width='1600']",3000)
        self.assertNotIn("postcard",[p[0] for p in self.observe("window.phases")])
        self.assert_untouched()
        self.page.keyboard.press("F1")
        self.page.wait_for_timeout(300)
        self.assertTrue(d.stopped)
        self.assertTrue(self.observe("document.getElementById('mini').hidden"))
        self.assertEqual(self.observe("document.getElementById('monitor').width"),1)
