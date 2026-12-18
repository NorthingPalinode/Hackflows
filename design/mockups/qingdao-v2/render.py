"""Render the 150% exhibition display and assemble a labelled contact sheet."""
import sys
from io import BytesIO
from pathlib import Path

from PIL import Image, ImageDraw, ImageFont
from playwright.sync_api import sync_playwright

HERE = Path(__file__).resolve().parent
SCREENS = {
    "attract": "门外待机", "intro": "阿白出场", "listen": "倾听游客", "reply": "阿白接话",
    "quiz": "猜谜 · 小青岛", "fact": "知识卡 · 红嘴鸥", "action": "手势 · 托油条", "photo": "拍立得合影",
    "stamp": "栈桥盖章", "next": "再敲一次", "wind": "五月的风", "taoist": "海豹道士",
    "brewer": "啤酒小人", "finale": "集齐四章 · 青岛路线",
}


def filename(name):
    return HERE / f"{list(SCREENS).index(name) + 1:02d}-{name}.png"


def overview():
    ink, gold, paper = "#16322f", "#f2c880", "#fff8e7"
    title = ImageFont.truetype("C:/Windows/Fonts/msyhbd.ttc", 54)
    label = ImageFont.truetype("C:/Windows/Fonts/msyhbd.ttc", 30)
    small = ImageFont.truetype("C:/Windows/Fonts/msyh.ttc", 25)
    sheet = Image.new("RGB", (2744, 2132), ink)
    draw = ImageDraw.Draw(sheet)
    draw.text((56, 62), "叩门有礼 · 青岛", font=title, fill=paper, anchor="lm")
    draw.text((2688, 65), "一扇门，四个青岛      /      14 个界面      ·      2560 × 1600", font=small, fill=gold, anchor="rm")
    for i, (name, caption) in enumerate(SCREENS.items()):
        x, y = 56 + 664 * (i % 4), 128 + 494 * (i // 4)
        with Image.open(filename(name)) as screen:
            assert screen.size == (2560, 1600), name
            sheet.paste(screen.resize((640, 400), Image.Resampling.LANCZOS), (x, y))
        draw.text((x, y + 435), f"{i + 1:02d}", font=label, fill=gold, anchor="lm")
        draw.text((x + 62, y + 435), caption, font=label, fill=paper, anchor="lm")
    # Use the two remaining cells as an art key.
    for i, name in enumerate(("gull", "wind", "taoist", "brewer")):
        x, y = 1384 + 332 * i, 1610
        with Image.open(HERE / "art" / (name + ".png")) as plate:
            sheet.paste(plate.resize((308, 192), Image.Resampling.LANCZOS), (x, y + 96))
        draw.text((x, y + 325), ["栈桥", "五四广场", "崂山", "登州路"][i], font=small, fill=paper, anchor="lm")
    draw.text((1384, 1650), "四位住客的世界", font=label, fill=gold, anchor="lm")
    sheet.save(HERE / "00-overview.png")


def render(names):
    with sync_playwright() as pw:
        browser = pw.chromium.launch(channel="msedge", headless=True)
        page = browser.new_page(viewport={"width": 1707, "height": 1067}, device_scale_factor=1.5)
        errors = []
        page.on("pageerror", lambda e: errors.append(str(e)))
        for name in names:
            page.goto((HERE / "index.html").as_uri() + "?s=" + name)
            page.evaluate("document.fonts.ready")
            page.evaluate("Promise.all([...document.images].map(i => i.decode()))")
            assert not errors, errors
            assert page.locator("#stage").inner_text().strip(), name
            # Chromium rounds 1707 × 1067 at 150% up by one device pixel on both axes.
            with Image.open(BytesIO(page.screenshot())) as shot:
                assert shot.width >= 2560 and shot.height >= 1600
                shot.crop((0, 0, 2560, 1600)).save(filename(name))
            print(filename(name).name, flush=True)
        browser.close()


if __name__ == "__main__":
    render(sys.argv[1:] or SCREENS)
    overview()
