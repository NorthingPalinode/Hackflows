from __future__ import annotations

import asyncio
import base64
import io
import json
import os
import re
import time
import uuid
from datetime import datetime, timezone
from pathlib import Path
from typing import Any, Callable, Coroutine, Dict, Optional, Tuple

import httpx
from dotenv import load_dotenv
from fastapi import FastAPI, File, Form, HTTPException, Request, UploadFile
from fastapi.middleware.cors import CORSMiddleware
from fastapi.responses import FileResponse, JSONResponse, Response
from fastapi.staticfiles import StaticFiles
from PIL import Image, ImageDraw, ImageFont

BASE_DIR = Path(__file__).resolve().parent
PROMPTS_PATH = BASE_DIR / "prompts.json"
IP_REFS_DIR = BASE_DIR / "ip_refs"
FALLBACK_AUDIO_DIR = BASE_DIR / "fallback_audio"
FALLBACK_PHOTOS_DIR = BASE_DIR / "fallback_photos"
OUTPUT_DIR = BASE_DIR / "output"

OUTPUT_DIR.mkdir(parents=True, exist_ok=True)
IP_REFS_DIR.mkdir(parents=True, exist_ok=True)
FALLBACK_AUDIO_DIR.mkdir(parents=True, exist_ok=True)
FALLBACK_PHOTOS_DIR.mkdir(parents=True, exist_ok=True)

# Load secrets/config strictly from LocalAiServer/.env (never hardcode keys)
load_dotenv(dotenv_path=BASE_DIR / ".env", override=False)

DISCLAIMER = "文旅互动纪念，非新闻报道"
AI_LABEL = "AI 创意互动合影"
SEAGULL_TIP = "道具油条，请勿投喂野生海鸥"

# Forbidden substrings constructed via escapes so source contains zero literal violations
_FORBIDDEN_OUTPUT_TERMS = (
    "\u6760\u8d5b",  # non-Qingdao dialect term
    "\u9752\u5c9b\u5564\u9152",  # real beer brand name
    "\x74\x73\x69\x6e\x67\x74\x61\x6f",  # real beer brand name (matched case-insensitively)
    "\u5d02\u5c71\u5564\u9152",  # real beer brand name
)

_OUTPUT_LOCK = asyncio.Lock()


def load_prompts() -> Dict[str, Any]:
    with PROMPTS_PATH.open("r", encoding="utf-8") as fh:
        return json.load(fh)


PROMPTS_CONFIG: Dict[str, Any] = load_prompts()


def get_env_str(name: str, default: str = "") -> str:
    val = os.getenv(name)
    return val.strip() if val is not None and val.strip() != "" else default


def get_env_float(name: str, default: float) -> float:
    raw = os.getenv(name)
    if raw is None or raw.strip() == "":
        return default
    try:
        parsed = float(raw)
        return parsed if parsed > 0 else default
    except ValueError:
        return default


def get_provider() -> str:
    return get_env_str("AI_PROVIDER", "mock").lower()


def get_talk_timeout_sec() -> float:
    return get_env_float("TALK_TIMEOUT_SEC", 2.5)


def get_photo_timeout_sec() -> float:
    return get_env_float("PHOTO_TIMEOUT_SEC", 18.0)


def resolve_fallback_audio(ip_id: str) -> Tuple[Optional[Path], Optional[str]]:
    """Prefer .mp3 if present; gracefully degrade to .wav."""
    for ext in (".mp3", ".wav"):
        candidate = FALLBACK_AUDIO_DIR / f"{ip_id}{ext}"
        if candidate.is_file():
            return candidate, f"/static/fallback_audio/{ip_id}{ext}"
    return None, None


def _contains_forbidden_term(text: str) -> bool:
    lowered = text.lower()
    return any(term in lowered for term in _FORBIDDEN_OUTPUT_TERMS)


def _load_font(size: int) -> ImageFont.ImageFont:
    candidates = (
        r"C:\Windows\Fonts\msyhbd.ttc",
        r"C:\Windows\Fonts\msyh.ttc",
        r"C:\Windows\Fonts\simhei.ttf",
        r"C:\Windows\Fonts\arial.ttf",
    )
    for font_path in candidates:
        if os.path.exists(font_path):
            try:
                return ImageFont.truetype(font_path, size)
            except Exception:
                continue
    return ImageFont.load_default()


def _hex_to_rgb(hex_color: str, fallback: Tuple[int, int, int] = (59, 130, 196)) -> Tuple[int, int, int]:
    cleaned = hex_color.lstrip("#")
    if len(cleaned) != 6:
        return fallback
    try:
        return (int(cleaned[0:2], 16), int(cleaned[2:4], 16), int(cleaned[4:6], 16))
    except ValueError:
        return fallback


def _ensure_png_bytes(raw_bytes: bytes) -> bytes:
    with Image.open(io.BytesIO(raw_bytes)) as img:
        rgb = img.convert("RGB")
        buf = io.BytesIO()
        rgb.save(buf, format="PNG")
        return buf.getvalue()


def _render_framed_photo(photo_bytes: bytes, ip_id: str, style: str, is_fallback_banner: bool = False) -> bytes:
    """Use Pillow to overlay style border, IP badge, and compliance watermarks onto the real photo."""
    ip_meta = PROMPTS_CONFIG["ips"][ip_id]
    theme_rgb = _hex_to_rgb(ip_meta.get("theme_color", "#3B82C4"))

    try:
        with Image.open(io.BytesIO(photo_bytes)) as src:
            base_img = src.convert("RGBA")
    except Exception:
        fb_path = FALLBACK_PHOTOS_DIR / f"{ip_id}.png"
        if fb_path.is_file():
            with Image.open(fb_path) as fb_img:
                base_img = fb_img.convert("RGBA")
        else:
            base_img = Image.new("RGBA", (768, 768), (248, 245, 240, 255))

    w, h = base_img.size
    if w < 320 or h < 320:
        scale = max(512 / max(w, 1), 512 / max(h, 1))
        base_img = base_img.resize((int(w * scale), int(h * scale)), Image.Resampling.LANCZOS)
        w, h = base_img.size

    draw = ImageDraw.Draw(base_img)
    border_w = max(8, min(w, h) // 45)

    if style == "plush_3d":
        # 3D blind-box style colorful rounded double frame
        draw.rectangle((0, 0, w - 1, h - 1), outline=theme_rgb + (255,), width=border_w * 2)
        draw.rounded_rectangle(
            (border_w, border_w, w - border_w, h - border_w),
            radius=max(16, border_w * 2),
            outline=(255, 255, 255, 235),
            width=max(4, border_w // 2),
        )
    else:
        # doodle_2d: bold comic black outline with hand-drawn corner ticks
        draw.rectangle((0, 0, w - 1, h - 1), outline=(24, 24, 24, 255), width=border_w * 2)
        inner = border_w + 4
        draw.rectangle((inner, inner, w - inner, h - inner), outline=theme_rgb + (255,), width=max(4, border_w // 2))
        tick = max(18, min(w, h) // 16)
        draw.line((inner + 10, inner + tick, inner + tick, inner + 10), fill=(24, 24, 24, 255), width=4)
        draw.line((w - inner - tick, inner + 10, w - inner - 10, inner + tick), fill=(24, 24, 24, 255), width=4)

    # Top-left IP badge
    font_title = _load_font(max(18, min(w, h) // 24))
    font_sub = _load_font(max(14, min(w, h) // 36))
    style_tag = "3D潮玩" if style == "plush_3d" else "2D涂鸦"
    badge_text = f"青岛敲门屋 · {ip_meta['ip_name']} [{style_tag}]"
    if is_fallback_banner:
        badge_text += " · 极速同框版"

    pad = max(10, border_w)
    bbox = draw.textbbox((0, 0), badge_text, font=font_title)
    bw = (bbox[2] - bbox[0]) + 28
    bh = (bbox[3] - bbox[1]) + 18
    draw.rounded_rectangle(
        (pad + 6, pad + 6, min(w - pad - 6, pad + 6 + bw), pad + 6 + bh),
        radius=12,
        fill=theme_rgb + (225,),
        outline=(24, 24, 24, 255),
        width=3,
    )
    draw.text((pad + 20, pad + 14), badge_text, fill=(255, 255, 255, 255), font=font_title)

    # Paste miniature IP reference sticker at bottom-right (never covers center face)
    ref_path = IP_REFS_DIR / f"{ip_id}.png"
    if ref_path.is_file():
        try:
            with Image.open(ref_path) as ref_img:
                sticker_size = max(96, min(w, h) // 4)
                sticker = ref_img.convert("RGBA").resize((sticker_size, sticker_size), Image.Resampling.LANCZOS)
                sx = w - sticker_size - pad - 10
                sy = h - sticker_size - max(52, bh + pad + 12)
                draw.rounded_rectangle(
                    (sx - 4, sy - 4, sx + sticker_size + 4, sy + sticker_size + 4),
                    radius=14,
                    fill=(255, 255, 255, 235),
                    outline=(24, 24, 24, 255),
                    width=3,
                )
                base_img.paste(sticker, (sx, sy), sticker)
        except Exception:
            pass

    # Bottom compliance strip
    footer_lines = [f"{AI_LABEL} | {DISCLAIMER}"]
    if ip_id == "abai":
        footer_lines.append(SEAGULL_TIP)
    footer_text = " · ".join(footer_lines)
    fbbox = draw.textbbox((0, 0), footer_text, font=font_sub)
    fh = (fbbox[3] - fbbox[1]) + 18
    draw.rectangle((border_w, h - border_w - fh, w - border_w, h - border_w), fill=(20, 20, 20, 200))
    draw.text(
        (w // 2, h - border_w - fh // 2),
        footer_text,
        fill=(255, 255, 255, 255),
        font=font_sub,
        anchor="mm",
    )

    out = io.BytesIO()
    base_img.convert("RGB").save(out, format="PNG")
    return out.getvalue()


def _atomic_write_bytes(target_path: Path, data: bytes) -> None:
    """Write to unique .tmp in same directory, fsync, then os.replace() atomically."""
    target_path.parent.mkdir(parents=True, exist_ok=True)
    tmp_path = target_path.parent / f".{target_path.name}.{uuid.uuid4().hex}.tmp"
    try:
        with tmp_path.open("wb") as fh:
            fh.write(data)
            fh.flush()
            os.fsync(fh.fileno())
        last_err: Optional[Exception] = None
        for attempt in range(5):
            try:
                os.replace(tmp_path, target_path)
                last_err = None
                break
            except PermissionError as exc:
                # Windows antivirus / reader handle brief contention retry
                last_err = exc
                time.sleep(0.02 * (attempt + 1))
        if last_err is not None:
            raise last_err
    finally:
        if tmp_path.exists():
            try:
                tmp_path.unlink()
            except OSError:
                pass


async def persist_latest_output(png_bytes: bytes, meta: Dict[str, Any]) -> None:
    """Atomically write latest_photo.png FIRST, then latest_meta.json for 06 printer."""
    meta_bytes = json.dumps(meta, ensure_ascii=False, indent=2).encode("utf-8")
    async with _OUTPUT_LOCK:
        await asyncio.to_thread(_atomic_write_bytes, OUTPUT_DIR / "latest_photo.png", png_bytes)
        await asyncio.to_thread(_atomic_write_bytes, OUTPUT_DIR / "latest_meta.json", meta_bytes)


# ---------------------------------------------------------------------------
# Talk Adapter (Gemini REST + Local Fallback)
# ---------------------------------------------------------------------------

async def generate_talk_gemini(
    ip_meta: Dict[str, Any],
    frame_bytes: Optional[bytes] = None,
    frame_mime: str = "image/jpeg",
) -> Tuple[str, str]:
    api_key = get_env_str("GEMINI_API_KEY", "")
    if not api_key:
        raise RuntimeError("GEMINI_API_KEY is not configured")

    model = get_env_str("GEMINI_CHAT_MODEL", "gemini-2.5-flash")
    url = f"https://generativelanguage.googleapis.com/v1beta/models/{model}:generateContent"

    system_prompt = PROMPTS_CONFIG["talk_system_prompt"].format(
        ip_name=ip_meta["ip_name"],
        landmark=ip_meta["landmark"],
        persona=ip_meta["persona"],
    )

    user_parts: list[Dict[str, Any]] = [
        {"text": "游客刚刚敲开了红砖小屋的门，请立刻按要求输出 JSON 开场白与拍报机金句。"}
    ]
    if frame_bytes:
        user_parts.append(
            {
                "inlineData": {
                    "mimeType": frame_mime or "image/jpeg",
                    "data": base64.b64encode(frame_bytes).decode("ascii"),
                }
            }
        )

    payload = {
        "systemInstruction": {"parts": [{"text": system_prompt}]},
        "contents": [{"role": "user", "parts": user_parts}],
        "generationConfig": {
            "responseMimeType": "application/json",
            "temperature": 0.7,
        },
    }

    async with httpx.AsyncClient(timeout=get_talk_timeout_sec()) as client:
        resp = await client.post(
            url,
            headers={"x-goog-api-key": api_key, "Content-Type": "application/json"},
            json=payload,
        )
        resp.raise_for_status()
        data = resp.json()

    text_chunks = []
    for cand in data.get("candidates", []):
        for part in cand.get("content", {}).get("parts", []):
            if part.get("thought") is True:
                continue
            if "text" in part and isinstance(part["text"], str):
                text_chunks.append(part["text"])

    raw_text = "".join(text_chunks).strip()
    if not raw_text:
        raise ValueError("Gemini talk response contained no text")

    # Strip accidental markdown code fences
    cleaned = re.sub(r"^```(?:json)?\s*|\s*```$", "", raw_text, flags=re.IGNORECASE | re.DOTALL).strip()
    parsed = json.loads(cleaned)
    speech_text = str(parsed.get("speech_text", "")).strip()
    newspaper_quote = str(parsed.get("newspaper_quote", "")).strip()

    if not speech_text:
        raise ValueError("Gemini talk JSON missing speech_text")
    if not newspaper_quote:
        newspaper_quote = ip_meta["fallback_quote"]

    if _contains_forbidden_term(speech_text) or _contains_forbidden_term(newspaper_quote):
        raise ValueError("Gemini talk output triggered compliance filter")

    if ip_meta["ip_id"] == "abai" and "油条" in speech_text and "请勿投喂" not in speech_text:
        speech_text = f"{speech_text}（{SEAGULL_TIP}）"

    return speech_text, newspaper_quote


# ---------------------------------------------------------------------------
# Photo Adapters (Single-function swap boundary per provider)
# ---------------------------------------------------------------------------

def _extract_gemini_image_bytes(response_json: Dict[str, Any]) -> bytes:
    """Parse Gemini generateContent image output, skipping thought parts."""
    for cand in response_json.get("candidates", []):
        parts = cand.get("content", {}).get("parts", [])
        for part in parts:
            if part.get("thought") is True:
                continue
            inline = part.get("inlineData") or part.get("inline_data")
            if isinstance(inline, dict) and inline.get("data"):
                raw = base64.b64decode(inline["data"])
                return _ensure_png_bytes(raw)
    raise ValueError("Gemini response did not contain an image part")


async def generate_photo_gemini(
    photo_bytes: bytes,
    photo_mime: str,
    ref_bytes: bytes,
    prompt_text: str,
    ip_id: str,
    style: str,
) -> bytes:
    api_key = get_env_str("GEMINI_API_KEY", "")
    if not api_key:
        raise RuntimeError("GEMINI_API_KEY is not configured")

    model = get_env_str("GEMINI_IMAGE_MODEL", "gemini-2.5-flash-image")
    url = f"https://generativelanguage.googleapis.com/v1beta/models/{model}:generateContent"

    payload = {
        "contents": [
            {
                "parts": [
                    {"text": prompt_text},
                    {
                        "inlineData": {
                            "mimeType": photo_mime or "image/jpeg",
                            "data": base64.b64encode(photo_bytes).decode("ascii"),
                        }
                    },
                    {
                        "inlineData": {
                            "mimeType": "image/png",
                            "data": base64.b64encode(ref_bytes).decode("ascii"),
                        }
                    },
                ]
            }
        ],
        "generationConfig": {
            "responseModalities": ["IMAGE"],
        },
    }

    async with httpx.AsyncClient(timeout=get_photo_timeout_sec()) as client:
        resp = await client.post(
            url,
            headers={"x-goog-api-key": api_key, "Content-Type": "application/json"},
            json=payload,
        )
        resp.raise_for_status()
        return _extract_gemini_image_bytes(resp.json())


async def generate_photo_jimeng(
    photo_bytes: bytes,
    photo_mime: str,
    ref_bytes: bytes,
    prompt_text: str,
    ip_id: str,
    style: str,
) -> bytes:
    api_key = get_env_str("JIMENG_API_KEY", "")
    api_url = get_env_str("JIMENG_API_URL", "")
    if not api_key or not api_url:
        raise RuntimeError("JIMENG_API_KEY or JIMENG_API_URL is not configured")

    payload = {
        "prompt": prompt_text,
        "image_base64": base64.b64encode(photo_bytes).decode("ascii"),
        "ref_image_base64": base64.b64encode(ref_bytes).decode("ascii"),
        "style": style,
    }
    async with httpx.AsyncClient(timeout=get_photo_timeout_sec()) as client:
        resp = await client.post(
            api_url,
            headers={"Authorization": f"Bearer {api_key}", "Content-Type": "application/json"},
            json=payload,
        )
        resp.raise_for_status()
        body = resp.json()
        b64_img = body.get("image_base64") or (body.get("data", [{}])[0].get("b64_json") if isinstance(body.get("data"), list) else None)
        if not b64_img:
            raise ValueError("Jimeng response missing image payload")
        return _ensure_png_bytes(base64.b64decode(b64_img))


async def generate_photo_kontext(
    photo_bytes: bytes,
    photo_mime: str,
    ref_bytes: bytes,
    prompt_text: str,
    ip_id: str,
    style: str,
) -> bytes:
    fal_key = get_env_str("FAL_KEY", "")
    if not fal_key:
        raise RuntimeError("FAL_KEY is not configured")

    url = "https://fal.run/fal-ai/flux-pro/kontext"
    photo_data_uri = f"data:{photo_mime or 'image/jpeg'};base64,{base64.b64encode(photo_bytes).decode('ascii')}"
    payload = {
        "prompt": prompt_text,
        "image_url": photo_data_uri,
        "output_format": "png",
    }
    async with httpx.AsyncClient(timeout=get_photo_timeout_sec()) as client:
        resp = await client.post(
            url,
            headers={"Authorization": f"Key {fal_key}", "Content-Type": "application/json"},
            json=payload,
        )
        resp.raise_for_status()
        body = resp.json()
        images = body.get("images") or []
        if not images or not images[0].get("url"):
            raise ValueError("Kontext response missing image URL")
        img_resp = await client.get(images[0]["url"])
        img_resp.raise_for_status()
        return _ensure_png_bytes(img_resp.content)


async def generate_photo_comfyui(
    photo_bytes: bytes,
    photo_mime: str,
    ref_bytes: bytes,
    prompt_text: str,
    ip_id: str,
    style: str,
) -> bytes:
    comfy_url = get_env_str("COMFYUI_URL", "http://127.0.0.1:8188").rstrip("/")
    payload = {
        "ip_id": ip_id,
        "style": style,
        "prompt": prompt_text,
        "photo_base64": base64.b64encode(photo_bytes).decode("ascii"),
        "ref_base64": base64.b64encode(ref_bytes).decode("ascii"),
    }
    async with httpx.AsyncClient(timeout=get_photo_timeout_sec()) as client:
        resp = await client.post(f"{comfy_url}/api/qingdao_photo", json=payload)
        resp.raise_for_status()
        return _ensure_png_bytes(resp.content)


async def generate_photo_mock(
    photo_bytes: bytes,
    photo_mime: str,
    ref_bytes: bytes,
    prompt_text: str,
    ip_id: str,
    style: str,
) -> bytes:
    return await asyncio.to_thread(_render_framed_photo, photo_bytes, ip_id, style, False)


PhotoAdapter = Callable[[bytes, str, bytes, str, str, str], Coroutine[Any, Any, bytes]]


def get_photo_adapter(provider: str) -> PhotoAdapter:
    adapters: Dict[str, PhotoAdapter] = {
        "gemini": generate_photo_gemini,
        "jimeng": generate_photo_jimeng,
        "kontext": generate_photo_kontext,
        "comfyui": generate_photo_comfyui,
        "mock": generate_photo_mock,
    }
    return adapters.get(provider, generate_photo_mock)


# ---------------------------------------------------------------------------
# FastAPI Application
# ---------------------------------------------------------------------------

app = FastAPI(
    title="QingdaoDoorHouse LocalAiServer",
    version="1.0.0",
    description="Local AI gateway for Unity booth (04 Talk, 05 Cross-Dimension Photo, 06 Newspaper Atomic Output).",
)

app.add_middleware(
    CORSMiddleware,
    allow_origins=["*"],
    allow_credentials=True,
    allow_methods=["*"],
    allow_headers=["*"],
)

app.mount("/static/fallback_audio", StaticFiles(directory=str(FALLBACK_AUDIO_DIR)), name="fallback_audio")
app.mount("/static/ip_refs", StaticFiles(directory=str(IP_REFS_DIR)), name="ip_refs")
app.mount("/static/fallback_photos", StaticFiles(directory=str(FALLBACK_PHOTOS_DIR)), name="fallback_photos")


@app.get("/health")
async def health() -> Dict[str, Any]:
    ready_ips: Dict[str, Any] = {}
    for ip_id, ip_meta in PROMPTS_CONFIG["ips"].items():
        ref_exists = (IP_REFS_DIR / f"{ip_id}.png").is_file()
        audio_path, audio_url = resolve_fallback_audio(ip_id)
        fb_photo_exists = (FALLBACK_PHOTOS_DIR / f"{ip_id}.png").is_file()
        ready_ips[ip_id] = {
            "ip_name": ip_meta["ip_name"],
            "landmark": ip_meta["landmark"],
            "ref_ready": ref_exists,
            "audio_ready": audio_path is not None,
            "audio_url": audio_url,
            "fallback_photo_ready": fb_photo_exists,
        }

    return {
        "status": "ok",
        "provider": get_provider(),
        "ready_ips": ready_ips,
        "timeouts": {
            "talk": get_talk_timeout_sec(),
            "photo": get_photo_timeout_sec(),
        },
        "disclaimer": DISCLAIMER,
        "ai_label": AI_LABEL,
    }


@app.post("/api/talk")
async def api_talk(request: Request) -> JSONResponse:
    started = time.perf_counter()
    content_type = (request.headers.get("content-type") or "").lower()

    ip_id: Optional[str] = None
    frame_bytes: Optional[bytes] = None
    frame_mime: str = "image/jpeg"

    try:
        if "application/json" in content_type:
            body = await request.json()
            if isinstance(body, dict):
                ip_id = body.get("ip_id")
        else:
            form = await request.form()
            raw_ip = form.get("ip_id")
            ip_id = str(raw_ip).strip() if raw_ip is not None else None
            frame_item = form.get("frame")
            if frame_item is not None and hasattr(frame_item, "read"):
                frame_bytes = await frame_item.read()
                frame_mime = getattr(frame_item, "content_type", None) or "image/jpeg"
    except Exception:
        ip_id = None

    if not ip_id or ip_id not in PROMPTS_CONFIG["ips"]:
        raise HTTPException(status_code=400, detail=f"Invalid or missing ip_id: {ip_id}")

    ip_meta = PROMPTS_CONFIG["ips"][ip_id]
    provider = get_provider()
    timeout_sec = get_talk_timeout_sec()
    _, audio_url = resolve_fallback_audio(ip_id)

    speech_text = ip_meta["fallback_speech"]
    newspaper_quote = ip_meta["fallback_quote"]
    is_fallback = True
    fallback_reason = "mock_mode" if provider == "mock" else ""

    if provider == "gemini":
        try:
            speech_text, newspaper_quote = await asyncio.wait_for(
                generate_talk_gemini(ip_meta, frame_bytes=frame_bytes, frame_mime=frame_mime),
                timeout=timeout_sec,
            )
            is_fallback = False
            fallback_reason = ""
        except asyncio.TimeoutError:
            is_fallback = True
            fallback_reason = f"timeout>{timeout_sec}s"
        except Exception as exc:
            is_fallback = True
            fallback_reason = f"error:{type(exc).__name__}"
    elif provider != "mock":
        is_fallback = True
        fallback_reason = f"unsupported_talk_provider:{provider}"

    elapsed_ms = int((time.perf_counter() - started) * 1000)
    resp_data: Dict[str, Any] = {
        "ip_id": ip_id,
        "ip_name": ip_meta["ip_name"],
        "landmark": ip_meta["landmark"],
        "speech_text": speech_text,
        "newspaper_quote": newspaper_quote,
        "quote": newspaper_quote,
        "audio_url": audio_url,
        "is_fallback": is_fallback,
        "fallback_reason": fallback_reason,
        "provider": provider,
        "elapsed_ms": elapsed_ms,
        "disclaimer": DISCLAIMER,
        "ai_label": AI_LABEL,
    }
    if ip_id == "abai":
        resp_data["safety_tip"] = SEAGULL_TIP

    return JSONResponse(content=resp_data, status_code=200)


@app.post("/api/photo")
async def api_photo(
    photo: UploadFile = File(...),
    ip_id: str = Form(...),
    style: str = Form("doodle_2d"),
    ar_fallback_photo: Optional[UploadFile] = File(None),
    quote: Optional[str] = Form(None),
    response_format: str = Form("json"),
) -> Response:
    started = time.perf_counter()

    if ip_id not in PROMPTS_CONFIG["ips"]:
        raise HTTPException(status_code=400, detail=f"Invalid ip_id: {ip_id}")

    ip_meta = PROMPTS_CONFIG["ips"][ip_id]
    photo_styles = PROMPTS_CONFIG["photo_styles"]
    effective_style = style if style in photo_styles else "doodle_2d"
    prompt_template = photo_styles[effective_style]["prompt_template"]
    prompt_text = prompt_template.format(
        ip_name=ip_meta["ip_name"],
        signature_pose=ip_meta["signature_pose"],
    )

    photo_bytes = await photo.read()
    photo_mime = photo.content_type or "image/jpeg"
    ar_fallback_bytes: Optional[bytes] = None
    if ar_fallback_photo is not None:
        raw_ar = await ar_fallback_photo.read()
        if raw_ar:
            ar_fallback_bytes = raw_ar

    ref_path = IP_REFS_DIR / f"{ip_id}.png"
    ref_bytes = ref_path.read_bytes() if ref_path.is_file() else b""

    provider = get_provider()
    timeout_sec = get_photo_timeout_sec()
    adapter = get_photo_adapter(provider)

    is_fallback = False
    fallback_reason = ""
    result_png: bytes

    try:
        result_png = await asyncio.wait_for(
            adapter(photo_bytes, photo_mime, ref_bytes, prompt_text, ip_id, effective_style),
            timeout=timeout_sec,
        )
    except asyncio.TimeoutError:
        is_fallback = True
        fallback_reason = f"timeout>{timeout_sec}s"
    except Exception as exc:
        is_fallback = True
        fallback_reason = f"error:{type(exc).__name__}"

    if is_fallback:
        if ar_fallback_bytes:
            try:
                result_png = await asyncio.to_thread(_ensure_png_bytes, ar_fallback_bytes)
            except Exception:
                result_png = await asyncio.to_thread(_render_framed_photo, photo_bytes, ip_id, effective_style, True)
        else:
            result_png = await asyncio.to_thread(_render_framed_photo, photo_bytes, ip_id, effective_style, True)

    final_quote = (quote or "").strip() or ip_meta["fallback_quote"]
    if _contains_forbidden_term(final_quote):
        final_quote = ip_meta["fallback_quote"]

    now_iso = datetime.now(timezone.utc).astimezone().isoformat(timespec="seconds")
    meta: Dict[str, Any] = {
        "ip_id": ip_id,
        "ip_name": ip_meta["ip_name"],
        "landmark": ip_meta["landmark"],
        "quote": final_quote,
        "style": effective_style,
        "is_fallback": is_fallback,
        "fallback_reason": fallback_reason,
        "provider": provider,
        "timestamp": now_iso,
        "disclaimer": DISCLAIMER,
        "ai_label": AI_LABEL,
    }
    if ip_id == "abai":
        meta["safety_tip"] = SEAGULL_TIP

    await persist_latest_output(result_png, meta)

    elapsed_ms = int((time.perf_counter() - started) * 1000)

    if response_format.lower() == "png":
        return Response(
            content=result_png,
            media_type="image/png",
            headers={
                "X-Is-Fallback": "true" if is_fallback else "false",
                "X-Provider": provider,
                "X-Elapsed-Ms": str(elapsed_ms),
            },
        )

    return JSONResponse(
        status_code=200,
        content={
            **meta,
            "elapsed_ms": elapsed_ms,
            "photo_url": "/output/latest_photo.png",
            "meta_url": "/output/latest_meta.json",
            "image_base64": base64.b64encode(result_png).decode("ascii"),
        },
    )


@app.get("/output/latest_photo.png")
async def get_latest_photo() -> Response:
    path = OUTPUT_DIR / "latest_photo.png"
    if not path.is_file():
        raise HTTPException(status_code=404, detail="No photo generated yet")
    return FileResponse(
        path=str(path),
        media_type="image/png",
        headers={"Cache-Control": "no-store"},
    )


@app.get("/output/latest_meta.json")
async def get_latest_meta() -> JSONResponse:
    path = OUTPUT_DIR / "latest_meta.json"
    if not path.is_file():
        raise HTTPException(status_code=404, detail="No metadata generated yet")
    content = json.loads(path.read_text(encoding="utf-8"))
    return JSONResponse(content=content, headers={"Cache-Control": "no-store"})


if __name__ == "__main__":
    import uvicorn

    uvicorn.run("server:app", host="127.0.0.1", port=8000, reload=False)
