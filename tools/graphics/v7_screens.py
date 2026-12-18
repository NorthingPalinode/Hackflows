"""Capture the real v7 rehearsal in Edge. Start .venv/Scripts/python -m knock first."""
import io
from pathlib import Path

from PIL import Image
from playwright.sync_api import sync_playwright

OUT = Path(__file__).resolve().parents[2] / "design" / "screens" / "v7"
URL = "http://127.0.0.1:8765/"
VIEW = {"width": 1707, "height": 1067}
SPEED = 3


def capture(page):
    OUT.mkdir(parents=True, exist_ok=True)
    errors = []
    page.on("pageerror", lambda err: errors.append(str(err)))
    status = page.request.get(URL + "api/status").json()
    if (status.get("app"), status.get("mode")) != ("knock-qingdao-v7", "demo"):
        raise RuntimeError("Run the v7 rehearsal on port 8765 first")
    page.goto(URL + f"?ip=gull&speed={SPEED}", wait_until="domcontentloaded")
    page.set_default_timeout(24000)

    def phase(name, key=None, extra=""):
        selector = f"body[data-phase='{name}']"
        if key:
            selector += f"[data-key='{key}']"
        page.wait_for_selector(selector + extra, state="attached")

    def shot(name, delay=0):
        page.wait_for_timeout(delay)
        page.evaluate("document.fonts.ready")
        # CSS pixels times 1.5 may round up to 2561x1601. Trim only that extra edge.
        data = page.screenshot(scale="device")
        with Image.open(io.BytesIO(data)) as frame:
            assert frame.width >= 2560 and frame.height >= 1600, frame.size
            frame.crop((0, 0, 2560, 1600)).save(OUT / (name + ".png"), compress_level=3)
        print(name, flush=True)

    def line(name):
        page.wait_for_selector("#line .waiting", state="detached")
        page.wait_for_selector('#actor[data-render="3d"]')
        shot(name, 270)

    def skip():
        page.keyboard.press("Space")

    phase("door")
    shot("01-attract", 245)
    phase("intro", "gull")
    line("02-intro")
    phase("listen")
    page.locator("#words").filter(has_text="妈妈做").wait_for()
    shot("03-listen")
    phase("answer")
    line("04-reply")
    phase("answer", "gull", " #verdict:not([hidden])")
    line("05-quiz")
    phase("fact", "gull", " #card[data-card='gull-2']")
    shot("06-island", 535)
    phase("fact", "gull", " #card[data-card='gull-3']")
    page.locator("#line").filter(has_text="一九九四").wait_for()
    line("07-fact")
    phase("action")
    shot("08-action", 1060)
    phase("reward")
    shot("21-gull-reward", 270)
    phase("offer")
    shot("09-consent", 580)
    phase("countdown")
    shot("10-photo", 80)
    phase("stamp")
    shot("11-stamp", 784)
    skip()
    phase("refer")
    line("12-refer")
    skip()
    phase("goodbye")
    skip()
    phase("door")
    shot("13-next", 240)
    phase("greeting", "wind")
    line("14-wind")
    for key, number in [("wind", 15), ("taoist", 16), ("brewer", 17)]:
        phase("intro", key)
        skip()
        for r in range(3):
            phase("ask", key)
            skip()
            phase("listen", key)
            page.keyboard.press("ArrowLeft")
            phase("answer", key)
            if (key, r) in (("taoist", 0), ("brewer", 1)):
                line(f"{number}-{key}")
            skip()
            phase("fact", key)
            if key == "wind" and r == 2:
                line("15-wind-sea")
            page.locator("#collect").click()
        phase("story", key)
        skip()
        phase("action", key)
        if key == "taoist":
            shot("18-push", 950)
        phase("reward", key)
        shot(f"{number+7}-{key}-reward", 306)
        if page.locator("body").get_attribute("data-phase") == "reward":
            skip()
        phase("encore", key)
        skip()
        phase("invite", key)
        skip()
        phase("offer", key)
        skip()
        phase("stamp", key)
        if key == "brewer":
            shot("19-brewer-stamp", 660)
        skip()
        if key != "brewer":
            phase("refer", key)
            skip()
            phase("goodbye", key)
            skip()
    phase("finale")
    shot("20-finale", 1910)
    if errors:
        raise RuntimeError(errors)
    import zxingcpp
    for filename in ("11-stamp", "19-brewer-stamp", "20-finale"):
        with Image.open(OUT / (filename + ".png")) as image:
            code = zxingcpp.read_barcode(image)
            assert code and code.text.startswith("叩门有礼 · 青岛"), filename
            assert "http" not in code.text
            if filename == "20-finale":
                assert all(person["stamp"]["gift"] in code.text for person in status["script"].values())
    print("Verified all three QR codes on the final 2560 x 1600 captures.", flush=True)


if __name__ == "__main__":
    with sync_playwright() as pw:
        browser = pw.chromium.launch(channel="msedge", args=[
            "--mute-audio", "--enable-unsafe-swiftshader", "--disable-background-networking"
        ])
        try:
            capture(browser.new_page(viewport=VIEW, device_scale_factor=1.5, reduced_motion="no-preference"))
        finally:
            browser.close()
