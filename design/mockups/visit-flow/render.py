"""Render the visit-flow mockup screens to PNG with the local Edge browser."""
from pathlib import Path
from playwright.sync_api import sync_playwright

HERE = Path(__file__).resolve().parent
SCREENS = ["door", "intro", "listen", "reply", "quiz", "fact", "action", "photo", "ticket", "refer", "again", "finale"]

with sync_playwright() as pw:
    browser = pw.chromium.launch(channel="msedge", headless=True)
    page = browser.new_page(viewport={"width": 1707, "height": 1067}, device_scale_factor=1.5)
    for i, name in enumerate(SCREENS, 1):
        page.goto((HERE / "mockup.html").as_uri() + "?s=" + name)
        page.wait_for_load_state("networkidle")
        page.evaluate("Promise.all([...document.images].map(i => i.decode().catch(() => {})))")
        page.wait_for_timeout(200)
        out = HERE / f"{i:02d}-{name}.png"
        page.screenshot(path=str(out))
        print(out.name)
    browser.close()
