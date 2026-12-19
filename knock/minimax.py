"""Small, loopback-only MiniMax T2A client used by the live exhibit.

The API key is read from the process environment or the project ``.env`` file.
Synthesized audio is returned to the caller and is never written to the project
or to a cache on disk.
"""
from __future__ import annotations

import json
import threading
from urllib.error import HTTPError, URLError
from urllib.request import Request, urlopen

from .settings import setting as _setting


DEFAULT_ENDPOINT = "https://api-bj.minimaxi.com/v1/t2a_v2"
DEFAULT_MODEL = "speech-2.8-turbo"
DEFAULT_VOICES = {
    "gull": "Chinese (Mandarin)_Cute_Spirit",
    "wind": "male-qn-daxuesheng-jingpin",
    "taoist": "Chinese (Mandarin)_Humorous_Elder",
    "brewer": "Chinese (Mandarin)_Straightforward_Boy",
}


class MiniMaxTTS:
    """Synchronous HTTP T2A adapter with a safe unavailable fallback."""

    def __init__(self, *, opener=urlopen):
        self.api_key = _setting("MINIMAX_API_KEY")
        self.endpoint = _setting("MINIMAX_TTS_ENDPOINT", DEFAULT_ENDPOINT).strip()
        self.model = _setting("MINIMAX_TTS_MODEL", DEFAULT_MODEL).strip() or DEFAULT_MODEL
        try:
            self.timeout = max(1.0, float(_setting("MINIMAX_TTS_TIMEOUT", "8")))
        except ValueError:
            self.timeout = 8.0
        self.opener = opener
        self._warned = False
        self._warn_lock = threading.Lock()

    @property
    def enabled(self):
        return bool(self.api_key)

    def voice(self, resident):
        resident = str(resident or "")
        name = f"MINIMAX_VOICE_{resident.upper()}"
        return _setting(name, DEFAULT_VOICES.get(resident, "male-qn-qingse")).strip()

    def synthesize(self, text, resident):
        """Return MP3 bytes, or ``None`` when TTS is not configured/available."""
        if not self.enabled or not isinstance(text, str):
            return None
        text = text.strip()
        # Resident lines are short.  Keep this endpoint from becoming a proxy
        # for arbitrary long requests even though MiniMax accepts 10,000 chars.
        if not text or len(text) > 1000:
            return None
        payload = {
            "model": self.model,
            "text": text,
            "stream": False,
            "voice_setting": {
                "voice_id": self.voice(resident),
                "speed": 1,
                "vol": 1,
                "pitch": 0,
            },
            "audio_setting": {
                "sample_rate": 32000,
                "bitrate": 128000,
                "format": "mp3",
                "channel": 1,
            },
            "text_normalization_mode": "basic",
            "output_format": "hex",
        }
        request = Request(
            self.endpoint,
            data=json.dumps(payload, ensure_ascii=False).encode("utf-8"),
            headers={
                "Authorization": f"Bearer {self.api_key}",
                "Content-Type": "application/json",
            },
            method="POST",
        )
        try:
            with self.opener(request, timeout=self.timeout) as response:
                body = response.read(8 * 1024 * 1024)
            result = json.loads(body)
            base = result.get("base_resp") or {}
            if base.get("status_code", 0) != 0:
                self._warn(f"API status {base.get('status_code')}")
                return None
            audio = (result.get("data") or {}).get("audio")
            if not isinstance(audio, str) or not audio:
                self._warn("empty audio")
                return None
            return bytes.fromhex(audio)
        except (HTTPError, URLError, OSError, ValueError, TypeError, json.JSONDecodeError) as exc:
            self._warn(type(exc).__name__)
            return None

    def _warn(self, reason):
        # A temporary network failure should not flood the exhibit terminal.
        with self._warn_lock:
            if self._warned:
                return
            self._warned = True
        print(f"MiniMax TTS unavailable: {reason}", flush=True)
