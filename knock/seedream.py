"""One in-memory group portrait per request, via Ark Agent Plan only."""
import base64
from http.client import HTTPException
from io import BytesIO
import json
from pathlib import Path
from urllib.error import HTTPError, URLError
from urllib.request import HTTPRedirectHandler, Request, build_opener

from .settings import setting


ENDPOINT = "https://ark.cn-beijing.volces.com/api/plan/v3/images/generations"
PORTRAITS = Path(__file__).resolve().parents[1] / "web" / "portraits"
MAX_RESPONSE = 16 * 1024 * 1024
SCENES = {
    "gull": "栈桥海边，远处是回澜阁。海鸥阿白戴黄瓶盖帽、蓝翅膀抱着油条，轻轻倚着游客的肩",
    "wind": "五四广场的海边，远处有帆船。红色螺旋的五月的风飘在游客肩头，海风吹动发梢，保留它无四肢的造型",
    "taoist": "崂山的海边松林，远处山海相接。海豹道士穿蓝袍、戴黑金道帽，挨着游客一起挥手",
    "brewer": "登州路的红砖老厂房前，暖黄串灯刚亮起。泡沫杯头、橙色背带裤的啤酒小人站在游客身旁举手打招呼",
}


def prompt(resident, count):
    return (
        f"画一张横版青岛旅行合影。图一只取前排{count}位游客，保留每个人的脸型、五官、发型、"
        "眼镜、衣服颜色、表情和左右次序，忽略原背景、遮挡块和路人。图二是唯一一位吉祥物，严格保留轮廓、比例和配色。"
        f"场景在青岛{SCENES[resident]}。大家像老朋友一样靠拢，一起看向镜头，脸都清晰可见。"
        "人物、吉祥物、风景全部重绘成同一种细腻的手作黏土动画电影质感。平视中近景，"
        "同一透视和景深，柔和的金色侧逆光、海蓝反光，肩膀交叠处有自然的接触阴影。"
        "只要一幅完整画面，避免真人贴图、分屏、白边、相框、文字和重复角色。"
    )


class _NoRedirect(HTTPRedirectHandler):
    def redirect_request(self, *args):
        return None


def mirror_frame(jpeg):
    """Match the local viewfinder and strip metadata before sending the reference."""
    from PIL import Image
    with Image.open(BytesIO(base64.b64decode(jpeg, validate=True)), formats=["JPEG"]) as frame:
        if frame.width * frame.height > 4096 * 2160:
            raise ValueError
        output = BytesIO()
        frame.transpose(Image.Transpose.FLIP_LEFT_RIGHT).save(output, format="JPEG", quality=95)
        return base64.b64encode(output.getvalue()).decode("ascii")


class Seedream:
    def __init__(self, *, opener=None):
        self.api_key = setting("AGENT_API_KEY")
        self.model = setting("SEEDREAM_MODEL", "doubao-seedream-5.5")
        self.opener = opener or build_opener(_NoRedirect).open

    @property
    def enabled(self):
        return bool(self.api_key)

    def generate(self, jpeg, resident, count):
        """Take a verified JPEG (base64), return JPEG or PNG bytes. Never retry a paid call."""
        if not self.enabled or resident not in SCENES or count not in (1, 2, 3):
            return None
        try:
            portrait = (PORTRAITS / f"{resident}.png").read_bytes()
            payload = {
                "model": self.model, "prompt": prompt(resident, count),
                "image": ["data:image/jpeg;base64," + mirror_frame(jpeg),
                          "data:image/png;base64," + base64.b64encode(portrait).decode("ascii")],
                "size": "2560x1536", "output_format": "jpeg",
                "response_format": "b64_json", "watermark": True,
            }
            req = Request(ENDPOINT, data=json.dumps(payload).encode(), headers={
                "Authorization": f"Bearer {self.api_key}", "Content-Type": "application/json",
            })
            with self.opener(req, timeout=85) as response:
                body = response.read(MAX_RESPONSE + 1)
            if len(body) > MAX_RESPONSE:
                raise ValueError
            encoded = json.loads(body)["data"][0]["b64_json"]
            image = base64.b64decode(encoded, validate=True)
            if not image.startswith((b"\xff\xd8\xff", b"\x89PNG\r\n\x1a\n")):
                raise ValueError
            return image
        except HTTPError as exc:
            exc.close()
            print("Seedream unavailable: HTTP", exc.code, flush=True)
        except (URLError, OSError, HTTPException, ValueError, TypeError, KeyError, IndexError, ImportError) as exc:
            print("Seedream unavailable:", type(exc).__name__, flush=True)
        return None
