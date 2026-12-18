"""Synthetic screenshots, using the streaming app. Never opens the real camera."""
import sys, time, os, base64
from pathlib import Path
os.chdir(Path(__file__).resolve().parents[2])
sys.path.insert(0,'.')
from pathlib import Path
sys.path.insert(0,'tests')
from test_preview import StreamBrowser,StreamDevice
from knock.__main__ import Station
from knock.story import BY_KEY
from unittest.mock import patch
from PIL import Image
dest=Path('design/screens/live')
dest.mkdir(exist_ok=True,parents=True)
StreamBrowser.setUpClass()
t=StreamBrowser('test_visible_before_agreement_and_expires_without_shutter')
t.setUp()
d=StreamDevice()
from io import BytesIO
im=Image.open("web/scenes/rehearsal.png").convert("RGB").resize((640,480))
buf=BytesIO()
im.save(buf,"JPEG",quality=94)
d.frames=[base64.b64encode(buf.getvalue()).decode()]*2
p=t.page
cdp=p.context.new_cdp_session(p)
t.server.station=Station(d,'board')
def shot(name):
 for w,h in [(1280,720),(390,844),(768,1024)]:
  p.set_viewport_size(dict(width=w,height=h))
  p.wait_for_timeout(135)
  (dest/f"{name}-{w}.png").write_bytes(base64.b64decode(cdp.send("Page.captureScreenshot",{"format":"png"})["data"]))
  if name=="ticket":
   assert t.observe("document.getElementById('mini').getBoundingClientRect().right + 3 < document.getElementById('qr').getBoundingClientRect().left || document.getElementById('mini').getBoundingClientRect().top > document.getElementById('qr').getBoundingClientRect().bottom")
 p.set_viewport_size(dict(width=1280,height=720))
 print(name,t.observe("document.body.dataset.phase"))
try:
 with patch("knock.story.secrets.choice",return_value=BY_KEY["gull"]):
  t.start()
  t.observe_selector("#mini.receiving")
  shot("door")
  d.enter=True
  t.phase("intro")
  shot("intro")
  t.phase("invite",18000)
  shot('invite')
  t.phase("offer")
  t.observe_selector("#checks>div:nth-child(2)")
  shot('offer')
  d.admit=True
  t.phase('pose')
  shot('pose')
  t.phase('countdown')
  shot('countdown')
  t.phase('postcard')
  shot('postcard')
  t.phase('action',21000)
  shot('action')
  t.phase('ticket',24000)
  shot('ticket')
  assert t.observe('window.controls')==[]
finally:
 t.tearDown()
 StreamBrowser.tearDownClass()
