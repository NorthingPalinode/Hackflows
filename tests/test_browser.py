"""Real Edge, isolated loopback server, synthetic devices only. No personal recordings."""
import base64
import io
import json
import threading
import unittest
from http.server import ThreadingHTTPServer

from knock.__main__ import ASSETS, Handler, Station
from knock.story import BY_KEY

try:
    from playwright.sync_api import sync_playwright
    from PIL import Image
except ImportError:
    sync_playwright = None


class SimulatedPerson:
    ready = True

    def __init__(self, photo=False, broken=False):
        self.events = []
        self.consent = photo
        self.broken = broken
        self.cancellations = 0

    def sense(self, action, stop, labels=None):
        self.events.append(action)
        if action == "listen" and self.events.count("listen") > 1:
            if stop.wait(4):
                self.cancellations += 1
            return {"event": "cancelled"}
        if stop.wait(.25):
            self.cancellations += 1
            return {"event": "cancelled"}
        if action == "listen":
            return {"event": "double_knock"}
        if action=="party":
            return {"event":"group","count":3}
        if action=="talk":
            stop.report("ready")
            if stop.wait(.3):return {"event":"cancelled"}
            if self.broken:return {"event":"timeout"}
            return {"event":"answered","field":"reply1","index":1,"parts":3,"engine":"cast"}
        if action=="booth":
            if not self.consent:
                return {"event":"timeout"}
            for percent in (0,23,58,95):
                stop.pose({"marker":"consenting","checks":[100,100,percent]})
                if stop.wait(.16):return {"event":"cancelled"}
            for n in range(195):
                if stop.is_set():
                    self.cancellations+=1
                    return {"event":"cancelled"}
                im=Image.new("RGB",(640,480),(min(250,18+n),110,160))
                image=io.BytesIO()
                im.save(image,format="JPEG")
                stop.pose({"marker":"live","checks":[100]*3,"jpeg":base64.b64encode(image.getvalue()).decode("ascii")})
                stop.wait(.085)
            return {"event":"timeout"}
        stop.pose({"marker":"hold","checks":[80]})
        if stop.wait(.33):return {"event":"cancelled"}
        if self.broken:
            raise OSError("Simulated unplug")
        return {"event": "hand"}


@unittest.skipIf(sync_playwright is None, "Playwright or Pillow unavailable")
class BrowserTests(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        cls.server=ThreadingHTTPServer(("127.0.0.1",0), Handler)
        cls.thread=threading.Thread(target=cls.server.serve_forever,daemon=True)
        cls.thread.start()
        cls.playwright=sync_playwright().start()
        cls.browser=cls.playwright.chromium.launch(channel="msedge",args=[
            "--mute-audio","--enable-unsafe-swiftshader","--autoplay-policy=no-user-gesture-required",
            "--disable-background-networking"])
        cls.url=f"http://127.0.0.1:{cls.server.server_port}/"

    @classmethod
    def tearDownClass(cls):
        cls.browser.close()
        cls.playwright.stop()
        cls.server.shutdown()
        cls.server.server_close()
        cls.thread.join(2)

    def setUp(self):
        self.server.station=Station()
        self.page=self.browser.new_page(reduced_motion="reduce",viewport={"width":1280,"height":720})
        self.page.set_default_timeout(14000)
        self.errors=[]
        self.requests=[]
        self.page.on("pageerror",lambda exc:self.errors.append(str(exc)))
        self.page.on("request",lambda req:self.requests.append(req.url))
        self.page.add_init_script("""
          window.captures=0
          window.controls=[]
          for(const type of ['click','pointerdown','keydown','touchstart'])
            addEventListener(type,()=>window.controls.push(type),true)
          navigator.mediaDevices.getUserMedia=async()=>{window.captures++;throw Error('Unexpected media capture')}
          window.phases=[]
          document.addEventListener('DOMContentLoaded',()=>{
            new MutationObserver(()=>{
              window.phases.push([document.body.dataset.phase,document.body.dataset.key])
            }).observe(document.body,{attributes:true,attributeFilter:['data-phase']})
          })
        """)

    def observe(self,expression):
        # Playwright's page.evaluate sets Chromium's userGesture flag even on about:blank.
        # Read without granting activation, so a blocked autoplay is not silently unlocked.
        session=self.page.context.new_cdp_session(self.page)
        try:
            result=session.send("Runtime.evaluate",{"expression":expression,
                                "userGesture":False,"returnByValue":True,"awaitPromise":True})
            if "exceptionDetails" in result:
                raise AssertionError(result["exceptionDetails"])
            return result["result"]["value"]
        finally:
            session.detach()

    def assert_untouched(self):
        self.assertEqual(self.observe("window.controls"),[])
        self.assertFalse(self.observe("navigator.userActivation.hasBeenActive"))

    def start(self,query=""):
        self.page.goto(self.url+query,wait_until="domcontentloaded")
        self.phase("door")

    def observe_selector(self, selector, timeout=17000):
        self.assertTrue(self.observe("""new Promise(done=>{
          const match=()=>!!document.querySelector(%s)
          if(match()){done(true);return}
          const watcher=new MutationObserver(()=>{if(match()){watcher.disconnect();done(true)}})
          watcher.observe(document.body,{attributes:true,childList:true,subtree:true})
          setTimeout(()=>{watcher.disconnect();done(false)},%d)
        })""" % (json.dumps(selector),timeout)),selector)

    def phase(self,name,timeout=17000,key=None):
        # Even a locator.wait_for grants activation in Playwright. Observe DOM mutations
        # from the page without triggering a gesture.
        result=self.observe("""new Promise(done=>{
          const match=()=>document.body.dataset.phase===%s && (!%s || document.body.dataset.key===%s)
          if(match()){done(true);return}
          const watcher=new MutationObserver(()=>{if(match()){watcher.disconnect();done(true)}})
          watcher.observe(document.body,{attributes:true})
          setTimeout(()=>{watcher.disconnect();done(false)},%d)
        })""" % (json.dumps(name),json.dumps(key),json.dumps(key),timeout))
        self.assertTrue(result,(name,self.observe("window.phases")))

    def tearDown(self):
        try:
            self.assertEqual(self.page.evaluate("window.captures"),0)
            self.assertFalse([u for u in self.requests if not u.startswith((self.url,"blob:","data:"))])
            self.assertEqual(self.errors,[])
        finally:
            self.page.close()

    def test_four_rehearsals_without_input(self):
        self.start("?speed=6")
        p=self.page
        for name in ("taoist","gull","brewer","wind"):
            self.phase("ticket",key=name)
            self.assertEqual(self.observe("document.getElementById('actor').dataset.render"),"3d")
            self.assertIn(BY_KEY[name].gift,self.observe("document.getElementById('print').getAttribute('aria-label')"))
            self.assertIn(BY_KEY[name].name,self.observe("document.getElementById('giftTitle').innerText"))
            self.phase("door")
        self.assert_untouched()
        states=self.observe("window.phases")
        self.assertEqual(p.evaluate("localStorage.length"),0)
        for name in BY_KEY:
            self.assertEqual([s for s,key in states if key==name],
              ["opening","intro","listen","answer","invite","offer","pose","countdown","postcard","action","reward","encore","gift","ticket","goodbye","return"])
        self.assertEqual(len(self.server.station.visits),4)
        self.assertTrue(all(v.ticket.response=="demo" for v in self.server.station.visits.values()))

    def test_explicit_keys_and_portrait_fallback(self):
        p=self.page
        p.add_init_script("""const orig=HTMLCanvasElement.prototype.getContext;
          HTMLCanvasElement.prototype.getContext=function(k,...args){
            if(k.startsWith('webgl'))return null
            return orig.call(this,k,...args)
          }""")
        self.start("?mode=manual&ip=gull&speed=2")
        p.keyboard.press("Space")
        self.assertIn("再敲一下",p.locator("#caption").inner_text())
        p.keyboard.press("Space")
        self.phase("choice")
        p.keyboard.press("ArrowRight")
        self.phase("action")
        self.assertEqual(p.locator("#actor").get_attribute("data-render"),"portrait")
        p.keyboard.press("Space")
        self.phase("ticket",20000)
        self.assertIn("面包",p.locator("#print").get_attribute("aria-label"))
        with p.expect_download() as download:
            p.keyboard.press("s")
        with Image.open(download.value.path()) as image:
            self.assertEqual(image.size,(1600,768))
            self.assertEqual(image.getpixel((1154,5))[3],0)
        p.keyboard.press("Escape")
        self.phase("door")
        p.keyboard.press("b")
        p.locator("#collection button").wait_for()
        self.assertEqual(p.locator("#collection button").count(),1)
        p.keyboard.press("Escape")
        p.locator("#book").wait_for(state="hidden")
        self.phase("door")
        p.keyboard.press("F1")
        p.locator("#help").wait_for()
        p.keyboard.press("Escape")
        self.phase("door")
        self.assertEqual(p.locator("#print").evaluate("c=>c.width"),1)

    def test_device_branch_photo_and_automatic_erasure(self):
        sensor=SimulatedPerson(photo=True)
        self.server.station=Station(sensor,"desktop")
        self.start()
        p=self.page
        self.phase("pose",52000)
        v=next(iter(self.server.station.visits.values()))
        self.assertIsNone(v.ticket)
        self.assertEqual(sensor.events,["listen","party","talk","booth"])
        pixel="document.getElementById('viewfinder').getContext('2d').getImageData(200,200,1,1).data[0]"
        self.assertEqual(self.observe("document.getElementById('viewfinder').width"),1600)
        first=self.observe(pixel)
        self.phase("countdown",9500)
        self.assertGreater(self.observe(pixel),first)
        self.phase("postcard",7800)
        self.assertFalse(self.server.station.feedback(next(iter(self.server.station.visits))).get("jpeg"))
        red=self.observe(pixel)
        self.page.wait_for_timeout(390)
        self.assertEqual(self.observe(pixel),red)
        self.assertNotIn("jpeg",self.observe("JSON.stringify(localStorage)"))
        self.assertNotIn("data:image",self.observe("JSON.stringify(localStorage)"))
        self.phase("action",19500)
        self.assertEqual(self.observe("document.getElementById('viewfinder').width"),1)
        self.phase("ticket",29000)
        self.assertEqual(v.ticket.choice,v.resident.routes[1].label)
        self.assertEqual(sensor.events,["listen","party","talk","booth",v.resident.gesture])
        self.assertEqual(v.ticket.response,"hand")
        self.assert_untouched()
        self.phase("door",32000)
        self.assertEqual(p.locator("#print").evaluate("c=>c.width"),1)
        self.assertNotIn("jpeg",repr(vars(v)))

    def test_interrupt_during_preview_erases_immediately(self):
        sensor=SimulatedPerson(photo=True)
        self.server.station=Station(sensor,"board")
        self.start()
        self.phase("pose",53000)
        self.assertEqual(self.observe("document.getElementById('viewfinder').width"),1600)
        self.page.keyboard.press("Escape")
        self.phase("door")
        self.assertEqual(self.observe("document.getElementById('viewfinder').width"),1)
        self.assertEqual(self.observe("document.getElementById('mirror').hidden"),True)
        self.page.wait_for_timeout(650)
        self.assertNotIn("booth",[a.op for a in self.server.station.active.values()])
        self.assertFalse(any(v.ticket for v in self.server.station.visits.values()))
        self.assertNotIn("postcard",[p[0] for p in self.observe("window.phases")])

    def test_incomplete_group_and_stalled_preview_never_take_a_picture(self):
        class Interruption(SimulatedPerson):
            def sense(self, action, stop, labels=None):
                if action=="party":
                    return {"event":"group","count":1,"cue":"red"}
                if action=="talk":
                    for marker in ("ready","speaking","next","thinking","voicing"):
                        stop.report(marker)
                        if stop.wait(.45):return {"event":"cancelled"}
                    # A stray legacy payload must never be played as a character voice.
                    clip=ASSETS["/voices/gull-invite.wav"].read_bytes()
                    return {"event":"answered","index":0,"parts":1,"engine":"local",
                            "wave":base64.b64encode(clip).decode("ascii"),"line":"测试回应，来自本地语音。"}
                if action!="booth":
                    return super().sense(action,stop,labels)
                frame=io.BytesIO()
                Image.new("RGB",(640,480),"#206189").save(frame,format="JPEG")
                jpeg=base64.b64encode(frame.getvalue()).decode("ascii")
                stop.pose({"marker":"consenting","checks":[100,50],"jpeg":jpeg})
                stop.wait(.85)
                for _ in range(12):
                    if stop.is_set():return {"event":"cancelled"}
                    stop.pose({"marker":"live","checks":[100,100],"jpeg":jpeg})
                    stop.wait(.1)
                stop.wait(2.2)
                for _ in range(26):
                    if stop.is_set():return {"event":"cancelled"}
                    stop.pose({"marker":"live","checks":[100,100],"jpeg":jpeg})
                    stop.wait(.1)
                stop.pose({"marker":"crowd","checks":[]})
                stop.wait(4)
                return {"event":"timeout"}
        from knock.lines import GREETINGS
        sensor=Interruption()
        self.page.add_init_script("""
          window.dynamicLines=[]
          const originalStart=AudioBufferSourceNode.prototype.start
          AudioBufferSourceNode.prototype.start=function(...args){
            if(document.body?.dataset.phase==='answer' && this.buffer?.duration>1)
              window.dynamicLines.push([this.context.state,document.querySelector('#caption').textContent])
            return originalStart.apply(this,args)
          }
        """)
        self.server.station=Station(sensor,"board")
        self.start()
        self.phase("intro")
        person=next(iter(self.server.station.visits.values())).resident
        self.assertEqual(self.observe("document.getElementById('caption').textContent"),GREETINGS[person.key]["red"])
        self.observe_selector("body[data-hearing='voicing']")
        self.assertNotIn("轮到你", self.observe("document.getElementById('caption').textContent"))
        self.phase("answer",8000)
        self.assertIn("测试回应",self.observe("document.getElementById('caption').textContent"))
        self.phase("offer",30000)
        self.assertEqual(self.observe("window.dynamicLines"),[])
        self.assertFalse(any("-undefined.wav" in request for request in self.requests))
        self.observe_selector("#checks>div:nth-child(2)")
        self.assertTrue(self.observe("document.getElementById('mirror').hidden"))
        self.phase("pose")
        self.phase("offer",4400)
        self.assertTrue(self.observe("document.getElementById('mirror').hidden"))
        self.assertEqual(self.observe("document.getElementById('viewfinder').width"),1)
        self.phase("pose",4800)
        self.phase("offer",5500)
        self.assertIn("最多三位",self.observe("document.getElementById('hint').textContent"))
        self.assertTrue(self.observe("document.getElementById('mirror').hidden"))
        self.assertNotIn("postcard",[p[0] for p in self.observe("window.phases")])
        self.assert_untouched()
        self.page.keyboard.press("Escape")
        self.phase("door")

    def test_unplugged_camera_no_capture(self):
        sensor=SimulatedPerson(broken=True)
        self.server.station=Station(sensor,"board")
        self.start()
        self.phase("ticket",59000)
        v=next(iter(self.server.station.visits.values()))
        self.assertEqual(v.ticket.choice,"")
        self.assertEqual(v.ticket.response,"skip")
        self.assertNotIn("answer",[p[0] for p in self.observe("window.phases")])
        self.assertNotIn("pose",[p[0] for p in self.observe("window.phases")])
        self.phase("door",34000)
        self.assertNotIn("peace",sensor.events)
        self.assertNotIn("photo",sensor.events)
        self.assert_untouched()

    def test_cancel_on_help_stops_inputs_and_touch_works(self):
        sensor=SimulatedPerson()
        self.server.station=Station(sensor,"board")
        p=self.page
        self.start()
        p.keyboard.press("F1")
        p.locator("#help").wait_for()
        p.wait_for_timeout(500)
        self.assertFalse(self.server.station.active)
        self.assertNotIn("photo",sensor.events)
        p.keyboard.press("Escape")
        self.phase("door")
        p.locator("#stageTouch").click(position={"x":631,"y":411})
        p.locator("#stageTouch").click(position={"x":631,"y":411})
        self.phase("intro")
        self.assertEqual(p.locator("#who").inner_text() in [r.name for r in BY_KEY.values()],True)
        p.keyboard.press("Escape")
        self.phase("door")
        self.assertFalse(any(v.ticket for v in self.server.station.visits.values()))

    def test_small_screens_and_operator_start(self):
        p=self.page
        self.start("?mode=manual&speed=1.4")
        p.keyboard.press("4")
        self.phase("action",49000)
        self.assertIn("挥手",p.locator("#action").inner_text())
        for width,height in ((320,640),(390,844),(768,1024),(1024,768),(1280,720),(1920,800)):
            p.set_viewport_size({"width":width,"height":height})
            rect=p.locator("#action").bounding_box()
            self.assertGreaterEqual(rect["x"],0)
            self.assertLessEqual(rect["x"]+rect["width"],width+1)
            self.assertLessEqual(rect["y"]+rect["height"],height)
        self.phase("ticket",29000)
        for width,height in ((320,640),(390,844),(768,1024),(1024,768),(1280,720),(1920,800)):
            p.set_viewport_size({"width":width,"height":height})
            rect=p.locator("#keepsake").bounding_box()
            self.assertGreaterEqual(rect["x"],0)
            self.assertLessEqual(rect["x"]+rect["width"],width+1)
            self.assertLessEqual(rect["y"]+rect["height"],height)
            self.assertLessEqual(p.evaluate("document.body.scrollWidth"),width)
        self.assertEqual(p.evaluate("localStorage.length"),0)


if __name__=="__main__":
    unittest.main()
