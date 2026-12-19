"""Real Edge, isolated loopback server, synthetic devices only. No personal recordings."""
import base64
import io
import json
import threading
import unittest
from http.server import ThreadingHTTPServer
from unittest.mock import Mock

from knock.__main__ import Handler, Station
from knock.script import SCRIPTS, RING

try:
    from playwright.sync_api import sync_playwright
    from PIL import Image
    import zxingcpp
except ImportError:
    sync_playwright = None


class SimulatedPerson:
    """Synthetic board sensor. A red/blue wedge makes accidental double mirroring observable."""
    ready = True

    def __init__(self, decline=None, photo="complete"):
        self.events = []
        self.decline = decline
        self.photo = photo
        self.cancelled = threading.Event()

    @staticmethod
    def frame(red):
        im = Image.new("RGB", (400, 300), (red, 80, 60))
        im.paste((10, 22, 245), (0, 0, 200, 300))
        image = io.BytesIO()
        im.save(image, format="JPEG")
        return base64.b64encode(image.getvalue()).decode("ascii")

    def sense(self, action, stop):
        self.events.append(action)
        if action == "listen":
            stop.report("ready")
            if self.events.count("listen") > 1 or self.photo == "standby":
                if stop.wait(6):
                    self.cancelled.set()
                return {"event": "cancelled"}
            stop.wait(.26)
            stop.report("first")
            stop.wait(.24)
            return {"event": "double_knock"}
        if action == "party":
            return {"event": "group", "count": 3}
        if action == "talk":
            stop.report("speaking")
            stop.level = .82
            stop.caption("现场字幕样本")
            if stop.wait(.55):
                self.cancelled.set()
                return {"event": "cancelled"}
            if self.decline is not None and self.events.count(action) == 2:
                return {"event": "declined", "noCamera": self.decline}
            return {"event": "answered", "heard": ["现场字幕样本"]}
        if action != "booth":
            stop.pose({"marker": "hold", "checks": [73]})
            stop.wait(.44)
            if self.photo == "broken":
                raise OSError("Synthetic disconnect")
            return {"event": "hand"}
        if self.photo == "broken":
            return {"event": "unavailable"}
        stop.pose({"marker": "consenting", "checks": [100, 100, 51], "jpeg": self.frame(100)})
        stop.wait(.45)
        for n in range(180):
            if stop.is_set():
                self.cancelled.set()
                break
            if self.photo == "stall" and n == 12:
                stop.wait(1.8)
            if self.photo == "stall" and n == 30:
                stop.pose({"marker": "crowd", "checks": []})
                stop.wait(3)
                break
            stop.pose({"marker": "live", "checks": [100] * 3, "jpeg": self.frame(60 + n)})
            stop.wait(.088)
        return {"event": "timeout"}


@unittest.skipIf(sync_playwright is None, "Playwright, Pillow or zxing-cpp unavailable")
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
        self.server.station=Station(tts=None)
        self.page=self.browser.new_page(reduced_motion="reduce",viewport={"width":1280,"height":720})
        self.page.set_default_timeout(14000)
        self.errors=[]
        self.actions=[]
        self.page.on("request",lambda r:self.actions.append(r.post_data_json)
                    if r.method=="POST" and r.url.endswith("/api/action") else None)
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
            self.assertFalse([u for u in self.requests if "/voices/" in u])
            self.assertTrue(all(a.get("session") and a.get("id") for a in self.actions))
            self.assertEqual(self.page.evaluate("localStorage.length+sessionStorage.length"),0)
        finally:
            self.page.close()

    def test_full_rehearsal_with_real_glbs_and_no_controls(self):
        self.start("?speed=19&ip=gull")
        for key in RING:
            self.phase("stamp", key=key)
            self.assertEqual(self.observe("document.getElementById('actor').dataset.render"), "3d")
            self.assertIn(SCRIPTS[key]["stamp"]["gift"], self.observe("document.querySelector('#notebook').innerText"))
            self.assertEqual(self.observe("document.getElementById('viewfinder').width"), 1)
            if key != RING[-1]:
                self.phase("door")
                self.assertEqual(self.observe("document.querySelector('.pane.next').dataset.window"),
                                 RING[RING.index(key)+1])
        self.phase("finale")
        self.assert_untouched()
        states = self.observe("window.phases")
        for key in RING:
            steps = [p for p, k in states if k == key]
            for field in ("listen", "ask", "answer"):
                self.assertEqual(steps.count(field), 3, (key, steps))
            for field in ("opening", "greeting", "intro", "action", "reward", "encore", "offer",
                          "countdown", "postcard", "stamp"):
                self.assertIn(field, steps)
            self.assertEqual("refer" in steps, key != RING[-1])
        # The finale draws the group's own route: four numbered stops, in visiting order,
        # and all twelve knowledge cards collected.
        self.assertEqual(self.observe("[...document.querySelectorAll('.map .stop')].map(s=>s.dataset.key)"), RING)
        self.assertEqual(self.observe("[...document.querySelectorAll('.map .stop .num')].map(s=>s.textContent)"),
                         ["1", "2", "3", "4"])
        self.assertEqual(self.observe("document.querySelectorAll('.cards12 figure.got').length"), 12)
        session = next(iter(self.server.station.sessions.values()))
        self.assertEqual(session.met, RING)
        self.assertEqual(len(session.cards), 12)
        self.assertIn("wind-3h", session.cards)
        self.assertEqual(len({a["session"] for a in self.actions}), 1)
        self.assertEqual([a["round"] for a in self.actions if a["action"] == "talk"], [0, 1, 2] * 4)
        self.phase("door")
        self.assertEqual(self.observe("document.querySelectorAll('.slot.met').length"), 0)
        self.assert_untouched()
        self.assertIn("reset", [a["action"] for a in self.actions])

    def test_manual_keys_book_portraits_reduced_motion_and_reset(self):
        p = self.page
        p.add_init_script("""const original=HTMLCanvasElement.prototype.getContext;
          HTMLCanvasElement.prototype.getContext=function(kind,...options){
            if(kind.startsWith("webgl"))return null
            return original.call(this,kind,...options)
          }""")
        # The booth laptop: 2560 × 1600 at 150 % is a 1707 × 1067 CSS viewport.
        p.set_viewport_size({"width": 1707, "height": 1067})
        self.start("?mode=manual&ip=wind&speed=6")
        p.keyboard.press("Space")
        self.assertIn("再敲一下", p.locator("#caption").inner_text())
        p.keyboard.press("Space")
        self.phase("listen", key="wind")
        self.assertEqual(p.locator("#actor").get_attribute("data-render"), "portrait")
        self.assertTrue(p.locator("#portrait").is_visible())
        self.assertEqual(p.evaluate("document.getAnimations().length"), 0)
        p.keyboard.press("ArrowLeft")
        self.phase("answer")
        self.assertIn("栈桥", p.locator("#said").inner_text())
        self.phase("fact")
        p.locator("#collect").click()
        self.phase("listen")
        p.keyboard.press("Space")
        self.phase("fact")
        self.assertEqual(p.locator("#card").get_attribute("data-card"), "wind-2")
        self.phase("listen")
        p.keyboard.press("ArrowRight")
        self.phase("fact")
        self.assertEqual(p.locator("#card").get_attribute("data-card"), "wind-3h")
        self.phase("action")
        self.assertIn("左右挥手", p.locator("#action").inner_text())
        self.phase("offer")
        p.keyboard.press("Space")
        self.phase("gift")
        p.locator("#claimGift").click()
        p.locator("#claimGift").click()
        self.phase("stamp")
        self.assertNotIn("pose", [x[0] for x in p.evaluate("phases")])
        self.assertEqual([a["choice"] for a in self.actions if a["action"] == "talk"], [0, 2, 1])
        self.assertEqual(p.evaluate("document.getAnimations().length"), 0)
        # After stamping, the code grows by itself (no touch screen at the booth), then settles.
        self.observe_selector("#notebook.zoomCode .qrrow canvas")
        code = p.locator("#notebook canvas")
        zoomed = code.bounding_box()["width"]
        self.assertGreaterEqual(int(code.get_attribute("data-pitch")), 4)
        self.observe_selector("#notebook:not(.zoomCode) .qrrow canvas")
        self.assertGreater(zoomed, code.bounding_box()["width"] * 2)
        self.assertGreaterEqual(int(code.get_attribute("data-pitch")), 4)
        self.assertNotIn("点", p.locator("#notebook .qrrow").inner_text())
        p.keyboard.press("b")
        p.locator("#book").wait_for()
        self.assertEqual(p.locator("#collection details").count(), 3)
        self.assertEqual(p.locator("#collection canvas").count(), 1)
        # Esc with a dialog open only closes it; the group keeps its stamps.
        p.keyboard.press("Escape")
        p.locator("#book").wait_for(state="hidden")
        self.assertTrue(self.server.station.sessions)
        p.keyboard.press("Escape")
        self.phase("door")
        self.assertEqual(p.locator(".slot.met,.pane.met,#collection details").count(), 0)
        self.assertFalse(self.server.station.sessions)
        p.keyboard.press("d")
        p.keyboard.press("4")
        self.phase("intro", key="brewer")
        p.keyboard.press("Escape")
        self.phase("door")
        p.keyboard.press("F1")
        p.locator("#help").wait_for()
        p.locator("#help button").click()
        self.phase("door")

    def test_idle_session_expires_at_ninety_seconds(self):
        # Shorten exactly the outside timer. Do not speed up the real sensor path.
        self.page.add_init_script("""const nativeTimeout=window.setTimeout;
            window.setTimeout=(fn,ms,...args)=>{
              if(ms>=89000&&ms<=90000){window.outsideTimeout=ms;ms=900}
              return nativeTimeout(fn,ms,...args)
            }""")
        self.start("?speed=17&ip=gull")
        self.phase("stamp")
        self.page.keyboard.press("d")
        self.phase("door")
        self.assertEqual(self.page.locator(".slot.met").count(), 1)
        self.assertGreaterEqual(self.page.evaluate("window.outsideTimeout"), 89000)
        self.page.locator(".slot.met").wait_for(state="detached")
        self.assertFalse(self.server.station.sessions)
        self.assertEqual(self.page.locator(".pane.next").count(), 0)

    def fast_dialogue(self):
        # Keep camera deadlines and cancellation real. Advance only the text-only steps:
        # one skip per spoken beat, and one more once a knowledge card has slid in.
        self.page.add_init_script("""
          document.addEventListener('DOMContentLoaded',()=>{
            const text=['greeting','relay','intro','ask','answer','fact','declined','story','reward','encore','invite','miss']
            const skip=()=>{
              const phase=document.body.dataset.phase, card=document.getElementById('card').hidden
             if(phase==='gift'){
               const button=document.getElementById('claimGift')
               if(button)setTimeout(()=>{
                 if(!button.disabled)button.click()
                 setTimeout(()=>{if(!button.disabled)button.click()},260)
               },90)
               return
             }
              if(!text.includes(phase))return
              setTimeout(()=>{
                if(phase===document.body.dataset.phase&&card===document.getElementById('card').hidden)
                  window.dispatchEvent(new KeyboardEvent('keydown',{key:' '}))
              },90)
            }
            new MutationObserver(skip).observe(document.body,{attributes:true,attributeFilter:['data-phase']})
            new MutationObserver(skip).observe(document.getElementById('card'),{attributes:true,attributeFilter:['hidden']})
          })
        """)

    def synthetic(self, seedream=None, **options):
        sensor = SimulatedPerson(**options)
        self.server.station = Station(sensor, "board", tts=None, seedream=seedream)
        self.fast_dialogue()
        self.start()
        return sensor

    def test_live_path_real_feedback_and_mirrored_consented_capture(self):
        engine = Mock(enabled=True)
        sensor = self.synthetic(seedream=engine)
        p = self.page
        self.phase("listen")
        p.locator("#words").filter(has_text="现场字幕样本").wait_for()
        self.assertGreater(p.locator("#wave i").evaluate_all("els=>Math.max(...els.map(e=>e.clientHeight))"), 25)
        self.phase("action")
        p.locator('#progressRing[stroke-dashoffset="27"]').wait_for()
        self.phase("offer")
        self.observe_selector("#checks>div:nth-child(3)")
        self.assertEqual(p.locator("#viewfinder").evaluate("el=>el.width"), 1)
        self.phase("countdown")
        self.assertEqual(sensor.events[:5], ["listen", "party", "talk", "talk", "talk"])
        self.assertEqual(sensor.events[-1], "booth")
        self.assertEqual(sensor.events[-2], SCRIPTS[p.locator("body").get_attribute("data-key")]["gesture"])
        pixel = "document.getElementById('viewfinder').getContext('2d').getImageData(200,200,1,1).data"
        first = self.observe(pixel+"[0]")
        self.assertGreater(first, 40)
        self.assertLess(self.observe(pixel+"[2]"), 90)
        self.phase("countdown", 9500)
        self.assertGreaterEqual(self.observe(pixel+"[0]"), first)
        self.phase("postcard", 8400)
        red = self.observe(pixel+"[0]")
        p.wait_for_timeout(340)
        self.assertEqual(self.observe(pixel+"[0]"), red)
        self.assertFalse(self.server.station.active)
        self.assertTrue(p.locator("#drawPhoto").is_hidden())
        # Visitor photos are never saved to the kiosk: no button, and "s" does nothing.
        downloads = []
        p.on("download", downloads.append)
        p.keyboard.press("s")
        p.wait_for_timeout(500)
        self.assertEqual(downloads, [])
        self.assertTrue(p.locator("#photoSave").is_hidden())
        p.keyboard.press("Space")
        self.phase("stamp")
        # No visitor click is needed at the postcard stage. The original frame
        # is cleared when the visit is sealed.
        self.assertEqual(p.locator("#viewfinder").evaluate("el=>el.width"), 1)
        self.assertEqual(p.locator("#said").text_content(), "")
        self.assertEqual(p.locator("#words").text_content(), "")
        raw = p.locator("#notebook canvas").evaluate("c=>c.toDataURL().split(',')[1]")
        qr = zxingcpp.read_barcode(Image.open(io.BytesIO(base64.b64decode(raw))))
        self.assertIn("叩门有礼", qr.text)
        self.assertNotIn("现场字幕样本", qr.text)
        self.assertNotIn("http", qr.text)
        self.assertNotIn("jpeg", qr.text)
        self.assertEqual(next(iter(self.server.station.visits.values())).receipt["stamp"]["response"], "hand")

    def test_seedream_uses_shutter_frame_and_preserves_both_prints(self):
        engine = Mock(enabled=True)
        engine.generate.return_value = base64.b64decode(SimulatedPerson.frame(20))
        self.synthetic(seedream=engine)
        self.phase("countdown", 22000)
        self.phase("postcard")
        p = self.page
        original = p.locator("#viewfinder").evaluate("c=>c.toDataURL()")
        engine.generate.assert_called_once()
        self.observe_selector('#mirror[data-prints="pair"]')
        jpeg, resident, count = engine.generate.call_args.args
        self.assertEqual(resident, p.locator("body").get_attribute("data-key"))
        self.assertEqual(count, 3)
        self.assertEqual(Image.open(io.BytesIO(base64.b64decode(jpeg))).size, (400,300))
        self.assertTrue(p.locator("#viewfinder").is_visible())
        self.assertTrue(p.locator("#dreamImage").is_visible())
        p.locator('[data-show="dream"]').click()
        self.assertTrue(p.locator("#viewfinder").is_hidden())
        p.locator('[data-show="original"]').click()
        self.assertTrue(p.locator("#dreamImage").is_hidden())
        self.assertEqual(p.locator("#viewfinder").evaluate("c=>c.toDataURL()"),original)
        p.locator('[data-show="pair"]').click()
        p.locator("#photoNext").click()
        self.phase("stamp")
        self.assertEqual(p.locator("#viewfinder,#dreamImage").evaluate_all("els=>els.map(e=>e.width)"), [1,1])
        self.assertEqual(self.requests.count(self.url+"api/seedream"),1)

    def test_stalled_frame_or_incomplete_consent_never_finishes(self):
        self.synthetic(photo="stall")
        self.phase("offer")
        self.phase("offer", 4600)
        self.assertEqual(self.observe("document.getElementById('viewfinder').width"), 1)
        self.phase("offer", 4400)
        self.phase("offer", 4300)
        self.assertIn("三秒", self.page.locator("#hint").inner_text())
        self.assertNotIn("postcard", [x[0] for x in self.observe("phases")])
        self.page.keyboard.press("Escape")
        self.phase("door")
        self.assertTrue(self.page.locator("#mirror").is_hidden())

    def test_hidden_page_interrupts_capture_and_clears_camera(self):
        sensor = self.synthetic()
        self.phase("offer")
        ready=self.observe("""new Promise(done=>{
          let tries=0
          const poll=()=>{
            const width=document.getElementById('viewfinder').width
            if(width===1600||tries++>80){done(width===1600);return}
            setTimeout(poll,50)
          }
          poll()
        })""")
        self.assertTrue(ready)
        self.page.evaluate("""()=>{Object.defineProperty(document,'hidden',{configurable:true,value:true})
            document.dispatchEvent(new Event('visibilitychange'))}""")
        self.phase("paused")
        self.assertTrue(sensor.cancelled.wait(2))
        self.assertTrue(self.page.locator("#mirror").is_hidden())
        self.assertEqual(self.observe("document.getElementById('viewfinder').width"), 1)
        self.assertNotIn("postcard", [x[0] for x in self.observe("phases")])
        self.page.evaluate("""()=>{delete document.hidden;document.dispatchEvent(new Event('visibilitychange'))}""")
        self.phase("stamp")
        self.assertEqual(sensor.events.count("booth"), 1)

    def test_hidden_page_closes_continuous_preview_and_unconfirmed_booth(self):
        class StreamingDevice(SimulatedPerson):
            def stream(self, session):
                frame = self.frame(180)
                while session.alive():
                    seq, op = session.command()
                    packet = {"seq": seq, "jpeg": frame}
                    if op == "listen":
                        packet["result"] = {"event": "double_knock"}
                    elif op == "party":
                        packet["result"] = {"event": "group", "count": 2}
                    elif op == "talk":
                        packet["result"] = {"event": "answered", "heard": ["跳过"]}
                    elif op in ("wave", "fist", "palm", "push"):
                        packet["result"] = {"event": "hand"}
                    elif op == "booth":
                        packet.update(marker="consenting", checks=[100, 31])
                    session.accept(packet)
                    self.cancelled.wait(.08)
                self.cancelled.set()

        device = StreamingDevice()
        self.server.station = Station(device, "board", tts=None, seedream=None)
        self.fast_dialogue()
        self.start()
        p = self.page
        self.observe_selector("#mini.receiving:not([hidden])")
        self.phase("offer")
        self.observe_selector("#checks>div:nth-child(2)")
        self.assertTrue(p.locator("#mirror").is_visible())
        self.assertTrue(p.locator("#photoSave").is_hidden())
        self.assertEqual(p.locator("#viewfinder").evaluate("c=>c.width"), 1600)
        p.evaluate("""()=>{Object.defineProperty(document,'hidden',{configurable:true,value:true})
            document.dispatchEvent(new Event('visibilitychange'))}""")
        self.phase("paused")
        self.assertTrue(device.cancelled.wait(2))
        for canvas in ("#monitor", "#viewfinder"):
            self.assertEqual(p.locator(canvas).evaluate("c=>c.width"), 1)
        self.assertTrue(p.locator("#mini").is_hidden())
        self.assertTrue(p.locator("#mirror").is_hidden())
        self.assertNotIn("countdown", [x[0] for x in self.observe("phases")])
        self.assertIn("unview", [a["action"] for a in self.actions])

    def test_pause_cancels_listener_and_touch_knock_works(self):
        sensor = self.synthetic(photo="standby")
        self.page.locator("#source").filter(has_text="听敲门声").wait_for()
        self.page.keyboard.press("F1")
        self.page.locator("#help").wait_for()
        self.assertTrue(sensor.cancelled.wait(2))
        self.assertFalse(self.server.station.active)
        self.page.locator("#help button").click()
        self.phase("door")
        # Taps only count once the door listener is armed again after the pause.
        self.page.locator("#source").filter(has_text="听敲门声").wait_for()
        self.page.locator("#stageTouch").dblclick()
        self.phase("listen")
        self.page.keyboard.press("Escape")
        self.phase("door")
        self.assertNotIn("booth", sensor.events)
        self.assertFalse(any(v.receipt for v in self.server.station.visits.values()))

    def test_photo_decline_still_allows_gesture(self):
        sensor = self.synthetic(decline=False)
        self.phase("stamp")
        self.assertEqual(sensor.events.count("talk"), 3)
        self.assertNotIn("booth", sensor.events)
        # The live gift stage can accept a held OK gesture after the visitor
        # declines the photo. It is a separate camera operation from the
        # resident's requested gesture.
        self.assertEqual(sensor.events[-1], "ok")
        self.assertNotEqual(sensor.events[-2], "ok")
        self.assertEqual(len(sensor.events), 7)
        self.assertIn("action", [p[0] for p in self.observe("phases")])

    def test_camera_decline_skips_all_further_camera_operations(self):
        sensor = self.synthetic(decline=True)
        self.phase("stamp")
        self.assertEqual(sensor.events, ["listen","party","talk","talk","talk"])
        self.assertNotIn("action", [p[0] for p in self.observe("phases")])
        self.assertNotIn("offer", [p[0] for p in self.observe("phases")])

    def test_disconnected_camera_still_delivers_travel_page(self):
        self.synthetic(photo="broken")
        self.phase("stamp")
        states = [name for name, _ in self.observe("phases")]
        self.assertIn("miss", states)
        self.assertNotIn("pose", states)
        self.assertNotIn("postcard", states)
        self.assertEqual(next(iter(self.server.station.visits.values())).receipt["stamp"]["response"], "skip")
        self.assertEqual(self.page.locator("#viewfinder").evaluate("c=>c.width"), 1)

    def test_reset_during_live_answer_drops_caption_and_provider(self):
        device = self.synthetic()
        p = self.page
        self.phase("listen")
        p.locator("#words").filter(has_text="现场字幕样本").wait_for()
        first_sid = self.actions[0]["session"]
        p.keyboard.press("Escape")
        self.phase("door")
        self.assertTrue(device.cancelled.wait(2))
        self.assertNotIn(first_sid, self.server.station.sessions)
        self.assertNotIn("现场字幕样本", p.locator("body").text_content())
        self.assertTrue(p.locator("#listening").is_hidden())

    def test_lost_webgl_context_falls_back_to_portrait(self):
        self.start("?ip=gull&speed=4")
        self.phase("intro", key="gull")
        self.observe_selector('#actor[data-render="3d"]')
        self.observe("document.getElementById('model').getContext('webgl2').getExtension('WEBGL_lose_context').loseContext(),true")
        self.observe_selector('#actor[data-render="portrait"]')
        self.assertTrue(self.page.locator("#portrait").is_visible())

    def test_viewport_containment(self):
        self.start("?ip=taoist&speed=10")
        self.phase("action")
        for width, height in ((320, 640), (768, 1024), (1280, 720), (1707, 1067), (1920, 800)):
            self.page.set_viewport_size({"width": width, "height": height})
            self.page.wait_for_timeout(35)
            rect = self.page.locator("#stage").bounding_box()
            self.assertGreaterEqual(rect["x"], -1)
            self.assertLessEqual(rect["x"] + rect["width"], width + 1)
            self.assertGreaterEqual(rect["y"], -1)
            self.assertLessEqual(rect["y"] + rect["height"], height + 1)


if __name__ == "__main__":
    unittest.main()
