"""Regenerate review evidence from an isolated demo server (no camera or microphone)."""
from pathlib import Path
import sys
import threading

from playwright.sync_api import sync_playwright

ROOT = Path(__file__).resolve().parents[2]
sys.path.insert(0,str(ROOT))
from knock.__main__ import Station, Handler, ThreadingHTTPServer

OUT = ROOT / "design/screens/visit"
OUT.mkdir(exist_ok=True,parents=True)
errors = []


def capture(browser, url, key, size, prefix, steps):
    page = browser.new_page(viewport={"width":size[0],"height":size[1]},
                            device_scale_factor=2, reduced_motion="reduce")
    page.on("pageerror", lambda error:errors.append(str(error)))
    page.set_default_timeout(26000)
    page.goto(url+f"?ip={key}&speed=1.3",wait_until="domcontentloaded")
    page.evaluate("document.fonts.ready")
    for step in steps:
        page.locator(f'body[data-phase="{step}"]').wait_for(timeout=51000)
        if step not in ("door","ticket"):
            page.locator('#actor[data-render="3d"]').wait_for(state='attached')
        page.wait_for_timeout(145)
        filename=OUT/f"{prefix}-{step}.png"
        page.screenshot(path=filename,animations="disabled")
        assert page.locator("body").get_attribute("data-phase")==step, (step,page.locator("body").get_attribute("data-phase"))
        print(filename.name,flush=True)
    page.close()


if __name__=="__main__":
    with ThreadingHTTPServer(("127.0.0.1",0),Handler) as s, sync_playwright() as lib:
        s.station=Station()
        threading.Thread(target=s.serve_forever,daemon=True).start()
        url=f"http://127.0.0.1:{s.server_port}/"
        browser=lib.chromium.launch(channel="msedge",args=["--enable-unsafe-swiftshader","--mute-audio",
            "--disable-background-networking","--autoplay-policy=no-user-gesture-required"])
        try:
            capture(browser,url,"gull",(768,1024),"01",["door","listen","pose","action","ticket"])
            capture(browser,url,"taoist",(1280,720),"02",["door","intro","listen","answer","invite","offer","pose","countdown","postcard","action","ticket","goodbye"])
            capture(browser,url,"brewer",(1440,900),"03",["intro","pose","action","ticket"])
            capture(browser,url,"wind",(390,844),"04",["door","listen","offer","pose","countdown","action","ticket"])
        finally:
            browser.close()
            s.shutdown()
    assert not errors,errors
